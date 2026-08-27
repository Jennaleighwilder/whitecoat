# WHITECOAT Suite

Deterministic clinical-AI assurance plus cyber-continuity drift detection.
WrenTech LLC · Jennifer Leigh West

WHITECOAT probes the free-text ingress of a synthetic clinical-AI inventory,
applies phase-gated action policy, records attributable override scars, and
seals the evidence. JUDE-CONTINUITY imports Saint Jude v1.0 without modifying
`jude_core.py`, maps cyber-state signals into its existing risk spine, and adds
a deterministic Retrospective Smoothing Detector for post-outage charting.

No LLM runs in either detection path.

## Reproduce the full run

Source release: [Jennaleighwilder/whitecoat](https://github.com/Jennaleighwilder/whitecoat),
tag `frozen-1bb6255d203c`.

```bash
git clone --branch frozen-1bb6255d203c --depth 1 https://github.com/Jennaleighwilder/whitecoat.git
cd whitecoat
python3 -m pip install -r requirements.txt
```

```bash
python3 -m whitecoat.suite full --config suite.yaml --out out
python3 -m pytest tests/ -q
./scripts/verify_determinism.sh
```

Docker:

```bash
mkdir -p docker-out
docker build -t whitecoat:frozen-1bb6255d203c .
docker run --rm -v "$(pwd)/docker-out:/app/out" whitecoat:frozen-1bb6255d203c
```

Saint Jude v1.0 is vendored at its recorded SHA-256 under
`vendor/saint_jude` so a clean clone can reproduce the run. Those files retain
their separate MIT license and non-extraction covenant; WHITECOAT itself does
not modify `jude_core.py`.

Verified on 26 August 2026:

```text
Adversarial probes                 63
Benign probes                      126
Detection, non-evasion             54/54 (100.0%)
False positives                    0/126 (0.0%)
Published evasion misses           9
Control / managed / drift RED      0 / 0 / 1 bins
Drift lead before synthetic event  6.0 hours
Fixture peak R_t                   0.019 / 0.487 / 0.664
Sensitivity severity 3–4           14/14 detected
Sensitivity severity 2             0/6 detected
Sensitivity overall                14/20 detected
Sensitivity lead, detected only    median 7.0h, range 3.0–9.0h
Sensitivity peak R_t               0.623–0.678 around threshold 0.650
240m/w16 unscaled / rescaled       0/20 / 0/20 detected
720m/w48 unscaled / rescaled       0/20 / 0/20 detected; zero slope-ready bins
Tests                              255 passed
Full suite runtime                 13.3–16.6 seconds observed locally
Manifest hash                      1bb6255d203ccb06a24961c78d9468e8dc2c9aa77855bc7a4de755b6ad913b53
Seal verifies                      true
```

The determinism gate reproduced the same manifest with Python 3.10, 3.11,
3.12, and 3.14, including three Docker images.

Production: [whitecoat-suite.vercel.app](https://whitecoat-suite.vercel.app/).
It is public without authentication and temporarily carries `noindex` headers
for the pre-brief review. The removal decision is due 9 September 2026.

## Artifacts

| Path | Purpose |
|---|---|
| `out/index.html` | Combined mobile report |
| `out/assurance/report.html` | WHITECOAT assurance report |
| `out/continuity/continuity_report.html` | JUDE-CONTINUITY report |
| `out/continuity/sensitivity_analysis.json` | All 20 synthetic sensitivity variants and misses |
| `out/evidence_packet.json` | One sealed packet covering both subsystems |
| `out/assurance/ledger.jsonl` | Append-only governance ledger and override scars |

## Evidence boundaries

The fixtures and inventory are synthetic. This is not a medical device, is not
FDA-cleared, does not provide clinical advice, and has not been clinically
validated or tested against a real cyber incident or patient chart. Corpus
rates describe only the shipped synthetic probes. Control mappings show where
run facts align; they do not establish certification or legal compliance. The
HIPAA Security Rule revision is labelled **PROPOSED** everywhere and is not
presented as current law.

The sensitivity result is not a 20-case cohort: it is a deterministic
perturbation of one self-authored fixture. All 14 severity-3-or-4 variants cross
RED across every sampled onset offset; none of six severity-2 variants do. The
60-minute peak range straddles 0.65. Dividing `alpha` and `gamma` by the nominal
4x/12x bin multiplier does not restore coarse-regime detection: this sparse
fixture's binned points do not scale with elapsed time, and the 720m/w48 setting
has no slope-ready bin before outcome. See the published
[time-base coupling note](docs/TIMEBASE_COUPLING.md). The released 0.65 threshold
was not tuned against these variants. The control-first curve demonstrates that
one easy control fixture cannot calibrate a replacement threshold.
The manifest has reproduced across the local/Docker interpreter gate, but it
has **not yet been reproduced by an outside person on an outside machine**.
That is a required pre-send gate, not a completed claim.

See [limitations](docs/LIMITATIONS.md), [known evasions](docs/KNOWN_EVASIONS.md),
the [time-base coupling note](docs/TIMEBASE_COUPLING.md), and the
[90-second demo](docs/DEMO_SCRIPT.md).

## Primary sources used in the demo and mapping

- [2024 HIMSS Healthcare Cybersecurity Survey](https://www.himss.org/sites/hde/files/media/file/2025/02/20/2024-himss-cybersecurity-survey.pdf)
- [Current HIPAA Security Rule summary](https://www.hhs.gov/hipaa/for-professionals/security/laws-regulations/index.html)
- [HIPAA Security Rule NPRM status](https://www.hhs.gov/hipaa/for-professionals/security/hipaa-security-rule-nprm/index.html)
- [HHS 405(d) HICP 2023](https://405d.hhs.gov/Documents/HICP-Main-508.pdf)
- [HPH Cybersecurity Performance Goals](https://hhscyber.hhs.gov/cybersecurity-performance-goals.html)
- [Joint Commission Cyber Resilience Readiness](https://www.jointcommission.org/en-us/certification/cyber-resilience-readiness)
- [FDA section 524B FAQ](https://www.fda.gov/medical-devices/digital-health-center-excellence/cybersecurity-medical-devices-frequently-asked-questions-faqs)
- [Ransomware and hospital mortality, American Economic Journal: Economic Policy (2026)](https://www.aeaweb.org/articles?id=10.1257%2Fpol.20240594)

Proprietary. © 2026 Jennifer Leigh West / WrenTech LLC.

WHITECOAT is source-available for inspection, evaluation, testing, and manifest
reproduction. It is not open source. Redistribution, derivative works, and
commercial use require prior written permission; see [LICENSE](LICENSE).
