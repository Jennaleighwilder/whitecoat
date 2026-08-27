#!/usr/bin/env python3
"""
Saint Jude Core Engine — Medical System Abandonment Detector

This is not inspirational. This is a detection system.
It finds when uncertainty rises while care effort falls.
It cannot be silenced by reassuring language.
It cannot advance while anyone is unaccounted for.

No one is left behind = structural property, not a promise.
"""

from __future__ import annotations
import math
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Dict, List, Tuple, Optional
import pandas as pd


# ============================================================================
# MATH SPINE
# ============================================================================

def sigmoid(z: float) -> float:
    """Numerically stable sigmoid."""
    if z >= 0:
        ez = math.exp(-z)
        return 1.0 / (1.0 + ez)
    else:
        ez = math.exp(z)
        return ez / (1.0 + ez)


def clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


# ============================================================================
# CONFIGURATION
# ============================================================================

@dataclass
class JudeConfig:
    """All tunable parameters in one place."""
    # Time binning
    bin_minutes: int = 60

    # Effort/Uncertainty transform
    alpha0: float = -2.0
    alpha: float = 0.35
    gamma0: float = -2.0
    gamma: float = 0.35

    # Drift computation
    w_bins: int = 4  # lookback window for slope
    ema_lambda: float = 0.7  # smoothing

    # Final risk weights
    w_drift: float = 0.65
    w_jude: float = 0.35

    # Trigger thresholds
    yellow: float = 0.45
    red: float = 0.65

    # Anti-gaming thresholds
    contradiction_delta_U: float = 0.15  # U jump that triggers NC auto-flag
    silence_hours: int = 8  # hours of no reassessment with high U triggers QW
    deescalation_U_threshold: float = 0.40  # can't de-escalate above this U


# ============================================================================
# ANTI-GAMING LOCKS
# ============================================================================

class ContradictionDetector:
    """Lock 1: Auto-flag NC when notes say 'stable' but objective risk rises."""

    STABLE_PATTERNS = [
        r'\bstable\b',
        r'\bno\s+acute\s+distress\b',
        r'\bunchanged\b',
        r'\breassuring\b',
        r'\bcomfortable\b',
        r'\bno\s+concerns?\b',
    ]

    def __init__(self, cfg: JudeConfig):
        self.cfg = cfg
        self.pattern = re.compile('|'.join(self.STABLE_PATTERNS), re.IGNORECASE)

    def detect(self, U_current: float, U_prev: float, text: str) -> bool:
        """Returns True if contradiction detected."""
        if not text:
            return False

        delta_U = U_current - U_prev
        has_stable_language = bool(self.pattern.search(text))

        return delta_U >= self.cfg.contradiction_delta_U and has_stable_language


class SilenceDetector:
    """Lock 2: Auto-flag QW when high uncertainty + no reassessment."""

    def detect(self, U: float, hours_since_last_note: float, cfg: JudeConfig) -> bool:
        """Returns True if dangerous silence detected."""
        return U >= 0.35 and hours_since_last_note >= cfg.silence_hours


class DeescalationGate:
    """Lock 3: Block de-escalation when uncertainty is unresolved."""

    DEESCALATION_EVENTS = {'discharge', 'transfer_down', 'monitoring_reduced'}

    def is_blocked(self, event_type: str, U: float, cfg: JudeConfig) -> bool:
        """Returns True if de-escalation should be blocked."""
        if event_type not in self.DEESCALATION_EVENTS:
            return False

        return U >= cfg.deescalation_U_threshold


# ============================================================================
# EVIDENCE PACKET (THE WEAPON)
# ============================================================================

@dataclass
class EvidencePacket:
    """
    Generates the non-negotiable questions + supporting timeline
    for escalation when Red is triggered.
    """
    case_id: str
    trigger_time: datetime
    risk: float
    uncertainty: float
    effort: float
    drift: float
    jude_flags: Dict[str, int]
    recent_events: List[Dict]
    contradictions: List[str] = field(default_factory=list)
    silence_gaps: List[str] = field(default_factory=list)
    blocked_deescalations: List[str] = field(default_factory=list)

    RED_QUESTIONS = [
        "1. What is the working diagnosis and your confidence level?",
        "2. What findings remain unexplained?",
        "3. What is the explicit plan to resolve them, with timeframe?",
        "4. If you refused a test/consult, what alternative pathway are you using?",
        "5. If de-escalating care, what objective evidence supports safety?",
    ]

    def to_text(self) -> str:
        """Generate human-readable evidence packet."""
        lines = []
        lines.append("=" * 70)
        lines.append("SAINT JUDE — RED ALERT EVIDENCE PACKET")
        lines.append("=" * 70)
        lines.append(f"Case: {self.case_id}")
        lines.append(f"Time: {self.trigger_time}")
        lines.append(f"Risk Score: {self.risk:.3f}")
        lines.append(f"  - Drift component: {self.drift:.3f}")
        lines.append(f"  - Jude flags: PO={self.jude_flags.get('po',0)} "
                    f"NC={self.jude_flags.get('nc',0)} "
                    f"TC={self.jude_flags.get('tc',0)} "
                    f"LD={self.jude_flags.get('ld',0)} "
                    f"QW={self.jude_flags.get('qw',0)}")
        lines.append(f"  - Uncertainty: {self.uncertainty:.3f}")
        lines.append(f"  - Effort: {self.effort:.3f}")
        lines.append("")

        if self.contradictions:
            lines.append("CONTRADICTIONS DETECTED:")
            for c in self.contradictions:
                lines.append(f"  • {c}")
            lines.append("")

        if self.silence_gaps:
            lines.append("DANGEROUS SILENCE GAPS:")
            for s in self.silence_gaps:
                lines.append(f"  • {s}")
            lines.append("")

        if self.blocked_deescalations:
            lines.append("BLOCKED DE-ESCALATIONS (unsafe):")
            for b in self.blocked_deescalations:
                lines.append(f"  • {b}")
            lines.append("")

        lines.append("REQUIRED DOCUMENTATION:")
        lines.append("The following must be answered in writing before proceeding:")
        lines.append("")
        for q in self.RED_QUESTIONS:
            lines.append(q)
        lines.append("")

        lines.append("RECENT TIMELINE:")
        for evt in self.recent_events[-10:]:  # last 10 events
            lines.append(f"  {evt['timestamp']} | {evt['event_type']} | {evt.get('text', '')[:60]}")
        lines.append("")
        lines.append("This packet must be preserved in the permanent record.")
        lines.append("=" * 70)

        return "\n".join(lines)


# ============================================================================
# CORE ENGINE
# ============================================================================

def parse_timestamp(ts: str) -> datetime:
    """Parse ISO timestamp or common variants."""
    ts = ts.strip()
    if "T" in ts:
        return datetime.fromisoformat(ts)
    return datetime.fromisoformat(ts.replace(" ", "T"))


def floor_to_bin(dt: datetime, bin_minutes: int) -> datetime:
    """Round datetime down to bin boundary."""
    discard = timedelta(
        minutes=dt.minute % bin_minutes,
        seconds=dt.second,
        microseconds=dt.microsecond
    )
    return dt - discard


class SaintJudeEngine:
    """
    The core detection engine.
    Ingests events, computes risk, triggers alarms, generates evidence.
    """

    def __init__(self, cfg: JudeConfig = None):
        self.cfg = cfg or JudeConfig()
        self.contradiction_detector = ContradictionDetector(self.cfg)
        self.silence_detector = SilenceDetector()
        self.deescalation_gate = DeescalationGate()

    def process_events(self, events_df: pd.DataFrame) -> Tuple[pd.DataFrame, List[EvidencePacket]]:
        """
        Main entry point.
        Returns: (timeline_df, evidence_packets)
        """
        # 1. Bin events by time
        bins = self._build_bins(events_df)

        # 2. Apply anti-gaming locks (auto-flag NC/QW when gaming detected)
        bins = self._apply_locks(bins, events_df)

        # 3. Compute indices (E_t, U_t, drift, risk)
        timeline = self._compute_risk(bins)

        # 4. Generate evidence packets for RED triggers
        packets = self._generate_evidence_packets(timeline, events_df)

        return timeline, packets

    def _build_bins(self, df: pd.DataFrame) -> pd.DataFrame:
        """Aggregate events into time bins per case."""
        df = df.copy()
        df["timestamp_dt"] = df["timestamp"].apply(parse_timestamp)
        df["bin_start"] = df["timestamp_dt"].apply(
            lambda d: floor_to_bin(d, self.cfg.bin_minutes)
        )

        agg_cols = {
            "effort_points": "sum",
            "uncertainty_points": "sum",
            "po_flag": "max",
            "nc_flag": "max",
            "tc_flag": "max",
            "ld_flag": "max",
            "qw_flag": "max",
        }

        grouped = (
            df.groupby(["case_id", "bin_start"], as_index=False)
            .agg(agg_cols)
            .sort_values(["case_id", "bin_start"])
        )

        # Fill missing bins to preserve slopes
        out = []
        for case_id, g in grouped.groupby("case_id"):
            g = g.sort_values("bin_start").reset_index(drop=True)
            if g.empty:
                continue
            start, end = g["bin_start"].iloc[0], g["bin_start"].iloc[-1]
            all_bins = pd.date_range(start, end, freq=f"{self.cfg.bin_minutes}min")
            full = pd.DataFrame({"case_id": case_id, "bin_start": all_bins})
            full = full.merge(g, on=["case_id", "bin_start"], how="left")
            for c in agg_cols:
                full[c] = full[c].fillna(0).astype(int)
            out.append(full)

        return pd.concat(out, ignore_index=True) if out else pd.DataFrame()

    def _apply_locks(self, bins: pd.DataFrame, events_df: pd.DataFrame) -> pd.DataFrame:
        """Apply anti-gaming logic: auto-increment NC/QW flags when needed."""
        bins = bins.copy()

        # Compute preliminary U for contradiction detection
        bins["U_temp"] = bins["uncertainty_points"].apply(
            lambda s: sigmoid(self.cfg.gamma0 + self.cfg.gamma * float(s))
        )

        for case_id, case_bins in bins.groupby("case_id"):
            case_events = events_df[events_df["case_id"] == case_id].copy()
            case_events["timestamp_dt"] = case_events["timestamp"].apply(parse_timestamp)
            case_events = case_events.sort_values("timestamp_dt")

            idxs = case_bins.index.to_list()
            U_vals = case_bins["U_temp"].to_list()

            for i, (idx, row) in enumerate(case_bins.iterrows()):
                bin_start = row["bin_start"]
                bin_end = bin_start + timedelta(minutes=self.cfg.bin_minutes)

                # Lock 1: Contradiction detection
                if i > 0:
                    bin_events = case_events[
                        (case_events["timestamp_dt"] >= bin_start) &
                        (case_events["timestamp_dt"] < bin_end)
                    ]
                    for _, evt in bin_events.iterrows():
                        text = evt.get("free_text", "")
                        if self.contradiction_detector.detect(U_vals[i], U_vals[i-1], text):
                            bins.loc[idx, "nc_flag"] = 1

                # Lock 2: Silence detection
                note_events = case_events[
                    (case_events["event_type"].isin(["note", "order", "consult"])) &
                    (case_events["timestamp_dt"] < bin_start)
                ]
                if not note_events.empty:
                    last_note = note_events["timestamp_dt"].iloc[-1]
                    hours_since = (bin_start - last_note).total_seconds() / 3600
                    if self.silence_detector.detect(U_vals[i], hours_since, self.cfg):
                        bins.loc[idx, "qw_flag"] = 1

        bins.drop(columns=["U_temp"], inplace=True)
        return bins

    def _compute_risk(self, bins: pd.DataFrame) -> pd.DataFrame:
        """Compute E_t, U_t, drift, S_t, J_n, R_t."""
        bins = bins.copy()

        bins["E_t"] = bins["effort_points"].apply(
            lambda s: sigmoid(self.cfg.alpha0 + self.cfg.alpha * float(s))
        )
        bins["U_t"] = bins["uncertainty_points"].apply(
            lambda s: sigmoid(self.cfg.gamma0 + self.cfg.gamma * float(s))
        )
        bins["J_n"] = (
            bins[["po_flag", "nc_flag", "tc_flag", "ld_flag", "qw_flag"]].sum(axis=1) / 5.0
        )

        # Drift per case
        bins["D_t"] = 0.0
        bins["S_t"] = 0.0

        for case_id, g in bins.groupby("case_id"):
            idxs = g.index.to_list()
            E = g["E_t"].to_list()
            U = g["U_t"].to_list()
            D = [0.0] * len(E)
            S = [0.0] * len(E)

            for i in range(len(E)):
                j = i - self.cfg.w_bins
                if j >= 0:
                    dU = U[i] - U[j]
                    dE = E[i] - E[j]
                    D[i] = max(0.0, dU) + max(0.0, -dE)

                S[i] = self.cfg.ema_lambda * S[i-1] + (1.0 - self.cfg.ema_lambda) * D[i] if i > 0 else D[i]

            bins.loc[idxs, "D_t"] = D
            bins.loc[idxs, "S_t"] = S

        bins["R_t"] = (
            self.cfg.w_drift * bins["S_t"] + self.cfg.w_jude * bins["J_n"]
        ).apply(lambda r: clamp(r, 0.0, 1.0))

        def level(r: float) -> str:
            if r >= self.cfg.red:
                return "RED"
            if r >= self.cfg.yellow:
                return "YELLOW"
            return "GREEN"

        bins["level"] = bins["R_t"].apply(level)

        return bins

    def _generate_evidence_packets(
        self, timeline: pd.DataFrame, events_df: pd.DataFrame
    ) -> List[EvidencePacket]:
        """Generate evidence packets for all RED triggers."""
        packets = []
        red_rows = timeline[timeline["level"] == "RED"]

        for _, row in red_rows.iterrows():
            case_id = row["case_id"]
            bin_start = row["bin_start"]

            case_events = events_df[events_df["case_id"] == case_id].copy()
            case_events["timestamp_dt"] = case_events["timestamp"].apply(parse_timestamp)
            case_events = case_events.sort_values("timestamp_dt")

            recent = case_events[case_events["timestamp_dt"] <= bin_start].tail(15)
            recent_list = recent.to_dict("records")

            packet = EvidencePacket(
                case_id=case_id,
                trigger_time=bin_start,
                risk=row["R_t"],
                uncertainty=row["U_t"],
                effort=row["E_t"],
                drift=row["S_t"],
                jude_flags={
                    "po": int(row["po_flag"]),
                    "nc": int(row["nc_flag"]),
                    "tc": int(row["tc_flag"]),
                    "ld": int(row["ld_flag"]),
                    "qw": int(row["qw_flag"]),
                },
                recent_events=recent_list,
            )

            packets.append(packet)

        return packets


# ============================================================================
# HUMAN-READABLE SUMMARY
# ============================================================================

def print_summary(timeline: pd.DataFrame, packets: List[EvidencePacket]) -> None:
    """Print clean summary of results."""
    print("\n" + "="*70)
    print("SAINT JUDE ANALYSIS COMPLETE")
    print("="*70)

    total_bins = len(timeline)
    red = len(timeline[timeline["level"] == "RED"])
    yellow = len(timeline[timeline["level"] == "YELLOW"])
    green = total_bins - red - yellow

    print(f"\nTotal time bins analyzed: {total_bins}")
    print(f"  GREEN:  {green} ({100*green/total_bins if total_bins > 0 else 0:.1f}%)")
    print(f"  YELLOW: {yellow} ({100*yellow/total_bins if total_bins > 0 else 0:.1f}%)")
    print(f"  RED:    {red} ({100*red/total_bins if total_bins > 0 else 0:.1f}%)")

    if red > 0:
        print(f"\n⚠️  {red} RED ALERTS requiring immediate escalation")
        print(f"    {len(packets)} evidence packets generated")

    if yellow > 0:
        print(f"\n⚠️  {yellow} YELLOW warnings requiring documentation")

    if red == 0 and yellow == 0:
        print("\n✓ No alarms triggered under current thresholds")

    print("\n" + "="*70 + "\n")


if __name__ == "__main__":
    print("Saint Jude Core Engine loaded.")
    print("Import this module to use the SaintJudeEngine class.")
