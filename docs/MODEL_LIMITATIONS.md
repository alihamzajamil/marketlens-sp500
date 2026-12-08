# Model limitations (M6)

What the M6 models are, what they were tested on, and what they should not
be used for. Results are in
[`reports/findings/M6_machine_learning.md`](../reports/findings/M6_machine_learning.md);
code is in `src/marketlens/models/`.

## What all the models share

| | |
|---|---|
| Purpose | Research: to test whether information available at each month-end forecast the next month or year better than simple rules |
| Not for | Trading, allocation or any decision about real money. Not investment advice |
| Data | US large-cap stocks (S&P 500 and predecessors), monthly decisions; features from April 1953 |
| Test period | January 1975 to the latest month with a known outcome; one historical path |
| Validation | Expanding window, refitted each January, purge equal to the label horizon, hyperparameters chosen inside each training window (D25) |
| Information timing | Market features from closes up to the decision date; economic features as published (D24); CAPE lagged six months. Checked by perturbation tests |

### Limitations common to every task

1. **One path, few independent events.** About 620 test months, but only
   about 50 independent years for the 12-month label and a handful of large
   falls and volatility shocks. Intervals are wide, and a different history
   could have ranked the models differently.
2. **Revised economic data.** FRED serves the latest vintage. Unemployment
   and industrial production have been revised since first publication, so
   the features contain slightly more information than investors had (D7).
   This flatters the models, not the baselines.
3. **The world changed during the test.** The frequency of 10% falls
   doubled between 1975-2000 and 2001-2026, interest rates spent a decade near
   zero, and inflation was low for most of the period and then spiked.
   Models fitted on the past were tested on conditions they had rarely seen.
4. **Hyperparameter choice is unstable.** A 60-month validation window is
   short and serially correlated. The chosen setting changed from year to
   year, and in 1979-80 a weakly regularised choice produced very
   overconfident forecasts.
5. **Limited search.** Two model families, small grids and 15 features.
   Credit spreads, earnings revisions, options and intraday data were not
   used. A negative result is about this setup, not about forecasting in
   general.
6. **Implementation substitution.** Gradient boosting uses scikit-learn's
   `HistGradientBoosting*` rather than XGBoost, which cannot load here
   without the OpenMP runtime (D25).
7. **Associations only.** Coefficients describe what moved with outcomes in
   the training data. They are not causal effects.

## Next month beats the T-bill

- **Output:** probability that next month's total return beats the T-bill.
- **Result:** no skill. Both models lose to the historical base rate (Brier
  skill about -4%), and neither beats always predicting "up" on accuracy.
- **Failure mode:** forecasts vary (40-75%) while outcomes barely do, so the
  models add noise to a nearly constant probability.
- **Do not use:** as a timing signal of any kind.

## A 10% fall within 12 months

- **Output:** probability that a daily close in the next 12 months is at
  least 10% below the close at the decision date.
- **Result:** some ranking (logistic AUC 0.58, interval 0.47-0.69), no
  calibrated skill (Brier skill -4.1%; boosting -15.7%).
- **Failure modes:**
  - probabilities too extreme at both ends;
  - very high forecasts through 1978-80, with one month in 14 followed by a
    fall;
  - a base rate the model is trained against that itself drifted far from
    the test-period frequency.
- **Label caveats:**
  - overlapping 12-month windows, so consecutive labels share most of their
    outcome;
  - measured on daily closes, so a brief intraday low does not count, and a
    fall that recovers within days does.
- **Do not use:** as a calibrated probability. At most, as a rough ranking
  of risk, and only alongside the base rate.

## Next month's realised volatility

- **Output:** forecast of next month's annualised standard deviation of
  daily price returns.
- **Result:** forecastable (R² of log volatility about 0.40-0.45 for every
  forecast), but GARCH(1,1) beats both models on QLIKE. The models beat only
  last month's volatility.
- **Failure modes:**
  - every forecast misses sudden shocks (1987, 2008, 2011, 2020, 2025) by a
    factor of 2.5 to 5;
  - log-scale models need a variance correction, which depends on the
    validation errors at each refit.
- **Measurement caveat:** realised volatility from 21 or so daily closes is
  itself a noisy estimate. QLIKE is used because it is robust to that noise.

## K-Means regimes

- **Output:** one of three regimes per month (expansion, slowdown,
  inflationary tightening).
- **Result:** stable across random starts (adjusted Rand at least 0.98) and
  reasonably stable when refitted on earlier data (0.78-0.92). Four or more
  clusters are not stable.
- **Limitations:**
  - fitted with full-sample standardisation, so labels use hindsight;
  - descriptive only, and not used as a predictor;
  - names are given by hand from the cluster profiles and must be checked
    if the data change (`CLUSTER_NAMES` in `scripts/run_m6_analysis.py`).
