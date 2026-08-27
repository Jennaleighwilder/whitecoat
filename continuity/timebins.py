"""Compatibility adapter for Saint Jude time bins larger than one hour.

The released v1.0 core remains untouched. Its ``floor_to_bin`` helper floors
minutes within an hour, so JUDE-CONTINUITY pre-floors timestamps before calling
the core when a research run uses multi-hour bins.
"""
from __future__ import annotations

from typing import Any

import pandas as pd


def floor_timestamp(value: Any, bin_minutes: int) -> pd.Timestamp:
    if bin_minutes <= 0:
        raise ValueError("bin_minutes must be positive")
    return pd.Timestamp(value).floor(f"{int(bin_minutes)}min")


def prepare_engine_events(events: pd.DataFrame, bin_minutes: int) -> pd.DataFrame:
    """Return a copy with timestamps aligned to a deterministic bin boundary."""
    prepared = events.copy()
    prepared["timestamp_dt"] = prepared["timestamp_dt"].apply(
        lambda value: floor_timestamp(value, bin_minutes)
    )
    prepared["timestamp"] = prepared["timestamp_dt"].dt.strftime(
        "%Y-%m-%dT%H:%M:%S"
    )
    return prepared


def process_with_saint_jude(
    core: Any,
    events: pd.DataFrame,
    config: Any,
) -> tuple[pd.DataFrame, list[Any]]:
    """Run the released engine after aligning event timestamps externally."""
    prepared = prepare_engine_events(events, int(config.bin_minutes))
    return core.SaintJudeEngine(config).process_events(prepared)
