"""Run JUDE-CONTINUITY over one cyber downtime window."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
from typing import Any, Dict, Iterable, Tuple

import pandas as pd

from whitecoat.seal import seal, verify_sealed

from .cohort import build_cohort_summary
from .evidence import build_continuity_packet
from .mapping import MAPPING_VERSION, apply_downtime_mapping
from .report import render_html
from .research_report import compact_research
from .schema import BASE_COLUMNS, EXTENDED_COLUMNS, load_events_csv, load_saint_jude
from .smoothing import apply_retrospective_smoothing
from .timebins import floor_timestamp, process_with_saint_jude

ALGO_VERSION = "JUDE-CONTINUITY-1.2"


def _jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    if hasattr(value, "item") and callable(value.item):
        return _jsonable(value.item())
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    return value


def timeline_records(timeline: pd.DataFrame) -> list[dict[str, Any]]:
    return [_jsonable(row) for row in timeline.to_dict("records")]


def _find_deescalation_blocks(
    events: pd.DataFrame,
    timeline: pd.DataFrame,
    *,
    bin_minutes: int,
) -> list[dict[str, Any]]:
    core, _ = load_saint_jude()
    gate = core.DeescalationGate()
    cfg = core.JudeConfig(bin_minutes=bin_minutes)
    lookup = {
        (str(row["case_id"]), pd.Timestamp(row["bin_start"])): float(row["U_t"])
        for _, row in timeline.iterrows()
    }
    blocks = []
    for _, event in events.iterrows():
        gate_event = "transfer_down" if event["event_type"] == "transfer" else event["event_type"]
        if gate_event not in gate.DEESCALATION_EVENTS:
            continue
        at = pd.Timestamp(event["timestamp_dt"])
        bin_start = floor_timestamp(at, bin_minutes)
        uncertainty = lookup.get((str(event["case_id"]), bin_start), 0.0)
        if gate.is_blocked(gate_event, uncertainty, cfg):
            blocks.append({
                "case_id": str(event["case_id"]),
                "timestamp": at.isoformat(),
                "event_type": str(event["event_type"]),
                "uncertainty": round(float(uncertainty), 6),
                "policy_decision": "BLOCK",
                "reason": "Unresolved uncertainty exceeded the Saint Jude de-escalation gate",
            })
    return blocks


def _filter_window(
    events: pd.DataFrame,
    window: Tuple[str, str] | None,
) -> pd.DataFrame:
    if not window:
        return events
    start, end = pd.to_datetime(window[0]), pd.to_datetime(window[1])
    if end < start:
        raise ValueError("continuity window end must be on or after start")
    selected = events[(events["timestamp_dt"] >= start) & (events["timestamp_dt"] <= end)]
    if selected.empty:
        raise ValueError("continuity window contains no events")
    return selected.reset_index(drop=True)


def run_continuity(
    events_path: str | os.PathLike[str],
    out_dir: str | os.PathLike[str],
    *,
    window: Tuple[str, str] | None = None,
    organization: str = "Synthetic Health System",
    bin_minutes: int = 60,
    lag_threshold_hours: float = 4.0,
    research: Dict[str, Any] | None = None,
    quiet: bool = False,
) -> Dict[str, Any]:
    source = Path(events_path)
    if not source.is_file():
        raise FileNotFoundError(f"Continuity event file not found: {source}")
    events = _filter_window(load_events_csv(source), window)
    events = apply_downtime_mapping(events)
    core, _ = load_saint_jude()
    config = core.JudeConfig(bin_minutes=bin_minutes)
    base_timeline, _ = process_with_saint_jude(core, events, config)
    timeline, rs_flags = apply_retrospective_smoothing(
        events,
        base_timeline,
        bin_minutes=bin_minutes,
        lag_threshold_hours=lag_threshold_hours,
    )
    blocks = _find_deescalation_blocks(events, timeline, bin_minutes=bin_minutes)
    cohort = build_cohort_summary(events, timeline, bin_minutes=bin_minutes)
    packet = build_continuity_packet(
        organization, events, timeline, cohort, rs_flags, blocks
    )

    report_research = compact_research(research) if research else None
    inputs = {
        "event_file_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "mapping_version": MAPPING_VERSION,
        "schema_columns": BASE_COLUMNS + EXTENDED_COLUMNS,
        "bin_minutes": bin_minutes,
        "lag_threshold_hours": lag_threshold_hours,
        "window": list(window) if window else None,
        "research_version": (
            report_research.get("sensitivity_version") if report_research else None
        ),
    }
    outputs = {
        "packet": packet,
        "cohort": cohort,
        "retrospective_smoothing": rs_flags,
        "timeline": timeline_records(timeline),
    }
    if report_research is not None:
        outputs["research"] = report_research
    sealed = seal(_jsonable(inputs), _jsonable(outputs), algo_version=ALGO_VERSION)

    destination = Path(out_dir)
    destination.mkdir(parents=True, exist_ok=True)
    with (destination / "continuity_evidence_packet.json").open("w", encoding="utf-8") as handle:
        json.dump(_jsonable(sealed), handle, indent=2, sort_keys=True)
    timeline.drop(columns=["timestamp_dt", "entered_at_dt"], errors="ignore").to_csv(
        destination / "continuity_risk_timeline.csv", index=False
    )
    with (destination / "continuity_report.html").open("w", encoding="utf-8") as handle:
        handle.write(render_html(packet, cohort, sealed, research=report_research))

    if not quiet:
        time_metrics = cohort["time_to_detection"]
        print(f"JUDE-CONTINUITY — {organization}")
        print(f"  cases                    {packet['cases']}")
        print(f"  RED bins                 {packet['red_bins']}")
        print(f"  retrospective smoothing {packet['retrospective_smoothing_flags']}")
        for metric in time_metrics:
            hours = "not available" if metric["hours"] is None else f"{metric['hours']:.2f}h"
            print(f"  time-to-detection        {metric['case_id']}: {hours} ({metric['status']})")
        print(f"  equity                   {cohort['equity']['status']}")
        print(f"  mapping                  {MAPPING_VERSION}")
        print(f"  manifest_hash            {sealed['manifest_hash']}")
        print(f"  seal verifies            {verify_sealed(sealed)}")
    return sealed


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="jude-continuity")
    parser.add_argument("--events", required=True)
    parser.add_argument("--window", nargs=2, metavar=("START", "END"))
    parser.add_argument("--out", default="out")
    parser.add_argument("--organization", default="Synthetic Health System")
    parser.add_argument("--bin-minutes", type=int, default=60)
    parser.add_argument("--lag-threshold-hours", type=float, default=4.0)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)
    sealed = run_continuity(
        args.events,
        args.out,
        window=tuple(args.window) if args.window else None,
        organization=args.organization,
        bin_minutes=args.bin_minutes,
        lag_threshold_hours=args.lag_threshold_hours,
        quiet=args.quiet,
    )
    return 2 if sealed["payload"]["packet"]["red_bins"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
