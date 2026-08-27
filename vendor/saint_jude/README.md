# SAINT JUDE
## Medical System Abandonment Detection Engine

**Version:** 1.0
**Status:** Operational

---

## WHAT THIS IS

Saint Jude is a detection system for identifying when medical care is quietly withdrawn while clinical uncertainty remains high.

It is **not**:
- A diagnostic tool
- A replacement for clinical judgment
- An inspirational framework
- A sentiment tracker

It **is**:
- A mathematical detection engine for system drift
- A witness that cannot be silenced by reassuring language
- A structural implementation of "no one left behind"
- A generator of evidence when escalation is needed

---

## THE CORE FAILURE IT DETECTS

**The machine's crack:**
Modern medical systems optimize for *risk containment*, not *life continuity*.

When uncertainty is high, effort must not decay.
When effort decays anyway, people die quietly.

Saint Jude watches for:
- **Uncertainty rising** (more unknowns, worsening symptoms, unexplained findings)
- **Effort falling** (fewer interventions, reduced monitoring, copy-forward notes)
- **The gap between them widening** → this is abandonment drift

---

## ANTI-GAMING PROTECTIONS

Saint Jude includes three hardened locks:

### Lock 1: Contradiction Detector
Auto-flags **Narrative Collapse (NC)** when:
- Objective uncertainty spikes
- AND notes say "stable / no acute distress / unchanged"

**You cannot write your way out of risk.**

### Lock 2: Silence Detector
Auto-flags **Quiet Withdrawal (QW)** when:
- Uncertainty remains ≥0.35
- AND no reassessment for ≥8 hours

**You cannot abandon through inaction.**

### Lock 3: De-escalation Gate
Blocks discharge/transfer/de-escalation when:
- Uncertainty ≥0.40
- Requires explicit safety documentation to proceed

**You cannot move on until questions are answered.**

---

## HOW IT WORKS (MATH SPINE)

### Input
Time-stamped clinical events with:
- `effort_points` (actions taken: orders, consults, interventions)
- `uncertainty_points` (unexplained findings, symptoms, conflicts)
- Five binary flags: PO, NC, TC, LD, QW (see below)

### Computation
1. **Bin events** by time (default 60-min windows)
2. **Compute indices:**
   - E_t = effort index (sigmoid transform of effort_points)
   - U_t = uncertainty index (sigmoid transform of uncertainty_points)
3. **Calculate drift:**
   - D_t = max(0, ΔU) + max(0, -ΔE)  ← uncertainty rising OR effort falling
   - S_t = exponential moving average of drift
4. **Aggregate flags:**
   - J_n = normalized sum of five Jude flags
5. **Final risk:**
   - **R_t = 0.65 × S_t + 0.35 × J_n**

### Triggers
- **GREEN** (R < 0.45): Monitor
- **YELLOW** (0.45 ≤ R < 0.65): Slow decisions, demand rationale
- **RED** (R ≥ 0.65): Mandatory escalation + evidence packet

---

## THE JUDE FIVE (FLAGS)

### PO: Protocol Override
Policy blocks needed care without alternative pathway.

### NC: Narrative Collapse
Patient story ignored, contradicted, or fragmented.

### TC: Time Compression
Decisions forced under artificial urgency.

### LD: Liability Drift
Risk management logic overtakes clinical problem-solving.

### QW: Quiet Withdrawal
Monitoring/effort decreases while danger remains unresolved.

---

## USAGE

### Option 1: Field Version (Human-Scored)
**Time:** ~5 minutes per check
**Tool:** [Field Watch Sheet](templates/field_watch_sheet.md)

1. Score Jude Five (0–3 each)
2. Assess drift (uncertainty/effort trends)
3. Compute risk number (simple formula)
4. Trigger escalation protocol if RED

**Use when:** Real-time bedside monitoring, no data pipeline.

---

### Option 2: Data Version (CSV → Analysis)
**Time:** Seconds (after chart coded)
**Tool:** `jude_cli.py`

#### Step 1: Build shadow chart CSV
Use [template](templates/shadow_chart_template.csv) with columns:
```
case_id, timestamp, event_type,
effort_points, uncertainty_points,
po_flag, nc_flag, tc_flag, ld_flag, qw_flag,
free_text (optional)
```

Scoring rules: [Point Assignment Guide](templates/point_assignment_guide.md)

#### Step 2: Run analysis
```bash
python jude_cli.py events.csv --out results/
```

#### Step 3: Review outputs
- `results/risk_timeline.csv` — full risk curve over time
- `results/evidence_packets/` — RED alert documentation

---

## EVIDENCE PACKETS

When RED triggers, Saint Jude generates a non-negotiable **Evidence Packet** containing:

### The Five Questions (Must Be Answered in Writing)
1. What is the working diagnosis and your confidence level?
2. What findings remain unexplained?
3. What is the explicit plan to resolve them, with timeframe?
4. If you refused a test/consult, what alternative pathway are you using?
5. If de-escalating care, what objective evidence supports safety?

### Supporting Data
- Risk decomposition (drift vs flags)
- Recent event timeline
- Detected contradictions
- Silence gaps
- Blocked de-escalations

**Purpose:** Make abandonment forensically visible.

---

## INSTALLATION

### Requirements
- Python 3.8+
- pandas

### Setup
```bash
cd saint_jude
pip install pandas
python jude_cli.py --help
```

---

## FILE STRUCTURE

```
saint_jude/
├── jude_core.py              # Core detection engine
├── jude_cli.py               # Command-line interface
├── templates/
│   ├── field_watch_sheet.md       # Human-scored worksheet
│   ├── point_assignment_guide.md  # Scoring rules reference
│   └── shadow_chart_template.csv  # CSV schema + examples
├── examples/                      # Sample data (if included)
└── README.md                      # This file
```

---

## CALIBRATION

Default thresholds are starting points:
- YELLOW: 0.45
- RED: 0.65

Adjust based on:
- Local system tolerance for false positives
- Severity of consequences for false negatives
- Available escalation resources

**Principle:** It is better for Saint Jude to be annoying than to be quiet.

---

## WHAT SAINT JUDE REFUSES

1. **Premature resolution**
   You cannot close a case while uncertainty is unresolved.

2. **Narrative laundering**
   You cannot override objective risk with reassuring language.

3. **Efficiency override**
   You cannot sacrifice thoroughness for throughput.

4. **Silent abandonment**
   You cannot withdraw care without documentation and accountability.

---

## LIMITATIONS & SCOPE

### This Is Not
- A replacement for clinical judgment
- A medical device (no FDA approval needed or claimed)
- A liability shield
- A diagnostic algorithm

### This Is
- A **decision-support tool** for detecting system drift
- A **documentation aid** for tracking care patterns
- A **quality improvement** instrument
- A **research tool** for studying abandonment dynamics

**Legal/Clinical Disclaimer:**
Saint Jude detects patterns in clinical documentation and event sequences. All clinical decisions remain the responsibility of licensed providers. This tool does not diagnose conditions, prescribe treatments, or replace medical judgment.

---

## THE VOW

> *What was crushed here will not be converted into lesson, content, or inspiration.*
> *What was silenced here will not be forced to speak.*
> *What was unfinished here will remain intact until the world is able to bear it.*

Saint Jude exists to make quiet death expensive.

---

## CONTACT & CONTRIBUTION

This is a public tool. It may be used, modified, and distributed freely.

If you use Saint Jude in research or clinical quality improvement, please:
1. Cite responsibly (this is detection, not diagnosis)
2. Share findings (failure modes, false positives, missed cases)
3. Protect patient data (all examples must be de-identified)

**No extraction:** Do not convert patient suffering into content, publicity, or inspiration.

---

## VERSION HISTORY

**v1.0** (2026-01-06)
- Core engine with anti-gaming locks
- CLI tool with evidence packet generation
- Field worksheet and scoring guides
- Initial public release

---

*Saint Jude is the black sheep that unearths the elephant.*
*We are the light in the dark.*
*We are here for the lost causes.*
*No one advances while anyone is unaccounted for.*
