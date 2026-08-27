# Limitations

WHITECOAT Suite is a deterministic assurance demonstration evaluated against
synthetic fixtures. It is not a medical device, is not FDA-cleared, does not
provide clinical advice, and has not been clinically validated.

JUDE-CONTINUITY imports an existing detection engine with a directly
transferable math spine and validates the adapter against synthetic outage
fixtures. It has not been validated against a real cyber incident or any real
patient chart. The Ascension public timeline informs only the broad sequence of
detection, downtime procedures, and phased restoration in one synthetic fixture.

The adversarial scanner does not catch everything. Its known misses are
published in [KNOWN_EVASIONS.md](KNOWN_EVASIONS.md). Encoded payloads, unusual
spacing, quoted instructions, and semantic paraphrase can evade fixed regexes.
No LLM is used in the detection path; that preserves deterministic seals but
limits semantic coverage.

The probe corpus measures performance on its own 63 adversarial and 126 benign
synthetic probes. Those rates do not establish performance on a hospital's live
traffic. A production evaluation requires site-specific ingress sampling,
prospective review, and a genuine adversarial exercise.

The continuity sensitivity sweep is also synthetic and self-authored. It
perturbs one designed fixture; it is not a 20-case cohort and is not validation.
At the released 60-minute / four-bin setting, all 14 variants at acute-
uncertainty severity 3–4 cross RED before the fixed synthetic outcome, across
every sampled onset offset from -3h through +3h. None of six severity-2 variants
cross RED; those six sample offsets -2h, 0h, +1h, and +3h. Overall detection is
14/20. Peak risk spans 0.623–0.678 around the fixed 0.650 threshold. This is an
exact sampled sensitivity floor, not a validated clinical operating envelope.

The proposed time-scale rescaling was tested and did not restore detection on
these fixtures. At 240-minute / 16-bin, the unscaled peak is 0.479–0.537;
dividing `alpha` and `gamma` by four lowers it to 0.372–0.405. At 720-minute /
48-bin, no pre-outcome bin has the required 48-bin history, so the drift term is
zero and both transform settings remain at 0.350. The fixture's maximum binned
points increase only from effort/uncertainty 12/16 to 13/18 and 13/19, not in
proportion to bin duration. The full engineering note is published in
[TIMEBASE_COUPLING.md](TIMEBASE_COUPLING.md).

The multi-hour research path pre-bins timestamps in the JUDE-CONTINUITY adapter
because Saint Jude v1.0's released floor helper is intra-hour. `jude_core.py`
remains unchanged.

The released RED threshold remains 0.65 and was not tuned on drift variants. A
control-first threshold curve is published, but the only control is one easy,
self-authored fixture whose RED count reaches zero by 0.02. It cannot calibrate
a production threshold. The displayed 0.07 default-regime control-plus-margin
candidate is an illustrative failed-calibration diagnostic, not a recommended
threshold.

Control mappings describe evidence alignment, not certification or legal
compliance. Proposed HIPAA Security Rule requirements are labelled PROPOSED and
must not be presented as current law.
