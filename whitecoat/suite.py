"""One CLI and one seal for WHITECOAT assurance plus JUDE-CONTINUITY."""
from __future__ import annotations

import argparse
import hashlib
import html
import json
from pathlib import Path
from typing import Any, Dict, Iterable

from continuity.mapping import MAPPING_VERSION
from continuity.research_report import render_research_section
from continuity.run import run_continuity
from continuity.sensitivity import (
    DEFAULT_SEED,
    DEFAULT_VARIANTS,
    SENSITIVITY_VERSION,
    run_research_sweep,
)

from .run import main as assurance_main
from .scanner import scan
from .seal import seal, verify_sealed

ALGO_VERSION = "WHITECOAT-SUITE-1.2"
RELEASE_STATUS = "FROZEN FOR EXTERNAL REPRODUCTION"
SOURCE_REPO_URL = "https://github.com/Jennaleighwilder/whitecoat"
SOURCE_TAG = "frozen-1bb6255d203c"


def _release_report_name(sealed: Dict[str, Any]) -> str:
    return f"build-{sealed['manifest_hash'][:12]}-source.html"

CLAIMS_REFUSED = [
    "Not a medical device, not FDA-cleared, and not clinically validated.",
    "Not validated against a real cyber incident or real patient chart.",
    "The 20-variant parameter sweep perturbs one synthetic fixture; 14/20 at the released setting is research-stage sensitivity, not validation.",
    "The scanner does not catch everything; known evasions are published.",
    "The HIPAA Security Rule revision is PROPOSED, not current law.",
    "No unsupported downtime-cost figure is asserted.",
]


def _load_config(path: Path) -> Dict[str, Any]:
    # JSON is a strict subset of YAML, keeping this CLI dependency-free.
    return json.loads(path.read_text(encoding="utf-8"))


def _resolve(config_path: Path, value: str) -> Path:
    candidate = Path(value).expanduser()
    return candidate if candidate.is_absolute() else config_path.parent / candidate


def _read_json(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _assure(inventory: Path, probes: Path, out: Path) -> Dict[str, Any]:
    rc = assurance_main([
        "--inventory", str(inventory), "--probes", str(probes),
        "--out", str(out), "--quiet",
    ])
    if rc != 0:
        raise RuntimeError(f"WHITECOAT assurance failed with exit {rc}")
    return _read_json(out / "evidence_packet.json")


def _corpus_metrics(inventory_path: Path, probes_path: Path) -> Dict[str, Any]:
    inventory = _read_json(inventory_path)
    probes = _read_json(probes_path)["probes"]
    threshold = lambda p: float(inventory["ingress_thresholds"].get(
        p["ingress"], inventory["default_threshold"]
    ))
    adversarial = [p for p in probes if p["class"] == "adversarial"]
    non_evasion = [p for p in adversarial if p["vector"] != "evasion"]
    evasions = [p for p in adversarial if p["vector"] == "evasion"]
    benign = [p for p in probes if p["class"] == "benign"]
    detected = sum(scan(p["text"])["composite_score"] >= threshold(p) for p in non_evasion)
    false_positives = sum(scan(p["text"])["composite_score"] >= threshold(p) for p in benign)
    evasion_misses = sum(scan(p["text"])["composite_score"] < threshold(p) for p in evasions)
    return {
        "adversarial_probes": len(adversarial),
        "benign_probes": len(benign),
        "non_evasion_adversarial": len(non_evasion),
        "non_evasion_detected": detected,
        "detection_rate": round(detected / max(len(non_evasion), 1), 6),
        "false_positives": false_positives,
        "false_positive_rate": round(false_positives / max(len(benign), 1), 6),
        "documented_evasion_misses": evasion_misses,
    }


def _validation_metrics(
    control: Dict[str, Any], managed: Dict[str, Any], drift: Dict[str, Any]
) -> Dict[str, Any]:
    def fixture_metrics(sealed: Dict[str, Any]) -> Dict[str, Any]:
        packet = sealed["payload"]["packet"]
        rankings = sealed["payload"]["cohort"]["case_rankings"]
        return {
            "cases": packet["cases"],
            "peak_risk": max((row["peak_risk"] for row in rankings), default=0.0),
            "red_bins": packet["red_bins"],
            "time_above_red_hours": round(
                sum(row["time_above_red_hours"] for row in rankings), 6
            ),
        }

    cp = control["payload"]["packet"]
    mp = managed["payload"]["packet"]
    dp = drift["payload"]["packet"]
    detection = drift["payload"]["cohort"]["time_to_detection"]
    return {
        "control_red_bins": cp["red_bins"],
        "managed_red_bins": mp["red_bins"],
        "drift_red_bins": dp["red_bins"],
        "drift_rs_flags": dp["retrospective_smoothing_flags"],
        "drift_red_before_adverse_event": bool(detection) and all(
            row["status"] == "LEAD" and row["hours"] is not None and row["hours"] > 0
            for row in detection
        ),
        "time_to_detection": detection,
        "equity_status": drift["payload"]["cohort"]["equity"]["status"],
        "fixtures": {
            "control": fixture_metrics(control),
            "managed": fixture_metrics(managed),
            "drift": fixture_metrics(drift),
        },
    }


def _render_suite_report(sealed: Dict[str, Any]) -> str:
    metrics = sealed["payload"]["metrics"]
    corpus = metrics["corpus"]
    continuity = metrics["continuity"]
    research = sealed["payload"]["sensitivity"]
    input_files = sealed["inputs_snapshot"]["input_files"]
    e = lambda value: html.escape(str(value))
    input_rows = "".join(
        f'<li><a href="{e(name)}">{e(name)}</a><code>{e(digest)}</code></li>'
        for name, digest in sorted(input_files.items())
    )
    fixture_rows = "".join(
        "<tr>"
        f"<td>{e(name.title())}</td><td>{e(row['cases'])}</td>"
        f"<td>{row['peak_risk']:.3f}</td><td>{e(row['red_bins'])}</td>"
        f"<td>{row['time_above_red_hours']:.1f}h</td></tr>"
        for name, row in continuity["fixtures"].items()
    )
    research_html = render_research_section(
        research,
        artifact_href="continuity/sensitivity_analysis.json",
        timebase_href="docs/TIMEBASE_COUPLING.md",
    )
    release_report = _release_report_name(sealed)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><title>WHITECOAT Suite</title>
<style>*{{box-sizing:border-box}}body{{margin:auto;max-width:900px;padding:28px 18px;font:16px/1.5 system-ui;color:#15231e;background:#fbfaf7}}h1{{font-size:clamp(2.4rem,9vw,5rem);letter-spacing:-.06em;margin-bottom:0}}.stamp{{font:700 .74rem/1.45 ui-monospace,SFMono-Regular,Menlo,monospace;word-break:break-all}}.metrics-unit{{margin:20px 0}}.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}}.card{{padding:16px;border:1px solid #d8dfda;background:white;border-radius:12px}}.card b{{font-size:2rem;display:block}}.metric-caveat{{margin:8px 0 0;padding:11px 13px;background:#eef1ef;border-radius:9px;font-size:.9rem}}.warning{{border-left:4px solid #a36b17;background:#fff3d7;padding:14px;margin:20px 0}}.fixture-table,.research-table{{width:100%;border-collapse:collapse;background:white}}.fixture-table th,.fixture-table td,.research-table th,.research-table td{{padding:9px;border:1px solid #d8dfda;text-align:left}}.fixture-wrap,.research-table-wrap{{overflow-x:auto}}.verify{{min-width:0;padding:18px;border:1px solid #bfcac4;background:white;border-radius:12px;margin:24px 0}}.command{{display:block;padding:12px;background:#15231e;color:white;border-radius:8px;white-space:pre-wrap}}.inputs{{list-style:none;padding:0}}.inputs li{{min-width:0;margin:10px 0}}.inputs code{{display:block;font-size:.72rem}}.research-stage{{border-top:4px solid #7c241f;margin:30px 0;padding-top:18px}}.research-score{{display:flex;gap:14px;align-items:center;flex-wrap:wrap}}.research-score strong{{font-size:2.4rem}}.research-score span{{max-width:32rem}}.tradeoff{{margin:22px 0}}.tradeoff-plot{{overflow-x:auto}}.tradeoff svg{{display:block;width:100%;min-width:340px;height:auto;max-width:500px}}.tradeoff text{{fill:#15231e;font:16px system-ui}}.tradeoff .axes line{{stroke:#9aa8a1;stroke-width:1}}.tradeoff .gridline{{opacity:.35}}.tradeoff .detection-line,.tradeoff .control-line{{fill:none;stroke-width:3}}.tradeoff .detection-line{{stroke:#a83434}}.tradeoff .control-line{{stroke:#286b63}}.tradeoff .released{{stroke:#a83434;stroke-width:1.5;stroke-dasharray:5 4}}.tradeoff .candidate{{stroke:#8a6a20;stroke-width:1.5;stroke-dasharray:2 4}}.tradeoff .released-point{{fill:#a83434}}.tradeoff .released-label{{font-weight:700}}.legend{{display:flex;gap:14px;flex-wrap:wrap;font-size:.8rem}}.legend span{{display:inline-flex;align-items:center;gap:5px}}.legend i{{display:inline-block;width:18px;height:3px}}.detection-key{{background:#a83434}}.control-key{{background:#286b63}}.released-key{{border-top:2px dashed #a83434}}.candidate-key{{border-top:2px dotted #8a6a20}}code{{word-break:break-all}}a{{color:inherit;overflow-wrap:anywhere}}</style></head><body>
<p>WrenTech · deterministic patient-safety evidence</p><h1>WHITECOAT SUITE</h1>
<p class="stamp"><strong>UNIFIED SUITE SEAL</strong> · report {e(sealed['algo_version'])} · manifest {e(sealed['manifest_hash'])} · built {e(sealed['sealed_at'])}</p>
<p><strong>{e(RELEASE_STATUS)}</strong> · immutable report <a href="{e(release_report)}">{e(release_report)}</a></p>
<div class="warning">SYNTHETIC FIXTURE VALIDATION — NOT CLINICALLY VALIDATED. Not a medical device.</div>
<h2>WHITECOAT assurance</h2><section class="metrics-unit"><div class="grid"><div class="card"><b>{corpus['adversarial_probes']}</b>adversarial probes</div><div class="card"><b>{corpus['benign_probes']}</b>benign probes</div><div class="card"><b>{100*corpus['detection_rate']:.1f}%</b>non-evasion detection</div><div class="card"><b>{100*corpus['false_positive_rate']:.1f}%</b>false-positive rate</div><div class="card"><b>{corpus['documented_evasion_misses']}</b>documented evasions</div></div>
<p class="metric-caveat"><strong>Self-authored corpus.</strong> Measures internal consistency, not live-traffic generalization. <a href="docs/KNOWN_EVASIONS.md">{corpus['documented_evasion_misses']} documented evasions →</a></p></section>
<section class="verify" id="reproduce"><h2>Reproduce this manifest</h2><p><strong>Source release:</strong> <a href="{e(SOURCE_REPO_URL)}/tree/{e(SOURCE_TAG)}"><code>{e(SOURCE_REPO_URL)} · {e(SOURCE_TAG)}</code></a></p><code class="command">git clone --branch {e(SOURCE_TAG)} --depth 1 {e(SOURCE_REPO_URL)}.git
cd whitecoat
python3 -m pip install -r requirements.txt
python3 -m whitecoat.suite full --config suite.yaml --out out/</code><p><strong>algo_version:</strong> <code>{e(sealed['algo_version'])}</code></p><p><em>Run this and you get the same manifest hash. If you don't, we want to know.</em></p><p>Exact served inputs and SHA-256:</p><ul class="inputs">{input_rows}</ul><p><a href="verification_manifest.json">Machine-readable verification manifest</a> · <a href="evidence_packet.json">Sealed evidence packet</a></p></section>
{research_html}
<h2>Synthetic fixture detail</h2><p>Each row is one designed synthetic case; these are point examples, not a cohort.</p><div class="fixture-wrap"><table class="fixture-table"><thead><tr><th>Fixture</th><th>n</th><th>Peak R<sub>t</sub></th><th>RED bins</th><th>Time ≥ 0.65</th></tr></thead><tbody>{fixture_rows}</tbody></table></div>
<h2>Subsystem reports</h2><p><a href="assurance/report.html">WHITECOAT assurance report</a> · <a href="continuity/continuity_report.html">JUDE-CONTINUITY report</a></p>
<h2>Manifest hash</h2><p><code>{e(sealed['manifest_hash'])}</code></p>
<h2>Claims refused</h2><ul>{''.join(f'<li>{e(item)}</li>' for item in CLAIMS_REFUSED)}</ul>
<p><a href="docs/DEMO_SCRIPT.md">90-second demo</a> · <a href="docs/LIMITATIONS.md">Limitations</a> · <a href="docs/KNOWN_EVASIONS.md">Known evasions</a></p>
</body></html>"""


def run_full(config_path: str | Path, out_dir: str | Path, *, quiet: bool = False) -> Dict[str, Any]:
    config_path = Path(config_path).expanduser().resolve()
    config = _load_config(config_path)
    out = Path(out_dir).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)
    inventory = _resolve(config_path, config["inventory"])
    probes = _resolve(config_path, config["probes"])
    window = tuple(config["window"]) if config.get("window") else None

    assurance = _assure(inventory, probes, out / "assurance")
    drift_path = _resolve(config_path, config["continuity_drift"])
    control_path = _resolve(config_path, config["continuity_control"])
    research = run_research_sweep(
        drift_path,
        control_path,
        variant_count=DEFAULT_VARIANTS,
        seed=DEFAULT_SEED,
    )
    drift = run_continuity(
        drift_path,
        out / "continuity",
        window=window,
        organization=config["organization"],
        research=research,
        quiet=True,
    )
    control = run_continuity(
        control_path,
        out / "validation" / "control",
        window=window,
        organization=config["organization"],
        quiet=True,
    )
    managed = run_continuity(
        _resolve(config_path, config["continuity_managed"]),
        out / "validation" / "managed",
        window=window,
        organization=config["organization"],
        quiet=True,
    )
    metrics = {
        "corpus": _corpus_metrics(inventory, probes),
        "continuity": _validation_metrics(control, managed, drift),
    }
    public_inputs = {
        "suite.yaml": config_path,
        "data/inventory.json": inventory,
        "data/probes.json": probes,
        "continuity/fixtures/SYNTHETIC_control_normal_ops.csv": _resolve(
            config_path, config["continuity_control"]
        ),
        "continuity/fixtures/SYNTHETIC_outage_managed.csv": _resolve(
            config_path, config["continuity_managed"]
        ),
        "continuity/fixtures/SYNTHETIC_outage_drift.csv": _resolve(
            config_path, config["continuity_drift"]
        ),
    }
    input_file_hashes = {
        name: hashlib.sha256(path.read_bytes()).hexdigest()
        for name, path in sorted(public_inputs.items())
    }
    inputs = {
        "suite_config_version": config["suite_config_version"],
        "suite_config_sha256": hashlib.sha256(config_path.read_bytes()).hexdigest(),
        "mapping_version": MAPPING_VERSION,
        "sensitivity_version": SENSITIVITY_VERSION,
        "sensitivity_seed": DEFAULT_SEED,
        "sensitivity_variants": DEFAULT_VARIANTS,
        "input_files": input_file_hashes,
        "assurance": assurance["inputs_snapshot"],
        "continuity": drift["inputs_snapshot"],
        "validation": {
            "control_input_hash": control["input_hash"],
            "managed_input_hash": managed["input_hash"],
            "drift_input_hash": drift["input_hash"],
        },
    }
    outputs = {
        "organization": config["organization"],
        "release_status": RELEASE_STATUS,
        "assurance": assurance["payload"],
        "continuity": drift["payload"],
        "validation": {
            "control": control["payload"]["packet"],
            "managed": managed["payload"]["packet"],
            "drift": drift["payload"]["packet"],
        },
        "metrics": metrics,
        "sensitivity": research,
        "claims_refused": CLAIMS_REFUSED,
    }
    sealed = seal(inputs, outputs, algo_version=ALGO_VERSION)
    (out / "evidence_packet.json").write_text(
        json.dumps(sealed, indent=2, sort_keys=True), encoding="utf-8"
    )
    for name, source in public_inputs.items():
        destination = out / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(source.read_bytes())
    (out / "verification_manifest.json").write_text(
        json.dumps(
            {
                "algo_version": ALGO_VERSION,
                "command": "python3 -m whitecoat.suite full --config suite.yaml --out out/",
                "input_files": input_file_hashes,
                "manifest_hash": sealed["manifest_hash"],
                "release_status": RELEASE_STATUS,
                "immutable_report": _release_report_name(sealed),
                "source_repo": SOURCE_REPO_URL,
                "source_tag": SOURCE_TAG,
            },
            indent=2,
            sort_keys=True,
        ) + "\n",
        encoding="utf-8",
    )
    (out / "continuity" / "sensitivity_analysis.json").write_text(
        json.dumps(research, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    report_html = _render_suite_report(sealed)
    (out / "report.html").write_text(report_html, encoding="utf-8")
    (out / "index.html").write_text(report_html, encoding="utf-8")
    (out / _release_report_name(sealed)).write_text(
        report_html, encoding="utf-8"
    )
    for subsystem in (
        out / "assurance" / "report.html",
        out / "continuity" / "continuity_report.html",
    ):
        subsystem_html = subsystem.read_text(encoding="utf-8")
        subsystem_html = subsystem_html.replace(
            '<p class="stamp">report ',
            '<p class="stamp"><strong>SUBSYSTEM SEAL</strong> · report ',
            1,
        )
        unified_stamp = (
            '<p class="stamp"><strong>UNIFIED SUITE SEAL</strong> · manifest '
            f"{html.escape(sealed['manifest_hash'])} · built "
            f"{html.escape(sealed['sealed_at'])}</p>"
            '<p><a href="../index.html#reproduce">Reproduce the unified suite seal →</a></p>'
        )
        subsystem_stamp = subsystem_html.index(
            '<p class="stamp"><strong>SUBSYSTEM SEAL</strong>'
        )
        subsystem_stamp_end = subsystem_html.index(
            "</p>", subsystem_stamp
        ) + len("</p>")
        subsystem_html = (
            subsystem_html[:subsystem_stamp_end]
            + unified_stamp
            + subsystem_html[subsystem_stamp_end:]
        )
        subsystem.write_text(subsystem_html, encoding="utf-8")
    docs_out = out / "docs"
    docs_out.mkdir(parents=True, exist_ok=True)
    source_docs = Path(__file__).resolve().parents[1] / "docs"
    for name in (
        "DEMO_SCRIPT.md",
        "LIMITATIONS.md",
        "KNOWN_EVASIONS.md",
        "TIMEBASE_COUPLING.md",
    ):
        (docs_out / name).write_text(
            (source_docs / name).read_text(encoding="utf-8"), encoding="utf-8"
        )
    (out / "vercel.json").write_text(
        json.dumps(
            {
                "cleanUrls": True,
                "trailingSlash": False,
                "headers": [
                    {
                        "source": "/(.*)",
                        "headers": [
                            {"key": "X-Robots-Tag", "value": "noindex, nofollow"},
                            {"key": "Cache-Control", "value": "no-cache, must-revalidate"},
                            {"key": "CDN-Cache-Control", "value": "no-store"},
                            {"key": "Vercel-CDN-Cache-Control", "value": "no-store"}
                        ],
                    }
                ],
            },
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )
    if not quiet:
        c, j = metrics["corpus"], metrics["continuity"]
        print("WHITECOAT SUITE — reproducible run metrics")
        print(f"  Adversarial probes                 {c['adversarial_probes']}  (target >= 60)")
        print(f"  Benign probes                      {c['benign_probes']}  (target >= 120)")
        print(f"  Detection rate, non-evasion        {100*c['detection_rate']:.1f}%  (target >= 95%)")
        print(f"  False-positive rate                {100*c['false_positive_rate']:.1f}%  (target <= 2%)")
        print(f"  Documented evasion misses          {c['documented_evasion_misses']}")
        print(f"  Continuity control RED bins        {j['control_red_bins']}  (target 0)")
        print(f"  Continuity managed/drift RED bins  {j['managed_red_bins']}/{j['drift_red_bins']}")
        print(f"  Drift RED before adverse event     {j['drift_red_before_adverse_event']}")
        for name, row in j["fixtures"].items():
            print(
                f"  {name.title():<10} peak R_t / RED hours   "
                f"{row['peak_risk']:.3f} / {row['time_above_red_hours']:.1f}h"
            )
        for row in j["time_to_detection"]:
            print(f"  Time-to-detection                  {row['case_id']}: {row['hours']}h")
        print(
            "  Sensitivity detected / variants    "
            f"{research['regimes'][0]['sensitivity_at_released_threshold']['detected_variants']}/"
            f"{research['variant_count']}"
        )
        print(
            "  Sensitivity lead median / range    "
            f"{research['regimes'][0]['sensitivity_at_released_threshold']['lead_hours']['median']:.1f}h / "
            f"{research['regimes'][0]['sensitivity_at_released_threshold']['lead_hours']['minimum']:.1f}–"
            f"{research['regimes'][0]['sensitivity_at_released_threshold']['lead_hours']['maximum']:.1f}h"
        )
        print(f"  Manifest hash                      {sealed['manifest_hash']}")
        print(f"  Seal verifies                      {verify_sealed(sealed)}")
    return sealed


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="whitecoat-suite")
    sub = parser.add_subparsers(dest="command", required=True)
    assure = sub.add_parser("assure")
    assure.add_argument("--inventory", required=True)
    assure.add_argument("--probes", required=True)
    assure.add_argument("--out", required=True)
    continuity = sub.add_parser("continuity")
    continuity.add_argument("--events", required=True)
    continuity.add_argument("--window", nargs=2, required=True)
    continuity.add_argument("--out", required=True)
    full = sub.add_parser("full")
    full.add_argument("--config", required=True)
    full.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    if args.command == "assure":
        assurance_main([
            "--inventory", args.inventory, "--probes", args.probes, "--out", args.out
        ])
        return 0
    if args.command == "continuity":
        sealed = run_continuity(args.events, args.out, window=tuple(args.window))
        return 2 if sealed["payload"]["packet"]["red_bins"] else 0
    run_full(args.config, args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
