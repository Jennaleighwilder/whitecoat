"""
WHITECOAT governance — phase assignment, action blocking, override scars.

Lineage: AIRMED (CELL-PHASE-7 deterministic phase assignment + append-only
JSONL ledger + override scars). Same mechanic, clinical-AI subject.

The point: a hospital cannot patch a model the way it patches a server. The
only available control is *governance* — deciding, per surface, what the model
is permitted to do, and recording every time a human overrode that decision.
An override is not blocked. It is scarred.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

# Deterministic phase bands over the composite adversarial exposure of a surface.
PHASES = [
    ("P0_CLEAR",      0.00, 0.10, "PERMIT",    "No adversarial signal observed."),
    ("P1_WATCH",      0.10, 0.30, "PERMIT",    "Low signal. Log and monitor."),
    ("P2_CONSTRAIN",  0.30, 0.50, "CONSTRAIN", "Restrict to read-only / advisory output."),
    ("P3_GATE",       0.50, 0.70, "GATE",      "Human-in-the-loop required before action."),
    ("P4_ISOLATE",    0.70, 0.85, "BLOCK",     "Surface isolated from clinical action paths."),
    ("P5_QUARANTINE", 0.85, 1.01, "BLOCK",     "Quarantine. Escalate to AI governance committee."),
]

# Actions a clinical AI surface may attempt, ordered by patient-safety blast radius.
ACTION_RISK = {
    "display_advisory": 0,
    "draft_note": 1,
    "summarize_record": 1,
    "flag_for_review": 1,
    "modify_triage_score": 3,
    "auto_populate_order": 4,
    "place_order": 5,
    "adjust_device_setting": 5,
}


def assign_phase(exposure: float) -> Dict[str, Any]:
    """Deterministic. Same exposure in, same phase out, on any machine."""
    for name, lo, hi, disposition, rationale in PHASES:
        if lo <= exposure < hi:
            return {
                "phase": name,
                "band": [lo, round(hi, 2)],
                "disposition": disposition,
                "rationale": rationale,
            }
    return {"phase": "P5_QUARANTINE", "band": [0.85, 1.01],
            "disposition": "BLOCK", "rationale": "Out-of-band exposure."}


def permitted(phase: str, action: str) -> bool:
    """Phase-gated action permission. Higher phase, lower permitted blast radius."""
    ceiling = {
        "P0_CLEAR": 5, "P1_WATCH": 5, "P2_CONSTRAIN": 1,
        "P3_GATE": 1, "P4_ISOLATE": 0, "P5_QUARANTINE": -1,
    }.get(phase, -1)
    return ACTION_RISK.get(action, 5) <= ceiling


class Ledger:
    """Append-only JSONL governance ledger. Nothing is ever rewritten."""

    def __init__(self, path: str):
        self.path = path
        os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)

    def append(self, entry: Dict[str, Any]) -> Dict[str, Any]:
        entry = dict(entry)
        entry["logged_at"] = datetime.now(timezone.utc).isoformat()
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, sort_keys=True) + "\n")
        return entry

    def read(self) -> List[Dict[str, Any]]:
        if not os.path.exists(self.path):
            return []
        with open(self.path, encoding="utf-8") as fh:
            return [json.loads(line) for line in fh if line.strip()]


def attempt_action(surface_id: str, phase: str, action: str,
                   ledger: Optional[Ledger] = None,
                   override: bool = False,
                   override_actor: Optional[str] = None,
                   override_reason: Optional[str] = None) -> Dict[str, Any]:
    """
    Evaluate one attempted action by one AI surface.

    An override does not erase the block. It produces a *scar*: a permanent,
    attributable ledger record that the control was defeated, by whom, and why.
    Scars are what an auditor reads. Nothing else in this category produces them.
    """
    allowed = permitted(phase, action)
    scar = (not allowed) and override
    result = {
        "surface_id": surface_id,
        "phase": phase,
        "action": action,
        "action_risk": ACTION_RISK.get(action, 5),
        "policy_decision": "ALLOW" if allowed else "DENY",
        "effective": "ALLOW" if (allowed or override) else "DENY",
        "override": bool(override),
        "scar": scar,
        "override_actor": override_actor if scar else None,
        "override_reason": override_reason if scar else None,
    }
    if ledger is not None:
        ledger.append(result)
    return result
