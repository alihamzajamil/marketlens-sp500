# Technical Decisions

Short decision records. Each says what was decided, why, and what would make
us revisit it. All decisions below were approved with Milestone 0
(2026-12-07) unless marked otherwise.

---

### D1. Python 3.12, managed with `uv`
**Status:** Accepted

Python 3.14 is installed system-wide, but scientific packages (statsmodels,
xgboost, arch) tend to trail new interpreters by several months, and 3.12 is
already present on this machine. `uv` gives us a lockfile, so anyone can
recreate the exact environment with `uv sync`.

*Revisit if* a dependency we need drops 3.12 support.

### D2. Parquet for storage; no PostgreSQL
**Status:** Accepted

The full processed dataset is small (tens of MB), read-heavy, single-user and
rebuilt in batch. Parquet preserves dtypes and dates exactly, loads in
milliseconds, and needs no running service. A database would add
operational work without answering any question better.

*Revisit if* the app becomes multi-user with writes, or an API layer needs
concurrent queries.

### D3. Streamlit only; no FastAPI yet
**Status:** Accepted

FastAPI earns its place when a second consumer (another app, an external
client) needs the analytics. Until then it would be an extra layer wrapping
the same functions. The package layout keeps that option cheap: the app
imports pure functions, so an API could import the same ones later.

### D4. Immutable raw snapshots with a manifest
**Status:** Accepted

Every download run is saved byte-for-byte under
`data/raw/<snapshot-id>/<source>/` (the id is a UTC timestamp) and recorded in
that snapshot's `manifest.json` (URL, retrieval time, SHA-256, size). Row
counts and date ranges are reported by the quality report rather than the
manifest, so the ingest step never has to parse anything. Processing reads a
named snapshot and re-verifies every checksum first.

Yahoo is the one exception to "byte-for-byte": `yfinance` returns a
DataFrame, so its CSV serialisation is the raw form, and the manifest records
the exact call that produced it.

Why: our sources change underneath us. Shiller revises recent rows, FRED
serves revised vintages, Yahoo occasionally rewrites history. Without
snapshots, "re-running the analysis" would quietly produce different numbers.

Raw files are git-ignored (some are sizeable and the licences discourage
redistribution); manifests are committed.

### D5. Two canonical market series: daily from 1928, monthly from 1871
**Status:** Accepted

- **Daily** (`^GSPC`, 1928+) is the source of truth for returns, volatility,
  drawdowns, crash episodes and backtests.
- **Monthly** total-return series is built from **month-end `^GSPC` closes plus
  Shiller dividends** from 1928. Before 1928 only Shiller's monthly-average
  prices exist, so the 1871–1927 segment is used only for long-horizon return
  statistics and is labelled as averaged data (Q6).

Using Shiller's averaged prices for risk metrics would understate volatility
and drawdowns, so we do not.

### D6. Construct a daily total-return index back to 1928
**Status:** Accepted, implemented in M1

`^SP500TR` only starts in 1988. Without a longer daily TR series, any daily
backtest before 1988 would ignore dividends, which flatters strategies that
spend time in cash (dividend yields were 3–6% for much of the century).

Proposal: daily TR = daily price return + the month's dividend yield
(Shiller `D / 12 / P`) spread evenly across that month's trading days. This
is an approximation (real dividends arrive on ex-dates, not evenly), so it is
validated against `^SP500TR` over 1988+ and the tracking difference reported.
If the tracking error is unacceptable we fall back to monthly backtests
before 1988.

*Outcome (M1):* over 1988-01-05 to 2026-09-30 the construction's CAGR is
0.057 pp a year below the official index, monthly tracking error is 0.21%
annualised, and the worst calendar year (2009) differs by 0.41 pp. From 1988
the official index is used directly; the construction is only used before it.

### D7. FRED via the public CSV endpoint; ALFRED vintages optional
**Status:** Accepted option (a); revisit (b) at M6

The `fredgraph.csv` endpoint needs no API key and returned every series we
need during testing. It serves only the latest vintage, so revised macro data
(Q13) leaks a little future information into predictive work.

Options:
- **(a)** Latest vintage plus conservative publication lags, with the
  limitation documented. Simple; revision effects on monthly CPI-NSA and the
  unemployment rate are small; GDP revisions are the main concern.
- **(b)** Also pull first-release vintages from ALFRED for GDP (and possibly
  unemployment) for use in M6. Needs a free FRED API key in `.env`.

Recommendation: (a) now, (b) at M6 if you are happy to create a key.

### D8. Publication lags live in configuration
**Status:** Accepted

Each macro series carries an `availability_lag` in `sources.toml`. Proposed
starting values (conservative, covering older history when releases were
slower):

| Series | Lag applied |
|--------|-------------|
| CPI, unemployment | 1 month after reference month |
| Fed funds, T-bill, Treasury yields | none (market data) |
| Real GDP | 2 months after quarter end |
| Industrial production | 1 month |
| Shiller earnings / CAPE | 3 months |
| NBER recession | never used as a feature |

### D9. No silent filling
**Status:** Accepted

Gaps remain `NaN` in `interim/` and `processed/`. Alignment fills (quarterly
→ monthly) use an explicit as-of rule and add a boolean column recording that
the value was carried forward. Every fill and every dropped row is counted in
the quality report. The October 2025 CPI gap (Q11) is a concrete test case.

### D10. Configuration in TOML
**Status:** Accepted

`tomllib` is in the standard library, so no YAML dependency. Configuration
holds source identifiers, URLs, lags and the active snapshot; it never holds
secrets (those go in `.env`, git-ignored).

### D11. Yahoo access through `yfinance`, isolated in one module
**Status:** Accepted

`yfinance` is unofficial and occasionally breaks when Yahoo changes its
endpoints. Isolating it in `ingest/yahoo.py` and snapshotting the raw
response means a breakage stops new downloads but never affects analysis of
existing snapshots. The direct chart endpoint works as a fallback (confirmed
during the investigation).

### D12. Plotly for interactive charts, Matplotlib/Seaborn for static figures
**Status:** Accepted

The app and exploratory notebooks use Plotly. Report figures that need
precise typesetting (heatmaps, multi-panel figures for the findings reports)
use Matplotlib/Seaborn. Figure builders live in `viz/` so the same chart is
not written twice.

### D13. Tooling: pytest, hypothesis, ruff, mypy (src only)
**Status:** Accepted

`hypothesis` is included because drawdown and compounding logic has clean
invariants that property tests check far better than a handful of examples.
`mypy` runs on `src/` only; notebooks and the Streamlit app are exempt.

### D14. Project location and version control
**Status:** Accepted

The session's working directory is the ProspectAI repository, which is
unrelated, so nothing has been written there. MarketLens is created in the
empty `projects/data/` folder you attached, under `marketlens/`.
No git repository has been initialised; I will leave that to you unless you
ask otherwise.

### D15. Single-month CPI gaps are interpolated in the market panel only
**Status:** Accepted with M1

BLS never published October 2025 CPI. A missing month in the middle of the
CPI series would make every real return after it undefined. In
`market_monthly` that one month is filled with the geometric midpoint of its
neighbours and flagged in `cpi_interpolated`; the two-month change is exact, so
cumulative real returns are unaffected. `macro_monthly` keeps the gap
untouched. Longer gaps are never filled.

### D16. Incomplete final month is excluded from monthly data
**Status:** Accepted with M1

If daily data stops before the month's last business day, that month is left
out of `market_monthly` until the next build. Otherwise a few days of returns
would enter monthly statistics as a full month.

### D17. Risk-free rate and the common end date for M2 statistics
**Status:** Accepted with M2

The monthly risk-free return is the *previous* month's `TB3MS` divided by
1,200: the yield known at the start of a month is what an investor would
have earned over it. Sharpe and Sortino ratios therefore start in February
1934. Price, total and real statistics always share one end date, the last
month with published CPI. Otherwise the nominal figures would run a month
longer than the real ones, and comparisons between them would be off.

### D18. Static Matplotlib figures in M2; Plotly deferred to M8
**Status:** Accepted with M2 (amends D12)

D12 planned Plotly for notebooks. The M2 notebook and findings report use the
same Matplotlib builders in `viz/static.py` instead, so each figure exists
once. Interactive Plotly versions will be built for the dashboard in M8,
reading the same precomputed tables in `data/results/`.

### D19. Suspect daily closes are flagged, not corrected
**Status:** Accepted with M2: option (a)

M2 added an isolated-reversal check to the quality suite. It flags a daily
move larger than six recent standard deviations when at least 75% of it is
reversed the next day. Four `^GSPC` closes are flagged: 1935-04-16 (-10.0%),
1935-08-16 (-8.0%), 1936-09-16 (-5.8%) and 1961-04-17 (+3.5%). None of them is
a month-end, so only daily statistics are affected: best/worst days, and
daily volatility by about 0.1 percentage point. Options:

- **(a)** leave them as they are, flagged in the quality report (current);
- **(b)** set them to missing, so the two affected returns become one
  two-day return;
- **(c)** replace them from a second source.

Decision: (a). The closes stay as published and the quality report keeps
flagging them. Any later result that leans on daily data (M3 threshold events
in particular) must say whether one of these dates is involved.
