# Dataset Inventory

Coverage below was checked against the live sources on **2026-12-07**, not copied
from source documentation. Row counts are observations (header excluded). They
will drift as sources update; Milestone 1 records exact snapshots in the raw
data manifest.

## Summary

| # | Dataset | Source | Identifier | Native freq. | Observed coverage | Role |
|---|---------|--------|------------|--------------|-------------------|------|
| 1 | S&P 500 price index | Yahoo Finance | `^GSPC` | Daily | 1927-12-30 → 2026-12-04 (24,850) | Canonical daily price series |
| 2 | S&P 500 total return index | Yahoo Finance | `^SP500TR` | Daily | 1988-01-04 → 2026-12-04 (9,805) | Daily TR; validation target for our constructed TR |
| 3 | Shiller "Irrational Exuberance" data | shillerdata.com | `ie_data.xls` | Monthly | 1871-01 → 2026-12 (1,872) | Dividends, earnings, CPI, CAPE; pre-1928 prices |
| 4 | VIX | CBOE | `VIX_History.csv` | Daily | 1990-01-02 → 2026-12-04 (9,331) | Implied volatility |
| 5 | CPI-U, not seasonally adjusted | FRED | `CPIAUCNS` | Monthly | 1913-01 → 2026-10 (1,366) | Inflation; real returns |
| 6 | CPI-U, seasonally adjusted | FRED | `CPIAUCSL` | Monthly | 1947-01 → 2026-10 | Month-to-month inflation only |
| 7 | Effective Federal Funds Rate | FRED | `FEDFUNDS` | Monthly | 1954-07 → 2026-11 (869) | Policy rate |
| 8 | 3-month T-bill (secondary market) | FRED | `TB3MS` / `DTB3` | Monthly / Daily | 1934-01 → / 1954-01-04 → | Risk-free rate; cash return in backtests |
| 9 | 10-year Treasury yield | FRED | `GS10` / `DGS10` | Monthly / Daily | 1953-04 → / 1962-01-02 → | Long rates |
| 10 | 10y – 2y term spread | FRED | `T10Y2Y` | Daily | 1976-06-01 → | Yield-curve slope |
| 11 | Unemployment rate | FRED | `UNRATE` | Monthly | 1948-01 → 2026-11 (947) | Labour market |
| 12 | Real GDP | FRED | `GDPC1` | Quarterly | 1947Q1 → 2026Q3 (319) | Growth |
| 13 | Industrial production | FRED | `INDPRO` | Monthly | 1919-01 → 2026-10 | Monthly growth proxy reaching back before 1947 |
| 14 | NBER recession indicator | FRED | `USREC` | Monthly | 1854-12 → 2026-11 | Descriptive recession analysis only |

The long-run Shiller series also carries its own 10-year yield (`Rate GS10`) back
to 1871, which we may use for pre-1953 rate context.

## Coverage implications

The usable start date depends on the question being asked:

| Analysis | Earliest defensible start | Limiting dataset |
|----------|---------------------------|------------------|
| Long-horizon monthly returns (price, total, real) | 1871 | Shiller, with caveats below |
| Daily returns, drawdowns, crash episodes | 1928 | `^GSPC` |
| Sharpe / Sortino with a real risk-free rate | 1934 | `TB3MS` |
| Day-of-week effects | 1953 | Saturday sessions missing before Jun 1952 (see Q2) |
| Inflation analysis | 1913 (FRED) / 1871 (Shiller CPI) | CPI |
| Fed funds analysis | 1954 | `FEDFUNDS` |
| Unemployment / GDP analysis | 1947–48 | `UNRATE`, `GDPC1` |
| Inflation × growth regimes (monthly) | 1920 using `INDPRO`, 1948 using GDP | Growth series |
| VIX analysis | 1990 | VIX |
| Daily total-return backtests | 1928 if we construct TR (decision D6), else 1988 | Dividends |

"100 years" of daily analysis is therefore possible (1928–2026, ~99 years). The
earlier 1871–1927 period is monthly only and carries additional caveats.

## Known data-quality issues

These were observed directly during the investigation, not assumed.

**Q1. `^GSPC` before ~1962 is close-only.** Open, high and low equal the close
for 100% of rows in the 1920s–1950s and 21% in the 1960s. Intraday measures
(true range, gaps, Parkinson volatility) are invalid before 1962. Close-to-close
returns are unaffected.

**Q2. Saturday trading is missing.** The NYSE traded on Saturdays until 1952, but
`^GSPC` contains no Saturday rows. A Monday "daily" return before 1952 therefore
spans two sessions. This contaminates day-of-week studies and slightly distorts
daily volatility in that era.

**Q3. Pre-1957 values are not the S&P 500.** The 500-stock index launched in
March 1957. Earlier values are the S&P 90 and back-calculated composites. We
treat it as one continuous series (as the industry does) but label the splice.

**Q4. `^GSPC` is a price index.** Its adjusted close equals its close on every
row; it contains no dividends. Total return requires `^SP500TR` (1988+) or
Shiller dividends.

**Q5. Volume is unreliable.** Zero-volume rows appear as recently as 2023-05-24.
We will not use index volume as a feature.

**Q6. Shiller prices are monthly averages, not month-end closes.** Shiller's `P`
is the average of daily closes in the month. Averaging smooths returns, which
understates volatility and drawdown depth and introduces artificial
autocorrelation (the classic Working 1960 effect). It is fine for long-horizon
CAGR but wrong for risk metrics. See decision D5.

**Q7. Shiller dates are decimal-encoded.** `1871.01` is January; October is
stored as `1871.1`, which a naive float parse reads as January again. The
parser must round to two decimals and map `.1` → October explicitly.

**Q8. Shiller's recent rows are partly estimated.** In the current file, prices
and CPI run to 2026-12 but dividends and earnings stop at 2026-09. Recent CPI
values are extrapolated by Shiller until BLS publishes. These rows must be
flagged, not treated as final.

**Q9. Shiller column headers are duplicated** ("Price", "Earnings", "Returns"
appear more than once, with sub-headers on a separate row). Columns must be
selected by position with an explicit, tested mapping.

**Q10. The Shiller URL is unstable.** The Yale URL still serves a file last
modified in October 2023. The current file lives on shillerdata.com behind a
versioned URL that changes with each update. The ingestor will need either a
configured URL or a small page scrape for the link, plus a staleness check on
the latest date in the file.

**Q11. October 2025 is missing for CPI and unemployment.** `CPIAUCNS`,
`CPIAUCSL` and `UNRATE` all have a blank value for 2025-10 (BLS did not publish
during the government shutdown). This is a real gap. It must stay a gap; a
forward-fill would fabricate a month of inflation data.

**Q12. Daily FRED yields contain market-holiday blanks.** `DGS10` has 723 empty
rows, all on bond-market holidays. These are not missing data and should be
dropped, not filled.

**Q13. Macro data is revised.** GDP and seasonally adjusted series are revised
after release; FRED serves the latest vintage. Using revised values in a
predictive model is a mild form of look-ahead bias. `CPIAUCNS` (unadjusted) is
essentially unrevised, which is one reason it is our primary inflation series.

**Q14. Macro data is published with a lag.** A month's CPI is known around the
middle of the following month; GDP roughly a month after quarter end (longer
historically); NBER recession dates 6–21 months after the fact. These lags must
be applied before any macro series is aligned with market returns for
predictive work. `USREC` is never a model feature.

**Q15. FRED's own `SP500` series is unusable here.** It only covers the last ten
years because of licensing.

## Sources considered and not used (for now)

- **Kenneth French data library** (market excess returns, 1926+): a good
  independent cross-check for monthly total returns. Worth adding in M1 as a
  validation source only, if you agree.
- **CRSP**: the gold standard for 1926+ total returns, but licensed. Not used.
- **ALFRED** (FRED vintages): would remove the revision look-ahead in Q13.
  Requires a free API key. See decision D7.
- **CBOE VXO** (old VIX methodology, 1986–2021): extends implied vol back four
  years. Marginal value; can be revisited in M5.

## Issues found during Milestone 1

**Q16. FRED stalls unrecognised clients.** Requests with a custom User-Agent
hang until timeout, while the standard `python-requests` agent is served
immediately. The downloader therefore sends no custom agent.

**Q17. CBOE publishes VIX on some equity-market holidays.** 35 VIX dates have
no S&P 500 close (e.g. 2022-05-30, Memorial Day, and 2004-06-11, the Reagan
funeral closure). They stay in the interim VIX table and are dropped when VIX
is aligned to equity trading days.

**Q18. CBOE and FRED VIX agree exactly** on all 9,330 common dates, and
Shiller's CPI equals BLS CPI-U NSA on all 1,365 overlapping months. Both are
enforced as checks, so a future divergence fails the build.
