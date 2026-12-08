# M6 findings: can models forecast the market?

*Snapshot `20261207T070637Z`. Every number comes from
[`m6_tables.md`](m6_tables.md) or from
[`notebooks/06_machine_learning.ipynb`](../../notebooks/06_machine_learning.ipynb),
both regenerated from the processed data. Section numbers in brackets, e.g.
[T2], refer to sections of `m6_tables.md`.*

This milestone asks whether models fed with information available at the
time could have forecast three things better than simple rules: whether next
month beats the T-bill, whether a 10% fall is coming within a year, and how
volatile next month will be. It also looks for recurring economic regimes.
The models' limitations are collected in
[`docs/MODEL_LIMITATIONS.md`](../../docs/MODEL_LIMITATIONS.md). **Nothing here
is investment advice, and none of the forecasts is a trading signal.**
Whether any of them would have been worth acting on, after costs, is a
question for M7.

## Summary

1. **Next month's direction could not be forecast.** Both models (a
   regularised logistic regression and gradient-boosted trees) did worse
   than simply quoting the historical share of up months: Brier skill -3.9%
   and -3.7%, AUC 0.53-0.54. Neither was more accurate than always
   predicting "up" (60.8%) [T1].
2. **Falls of 10% or more were ranked a little, not forecast.** The logistic
   model put risky months somewhat ahead of calm ones (AUC 0.58, 90% interval
   0.47-0.69). Months it flagged were followed by a 10% fall 34% of the time,
   against 18% for months it did not flag. But its probabilities were too
   extreme, so it still lost to the base rate (Brier skill -4.1%, interval
   -19.5% to +11.3%). Boosting did worse (-15.7%) [T2].
3. **Volatility was forecastable, and GARCH did it best.** Every forecast
   explained about 40-45% of the variation in next month's log volatility.
   GARCH(1,1) had the lowest QLIKE loss (0.282), ahead of the two models
   (0.329 and 0.334), the EWMA (0.337) and last month's volatility (0.411).
   The models beat last month's volatility but not GARCH [T3].
4. **No comparison survives adjustment.** Across all ten model-versus-baseline
   tests, the smallest Benjamini-Hochberg adjusted p-value is 0.13 [T5].
5. **The economic signals the models leaned on were stable in sign but
   weak.** For 10% falls, a high (lagged) CAPE, a flat yield curve, high
   inflation and high short rates raised the forecast in every one of 52
   yearly refits or nearly so; recent gains lowered it [T6b].
6. **Three regimes are stable enough to describe.** K-Means separates
   expansion (68% of months since 1953), slowdown (20%) and inflationary
   tightening (12%). Inflationary tightening was followed by weaker returns
   (-4.7% a year over the T-bill, adjusted p = 0.054) and by a 10% fall
   within a year in 46% of months, against about 25% otherwise. Four or more
   clusters fall apart when refitted on earlier data [T7].

The literature's expectation, that monthly direction is barely predictable
and volatility is quite predictable, held. What did not hold is that a
flexible model would add anything to the well-established volatility
baseline.

## Design

| Element | Choice |
|---|---|
| Decision date | Each month-end *t*; forecasts may use only what was known at its close |
| Features (15) | Past 1-, 3- and 12-month returns; realised volatility over 1, 3 and 12 months (log); distance below the all-time high; price against its 10-month average; CAPE six months earlier (log); inflation, unemployment change, T-bill level and change, 10-year minus 3-month spread, industrial-production growth, all **as published** (D24) |
| Sample | Features from April 1953 (the 10-year yield starts then); test months January 1975 to the latest month with an outcome |
| Targets | Next month's total return above the T-bill; a daily close at least 10% below today's level within 12 months; next month's realised volatility (log) |
| Validation | Expanding-window walk-forward, refitted each January. Training uses only months whose outcome was complete by the refit (a purge equal to the 1- or 12-month horizon). Hyperparameters chosen on the last 60 months of each training window, with the same purge |
| Models | Logistic regression (C = 0.01, 0.1, 1) or ridge regression (alpha = 1, 10, 100); gradient-boosted trees, depth 2-3, learning rate 0.03-0.1, 150 trees, at least 40 months per leaf (scikit-learn's `HistGradientBoosting`, D25) |
| Baselines | Expanding base rate (outcomes complete at the time); for volatility, last month's realised volatility, EWMA (lambda 0.94) and GARCH(1,1) on daily returns, refitted yearly |
| Scores | AUC, PR-AUC, Brier score, log loss, Brier skill against the base rate, calibration; QLIKE and RMSE of log volatility |
| Uncertainty | 90% circular block-bootstrap intervals (12-month blocks, 24 for the 12-month label); Diebold-Mariano tests with Newey-West errors, BH-adjusted across all comparisons |

Look-ahead is tested directly. Unit tests scramble every input after a
cut-off and confirm that no earlier feature, GARCH forecast or walk-forward
prediction moves (at 1- and 12-month horizons, with tuning switched on). The
notebook repeats the feature check on the real data [notebook §1].

## 1. Next month beats the T-bill [T1]

| Forecast | AUC | Brier | Brier skill (90% interval) | Accuracy |
|---|---|---|---|---|
| Base rate | | 0.239 | | 60.8% |
| Logistic | 0.528 | 0.248 | -3.9% (-8.2% to +0.2%) | 60.1% |
| Boosting | 0.537 | 0.248 | -3.7% (-7.3% to -0.2%) | 57.2% |
| Always "up" | | | | 60.8% |

Both models were slightly but consistently worse than the base rate
(Diebold-Mariano p = 0.06 and 0.07 before adjustment). Their average
forecast ranged from about 40% in their lowest fifth of months to 70-77% in
their highest, but the months they rated highest beat the T-bill no more
often than average (the top fifth: 60% for logistic, 61% for
boosting) [T2a]. The pattern held in both halves of the test period: AUC
0.56-0.58 in 1975-2000 and 0.47-0.48 in 2001-2026, and Brier skill negative
in both [T1].

The logistic model's most stable coefficients say that higher inflation,
higher T-bill yields and stronger industrial production were followed by
slightly worse months, the same direction as M5 found [T6a]. These are
in-sample tendencies that the model could not turn into better forecasts.

No variant tried afterwards changed the verdict. Economic features alone,
market features alone and a fixed, heavily regularised model all lost to
the base rate; market features alone did so clearly (AUC 0.46, p = 0.003)
[notebook §3].

## 2. A 10% fall within 12 months [T2]

| Forecast | AUC (90% interval) | Brier | Brier skill (90% interval) | Flagged months followed by a fall | Others |
|---|---|---|---|---|---|
| Base rate | | 0.202 | | | |
| Logistic | 0.584 (0.47-0.69) | 0.211 | -4.1% (-19.5% to +11.3%) | 34.4% | 18.4% |
| Boosting | 0.496 (0.40-0.60) | 0.234 | -15.7% (-31.8% to +1.1%) | 35.0% | 20.9% |

A month is "flagged" when the forecast is above the training-period base
rate at the time. The logistic model flagged 48% of months and caught 63%
of the falls that followed.

The models could rank risk a little but could not state it as a reliable
probability. In the logistic model's top fifth of forecasts (average 53%),
a fall followed 32% of the time; in its bottom fifth (average 11%), 25% of
the time [T2a]. Too much confidence at both ends cost more than the
ranking gained.

Two things made this task hard beyond the noise:

- **The event's frequency changed.** A 10% fall within a year followed 17%
  of test months in 1975-2000 and 35% in 2001-2026. Before the test period
  it ranged from 8% of months in the 1990s to 69% in the 1930s. The base
  rate drifted only from 38% to 31% over the test period [notebook §2].
- **Tuning on short windows misfired.** In January 1979 and 1980 the
  five-year validation window chose weak regularisation, and the forecast
  stayed above 80% for most of 1978-80. Of those 14 months, one was
  followed by a 10% fall. A fixed, strongly regularised setting avoided this
  and came out slightly ahead of the base rate (+2.3%, p = 0.71), as did
  market features alone (+4.5%, p = 0.48). Both were found after looking
  at the results and neither is significant [notebook §3].

In all or all but one of the 52 refits, the logistic model's coefficients
had the same sign for lagged CAPE (higher: more likely to fall), inflation,
the yield spread (flatter: more likely) and the past 3- and 12-month return
(higher: less likely) [T6b]. These are associations in the training data.
A high CAPE, for example, may coincide with falls because expensive markets
are fragile, or because the post-2000 period happened to have both.

A 6-month version of the label behaved the same way (AUC 0.58, Brier skill
-1.0%) [notebook §3].

## 3. Next month's volatility [T3]

| Forecast | QLIKE (90% interval) | RMSE, log | R², log | Forecast / realised |
|---|---|---|---|---|
| Last month | 0.411 (0.315-0.518) | 0.384 | 0.400 | 1.07 |
| EWMA | 0.337 (0.250-0.440) | 0.355 | 0.443 | 1.09 |
| GARCH(1,1) | 0.282 (0.217-0.362) | 0.358 | 0.445 | 1.18 |
| Linear (ridge) | 0.329 (0.235-0.449) | 0.357 | 0.399 | 1.15 |
| Boosting | 0.334 (0.232-0.456) | 0.352 | 0.396 | 1.11 |

Volatility clusters, so every forecast captures a good share of it. The
models improved on last month's volatility (Diebold-Mariano p = 0.02 and
0.05) and matched the EWMA, but lost to GARCH (p = 0.06 and 0.08) [T5]. GARCH
was best in both halves of the test period, and every forecast did worse in
2001-2026 than in 1975-2000 [T3].

Giving the regression the EWMA as an extra feature narrowed the gap
(QLIKE 0.318) but did not close it [notebook §4]. GARCH has two advantages:
it is fitted on tens of thousands of daily returns, and it pulls volatility
back toward a long-run level. All forecasts missed the true shocks
(October 1987, September 2008, August 2011, March 2020, April 2025), where
realised volatility was 2.5 to 5 times the GARCH forecast. The forecasts differ
mainly in how fast they adjust afterwards.

QLIKE is the main score because it compares variances and is robust to
noise in the realised measure. It penalises low forecasts more than high
ones, which is why the forecasts with the lowest loss ran 10-20% above
realised volatility on average.

## 4. Economic regimes from K-Means [T7]

Seven features: inflation, industrial-production growth, the change in
unemployment, the yield spread, the change in the T-bill yield, 3-month
volatility and the 12-month return, standardised over the whole sample.

**How many regimes.** The silhouette is highest for two clusters (0.30) and
nearly as high for three (0.27). It drops for four or more. Refitted on
data ending in 1975, 1985, 1995, 2005 or 2015, three clusters agree with the
full-sample version at an adjusted Rand index of 0.78-0.92. Four clusters
fall to 0.39-0.84 and five to 0.34-0.78. Three is the most detail the data
support [T7a, T7b].

| Regime | Share of months | Inflation | IP growth | Yield spread | Next month, over T-bill (annualised) | 10% fall within a year |
|---|---|---|---|---|---|---|
| Expansion | 68% | 2.6% | +4.5% | 1.4 | +7.8% | 25% |
| Slowdown | 20% | 3.7% | -4.0% | 2.2 | +14.3% | 23% |
| Inflationary tightening | 12% | 8.2% | +2.7% | -0.2 | -4.7% | 46% |

Inflationary tightening covers 1969-70, 1973-74, mid-1978 to late 1981 with
a short break, brief spells in 1966, 1989, 2000 and 2006, and April 2022 to
October 2023. The
weaker returns that followed (14 points a year below other months, adjusted
p = 0.054) agree with the M5 finding on high inflation. Slowdowns,
when the market had often already fallen, were followed by above-average
returns (p = 0.24) [T7d, T7e].

These regimes use hindsight: the standardisation and the clusters use the
whole sample, and no forecast in this milestone uses them.

## What the results do and do not say

- **"No skill" here means no skill for these features, models and test
  months.** Other information (earnings revisions, credit spreads, options
  data, intraday prices) was not tried. Neither were other models.
- **Ranking is not calibration.** A drawdown model with an AUC of 0.58 is
  better than a coin at ordering months, and still loses to a constant
  probability on Brier score. Which one matters depends on how a forecast
  would be used, the question M7 takes up.
- **The test period is one path.** 600 months contain about 50 independent
  years for the 12-month label and a handful of major falls. The intervals
  are wide for that reason.
- **Associations are not causes.** A model that leans on CAPE or the yield
  curve is fitting a historical correlation. It says nothing about whether
  valuations or rates cause falls.

## Uncertainty and limitations

The full list, by task, is in
[`docs/MODEL_LIMITATIONS.md`](../../docs/MODEL_LIMITATIONS.md). The ones
that matter most for this report:

- **Revised data.** Economic features use FRED's latest vintage with
  publication lags (D7). Unemployment and industrial production have been
  revised since first release, which, if anything, flatters the models.
- **Small, shifting samples.** The 10% fall label had about 160 positive
  months in the test period, mostly in a few clustered episodes. Its
  frequency doubled between the two halves.
- **Hyperparameter choice is noisy.** A five-year validation window chose
  very different settings from year to year, and once produced the worst
  episode in the test period.
- **XGBoost was not used.** It cannot load on this machine without the
  OpenMP runtime. scikit-learn's histogram gradient boosting is the same
  family of algorithm (D25). A different implementation could give somewhat
  different numbers but is unlikely to change the conclusions.
- **Post-hoc variants.** The variants in notebook §3-4 were tried after
  seeing the main results. Their small positive results are expected by
  chance.

## Figures

- `reports/figures/m6_forecast_skill.png`: Brier skill of each probability
  model against the base rate, with 90% intervals.
- `reports/figures/m6_calibration.png`: forecast probability against how
  often the event happened, for both probability tasks.
- `reports/figures/m6_drawdown_probability.png`: the logistic model's
  probability of a 10% fall, with the months that were followed by one
  shaded.
- `reports/figures/m6_volatility_forecasts.png`: realised volatility
  against the GARCH and linear-model forecasts.
- `reports/figures/m6_coefficients_drawdown.png`: the drawdown model's
  standardised coefficients at each yearly refit.
- `reports/figures/m6_regimes.png`: K-Means regimes beneath the real
  total-return index.
- Interactive versions are in `reports/figures/interactive/`:
  - `m6_drawdown_probability.html` (hover for each month's forecasts, the
    outcome and the worst fall that followed);
  - `m6_volatility.html` (all forecasts against realised volatility);
  - `m6_regimes.html` (hover for each month's regime).

  They load plotly.js from its CDN, so viewing them needs an internet
  connection.

## Reproducing

```bash
uv run python scripts/build_data.py         # processed data from the snapshot
uv run python scripts/run_m6_analysis.py    # walk-forward runs, scores, figures (about 3 minutes)
```

Results are in `data/results/m6/` as Parquet and CSV:
- every month's forecasts (`predictions_*`), including the latest months whose
  outcome is not yet known;
- the features and labels;
- the hyperparameters chosen at each refit (`refits`).
