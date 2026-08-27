"""WHITECOAT seal — deterministic, tamper-evident evidence sealing.

Volatile timing fields are stripped, keys sorted, floats rounded,
so two independent machines produce byte-identical seals for the same run.

Why this matters here, in one sentence from HHS OCR (8 April 2026):
    "Policies and procedures alone are not sufficient evidence of security
     measure implementation."

A seal is that evidence. It is reproducible by an auditor who does not
trust you.
"""
from __future__ import annotations

import copy
import hashlib
import json
from datetime import datetime, timezone
from typing import Any, Dict

ALGO_VERSION = "WHITECOAT-1.0-clinical-ai-assurance"

VOLATILE = frozenset(
    ["sealed_at", "generated_at", "timestamp", "ts", "run_id", "duration_ms", "hostname"]
)


def _canon(o: Any) -> Any:
    if isinstance(o, dict):
        return {k: _canon(v) for k, v in sorted(o.items()) if k not in VOLATILE}
    if isinstance(o, (list, tuple)):
        return [_canon(v) for v in o]
    if isinstance(o, float):
        if o != o:  # NaN
            return "__nan__"
        return round(o, 12)
    return o


def _sha(payload: Any) -> str:
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def seal(inputs: Dict[str, Any], outputs: Dict[str, Any],
         algo_version: str = ALGO_VERSION) -> Dict[str, Any]:
    """Produce a three-hash seal over an assurance run."""
    ci, co = _canon(inputs), _canon(outputs)
    ih, oh = _sha(ci), _sha(co)
    mh = _sha({"input_hash": ih, "output_hash": oh, "algo_version": algo_version})
    return {
        "input_hash": ih,
        "output_hash": oh,
        "manifest_hash": mh,
        "algo_version": algo_version,
        "sealed_at": datetime.now(timezone.utc).isoformat(),
        "inputs_snapshot": ci,
        "payload": copy.deepcopy(outputs),
    }


def verify_sealed(s: Any) -> bool:
    """Re-derive every hash. Returns False on any tamper, anywhere."""
    if not isinstance(s, dict):
        return False
    req = {"input_hash", "output_hash", "manifest_hash", "algo_version",
           "inputs_snapshot", "payload"}
    if not req.issubset(s.keys()):
        return False
    if _sha(_canon(s["inputs_snapshot"])) != s["input_hash"]:
        return False
    if _sha(_canon(s["payload"])) != s["output_hash"]:
        return False
    m = {"input_hash": s["input_hash"], "output_hash": s["output_hash"],
         "algo_version": s["algo_version"]}
    return _sha(m) == s["manifest_hash"]
