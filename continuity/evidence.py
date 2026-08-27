"""Joint Commission-shaped, fact-bound continuity evidence packet."""
from __future__ import annotations

import dataclasses
from typing import Any, Dict, List

import pandas as pd

from .schema import load_saint_jude

DOMAINS = [
    {
        "id": "JC-CRR-D1",
        "domain": "1 · Safe care during disruption",
        "fact": "safe_care_during_disruption_measured",
        "evidence": "Per-unit risk curve, RED case list, and time above threshold",
    },
    {
        "id": "JC-CRR-D2",
        "domain": "2 · Clinical/operational/leadership coordination",
        "fact": "deescalation_governance_recorded",
        "evidence": "De-escalation gate blocks and attributable override scars",
    },
    {
        "id": "JC-CRR-D3",
        "domain": "3 · Staff preparedness",
        "fact": "downtime_work_recorded",
        "evidence": "Charting-mode distribution and effort continuity by unit",
    },
    {
        "id": "JC-CRR-D4",
        "domain": "4 · Risks to clinical continuity",
        "fact": "continuity_risks_measured",
        "evidence": "Retrospective smoothing, silence gaps, and uncertainty at restore",
    },
]


def _recent_events(events: pd.DataFrame, case_id: str, at: pd.Timestamp) -> List[Dict[str, Any]]:
    recent = events[
        (events["case_id"].astype(str) == str(case_id)) &
        (events["timestamp_dt"] <= at)
    ].sort_values("timestamp_dt").tail(10)
    return [
        {
            "timestamp": pd.Timestamp(row["timestamp_dt"]).isoformat(),
            "event_type": str(row["event_type"]),
            "text": str(row.get("free_text", ""))[:240],
            "system_state": str(row["system_state"]),
            "charting_mode": str(row["charting_mode"]),
        }
        for _, row in recent.iterrows()
    ]


def build_red_evidence_packets(
    events: pd.DataFrame,
    timeline: pd.DataFrame,
) -> List[Dict[str, Any]]:
    """Reuse Saint Jude's EvidencePacket fields and extend the flag set with RS."""
    core, _ = load_saint_jude()
    packets = []
    for _, row in timeline[timeline["level"] == "RED"].iterrows():
        at = pd.Timestamp(row["bin_start"])
        packet = core.EvidencePacket(
            case_id=str(row["case_id"]),
            trigger_time=at.to_pydatetime(),
            risk=float(row["R_t"]),
            uncertainty=float(row["U_t"]),
            effort=float(row["E_t"]),
            drift=float(row["S_t"]),
            jude_flags={
                "po": int(row["po_flag"]),
                "nc": int(row["nc_flag"]),
                "tc": int(row["tc_flag"]),
                "ld": int(row["ld_flag"]),
                "qw": int(row["qw_flag"]),
                "rs": int(row.get("rs_flag", 0)),
            },
            recent_events=_recent_events(events, str(row["case_id"]), at),
        )
        shaped = dataclasses.asdict(packet)
        shaped["trigger_time"] = at.isoformat()
        shaped["risk"] = round(float(shaped["risk"]), 6)
        shaped["uncertainty"] = round(float(shaped["uncertainty"]), 6)
        shaped["effort"] = round(float(shaped["effort"]), 6)
        shaped["drift"] = round(float(shaped["drift"]), 6)
        shaped["outage_frame"] = {
            "system_state": "downtime_window",
            "retrospective_smoothing": bool(row.get("rs_flag", 0)),
        }
        packets.append(shaped)
    return packets


def _unresolved_at_restore(events: pd.DataFrame, timeline: pd.DataFrame) -> int:
    if events.empty or timeline.empty:
        return 0
    restored = events[events["system_state"].isin(["recovering", "up"])]
    if restored.empty:
        return 0
    restore_at = pd.Timestamp(restored["timestamp_dt"].min())
    rows = timeline[pd.to_datetime(timeline["bin_start"]) >= restore_at.floor("h")]
    return int((rows["U_t"] >= 0.40).sum())


def build_continuity_packet(
    organization: str,
    events: pd.DataFrame,
    timeline: pd.DataFrame,
    cohort: Dict[str, Any],
    rs_flags: List[Dict[str, Any]],
    deescalation_blocks: List[Dict[str, Any]],
    override_scars: List[Dict[str, Any]] | None = None,
) -> Dict[str, Any]:
    override_scars = override_scars or []
    run_present = not events.empty and not timeline.empty
    facts = {
        "safe_care_during_disruption_measured": run_present and bool(
            cohort.get("unit_risk_curve")
        ) and "case_rankings" in cohort,
        "deescalation_governance_recorded": run_present and bool(
            deescalation_blocks or override_scars
        ),
        "downtime_work_recorded": run_present and bool(
            cohort.get("charting_mode_distribution", {}).get("overall")
        ) and bool(cohort.get("effort_continuity")),
        "continuity_risks_measured": run_present and "rs_flag" in timeline.columns,
    }
    assertions = [
        {
            "control_id": domain["id"],
            "domain": domain["domain"],
            "evidence": domain["evidence"],
            "evidence_fact": domain["fact"],
            "status": "SATISFIED" if facts[domain["fact"]] else "NOT_ESTABLISHED",
        }
        for domain in DOMAINS
    ]
    red_packets = build_red_evidence_packets(events, timeline) if run_present else []
    return {
        "organization": organization,
        "status": "SYNTHETIC_FIXTURE_VALIDATION — NOT CLINICALLY VALIDATED",
        "cases": int(events["case_id"].nunique()) if run_present else 0,
        "time_bins": int(len(timeline)),
        "red_bins": int((timeline["level"] == "RED").sum()) if run_present else 0,
        "yellow_bins": int((timeline["level"] == "YELLOW").sum()) if run_present else 0,
        "retrospective_smoothing_flags": len(rs_flags),
        "silence_gap_bins": int(timeline["qw_flag"].sum()) if run_present else 0,
        "unresolved_uncertainty_bins_at_restore": _unresolved_at_restore(events, timeline),
        "deescalation_blocks": deescalation_blocks,
        "override_scars": override_scars,
        "facts_established": facts,
        "control_assertions": assertions,
        "controls_satisfied": sum(a["status"] == "SATISFIED" for a in assertions),
        "controls_total": len(assertions),
        "red_evidence_packets": red_packets,
    }
