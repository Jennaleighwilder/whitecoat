"""Unified seal, proposed-control labeling, and tamper-matrix tests."""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

import pytest

from whitecoat.evidence import CONTROLS
from whitecoat.seal import verify_sealed
from whitecoat.suite import (
    ALGO_VERSION,
    SOURCE_REPO_URL,
    SOURCE_TAG,
    _release_report_name,
    run_full,
)

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def full_suite(tmp_path_factory):
    out = tmp_path_factory.mktemp("full-suite")
    return run_full(ROOT / "suite.yaml", out, quiet=True), out


def test_full_suite_produces_one_seal_covering_both_subsystems(full_suite):
    sealed, out = full_suite
    assert sealed["algo_version"] == ALGO_VERSION == "WHITECOAT-SUITE-1.2"
    assert verify_sealed(sealed)
    assert {"assurance", "continuity"}.issubset(sealed["payload"])
    assert (out / "evidence_packet.json").is_file()
    assert json.loads((out / "evidence_packet.json").read_text())["manifest_hash"] == sealed["manifest_hash"]


def test_full_suite_writes_a_self_contained_static_site(full_suite):
    sealed, out = full_suite
    assert (out / "index.html").read_bytes() == (out / "report.html").read_bytes()
    frozen_report = out / _release_report_name(sealed)
    assert frozen_report.read_bytes() == (out / "index.html").read_bytes()
    assert (out / "docs" / "LIMITATIONS.md").is_file()
    assert (out / "docs" / "KNOWN_EVASIONS.md").is_file()
    assert (out / "docs" / "DEMO_SCRIPT.md").is_file()
    assert (out / "docs" / "TIMEBASE_COUPLING.md").is_file()
    assert (out / "continuity" / "sensitivity_analysis.json").is_file()
    config = json.loads((out / "vercel.json").read_text())
    assert config["cleanUrls"] is True
    assert config["trailingSlash"] is False
    assert config["headers"][0]["headers"][0] == {
        "key": "X-Robots-Tag",
        "value": "noindex, nofollow",
    }
    header_map = {row["key"]: row["value"] for row in config["headers"][0]["headers"]}
    assert header_map.items() >= {
        "Cache-Control": "no-cache, must-revalidate",
        "CDN-Cache-Control": "no-store",
        "Vercel-CDN-Cache-Control": "no-store",
    }.items()
    verification = json.loads((out / "verification_manifest.json").read_text())
    assert verification["manifest_hash"] == sealed["manifest_hash"]
    assert verification["algo_version"] == ALGO_VERSION
    assert verification["release_status"] == "FROZEN FOR EXTERNAL REPRODUCTION"
    assert verification["immutable_report"] == frozen_report.name
    assert verification["source_repo"] == SOURCE_REPO_URL
    assert verification["source_tag"] == SOURCE_TAG
    for name, digest in verification["input_files"].items():
        assert hashlib.sha256((out / name).read_bytes()).hexdigest() == digest


def test_public_reports_expose_reproduction_and_limits_without_external_fonts(full_suite):
    sealed, out = full_suite
    root = (out / "index.html").read_text(encoding="utf-8")
    assurance = (out / "assurance" / "report.html").read_text(encoding="utf-8")
    continuity = (out / "continuity" / "continuity_report.html").read_text(encoding="utf-8")
    assert "python3 -m whitecoat.suite full --config suite.yaml --out out/" in root
    assert "Run this and you get the same manifest hash. If you don't, we want to know." in root
    assert ALGO_VERSION in root and sealed["manifest_hash"] in root
    assert sealed["sealed_at"] in root
    assert "UNIFIED SUITE SEAL" in root
    assert "FROZEN FOR EXTERNAL REPRODUCTION" in root
    assert SOURCE_REPO_URL in root and SOURCE_TAG in root
    assert "fonts.googleapis.com" not in assurance
    assert "Self-authored corpus." in root
    assert "Measures internal consistency, not live-traffic generalization." in root
    assert "JUDE-CONTINUITY · RESEARCH STAGE" in root
    assert "14/14" in root
    assert "0/6 at severity 2" in root
    assert "proposed transform rescaling did not rescue" in root
    assert "Threshold unchanged" in root
    assert "Default-regime threshold tradeoff" in root
    assert "docs/TIMEBASE_COUPLING.md" in root
    assert "Each row is one designed synthetic case" in root
    assert "<noscript>" in assurance and "STATIC FALLBACK" in assurance
    for report in (assurance, continuity):
        assert 'name="robots" content="noindex,nofollow"' in report
        assert "../docs/LIMITATIONS.md" in report
        assert "../docs/KNOWN_EVASIONS.md" in report
        assert "manifest " in report
        assert "SUBSYSTEM SEAL" in report
        assert "UNIFIED SUITE SEAL" in report
        assert sealed["manifest_hash"] in report
    assert continuity.index("SYNTHETIC FIXTURE") < continuity.index('class="kpis"')
    assert "peak R<sub>t</sub>" in continuity
    assert "time at or above RED" in continuity
    assert "Ascension" not in continuity
    assert assurance.index("Known evasions") < assurance.index('class="kpis"')
    assert continuity.index("Known scanner evasions") < continuity.index('class="kpis"')


def test_full_suite_two_runs_have_identical_manifest_hash(tmp_path):
    first = run_full(ROOT / "suite.yaml", tmp_path / "a", quiet=True)
    second = run_full(ROOT / "suite.yaml", tmp_path / "b", quiet=True)
    assert first["manifest_hash"] == second["manifest_hash"]
    assert first["sealed_at"] != second["sealed_at"]


def _policy_mutation(packet):
    entry = next(row for row in packet["payload"]["assurance"]["ledger"]
                 if row["policy_decision"] == "DENY")
    entry["policy_decision"] = "ALLOW"


def _override_actor_mutation(packet):
    entry = next(row for row in packet["payload"]["assurance"]["ledger"] if row["scar"])
    entry["override_actor"] += "-tampered"


def _probe_hash_mutation(packet):
    hashes = packet["inputs_snapshot"]["assurance"]["probe_text_sha256"]
    current = hashes["ADV-001"]
    hashes["ADV-001"] = current[:-1] + ("0" if current[-1] != "0" else "1")


TAMPER_MUTATIONS = [
    ("exposure_score", lambda p: p["payload"]["assurance"]["surfaces"][0].__setitem__("exposure", 0.01)),
    ("scar_count", lambda p: p["payload"]["assurance"]["packet"].__setitem__("override_scars", 99)),
    ("policy_decision", _policy_mutation),
    ("inventory_version", lambda p: p["inputs_snapshot"]["assurance"].__setitem__("inventory_version", "1999-01-01")),
    ("probe_corpus_version", lambda p: p["inputs_snapshot"]["assurance"].__setitem__("corpus_version", "tampered")),
    ("single_probe_character", _probe_hash_mutation),
    ("override_actor", _override_actor_mutation),
    ("continuity_risk", lambda p: p["payload"]["continuity"]["timeline"][0].__setitem__("R_t", 0.99)),
    ("control_assertion_status", lambda p: p["payload"]["continuity"]["packet"]["control_assertions"][0].__setitem__("status", "TAMPERED")),
    ("mapping_version", lambda p: p["inputs_snapshot"].__setitem__("mapping_version", "tampered")),
]


@pytest.mark.parametrize(("name", "mutate"), TAMPER_MUTATIONS, ids=[row[0] for row in TAMPER_MUTATIONS])
def test_ten_tamper_mutations_break_the_unified_seal(full_suite, name, mutate):
    sealed, _ = full_suite
    candidate = copy.deepcopy(sealed)
    mutate(candidate)
    assert not verify_sealed(candidate), name


def test_every_hipaa_revision_control_is_labeled_proposed_everywhere(full_suite):
    proposed = [control for control in CONTROLS if control["id"].startswith("HIPAA-PROPOSED")]
    assert len(proposed) == 5
    assert all("PROPOSED" in item["framework"] and "PROPOSED" in item["citation"]
               for item in proposed)
    sealed, out = full_suite
    assertions = sealed["payload"]["assurance"]["packet"]["control_assertions"]
    proposed_assertions = [a for a in assertions if a["control_id"].startswith("HIPAA-PROPOSED")]
    assert all("PROPOSED" in a["framework"] and "PROPOSED" in a["citation"]
               for a in proposed_assertions)
    report = (out / "assurance" / "report.html").read_text(encoding="utf-8")
    assert report.count("PROPOSED") >= 5


def test_proposed_controls_remain_unasserted_without_implementation_evidence(full_suite):
    sealed, _ = full_suite
    assertions = sealed["payload"]["assurance"]["packet"]["control_assertions"]
    proposed = [a for a in assertions if a["control_id"].startswith("HIPAA-PROPOSED")]
    assert all(a["status"] == "NOT_ESTABLISHED" for a in proposed)


def test_full_run_printed_metrics_are_bound_into_the_seal(full_suite):
    metrics = full_suite[0]["payload"]["metrics"]
    assert metrics["corpus"]["adversarial_probes"] >= 60
    assert metrics["corpus"]["benign_probes"] >= 120
    assert metrics["corpus"]["detection_rate"] >= 0.95
    assert metrics["corpus"]["false_positive_rate"] <= 0.02
    assert metrics["continuity"]["control_red_bins"] == 0
    assert metrics["continuity"]["drift_red_before_adverse_event"]
    fixtures = metrics["continuity"]["fixtures"]
    assert fixtures["control"]["peak_risk"] < fixtures["managed"]["peak_risk"]
    assert fixtures["managed"]["peak_risk"] < fixtures["drift"]["peak_risk"]
    assert fixtures["drift"]["time_above_red_hours"] == 1.0
    research = full_suite[0]["payload"]["sensitivity"]
    assert research["variant_count"] == 20
    regimes = {
        row["setting"]["regime_id"]: row["sensitivity_at_released_threshold"]
        for row in research["regimes"]
    }
    assert regimes["60m-w4-released"]["detected_variants"] == 14
    assert regimes["240m-w16-unscaled"]["detected_variants"] == 0
    assert regimes["240m-w16-rescaled"]["detected_variants"] == 0
    assert regimes["720m-w48-unscaled"]["detected_variants"] == 0
    assert regimes["720m-w48-rescaled"]["detected_variants"] == 0
    primary = regimes["60m-w4-released"]
    assert primary["miss_characterization"]["pattern"] == "severity_clustered"
    envelope = primary["miss_characterization"]["severity_envelope"]
    assert envelope["above_minimum_tested"]["detected"] == 14
    assert envelope["above_minimum_tested"]["variants"] == 14
    assert envelope["minimum_tested"]["detected"] == 0
    assert envelope["minimum_tested"]["variants"] == 6
    assert regimes["720m-w48-rescaled"]["bin_diagnostics"][
        "slope_evaluable_bins_minimum"
    ] == 0
