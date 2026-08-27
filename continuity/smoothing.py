"""Lock 4: detect retrospective smoothing after a cyber downtime window."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from typing import Any, Dict, List, Tuple

import pandas as pd

from .schema import load_saint_jude
from .timebins import floor_timestamp


@dataclass(frozen=True)
class SmoothingDecision:
    flagged: bool
    lag_hours: float | None
    reason: str


class RetrospectiveSmoothingDetector:
    """Deterministic detector that reuses Saint Jude's compiled language pattern."""

    def __init__(self, lag_threshold_hours: float = 4.0):
        if lag_threshold_hours < 0:
            raise ValueError("lag_threshold_hours cannot be negative")
        core, _ = load_saint_jude()
        self.lag_threshold_hours = float(lag_threshold_hours)
        self.contradiction_detector = core.ContradictionDetector(core.JudeConfig())
        self.pattern = self.contradiction_detector.pattern

    def detect(
        self,
        *,
        event_timestamp: Any,
        entered_at: Any,
        event_state: str,
        entered_state: str,
        free_text: str,
        uncertainty_current: float,
        uncertainty_previous: float,
    ) -> SmoothingDecision:
        event_dt = pd.to_datetime(event_timestamp, errors="coerce")
        entered_dt = pd.to_datetime(entered_at, errors="coerce")
        if pd.isna(event_dt) or pd.isna(entered_dt):
            return SmoothingDecision(False, None, "missing_timestamp")
        lag = (entered_dt - event_dt).total_seconds() / 3600.0
        if lag <= self.lag_threshold_hours:
            return SmoothingDecision(False, lag, "lag_not_over_threshold")
        if str(event_state).lower() != "down":
            return SmoothingDecision(False, lag, "event_not_during_downtime")
        if str(entered_state).lower() not in {"recovering", "up"}:
            return SmoothingDecision(False, lag, "entry_not_after_restore")
        if not free_text or not self.pattern.search(str(free_text)):
            return SmoothingDecision(False, lag, "no_stable_language")
        if float(uncertainty_current) <= float(uncertainty_previous):
            return SmoothingDecision(False, lag, "uncertainty_not_rising")
        return SmoothingDecision(True, lag, "retrospective_smoothing")


def _state_at(case_events: pd.DataFrame, when: pd.Timestamp) -> str:
    transitions = case_events[case_events["timestamp_dt"] <= when]
    if transitions.empty:
        return "up"
    return str(transitions.iloc[-1]["system_state"])


def apply_retrospective_smoothing(
    events: pd.DataFrame,
    timeline: pd.DataFrame,
    *,
    bin_minutes: int = 60,
    lag_threshold_hours: float = 4.0,
    yellow_threshold: float = 0.45,
    red_threshold: float = 0.65,
) -> Tuple[pd.DataFrame, List[Dict[str, Any]]]:
    """Apply Lock 4 and fold `RS` into the normalized Jude flag component."""
    if not 0.0 <= yellow_threshold <= red_threshold <= 1.0:
        raise ValueError("thresholds must satisfy 0 <= yellow <= red <= 1")
    core, _ = load_saint_jude()
    out = timeline.copy()
    out["rs_flag"] = 0
    detector = RetrospectiveSmoothingDetector(lag_threshold_hours)
    flags: List[Dict[str, Any]] = []

    lookup = {
        (str(row["case_id"]), pd.Timestamp(row["bin_start"])): idx
        for idx, row in out.iterrows()
    }
    for _, event in events.iterrows():
        if pd.isna(event.get("entered_at_dt")):
            continue
        case_id = str(event["case_id"])
        event_time = pd.Timestamp(event["timestamp_dt"])
        bin_start = floor_timestamp(event_time, bin_minutes)
        idx = lookup.get((case_id, bin_start))
        if idx is None:
            continue
        previous_start = bin_start - timedelta(minutes=bin_minutes)
        previous_idx = lookup.get((case_id, previous_start))
        current_u = float(out.loc[idx, "U_t"])
        previous_u = float(out.loc[previous_idx, "U_t"]) if previous_idx is not None else current_u
        case_events = events[events["case_id"].astype(str) == case_id]
        entered_state = _state_at(case_events, pd.Timestamp(event["entered_at_dt"]))
        decision = detector.detect(
            event_timestamp=event_time,
            entered_at=event["entered_at_dt"],
            event_state=event["system_state"],
            entered_state=entered_state,
            free_text=event.get("free_text", ""),
            uncertainty_current=current_u,
            uncertainty_previous=previous_u,
        )
        if decision.flagged:
            out.loc[idx, "rs_flag"] = 1
            flags.append({
                "case_id": case_id,
                "event_timestamp": event_time.isoformat(),
                "entered_at": pd.Timestamp(event["entered_at_dt"]).isoformat(),
                "bin_start": bin_start.isoformat(),
                "lag_hours": round(float(decision.lag_hours), 4),
                "event_state": str(event["system_state"]),
                "entered_state": entered_state,
                "flag": "RS",
                "reason": decision.reason,
            })

    flag_columns = ["po_flag", "nc_flag", "tc_flag", "ld_flag", "qw_flag", "rs_flag"]
    out["J_n"] = out[flag_columns].sum(axis=1) / float(len(flag_columns))
    out["R_t"] = (
        0.65 * out["S_t"] + 0.35 * out["J_n"]
    ).apply(lambda value: core.clamp(float(value), 0.0, 1.0))
    out["level"] = out["R_t"].apply(
        lambda risk: "RED" if risk >= red_threshold else (
            "YELLOW" if risk >= yellow_threshold else "GREEN"
        )
    )
    return out, flags
