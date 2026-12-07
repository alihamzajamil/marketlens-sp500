# M4 findings: seasonality and calendar effects

*Snapshot `20261207T070637Z`. Every number comes from
[`m4_tables.md`](m4_tables.md) or from
[`notebooks/04_seasonality.ipynb`](../../notebooks/04_seasonality.ipynb),
both of which are regenerated from the processed data. Section numbers in
brackets, e.g. [T2], refer to sections of `m4_tables.md`.*

This report describes calendar patterns in past returns. A pattern that held
in the past is not a forecast, and nothing here is investment advice.

## Summary

1. **Chance alone produces calendar "effects".** When month labels are
   shuffled at random, at least one of the twelve months looks significant
   at the 5% level in 44% of shuffles (notebook §1). The tests below are
   adjusted for this, and each effect is checked across sub-periods.
2. **September is the one month-of-year effect that survives every check.**
   It averaged -0.82% against roughly +1.1% for other months, a gap of
   -1.94 percentage points (adjusted p = 0.017). The gap is negative in every
   sub-period and every decade since the 1920s, and it survives a
   permutation test against the most extreme of the twelve months
   (p = 0.009) and dropping its five worst years. But it is absent before
   1928, and the average September since 2003 lost only 0.28% [T2;
   notebook §2].
3. **December rises unusually often** (76.5% of years), though its average
   return is not unusual. **January's strength has gone**: clear before 1928,
   below the other months since 2003. **Quarters show nothing** [T2, T3].
4. **The Monday effect was real and has disappeared.** From the 1950s to the
   1980s Mondays trailed other days by 16-27 basis points in every decade.
   Since 1990 the gap is close to zero [T4; notebook §4].
5. **The turn of the month is the most persistent pattern, and it is
   shrinking.** The last trading day and first three of each month beat the
   rest in every decade. Since 1953 those days (19% of trading days)
   delivered 63% of the index's price gain, but only 32% since 2003. The gap
   fell from 12.9 basis points a day before 1990 to 4.1 since [T5;
   notebook §5].
6. **The presidential cycle points the way folklore says, but the data
   cannot confirm it.** Pre-election years averaged +18.0% and midterm years
   +7.4%, but with 24 years per bucket only a gap of about 13 percentage
   points would be reliably detectable. Neither is significant after
   adjustment (p = 0.33 and 0.44) [T1, T6].
7. **Volatility has no seasonal pattern.** October's high average volatility
   comes from 1929, 1987 and 2008; its median month is ordinary
   (Kruskal-Wallis across months p = 0.65) [T7].

## Data and samples

| Effect | Returns | Sample | Observations |
|---|---|---|---|
| Month of year | monthly total return, month-end closes | Jan 1928 - Oct 2026 | 1,186 |
| Quarter of year | quarterly total return, complete quarters | Q1 1928 - Q3 2026 | 395 |
| Day of week | daily price return | Jan 1953 - Dec 2026 | 18,606 |
| Turn of month | daily price return | Jan 1953 - Dec 2026 | 18,606 |
| Presidential cycle | calendar-year total return | 1928 - 2025 | 98 |
| Seasonal volatility | realised volatility of daily price returns | Jan 1928 - Nov 2026 | 1,187 months |

Choices worth knowing about (D23):

- **Total, not real, returns for seasonality.** CPI-U is not seasonally
  adjusted, so deflating by it would add consumer prices' own seasonal
  pattern to the market's. Within a year, inflation is close to a constant
  shift that does not change bucket-versus-rest comparisons.
- **Daily work starts in 1953.** The NYSE traded on Saturdays until mid-1952
  and those sessions are missing from the data, so an early "Monday" return
  would span two sessions.
- **Pre-1928 months are a rough check only.** Shiller's 1871-1927 returns run
  between monthly *average* prices, which smears each month into its
  neighbours.
- **Turn of month** = the last trading day of a month and the first three of
  the next, counted in actual trading days.
- **Presidential cycle** positions come from the year alone: elections are
  held in years divisible by four.

## How the tests work

Each calendar bucket (a month, a weekday, a cycle year) is compared with
**all the other buckets together**, not with zero. Three tests are run on
each comparison:

- a Welch t-test on the mean;
- a Mann-Whitney rank test, which a few extreme values cannot drive;
- a binomial test of the share of positive returns against the overall
  share.

A Kruskal-Wallis test asks whether the buckets in a family differ at all.

Multiple testing is handled twice. p-values are adjusted (Benjamini-Hochberg)
within each family, and again across all 58 tests in the register, which
lists every test run, interesting or not [T9].

Two further checks sit next to every p-value:

- **Power.** The smallest bucket-versus-rest difference each family could
  detect with 80% probability at the 5% level. A non-significant result in an
  underpowered family is "unknown", not "no effect" [T1].
- **Stability.** The same difference in each half and each quarter-century
  of the sample. `same_sign` marks effects whose direction never changed.

## 1. Month of year [T2]

| Month | Mean | Up | Difference vs rest | Adjusted p (mean) | Same sign in every sub-period |
|---|---|---|---|---|---|
| Sep | -0.82% | 49.5% | -1.94 pp | 0.017 | yes |
| Dec | +1.57% | 76.5% | +0.67 pp | 0.313 | yes |
| Feb | +0.22% | 54.5% | -0.81 pp | 0.308 | yes |
| Jul | +1.96% | 61.6% | +1.10 pp | 0.308 | no |
| Jan | +1.49% | 62.6% | +0.59 pp | 0.491 | no |

The months differ as a group (Kruskal-Wallis p = 0.023), but only
September's mean stands out after adjustment. The detectable difference is
1.57 percentage points, so smaller monthly effects could exist and go
unnoticed.

**September.** The worst Septembers came early: 1931 (-29.5%), 1937, 1930
and 1933, then 1974. The notebook (§2) tests whether they make the effect:

| Check | Result |
|---|---|
| Rank test (ignores magnitudes) | p = 0.001 |
| Permutation test, September alone | p = 0.002 |
| Permutation test against the most extreme of 12 months | p = 0.009 |
| Drop the 3 worst Septembers | -1.38 pp, p = 0.006 |
| Drop the 5 worst Septembers | -1.14 pp, p = 0.018 |
| Decades with September below the other months | 11 of 11 |
| 1871-1927 (monthly averages) | +0.57 pp, p = 0.19 |

As a historical description, September weakness since 1928 is about as
robust as a calendar effect gets. Its size is unstable, though: -6.2 points
in the 1930s, -0.3 in the 2010s. It did not exist in the half-century before
1928, and there is no accepted economic reason for it. Treat it as a
documented regularity of one 99-year sample, not a law.

**December** was up in 76.5% of years (binomial p = 0.005, all-tests adjusted
0.024) and down more than 5% in only 5.1%. Its mean gap (+0.67 points) is not
significant: December rises often, but not by unusually much.

**January.** Before 1928 January beat the other months by 1.17 points
(adjusted p = 0.023). Since 1928 the gap is 0.59 points (p = 0.25), and from
2003 it is -0.86. The "January effect" was published in 1976 and has
faded from the large-cap index since.

**Bullish and bearish frequencies.** September is the only month that fell as
often as it rose, and the month most often down by more than 5% (15.2% of
years). July (25.3%) and January (23.2%) were most often up by more than 5%.

## 2. Quarter of year [T3]

Nothing. No quarter differs significantly from the others (Kruskal-Wallis
p = 0.12, smallest adjusted p 0.20), and no quarter keeps its sign across
sub-periods. With 99 quarters each, only a gap of about 3.5 points would be
reliably detectable.

## 3. Day of week [T4]

| Day | Mean (bp/day) | Up | Difference vs rest (bp) | Adjusted p | 1953-1989 | 1990-2026 |
|---|---|---|---|---|---|---|
| Mon | -4.3 | 49.6% | -9.7 | <0.001 | -20.7 | +1.7 |
| Tue | +4.6 | 51.1% | +1.4 | 0.546 | 0.0 | +2.7 |
| Wed | +7.8 | 55.6% | +5.4 | 0.006 | +9.4 | +1.5 |
| Thu | +3.0 | 53.0% | -0.7 | 0.694 | +1.9 | -3.4 |
| Fri | +6.0 | 55.8% | +3.1 | 0.120 | +8.8 | -2.5 |

The full-sample results are highly significant because the sample is huge:
a gap of 5 basis points a day is detectable. But the stability columns
change the conclusion. The Monday penalty and the Wednesday and Friday
advantages are concentrated before 1990. Since then Monday has been slightly
*better* than average, and by decade it has flipped sign (notebook §4). The
weekend effect is a well-documented case of an anomaly that disappeared
after it was published (French, 1980).

## 4. Turn of the month [T5]

| | Mean (bp/day) | Up | Difference vs rest (bp) |
|---|---|---|---|
| Turn of month | +10.4 | 56.5% | +8.5 |
| Rest of month | +1.9 | 52.3% | -8.5 |

| Since | Share of trading days | Share of price gain (log) |
|---|---|---|
| 1953 | 19.1% | 62.9% |
| 1990 | 19.1% | 38.9% |
| 2003 | 19.1% | 31.8% |

This is the only calendar effect with the same sign in every sub-period and
every decade, and a plausible mechanism: salary, pension and fund flows
cluster at month-end. It has also weakened steadily, from 10-19 basis
points a day per decade before 1990 to 1-7 since. Most of the full-sample
result comes from the first half of the sample.

## 5. Presidential cycle [T6]

| Year of cycle | Years | Mean | Median | Up | Difference vs rest | Adjusted p |
|---|---|---|---|---|---|---|
| Post-election | 25 | 10.8% | 12.3% | 60.0% | -1.71 pp | 0.968 |
| Midterm | 24 | 7.4% | 5.2% | 58.3% | -6.13 pp | 0.435 |
| Pre-election | 24 | 18.0% | 22.6% | 91.7% | +7.83 pp | 0.325 |
| Election | 25 | 12.1% | 16.0% | 84.0% | +0.06 pp | 0.989 |

Pre-election years lost money only twice (1931 and 1939). Midterm years
trailed the other years in every sub-period. Both fit the usual story, and
neither is statistically distinguishable from luck. Annual returns have a
standard deviation near 20%, and with about 24 years per bucket a gap of
13 percentage points would be needed for reliable detection. The cycle years
do not differ as a group either (Kruskal-Wallis p = 0.19). The pre-election
advantage also varies widely by period, from -1.0 points (1928-1952) to
+16.9 (1953-1977).

This is a genuine "don't know". The pattern is plausible and the data
neither confirm nor rule it out.

## 6. Seasonal volatility [T7]

Median realised volatility ranges only from 11.0% (December) to 13.1%
(November). October has the highest mean (18.9%) and the highest 90th
percentile (33.3%) because it contains three of the most volatile months on
record: October 1987, 1929 and 2008. On log volatility, which the crashes
cannot dominate, no month differs from the rest (smallest adjusted p 0.48;
Kruskal-Wallis p = 0.65). Volatility clusters around crises, not in the
calendar.

## Significance report [T8, T9]

12 of the 58 tests have an all-tests adjusted p-value below 0.05:

| Family | Result | Adjusted p (all tests) | Stable across sub-periods? |
|---|---|---|---|
| Month of year | September mean below the rest | 0.011 | yes |
| Month of year | September up less often | 0.044 | yes |
| Month of year | December up more often | 0.024 | yes |
| Day of week | Weekdays differ (Kruskal-Wallis) | <0.001 | no, faded after 1989 |
| Day of week | Monday mean below the rest | <0.001 | no, ~0 since 1990 |
| Day of week | Monday up less often | <0.001 | no |
| Day of week | Wednesday mean above the rest | 0.013 | sign kept, but shrank to ~1 bp |
| Day of week | Wednesday up more often | 0.012 | as above |
| Day of week | Friday up more often | 0.006 | no |
| Turn of month | Turn vs rest differ (Kruskal-Wallis) | <0.001 | yes, but shrinking |
| Turn of month | Turn-of-month mean above the rest | <0.001 | yes, but shrinking |
| Turn of month | Turn-of-month days up more often | <0.001 | not tested by sub-period |

Not significant after adjustment: every quarter, every presidential-cycle
year, every month other than September and December, Tuesday and Thursday,
and every month's volatility.

## What this means for investors (not advice)

These are observations about the past, offered as context. They are not
recommendations.

- **The effects are small next to the noise.** September's gap of 1.9 points
  is about a third of one month's standard deviation (5.3%). Half of all
  Septembers since 1928 still rose. The turn-of-month gap is 8.5 basis
  points a day against a daily standard deviation of about 100.
- **The ones that were large have faded.** The Monday and January effects
  were strong in older data and are gone; the turn-of-month effect has
  shrunk by more than half. Published patterns attract the trading that
  removes them.
- **Acting on them costs money.** Timing the calendar means more trades,
  bid-ask spreads and, in a taxable account, realised gains. A strategy that
  sits out September, for example, also gives up the half of Septembers that
  rose and the dividends paid while out of the market. None of this has been
  tested here. Strategy tests with costs, taxes and out-of-sample validation
  are deferred to M7.
- **For a long-term holder the calendar barely matters.** Over decades the
  month or weekday of a purchase is swamped by how long the money stays
  invested, which M2 and M3 measured.

## Uncertainty and limitations

- **One market, one history.** Every effect is estimated on a single index
  over 99 years. Patterns that came out of this same data cannot be
  confirmed by it; the pre-1928 check is the only out-of-sample evidence,
  and it is rough.
- **Search breadth.** M4 searched 21 calendar buckets across five families.
  The register and the adjustments count those searches, but not the
  decades of published research that chose which calendar effects to
  examine. That choice is itself a source of selection bias.
- **Low power where it matters most.** The presidential cycle and quarters
  are too small to detect effects of plausible size. Their non-results mean
  "unknown".
- **Price returns for daily work.** Dividends are excluded from daily
  returns, but they are spread almost evenly across days and would not
  change day-of-week or turn-of-month comparisons.
- **Index, not investable returns.** No costs, taxes or execution delays;
  index composition before 1957 was 90 stocks.
- **Pre-1928 averaging** smears returns across month boundaries, so the
  early-period check is weaker than it looks.
- **The 2020s are a partial decade** (2020 to 2026), so their decade-level
  numbers rest on six or seven observations per month.

## Figures

- `reports/figures/m4_monthly_heatmap.png`: every monthly total return since
  1928.
- `reports/figures/m4_month_of_year.png`: mean return by calendar month with
  90% confidence intervals.
- `reports/figures/m4_stability_month.png`, `m4_stability_weekday.png`,
  `m4_stability_cycle.png`: bucket-versus-rest differences by sub-period.
- `reports/figures/m4_presidential_cycle.png`: every year's return by cycle
  position.
- `reports/figures/m4_volatility_by_month.png`: median and mean realised
  volatility by month.
- Interactive versions are in `reports/figures/interactive/`:
  - `m4_monthly_heatmap.html` (hover for each month's return);
  - `m4_stability.html` (switch between month, weekday, turn of month and
    cycle);
  - `m4_presidential_cycle.html` (hover for each year).

  They load plotly.js from its CDN, so viewing them needs an internet
  connection.

## Reproducing

```bash
uv run python scripts/build_data.py         # processed data from the snapshot
uv run python scripts/run_m4_analysis.py    # tables, test register, figures
```

Results are in `data/results/m4/` as Parquet and CSV, including the full
test register (`register`).
