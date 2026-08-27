# Saint Jude v1.0 time-base coupling

## Finding

Saint Jude v1.0's point transforms and drift window are coupled to the time bin.
Changing `bin_minutes` without an explicit point-generation model changes two
different things at once:

1. the number of effort and uncertainty points aggregated before the sigmoid;
2. the physical horizon and warm-up period represented by `w_bins`.

`jude_core.py` remains unchanged. This note records the adapter experiment so a
future engine revision can define the contract explicitly.

## Released calculation

```text
E_t = sigmoid(alpha0 + alpha * effort_points)
U_t = sigmoid(gamma0 + gamma * uncertainty_points)
D_t = max(0, U_t - U_(t-w)) + max(0, E_(t-w) - E_t)
S_t = ema_lambda * S_(t-1) + (1 - ema_lambda) * D_t
R_t = 0.65 * S_t + 0.35 * J_n
```

Released defaults are `bin_minutes=60`, `w_bins=4`, `alpha0=gamma0=-2.0`,
`alpha=gamma=0.35`, and `ema_lambda=0.7`.

## Paired synthetic experiment

The same 20 deterministic drift variants were run under five regimes. The
rescaled regimes divide `alpha` and `gamma` by the bin-size multiplier while
holding the intercepts fixed.

| Regime | Physical slope lookback | alpha = gamma | Slope-evaluable bins before outcome | Detected at 0.65 | Peak R_t |
|---|---:|---:|---:|---:|---:|
| 60m / w4, released | 4h | 0.3500 | 556 | 14/20 | 0.623–0.678 |
| 240m / w16, unscaled | 64h | 0.3500 | 124 | 0/20 | 0.479–0.537 |
| 240m / w16, alpha/gamma divided by 4 | 64h | 0.0875 | 124 | 0/20 | 0.372–0.405 |
| 720m / w48, unscaled | 576h | 0.3500 | 0 | 0/20 | 0.350 |
| 720m / w48, alpha/gamma divided by 12 | 576h | 0.0292 | 0 | 0/20 | 0.350 |

The proposed transform rescaling does not restore detection on this fixture.
At 240 minutes it lowers the peak further. At 720 minutes the transform cannot
matter before the outcome because no bin has the required 48-bin history; the
drift term is zero and the score is limited to the `0.35 * J_n` component.

## Why a mechanical divisor is insufficient

The fixture is event-sparse. Its maximum aggregated effort/uncertainty points
are `12/16` at 60 minutes, `13/18` at 240 minutes, and `13/19` at 720 minutes.
They do not scale as 1x/4x/12x with bin duration. Dividing the sigmoid slopes by
the nominal bin multiplier therefore changes the dynamic range without matching
the data-generating process.

## Contract for future retargeting

- Treat the released parameters as a 60-minute operating contract.
- Before changing `bin_minutes`, specify whether input points are counts, rates,
  maxima, or another aggregation and calibrate the transform to that process.
- Report the physical lookback (`bin_minutes * w_bins`) and the number of bins
  that can actually compute a slope before the outcome.
- Keep transform scaling and slope-horizon changes as separate experimental
  factors.
- Do not tune the RED threshold on the drift fixtures.

This is a synthetic engineering finding, not clinical validation.

## Preregistered next experiment — proposed, not run

Status: recorded after frozen build
`1bb6255d203ccb06a24961c78d9468e8dc2c9aa77855bc7a4de755b6ad913b53`.
It is not part of that sealed evidence and must not be described as a result.

The failed coarse-bin experiment changed resolution and slope horizon together.
Coarse aggregation is a low-pass operation: intra-bin variation is discarded
before the sigmoid and difference operator run, so transform rescaling cannot
recover it. The next experiment will change slope horizon while preserving the
released signal resolution.

### Fixed design

- Hold `bin_minutes=60`.
- Hold `alpha0=gamma0=-2.0`, `alpha=gamma=0.35`, and RED `=0.65`.
- Sweep `w_bins` over `4, 12, 24, 48, 96`, representing 4h, 12h, 24h,
  48h, and 96h physical slope horizons.
- Cross each horizon with `ema_lambda=0.70, 0.85, 0.95`.
- Reuse the same 20 variants, seed `20260826`, control fixture, and fixed
  synthetic outcome time.
- Report severity-2 and severity-3-or-4 strata separately, including peak
  pre-outcome `R_t`, detection count, first-crossing lead, elevated-risk
  duration, and control RED bins.
- Keep threshold 0.65 fixed; do not select parameters from drift results.

### Prediction stated in advance

At fixed 60-minute resolution, widening the slope horizon to 12–48 hours is
predicted to increase the median pre-outcome peak for the six severity-2
variants relative to released `w_bins=4`, because the comparison can span more
of the effort/uncertainty divergence without discarding hourly variation.
Severity-3-or-4 detection is predicted to remain 14/14 and the control is
predicted to remain at zero RED bins.

Increasing `ema_lambda` toward 0.95 is predicted to extend the persistence of a
drift signal but reduce and delay its initial peak. It is not predicted to
rescue a poorly chosen slope horizon by itself. The 96-hour horizon is included
as a boundary condition and may dilute or delay the signal.

### Decision rule

The slope-horizon hypothesis is supported only if at least one 12–48-hour
horizon, at a fixed EMA value, raises the severity-2 median pre-outcome peak by
at least 0.03 over `w_bins=4`, preserves 14/14 detection at severity 3–4, and
keeps the control at zero RED bins. It is falsified on this fixture if no
12–48-hour horizon meets those conditions. Any severity-2 RED crossings are
secondary results and will be reported, not used to redefine the criterion.

The EMA-memory prediction is evaluated separately: higher lambda must increase
signal persistence while producing an equal or later first crossing and an
equal or lower initial peak. Failure of that pattern falsifies the stated EMA
mechanism on this fixture.
