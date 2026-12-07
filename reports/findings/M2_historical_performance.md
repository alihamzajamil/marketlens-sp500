# M2 findings: historical performance of the S&P 500

*Snapshot `20261207T070637Z`. Every number here comes from
[`m2_tables.md`](m2_tables.md) or from
[`notebooks/02_historical_performance.ipynb`](../../notebooks/02_historical_performance.ipynb),
both of which are regenerated from the processed data. Section numbers in
brackets, e.g. [T1], point to the table they come from.*

This report describes what happened. It does not forecast anything and it is
not investment advice. The S&P 500 is one index in one country, and the past
century was an unusually good one for the US economy.

## Summary

| | Price only | Total return | Real total return |
|---|---|---|---|
| Compound annual return, Dec 1927 to Oct 2026 | 6.33% | 10.23% | 6.96% |
| $1 grew to | $429 | $15,143 | $776 (1927 dollars) |
| Worst decline, peak to trough | -86.2% (daily) | -83.6% (daily) | -78.9% (month-end) |
| Calendar years with a gain | 67.4% | 73.5% | 68.4% |

[T1, T3]

1. **Dividends and inflation each move the answer by 3 to 4 points a year.**
   The index price compounded at 6.3%. Reinvested dividends lifted that to
   10.2%, and inflation took it back down to 7.0%. Any statement about "the
   market's return" that doesn't say which of the three it means is
   ambiguous by a factor of 35 in final wealth.
2. **The average year is not the growth rate.** The mean calendar-year total
   return was 12.1%, nearly two points above the 10.2% compound rate. Volatility
   accounts for the gap.
3. **Returns are fat-tailed.** Monthly returns more than four standard
   deviations from the mean happened 10 times; a normal distribution would
   predict 0.08. Volatility and Sharpe ratios understate how bad the bad
   periods were.
4. **Holding longer narrowed the range of outcomes a great deal, but the
   evidence is thinner than the window counts suggest.** Every 20-year window
   since 1928 had a positive real return, but those 947 windows contain only 4
   independent periods. Starting the sample in 1871 instead turns up a 20-year
   real loss.
5. **Real returns varied far more by decade than nominal ones.** Real decade
   returns ranged from -3.4% a year (2000s) to +16.7% (1950s). The 1970s made
   money in nominal terms and lost it in real terms.

## Data and scope

- **Primary period:** December 1927 to October 2026, 98 complete calendar
  years. It begins at the first month-end close and ends at the last month
  with published CPI. All risk measures use this period.
- **Extended period:** January 1871 to October 2026. Before 1928 the price is
  Shiller's monthly *average* of daily closes, which smooths out volatility and
  drawdowns. The extended period is therefore used only for long-horizon
  returns, where the smoothing barely matters.
- **Total return** before 1988 is constructed from Shiller dividends
  (D6); from 1988 it is the official `^SP500TR`. **Real** means total return
  deflated by CPI-U (not seasonally adjusted). There are no fees, taxes, or
  trading costs anywhere, so every growth figure overstates what an actual
  investor would have kept.
- Sharpe and Sortino ratios use monthly excess returns over 3-month T-bills,
  available from 1934.

## 1. Price, total and real return

| Series | CAGR | Growth multiple | Mean calendar year (90% CI) |
|---|---|---|---|
| Price | 6.33% | 429 | 8.10% (4.92% to 11.28%) |
| Total | 10.23% | 15,143 | 12.06% (8.77% to 15.34%) |
| Real total | 6.96% | 776 | 8.81% (5.54% to 12.08%) |

[T1]

Dividends added 3.9 points a year to the compound return, but their
contribution has fallen steadily over time. Measured as the total-return CAGR
minus the price CAGR, it was 4.4 to 6.6 points a decade before the 1950s and
1.7 to 2.9 points from the 1990s onward [T4]. The shift towards buybacks is
the usual explanation; we have not tested it here. The practical consequence
is that price-only comparisons across eras are misleading. A price chart makes
the 1930s and 1940s look far worse, relative to today, than they were for a
reinvesting investor.

Inflation took 3.3 points a year off the total return. Over the extended
period, real total return compounded at 7.11%, slightly *above* the
primary-period figure, because the deflation of the 1870s, 1880s and 1930s
helped real returns [T2, T4]. Pre-1928 figures carry the averaged-price
caveat.

The confidence intervals on the mean calendar-year return are wide, about
±3.3 points even with 98 years. Long-run average returns are much less
precisely known than their usual two-decimal presentation suggests.

## 2. Average versus compound return

The annualised arithmetic mean of monthly total returns was 11.49%, against a
compound rate of 10.23% (notebook §2). The difference is volatility drag: a
-50% year followed by a +50% year averages zero but loses a quarter of the
money. The rule of thumb that the drag is half the variance overshoots here
(it predicts 9.77%), which is consistent with how far the returns are from
normal (§3). For anyone projecting wealth, the compound rate is the relevant
figure.

## 3. Risk

| Measure | Price | Total |
|---|---|---|
| Volatility, monthly returns annualised | 18.45% | 18.51% |
| Sharpe ratio vs T-bills | 0.31 | 0.53 |
| Sortino ratio vs T-bills | 0.44 | 0.80 |
| Max drawdown, month-end | -86.03% | -83.26% |

[T1]

**Drawdowns.** The 1929-32 decline dominates everything after it [T3]:

| Series | Depth | Peak | Trough | Recovered | Years to recover |
|---|---|---|---|---|---|
| Price (daily close) | -86.2% | 1929-09-16 | 1932-06-01 | 1954-09-22 | 25.0 |
| Total (daily) | -83.6% | 1929-09-16 | 1932-06-01 | 1945-01-02 | 15.3 |
| Real (month-end) | -78.9% | 1929-08 | 1932-05 | 1936-10 | 7.2 |

The three recovery times differ because they answer different questions. The
famous "25 years to get back to 1929" applies to the price index. An investor
who reinvested dividends was back in 15 years. In purchasing power, the
recovery took about 7 years, because prices fell by roughly a quarter in the
early 1930s. The real figure is measured on month-end data, so its depth is
slightly understated compared with the daily series. M3 will treat
drawdown episodes and recovery properly, including censoring for episodes
that have not yet recovered.

**Tails.** Daily price returns have excess kurtosis of 17.3. There were 189
days beyond four standard deviations, where a normal distribution predicts
1.6. Monthly total returns have excess kurtosis of 8.1, with 10 months beyond
four standard deviations against 0.08 expected (notebook §3). Nine of those
ten months fell between 1931 and 1940, and the tenth is October 1987.
Monthly skew is slightly positive (0.19) because the 1932-33 rebound months
were even larger than the 1931 collapses. So the 1930s dominate the tails in
both directions.

**How often returns were positive** [T7]:

| Sample | Observations | Share positive | Average gain | Average loss |
|---|---|---|---|---|
| Daily price | 24,824 | 52.4% | +0.8% | -0.8% |
| Monthly total | 1,186 | 62.7% | +3.8% | -3.9% |
| Calendar-year total | 98 | 73.5% | +21.2% | -13.4% |
| Calendar-year real | 98 | 68.4% | +19.3% | -13.8% |

On a single day the index was little better than a coin toss. Over a calendar
year it rose about three times in four, and the average gain year was larger
than the average loss year.

## 4. Holding periods

Annualised return over every possible start month [T5, T6]:

| Horizon | Independent periods | Total: worst / median / best | Total: share positive (90% CI) | Real: worst / median / best | Real: share positive (90% CI) |
|---|---|---|---|---|---|
| 1 year | 98 | -67.2% / 13.3% / 165.5% | 75.1% (68.3-81.3%) | -63.6% / 9.5% / 184.4% | 70.3% (61.9-76.1%) |
| 3 years | 32 | -42.0% / 11.6% / 43.6% | 84.7% (74.8-92.7%) | -37.4% / 8.1% / 39.6% | 76.9% (66.0-86.4%) |
| 5 years | 19 | -17.0% / 11.4% / 36.2% | 89.8% (78.3-97.2%) | -12.7% / 8.1% / 34.8% | 78.5% (67.0-91.2%) |
| 10 years | 9 | -4.8% / 11.0% / 21.3% | 95.3% (86.1-100%) | -5.9% / 7.5% / 18.9% | 87.2% (75.2-99.3%) |
| 20 years | 4 | 1.9% / 11.0% / 18.2% | 100% (97.7-100%) | 0.3% / 7.1% / 13.8% | 100% (87.6-100%) |

What the table shows:

- **The median barely moves with horizon** (13.3% to 11.0% nominal). Holding
  longer did not raise the expected return. It shrank the spread around it.
- **Real outcomes are noticeably worse than nominal ones at every horizon.**
  More than one 10-year window in eight lost purchasing power.
- **The worst real 10-year window started in February 1999**, not 1929. The
  deflation of the 1930s cushioned real returns then, while the 2000s
  combined two crashes with positive inflation.
- **Treat the long-horizon results cautiously.** Overlapping windows are not
  independent: 947 twenty-year windows contain only 4 non-overlapping
  periods. The interval columns come from a circular block bootstrap that
  respects this. For real 20-year returns the interval runs from 87.6% to
  100%, so the data cannot rule out a meaningful chance of a 20-year real
  loss.
- **The answer depends on where the sample starts.** From 1871, the worst
  real 20-year return was -0.2% a year (start June 1901), and 99.9% of
  windows were positive [T6, extended]. Worst-case figures should always be
  quoted with their start date.

## 5. Decades

Real total return by decade [T4]. The 1870s to 1910s use averaged prices,
the 1920s mix averages and closes, and the 2020s run only to October 2026.

| Decade | Real CAGR | Total CAGR | Inflation | | Decade | Real CAGR | Total CAGR | Inflation |
|---|---|---|---|---|---|---|---|---|
| 1870s | +10.9% | +7.8% | -2.8% | | 1950s | +16.7% | +19.3% | +2.2% |
| 1880s | +8.3% | +6.0% | -2.2% | | 1960s | +5.1% | +7.7% | +2.5% |
| 1890s | +5.6% | +5.7% | +0.1% | | 1970s | -1.5% | +5.8% | +7.4% |
| 1900s | +7.7% | +10.3% | +2.4% | | 1980s | +11.8% | +17.5% | +5.1% |
| 1910s | -1.9% | +4.5% | +6.6% | | 1990s | +14.8% | +18.2% | +2.9% |
| 1920s | +16.3% | +15.2% | -0.9% | | 2000s | -3.4% | -0.9% | +2.5% |
| 1930s | +2.2% | +0.1% | -2.0% | | 2010s | +11.6% | +13.6% | +1.8% |
| 1940s | +3.5% | +9.0% | +5.4% | | 2020s* | +10.5% | +15.0% | +4.1% |

\* Incomplete.

The three decades with real losses failed in two different ways. The 1910s
and 1970s had positive nominal returns that inflation more than wiped out.
The 2000s lost money before inflation was counted. The 1930s, remembered as
the worst decade, produced a small positive real return: consumer prices fell
2.0% a year, which turned a flat nominal total return (+0.1%) into +2.2% real. The rolling 10-year real return chart
(`m2_rolling_10y_real.png`) shows the same pattern: the troughs fall at
windows starting around 1910, the mid-1960s and 1999.

## 6. Hypothetical growth of $10,000

Invested at the start of the year shown and held to October 2026 [T8]. There
are no costs or taxes, so these are upper bounds on what an investor would
have kept.

| Start | Total return value | CAGR | Real value (start-year dollars) | Real CAGR |
|---|---|---|---|---|
| 1928 | $151.4 million | 10.2% | $7.76 million | 7.0% |
| 1950 | $48.1 million | 11.7% | $3.36 million | 7.9% |
| 1970 | $3.92 million | 11.1% | $438,387 | 6.9% |
| 1980 | $2.24 million | 12.3% | $509,730 | 8.8% |
| 1990 | $448,358 | 10.9% | $167,514 | 8.0% |
| 2000 | $84,155 | 8.3% | $41,964 | 5.5% |
| 2010 | $92,578 | 14.1% | $59,234 | 11.1% |

The 2000 and 2010 rows show how much the start date matters. $10,000
invested in 2000 has grown less, in dollars, than $10,000 invested ten years
later.

## 7. Extremes

- **Best and worst days** (price): +16.6% on 1933-03-15 and -20.5% on
  1987-10-19 [T9]. Seven of the ten worst days fell between 1929 and 1946.
- **Best and worst months** (total return): +40.1% in August 1932 and -29.5%
  in September 1931 [T10].
- **Worst real calendar years:** 1931 (-37.5%), 1937 (-37.1%), 2008 (-37.1%),
  1974 (-34.7%), 2002 (-23.9%). **Best:** 1954 (+53.6%), 1933 (+51.1%) [T11].

**Data caveat on the daily lists.** The M1 quality checks flag four daily
closes as probable bad prints. Each is a large move reversed almost exactly
the next day: 1935-04-16, 1935-08-16, 1936-09-16 and 1961-04-17. The
1935-04-16 drop (-10.0%) appears as the fifth-worst day, and its rebound as
the ninth-best. They are left in the data unchanged and flagged (D19). None of them
falls on a month-end, so no monthly, annual, rolling or decade figure in this
report is affected. Removing them would lower daily volatility from 18.90% to
18.79% (notebook §7).

## Uncertainty and limitations

- **Small samples at long horizons.** There are only 98 calendar years, 9
  independent decades and 4 independent 20-year periods. Point estimates for
  long horizons are fragile, and the reported intervals should be read as
  part of the result.
- **Survivorship at the market level.** The US market is the best-known
  success story of the period. Results from one surviving market should not
  be generalised to equities as a whole.
- **Index construction changed.** The index had 90 stocks before March 1957 and
  500 after. Before 1928 the series is Cowles/Shiller, not the S&P index.
- **Pre-1928 data are averaged** and the pre-1988 total return is
  constructed. Both are documented in `docs/METHODOLOGY.md`. The averaging
  smooths volatility and drawdowns, so no risk statistics are reported for
  the extended period.
- **No costs, taxes or fees.** Real-world returns would be lower, and for
  taxable investors in the early decades substantially lower.
- **Sharpe and Sortino assume** that monthly excess returns summarise risk
  adequately. §3 shows the tails are far heavier than that assumption allows.
- **CPI.** October 2025 CPI is interpolated (D15). The pre-1913 CPI is
  Shiller's reconstruction.

## Reproducing

```bash
uv run python scripts/build_data.py         # M1: processed data from the snapshot
uv run python scripts/run_m2_analysis.py    # tables, CSVs and figures
```

Figures are in `reports/figures/m2_*.png`, and the raw tables are in
`data/results/m2/*.csv`.
