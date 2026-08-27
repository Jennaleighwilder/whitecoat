"""Versioned translation from downtime observations to Saint Jude points."""
from __future__ import annotations

from typing import Iterable, Mapping, Tuple

import pandas as pd

MAPPING_VERSION = "JUDE-CONTINUITY-MAP-1.0"

# Each value is deliberately inspectable. Sites may version a local mapping,
# but a sealed run must name the exact version used.
EFFORT_POINT_MAP = {
    "paper_order_form_filed": 2,
    "manual_vitals_recorded": 1,
    "physician_reassessment_documented": 2,
    "consult_obtained": 2,
    "medication_administration_recorded": 1,
    "specimen_sent": 1,
    "runner_dispatched": 1,
    "verbal_readback_documented": 1,
}

UNCERTAINTY_POINT_MAP = {
    "result_pending_no_retrieval_path": 2,
    "pacs_unavailable_completed_study": 2,
    "prior_records_inaccessible": 2,
    "allergy_list_unverifiable": 3,
    "central_telemetry_not_visible": 3,
    "active_alarm_no_acknowledgement": 3,
    "medication_reconciliation_unverified": 2,
    "admission_history_unavailable": 2,
}


def _split_signals(value: object) -> list[str]:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return []
    if isinstance(value, str):
        return [part.strip() for part in value.split("|") if part.strip()]
    if isinstance(value, Iterable):
        return [str(part).strip() for part in value if str(part).strip()]
    raise TypeError("continuity signals must be a pipe-delimited string or iterable")


def score_signals(
    effort_signals: object = None,
    uncertainty_signals: object = None,
) -> Tuple[int, int]:
    """Translate named physical observations to `(effort, uncertainty)` points."""
    effort_names = _split_signals(effort_signals)
    uncertainty_names = _split_signals(uncertainty_signals)
    unknown_effort = sorted(set(effort_names) - EFFORT_POINT_MAP.keys())
    unknown_uncertainty = sorted(set(uncertainty_names) - UNCERTAINTY_POINT_MAP.keys())
    if unknown_effort or unknown_uncertainty:
        unknown = unknown_effort + unknown_uncertainty
        raise ValueError(f"Unknown downtime mapping signal(s): {', '.join(unknown)}")
    return (
        sum(EFFORT_POINT_MAP[name] for name in effort_names),
        sum(UNCERTAINTY_POINT_MAP[name] for name in uncertainty_names),
    )


def apply_downtime_mapping(events: pd.DataFrame) -> pd.DataFrame:
    """Populate points from optional named-signal columns, preserving explicit points."""
    df = events.copy()
    if "effort_signals" not in df.columns and "uncertainty_signals" not in df.columns:
        return df
    for idx, row in df.iterrows():
        effort, uncertainty = score_signals(
            row.get("effort_signals"), row.get("uncertainty_signals")
        )
        df.loc[idx, "effort_points"] = float(row["effort_points"]) + effort
        df.loc[idx, "uncertainty_points"] = (
            float(row["uncertainty_points"]) + uncertainty
        )
    return df

