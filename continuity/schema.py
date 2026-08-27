"""Schema boundary and Saint Jude import contract for JUDE-CONTINUITY."""
from __future__ import annotations

import importlib
import os
import sys
from pathlib import Path
from typing import Tuple

import pandas as pd

BASE_COLUMNS = [
    "case_id", "timestamp", "event_type", "effort_points",
    "uncertainty_points", "po_flag", "nc_flag", "tc_flag", "ld_flag",
    "qw_flag", "free_text",
]
EXTENDED_COLUMNS = ["entered_at", "system_state", "unit", "charting_mode"]
VALID_EVENT_TYPES = {
    "note", "order", "lab", "vitals", "consult", "imaging", "refusal",
    "transfer", "discharge",
}
VALID_SYSTEM_STATES = {"up", "degraded", "down", "recovering"}
VALID_CHARTING_MODES = {"electronic", "paper", "verbal"}


def saint_jude_path() -> Path:
    """Resolve the released Saint Jude package without copying or editing it."""
    configured = os.environ.get("SAINT_JUDE_PATH")
    if configured:
        return Path(configured).expanduser()
    external = Path("~/saint_jude").expanduser()
    if (external / "jude_core.py").is_file():
        return external
    return Path(__file__).resolve().parents[1] / "vendor" / "saint_jude"


def load_saint_jude() -> Tuple[object, object]:
    """Return `(jude_core, jude_equity)` or fail with an actionable message."""
    root = saint_jude_path()
    core_file = root / "jude_core.py"
    if not core_file.is_file():
        raise RuntimeError(
            "JUDE-CONTINUITY cannot import the released Saint Jude engine. "
            f"Expected {core_file}. Set SAINT_JUDE_PATH to the directory that "
            "contains jude_core.py."
        )
    root_text = str(root)
    if root_text not in sys.path:
        sys.path.insert(0, root_text)
    try:
        core = importlib.import_module("jude_core")
        equity = importlib.import_module("jude_equity")
    except Exception as exc:  # pragma: no cover - message is the contract
        raise RuntimeError(
            "JUDE-CONTINUITY found Saint Jude but could not import it. "
            f"Resolved path: {root}. Original error: {exc}"
        ) from exc
    return core, equity


def load_events_csv(path: str | os.PathLike[str]) -> pd.DataFrame:
    """Load a continuity CSV; leading `# SYNTHETIC` provenance lines are legal."""
    return validate_events(pd.read_csv(path, comment="#"))


def validate_events(events: pd.DataFrame) -> pd.DataFrame:
    """Validate and normalize the extended schema without dropping extra fields."""
    if not isinstance(events, pd.DataFrame):
        raise TypeError("events must be a pandas DataFrame")
    df = events.copy()
    required = [c for c in BASE_COLUMNS if c != "free_text"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"Missing required Saint Jude columns: {', '.join(missing)}")

    defaults = {
        "free_text": "",
        "entered_at": "",
        "system_state": "up",
        "unit": "Unspecified",
        "charting_mode": "electronic",
    }
    for column, default in defaults.items():
        if column not in df.columns:
            df[column] = default
        df[column] = df[column].fillna(default)

    df["case_id"] = df["case_id"].astype(str)
    if (df["case_id"].str.strip() == "").any():
        raise ValueError("case_id cannot be empty")
    df["free_text"] = df["free_text"].astype(str)
    df["system_state"] = df["system_state"].astype(str).str.lower().str.strip()
    df["charting_mode"] = df["charting_mode"].astype(str).str.lower().str.strip()
    df["unit"] = df["unit"].astype(str).replace("", "Unspecified")

    bad_events = sorted(set(df["event_type"].astype(str)) - VALID_EVENT_TYPES)
    if bad_events:
        raise ValueError(f"Invalid event_type values: {', '.join(bad_events)}")
    bad_states = sorted(set(df["system_state"]) - VALID_SYSTEM_STATES)
    if bad_states:
        raise ValueError(f"Invalid system_state values: {', '.join(bad_states)}")
    bad_modes = sorted(set(df["charting_mode"]) - VALID_CHARTING_MODES)
    if bad_modes:
        raise ValueError(f"Invalid charting_mode values: {', '.join(bad_modes)}")

    for column in ["effort_points", "uncertainty_points"]:
        df[column] = pd.to_numeric(df[column], errors="raise")
        if (df[column] < 0).any():
            raise ValueError(f"{column} cannot be negative")
    for column in ["po_flag", "nc_flag", "tc_flag", "ld_flag", "qw_flag"]:
        df[column] = pd.to_numeric(df[column], errors="raise").astype(int)
        if not df[column].isin([0, 1]).all():
            raise ValueError(f"{column} must contain only 0 or 1")

    df["timestamp_dt"] = pd.to_datetime(df["timestamp"], errors="raise")
    entered = df["entered_at"].astype(str).str.strip().replace("", pd.NA)
    df["entered_at_dt"] = pd.to_datetime(entered, errors="coerce")
    invalid_entered = entered.notna() & df["entered_at_dt"].isna()
    if invalid_entered.any():
        rows = ", ".join(str(i) for i in df.index[invalid_entered].tolist())
        raise ValueError(f"Invalid entered_at timestamp at row(s): {rows}")

    return df.sort_values(["case_id", "timestamp_dt"], kind="stable").reset_index(drop=True)
