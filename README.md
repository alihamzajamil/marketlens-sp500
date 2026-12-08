# MarketLens

Research platform for the historical behaviour of the S&P 500: returns, risk,
drawdowns and recoveries, calendar effects, macroeconomic context, predictive
modelling and strategy backtests. The aim is evidence that holds up to
scrutiny, not a dashboard of every available metric.

**Status:** Milestones 0–7 approved. Milestone 8 (Streamlit dashboard) built, awaiting approval.

## Documents

- [Architecture](docs/ARCHITECTURE.md): data flow, module boundaries, testing standards
- [Dataset inventory](docs/DATASET_INVENTORY.md): sources, observed coverage, known data issues
- [Methodology](docs/METHODOLOGY.md): how each research question will be answered
- [Data dictionary](docs/DATA_DICTIONARY.md): every processed column
- [Model limitations](docs/MODEL_LIMITATIONS.md): what the M6 models can and cannot be used for
- [Decisions](docs/DECISIONS.md): technical decisions and open questions
- [Roadmap](docs/ROADMAP.md): milestone status

## Environment

Requires [uv](https://docs.astral.sh/uv/).

```bash
uv sync                    # core analysis stack
uv sync --all-extras       # plus ML and Streamlit
```

## Building the data

```bash
uv run python scripts/build_data.py --download   # new snapshot from all sources, then build
uv run python scripts/build_data.py              # rebuild from the latest snapshot, offline
uv run pytest                                    # tests (real-data tests skip without a snapshot)
```

Outputs: `data/processed/*.parquet` (see the [data dictionary](docs/DATA_DICTIONARY.md))
and `reports/data_quality_report.md`. A build that fails validation writes the
report but publishes no processed data.

## Historical performance (M2)

```bash
uv run python scripts/run_m2_analysis.py
```

This writes `reports/findings/m2_tables.md` (every number the findings quote),
`reports/figures/m2_*.png` and `data/results/m2/*.csv`. The written findings
are in [`reports/findings/M2_historical_performance.md`](reports/findings/M2_historical_performance.md),
and the exploratory work is in `notebooks/02_historical_performance.ipynb`.

## Crashes and recovery (M3)

```bash
uv run python scripts/run_m3_analysis.py
```

This writes `reports/findings/m3_tables.md`, static figures in
`reports/figures/m3_*.png`, and interactive HTML in
`reports/figures/interactive/` (it loads plotly.js from the CDN). The crash
database and event lists go to `data/results/m3/` as Parquet and CSV. The
findings are in [`reports/findings/M3_crashes_and_recovery.md`](reports/findings/M3_crashes_and_recovery.md),
and the exploratory work is in `notebooks/03_crashes_and_recovery.ipynb`.

## Seasonality and calendar effects (M4)

```bash
uv run python scripts/run_m4_analysis.py
```

This writes `reports/findings/m4_tables.md` (including a register of every
significance test run), static heatmaps and charts in
`reports/figures/m4_*.png`, interactive HTML in `reports/figures/interactive/`,
and the result tables to `data/results/m4/`. The findings are in
[`reports/findings/M4_seasonality.md`](reports/findings/M4_seasonality.md),
and the robustness checks are in `notebooks/04_seasonality.ipynb`.

## Macroeconomic analysis (M5)

```bash
uv run python scripts/run_m5_analysis.py
```

This writes `reports/findings/m5_tables.md`, static figures in
`reports/figures/m5_*.png`, interactive HTML in `reports/figures/interactive/`
(regime timeline, macro scatter explorer, paths through recessions) and the
result tables to `data/results/m5/`. The findings are in
[`reports/findings/M5_macro.md`](reports/findings/M5_macro.md), and the
robustness checks (sub-periods, training windows, alternative growth measure)
are in `notebooks/05_macro.ipynb`. Every relationship reported there is an
association; none of it establishes cause.

## Machine learning (M6)

```bash
uv sync --all-extras                        # scikit-learn and arch
uv run python scripts/run_m6_analysis.py    # about 3 minutes
```

This writes `reports/findings/m6_tables.md`, static figures in
`reports/figures/m6_*.png`, interactive HTML in `reports/figures/interactive/`
and every forecast, score and refit to `data/results/m6/`. The findings are in
[`reports/findings/M6_machine_learning.md`](reports/findings/M6_machine_learning.md),
the robustness checks in `notebooks/06_machine_learning.ipynb`, and the
models' limits in [`docs/MODEL_LIMITATIONS.md`](docs/MODEL_LIMITATIONS.md).
The forecasts are research output, not trading signals.

## Backtesting (M7)

```bash
uv run python scripts/run_m7_analysis.py    # needs the M6 results; under a minute
```

This backtests moving-average, momentum and volatility-targeting rules (and
two rules built on the M6 forecasts) against buy-and-hold from 1934, at four
trading-cost levels, and compares investing a lump sum at once with
instalments and with waiting for a dip, from every start month. It writes
`reports/findings/m7_tables.md`, figures in `reports/figures/m7_*.png` and
`reports/figures/interactive/`, and every table to `data/results/m7/`. The
findings are in
[`reports/findings/M7_backtesting.md`](reports/findings/M7_backtesting.md),
the robustness checks (sub-periods, execution timing, look-back windows,
suspect closes, start decades) in `notebooks/07_backtesting.ipynb`. Results
are before taxes and are historical simulations, not recommendations.

## Dashboard (M8)

```bash
uv sync --all-extras                          # includes Streamlit
uv run streamlit run app/streamlit_app.py     # http://localhost:8501
```

Eight sections: overview, returns and risk, crashes and recovery, calendar
effects, the economy, forecasts, timing strategies, and lump sum or
instalments. The app reads `data/processed/` and `data/results/` only, so
run `build_data.py` and the M2-M7 scripts first; a section whose results are
missing says which script to run. Each section has filters, notes on how to
read every chart, its caveats and sources, and the full written findings.

## Disclaimer

MarketLens describes what has happened historically. It is not investment
advice, and past market behaviour does not guarantee future results.
