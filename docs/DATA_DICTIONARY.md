# Data Dictionary

Processed tables live in `data/processed/` as Parquet and are rebuilt by
`scripts/build_data.py`. A test fails if a processed column is missing from
this document, so it stays in step with the code.

**Units.** Returns, growth rates and inflation are **decimals** (0.01 = 1%).
Interest rates, yields, spreads and unemployment are **percent**, as published
by FRED (4.5 = 4.5%). Index levels are in index points.

**Dates.** Daily tables are indexed by trading date. Monthly tables are indexed
by the last calendar day of the month the value describes. Quarterly values
sit on the quarter's last month.

## market_daily

One row per S&P 500 trading day, 1927-12-30 onward.

| Column | Type | Description |
|--------|------|-------------|
| `close` | float | S&P 500 price index close (`^GSPC`). Pre-1957 values are the S&P 90 and back-calculated composites. Before June 1952 there are no Saturday sessions in the source, so a Monday return can span two sessions. |
| `price_return` | float | Close-to-close price return. NaN on the first row. |
| `tr_return` | float | Daily total return (price plus dividends). Where `tr_source` is `constructed`, Shiller's monthly dividend is spread evenly over the month's trading days. Where it is `official`, the return comes from `^SP500TR`. |
| `tr_index` | float | Total-return index, compounded from `tr_return` and starting at the first close (17.66). Directly comparable with `close` for the effect of dividends. |
| `tr_source` | str | `constructed` (1927-12-30 to 1988-01-04) or `official` (from 1988-01-05). |
| `vix_close` | float | CBOE VIX close on the same date. NaN before 1990-01-02. VIX values on days the equity market was closed are not included. |

## market_monthly

One row per complete month, 1871-01 onward. The current month is excluded
until it is complete.

| Column | Type | Description |
|--------|------|-------------|
| `price` | float | Month-end close from 1927-12; Shiller's monthly **average** price before that (see `price_source`). |
| `price_source` | str | `month_end_close` or `shiller_monthly_average`. Averaged prices understate volatility and drawdowns; use them for long-horizon return statistics only. |
| `dividend` | float | Shiller dividend per share at an **annual rate**, in index points. One twelfth of it is attributed to each month. The latest one or two quarters are absent in the source. |
| `earnings` | float | Shiller earnings per share at an annual rate, in index points. Same lag as dividends. |
| `cape` | float | Shiller's cyclically adjusted P/E (price / 10-year average real earnings). Starts 1881. |
| `price_return` | float | Monthly price return. |
| `total_return` | float | Monthly total return. Up to and including 1927-12: `(P_t + D_t / 12) / P_{t-1} - 1` on Shiller data. From 1928-01: compounded from `market_daily.tr_return`, so monthly and daily figures agree exactly. |
| `return_basis` | str | `average_to_average` (pre-1928), `average_to_close` (1927-12 only, the splice month), `close_to_close` (1928 onward). Returns with different bases are not comparable. |
| `cpi` | float | CPI-U, not seasonally adjusted (BLS via FRED `CPIAUCNS`) from 1913; Shiller's CPI before. |
| `cpi_source` | str | `bls_cpi_u_nsa` or `shiller`. |
| `cpi_interpolated` | bool | True where a single missing month was filled by geometric interpolation (2025-10, which BLS never published). |
| `inflation` | float | Month-over-month change in `cpi`. |
| `real_total_return` | float | `(1 + total_return) / (1 + inflation) - 1`. NaN for months whose CPI is not yet published. |
| `tr_index` | float | Nominal total-return index from 1871-01, starting at that month's price. |
| `real_tr_index` | float | Inflation-adjusted total-return index from 1871-01. |
| `vix_close` | float | Last VIX close in the month. NaN before 1990. |

## macro_monthly

Macroeconomic values indexed by the **reference period** they describe. Use
this view for descriptive analysis. Nothing is filled: quarterly GDP is NaN in
the first two months of each quarter.

| Column | FRED id | Unit | Description |
|--------|---------|------|-------------|
| `cpi_nsa` | CPIAUCNS | index | CPI-U, not seasonally adjusted. Primary inflation series (essentially unrevised). |
| `cpi_sa` | CPIAUCSL | index | CPI-U, seasonally adjusted. Only for month-to-month comparisons. |
| `unemployment_rate` | UNRATE | % | Civilian unemployment rate. |
| `fed_funds_rate` | FEDFUNDS | % | Effective federal funds rate, monthly average. From 1954-07. |
| `tbill_3m` | TB3MS | % | 3-month Treasury bill, secondary market, monthly average. Risk-free rate. |
| `treasury_10y` | GS10 | % | 10-year constant-maturity Treasury yield, monthly average. |
| `industrial_production` | INDPRO | index | Industrial production index. Monthly growth proxy back to 1919. |
| `nber_recession` | USREC | 0/1 | NBER recession month. Announced months or years after the fact: **descriptive use only**. |
| `real_gdp` | GDPC1 | bn chained $ | Real GDP, seasonally adjusted annual rate, on the quarter's last month. |
| `term_spread_10y2y` | T10Y2Y | % | Monthly mean of the daily 10y minus 2y spread. NaN for months with fewer than 15 daily observations. From 1976-06. |
| `inflation_yoy` | derived | decimal | 12-month change in `cpi_nsa`. NaN where either month is missing (e.g. 2025-10, 2026-10). |
| `industrial_production_yoy` | derived | decimal | 12-month change in `industrial_production`. |
| `term_spread_10y3m` | derived | % | `treasury_10y - tbill_3m`. Longer history than the 10y-2y spread. |
| `real_gdp_growth_yoy` | derived | decimal | Change in `real_gdp` from the same quarter a year earlier. |

## macro_monthly_available

The same columns as `macro_monthly`, except `nber_recession`, re-indexed to the
month each value became **publicly available**. A value for reference month *m*
with publication lag *L* appears at month *m + L*. Lags come from
`config/sources.toml` and are recorded in `data/processed/build.json`. Quarterly
GDP is carried forward through the two months between releases, because that
is the latest figure anyone could have seen. Use this view for anything
predictive.

## Interim tables

`data/interim/` holds each source parsed to a table at its native frequency,
with no values filled, dropped or adjusted beyond type and date
standardisation:

| Table | Content |
|-------|---------|
| `sp500_price_daily`, `sp500_tr_daily` | Yahoo OHLCV for `^GSPC` and `^SP500TR`. Open/high/low equal the close before ~1962; volume is unreliable. |
| `vix_cboe_daily` | CBOE VIX open/high/low/close. |
| `shiller_monthly` | Shiller price (monthly average), dividend, earnings, CPI, long rate, CAPE. Includes Shiller's estimated recent rows. |
| `fred_<column>` | One table per FRED series, named by its column above. Daily series keep their market-holiday blanks. |

## Derived results: M3 crash database

Written by `scripts/run_m3_analysis.py` to `data/results/m3/` (Parquet and CSV).
These are regenerated from the processed tables, not inputs.

**`crash_database`**: one row per decline of 5% or more from an all-time high
in the daily price index.

| Column | Meaning |
|--------|---------|
| `peak`, `peak_level` | Record close the decline started from. |
| `trough`, `trough_level` | Lowest close before the record was regained (or before the data ends). |
| `depth` | `trough_level / peak_level - 1` (negative). |
| `recovery` | First close at or above `peak_level`; empty if not yet. |
| `days_peak_to_trough`, `days_trough_to_recovery`, `days_peak_to_recovery` | Calendar days; run to the last close for an unrecovered episode. |
| `recovered`, `price_recovered` | Whether the price index regained the record within the data. |
| `depth_class` | pullback (5-10%), correction (10-20%), bear market (20-30%), severe bear market (30%+). |
| `total_even`, `real_even` | First date after the trough on which the total-return index, or the CPI-deflated total-return index, regained its value at `peak`. |
| `years_to_even_price`, `years_to_even_total`, `years_to_even_real` | Years from `peak` to recovery on each measure (to the end of the data if not yet). |
| `total_recovered`, `real_recovered` | Whether each measure got back to even. |

**`swings_10`, `swings_20`, `swings_30`**: swing declines of at least that size.
Columns: `peak`, `crossing` (first close the threshold below the peak), `trough`,
`end` (first close the same percentage above the trough; empty while the
decline is still running), the levels, `depth`, `days_peak_to_trough`,
`ended`, `depth_class`.

**`events_new_high`, `events_swing`**: one row per threshold event. Columns:
`threshold`, `date` (crossing day), `drawdown_from_high`, the annualised
forward returns `total_{1,3,5}y` and `real_{1,3,5}y` (empty where the window
runs past the data), and `suspect_date` (the event falls on a close flagged
under D19 or on the day after one).

## Derived results: M4 calendar effects

Written by `scripts/run_m4_analysis.py` to `data/results/m4/` (Parquet and
CSV). Families: `month`, `quarter`, `weekday`, `turn_of_month`, `cycle`
(presidential cycle). Returns are decimals: monthly, quarterly or annual for
the first and last, daily for weekday and turn of month.

**`<family>_effects`**: one row per bucket, compared with all other buckets.

| Column | Meaning |
|--------|---------|
| `count`, `mean`, `median`, `std` | Observations in the bucket and their summary. |
| `hit_rate` | Share of returns above zero. |
| `difference_vs_rest` | Bucket mean minus the mean of all other buckets. |
| `welch_p`, `welch_p_adjusted` | Welch t-test on the means; BH-adjusted within the family. |
| `rank_p` | Mann-Whitney rank test of the same comparison. |
| `hit_rate_p`, `hit_rate_p_adjusted` | Binomial test of the hit rate against the overall share; BH-adjusted within the family. |

**`<family>_stability`**: `difference_vs_rest` for the full sample and each
sub-period (columns named by years, e.g. `1928-1976`). `same_sign` is true
when every sub-period has the full-sample sign.

**`power`**: per family, `observations`, `per_bucket` (median bucket size),
`std`, `minimum_detectable_difference` (80% power, 5% level) and
`kruskal_wallis_p`.

**`register`**: every test run in M4. Columns: `family`, `bucket` (`all` for
Kruskal-Wallis), `test`, `p`, `p_adjusted_in_family` (empty for
Kruskal-Wallis) and `p_adjusted_all_tests`.

**`month_frequencies`**: per month, the share of years up, up more than 5%
and down more than 5%. **`month_early`**: month statistics for 1871-1927
from Shiller's monthly averages (rough check only). **`year_by_month`**:
monthly total returns as a year x month grid.

**`volatility_by_month`**: realised volatility (annualised standard deviation
of daily price returns within a month) by calendar month. Columns: `months`,
`median`, `mean`, `p90`, `ratio_vs_rest` (typical volatility relative to other
months, from mean log volatility), and `welch_p`, `welch_p_adjusted` on log
volatility.


## Derived results: M5 macro analysis

Written by `scripts/run_m5_analysis.py` to `data/results/m5/` (Parquet and
CSV). Unless a column says otherwise:
- group means are 12 × the average simple monthly return, and volatilities
  are √12 × the monthly standard deviation (decimals);
- forward returns in `predictive` and `vix_bands` are excess log returns over
  the T-bill;
- "real" means after CPI inflation, and "excess" means over the T-bill;
- `*_p_adjusted` is Benjamini-Hochberg within the table;
- group tests are HAC dummy regressions against all other months.

| Table | One row per | Contents |
|-------|-------------|----------|
| `annual_panel` | calendar year | `total_return`, `real_return`, `inflation` (Dec/Dec CPI), `gdp_growth`, `ip_growth`, year-on-year changes in unemployment, T-bill, fed funds and 10-year yield (percentage points), `recession_months` |
| `annual_correlations` | driver and timing | `first_year`, `years`, Pearson and Spearman correlations with real returns and their p-values, and Pearson with nominal returns |
| `inflation_bands` | inflation band | `years`, `mean_total`, `mean_real`, `median_real`, `share_real_negative`, `worst_real` (annual decimals) |
| `regime_thresholds` | growth measure | full-sample median inflation and growth (%) that split the regimes |
| `regime_labels` | month | regime under the GDP and the IP definition (missing before each series starts) |
| `regimes_gdp`, `regimes_ip` | regime | `months`, `share_of_time`, `annual_mean_nominal`, `annual_mean_real` and its HAC `annual_mean_real_se`, `real_difference_vs_rest` with raw and adjusted p, `real_hit_rate`, `annual_volatility`, `median_realized_volatility` (from daily returns) |
| `regimes_realtime` | regime | next month's real return under expanding-median labels from published data; same group columns as `rate_direction` |
| `recessions` | NBER recession | `start`, `end`, `months`, `return_during` and `real_return_during` (total, not annualised), `market_peak`, `peak_months_before_start`, `market_low`, `low_months_from_end` (negative: before the end), `decline_to_low` |
| `recession_months` | state (recession, expansion) | group statistics of monthly real returns, plus `median_realized_volatility` |
| `recession_paths` | month from the month before each recession starts (−12 to +24) | total-return index (nominal) relative to that month, one column per recession |
| `rate_direction` | fed funds direction over the past year | next month's real return by rising, roughly flat (within ±0.5 points) or falling rates |
| `yield_curve_inversions` | inversion spell (10-year below 3-month) | `first_month`, `months_inverted`, `next_recession` within 24 months, `months_to_recession`, `real_return_next_12m` |
| `stock_bond_decades` | decade | correlation of the monthly stock total return with the month's change in the 10-year yield (Pearson, Spearman, p-values). Negative means stocks and bond prices moved together |
| `stock_bond_rolling` | month | the same correlation over the past 60 months |
| `vix_forecast` | (one row) | month-end VIX against next month's realised volatility: means, `share_vix_above_realized`, `correlation`, `slope`, `slope_p`, `r_squared` |
| `vix_bands` | VIX band | `months`, `mean_realized_next_month`, `mean_excess_next_12m`, `share_excess_next_12m_positive` |
| `predictive` | predictor × horizon (1, 12 months) | `first_month`, `observations`, in-sample `slope` with HAC `slope_p`, `r_squared`, `slope_p_nonoverlapping` (12-month only), `oos_first_month`, `oos_r2` (Campbell-Thompson), `clark_west_p` and `clark_west_p_adjusted` (across all rows) |

## Derived results: M6 machine learning

Written by `scripts/run_m6_analysis.py` to `data/results/m6/` (Parquet and
CSV). Dates are decision month-ends. Forecasts dated *t* use only
information known at *t*, and outcomes describe what came after *t*.
Probabilities and rates are decimals.

| Table | One row per | Contents |
|-------|-------------|----------|
| `features` | month from 1953-04 | the 15 model features (see `FEATURE_LABELS` in `models/features.py`): log returns, log realised volatilities, `drawdown` below the all-time high, `trend_10m`, `cape_lagged` (log), and as-published `inflation`, `unemployment_change`, `tbill`, `tbill_change`, `term_spread`, `ip_growth` (percent or points) |
| `labels` | month from 1928-01 | `excess_next_month` (total return over the T-bill), `up` (1 if positive), `worst_12m` (lowest daily close in the next 12 months relative to today's, minus 1), `drawdown` (1 if `worst_12m` ≤ -10%), `log_volatility_next` |
| `predictions_up`, `predictions_drawdown` | test month from 1975-01 | `outcome` (missing where not yet known), `base_rate`, `logistic`, `boosting` (forecast probabilities), `threshold` (training base rate at the refit, used for flagging); drawdown also has `worst_12m` |
| `predictions_volatility` | test month | `realized` next-month volatility and the forecasts `last_month`, `ewma`, `garch`, `linear`, `boosting` (annualised) |
| `scores_up`, `scores_drawdown` | forecast | `auc`, `pr_auc`, `brier`, `log_loss`, `brier_skill` (against the base rate), `accuracy` (forecast > 50%), flagging scores `share_flagged`, `precision`, `recall`, `rate_when_not_flagged`, and 90% bootstrap bounds `auc_low/high`, `brier_skill_low/high`. Row `majority_outcome` gives the accuracy of always predicting the more common outcome |
| `scores_*_by_period` | half of the test period (and model) | the same scores within 1975-2000 and 2001-2026 |
| `scores_volatility` | forecast | `qlike` with bootstrap bounds, `rmse_log`, `r2_log`, `mean_ratio` (forecast / realised) |
| `comparisons` | model × benchmark | Diebold-Mariano test: `mean_improvement` (benchmark loss minus model loss), `dm_statistic`, `dm_p`, `dm_p_adjusted` (BH across all rows) |
| `calibration` | task × forecast × bin (1-5) | `mean_forecast`, `observed_rate`, `months` in five equal-sized bins |
| `refits` | task × model family × refit | `trained_through` (last training month), `training_months`, `chosen` hyperparameters, `validation_loss`, `validation_error_variance`, `training_mean` |
| `coefficients_up`, `coefficients_drawdown` | refit | logistic coefficients on standardised features |
| `cluster_labels` | month from 1953-04 | `cluster` (1-3, numbered by average inflation) and its `name` |
| `cluster_silhouettes` | number of clusters (2-6) | average silhouette |
| `cluster_stability` | number of clusters (2-5) | adjusted Rand index: `seeds_min` across random starts, `to_YYYY` for a fit on data to that year |
| `cluster_profile` | regime | months, share of time, number of `spells`, and the average of each clustering feature |
| `cluster_outcomes` | regime | next month's excess return (annualised group statistics as in M5's `regimes_realtime`), `mean_volatility_next`, `share_drawdown_12m` |

## Derived results: M7 backtesting

Written by `scripts/run_m7_analysis.py` to `data/results/m7/` (Parquet and
CSV). Returns, rates and shares are decimals; Sharpe ratios are annualised.
Strategy names are short labels (`200-day average`, `12-month momentum`, ...);
`buy and hold` is the benchmark.

| Table | One row per | Contents |
|-------|-------------|----------|
| `grid` | strategy × cost (0, 5, 10, 25 bps) | `family`, `headline` (setting fixed in advance), `cagr`, `real_cagr`, `volatility`, `sharpe`, `sortino`, `max_drawdown`, `worst_12m`, `time_in_market` (average equity weight), `trades_per_year`, `turnover_per_year` (sum of absolute weight changes), `final_wealth` (from 1.0) |
| `monthly_wealth` | month-end from 1934-01 | wealth of every strategy at 5 bps, starting at 1.0 |
| `versus_buy_and_hold` | strategy | `sharpe_difference` (rule minus buy-and-hold) with 90% bootstrap bounds `difference_low/high`, `difference_p`, `difference_p_adjusted` (BH across variants), `return_difference` (12 x mean monthly gap) |
| `deflated_sharpe` | (one row) | `best_variant`, `variants_tried`, `buy_and_hold_sharpe`, `observed_sharpe_annual`, `hurdle_annual`, `deflated_sharpe` (probability) |
| `by_decade` | decade | compound annual return of buy-and-hold and each headline rule |
| `by_recession`, `by_regime` | strategy × state | `months`, `annual_mean` (12 x mean monthly return), `annual_volatility`, `time_in_market` |
| `forecast_summary` | strategy, from 1975-01 | as `grid`, for the two M6 forecast rules, buy-and-hold and the headline rules at 5 bps |
| `forecast_versus_buy_and_hold` | strategy | as `versus_buy_and_hold`, from 1975-01 |
| `instalments` | instalments (6, 12, 24) × horizon (12-240 months) | `starts`, `first_start`, `last_start`, `share_lump_sum_ahead`, `median_ratio`, `mean_ratio`, `ratio_p10`, `ratio_p90` (ratio = instalment wealth / lump-sum wealth) |
| `instalments_detail` | start month-end | `lump_sum`, `instalments` (wealth per 1.0 invested), `ratio`, for 12 instalments over 120 months |
| `dips` | fall reference × dip (5-30%) × horizon (36, 120 months) | as `instalments`, plus `share_never_bought` and `median_days_waited` (trading days) |
| `dips_detail` | start month-end | `lump_sum`, `dip_strategy`, `bought`, `days_waited`, `ratio`, for a 10% fall since the start over 120 months |
