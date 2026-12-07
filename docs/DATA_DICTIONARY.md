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
