# M5 findings: the stock market and the economy

*Snapshot `20261207T070637Z`. Every number comes from
[`m5_tables.md`](m5_tables.md) or from
[`notebooks/05_macro.ipynb`](../../notebooks/05_macro.ipynb), both of which
are regenerated from the processed data. Section numbers in brackets, e.g.
[T3], refer to sections of `m5_tables.md`.*

This report describes how US stocks behaved under different economic
conditions. **Every relationship in it is an association, not a cause.**
Inflation, interest rates, growth and stock prices all respond to common
forces (monetary policy, oil shocks, wars, financial crises), and several of
the relationships below changed sign over time. Nothing here is investment
advice.

## Summary

1. **The market moves before the economy.** Each year's real return is as
   correlated with *next* year's GDP growth (r = 0.32) as with this year's
   (r = 0.31), and most strongly with next year's change in unemployment
   (r = -0.42). The market peaked a median of three months before
   recessions began, and bottomed before the recession ended in 14 of 15
   cases [T5; notebook §1, §4].
2. **High inflation was the clearest bad environment.** In years with
   inflation above 6%, real returns averaged -4.5% and were negative in 11 of
   17 years. Below 6%, inflation made little difference. The 17 years come
   from only three episodes [T2].
3. **Economic regimes rank inconsistently.** Since 1948, low-inflation
   months returned +11.8% to +14.1% a year after inflation, against +3.0% to
   +5.7% for high-inflation months. But no regime differs significantly from
   the others after adjustment, and the ranking within the low- and
   high-inflation pairs reverses between 1948-1986 and 1987-2026 [T3;
   notebook §3].
4. **Recessions hurt, but the timing matters more than the average.** Real
   returns averaged -4.0% a year in recession months against +10.8% in
   expansions, yet the median return over a whole recession was -0.9%, and
   7 of 15 recessions ended with the market higher than when they began [T5].
5. **Interest-rate relationships were unstable.** After a year of rising
   fed funds rates, the next month's real return averaged +1.3% a year
   against about 11% otherwise. That gap was 18 points a year in 1955-1990 and
   zero in 1991-2026. Stocks and bond yields moved in opposite directions
   from the 1960s to the 1990s, together in the 2000s and 2010s, and in
   opposite directions again since 2021 [T6, T7; notebook §5-6].
6. **Inverted yield curves preceded 7 of the 10 recessions since 1955**,
   with two false alarms (1966, and the 2022-24 inversion so far). They said
   little about the next year's stock return [T6b].
7. **VIX anticipates volatility but overstates it.** Month-end VIX explains
   about half the variation in the next month's realised volatility, and was
   above it in 83% of months (by about 4 points on average) [T8].
8. **Published economic data did not reliably forecast returns.** Several
   predictors look significant in sample, but out of sample none beat the
   historical average after adjusting for 18 tests; the best out-of-sample
   R-squared is 1.6%, and interest-rate predictors at 12 months did much
   worse than the average [T9; notebook §8].

## Data and definitions

| Element | Definition |
|---|---|
| Market returns | Monthly total returns from Jan 1928 (month-end closes) to Oct 2026; real returns deflated by CPI-U; calendar-year returns 1928-2025 for annual comparisons |
| Inflation | CPI-U (not seasonally adjusted), year over year |
| Growth | Real GDP, year over year, from 1948 (primary); industrial production from 1928 (longer history) |
| Rates | Fed funds (1954+), 3-month T-bill (1934+), 10-year Treasury (1953+), 10-year minus 3-month spread |
| Recessions | NBER dates (FRED `USREC`), 15 since 1928 |
| Volatility | VIX month-end close (1990+); realised volatility of daily returns, annualised |
| Annualised | Monthly means × 12 and standard deviations × √12 (arithmetic, so not comparable with the compound returns of M2); forward returns in the predictive tests are excess log returns over the T-bill |

Two ways of lining up the data are kept apart (D24):

- **Contemporaneous** ([T1]-[T3], [T5]-[T7]): each economic value is dated by
  the period it describes. These tables show what happened together. They do
  not show what an investor could have known.
- **Real time** ([T4], [T6a], [T9]): each value is used only from the month it
  was published (CPI and unemployment one month later, GDP two months after
  the quarter ends; FRED's latest vintage, see limitations).

## 1. Inflation [T1, T2]

| Inflation that year | Years | Mean nominal | Mean real | Real negative |
|---|---|---|---|---|
| below 0% | 8 | +9.0% | +12.8% | 37.5% |
| 0-2% | 29 | +13.6% | +12.2% | 31.0% |
| 2-4% | 36 | +14.4% | +11.1% | 19.4% |
| 4-6% | 8 | +16.0% | +10.6% | 12.5% |
| above 6% | 17 | +4.1% | -4.5% | 64.7% |

Up to 6%, the real return barely changed with inflation. Above it, nominal
returns *fell* rather than rising to compensate, so real returns were
negative on average. The correlation between inflation and real returns
across all years is modest (r = -0.18, p = 0.07; rank correlation -0.21,
p = 0.04), and with nominal returns it is zero. The effect is concentrated
in the high-inflation tail.

The 17 years above 6% come from 1941-1951, 1969-1981, 2021-2022 and 1990.
That is three episodes, and years within an episode are not independent,
so the -4.5% is better read as "high-inflation episodes have been bad for
stocks" than as a precise estimate.

## 2. Economic regimes [T3, T4]

Inflation and growth split at their 1948-2026 medians (2.9% and 3.0%):

| Regime (real GDP, 1948+) | Months | Real return, annualised | 90% interval | Volatility | Adjusted p vs rest |
|---|---|---|---|---|---|
| High inflation, high growth | 254 | +5.7% | +1.5% to +9.9% | 14.1% | 0.239 |
| High inflation, low growth | 218 | +3.0% | -3.8% to +9.9% | 17.2% | 0.176 |
| Low inflation, high growth | 217 | +11.8% | +7.5% to +16.0% | 12.7% | 0.239 |
| Low inflation, low growth | 255 | +14.1% | +9.7% to +18.5% | 14.2% | 0.145 |

*Intervals are ±1.645 HAC standard errors (2.6, 4.2, 2.6 and 2.7 points).*

- **Low inflation was better than high inflation.** That is the one
  comparison that holds in both halves of the sample and in the
  industrial-production version back to 1928.
- **Stagflation was the most volatile regime** (17.2% a year).
- **No regime is significantly different** from the others once four
  comparisons are adjusted for, and the regimes come in multi-year runs, so
  the 944 months contain far fewer independent observations.
- **The order within each pair is not stable.** In 1948-1986 low inflation
  with *low* growth was best (+20.6%) and high inflation with high growth
  worst (+3.0%). In 1987-2026 low inflation with *high* growth was best
  (+15.4%) and stagflation worst (-1.0%) (notebook §3).
- **In real time the regime was often misidentified.** Using data as
  published and medians known at the time, the label matched the hindsight
  label in 69% of months. Months labelled high inflation and high growth in
  real time were followed by +1.3% a year, but the difference is not
  significant after adjustment (p = 0.077) [T4].

## 3. Growth, unemployment and the timing of the market [T1; notebook §1]

| Real return in year *t* against | r | p |
|---|---|---|
| GDP growth in year *t-1* | -0.26 | 0.024 |
| GDP growth in year *t* | +0.31 | 0.006 |
| GDP growth in year *t+1* | +0.32 | 0.004 |
| Change in unemployment, year *t* | -0.18 | 0.110 |
| Change in unemployment, year *t+1* | -0.42 | <0.001 |

Stocks did well in years of strong growth, but they did equally well in the
year *before* strong growth, and somewhat worse in the year after. The
strongest relationship is with next year's fall in unemployment. This is
the pattern expected if prices respond to news about the economy before the
statistics record it, and it explains the predictive results in §7.

## 4. Recessions [T5]

| | Months | Real return, annualised | Volatility | Median realised volatility |
|---|---|---|---|---|
| Expansion | 998 | +10.8% | 15.4% | 11.8% |
| Recession | 188 | -4.0% | 30.2% | 18.3% |

Recession months were worse on average (difference p = 0.023) and twice as
volatile. Around individual recessions:

- **The market peaked before the recession began**, a median of three months
  earlier (range: 1 to 14 months).
- **The low came before the recession ended in 14 of 15 cases.** The
  exception is 2001, when the market kept falling until September 2002.
- **Over the recession as a whole, the median total return was -0.9%**, and
  7 of the 15 ended with the market higher than when they began. The worst
  were 1929-33 (-76.4%), 2008-09 (-35.0%) and 1937-38 (-23.6%).
- **Two years after a recession began**, the median market was 18.9% higher
  than in the month before it started, and 11 of 15 were higher (notebook §4).

NBER dates recessions months after the fact, so none of this was usable in
real time. By the time a recession was confirmed, most of the market's
decline, and often its recovery, had already happened.

## 5. Interest rates and Treasury yields [T1, T6, T7]

**Changes in rates over a calendar year** were essentially uncorrelated with
that year's real return: r = -0.04 for the T-bill, -0.02 for fed funds,
-0.11 for the 10-year yield, none significant.

**After the Fed had been raising rates** (fed funds up more than half a point
over 12 months), the next month's real return averaged +1.3% a year,
against +10.9% after flat and +11.9% after falling rates (adjusted p = 0.020).
The gap survives a control for inflation (-8.9 points a year, p = 0.018),
but it is a pre-1990 result:

| Next month's real return, annualised | 1955-1990 | 1991-2026 |
|---|---|---|
| After rising rates | -3.4% | +9.2% |
| After roughly flat rates | +9.0% | +11.8% |
| After falling rates | +17.6% | +5.6% |

One plausible reading is that hikes before 1990 mostly fought inflation that
was already hurting stocks, while later hikes more often came in strong
economies. Either way, a relationship that held for 35 years and then
disappeared is not a dependable one.

**The yield curve.** The 10-year minus 3-month spread went negative in 13
separate spells since 1953. Seven of the ten recessions since 1955 began
within 24 months of an inversion, with lead times of 1 to 17 months. It
missed 1957, 1960 and 1990, and gave false alarms in 1966 and from November
2022 (25 months inverted, no recession by the end of the data). The real
return in the 12 months after an inversion began ranged from -26.4% to
+29.1%, so it was a recession signal, not a stock-market one.

**Stocks and bond yields** [T7]:

| Decade | Correlation of monthly stock return with change in 10-year yield |
|---|---|
| 1960s | -0.26 |
| 1970s | -0.40 |
| 1980s | -0.26 |
| 1990s | -0.26 |
| 2000s | +0.10 |
| 2010s | +0.32 |
| 2020s (to 2026) | -0.15 |

When inflation was the main risk, rising yields went with falling stocks.
In the low-inflation 2000s and 2010s, yields rose on good growth news,
which stocks liked too. The relationship turned negative again after
inflation returned in 2021.

## 6. VIX and market volatility [T8]

| Months | Mean VIX | Mean realised next month | VIX above realised | Correlation | R-squared |
|---|---|---|---|---|---|
| 442 | 19.5 | 15.4 | 83.3% | 0.72 | 0.51 |

VIX tracked the level of volatility well. The regression slope is 0.93, so
a five-point higher VIX went with roughly five points more realised
volatility. But it ran about four points above what followed, the premium
investors pay for protection. After month-ends with VIX at 30 or more,
12-month excess returns averaged +19.2%, but those 33 months come from a
handful of crises and overlap heavily, so this is not 33 independent
observations.

## 7. Do published economic data predict returns? [T9]

Each of nine series, as published, was used to forecast the excess return
over T-bills for the next 1 and 12 months:

- **In sample**, several look significant: higher inflation, short-term rates
  and GDP growth were followed by lower returns, and higher or rising
  unemployment by higher ones (one-month slope p-values from 0.009 to
  0.03). At the 12-month horizon, using one observation per year instead of
  overlapping windows, none is significant at 5%.
- **Out of sample**, expanding-window forecasts starting after 20 years of
  data beat the historical average by at most 1.6% of the squared error
  (change in unemployment, 12 months). Interest-rate predictors at
  12 months did much worse than the average (10-year yield -20.7%, spread
  -12.6%, fed funds -8.2%, T-bill -5.4%).
- **After adjusting for 18 tests**, no predictor's Clark-West test is
  significant (smallest adjusted p 0.20).
- **Most of the small positive results are fragile.** Unemployment change
  and GDP growth at 12 months turn negative with a 30-year instead of a
  20-year training window. Only one-month inflation stays positive across
  windows and periods, at around half a percent (notebook §8).

The negative growth slope is the market-leads-economy pattern again: by the
time strong growth is published, prices have already risen.

## Correlation versus causation

None of the methods here can separate cause from coincidence or common
cause. Specific reasons for caution:

- **Common causes.** The 1970s combined high inflation, rising rates, oil
  shocks and recessions. Any of them, or the policy response, could account
  for the poor returns, and the data cannot tell them apart.
- **Reverse timing.** Stocks moving before the economy means a correlation
  between returns and growth partly reflects markets anticipating growth,
  not growth driving markets.
- **Changing relationships.** The stock-bond correlation, the rate-hike
  effect and the regime rankings all changed sign within the sample. A
  stable causal mechanism would not behave this way, or would at least need
  a further variable to explain the change.
- **Few episodes.** Fifteen recessions, three high-inflation episodes and a
  handful of VIX spikes are small samples, however many months they cover.

## Uncertainty and limitations

- **Revised data.** FRED serves today's vintage. GDP in particular has been
  revised since first publication, so the "as published" series contain
  slightly more information than investors had at the time (D7, Q13). The
  real-time GDP results are, if anything, optimistic.
- **Publication lags are approximate.** One month for CPI and unemployment
  and two for GDP are conservative for recent decades and close for the
  early years, but not exact release dates.
- **Regime thresholds.** Medians are one choice among many. The hindsight
  version uses information from the whole sample. The real-time version
  avoids that, but its threshold drifts over time.
- **Overlap and persistence.** HAC standard errors and non-overlapping
  checks reduce, but do not remove, the overstatement of significance in
  regressions with persistent predictors.
- **Monthly data only.** Within-month timing (for example, the day CPI is
  released) is not studied.
- **One market, one century.** All results come from the US over a period
  of unusual economic success; other markets may differ.

## Figures

- `reports/figures/m5_regime_timeline.png`: real total-return index with
  recessions shaded, above a lane for each regime.
- `reports/figures/m5_regime_returns.png`: real return (with 90% intervals)
  and volatility by regime, for both growth measures.
- `reports/figures/m5_inflation_bands.png`: every year's real return by that
  year's inflation.
- `reports/figures/m5_macro_scatter.png`: each year's real return against
  inflation, GDP growth, unemployment change and 10-year yield change.
- `reports/figures/m5_recession_paths.png`: the total-return index from 12
  months before to 24 months after each recession began.
- `reports/figures/m5_stock_bond_correlation.png`: rolling five-year
  correlation of stock returns with changes in the 10-year yield.
- `reports/figures/m5_vix_vs_realized.png`: month-end VIX against the next
  month's realised volatility.
- `reports/figures/m5_oos_r2.png`: out-of-sample R-squared for each
  predictor and horizon.
- Interactive versions are in `reports/figures/interactive/`:
  - `m5_regimes.html` (hover for each month's regime);
  - `m5_macro_scatter.html` (switch the economic measure, hover for the
    year);
  - `m5_recession_paths.html` (hover to identify each recession).

  They load plotly.js from its CDN, so viewing them needs an internet
  connection.

## Reproducing

```bash
uv run python scripts/build_data.py         # processed data from the snapshot
uv run python scripts/run_m5_analysis.py    # tables, regimes, figures
```

Results are in `data/results/m5/` as Parquet and CSV, including the monthly
regime labels (`regime_labels`) and every out-of-sample regression
(`predictive`).
