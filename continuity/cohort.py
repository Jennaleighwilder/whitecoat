"""Hospital-level rollups over Saint Jude's per-case risk timeline."""
from __future__ import annotations

import dataclasses
import re
from typing import Any, Dict, List

import pandas as pd

from .schema import load_saint_jude

DEESCALATION_EVENTS = {"discharge", "transfer"}
ADVERSE_TEXT = re.compile(
    r"\b(?:adverse event|cardiac arrest|code blue|rapid response|unexpected icu|"
    r"patient harm|fall with injury|death)\b",
    re.IGNORECASE,
)
EQUITY_FIELDS = ["insurance_type", "primary_language", "housing_status"]


def _iso(value: Any) -> str | None:
    if value is None or pd.isna(value):
        return None
    return pd.Timestamp(value).isoformat()


def _case_units(events: pd.DataFrame) -> Dict[str, str]:
    units: Dict[str, str] = {}
    for case_id, group in events.groupby("case_id", sort=True):
        values = group["unit"].dropna().astype(str)
        units[str(case_id)] = values.iloc[0] if not values.empty else "Unspecified"
    return units


def unit_risk_curve(events: pd.DataFrame, timeline: pd.DataFrame) -> List[Dict[str, Any]]:
    if timeline.empty:
        return []
    frame = timeline.copy()
    units = _case_units(events)
    frame["unit"] = frame["case_id"].astype(str).map(units).fillna("Unspecified")
    grouped = frame.groupby(["unit", "bin_start"], as_index=False).agg(
        mean_risk=("R_t", "mean"),
        peak_risk=("R_t", "max"),
        cases=("case_id", "nunique"),
        red_cases=("level", lambda values: int((values == "RED").sum())),
    )
    records = []
    for row in grouped.sort_values(["unit", "bin_start"]).to_dict("records"):
        records.append({
            "unit": str(row["unit"]),
            "bin_start": _iso(row["bin_start"]),
            "mean_risk": round(float(row["mean_risk"]), 6),
            "peak_risk": round(float(row["peak_risk"]), 6),
            "cases": int(row["cases"]),
            "red_cases": int(row["red_cases"]),
        })
    return records


def rank_cases(timeline: pd.DataFrame, bin_minutes: int) -> List[Dict[str, Any]]:
    rankings = []
    for case_id, group in timeline.groupby("case_id", sort=True):
        ordered = group.sort_values("bin_start")
        red = ordered[ordered["level"] == "RED"]
        peak_idx = ordered["R_t"].idxmax()
        rankings.append({
            "case_id": str(case_id),
            "peak_risk": round(float(ordered.loc[peak_idx, "R_t"]), 6),
            "peak_time": _iso(ordered.loc[peak_idx, "bin_start"]),
            "red_bins": int(len(red)),
            "time_above_red_hours": round(len(red) * bin_minutes / 60.0, 4),
            "first_red_at": _iso(red["bin_start"].iloc[0]) if not red.empty else None,
        })
    return sorted(
        rankings,
        key=lambda row: (-row["peak_risk"], -row["time_above_red_hours"], row["case_id"]),
    )


def time_to_detection(events: pd.DataFrame, timeline: pd.DataFrame) -> List[Dict[str, Any]]:
    results = []
    for case_id, group in timeline.groupby("case_id", sort=True):
        red = group[group["level"] == "RED"].sort_values("bin_start")
        if red.empty:
            continue
        alert_at = pd.Timestamp(red.iloc[0]["bin_start"])
        case_events = events[events["case_id"].astype(str) == str(case_id)].copy()
        is_outcome = case_events["event_type"].isin(DEESCALATION_EVENTS) | case_events[
            "free_text"
        ].astype(str).str.contains(ADVERSE_TEXT, na=False)
        outcomes = case_events[is_outcome].sort_values("timestamp_dt")
        if outcomes.empty:
            results.append({
                "case_id": str(case_id),
                "alert_at": alert_at.isoformat(),
                "outcome_at": None,
                "outcome_type": None,
                "hours": None,
                "status": "NOT_AVAILABLE",
            })
            continue
        outcome = outcomes.iloc[0]
        outcome_at = pd.Timestamp(outcome["timestamp_dt"])
        lead = (outcome_at - alert_at).total_seconds() / 3600.0
        results.append({
            "case_id": str(case_id),
            "alert_at": alert_at.isoformat(),
            "outcome_at": outcome_at.isoformat(),
            "outcome_type": str(outcome["event_type"]),
            "hours": round(lead, 4),
            "status": "LEAD" if lead >= 0 else "LATE",
        })
    return results


def equity_stratification(events: pd.DataFrame, timeline: pd.DataFrame) -> Dict[str, Any]:
    missing = [column for column in EQUITY_FIELDS if column not in events.columns]
    if missing:
        return {
            "status": "NOT_AVAILABLE",
            "reason": f"Fixture lacks equity field(s): {', '.join(missing)}",
            "required_fields": EQUITY_FIELDS,
        }
    cases = events[["case_id", *EQUITY_FIELDS]].drop_duplicates("case_id")
    _, equity = load_saint_jude()
    analysis = equity.analyze_equity(timeline, cases)
    return {"status": "PRODUCED", "analysis": dataclasses.asdict(analysis)}


def charting_distribution(events: pd.DataFrame) -> Dict[str, Any]:
    if events.empty:
        return {"overall": {}, "by_unit": {}}
    overall = {
        str(key): int(value)
        for key, value in events["charting_mode"].value_counts().sort_index().items()
    }
    by_unit: Dict[str, Dict[str, int]] = {}
    for unit, group in events.groupby("unit", sort=True):
        by_unit[str(unit)] = {
            str(key): int(value)
            for key, value in group["charting_mode"].value_counts().sort_index().items()
        }
    return {"overall": overall, "by_unit": by_unit}


def effort_continuity(events: pd.DataFrame) -> List[Dict[str, Any]]:
    if events.empty:
        return []
    grouped = events.groupby(["unit", "system_state"], as_index=False).agg(
        effort_points=("effort_points", "sum"),
        events=("case_id", "size"),
        cases=("case_id", "nunique"),
    )
    return [
        {
            "unit": str(row["unit"]),
            "system_state": str(row["system_state"]),
            "effort_points": round(float(row["effort_points"]), 4),
            "events": int(row["events"]),
            "cases": int(row["cases"]),
        }
        for row in grouped.sort_values(["unit", "system_state"]).to_dict("records")
    ]


def build_cohort_summary(
    events: pd.DataFrame,
    timeline: pd.DataFrame,
    *,
    bin_minutes: int = 60,
) -> Dict[str, Any]:
    return {
        "unit_risk_curve": unit_risk_curve(events, timeline),
        "case_rankings": rank_cases(timeline, bin_minutes),
        "time_to_detection": time_to_detection(events, timeline),
        "equity": equity_stratification(events, timeline),
        "charting_mode_distribution": charting_distribution(events),
        "effort_continuity": effort_continuity(events),
    }
