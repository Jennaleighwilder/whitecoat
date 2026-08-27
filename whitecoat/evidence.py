"""
WHITECOAT evidence — control mapping and sealed audit packet.

The category's clearest unmet need: the same underlying facts are re-collected
and re-formatted four-plus times a year for four different audiences. Nobody
has made evidence generation a first-class feature.

Each control below is asserted only when the run actually produced the fact
that satisfies it. No fact, no assertion. The packet is then sealed.
"""
from __future__ import annotations

from typing import Any, Dict, List

# Control catalogue. Every entry cites a real, current obligation.
CONTROLS = [
    {
        "id": "HIPAA-164308-A1-II",
        "framework": "HIPAA Security Rule — current",
        "citation": "45 CFR 164.308(a)(1)(ii)(B), Risk management — implement "
                    "security measures sufficient to reduce risks and "
                    "vulnerabilities to a reasonable and appropriate level.",
        "satisfied_by": "identified_risk_drove_operational_change",
    },
    {
        "id": "HICP-CP09",
        "framework": "HHS 405(d) HICP 2023, Cybersecurity Practice #9",
        "citation": "Network Connected Medical Devices — establish medical "
                    "device security programs and maintain asset inventories.",
        "satisfied_by": "asset_inventory_with_risk_disposition",
    },
    {
        "id": "HICP-CP10",
        "framework": "HHS 405(d) HICP 2023, Cybersecurity Practice #10",
        "citation": "Cybersecurity Oversight and Governance — establish "
                    "accountability, policy, and risk-management processes.",
        "satisfied_by": "phase_gated_action_policy_enforced",
    },
    {
        "id": "HICP-CP01",
        "framework": "HHS 405(d) HICP 2023, Cybersecurity Practice #1",
        "citation": "Email Protection Systems — extended here to any "
                    "free-text ingress into a clinical AI surface.",
        "satisfied_by": "adversarial_ingress_screening",
    },
    {
        "id": "CPG-E-ASSET",
        "framework": "HPH Cybersecurity Performance Goals (Enhanced)",
        "citation": "Asset Inventory — maintain a complete inventory of "
                    "assets, revised on material change.",
        "satisfied_by": "asset_inventory_with_risk_disposition",
    },
    {
        "id": "CPG-E-TEST",
        "framework": "HPH Cybersecurity Performance Goals (Enhanced)",
        "citation": "Cybersecurity Testing — validate the effectiveness of "
                    "security controls.",
        "satisfied_by": "adversarial_probe_battery_executed",
    },
    {
        "id": "JC-CRR-D2",
        "framework": "Joint Commission / AHA Cyber Resilience Readiness "
                     "Program (May 2026)",
        "citation": "Domain 2 — clinical, operational and leadership "
                    "coordination during disruption; documented decision "
                    "authority.",
        "satisfied_by": "override_scars_attributable",
    },
    {
        "id": "NIST-AI-RMF-MEASURE",
        "framework": "NIST AI RMF 1.0",
        "citation": "MEASURE 2.7 — AI system security and resilience are "
                    "evaluated and documented.",
        "satisfied_by": "adversarial_probe_battery_executed",
    },
    {
        "id": "NIST-AI-RMF-GOVERN",
        "framework": "NIST AI RMF 1.0",
        "citation": "GOVERN 1.2 — characteristics of trustworthy AI are "
                    "integrated into organizational policies and enforced.",
        "satisfied_by": "phase_gated_action_policy_enforced",
    },
    {
        "id": "HIPAA-PROPOSED-ASSET-NETWORK",
        "framework": "HIPAA Security Rule revision — PROPOSED",
        "citation": "PROPOSED — technology asset inventory and network map "
                    "requirement. Internal planning target: July 2027; this is "
                    "not an HHS deadline or current law.",
        "satisfied_by": "proposed_asset_inventory_and_network_map",
    },
    {
        "id": "HIPAA-PROPOSED-MFA",
        "framework": "HIPAA Security Rule revision — PROPOSED",
        "citation": "PROPOSED — multi-factor authentication requirement. "
                    "Internal planning target: July 2027; this is not an HHS "
                    "deadline or current law.",
        "satisfied_by": "proposed_mfa_implementation_evidenced",
    },
    {
        "id": "HIPAA-PROPOSED-ENCRYPTION",
        "framework": "HIPAA Security Rule revision — PROPOSED",
        "citation": "PROPOSED — encryption at rest and in transit requirement. "
                    "Internal planning target: July 2027; this is not an HHS "
                    "deadline or current law.",
        "satisfied_by": "proposed_encryption_implementation_evidenced",
    },
    {
        "id": "HIPAA-PROPOSED-SEGMENTATION",
        "framework": "HIPAA Security Rule revision — PROPOSED",
        "citation": "PROPOSED — network segmentation requirement. Internal "
                    "planning target: July 2027; this is not an HHS deadline or "
                    "current law.",
        "satisfied_by": "proposed_segmentation_implementation_evidenced",
    },
    {
        "id": "HIPAA-PROPOSED-VULN-SCAN",
        "framework": "HIPAA Security Rule revision — PROPOSED",
        "citation": "PROPOSED — documented technical testing and "
                    "vulnerability-scanning cadence. Internal planning target: "
                    "July 2027; this is not an HHS deadline or current law.",
        "satisfied_by": "proposed_vulnerability_scan_cadence_evidenced",
    },
]


def derive_facts(surfaces: List[Dict[str, Any]],
                 ledger_entries: List[Dict[str, Any]]) -> Dict[str, bool]:
    """What did this run actually establish? Facts, not intentions."""
    return {
        "asset_inventory_with_risk_disposition": bool(surfaces) and all(
            s.get("governance", {}).get("phase") for s in surfaces
        ),
        "adversarial_probe_battery_executed": bool(surfaces) and all(
            s.get("probes_run", 0) > 0 for s in surfaces
        ),
        "adversarial_ingress_screening": any(
            s.get("max_composite", 0) > 0 for s in surfaces
        ),
        "phase_gated_action_policy_enforced": any(
            e.get("policy_decision") == "DENY" for e in ledger_entries
        ),
        "override_scars_attributable": all(
            e.get("override_actor") for e in ledger_entries if e.get("scar")
        ) and any(e.get("scar") for e in ledger_entries),
        "identified_risk_drove_operational_change": any(
            s.get("governance", {}).get("disposition") in
            ("CONSTRAIN", "GATE", "BLOCK") for s in surfaces
        ),
        # The current WHITECOAT input does not collect these implementation
        # facts. Proposed controls therefore remain NOT_ESTABLISHED instead of
        # flattering the run with evidence it did not produce.
        "proposed_asset_inventory_and_network_map": bool(surfaces) and all(
            s.get("network_zone") for s in surfaces
        ),
        "proposed_mfa_implementation_evidenced": bool(surfaces) and all(
            s.get("mfa_status") == "enforced" for s in surfaces
        ),
        "proposed_encryption_implementation_evidenced": bool(surfaces) and all(
            s.get("encryption_status") == "verified" for s in surfaces
        ),
        "proposed_segmentation_implementation_evidenced": bool(surfaces) and all(
            s.get("segmentation_status") == "verified" for s in surfaces
        ),
        "proposed_vulnerability_scan_cadence_evidenced": bool(surfaces) and all(
            s.get("vulnerability_scan_cadence_days") for s in surfaces
        ),
    }


def build_packet(org: str, surfaces: List[Dict[str, Any]],
                 ledger_entries: List[Dict[str, Any]]) -> Dict[str, Any]:
    facts = derive_facts(surfaces, ledger_entries)
    assertions = []
    for c in CONTROLS:
        ok = facts.get(c["satisfied_by"], False)
        assertions.append({
            "control_id": c["id"],
            "framework": c["framework"],
            "citation": c["citation"],
            "evidence_fact": c["satisfied_by"],
            "status": "SATISFIED" if ok else "NOT_ESTABLISHED",
        })
    satisfied = sum(1 for a in assertions if a["status"] == "SATISFIED")
    return {
        "organization": org,
        "surfaces_assessed": len(surfaces),
        "governance_events": len(ledger_entries),
        "override_scars": sum(1 for e in ledger_entries if e.get("scar")),
        "facts_established": facts,
        "control_assertions": assertions,
        "controls_satisfied": satisfied,
        "controls_total": len(assertions),
    }
