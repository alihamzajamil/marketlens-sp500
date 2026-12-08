# MarketLens Architecture

MarketLens is a research codebase first and an application second. Most of the
value lives in a small set of carefully tested calculations (returns,
drawdowns, episode detection, walk-forward evaluation, backtest accounting).
The architecture exists to keep those calculations correct, isolated from I/O,
and reproducible from a fixed snapshot of source data.

## Guiding constraints

1. **Raw data is immutable.** Downloads are stored exactly as received, with a
   manifest recording where and when they came from. Everything downstream can
   be rebuilt offline from a snapshot.
2. **Missing data stays missing.** No silent forward-fills. When a gap is
   filled (e.g. aligning quarterly GDP to months), the rule is explicit,
   configured, and recorded in the data quality report.
3. **Time only flows forward.** Anything used to make a decision at time *t*
   (a model feature, a strategy signal, a regime threshold in predictive work)
   must have been knowable at *t*, including publication lags.
4. **Calculations are pure functions.** Analytics, models and the backtester
   take pandas objects and return pandas objects. They never read files or
   touch the network. This is what makes them testable.
5. **Notebooks narrate, they don't compute.** Any logic a finding depends on
   lives in `src/` and has tests. Notebooks import it.

## Data flow

```
  Yahoo Finance    FRED     CBOE     shillerdata.com
        │            │        │             │
        └────────────┴────┬───┴─────────────┘
                          │  ingest/     fetch, hash, snapshot
                          ▼
  data/raw/<snapshot-id>/<source>/...       + data/raw/<snapshot-id>/manifest.json
                          │  processing/ parse, type, standardise dates
                          │              (native frequency, no filling)
                          ▼
  data/interim/<series>.parquet              one tidy series per file
                          │  processing/ construct + align
                          │              (TR index, real index, as-of joins
                          │               with publication lags)
                          ▼
  data/processed/
      market_daily.parquet      prices, constructed TR, VIX, daily rates
      market_monthly.parquet    month-end prices, dividends, TR, real TR, CAPE
      macro_monthly.parquet     macro series aligned to month-end, lag-aware
                          │
          ┌───────────────┼──────────────────┐
          ▼               ▼                  ▼
     analytics/        models/           backtest/        pure functions
          │               │                  │
          └───────────────┴────────┬─────────┘
                                   ▼
               reports/   (tables, figures, findings)
               app/       (Streamlit; reads processed data + cached results)
```

The app never downloads anything. If a page needs a result that is expensive
to compute (walk-forward models, full backtest grids), the result is computed
by a script and saved under `data/results/`; the app reads it.

## Time conventions

- **Daily data** is indexed by trading date (tz-naive, US exchange date).
- **Monthly data** is indexed by the month-end calendar date. FRED labels
  monthly observations with the first of the month; we convert on parse so a
  January CPI reading sits at 31 January (the period it describes), and its
  *availability* date is handled separately by the publication lag.
- **Quarterly data** stays quarterly in `interim/`. It is only mapped onto
  months in the processed panel, with an explicit as-of rule.
- Two dates matter for every macro value: the period it describes and the
  date it became known. Descriptive analysis uses the first; anything
  predictive uses the second.

## Package layout and responsibilities

```
marketlens/
├── pyproject.toml            dependencies, tool config (ruff, pytest, mypy)
├── uv.lock                   exact resolved versions
├── config/
│   └── sources.toml          series IDs, URLs, publication lags, snapshot to use
├── data/                     (git-ignored except manifests)
│   ├── raw/                  one folder per snapshot: downloads + manifest.json
│   ├── interim/              parsed single series
│   ├── processed/            aligned analysis panels
│   └── results/              precomputed model/backtest outputs for the app
├── docs/                     architecture, inventory, methodology, decisions
├── notebooks/                one per research milestone, narrative only (02_ to 07_)
├── reports/
│   ├── figures/
│   └── findings/             written research findings per milestone
├── scripts/                  thin CLIs: build_data (M1), run_m2 to run_m7_analysis; later runners
├── src/marketlens/
│   ├── config.py             loads sources.toml, resolves paths
│   ├── data.py               loads the processed tables (both macro alignments) for analysis
│   ├── results.py            reads the precomputed tables in data/results/ (dashboard)
│   ├── markdown.py           table rendering for generated reports
│   ├── pipeline.py           snapshot -> interim -> processed -> report
│   ├── ingest/               snapshot.py (immutable storage), download.py (all sources)
│   ├── processing/           parsers, sources (bundle), construct (market), macro
│   ├── quality/              checks (generic), validation (suite), report
│   ├── analytics/            returns, risk, rolling, inference, performance (M2); drawdowns,
│   │                         events, crashes (M3); seasonality, calendar_effects (M4);
│   │                         macro, macro_effects (M5)
│   ├── models/               features, labels, walkforward, baselines, evaluation,
│   │                         clustering, experiments (M6)
│   ├── backtest/             engine (daily accounting, costs, cash), strategies, metrics,
│   │                         accumulation (lump sum, instalments, dips), studies (M7)
│   └── viz/                  static.py (Matplotlib report figures), interactive.py (Plotly HTML)
├── app/                      Streamlit: streamlit_app.py, common.py, sections/ (one per page)
└── tests/
    ├── unit/                 formulas against hand-computed fixtures
    ├── integration/          synthetic snapshot → processed, plus real-snapshot checks
    └── helpers.py            builders for synthetic raw files in each source's format
```

Module boundaries, in brief:

| Package | Owns | Must not |
|---------|------|----------|
| `ingest` | HTTP, retries, writing raw bytes, manifest entries | Parse or alter content |
| `processing` | Parsing raw files, dtype/date standardisation, constructing derived series, alignment | Download, fill gaps silently |
| `quality` | Range/continuity/duplicate/staleness checks, cross-source reconciliation, the quality report | Modify data |
| `analytics` | Statistical calculations used by EDA, crash, seasonality, macro work | Do I/O |
| `models` | Feature/label construction, walk-forward loop, baselines, metrics | Tune on test folds |
| `backtest` | Position accounting, execution timing, costs, cash yield | Peek past the decision date |
| `viz` | Figures reused by notebooks, reports and the app | Compute statistics |
| `app` | Layout, widgets, explanations | Contain analytical logic |

I am deliberately not creating abstract base classes for "data sources" or
"strategies" up front. The four downloaders are short functions in one module,
sharing the snapshot writer; that is simpler than a plugin hierarchy. A
strategy is a function from market series to a target-weight series, with
NaN meaning "no instruction"; the engine alone handles timing, drift and
costs. M7 did not need anything more general.

## Testing and validation standards

**Unit tests (every milestone).** Each financial formula is checked against a
hand-computed example small enough to verify on paper: CAGR on a three-year
series, a drawdown episode with a known peak/trough/recovery, a Sortino ratio
on six returns, a backtest that trades twice with known costs. Edge cases are
tested explicitly: empty input, a single observation, all-NaN columns, a
drawdown that never recovers, a series that starts in a drawdown.

**Property tests** (via `hypothesis`) for invariants that should hold on any
input: drawdowns are ≤ 0 and zero at new highs; compounding monthly returns
reproduces the index level; a zero-cost buy-and-hold backtest reproduces the
underlying total return exactly.

**Cross-source reconciliation (data).** Independent sources must agree within
stated tolerances, and the tolerance is part of the test:
- Constructed daily TR vs `^SP500TR` over 1988+.
- Month-end `^GSPC` vs Shiller monthly average (expected to differ, but
  correlation and level should be close).
- CBOE VIX vs FRED `VIXCLS`.
- Monthly total returns vs Ken French market returns, if that source is added.

**Integration tests.** `tests/helpers.py` writes small synthetic files in the
exact format of each source (including a Shiller-layout workbook), so the full
raw → processed path runs without the network or redistributing source data.
Tests marked `snapshot` run against the local real snapshot and check
well-documented historical values; they skip when no snapshot exists.

**Leakage tests (M6, M7).** Shuffle or perturb data *after* a cut-off date and
assert that features, signals and predictions *before* it do not change. This
is the most direct way to prove there is no look-ahead.

**Definition of done for a milestone.** Tests pass; `ruff` is clean; every
number quoted in a findings report can be regenerated by a script or notebook
cell in the repo; limitations are written down.

## What is deliberately left out

- **PostgreSQL.** The full processed dataset is a few tens of MB. Parquet is
  faster to work with, versionable by snapshot, and needs no service. See D2.
- **FastAPI.** There is no second consumer of the analytics yet. See D3.
- **Orchestration (Airflow, Prefect, Dagster).** One `build_data` script with
  clear stages is enough for a handful of sources updated monthly.
