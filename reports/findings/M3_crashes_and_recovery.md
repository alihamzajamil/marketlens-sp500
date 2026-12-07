# M3 findings: crashes and recovery

*Snapshot `20261207T070637Z`. Every number comes from
[`m3_tables.md`](m3_tables.md) or from
[`notebooks/03_crashes_and_recovery.ipynb`](../../notebooks/03_crashes_and_recovery.ipynb),
both of which are regenerated from the processed data. Section numbers in
brackets, e.g. [T2], refer to sections of `m3_tables.md`.*

This report describes past declines and what followed them. It does not
forecast the next one, and it is not investment advice.

## Summary

1. **Since 1928 the index has fallen 5% or more below a record 74 times**:
   47 pullbacks (5-10%), 15 corrections (10-20%), 5 bear markets (20-30%)
   and 7 severe bear markets (30% or more) [T1].
2. **How long a recovery took depends on what you measure.** After the 1973
   peak, the price index took 7.5 years to regain its high. With dividends
   reinvested it took 3.5 years, and in purchasing power 12.0 years. The
   2000 peak took 13.1 years to recover in real terms [T2].
3. **Deep declines tended to keep going.** Of the declines that reached 10%,
   44% went on to 20%. Of those that reached 20%, 58% went on to 30% [T6].
4. **Buying after a decline was no better or worse than buying on an
   arbitrary day.** Forward returns after 5%, 10%, 20% and 30% declines were
   not statistically distinguishable from forward returns after every day.
   That holds for 1, 3 and 5 years ahead, nominal and real, under both
   definitions of a decline: 48 comparisons, none with p < 0.1 [T8, T9]. A
   naive test that ignores how events cluster would have reported a
   "significant" penalty for buying after a 5% pullback. That result is an
   artefact (notebook §4).
5. **A correction is in progress at the end of the data.** The index fell
   11.6% from its 6 October 2026 record to 20 November and was 6.7% below the
   record on 4 December 2026. It is counted as an unrecovered episode
   throughout [T11]. Nothing in this report predicts how it ends.

## Data and definitions

- **Detection** runs on daily closes of the S&P 500 price index from 30
  December 1927 to 4 December 2026, the convention behind published crash
  lists. **What an investor experienced** is measured on the daily
  total-return index (constructed before 1988, official `^SP500TR` after),
  and after inflation on that index divided by each day's monthly CPI-U.
  Real figures stop at October 2026, the last month with published CPI.
  There are no fees, taxes or trading costs.
- **From the all-time high** (primary definition): an episode runs from a
  record close, through the lowest close, to the first close back at the
  record. Episodes never overlap, and "back to even" has a clear meaning.
  Its blind spot is that the index stayed below its 1929 record until
  1954, so the 1937-38 crash and everything else in that stretch belongs
  to one episode.
- **Swing declines** (robustness check): a decline runs from a local peak,
  and it ends once the index rebounds from the trough by the same percentage
  it fell to qualify. This captures 1937-38 (-54.5%). It also splits
  episodes people remember as one crash: 1929-32 (after a 47% rally in
  early 1930), 2000-02 and 2007-09 [T7, notebook §1].
- **Classes:** pullback 5-10%, correction 10-20%, bear market 20-30%,
  severe bear market 30% or more. These are conventions, and the code
  accepts any threshold.
- **Events** are dated on the close of the day a decline first reached a
  threshold, which an investor could have observed. They are never dated
  at the trough, which is known only afterwards. Each episode produces at
  most one event per threshold.

Detection reproduces the well-documented episodes to the day. The peak and
trough dates and depths for 1987 (-33.5%), 2000-02 (-49.1%), 2007-09
(-56.8%), 2020 (-33.9%) and 2022 (-25.4%) are checked against published
closing levels in the test suite.

## 1. The crash record

Declines of 20% or more from a record [T2]:

| Peak | Trough | Depth | Price back to the high | Years: price | Years: total return | Years: real |
|---|---|---|---|---|---|---|
| 1929-09-16 | 1932-06-01 | -86.2% | 1954-09-22 | 25.0 | 15.3 | 7.1 |
| 1956-08-03 | 1957-10-22 | -21.5% | 1958-09-24 | 2.1 | 2.0 | 2.1 |
| 1961-12-12 | 1962-06-26 | -28.0% | 1963-09-03 | 1.7 | 1.4 | 1.4 |
| 1966-02-09 | 1966-10-07 | -22.2% | 1967-05-04 | 1.2 | 1.1 | 1.2 |
| 1968-11-29 | 1970-05-26 | -36.1% | 1972-03-06 | 3.3 | 2.3 | 3.9 |
| 1973-01-11 | 1974-10-03 | -48.2% | 1980-07-17 | 7.5 | 3.5 | 12.0 |
| 1980-11-28 | 1982-08-12 | -27.1% | 1982-11-03 | 1.9 | 1.9 | 2.1 |
| 1987-08-25 | 1987-12-04 | -33.5% | 1989-07-26 | 1.9 | 1.7 | 1.9 |
| 2000-03-24 | 2002-10-09 | -49.1% | 2007-05-30 | 7.2 | 6.6 | 13.1 |
| 2007-10-09 | 2009-03-09 | -56.8% | 2013-03-28 | 5.5 | 4.5 | 5.4 |
| 2020-02-19 | 2020-03-23 | -33.9% | 2020-08-18 | 0.5 | 0.5 | 0.5 |
| 2022-01-03 | 2022-10-12 | -25.4% | 2024-01-19 | 2.0 | 1.9 | 2.2 |

"Years" runs from the price peak to the first day an investor who bought at
that peak was back to even on each measure.

**Frequency over time** [T5]. The decade counts are uneven:

- The 1990s had 13 pullbacks and 4 corrections from a record, but no bear
  market.
- The 1930s and 1940s have no episodes at all under the all-time-high
  definition, because the market never set a new record in those decades.
  Under the swing definition the 1930s had 10 declines of 20% or more,
  8 of them deeper than 30%.
- Any statement about "how often bear markets happen" depends on the
  definition and on which decades are included.

## 2. Recovery

Medians by class, with Kaplan-Meier estimates of time back to even. These
keep the one unrecovered episode as censored rather than dropping it [T4]:

| Class | Episodes | Median depth | Median months to trough | Median years to even: price | Total return | Real |
|---|---|---|---|---|---|---|
| Pullback | 47 | -6.5% | 0.8 | 0.18 | 0.16 | 0.16 |
| Correction | 15 | -12.1% | 2.9 | 0.58 | 0.54 | 0.58 |
| Bear market | 5 | -25.4% | 9.3 | 1.93 | 1.86 | 2.10 |
| Severe bear market | 7 | -48.2% | 17.8 | 5.47 | 3.50 | 5.41 |

- **Most declines were short.** The typical pullback was back at its high in
  about two months, and the typical correction in about seven.
- **Depth and duration go together, with a long tail.** The longest price
  recovery among severe bear markets was 25.0 years (1929). The typical one
  was 5.5 years.
- **Dividends shortened recoveries.** For severe bear markets the median
  fell from 5.5 years (price) to 3.5 years (total return). Price-only
  recovery times, which are the ones usually quoted, overstate how long a
  reinvesting investor waited.
- **Inflation can lengthen them a great deal.** After the 1973 peak, real
  break-even took 12.0 years because consumer prices rose about 148% between
  January 1973 and January 1985 (notebook §2). After the 2000 peak it took
  13.1 years, through two crashes and steady inflation. After 1929 the
  reverse happened: deflation meant purchasing power recovered in 7.1 years,
  against 25.0 for the price index [T2].

## 3. How far declines went

Of the episodes that reached a given decline, the share that went deeper [T6]:

| Decline reached | Episodes | Went on to 10% | Went on to 20% | Went on to 30% |
|---|---|---|---|---|
| 5% | 74 | 36.5% | 16.2% | 9.5% |
| 10% | 27 | | 44.4% | 25.9% |
| 20% | 12 | | | 58.3% |

What followed the day each threshold was first crossed (hindsight,
descriptive only) [T6]:

| Threshold | Events | Median further decline | Crossing day was the low | Median days to trough | Median years to old high |
|---|---|---|---|---|---|
| 5% | 74 | -2.3% | 23.0% | 10 | 0.2 |
| 10% | 27 | -9.9% | 25.9% | 55 | 0.9 |
| 20% | 12 | -9.0% | 0.0% | 119 | 1.6 |
| 30% | 7 | -25.2% | 0.0% | 90 | 4.5 |

The 5% and 10% rows count the correction in progress at its depth so far,
so they could understate slightly how often declines went deeper.

Most 5% declines stopped well short of 10%. Once a decline was deep, though,
it usually had further to go: no 20% or 30% decline bottomed on the day it
crossed the threshold. These are small samples (12 and 7 episodes), and the
pattern is descriptive. It does not offer a way to tell, at the time, which
decline will become a crash.

## 4. Returns after a decline

The question: did buying at the close of the day a decline first reached
5%, 10%, 20% or 30% beat buying on an arbitrary day? The table below compares
annualised forward total returns after each event with forward returns from
every trading day [T8]:

| Horizon | After | Events | Mean | Median | Share positive | Difference vs every day | p-value |
|---|---|---|---|---|---|---|---|
| 1 year | every day | 24,599 days | +12.1% | +13.1% | 75.4% | | |
| | 5% decline | 72 | +10.2% | +9.3% | 76.4% | -1.9% | 0.528 |
| | 10% decline | 26 | +8.3% | +14.4% | 65.4% | -3.8% | 0.394 |
| | 20% decline | 12 | +15.8% | +23.1% | 75.0% | +3.6% | 0.510 |
| | 30% decline | 7 | +19.5% | +17.1% | 71.4% | +7.3% | 0.306 |
| 3 years | every day | 24,097 days | +10.6% | +11.5% | 84.7% | | |
| | 5% decline | 68 | +6.7% | +10.8% | 75.0% | -3.9% | 0.116 |
| | 10% decline | 25 | +7.9% | +12.0% | 80.0% | -2.7% | 0.341 |
| | 20% decline | 12 | +10.0% | +14.7% | 83.3% | -0.6% | 0.832 |
| | 30% decline | 7 | +6.9% | +10.7% | 85.7% | -3.6% | 0.284 |
| 5 years | every day | 23,595 days | +10.6% | +11.5% | 89.6% | | |
| | 5% decline | 67 | +8.0% | +11.1% | 80.6% | -2.6% | 0.200 |
| | 10% decline | 24 | +7.4% | +10.0% | 83.3% | -3.2% | 0.118 |
| | 20% decline | 11 | +9.3% | +9.5% | 90.9% | -1.4% | 0.460 |
| | 30% decline | 7 | +9.2% | +9.0% | 85.7% | -1.5% | 0.470 |

What the evidence supports:

- **None of the differences is statistically meaningful.** The same holds
  after inflation [T8] and under the swing definition, which has many more
  events: 338 at 5%, and every nominal difference within ±5 points [T9].
- **The point estimates are mixed.** After deep declines the next year was,
  on average, better than usual (+7.3 points after 30% declines, from 7
  events). Over 3 and 5 years every point estimate was slightly *below*
  average. These numbers are too noisy to support either "buy the dip" or
  "sell the dip".
- **Outcomes after declines were not safer.** The worst 1-year return after
  a 20% decline was -27.2%, from the event on 9 July 2008, just before the
  autumn 2008 collapse. The worst 3-year return was -27.3% a year, from 28
  October 1929 [T12].

**Why the significance test matters.** Events cluster: 5% declines from a
record came a median of seven months apart, many of them in bunches during
volatile periods, and their 3-year forward windows overlap heavily. A naive
t-test treats every event as an independent draw. For 5% declines at 3 years
it gives p = 0.02, which would be reported as a finding. The test used here
shifts the whole set of event dates along the calendar together, so the
clustering is preserved, and it gives p = 0.12 (notebook §4). Every p-value
in this report comes from the shifted test (5,000 shifts, two-sided).

## 5. The episode in progress

The index set a record close on 6 October 2026. It fell 11.6% to the 20
November close, which makes this a correction, and was still 6.7% below the
record on 4 December 2026, the last day of data [T3, T11]. It is kept in
every count and every Kaplan-Meier estimate as a censored episode. The
historical tables show the range of past outcomes after a 10% decline: of
the 26 earlier episodes that reached 10%, 12 went on to 20% and 14 did not.
They are not a forecast of this one.

## 6. Data caveat: suspect daily closes (D19)

The four flagged closes (1935-04-16, 1935-08-16, 1936-09-16, 1961-04-17) are
kept, as decided at M2. None of them affects the all-time-high results:
1935-36 lies inside the 1929-54 episode, and the 1961 move is small. Three of
them create 5% swing events of their own [T10]. Removing those three changes
the mean 1-year forward return after a 5% swing decline from 12.33% to
11.99% (notebook §5), so no conclusion depends on them.

## Uncertainty and limitations

- **Few deep episodes.** There are 12 declines of 20% or more from a record
  and 7 of 30% or more. Statistics for the deep classes rest on a handful of
  very different events, and the 1929 episode dominates several of them.
- **One market, one century.** US stocks recovered from every decline in
  this sample. Other markets have not always recovered (Japan after 1989 is
  the standard counter-example), and a sample made only of survivors
  overstates how reliably recoveries happen.
- **Daily data start in December 1927.** Earlier crashes (1907, 1917-21) are
  not covered. Shiller's monthly averages exist back to 1871, but averaging
  hides the depth and timing of declines.
- **Index composition.** Before March 1957 the index had 90 stocks. The
  total-return index before 1988 is constructed from Shiller dividends spread
  evenly over the year, so pre-1988 total-return break-even dates are
  approximate to within weeks.
- **Real values use monthly CPI**, treated as constant within each month.
  That is fine for multi-year comparisons and too coarse for anything
  measured in days.
- **Trading at the crossing-day close** assumes an investor could buy at the
  close of the day the threshold was crossed. In fast markets (19 October
  1987) the close may have been hard to achieve.
- **No costs or taxes**, so every return here is an upper bound.

## Figures

- `reports/figures/m3_drawdown_price.png`: daily decline from the record, with
  the severe bear markets labelled.
- `reports/figures/m3_break_even_years.png`: years back to even on price,
  total and real returns for every 20%+ decline.
- `reports/figures/m3_returns_after_declines.png`: forward returns after each
  threshold against the every-day range.
- Interactive versions are in `reports/figures/interactive/`:
  - `m3_drawdown_explorer.html` (hover any trough for its dates and recovery);
  - `m3_break_even.html`;
  - `m3_returns_after_declines.html` (switch between the two definitions).

  They load plotly.js from its CDN, so viewing them needs an internet
  connection.

## Reproducing

```bash
uv run python scripts/build_data.py         # processed data from the snapshot
uv run python scripts/run_m3_analysis.py    # tables, crash database, figures
```

The crash database and event lists are in `data/results/m3/` as Parquet and
CSV. `crash_database` has one row per decline of 5% or more from a record;
`swings_*` hold swing declines; `events_*` hold the threshold events.
