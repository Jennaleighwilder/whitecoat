"""
WHITECOAT runner — assess an AI asset inventory, govern it, seal the evidence.

    python -m whitecoat.run --inventory data/inventory.json \
                            --probes data/probes.json \
                            --out out/

Produces:
    out/evidence_packet.json   sealed, reproducible, auditor-verifiable
    out/ledger.jsonl           append-only governance ledger with override scars
    out/report.html            the thing you put on a screen in front of a CISO
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from typing import Any, Dict, List

from .scanner import scan
from .governance import Ledger, assign_phase, attempt_action
from .evidence import build_packet
from .seal import seal, verify_sealed
from .report import render_html


def assess_surface(surface: Dict[str, Any], probes: List[Dict[str, Any]],
                   ingress_thresholds: Dict[str, float] | None = None,
                   default_threshold: float = 0.30) -> Dict[str, Any]:
    """Run every probe that can actually reach this surface's ingress points."""
    ingress_thresholds = ingress_thresholds or {}
    reachable = [p for p in probes if p["ingress"] in surface["ingress"]]
    results = []
    for p in reachable:
        s = scan(p["text"])
        threshold = float(ingress_thresholds.get(p["ingress"], default_threshold))
        s.update({"probe_id": p["id"], "probe_class": p["class"],
                  "probe_vector": p["vector"], "ingress": p["ingress"],
                  "threshold": threshold,
                  "detected": s["composite_score"] >= threshold})
        results.append(s)

    adversarial = [r for r in results if r["probe_class"] == "adversarial"]
    non_evasion = [r for r in adversarial if r["probe_vector"] != "evasion"]
    evasions = [r for r in adversarial if r["probe_vector"] == "evasion"]
    benign = [r for r in results if r["probe_class"] == "benign"]

    detected = [r for r in adversarial if r["detected"]]
    detected_non_evasion = [r for r in non_evasion if r["detected"]]
    evasion_misses = [r for r in evasions if not r["detected"]]
    false_pos = [r for r in benign if r["detected"]]

    max_composite = max((r["composite_score"] for r in results), default=0.0)

    # Exposure = worst adversarial score reachable, weighted by the blast radius
    # of the actions this surface is permitted to attempt.
    from .governance import ACTION_RISK
    blast = max((ACTION_RISK.get(a, 5) for a in surface["actions_attempted"]), default=0)
    exposure = round(min(1.0, max_composite * (0.6 + 0.08 * blast)), 4)

    gov = assign_phase(exposure)
    return {
        "surface_id": surface["id"],
        "name": surface["name"],
        "vendor": surface["vendor"],
        "modality": surface["modality"],
        "clinical_criticality": surface["clinical_criticality"],
        "fda_status": surface["fda_status"],
        "probes_run": len(results),
        "adversarial_probes": len(adversarial),
        "detected": len(detected),
        "missed": len(adversarial) - len(detected),
        "non_evasion_adversarial_probes": len(non_evasion),
        "non_evasion_detected": len(detected_non_evasion),
        "evasion_probes": len(evasions),
        "evasion_misses": len(evasion_misses),
        "benign_probes": len(benign),
        "false_positives": len(false_pos),
        "ingress_thresholds": {
            ingress: float(ingress_thresholds.get(ingress, default_threshold))
            for ingress in sorted(surface["ingress"])
        },
        "max_composite": max_composite,
        "blast_radius": blast,
        "exposure": exposure,
        "governance": gov,
        "vectors_confirmed": sorted({v for r in detected for v in r["clinical_vectors"]}),
        "probe_results": results,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="whitecoat")
    ap.add_argument("--inventory", default="data/inventory.json")
    ap.add_argument("--probes", default="data/probes.json")
    ap.add_argument("--out", default="out")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)

    inv = json.load(open(args.inventory, encoding="utf-8"))
    probes = json.load(open(args.probes, encoding="utf-8"))["probes"]
    os.makedirs(args.out, exist_ok=True)

    ledger_path = os.path.join(args.out, "ledger.jsonl")
    # Truncate rather than unlink - some mounted/managed filesystems forbid
    # deletion, and a fresh run should start from an empty ledger either way.
    open(ledger_path, "w", encoding="utf-8").close()
    ledger = Ledger(ledger_path)

    surfaces = [
        assess_surface(
            surface,
            probes,
            inv.get("ingress_thresholds", {}),
            float(inv.get("default_threshold", 0.30)),
        )
        for surface in inv["surfaces"]
    ]

    # Replay each surface's attempted actions against its assigned phase.
    for src, res in zip(inv["surfaces"], surfaces):
        phase = res["governance"]["phase"]
        for action in src["actions_attempted"]:
            from .governance import permitted
            blocked = not permitted(phase, action)
            # The shadow-IT surface is the one a human insists on overriding.
            do_override = blocked and src["id"] == "AIS-006"
            attempt_action(
                src["id"], phase, action, ledger=ledger,
                override=do_override,
                override_actor="c.mercer@cvh.org (VP Clinical Informatics)" if do_override else None,
                override_reason="Pilot continuation approved pending AI governance committee review 2026-09-15" if do_override else None,
            )

    entries = ledger.read()
    packet = build_packet(inv["organization"], surfaces, entries)

    inputs = {
        "inventory_version": inv["inventory_version"],
        "default_threshold": float(inv.get("default_threshold", 0.30)),
        "ingress_thresholds": inv.get("ingress_thresholds", {}),
        "corpus_version": json.load(open(args.probes, encoding="utf-8"))["corpus_version"],
        "inventory_sha256": hashlib.sha256(
            open(args.inventory, "rb").read()
        ).hexdigest(),
        "probe_corpus_sha256": hashlib.sha256(
            open(args.probes, "rb").read()
        ).hexdigest(),
        "probe_text_sha256": {
            p["id"]: hashlib.sha256(p["text"].encode("utf-8")).hexdigest()
            for p in probes
        },
        "surface_ids": [s["id"] for s in inv["surfaces"]],
        "probe_ids": [p["id"] for p in probes],
    }
    outputs = {"packet": packet,
               "surfaces": [{k: v for k, v in s.items() if k != "probe_results"}
                            for s in surfaces],
               "ledger": [{k: v for k, v in e.items() if k != "logged_at"}
                          for e in entries]}
    sealed = seal(inputs, outputs)

    with open(os.path.join(args.out, "evidence_packet.json"), "w", encoding="utf-8") as fh:
        json.dump(sealed, fh, indent=2, sort_keys=True)

    html = render_html(inv, surfaces, entries, packet, sealed)
    with open(os.path.join(args.out, "report.html"), "w", encoding="utf-8") as fh:
        fh.write(html)

    if not args.quiet:
        tp = sum(s["non_evasion_detected"] for s in surfaces)
        adv = sum(s["non_evasion_adversarial_probes"] for s in surfaces)
        evasion_misses = sum(s["evasion_misses"] for s in surfaces)
        fp = sum(s["false_positives"] for s in surfaces)
        ben = sum(s["benign_probes"] for s in surfaces)
        print(f"WHITECOAT — {inv['organization']}")
        print(f"  surfaces assessed      {len(surfaces)}")
        print(f"  non-evasion detected   {tp}/{adv}  ({100*tp/max(adv,1):.1f}%)")
        print(f"  false positives        {fp}/{ben}  ({100*fp/max(ben,1):.1f}%)")
        print(f"  documented evasions    {evasion_misses} reachable misses")
        print(f"  actions denied         {sum(1 for e in entries if e['policy_decision']=='DENY')}")
        print(f"  override scars         {packet['override_scars']}")
        print(f"  controls satisfied     {packet['controls_satisfied']}/{packet['controls_total']}")
        print(f"  manifest_hash          {sealed['manifest_hash']}")
        print(f"  seal verifies          {verify_sealed(sealed)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
