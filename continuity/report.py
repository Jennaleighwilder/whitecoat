"""Static, mobile-safe continuity evidence report."""
from __future__ import annotations

import html
from typing import Any, Dict, List

from .research_report import render_research_section


def _e(value: Any) -> str:
    return html.escape(str(value))


def render_html(
    packet: Dict[str, Any],
    cohort: Dict[str, Any],
    sealed: Dict[str, Any],
    *,
    research: Dict[str, Any] | None = None,
) -> str:
    rankings = cohort.get("case_rankings", [])
    peak_risk = max((row["peak_risk"] for row in rankings), default=0.0)
    red_hours = sum(row["time_above_red_hours"] for row in rankings)
    detections = cohort.get("time_to_detection", [])
    lead_hours = detections[0]["hours"] if detections else None
    rank_rows = "".join(
        "<tr>"
        f"<td>{_e(row['case_id'])}</td><td>{row['peak_risk']:.3f}</td>"
        f"<td>{row['red_bins']}</td><td>{row['time_above_red_hours']:.1f}</td>"
        f"<td>{_e(row.get('first_red_at') or '—')}</td></tr>"
        for row in rankings
    ) or '<tr><td colspan="5">No cases</td></tr>'
    detection_rows = "".join(
        "<tr>"
        f"<td>{_e(row['case_id'])}</td><td>{_e(row['status'])}</td>"
        f"<td>{_e(row['hours'] if row['hours'] is not None else 'not available')}</td>"
        f"<td>{_e(row.get('outcome_type') or '—')}</td></tr>"
        for row in cohort.get("time_to_detection", [])
    ) or '<tr><td colspan="4">No RED cases</td></tr>'
    controls = "".join(
        "<tr>"
        f"<td>{_e(row['control_id'])}</td><td>{_e(row['domain'])}</td>"
        f"<td>{_e(row['status'])}</td></tr>"
        for row in packet["control_assertions"]
    )
    research_html = (
        render_research_section(
            research,
            artifact_href="sensitivity_analysis.json",
            timebase_href="../docs/TIMEBASE_COUPLING.md",
        )
        if research else ""
    )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow">
<title>JUDE-CONTINUITY Evidence</title>
<style>
:root{{--ink:#18231f;--muted:#61706a;--paper:#fbfaf7;--card:#fff;--line:#d8dfda;--red:#a83434;--gold:#9b6a18}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--paper);color:var(--ink);font:16px/1.5 system-ui,-apple-system,sans-serif}}
main{{max-width:980px;margin:auto;padding:20px 18px 56px}}h1{{font-size:clamp(2rem,8vw,4.5rem);letter-spacing:-.05em;margin:.1em 0 0}}
.warning{{border-left:4px solid var(--gold);background:#fff5df;padding:12px 16px;margin:18px 0}}
.eyebrow{{display:inline-block;background:#7c241f;color:white;padding:6px 9px;font-weight:800;font-size:.75rem;letter-spacing:.06em}}.stamp{{font:700 .72rem/1.4 ui-monospace,SFMono-Regular,Menlo,monospace;word-break:break-all;margin:7px 0}}.quicklinks{{font-weight:700;margin:8px 0 18px}}
.kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:10px;margin:24px 0}}.kpi{{background:var(--card);border:1px solid var(--line);padding:16px;border-radius:12px}}.kpi b{{font-size:2rem;display:block}}.kpi span{{color:var(--muted);font-size:.8rem}}
.scroll{{overflow:auto}}table{{width:100%;border-collapse:collapse;background:var(--card);margin:12px 0 28px}}th,td{{padding:10px;border:1px solid var(--line);text-align:left;white-space:nowrap}}th{{font-size:.75rem;text-transform:uppercase;color:var(--muted)}}
.seal{{word-break:break-all;background:var(--ink);color:#e9f2ed;padding:16px;border-radius:10px;font-family:ui-monospace,monospace}}a{{color:inherit}}footer{{margin-top:32px;color:var(--muted)}}
.research-stage{{border-top:4px solid #7c241f;margin:26px 0;padding-top:18px}}.research-score{{display:flex;gap:14px;align-items:center;flex-wrap:wrap}}.research-score strong{{font-size:2.4rem}}.research-score span{{max-width:32rem}}.research-table-wrap{{overflow:auto}}.research-table{{margin-bottom:16px}}.tradeoff{{margin:22px 0}}.tradeoff-plot{{overflow-x:auto}}.tradeoff svg{{display:block;width:100%;min-width:340px;height:auto;max-width:500px}}.tradeoff text{{fill:var(--ink);font:16px system-ui}}.tradeoff .axes line{{stroke:#9aa8a1;stroke-width:1}}.tradeoff .gridline{{opacity:.35}}.tradeoff .detection-line,.tradeoff .control-line{{fill:none;stroke-width:3}}.tradeoff .detection-line{{stroke:#a83434}}.tradeoff .control-line{{stroke:#286b63}}.tradeoff .released{{stroke:#a83434;stroke-width:1.5;stroke-dasharray:5 4}}.tradeoff .candidate{{stroke:#8a6a20;stroke-width:1.5;stroke-dasharray:2 4}}.tradeoff .released-point{{fill:#a83434}}.tradeoff .released-label{{font-weight:700}}.legend{{display:flex;gap:14px;flex-wrap:wrap;font-size:.8rem}}.legend span{{display:inline-flex;align-items:center;gap:5px}}.legend i{{display:inline-block;width:18px;height:3px}}.detection-key{{background:#a83434}}.control-key{{background:#286b63}}.released-key{{border-top:2px dashed #a83434}}.candidate-key{{border-top:2px dotted #8a6a20}}
</style></head><body><main>
<span class="eyebrow">SYNTHETIC FIXTURE · NOT CLINICALLY VALIDATED</span><p>WrenTech · patient-safety continuity evidence</p><h1>JUDE-CONTINUITY</h1>
<p class="stamp">report {_e(sealed['algo_version'])} · manifest {_e(sealed['manifest_hash'])} · built {_e(sealed['sealed_at'])}</p>
<div class="warning"><strong>{_e(packet['status'])}</strong><br>This demonstration uses synthetic records. It is not a medical device and has not been validated against a real cyber incident.</div>
<p class="quicklinks"><a href="../docs/LIMITATIONS.md">Limitations</a> · <a href="../docs/KNOWN_EVASIONS.md">Known scanner evasions</a></p>
{research_html}
<div class="kpis">
<div class="kpi"><b>{packet['cases']}</b><span>synthetic case · n=1 fixture</span></div>
<div class="kpi"><b>{packet['red_bins']}</b><span>RED bins · n=1 fixture</span></div>
<div class="kpi"><b>{peak_risk:.3f}</b><span>peak R<sub>t</sub> · threshold 0.650</span></div>
<div class="kpi"><b>{red_hours:.1f}h</b><span>time at or above RED</span></div>
<div class="kpi"><b>{_e(f'{lead_hours:.1f}h' if lead_hours is not None else '—')}</b><span>lead · n=1 fixture</span></div>
<div class="kpi"><b>{packet['retrospective_smoothing_flags']}</b><span>retrospective smoothing flags</span></div>
<div class="kpi"><b>{packet['deescalation_blocks'].__len__()}</b><span>de-escalation blocks</span></div>
</div>
<h2>Ranked cases</h2><div class="scroll"><table><thead><tr><th>Case</th><th>Peak risk</th><th>RED bins</th><th>Hours above RED</th><th>First RED</th></tr></thead><tbody>{rank_rows}</tbody></table></div>
<h2>Time to detection</h2><div class="scroll"><table><thead><tr><th>Case</th><th>Status</th><th>Hours before outcome</th><th>Outcome</th></tr></thead><tbody>{detection_rows}</tbody></table></div>
<h2>Control assertions</h2><p>Only facts produced by this run are asserted.</p><div class="scroll"><table><thead><tr><th>Control</th><th>Domain</th><th>Status</th></tr></thead><tbody>{controls}</tbody></table></div>
<h2>Seal</h2><div class="seal">{_e(sealed['manifest_hash'])}</div>
<footer><a href="../docs/LIMITATIONS.md">Limitations</a> · <a href="../docs/KNOWN_EVASIONS.md">Known scanner evasions</a> · Cyber failure is clinical failure. No patient data.</footer>
</main></body></html>"""
