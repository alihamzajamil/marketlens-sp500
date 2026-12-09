# MarketLens

**Evidence-based research on 98 years of the S&P 500, built to survive scrutiny.**

"Stocks always come back." "Sell in May." "Buy the dip." "Time the market with a
moving average." MarketLens tests the claims investors repeat most against
nearly a century of data (December 1927 to today), and reports what holds,
what doesn't, and how sure we can be.

Every number is produced by a script you can rerun from an immutable data
snapshot. Every result is tested for chance, look-ahead bias and
over-fitting before we state it. Where the evidence is weak, we say so.

![The MarketLens dashboard: overview page](docs/images/dashboard_overview.png)

| | |
|---|---|
| **Scope** | S&P 500 daily data from 1928, monthly from 1871, plus macro data from FRED, Shiller and Cboe |
| **Questions answered** | Returns, crashes, seasonality, the economy, forecasting, timing rules, lump sum vs. instalments |
| **Deliverables** | 6 written research reports, 14 interactive charts, 40+ figures, 8-page dashboard |
| **Engineering** | Python 3.12, ~8,000 lines of library code, 208 automated tests, fully reproducible |
| **Status** | Milestones 0 to 7 approved; dashboard (M8) built and awaiting approval. See the [roadmap](docs/ROADMAP.md) |

---

## The headline results

| Question | What the data says | How confident |
|---|---|---|
| What has the market actually returned? | **10.2% a year** with dividends reinvested, 6.3% price only, **7.0% after inflation** | High, though the sample is one country in a strong century |
| Is holding for the long run safe? | Every 20-year window since 1928 beat inflation, but that's only about **4 independent periods** | Moderate: thinner than it looks |
| How often does it crash? | 74 falls of 5% or more, **7 of 30% or more**; recovery after 1973 took **12 years** in real terms | High |
| Does buying the dip pay? | **No.** Buying after a 5%, 10%, 20% or 30% fall did no better than buying on a random day | High, tested across 48 comparisons |
| Do calendar effects work? | **Mostly noise.** After correcting for multiple testing, only September survives, and its edge has faded | High that most effects are noise |
| Does the market predict the economy? | It **leads**: peaked a median 3 months before recessions, bottomed before recovery in 14 of 15 | Moderate: association, not cause |
| Can ML forecast direction? | **No.** Nothing beat a simple base rate for next-month direction or 10% falls | High: leakage-tested, out-of-sample |
| Can ML forecast volatility? | **Yes.** About 40-45% of next month's variation, and plain GARCH did best | High |
| Did any timing rule beat buy-and-hold? | **No.** Buy-and-hold returned 11.0%; 15 rules returned 7.4% to 10.6% | High on return, low on the risk edge |
| Lump sum or instalments? | Lump sum won in **69%** of start months over 10 years | High, but starts overlap heavily |

**The pattern behind the table:** the simple, boring approach (own the market, don't try
to be clever about when) was hard to beat. Most of the apparent edges
shrank or vanished once we corrected for luck.

---

## Findings in detail

Each section links to the full write-up, which has the caveats, the robustness checks and the tables behind every number.

### 1. Dividends and inflation change the story a lot

From December 1927 to October 2026, a dollar in the index price grew to
**$429** (6.3% a year). With dividends reinvested it grew to **$15,143**
(10.2%). In 1927 purchasing power, after inflation, it was **$776** (7.0%). When someone quotes "the market's
return", ask which one.

![Growth of $1 since 1927: total return, real return and price only](reports/figures/m2_growth_of_one_dollar.png)

Holding longer narrowed the range of outcomes a lot, and every 20-year stretch
since 1928 beat inflation. But overlapping windows add up to only about four
independent 20-year periods. → [Historical performance](reports/findings/M2_historical_performance.md)

### 2. Crashes are common and recoveries can take very long

The index has been at least 5% below a record **74 times** since 1928, and
**7 of those falls were 30% or more**. The time to recover depends on what you measure. After the 1973 peak:

| Measure | Time to regain the high |
|---|---|
| Price only | 7.5 years |
| Dividends reinvested | 3.5 years |
| After inflation | **12 years** |

![S&P 500 price decline from its all-time high, with the deepest crashes labelled](reports/figures/m3_drawdown_price.png)

Buying right after a 5%, 10%, 20% or 30% fall did not produce better or worse
returns than buying on any random day. That held across 48 comparisons, using
tests that account for how declines cluster in time. → [Crashes and recovery](reports/findings/M3_crashes_and_recovery.md)

### 3. Most calendar "effects" are noise; September is the exception

With twelve months to choose from, one will look special by chance alone.
After adjusting for that, **September** is the only month that stands out,
and it does so in every sub-period since the 1920s, though the gap has shrunk
a lot since 2003. The Monday effect was real from the 1950s to the 1980s and
has since disappeared.

![Average return by calendar month since 1928, with 90% intervals](reports/figures/m4_month_of_year.png)

→ [Seasonality and calendar effects](reports/findings/M4_seasonality.md)

### 4. The market moves before the economy does

Stock returns line up as closely with *next* year's GDP growth as with this
year's. The market peaked a median of three months before recessions began and
bottomed before the recession ended in 14 of 15 cases. High inflation was the
clearest bad environment: in years above 6%, real returns averaged **-4.5%**.
Each of these is an association, not a cause.

![Total-return index around each of the 15 recessions since 1929](reports/figures/m5_recession_paths.png)

→ [The stock market and the economy](reports/findings/M5_macro.md)

### 5. Models couldn't forecast direction, but they could forecast volatility

Models were trained only on information published at the time and refitted
every year from 1975. They did not beat a simple base rate at predicting next
month's direction, or at predicting a 10% fall within a year (the best
adjusted p-value across ten comparisons was 0.13). Volatility was different:
every forecast explained about 40-45% of the variation in next month's
volatility, and plain GARCH(1,1) beat both machine-learning models.

![Brier skill of each forecasting model against the historical base rate](reports/figures/m6_forecast_skill.png)

The unsupervised regime model found three stable states: expansion (68% of
months since 1953), slowdown (20%) and **inflationary tightening** (12%). That last
one was followed by a 10% fall within a year in 46% of months, against about 25%
otherwise. → [Machine learning](reports/findings/M6_machine_learning.md) · [Model limitations](docs/MODEL_LIMITATIONS.md)

### 6. No timing rule beat buying and holding

From 1934, buy-and-hold returned **11.0% a year**. Fifteen moving-average,
momentum and volatility-target rules returned 7.4% to 10.6%. The best of
them, the 200-day moving average, did what its fans claim: it roughly halved the worst fall.

| | Buy and hold | 200-day average |
|---|---|---|
| Return per year | **11.0%** | 10.6% |
| Worst fall | -50.9% | **-25.1%** |
| Worst 12 months | -49.6% | **-15.9%** |
| Sharpe ratio | 0.528 | 0.677 |
| Time in market | 100% | 69% |

But once we allow for having tried 15 variants, that better risk-adjusted
return is indistinguishable from luck (adjusted p = 0.70, deflated Sharpe 0.58
against the 0.95 usual bar). It beat buy-and-hold in five decades and trailed in
the other five. Costs also decide the fast rules: at 25 bps per trade the 50-day average falls from 8.2% to 4.1%.

![Growth of $1 for buy-and-hold and four timing rules since 1934](reports/figures/m7_growth.png)

### 7. Lump sum beat instalments, and waiting for a dip lost

Investing a lump sum at once beat 12 monthly instalments in **69%** of start
months over 10 years, because stocks usually beat cash. Instalments came out
ahead when a fall followed soon after the start (best cases: 1937, 1973, 2008). Waiting for a 5% dip was a coin toss; waiting for a 20% dip lost in 59% of cases, with a median shortfall of 14%.

![Twelve monthly instalments against a lump sum, by start month](reports/figures/m7_instalments.png)

→ [Backtesting](reports/findings/M7_backtesting.md)

---

## What this means for an investor

*Descriptive takeaways from the history, not advice.*

1. **Know which return is being quoted.** The gap between 6.3% and 10.2% is the dividends; the gap to 7.0% is inflation.
2. **Plan for drawdowns, not to avoid them.** A 30% fall has happened 7 times, and real recovery can take over a decade.
3. **Don't pay for timing signals without asking how many were tried.** Our best rule's edge vanished after correcting for 15 attempts.
4. **Be sceptical of calendar folklore.** One month out of twelve survived honest testing.
5. **Volatility is the forecastable part.** Risk management and position sizing have a firmer evidentiary footing than return prediction.
6. **The cost of caution is measurable.** Instalments cost about 3.7% of final wealth in the median case; they buy a narrower range of outcomes.

---

## How we avoid fooling ourselves

Research like this fails quietly: a pattern found by trying many things looks
like a discovery. MarketLens builds in protections against the usual failure
modes.

| Risk | Protection |
|---|---|
| **Cherry-picking** | Headline settings for every strategy are fixed before results are seen; all other variants are reported next to them |
| **Multiple testing** | Benjamini-Hochberg adjusted p-values across every family of tests; deflated Sharpe ratio for the best of many strategies |
| **Autocorrelated data** | Block bootstrap (12-month blocks) and HAC standard errors; overlapping windows are flagged as such |
| **Look-ahead bias** | Signals trade at the *next* close; macro series are joined by **publication date**, not period date; automated leakage tests change future data and assert past outputs don't move |
| **Over-fitting** | Walk-forward models refitted yearly with purge and embargo; compared against naive baselines |
| **Data drift** | Raw downloads are saved as hashed, immutable snapshots; results are tied to a snapshot ID |
| **Silent data errors** | Range, continuity, duplicate and staleness checks; cross-source reconciliation; a published data-quality report. If validation fails, nothing is published |
| **Flattering assumptions** | Dividends included back to 1928; trading costs at 0, 5, 10 and 25 bps; cash earns the T-bill rate |

---

## Technical overview

### Architecture

```
  Yahoo Finance      FRED        Cboe        Shiller
        └─────────────┴─────┬─────┴─────────────┘
                            │  ingest/       fetch, SHA-256, snapshot (immutable)
                            ▼
              data/raw/<snapshot-id>/ + manifest.json
                            │  processing/   parse, type, align (no silent fills)
                            ▼
        data/processed/  market_daily · market_monthly · macro_monthly   (Parquet)
                            │
          ┌─────────────────┼──────────────────┐
          ▼                 ▼                  ▼
      analytics/         models/            backtest/       pure functions, no I/O
          └─────────────────┼──────────────────┘
                            ▼
        reports/ (findings, tables, figures)  ·  data/results/ (cached)
                            ▼
                  app/  Streamlit dashboard (read-only)
```

### Design principles

1. **Raw data is immutable.** Sources revise history underneath you (Shiller, FRED vintages, Yahoo), so every run is pinned to a hashed snapshot.
2. **Missing data stays missing.** Every fill rule is explicit, configured and logged in the quality report.
3. **Time only flows forward.** Anything used at time *t* must have been knowable at *t*, including publication lags.
4. **Calculations are pure functions.** Analytics, models and the backtester take pandas objects and return pandas objects, which is what makes them testable.
5. **Notebooks narrate, they don't compute.** Any logic a finding relies on lives in `src/` with tests.
6. **No premature infrastructure.** Parquet instead of PostgreSQL, Streamlit instead of FastAPI, one build script instead of an orchestrator. Each choice is recorded in [`docs/DECISIONS.md`](docs/DECISIONS.md) with the condition that would make us revisit it.

### Notable technical work

- **Daily total-return index back to 1928.** The official `^SP500TR` begins in 1988. We construct a daily series from price returns plus Shiller's dividends spread across each month's trading days, and verify it against the official index over the overlap. Without it, any pre-1988 backtest would ignore a 3-6% dividend yield and flatter strategies that hold cash.
- **Lag-aware macro panel.** Each macro value carries both the period it describes and the date it became known. Descriptive work uses the first; predictive work uses the second.
- **Crash and recovery engine.** Episode detection (peak, trough, recovery) with censoring for episodes that never recover, tested on synthetic paths with known answers and cross-checked against 1929, 1987, 2008 and 2020.
- **Walk-forward ML harness.** 15 features and three targets (direction, 10% drawdown, volatility); logistic regression, gradient boosting, GARCH(1,1) and EWMA, scored with Brier skill, AUC and QLIKE against base rates.
- **Backtest engine.** Daily position accounting with next-close execution, weight drift, per-trade costs and cash yield. Zero-cost buy-and-hold reproduces the total-return index to within 1.5e-14.

### Stack

| Layer | Tools |
|---|---|
| Language and environment | Python 3.12, `uv` with a lockfile |
| Data | pandas, NumPy, PyArrow (Parquet), python-calamine, yfinance, requests |
| Statistics | SciPy, statsmodels (HAC regressions, tests), `arch` (GARCH) |
| Machine learning | scikit-learn (logistic, histogram gradient boosting, K-Means) |
| Visualisation | Matplotlib and seaborn (reports), Plotly (interactive), Streamlit (dashboard) |
| Quality | pytest, Hypothesis (property tests), ruff, mypy |

### Testing

208 tests (~2,500 lines) across four kinds:

- **Unit tests** check every financial formula against a hand-computed example small enough to verify on paper, including edge cases (empty input, one observation, a drawdown that never recovers).
- **Property tests** (Hypothesis) check invariants: drawdowns are never positive; compounding monthly returns reproduces the index; zero-cost buy-and-hold equals the underlying return.
- **Leakage tests** perturb data after a cut-off and assert that earlier features, signals and forecasts don't change.
- **Integration tests** run the full raw-to-processed pipeline offline on synthetic data, check documented historical values against the real snapshot, and render every dashboard page.

---

## The dashboard

Eight sections, each answering one question. Filters cover start year, series, trading costs, crash database and significance level. Every page explains how to read its charts and ends with caveats, sources and the full findings.

| Section | The question |
|---|---|
| **Overview** | What has the market delivered, and how bad did it get? |
| **Returns and risk** | How did returns vary by decade, year and holding period? |
| **Crashes and recovery** | How often did it fall, how far, and how long until it came back? |
| **Calendar effects** | Do months, weekdays or the election cycle matter after honest testing? |
| **The economy** | How did stocks behave under inflation, recessions and rate changes? |
| **Forecasts** | Could models using only past information see what was coming? |
| **Timing strategies** | Did any rule beat buy-and-hold after trading costs? |
| **Lump sum or instalments** | Invest at once, spread it out, or wait for a dip? |

![Calendar effects page: monthly returns heatmap since 1928](docs/images/dashboard_calendar.png)

![Timing strategies page: risk and return of every rule](docs/images/dashboard_strategies.png)

The app never downloads data or fits a model. It reads results the analysis scripts have already saved, so it starts fast and always matches the reports.

---

## Run it yourself

You'll need [uv](https://docs.astral.sh/uv/).

```bash
uv sync --all-extras
```

**1. Build the data**

```bash
uv run python scripts/build_data.py --download   # fresh snapshot from every source, then build
uv run python scripts/build_data.py              # or rebuild offline from the latest snapshot
```

**2. Run the analyses** (in order; later ones build on earlier ones)

```bash
uv run python scripts/run_m2_analysis.py   # historical performance
uv run python scripts/run_m3_analysis.py   # crashes and recovery
uv run python scripts/run_m4_analysis.py   # seasonality and calendar effects
uv run python scripts/run_m5_analysis.py   # the economy
uv run python scripts/run_m6_analysis.py   # machine learning (about 3 minutes)
uv run python scripts/run_m7_analysis.py   # backtesting (needs the M6 results)
```

**3. Open the dashboard**

```bash
uv run streamlit run app/streamlit_app.py
```

**4. Run the tests**

```bash
uv run pytest
```

---

## Repository map

```
app/              Streamlit dashboard, one file per section
config/           data sources, series IDs, publication lags
data/             raw snapshots, processed tables, cached results (git-ignored)
docs/             architecture, methodology, decisions, data dictionary, roadmap
notebooks/        one per milestone, with the robustness checks
reports/          findings, tables, static figures, interactive HTML charts
scripts/          build and analysis scripts
src/marketlens/   ingest, processing, quality, analytics, models, backtest, viz
tests/            unit, integration and leakage tests
```

**Documentation:**
[Architecture](docs/ARCHITECTURE.md) ·
[Methodology](docs/METHODOLOGY.md) ·
[Decisions](docs/DECISIONS.md) ·
[Dataset inventory](docs/DATASET_INVENTORY.md) ·
[Data dictionary](docs/DATA_DICTIONARY.md) ·
[Model limitations](docs/MODEL_LIMITATIONS.md) ·
[Data quality report](reports/data_quality_report.md) ·
[Roadmap](docs/ROADMAP.md)

## Data sources

- **Yahoo Finance:** S&P 500 daily closes (`^GSPC`) and total-return index (`^SP500TR`)
- **Robert Shiller:** monthly prices, dividends, earnings and CPI back to 1871
- **FRED (St. Louis Fed):** inflation, interest rates, unemployment, industrial production, GDP, NBER recession dates
- **Cboe:** the VIX, from 1990

## Roadmap

| Milestone | Status |
|---|---|
| M0-M1 Architecture; data collection and engineering | Approved |
| M2 Historical performance | Approved |
| M3 Crashes and recovery | Approved |
| M4 Seasonality and calendar effects | Approved |
| M5 Macroeconomic analysis | Approved |
| M6 Machine learning and forecasting | Approved |
| M7 Strategy backtesting | Approved |
| M8 Streamlit dashboard | Built, awaiting approval |
| M9 Hardening, documentation, deployment | Not started |

## Limitations and disclaimer

- **One index, one country, one unusually good century.** US large caps are the best-case sample; results may not transfer to other markets.
- **Few independent episodes.** Nine decades contain only a handful of long bear markets, and overlapping windows make results look more precise than they are.
- **Before taxes and fund fees.** Taxes would hurt frequently trading rules far more than buy-and-hold. Trading costs before the 1990s were well above those modelled.
- **Latest data vintage.** Macro series use the latest revisions with publication lags, not first-release figures.

MarketLens describes what has happened. It does not predict what will happen
and **is not investment advice**. Past market behaviour does not guarantee
future results.
