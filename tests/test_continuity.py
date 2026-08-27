"""Acceptance surface for JUDE-CONTINUITY and Lock 4."""
from __future__ import annotations

import json
import hashlib
from pathlib import Path

import pandas as pd
import pytest

from continuity.evidence import build_continuity_packet
from continuity.mapping import (
    EFFORT_POINT_MAP,
    MAPPING_VERSION,
    UNCERTAINTY_POINT_MAP,
    score_signals,
)
from continuity.run import run_continuity
from continuity.sensitivity import (
    DEFAULT_SEED,
    DEFAULT_VARIANTS,
    run_sensitivity_sweep,
)
from continuity.schema import (
    BASE_COLUMNS,
    load_events_csv,
    load_saint_jude,
    validate_events,
)
from continuity.smoothing import RetrospectiveSmoothingDetector
from continuity.timebins import floor_timestamp, prepare_engine_events
from whitecoat.seal import verify_sealed

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "continuity" / "fixtures"


def _detect(**overrides):
    values = {
        "event_timestamp": "2024-05-08T08:00:00",
        "entered_at": "2024-05-08T13:00:01",
        "event_state": "down",
        "entered_state": "recovering",
        "free_text": "Patient stable with no acute distress",
        "uncertainty_current": 0.60,
        "uncertainty_previous": 0.40,
    }
    values.update(overrides)
    return RetrospectiveSmoothingDetector().detect(**values)


# Lock 4's six required cases, including the exact threshold boundary.
def test_smoothing_legitimate_late_entry_does_not_flag():
    assert not _detect(free_text="Late entry: paper medication record reconciled").flagged


def test_smoothing_stable_language_with_flat_uncertainty_does_not_flag():
    assert not _detect(uncertainty_current=0.40, uncertainty_previous=0.40).flagged


def test_smoothing_stable_language_with_rising_uncertainty_flags():
    decision = _detect()
    assert decision.flagged and decision.reason == "retrospective_smoothing"


def test_smoothing_entry_during_outage_does_not_flag():
    assert not _detect(entered_state="down").flagged


def test_smoothing_missing_entered_at_does_not_flag_or_crash():
    decision = _detect(entered_at=None)
    assert not decision.flagged and decision.reason == "missing_timestamp"


def test_smoothing_exactly_at_four_hour_boundary_does_not_flag():
    decision = _detect(entered_at="2024-05-08T12:00:00")
    assert not decision.flagged and decision.reason == "lag_not_over_threshold"


def test_smoothing_one_second_over_boundary_can_flag():
    assert _detect(entered_at="2024-05-08T12:00:01").flagged


def test_smoothing_reuses_saint_judes_compiled_pattern():
    core, _ = load_saint_jude()
    expected = core.ContradictionDetector(core.JudeConfig()).pattern.pattern
    assert RetrospectiveSmoothingDetector().pattern.pattern == expected


def test_saint_jude_import_contract_uses_an_unmodified_released_copy():
    core, _ = load_saint_jude()
    resolved = Path(core.__file__).resolve()
    assert resolved in {
        Path.home() / "saint_jude" / "jude_core.py",
        ROOT / "vendor" / "saint_jude" / "jude_core.py",
    }
    assert hashlib.sha256(resolved.read_bytes()).hexdigest() == (
        "a5d9e764d1bf759cc166c6eb77ebbaa3d661aa1c88c67d5c1f99d99027c0920c"
    )
    assert not (ROOT / "continuity" / "jude_core.py").exists()


def test_multi_hour_research_bins_are_floored_in_the_adapter_not_the_core():
    events = load_events_csv(FIXTURES / "SYNTHETIC_outage_drift.csv").iloc[[24, 27]].copy()
    prepared = prepare_engine_events(events, 240)
    assert prepared["timestamp"].tolist() == [
        "2024-05-31T04:00:00",
        "2024-05-31T08:00:00",
    ]
    assert floor_timestamp("2024-05-31T23:45:00", 720) == pd.Timestamp(
        "2024-05-31T12:00:00"
    )


def test_missing_saint_jude_path_fails_loudly(monkeypatch, tmp_path):
    monkeypatch.setenv("SAINT_JUDE_PATH", str(tmp_path))
    with pytest.raises(RuntimeError, match="Set SAINT_JUDE_PATH"):
        load_saint_jude()


def test_schema_is_backward_compatible_with_plain_saint_jude_csv():
    raw = load_events_csv(FIXTURES / "SYNTHETIC_control_normal_ops.csv")
    plain = validate_events(raw[BASE_COLUMNS])
    assert set(plain["system_state"]) == {"up"}
    assert set(plain["charting_mode"]) == {"electronic"}
    assert plain["entered_at_dt"].isna().all()


@pytest.mark.parametrize(
    ("column", "value", "message"),
    [
        ("system_state", "offline-ish", "Invalid system_state"),
        ("charting_mode", "fax", "Invalid charting_mode"),
        ("event_type", "billing", "Invalid event_type"),
    ],
)
def test_schema_rejects_uncontrolled_values(column, value, message):
    frame = load_events_csv(FIXTURES / "SYNTHETIC_control_normal_ops.csv").head(1)
    frame.loc[frame.index[0], column] = value
    with pytest.raises(ValueError, match=message):
        validate_events(frame)


def test_mapping_is_versioned_and_covers_all_named_physical_signatures():
    assert MAPPING_VERSION == "JUDE-CONTINUITY-MAP-1.0"
    assert len(EFFORT_POINT_MAP) == 8
    assert len(UNCERTAINTY_POINT_MAP) == 8
    assert all(isinstance(points, int) and points > 0 for points in EFFORT_POINT_MAP.values())
    assert all(isinstance(points, int) and points > 0 for points in UNCERTAINTY_POINT_MAP.values())


def test_mapping_scores_named_signals_deterministically():
    assert score_signals(
        "paper_order_form_filed|verbal_readback_documented",
        "allergy_list_unverifiable|central_telemetry_not_visible",
    ) == (3, 6)


def test_mapping_rejects_unknown_signals():
    with pytest.raises(ValueError, match="Unknown downtime mapping"):
        score_signals("magic_effort", None)


@pytest.fixture(scope="module")
def fixture_runs(tmp_path_factory):
    destination = tmp_path_factory.mktemp("continuity-runs")
    results = {}
    for filename in [
        "SYNTHETIC_control_normal_ops.csv",
        "SYNTHETIC_outage_managed.csv",
        "SYNTHETIC_outage_drift.csv",
    ]:
        results[filename] = run_continuity(
            FIXTURES / filename, destination / filename.removesuffix(".csv"), quiet=True
        )
    return results


@pytest.mark.parametrize(
    "filename",
    [
        "SYNTHETIC_control_normal_ops.csv",
        "SYNTHETIC_outage_managed.csv",
        "SYNTHETIC_outage_drift.csv",
    ],
)
def test_every_fixture_is_labeled_synthetic_in_file_and_case_id(filename):
    path = FIXTURES / filename
    assert "SYNTHETIC" in path.read_text(encoding="utf-8").splitlines()[0]
    events = load_events_csv(path)
    assert events["case_id"].str.startswith("SYNTHETIC").all()
    assert events["free_text"].str.contains("SYNTHETIC").all()


@pytest.mark.parametrize(
    "filename",
    [
        "SYNTHETIC_control_normal_ops.csv",
        "SYNTHETIC_outage_managed.csv",
        "SYNTHETIC_outage_drift.csv",
    ],
)
def test_every_fixture_spans_thirty_calendar_days(filename):
    events = load_events_csv(FIXTURES / filename)
    assert (events["timestamp_dt"].max() - events["timestamp_dt"].min()).days == 29


def test_control_fixture_has_zero_red(fixture_runs):
    packet = fixture_runs["SYNTHETIC_control_normal_ops.csv"]["payload"]["packet"]
    assert packet["red_bins"] == 0


def test_managed_fixture_has_yellow_but_no_red(fixture_runs):
    packet = fixture_runs["SYNTHETIC_outage_managed.csv"]["payload"]["packet"]
    assert packet["yellow_bins"] >= 1
    assert packet["red_bins"] == 0


def test_managed_fixture_has_fewer_red_bins_than_drift(fixture_runs):
    managed = fixture_runs["SYNTHETIC_outage_managed.csv"]["payload"]["packet"]
    drift = fixture_runs["SYNTHETIC_outage_drift.csv"]["payload"]["packet"]
    assert managed["red_bins"] < drift["red_bins"]


def test_drift_fixture_flags_smoothing_and_red_before_adverse_event(fixture_runs):
    sealed = fixture_runs["SYNTHETIC_outage_drift.csv"]
    packet = sealed["payload"]["packet"]
    metrics = sealed["payload"]["cohort"]["time_to_detection"]
    assert packet["retrospective_smoothing_flags"] >= 1
    assert packet["red_bins"] >= 1
    assert metrics and all(metric["hours"] is not None for metric in metrics)
    assert all(metric["status"] == "LEAD" and metric["hours"] > 0 for metric in metrics)


def test_equity_stratification_produces_output_for_all_fixtures(fixture_runs):
    for sealed in fixture_runs.values():
        assert sealed["payload"]["cohort"]["equity"]["status"] == "PRODUCED"


def test_continuity_seals_verify_and_mapping_version_is_bound(fixture_runs):
    for sealed in fixture_runs.values():
        assert verify_sealed(sealed)
        assert sealed["inputs_snapshot"]["mapping_version"] == MAPPING_VERSION


def test_empty_continuity_run_asserts_no_joint_commission_domain():
    packet = build_continuity_packet(
        "Empty Health", pd.DataFrame(), pd.DataFrame(), {}, [], []
    )
    assert packet["controls_satisfied"] == 0
    assert all(row["status"] == "NOT_ESTABLISHED" for row in packet["control_assertions"])


def test_run_writes_auditable_artifacts(fixture_runs, tmp_path):
    run_continuity(
        FIXTURES / "SYNTHETIC_control_normal_ops.csv", tmp_path, quiet=True
    )
    expected = {
        "continuity_evidence_packet.json",
        "continuity_risk_timeline.csv",
        "continuity_report.html",
    }
    assert expected.issubset({path.name for path in tmp_path.iterdir()})
    sealed = json.loads((tmp_path / "continuity_evidence_packet.json").read_text())
    assert verify_sealed(sealed)


def test_synthetic_sensitivity_sweep_is_reproducible_and_publishes_misses():
    first = run_sensitivity_sweep(FIXTURES / "SYNTHETIC_outage_drift.csv")
    second = run_sensitivity_sweep(FIXTURES / "SYNTHETIC_outage_drift.csv")
    assert first == second
    assert first["seed"] == DEFAULT_SEED
    assert first["variant_count"] == DEFAULT_VARIANTS == 20
    assert first["detected_variants"] == 14
    assert first["non_detected_variants"] == 6
    assert first["lead_hours"] == {
        "population": "detected variants only",
        "median": 7.0,
        "minimum": 3.0,
        "maximum": 9.0,
    }
    assert first["peak_risk"]["minimum"] < 0.65 < first["peak_risk"]["maximum"]
    assert all(
        row["variant_id"].startswith("SYNTHETIC_SENS_")
        for row in first["variants"]
    )
