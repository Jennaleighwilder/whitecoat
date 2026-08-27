"""Shared static HTML for the JUDE-CONTINUITY research-stage findings."""
from __future__ import annotations

import html
from typing import Any, Dict


def _e(value: Any) -> str:
    return html.escape(str(value))


def compact_research(research: Dict[str, Any]) -> Dict[str, Any]:
    """Keep every displayed research value while omitting per-variant duplication."""
    compact = {key: value for key, value in research.items() if key != "regimes"}
    compact["regimes"] = []
    for regime in research["regimes"]:
        sensitivity = {
            key: value
            for key, value in regime["sensitivity_at_released_threshold"].items()
            if key != "variants"
        }
        compact["regimes"].append({
            "setting": regime["setting"],
            "control": regime["control"],
            "sensitivity_at_released_threshold": sensitivity,
            "tradeoff_curve": regime["tradeoff_curve"],
        })
    return compact


def _tradeoff_svg(regime: Dict[str, Any]) -> str:
    curve = regime["tradeoff_curve"]
    left, right, top, bottom = 56.0, 480.0, 24.0, 226.0

    def x(value: float) -> float:
        return left + (float(value) / 0.8) * (right - left)

    def y(value: float) -> float:
        return bottom - float(value) * (bottom - top)

    detection = " ".join(
        f"{x(row['threshold']):.1f},{y(row['detection_fraction']):.1f}"
        for row in curve
    )
    control = " ".join(
        f"{x(row['threshold']):.1f},{y(row['control_red_fraction']):.1f}"
        for row in curve
    )
    ticks = "".join(
        f'<line x1="{x(value):.1f}" y1="{bottom}" x2="{x(value):.1f}" y2="{bottom + 6}"/>'
        f'<text x="{x(value):.1f}" y="{bottom + 22}" text-anchor="middle">{value:.1f}</text>'
        for value in (0.0, 0.2, 0.4, 0.6, 0.8)
    )
    y_ticks = "".join(
        f'<line x1="{left - 6}" y1="{y(value):.1f}" x2="{right}" y2="{y(value):.1f}" class="gridline"/>'
        f'<text x="{left - 10}" y="{y(value) + 4:.1f}" text-anchor="end">{int(value * 100)}%</text>'
        for value in (0.0, 0.5, 1.0)
    )
    released = next(
        row for row in curve if row["threshold"] == 0.65
    )
    candidate = regime["control"]["illustrative_candidate_threshold"]
    return f"""<figure class="tradeoff">
<figcaption><strong>Default-regime threshold tradeoff</strong> · 20 drift variants against one control fixture</figcaption>
<div class="tradeoff-plot"><svg viewBox="0 0 500 286" role="img" aria-labelledby="trade-title trade-desc">
<title id="trade-title">Detection and control RED rates across thresholds</title>
<desc id="trade-desc">At the released threshold 0.65, 70 percent of drift variants detect before the outcome and zero control bins are red. The control red rate reaches zero by threshold 0.02, so this one control fixture cannot select a threshold.</desc>
<g class="axes">{y_ticks}{ticks}<line x1="{left}" y1="{top}" x2="{left}" y2="{bottom}"/><line x1="{left}" y1="{bottom}" x2="{right}" y2="{bottom}"/></g>
<line class="candidate" x1="{x(candidate):.1f}" y1="{top}" x2="{x(candidate):.1f}" y2="{bottom}"/>
<line class="released" x1="{x(0.65):.1f}" y1="{top}" x2="{x(0.65):.1f}" y2="{bottom}"/>
<polyline class="control-line" points="{control}"/>
<polyline class="detection-line" points="{detection}"/>
<circle class="released-point" cx="{x(0.65):.1f}" cy="{y(released['detection_fraction']):.1f}" r="5"/>
<text class="released-label" x="{x(0.65) - 8:.1f}" y="{y(released['detection_fraction']) - 10:.1f}" text-anchor="end">0.65 → {100 * released['detection_fraction']:.0f}% / {released['control_red_bins']} control RED</text>
<text class="axis-title" x="{(left + right) / 2:.1f}" y="278" text-anchor="middle">RED threshold</text>
<text class="axis-title" x="17" y="{(top + bottom) / 2:.1f}" text-anchor="middle" transform="rotate(-90 17 {(top + bottom) / 2:.1f})">Rate</text>
</svg></div>
<div class="legend"><span><i class="detection-key"></i>Drift detected before outcome</span><span><i class="control-key"></i>Control bins RED</span><span><i class="released-key"></i>Released 0.65</span><span><i class="candidate-key"></i>Illustrative control + margin</span></div>
</figure>"""


def render_research_section(
    research: Dict[str, Any],
    *,
    artifact_href: str,
    timebase_href: str,
) -> str:
    primary = next(
        row for row in research["regimes"]
        if row["setting"]["regime_id"] == research["primary_regime_id"]
    )
    sensitivity = primary["sensitivity_at_released_threshold"]
    misses = sensitivity["miss_characterization"]
    envelope = misses["severity_envelope"]
    regimes_by_id = {
        row["setting"]["regime_id"]: row for row in research["regimes"]
    }
    labels = {
        "60m-w4-released": "60m/w4 · released",
        "240m-w16-unscaled": "240m/w16 · unscaled",
        "240m-w16-rescaled": "240m/w16 · α,γ ÷ 4",
        "720m-w48-unscaled": "720m/w48 · unscaled",
        "720m-w48-rescaled": "720m/w48 · α,γ ÷ 12",
    }
    regime_rows = "".join(
        "<tr>"
        f"<td>{_e(labels.get(row['setting']['regime_id'], row['setting']['regime_id']))}</td>"
        f"<td>{row['setting']['lookback_hours']:.0f}h</td>"
        f"<td>{row['setting']['alpha']:.4f}</td>"
        f"<td>{row['sensitivity_at_released_threshold']['bin_diagnostics']['slope_evaluable_bins_minimum']}</td>"
        f"<td>{row['sensitivity_at_released_threshold']['detected_variants']}/"
        f"{row['sensitivity_at_released_threshold']['variant_count']}</td>"
        f"<td>{row['sensitivity_at_released_threshold']['peak_risk']['minimum']:.3f}–"
        f"{row['sensitivity_at_released_threshold']['peak_risk']['maximum']:.3f}</td>"
        f"<td>{row['control']['peak_risk']:.3f}</td></tr>"
        for row in research["regimes"]
    )
    control = primary["control"]
    first_zero = next(
        row["threshold"] for row in primary["tradeoff_curve"]
        if row["control_red_bins"] == 0
    )
    coarse_240 = regimes_by_id["240m-w16-unscaled"]
    scaled_240 = regimes_by_id["240m-w16-rescaled"]
    coarse_720 = regimes_by_id["720m-w48-unscaled"]
    scaled_720 = regimes_by_id["720m-w48-rescaled"]
    d60 = sensitivity["bin_diagnostics"]
    d240 = coarse_240["sensitivity_at_released_threshold"]["bin_diagnostics"]
    d720 = coarse_720["sensitivity_at_released_threshold"]["bin_diagnostics"]
    s240 = scaled_240["sensitivity_at_released_threshold"]
    s720 = scaled_720["sensitivity_at_released_threshold"]
    return f"""<section class="research-stage">
<h2>JUDE-CONTINUITY · RESEARCH STAGE</h2>
<p class="research-score"><strong>{envelope['above_minimum_tested']['detected']}/{envelope['above_minimum_tested']['variants']}</strong><span>detected at acute-uncertainty severity 3–4 across every sampled onset offset (−3h through +3h)</span></p>
<p><strong>{envelope['minimum_tested']['detected']}/{envelope['minimum_tested']['variants']} at severity {envelope['minimum_tested_severity']}.</strong> Overall detection is {sensitivity['detected_variants']}/{sensitivity['variant_count']} ({100 * sensitivity['detection_fraction']:.0f}%). This is an exact sampled sensitivity floor, not a validated clinical operating envelope.</p>
<p><strong>This is the finding:</strong> peak R<sub>t</sub> spans {sensitivity['peak_risk']['minimum']:.3f}–{sensitivity['peak_risk']['maximum']:.3f} around the 0.650 threshold. The default detector is threshold-sensitive, not a second perfect score.</p>
<p>{_e(misses['summary'])}</p>
<div class="research-table-wrap"><table class="research-table"><thead><tr><th>Regime</th><th>Slope lookback</th><th>α = γ</th><th>Slope-ready bins</th><th>Detected @ 0.65</th><th>Peak R<sub>t</sub> range</th><th>Control peak</th></tr></thead><tbody>{regime_rows}</tbody></table></div>
<p><strong>The proposed transform rescaling did not rescue the coarse regimes.</strong> At 240m/w16, {coarse_240['sensitivity_at_released_threshold']['bin_diagnostics']['slope_evaluable_bins_minimum']} pre-outcome bins can compute drift; unscaled peak R<sub>t</sub> is {coarse_240['sensitivity_at_released_threshold']['peak_risk']['minimum']:.3f}–{coarse_240['sensitivity_at_released_threshold']['peak_risk']['maximum']:.3f}, while dividing α and γ by four lowers it to {s240['peak_risk']['minimum']:.3f}–{s240['peak_risk']['maximum']:.3f}. At 720m/w48, zero of {s720['bin_diagnostics']['pre_outcome_bins_minimum']} pre-outcome bins have the required 48-bin history, so both transforms remain at R<sub>t</sub> = 0.350 from the Jude-flag component.</p>
<p><strong>Why:</strong> this event-sparse fixture does not accumulate points in proportion to bin duration. Maximum binned effort/uncertainty is {d60['max_binned_effort_points']}/{d60['max_binned_uncertainty_points']} at 60m, {d240['max_binned_effort_points']}/{d240['max_binned_uncertainty_points']} at 240m, and {d720['max_binned_effort_points']}/{d720['max_binned_uncertainty_points']} at 720m—not 1×/4×/12×. Saint Jude v1.0’s transforms are bin-coupled, but any rescaling must follow the actual point-generation process, and the slope horizon must be populated. <a href="{_e(timebase_href)}">Engineering note →</a></p>
<p><strong>Threshold unchanged.</strong> The released 0.65 was not tuned against drift. “Highest threshold with zero control RED” cannot select a boundary because every higher value also qualifies. The control-first rule therefore reports the most-sensitive value with a fixed 0.05 margin: {control['illustrative_candidate_threshold']:.2f}. But one self-authored control reaches zero RED bins by {first_zero:.2f} and cannot calibrate a production threshold. The candidate is a failed calibration diagnostic, not a recommendation.</p>
{_tradeoff_svg(primary)}
<p><a href="{_e(artifact_href)}">All paired variants, miss groups, control-first rule, and threshold points →</a></p>
</section>"""
