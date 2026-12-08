# Analytical Methodology (draft)

This is the plan of record for how each question will be answered. It will be
refined milestone by milestone; any change to a definition here gets noted in
`DECISIONS.md` so earlier results can be traced.

## 1. Return conventions

**Three return series, always labelled.**
- *Price return*: index level only.
- *Total return*: price plus reinvested dividends.
- *Real total return*: total return deflated by CPI-U (`CPIAUCNS`; Shiller CPI
  before 1913).

Unless a chart or table says otherwise, investor-facing results use **real or
nominal total return**. Price-only returns understate long-run wealth by
roughly the dividend yield each year, which historically is a large share of
the total; showing them alone would be misleading.

**Simple vs log returns.** Reported returns are simple returns. Log returns are
used internally where additivity matters (aggregation, some regressions).

**CAGR** is the geometric rate: `(V_end / V_start) ** (1 / years) - 1`, with
years measured in calendar time (days / 365.25), not observation counts.

**Annualisation.** Volatility scales by √252 for daily and √12 for monthly
returns. This assumes no autocorrelation, which is roughly true for monthly
index returns but not for Shiller's averaged prices (Q6) — another reason not
to use those for risk metrics.

**Sharpe ratio**: mean excess return over the 3-month T-bill, divided by the
standard deviation of excess returns, annualised. Reported from 1934, when
`TB3MS` begins. Earlier periods get no Sharpe ratio rather than an invented
risk-free rate.

**Sortino ratio**: mean excess return over the T-bill divided by downside
deviation, where downside deviation is the root-mean-square of
`min(excess return, 0)` over *all* periods (not only the negative ones). The
second convention is common and inflates the ratio; we will state which one
we use on every display.

## 2. Overlapping windows and honest inference

Rolling returns ("the 20-year return starting every month since 1928") reuse
the same data many times. 1,000 overlapping 20-year windows contain roughly
five independent observations. Treating them as 1,000 data points produces
confidence that does not exist.

Rules:
- Every rolling-window statistic is reported with the **number of
  non-overlapping windows** alongside the overlapping count.
- Means of overlapping-window returns use **Newey–West (HAC)** standard errors
  with lag ≥ window length, or a **moving block bootstrap** with block length
  ≥ window length.
- "Probability of a positive return over *h* years" is reported as an
  empirical frequency with a block-bootstrap interval, and the text says
  plainly that long horizons rest on few independent periods.

**As implemented in M2.** Rolling returns are indexed by start month. The
interval on the share of positive windows is a 90% *circular* block bootstrap
of monthly returns (block length = horizon, 2,000 resamples, fixed seed).
The mean calendar-year return gets a t-interval, which is appropriate because
calendar years don't overlap. No interval is attached to means of overlapping
windows; they are reported as descriptive statistics only. Code:
`analytics/rolling.py`, `analytics/inference.py`.

## 3. Drawdowns and crash episodes (M3)

**Drawdown** at *t* = `level_t / max(level_0..t) - 1`, computed on daily data
from 1928. Computed separately for price, total-return and real total-return
series, because they tell different recovery stories.

**Episode**: from a running peak, through the trough, to the first close that
regains the prior peak. An episode is classified by its maximum depth:

| Class | Max decline from peak |
|-------|-----------------------|
| Pullback | 5% to < 10% |
| Correction | 10% to < 20% |
| Bear market | 20% to < 30% |
| Severe bear market | ≥ 30% |

These thresholds are conventions, not natural categories; results for other
thresholds will be available in the code.

**Avoiding the two classic errors:**
- *Overlapping events.* A 35% decline also crosses 5%, 10% and 20%. Each
  episode produces at most **one event per threshold**, dated on the first
  close at or below that threshold. A new event at the same threshold requires
  a new peak first.
- *Look-ahead in event dating.* Forward returns are measured from the
  **threshold-crossing date**, which an investor could have observed, never
  from the trough, which is only known afterwards. Trough-based numbers may be
  shown for description but will be labelled as hindsight.

**Survivorship and censoring.** Episodes are detected algorithmically from the
full series, so the study is not limited to famous crashes. An episode that
has not yet recovered is **right-censored**: it is kept, and recovery times
are summarised with a Kaplan–Meier estimate rather than by dropping
unrecovered cases (which would bias recovery times downward).

**Forward returns** after a threshold event (1, 3, 5 years) are compared with
the unconditional distribution of forward returns over the same horizons and
period, using a block bootstrap for the difference. Event counts for the
deeper thresholds will be small (likely a dozen or so), and results will be
presented with that in mind.

**As implemented in M3.**
- Episodes are detected on daily price closes. Two definitions are used,
  from the all-time high (primary) and swing declines (D20).
- Investor outcomes are measured on the total-return index and on that index
  deflated by monthly CPI.
- Forward returns start at the close of the crossing day. They end on the
  first close on or after the anniversary, and are annualised over the
  actual calendar time.
- Significance comes from the shifted-event test (D22), not a block
  bootstrap.
- Recovery medians are Kaplan-Meier estimates, with the episode in progress
  censored.
- Code: `analytics/drawdowns.py`, `analytics/events.py`,
  `analytics/crashes.py`.

## 4. Seasonality and calendar effects (M4)

Calendar patterns are the area most prone to data mining, so the bar is
deliberately high.

- Effects examined: month of year, quarter, day of week (1953+ only, Q2),
  turn of month, presidential-cycle year.
- Statistics per bucket: mean, median, hit rate, volatility, count.
- Tests: Kruskal–Wallis across all buckets; per-bucket Welch t-test against
  all other buckets; binomial test for hit rates.
- **Multiple comparisons**: 12 months × several metrics will produce
  "significant" results by chance. p-values are adjusted with
  Benjamini–Hochberg, and both raw and adjusted values are shown.
- **Stability**: every effect is re-estimated on the first and second halves of
  the sample and by sub-period. An effect that flips sign is reported as such.
- **Presidential cycle**: there are only ~24 full cycles since 1928. A power
  calculation will be shown alongside the results so readers can see how
  large an effect would need to be to be detectable at all.
- Findings are written as "historically observed, statistically
  distinguishable / not distinguishable from noise", never as trading advice.

**As implemented in M4.**
- Samples (D23): monthly and quarterly total returns from 1928; daily price
  returns from 1953 for weekday and turn of month; calendar-year total
  returns, 1928-2025, for the presidential cycle. Shiller's 1871-1927
  monthly averages serve only as a rough out-of-sample check.
- Each bucket is compared with all other buckets using three tests:
  - Welch t on the mean;
  - Mann-Whitney on ranks;
  - binomial on the hit rate, against the overall share.
- Kruskal-Wallis is run across buckets.
- Every test is listed in one register. BH adjustment is applied within each
  family and across the register.
- Each family reports its minimum detectable difference (80% power, 5%
  level).
- Stability uses two halves and four quarter-century sub-periods (1953-2026
  splits for daily data), with a `same_sign` flag.
- Turn of month is the last trading day and the first three of the next.
- Seasonal volatility is the monthly standard deviation of daily returns,
  annualised. Months with fewer than 15 sessions are dropped. It is tested on
  the log scale, so crash months cannot dominate.
- Notebook 04 adds the following robustness checks:
  - label-permutation tests, including one against the most extreme of the
    twelve months;
  - trimming of extreme observations;
  - decade-by-decade estimates.
- Code: `analytics/seasonality.py` (statistics),
  `analytics/calendar_effects.py` (families and tables).

## 5. Macroeconomic analysis (M5)

- Relationships are studied two ways, kept clearly apart:
  1. *Contemporaneous* (how markets behaved during high inflation) — uses the
     reference period of the data.
  2. *Predictive* (does today's known inflation predict next year's return) —
     uses lagged, publication-aware values only.
- Regressions of forward returns on lagged macro variables use HAC standard
  errors appropriate to the overlap of the forward window. Out-of-sample R²
  against the historical-mean forecast (Campbell–Thompson) is reported, since
  in-sample R² for return prediction is famously optimistic.
- **Regimes** (inflation × growth):
  - Inflation: year-over-year CPI-U change.
  - Growth: year-over-year real GDP (1947+); `INDPRO` as a monthly proxy back
    to 1920, reported separately.
  - High/low split: in descriptive work, the full-sample median (labelled as
    such). In predictive work, an expanding-window median, so a regime label
    at *t* uses only data up to *t*.
- Recessions (`USREC`) are used only to describe market behaviour in and
  around recessions, never as a predictor (NBER dates are announced months
  later).
- Every finding in this section is phrased as association. Where a causal
  story exists in the literature it may be cited, but not claimed from our
  regressions.

**As implemented in M5** (D24).
- Two macro tables: `macro_monthly` dated by the period a value describes
  (contemporaneous work) and `macro_monthly_available` dated by publication
  (CPI and unemployment one month later, GDP two, rates and yields at once).
  Predictive work uses only the second.
- Returns are excess log returns over the 3-month T-bill. The risk-free rate
  for a month is the previous month-end's TB3MS / 1200. The forward return
  for horizon *h* is stored at its decision date *t*.
- In-sample slopes use Newey-West errors with max(2, ceil(1.5h)) lags. For
  12-month horizons a non-overlapping (every 12th month) regression is
  reported as a check.
- Out of sample:
  - an expanding window, at least 240 months before the first forecast;
  - a forecast at *t* trains only on returns already complete at *t*
    (start ≤ *t* − *h*);
  - Campbell-Thompson R² against the training mean, and the Clark-West
    one-sided p;
  - BH adjustment across all 18 predictor × horizon rows.
- Regimes:
  - GDP growth (1948+) is the primary growth measure; industrial production
    (1928+) is secondary. Quarterly GDP is given to each month of its
    quarter.
  - Description uses full-sample median thresholds, labelled as hindsight.
  - A real-time version uses expanding medians (at least 120 months) of
    published values, and labels at *t* are compared with the return in
    *t*+1.
  - Group means are tested against all other months with a HAC dummy
    regression (12 lags). BH adjustment is applied within each table.
- Annual analysis: calendar-year real and nominal total returns against the
  same, previous and next year's macro change, with Pearson and Spearman
  correlations.
- Recessions are NBER months, used only descriptively. For each recession:
  - the market peak is the high in the 24 months before it starts;
  - the low is searched from the month before the start to 12 months after
    the end.
- Code: `analytics/macro.py` (statistics), `analytics/macro_effects.py`
  (tables).

## 6. Machine learning (M6)

**Tasks** (subject to your choice at M6): sign of next-month return;
probability of a ≥10% drawdown within the next 6 or 12 months; next-month
realised volatility; regime clustering.

**Validation**: expanding-window walk-forward, refit at fixed intervals (e.g.
yearly), with a **purge/embargo gap equal to the label horizon** so that a
12-month-ahead label never straddles the train/test boundary.
Hyperparameters are chosen inside each training window only.

**Features** are lagged by their publication lag (Q14) and use no information
after the decision date. A leakage test (see Architecture) guards this.

**Baselines every model must beat:**
- Classification: historical base rate (expanding mean) and "always up".
- Volatility: last month's realised volatility, EWMA, and GARCH(1,1).
- Returns: the expanding historical mean.

**Metrics**: ROC-AUC, PR-AUC, Brier score, log loss and calibration curves for
classifiers; precision/recall at decision thresholds chosen in-sample;
QLIKE and RMSE for volatility; Diebold–Mariano tests for forecast
comparisons. Confidence intervals on metrics via block bootstrap.

**Clustering** (K-Means, possibly a Gaussian HMM if justified): fit on
standardised, lagged features. Cluster labels are checked for stability across
refits; unstable regimes will be reported as unstable.

The expected result, based on the literature, is that monthly direction is
barely predictable and volatility is quite predictable. The report will say
whichever turns out to be true in our data.

**As implemented in M6** (D25).
- Tasks:
  - next month's total return above the T-bill;
  - a daily close at least 10% below the decision-date close within 12
    months (6 months as a check);
  - next month's realised volatility (log);
  - K-Means regimes.
- Features: 15 per month from April 1953, listed in `models/features.py`.
  Economic values are as published; CAPE is lagged six months for Shiller's
  earnings delay.
- Walk-forward from January 1975:
  - refit each January;
  - training on decision dates up to the refit minus the label horizon;
  - hyperparameters chosen by log loss (classifiers) or mean squared error
    (volatility) on the last 60 training months, with the same purge
    between those and the rows fitted.
- Models:
  - logistic or ridge regression on standardised features;
  - gradient-boosted trees (scikit-learn `HistGradientBoosting*`), depth 2-3,
    at least 40 months per leaf.
- Volatility models forecast log volatility. Their variance forecast is
  exp(2m + 2s²), using the validation error variance s², so that QLIKE
  compares like with like.
- Baselines:
  - the expanding base rate of completed outcomes (the "always up" rule
    enters through accuracy only);
  - for volatility: last month's realised volatility, EWMA (lambda 0.94)
    and GARCH(1,1) on daily returns. GARCH is refitted each January on data
    up to the previous month-end and updated daily within the year.
- Scores:
  - Brier skill against the base rate, AUC, PR-AUC, log loss, calibration
    in five equal bins;
  - precision and recall when the forecast exceeds the training base rate;
  - QLIKE, plus RMSE and R² on log volatility.
- Uncertainty and comparisons:
  - intervals from a circular block bootstrap (12-month blocks; 24 for the
    12-month label);
  - Diebold-Mariano tests with Newey-West errors, BH-adjusted across all
    ten comparisons.
- Clustering:
  - seven standardised features (full sample, descriptive only);
  - the number of clusters set by silhouette and by stability: adjusted Rand
    index across ten random starts, and across refits on data ending in
    1975, 1985, 1995, 2005 and 2015.
- Leakage tests: features, GARCH forecasts and walk-forward predictions are
  unchanged when every input after a cut-off is scrambled.
- Code: `src/marketlens/models/`.

## 7. Backtesting (M7)

- **Data**: daily total-return index for the equity leg (see D6), T-bill
  return for cash.
- **Execution**: a signal computed from the close on day *t* changes the
  position at the close of day *t+1*. Opens are unreliable before 1962 (Q1),
  so next-close execution is used throughout for consistency.
- **Costs**: a per-trade cost in basis points of traded value (default 5 bps,
  with sensitivity at 0, 10 and 25 bps). No taxes, leverage or shorting in the
  base case; taxes are discussed qualitatively.
- **Comparability**: all strategies run on identical date ranges. Results are
  shown for the full period and for sub-periods (by decade and by regime).
- **Dollar-cost averaging vs lump sum**: evaluated across *every* possible
  start month, not one chosen window. Cash waiting to be invested earns the
  T-bill rate, otherwise DCA is unfairly penalised.
- **Buy the dip**: cash is held (earning T-bills) until a drawdown threshold is
  hit. The opportunity cost of waiting is part of the result.
- **Parameter honesty**: for strategies with parameters (MA lengths, momentum
  look-backs, dip thresholds), the full grid of results is shown, not the best
  cell. Where useful, the deflated Sharpe ratio is reported to account for
  the number of variants tried.

**As implemented in M7** (D26).
- Period: close of 31 January 1934, the first month with a T-bill rate, to
  the last complete month. Every rule and buy-and-hold use the same days.
- Cash: the month's T-bill return (previous month's 3-month rate / 12),
  spread evenly over the month's trading days.
- Engine: daily. A target weight set at close *t* is reached at close
  *t+1*, at a cost of cost x |change in weight|. Between trades the weight
  drifts with relative returns. No shorting or leverage.
- Rules, with the headline setting in bold, fixed before any result was
  seen:
  - price above its 50/100/150/**200**-day average, checked daily;
  - month-end price above its 6/8/**10**/12-month average;
  - 3/6/9/**12**-month total return above T-bills (absolute momentum),
    checked monthly;
  - equity weight = 10/**15**/20% / annualised volatility of the last 63
    daily returns, capped at 1, reset monthly.
  Signals use the price index; returns use the total-return index.
- Forecast rules, from January 1975, on the M6 logistic forecasts: in the
  market when P(beat T-bills next month) > 50%; out when P(10% fall within
  12 months) exceeds the training base rate.
- Statistics from month-end wealth: CAGR, real CAGR (CPI-U), volatility,
  Sharpe and Sortino against T-bills, maximum drawdown, worst 12 months,
  time in the market, trades and turnover per year.
- Luck:
  - each rule's Sharpe ratio minus buy-and-hold's, with a circular block
    bootstrap (12-month blocks) interval and p-value, BH-adjusted across
    all 15 variants;
  - deflated Sharpe ratio (Bailey and Lopez de Prado, 2014) of the best
    variant. The hurdle is buy-and-hold's Sharpe ratio plus the expected
    maximum of 15 Sharpe ratios with no edge, given their spread.
- Breakdowns: by decade, NBER recession and expansion, and the M5
  inflation-growth regimes (both with hindsight dating).
- Lump sum against 6, 12 and 24 monthly instalments, and against waiting
  for a 5-30% fall, from every month-end since January 1934. The dip is
  measured from the highest close since the start (main) and from the
  all-time high (check). Money not yet invested earns T-bills. Costs are
  left out because every dollar is bought once in each approach.
- Code: `src/marketlens/backtest/`.
