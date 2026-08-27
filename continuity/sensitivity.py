"""Deterministic synthetic sensitivity and parameter-regime research sweeps."""
from __future__ import annotations

import math
import random
import statistics
from pathlib import Path
from typing import Any, Dict, Iterable

import pandas as pd

from .cohort import build_cohort_summary
from .mapping import apply_downtime_mapping
from .schema import load_events_csv, load_saint_jude
from .smoothing import apply_retrospective_smoothing
from .timebins import process_with_saint_jude

SENSITIVITY_VERSION = "JUDE-CONTINUITY-SENS-1.2"
DEFAULT_SEED = 20260826
DEFAULT_VARIANTS = 20
RELEASED_RED_THRESHOLD = 0.65
CONTROL_MARGIN = 0.05
DECAY_BLOCK_START = pd.Timestamp("2024-05-31T06:00:00")
DECAY_BLOCK_END = pd.Timestamp("2024-05-31T11:00:00")
ACUTE_BLOCK_START = pd.Timestamp("2024-05-31T10:00:00")
ACUTE_BLOCK_END = pd.Timestamp("2024-05-31T11:00:00")
SYNTHETIC_OUTCOME_TIME = pd.Timestamp("2024-05-31T16:00:00")
ONSET_OFFSETS_HOURS = tuple(range(-3, 4))
# Three is intentionally more common: it is the baseline severity. Values two
# and four test whether RED is robust to a one-point change per acute event.
SEVERITY_POINTS = (2, 3, 3, 3, 4)
PARAMETER_REGIMES = (
    {"regime_id": "60m-w4-released", "bin_minutes": 60, "w_bins": 4, "ema_lambda": 0.7, "point_scale_divisor": 1.0},
    {"regime_id": "240m-w16-unscaled", "bin_minutes": 240, "w_bins": 16, "ema_lambda": 0.7, "point_scale_divisor": 1.0},
    {"regime_id": "240m-w16-rescaled", "bin_minutes": 240, "w_bins": 16, "ema_lambda": 0.7, "point_scale_divisor": 4.0},
    {"regime_id": "720m-w48-unscaled", "bin_minutes": 720, "w_bins": 48, "ema_lambda": 0.7, "point_scale_divisor": 1.0},
    {"regime_id": "720m-w48-rescaled", "bin_minutes": 720, "w_bins": 48, "ema_lambda": 0.7, "point_scale_divisor": 12.0},
)


def _setting(
    *,
    bin_minutes: int,
    w_bins: int,
    ema_lambda: float,
    point_scale_divisor: float = 1.0,
    regime_id: str | None = None,
) -> Dict[str, Any]:
    if bin_minutes <= 0 or w_bins <= 0:
        raise ValueError("bin_minutes and w_bins must be positive")
    if not 0.0 <= ema_lambda <= 1.0:
        raise ValueError("ema_lambda must be between zero and one")
    if point_scale_divisor <= 0.0:
        raise ValueError("point_scale_divisor must be positive")
    return {
        "regime_id": regime_id or f"{bin_minutes}m-w{w_bins}",
        "bin_minutes": int(bin_minutes),
        "w_bins": int(w_bins),
        "lookback_hours": round(bin_minutes * w_bins / 60.0, 6),
        "ema_lambda": float(ema_lambda),
        "alpha0": -2.0,
        "gamma0": -2.0,
        "alpha": round(0.35 / point_scale_divisor, 12),
        "gamma": round(0.35 / point_scale_divisor, 12),
        "point_scale_divisor": float(point_scale_divisor),
        "released_red_threshold": RELEASED_RED_THRESHOLD,
    }


def _shift_timestamp_columns(
    events: pd.DataFrame,
    mask: pd.Series,
    offset_hours: int,
) -> None:
    delta = pd.to_timedelta(offset_hours, unit="h")
    shifted = events.loc[mask, "timestamp_dt"] + delta
    events.loc[mask, "timestamp_dt"] = shifted
    events.loc[mask, "timestamp"] = shifted.dt.strftime("%Y-%m-%dT%H:%M:%S")

    # Keep contemporaneous documentation attached to the shifted clinical
    # event. Long-lag catch-up entries stay fixed in the recovery period.
    lag = events["entered_at_dt"] - events["timestamp_dt"] + delta
    contemporaneous = mask & events["entered_at_dt"].notna() & (
        lag.abs() <= pd.Timedelta(hours=4)
    )
    entered = events.loc[contemporaneous, "entered_at_dt"] + delta
    events.loc[contemporaneous, "entered_at_dt"] = entered
    events.loc[contemporaneous, "entered_at"] = entered.dt.strftime(
        "%Y-%m-%dT%H:%M:%S"
    )


def _mapped_timeline(
    events: pd.DataFrame,
    setting: Dict[str, Any],
    *,
    red_threshold: float = RELEASED_RED_THRESHOLD,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    mapped = apply_downtime_mapping(events)
    core, _ = load_saint_jude()
    config = core.JudeConfig(
        bin_minutes=setting["bin_minutes"],
        w_bins=setting["w_bins"],
        ema_lambda=setting["ema_lambda"],
        alpha0=setting["alpha0"],
        gamma0=setting["gamma0"],
        alpha=setting["alpha"],
        gamma=setting["gamma"],
        red=red_threshold,
    )
    base_timeline, _ = process_with_saint_jude(core, mapped, config)
    timeline, _ = apply_retrospective_smoothing(
        mapped,
        base_timeline,
        bin_minutes=setting["bin_minutes"],
        yellow_threshold=config.yellow,
        red_threshold=red_threshold,
    )
    return mapped, timeline


def _run_variant(
    events: pd.DataFrame,
    setting: Dict[str, Any],
) -> Dict[str, Any]:
    mapped, timeline = _mapped_timeline(events, setting)
    cohort = build_cohort_summary(
        mapped, timeline, bin_minutes=setting["bin_minutes"]
    )
    ranking = cohort["case_rankings"][0]
    detection = cohort["time_to_detection"]
    lead = detection[0]["hours"] if detection else None
    pre_outcome = timeline[timeline["bin_start"] < SYNTHETIC_OUTCOME_TIME]
    pre_outcome_peak = (
        float(pre_outcome["R_t"].max()) if not pre_outcome.empty else 0.0
    )
    slope_evaluable = max(0, len(pre_outcome) - setting["w_bins"])
    return {
        "peak_risk": ranking["peak_risk"],
        "pre_outcome_peak_risk": round(pre_outcome_peak, 6),
        "red_bins": ranking["red_bins"],
        "time_above_red_hours": ranking["time_above_red_hours"],
        "lead_hours": lead,
        "detected_before_outcome": bool(
            detection
            and detection[0]["status"] == "LEAD"
            and lead is not None
            and lead > 0
        ),
        "pre_outcome_bins": int(len(pre_outcome)),
        "pre_outcome_slope_evaluable_bins": int(slope_evaluable),
        "max_binned_effort_points": int(timeline["effort_points"].max()),
        "max_binned_uncertainty_points": int(timeline["uncertainty_points"].max()),
    }


def _variant_frames(
    events_path: str | Path,
    *,
    variant_count: int,
    seed: int,
) -> list[tuple[Dict[str, Any], pd.DataFrame]]:
    if variant_count <= 0:
        raise ValueError("variant_count must be positive")
    base = load_events_csv(events_path)
    decay_mask = (
        (base["timestamp_dt"] >= DECAY_BLOCK_START)
        & (base["timestamp_dt"] < DECAY_BLOCK_END)
    )
    acute_mask = (
        (base["timestamp_dt"] >= ACUTE_BLOCK_START)
        & (base["timestamp_dt"] < ACUTE_BLOCK_END)
    )
    if not decay_mask.any() or not acute_mask.any():
        raise ValueError("sensitivity fixture lacks the expected synthetic decay block")

    rng = random.Random(seed)
    rows = []
    for index in range(variant_count):
        offset = rng.choice(ONSET_OFFSETS_HOURS)
        severity = rng.choice(SEVERITY_POINTS)
        events = base.copy()
        variant_id = f"SYNTHETIC_SENS_{index + 1:03d}"
        events["case_id"] = variant_id
        _shift_timestamp_columns(events, decay_mask, offset)
        events.loc[acute_mask, "uncertainty_points"] = severity
        rows.append(({
            "variant_id": variant_id,
            "decay_onset_offset_hours": offset,
            "acute_uncertainty_points_per_event": severity,
        }, events))
    return rows


def _group_results(
    variants: list[Dict[str, Any]],
    field: str,
) -> list[Dict[str, Any]]:
    rows = []
    for value in sorted({row[field] for row in variants}):
        members = [row for row in variants if row[field] == value]
        detected = sum(row["detected_before_outcome"] for row in members)
        rows.append({
            "value": value,
            "variants": len(members),
            "detected": detected,
            "missed": len(members) - detected,
            "detection_fraction": round(detected / len(members), 6),
        })
    return rows


def _miss_characterization(variants: list[Dict[str, Any]]) -> Dict[str, Any]:
    misses = [row for row in variants if not row["detected_before_outcome"]]
    severities = sorted({row["acute_uncertainty_points_per_event"] for row in misses})
    offsets = sorted({row["decay_onset_offset_hours"] for row in misses})
    if misses and len(severities) == 1:
        summary = (
            f"All {len(misses)} misses used acute uncertainty severity "
            f"{severities[0]}; their onset offsets spanned {offsets}. In this "
            "synthetic sweep, the measured failure envelope clusters by "
            "severity rather than onset timing."
        )
        pattern = "severity_clustered"
    elif misses:
        summary = (
            f"The {len(misses)} misses span severities {severities} and onset "
            f"offsets {offsets}; no single bounded failure envelope is established."
        )
        pattern = "scattered"
    else:
        summary = "No misses occurred in this synthetic sweep."
        pattern = "none"
    minimum_severity = min(
        row["acute_uncertainty_points_per_event"] for row in variants
    )
    mild = [
        row for row in variants
        if row["acute_uncertainty_points_per_event"] == minimum_severity
    ]
    above_mild = [
        row for row in variants
        if row["acute_uncertainty_points_per_event"] > minimum_severity
    ]
    severity_envelope = {
        "minimum_tested_severity": minimum_severity,
        "minimum_tested": {
            "detected": sum(row["detected_before_outcome"] for row in mild),
            "variants": len(mild),
            "sampled_onset_offsets_hours": sorted({
                row["decay_onset_offset_hours"] for row in mild
            }),
        },
        "above_minimum_tested": {
            "severity_values": sorted({
                row["acute_uncertainty_points_per_event"] for row in above_mild
            }),
            "detected": sum(
                row["detected_before_outcome"] for row in above_mild
            ),
            "variants": len(above_mild),
            "sampled_onset_offsets_hours": sorted({
                row["decay_onset_offset_hours"] for row in above_mild
            }),
        },
        "headline": (
            f"{sum(row['detected_before_outcome'] for row in above_mild)}/"
            f"{len(above_mild)} detected at acute-uncertainty severity above "
            f"{minimum_severity}; "
            f"{sum(row['detected_before_outcome'] for row in mild)}/"
            f"{len(mild)} at severity {minimum_severity}"
        ),
        "scope": "Exact only for the sampled synthetic variants and onset offsets",
    }
    return {
        "pattern": pattern,
        "summary": summary,
        "missed_variant_ids": [row["variant_id"] for row in misses],
        "miss_severities": severities,
        "miss_onset_offsets_hours": offsets,
        "by_severity": _group_results(
            variants, "acute_uncertainty_points_per_event"
        ),
        "by_onset_offset_hours": _group_results(
            variants, "decay_onset_offset_hours"
        ),
        "severity_envelope": severity_envelope,
    }


def _summarize_sweep(
    variants: list[Dict[str, Any]],
    setting: Dict[str, Any],
    *,
    seed: int,
) -> Dict[str, Any]:
    detected = [row for row in variants if row["detected_before_outcome"]]
    leads = [float(row["lead_hours"]) for row in detected]
    peaks = [float(row["peak_risk"]) for row in variants]
    red_hours = [float(row["time_above_red_hours"]) for row in variants]
    return {
        "analysis_type": "SYNTHETIC SENSITIVITY ANALYSIS — NOT VALIDATION",
        "sensitivity_version": SENSITIVITY_VERSION,
        "seed": seed,
        "variant_count": len(variants),
        "setting": setting,
        "parameters": {
            "decay_onset_offset_hours": list(ONSET_OFFSETS_HOURS),
            "acute_uncertainty_points_per_event": sorted(set(SEVERITY_POINTS)),
            "red_threshold": RELEASED_RED_THRESHOLD,
            "synthetic_outcome_time": SYNTHETIC_OUTCOME_TIME.isoformat(),
        },
        "detected_variants": len(detected),
        "non_detected_variants": len(variants) - len(detected),
        "detection_fraction": round(len(detected) / len(variants), 6),
        "lead_hours": {
            "population": "detected variants only",
            "median": round(float(statistics.median(leads)), 6) if leads else None,
            "minimum": round(min(leads), 6) if leads else None,
            "maximum": round(max(leads), 6) if leads else None,
        },
        "peak_risk": {
            "median": round(float(statistics.median(peaks)), 6),
            "minimum": round(min(peaks), 6),
            "maximum": round(max(peaks), 6),
        },
        "time_above_red_hours": {
            "median": round(float(statistics.median(red_hours)), 6),
            "minimum": round(min(red_hours), 6),
            "maximum": round(max(red_hours), 6),
        },
        "bin_diagnostics": {
            "pre_outcome_bins_minimum": min(
                row["pre_outcome_bins"] for row in variants
            ),
            "pre_outcome_bins_maximum": max(
                row["pre_outcome_bins"] for row in variants
            ),
            "slope_evaluable_bins_minimum": min(
                row["pre_outcome_slope_evaluable_bins"] for row in variants
            ),
            "slope_evaluable_bins_maximum": max(
                row["pre_outcome_slope_evaluable_bins"] for row in variants
            ),
            "max_binned_effort_points": max(
                row["max_binned_effort_points"] for row in variants
            ),
            "max_binned_uncertainty_points": max(
                row["max_binned_uncertainty_points"] for row in variants
            ),
        },
        "miss_characterization": _miss_characterization(variants),
        "variants": variants,
    }


def run_sensitivity_sweep(
    events_path: str | Path,
    *,
    variant_count: int = DEFAULT_VARIANTS,
    seed: int = DEFAULT_SEED,
    bin_minutes: int = 60,
    w_bins: int = 4,
    ema_lambda: float = 0.7,
    point_scale_divisor: float = 1.0,
) -> Dict[str, Any]:
    """Perturb synthetic decay onset and severity; report misses explicitly."""
    setting = _setting(
        bin_minutes=bin_minutes,
        w_bins=w_bins,
        ema_lambda=ema_lambda,
        point_scale_divisor=point_scale_divisor,
    )
    variants = []
    for parameters, events in _variant_frames(
        events_path, variant_count=variant_count, seed=seed
    ):
        variants.append({**parameters, **_run_variant(events, setting)})
    return _summarize_sweep(variants, setting, seed=seed)


def _control_profile(
    control_path: str | Path,
    setting: Dict[str, Any],
) -> tuple[Dict[str, Any], list[float]]:
    events = load_events_csv(control_path)
    _, timeline = _mapped_timeline(events, setting)
    risks = [float(value) for value in timeline["R_t"].tolist()]
    peak = max(risks, default=0.0)
    candidate = min(
        1.0,
        math.ceil((peak + CONTROL_MARGIN) * 100.0 - 1e-12) / 100.0,
    )
    return ({
        "fixture_count": 1,
        "peak_risk": round(peak, 6),
        "risk_bins": len(risks),
        "fixed_margin": CONTROL_MARGIN,
        "illustrative_candidate_threshold": round(candidate, 6),
        "selection_rule": (
            "lowest 0.01 threshold at least 0.05 above the maximum control "
            "R_t; computed before drift variants are evaluated"
        ),
        "selection_note": (
            "A highest threshold with zero control RED cannot identify a boundary: "
            "every higher threshold also has zero control RED. This rule therefore "
            "uses the most-sensitive threshold that preserves the fixed margin."
        ),
        "status": "ILLUSTRATIVE ONLY — ONE SELF-AUTHORED CONTROL CANNOT CALIBRATE A THRESHOLD",
    }, risks)


def _tradeoff_curve(
    variants: list[Dict[str, Any]],
    control_risks: Iterable[float],
    candidate_threshold: float,
) -> list[Dict[str, Any]]:
    thresholds = sorted({
        *(round(value / 100.0, 2) for value in range(0, 81)),
        RELEASED_RED_THRESHOLD,
        round(candidate_threshold, 2),
    })
    controls = list(control_risks)
    return [{
        "threshold": threshold,
        "control_red_bins": sum(value >= threshold for value in controls),
        "control_red_fraction": round(
            sum(value >= threshold for value in controls) / max(len(controls), 1),
            6,
        ),
        "detected_before_outcome": sum(
            row["pre_outcome_peak_risk"] >= threshold for row in variants
        ),
        "variant_count": len(variants),
        "detection_fraction": round(
            sum(row["pre_outcome_peak_risk"] >= threshold for row in variants)
            / len(variants),
            6,
        ),
    } for threshold in thresholds]


def run_research_sweep(
    drift_path: str | Path,
    control_path: str | Path,
    *,
    variant_count: int = DEFAULT_VARIANTS,
    seed: int = DEFAULT_SEED,
) -> Dict[str, Any]:
    """Run paired parameter regimes and a control-first threshold analysis."""
    frames = _variant_frames(
        drift_path, variant_count=variant_count, seed=seed
    )
    regimes = []
    for parameters in PARAMETER_REGIMES:
        setting = _setting(**parameters)
        # Threshold evidence is computed from the control before drift variants.
        control, control_risks = _control_profile(control_path, setting)
        variants = [
            {**metadata, **_run_variant(events, setting)}
            for metadata, events in frames
        ]
        sensitivity = _summarize_sweep(variants, setting, seed=seed)
        regimes.append({
            "setting": setting,
            "control": control,
            "sensitivity_at_released_threshold": sensitivity,
            "tradeoff_curve": _tradeoff_curve(
                variants,
                control_risks,
                control["illustrative_candidate_threshold"],
            ),
        })

    return {
        "analysis_type": "SYNTHETIC PARAMETER SENSITIVITY — RESEARCH STAGE, NOT VALIDATION",
        "sensitivity_version": SENSITIVITY_VERSION,
        "seed": seed,
        "variant_count": variant_count,
        "primary_regime_id": PARAMETER_REGIMES[0]["regime_id"],
        "released_red_threshold": RELEASED_RED_THRESHOLD,
        "threshold_policy": (
            "The released 0.65 threshold is unchanged and was not tuned against "
            "drift fixtures. Control-derived candidates are illustrative only."
        ),
        "rescaling_policy": (
            "Coarse rescaled regimes divide alpha and gamma by the bin-size "
            "multiplier while holding alpha0 and gamma0 fixed. Paired unscaled "
            "regimes isolate the effect of that transform change."
        ),
        "regimes": regimes,
    }
