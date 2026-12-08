# M7 findings: do simple rules beat buying and holding?

*Snapshot `20261207T070637Z`. Every number comes from
[`m7_tables.md`](m7_tables.md) or from
[`notebooks/07_backtesting.ipynb`](../../notebooks/07_backtesting.ipynb),
both regenerated from the processed data. Section numbers in brackets, e.g.
[T3], refer to sections of `m7_tables.md`.*

This milestone backtests the best-known timing rules for the S&P 500 (moving
averages, momentum and volatility targeting) and the two rules that could be
built from the M6 forecasts. It then asks a question every investor with a
lump sum faces: invest it at once, in instalments, or after a fall? **Nothing
here is investment advice.** These are historical simulations of one index,
before taxes and fund fees, and the past does not say how any approach will
do next.

## Summary

1. **No rule earned more than buy-and-hold.** From January 1934 to November
   2026, buying and holding the index returned 11.0% a year (7.2% after
   inflation). The 15 rule variants returned 7.4% to 10.6%, and $1 grew to
   $15,973 against $11,518 for the best of them, the 200-day moving average
   [T1].
2. **They did cut the worst falls.** The 200-day average's worst fall was
   -25.1%, against -50.9% for buy-and-hold, and its worst 12 months -15.9%
   against -49.6%. It was out of the market about 31% of the time [T1].
3. **The better risk-adjusted return is not distinguishable from luck.** The
   200-day average had the highest Sharpe ratio (0.677 against 0.528). The
   90% interval on the difference just excludes zero (+0.013 to +0.281,
   p = 0.068), but after allowing for the 15 variants tried, the adjusted
   p-value is 0.70 and the deflated Sharpe ratio is 0.58, well short of the
   usual 0.95 [T3, T4]. Since 1980 the advantage has been small (0.63
   against 0.57) [notebook §2].
4. **Results depend on the decade.** The 200-day average beat buy-and-hold
   in five decades, by up to 4.8 points a year in the 2000s, and trailed it
   in the other five, by up to 5.3 points in the 2010s. Since 1990 it has
   trailed in every decade except the 2000s [T5].
5. **Costs decide the fast rules.** At 25 bps per trade, the 50-day average
   falls from 8.2% to 4.1% a year. The monthly moving averages lose 0.4 to
   0.6 point [T2].
6. **The M6 forecasts were no better as trading rules.** From 1975, the
   direction model matched buy-and-hold's Sharpe ratio (0.576 against
   0.568) with a lower return (11.8% against 12.3%). The drawdown model
   halved exposure and returned 7.6% a year, with a Sharpe ratio of 0.351
   [T8].
7. **A lump sum invested at once usually ended ahead.** Against 12 monthly
   instalments, investing at once ended with more in 69.1% of start months
   over 10 years; the median instalment investor ended with 3.7% less. The
   longer the instalments are spread, the more often the lump sum won (64%
   for 6 months, 72% for 24) [T9].
8. **Waiting for a dip was a coin toss for small dips and a loss for large
   ones.** Waiting for a 5% fall beat investing at once in 55% of start
   months over 10 years; waiting for 20% lost in 59%, with a median shortfall
   of 14%. A 30% fall never came within 10 years for 35% of starts [T10].

The rules' best case is the classic one: similar or slightly lower returns
with much smaller drawdowns. The trade-off is real but not free, and the
statistical case that any rule has a better risk-adjusted return is weak.

## Design

| Element | Choice |
|---|---|
| Period | Close of 31 January 1934 (the first month with a T-bill rate) to the close of 30 November 2026, the last complete month, daily |
| Returns | Total return of the S&P 500 (dividends reinvested) when invested; the 3-month T-bill rate, spread evenly over each month's trading days, when not. No shorting, no leverage |
| Timing | A signal computed at a close is traded at the **next** close. Daily rules are checked every day; monthly rules on each month's last trading day |
| Costs | Charged on the value traded: 0, 5, 10 and 25 bps; 5 bps is the base case. No taxes, fund fees or bid-ask spreads beyond this |
| Rules | Price above its 50/100/150/**200**-day average; month-end price above its 6/8/**10**/12-month average; 3/6/9/**12**-month total return above T-bills; equity weight = **15%** (or 10%, 20%) / volatility of the last 63 days, capped at 1, reset monthly |
| Headline settings | The bold settings above, fixed before any result was seen (the conventional ones). Every other setting is reported alongside (D26) |
| M6 rules | From January 1975, using the logistic models' out-of-sample forecasts: in the market when the chance of beating T-bills next month is above 50%; out when the chance of a 10% fall within a year is above the training base rate |
| Statistics | From month-end wealth: CAGR, real CAGR (CPI-U), volatility, Sharpe and Sortino (T-bill as the risk-free rate), maximum drawdown, worst 12 months, time in the market, turnover |
| Luck | 90% block-bootstrap intervals (12-month blocks) on each rule's Sharpe ratio minus buy-and-hold's; BH adjustment across all 15 variants; deflated Sharpe ratio of the best variant with buy-and-hold's Sharpe ratio as the bar |
| Accumulation | From every month-end since January 1934: lump sum against 6, 12 or 24 monthly instalments, and against waiting for a 5-30% fall, with waiting money in T-bills |

The backtester is tested by hand-worked examples (timing, costs, weight
drift), by a property test that zero-cost buy-and-hold reproduces the index,
and by leakage tests that change later prices and confirm no earlier signal
or wealth moves. On the real data, zero-cost buy-and-hold tracks the
total-return index to within 1.5e-14 [notebook §1].

## 1. Timing rules against buy-and-hold [T1, T3]

| Rule (headline setting) | CAGR | Real CAGR | Sharpe | Max drawdown | Worst 12m | In market | Trades / year |
|---|---|---|---|---|---|---|---|
| Buy and hold | 11.0% | 7.2% | 0.528 | -50.9% | -49.6% | 100% | 0.0 |
| 200-day average | 10.6% | 6.8% | 0.677 | -25.1% | -15.9% | 69% | 6.0 |
| 10-month average | 10.1% | 6.4% | 0.621 | -32.4% | -21.6% | 69% | 1.5 |
| 12-month momentum | 9.5% | 5.7% | 0.533 | -51.5% | -30.5% | 72% | 0.9 |
| 15% volatility target | 9.9% | 6.2% | 0.526 | -42.5% | -34.5% | 91% | 4.6 |

The two moving-average rules earned 0.4 to 0.9 point a year less than
buy-and-hold with about two-thirds of its volatility (10.7% and 11.0%
against 15.7%), which is where their higher Sharpe ratios come from.
Momentum and the volatility target did not improve the Sharpe ratio at all.
12-month momentum trailed buy-and-hold by 3.7 points a year in the 1930s, and
its worst fall (-51.5%) was slightly deeper than buy-and-hold's.

Across the full grid, every moving average from 150 days and every monthly
average had a higher Sharpe ratio than buy-and-hold, while the 50- and
100-day averages and every momentum and volatility-target setting were
within about 0.05 of it or below. None of the 15 differences survives the
adjustment for trying 15 variants (smallest adjusted p = 0.70) [T3]. The
200-day average is the best variant in hindsight; with this many variants,
one would expect the best to beat buy-and-hold's Sharpe ratio by about
0.13 by luck alone, and it beat it by 0.149 (deflated Sharpe 0.58) [T4].

### When the rules helped [T5, T6]

The rules earn their keep in long bear markets and give it back in long bull
markets. The moving averages and momentum all beat buy-and-hold in the
2000s, by 4.8 to 8.8 points a year for the averages, and all trailed it in
the 1990s, 2010s and 2020s, by up to 6.2 points a year.

| Decade | Buy and hold | 200-day | 10-month | 12-month momentum | 15% vol target |
|---|---|---|---|---|---|
| 1930s (from Feb 1934) | 6.4% | 10.3% | 7.5% | 2.6% | 3.6% |
| 1970s | 5.8% | 7.7% | 9.1% | 7.1% | 5.2% |
| 1990s | 18.2% | 14.0% | 12.7% | 17.2% | 16.1% |
| 2000s | -0.9% | 3.9% | 7.8% | 5.0% | 1.3% |
| 2010s | 13.6% | 8.2% | 7.4% | 9.7% | 11.5% |

In NBER recession months, buy-and-hold averaged 4.2% a year with 23.0%
volatility, while the 200-day average, invested only about a quarter of the
time, averaged 11.3% with 7.9% volatility. In expansions the order reversed:
12.8% against 10.6%. Recession dates are set with hindsight; the rule itself
knew nothing of them, so this is a description of where its returns came
from, not a forecast [T6]. Across the M5 economic regimes since 1948, the
moving averages trailed buy-and-hold in every regime but high inflation with
low growth, where, about half invested, they earned slightly more (9.6% and
8.7% a year against 8.4%) [T7].

### Costs [T2]

| Rule | 0 bps | 5 bps | 10 bps | 25 bps |
|---|---|---|---|---|
| 50-day average | 8.2% | 7.4% | 6.6% | 4.1% |
| 200-day average | 10.9% | 10.6% | 10.3% | 9.3% |
| 10-month average | 10.2% | 10.1% | 10.0% | 9.8% |
| 12-month momentum | 9.5% | 9.5% | 9.4% | 9.3% |

A daily 50-day rule trades about 16 times a year, so each 5 bps costs it 0.8
point a year. Trading costs for most of this period were well above today's
few basis points, so the lower-cost columns flatter the earlier decades.

## 2. Rules built on the M6 forecasts, 1975 onward [T8]

| Rule | CAGR | Sharpe | Max drawdown | In market | Sharpe vs buy-and-hold (90% interval) |
|---|---|---|---|---|---|
| Buy and hold | 12.3% | 0.568 | -50.9% | 100% | |
| Up model | 11.8% | 0.576 | -50.9% | 85% | +0.007 (-0.083 to +0.107) |
| Drawdown model | 7.6% | 0.351 | -34.8% | 51% | -0.217 (-0.419 to -0.013) |
| 200-day average | 10.5% | 0.573 | -18.6% | 74% | +0.005 (-0.173 to +0.189) |

M6 found that the direction model had no skill and the drawdown model ranked
risky months a little but with poorly calibrated probabilities. As trading
rules, the first changed almost nothing and the second was clearly worse:
out of the market half the time, it missed far more gains than losses. Over
this shorter window the classic rules also only matched buy-and-hold's
Sharpe ratio; the 200-day average's advantage over the full period came
mostly before 1980.

## 3. Investing a lump sum [T9, T10]

### All at once or in instalments

| Instalments | Horizon | Lump sum ahead | Median ratio | 10th-90th percentile |
|---|---|---|---|---|
| 6 months | 10 years | 64.1% | 0.983 | 0.924-1.064 |
| 12 months | 10 years | 69.1% | 0.963 | 0.875-1.100 |
| 24 months | 10 years | 72.2% | 0.933 | 0.805-1.132 |

The ratio is instalment wealth divided by lump-sum wealth at the end of the
horizon. The horizon hardly matters once all the money is invested; what
matters is how long part of it sat in T-bills while stocks, on average,
returned more. Instalments won when a fall came soon after the start: the
best starts, in 1937, 2008 and 1973, ended with 27% to 43% more than the
lump sum (figure). The lump
sum came out ahead in every decade of start, from 55% of starts in the 1970s
to 88% in the 1990s [notebook §6].

Instalments do something the averages miss: they narrow the range of
outcomes in the first year and avoid putting everything in just before a
crash. Investors who would regret that outcome enough to sell may
reasonably prefer them; the cost, historically, was about 3.7% of final
wealth for a 12-month plan in the median case.

### Waiting for a dip

| Fall waited for | Lump sum ahead (10 years) | Median ratio | Never bought within 10 years |
|---|---|---|---|
| 5% | 45.0% | 1.010 | 0% |
| 10% | 53.2% | 0.984 | 0% |
| 15% | 53.8% | 0.974 | 0% |
| 20% | 58.8% | 0.856 | 12.4% |
| 30% | 65.7% | 0.721 | 34.6% |

The fall is measured from the highest close since the investor began
waiting. Small dips come quickly (a median of 52 trading days for 5%), and
half the time at a price below the starting one, so waiting for one roughly
broke even. Larger dips usually came only after the market had risen well past
the starting level, or never: the median 20% waiter ended with 14% less
than the investor who bought at once, and the 10% of worst cases with 69%
less. Over three years the picture is the same or worse [T10].

The result depends heavily on the start decade. Waiting for a 10% fall won
in most starts in the 1930s and 1970s and lost in 83% of 1990s starts,
where the median waiter ended with about a third less [notebook §6].
Measured from the all-time high instead, the rule mostly bought at once
before 1945 (the total-return index was still below its 1929 peak), so that
version says little [T10].

## What the results do and do not say

- **"No rule beat buy-and-hold" is about return, not risk.** The moving
  averages did reduce drawdowns substantially. Whether giving up some return
  for that is worthwhile depends on the investor, which a backtest cannot
  answer.
- **A higher historical Sharpe ratio is not evidence of an edge** when it
  is the best of many tries and its interval nearly includes zero. The
  rules are also widely known, which is what one would expect to erode any
  edge they had.
- **One path.** Nine decades contain only a handful of long bear markets,
  and the rules' advantage comes from those. A different sequence of
  markets could give a different ranking.
- **Overlapping starts.** The lump-sum and dip shares use every month-end
  as a start, so neighbouring starts share almost all of their returns.
  They describe the history well but are far less precise than their 1,000
  observations suggest.

## Uncertainty and limitations

- **Taxes.** All results are before tax. In a taxable account every sale
  realises gains, so the daily rules, which trade several times a year,
  would lose much more to tax than buy-and-hold, which defers it. In a
  tax-sheltered account this does not apply. Taxes were not modelled
  because they depend on the investor.
- **Costs before the 1990s.** Trading an index was not possible at these
  costs for most of the period: index funds date from 1976 and futures
  from 1982. The 25 bps column is closer to history before then, and even
  it excludes spreads and market impact.
- **The index is not investable directly.** Total returns assume dividends
  reinvested without cost or delay and no fund fee.
- **T-bills as cash.** Money out of the market earns the 3-month T-bill
  rate, which a retail investor in a money-market fund would earn less of.
- **Price data.** Daily signals use the published closes. The four suspect
  closes (D19) do not change any result [notebook §5].
- **Post-hoc checks.** The notebook's checks of execution timing,
  look-back windows and sub-periods were chosen after seeing the results.
  They test fragility; none is a candidate rule.

## Figures

- `reports/figures/m7_growth.png`: growth of $1 for buy-and-hold and the
  four headline rules, log scale.
- `reports/figures/m7_risk_return.png`: every rule variant by worst fall and
  compound return.
- `reports/figures/m7_costs.png`: compound return by cost per trade.
- `reports/figures/m7_decades.png`: each headline rule's return minus
  buy-and-hold's, by decade.
- `reports/figures/m7_instalments.png`: 12 monthly instalments against a
  lump sum, by start month, held 10 years.
- `reports/figures/m7_dips.png`: how often investing at once beat waiting
  for a dip, by dip size.
- Interactive versions are in `reports/figures/interactive/`:
  - `m7_growth.html` (every rule variant; click the legend to compare a
    few);
  - `m7_instalments.html` (hover for each start's lump-sum and instalment
    results).

  They load plotly.js from its CDN, so viewing them needs an internet
  connection.

## Reproducing

```bash
uv run python scripts/build_data.py         # processed data from the snapshot
uv run python scripts/run_m6_analysis.py    # M6 forecasts, used by the forecast rules
uv run python scripts/run_m7_analysis.py    # backtests, tables, figures (under a minute)
```

Results are in `data/results/m7/` as Parquet and CSV:
- every variant at every cost (`grid`);
- month-end wealth of every variant at the base cost (`monthly_wealth`);
- every start's lump-sum, instalment and dip result for the detailed cases
  (`instalments_detail`, `dips_detail`).
