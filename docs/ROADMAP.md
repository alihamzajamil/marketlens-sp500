# Roadmap

One milestone at a time. Each milestone ends with tests, a completion report
and an explicit approval before the next one starts.

| # | Milestone | Status |
|---|-----------|--------|
| 0 | Planning and architecture | Approved 2026-12-07 |
| 1 | Data collection and engineering | Approved 2026-12-07 |
| 2 | EDA and historical performance | Approved 2026-12-07 |
| 3 | Crashes and recovery | Approved 2026-12-07 |
| 4 | Seasonality and calendar effects | Approved 2026-12-07 |
| 5 | Macroeconomic analysis | Approved 2026-12-08 |
| 6 | Machine learning and predictive analytics | Approved 2026-12-08 |
| 7 | Strategy backtesting | Approved 2026-12-08 |
| 8 | Streamlit dashboard | Built 2026-12-08, awaiting approval |
| 9 | Testing, documentation, deployment | Not started |

## Milestone outlines

**M1 — Data.** Ingestors for Yahoo, FRED, CBOE and Shiller with snapshotting;
parsers (including the Shiller date and header quirks); constructed monthly and
daily total-return series; lag-aware monthly macro panel; validation checks and
cross-source reconciliation; data quality report and data dictionary;
`scripts/build_data.py` that rebuilds everything from a snapshot.
*Exit:* raw → processed runs offline from fixtures in tests; constructed TR
tracks `^SP500TR`; every gap and fill is accounted for in the quality report.

**M2 — EDA.** `analytics/returns.py`, `risk.py`, `rolling.py`; decade tables;
growth of $10,000 (nominal and real, price and total return); rolling-return
distributions with overlap-aware intervals; best/worst periods.
*Exit:* every formula unit-tested against hand calculations; findings report
quotes only regenerated numbers.

**M3 — Crashes.** Drawdown and episode detection, crash database (Parquet +
CSV), threshold-event forward returns, recovery times with censoring.
*Exit:* episode detection tested on synthetic paths with known answers;
results cross-checked against well-documented episodes (1929, 1987, 2008,
2020).

**M4 — Seasonality.** Calendar statistics, heatmaps, significance tests with
multiple-comparison control and sub-period stability.

**M5 — Macro.** Contemporaneous and predictive relationships, regimes,
HAC regressions, out-of-sample R².

**M6 — ML.** Feature/label pipeline, walk-forward harness with purge/embargo,
baselines, models, evaluation, leakage tests, limitations document.

**M7 — Backtesting.** Engine, strategies, cost sensitivity, DCA vs lump sum
over all start dates, sub-period and regime breakdowns.

**M8 — Dashboard.** Eight sections reading precomputed results; filters,
explanations, sources and caveats on every page.

**M9 — Hardening.** Full review, reproducibility check from a clean
environment, documentation set, deployment instructions.

## Open items carried forward

- D7: ALFRED first-release vintages. M6 ran on the latest vintage with
  publication lags (option a); still open if you want first-release data.
- Ken French market returns as an independent check on 1928–1987 total
  returns: not added. In M2 the constructed series was checked against
  well-documented decade returns and drawdown dates instead. Still available
  if a second source is wanted.
- XGBoost installs but cannot load on this Mac until the OpenMP runtime is
  present (`brew install libomp`). M6 used scikit-learn's histogram gradient
  boosting instead (D25); XGBoost stays in the `ml` extra in case it is
  wanted later.
