# MarketLens

Research platform for the historical behaviour of the S&P 500: returns, risk,
drawdowns and recoveries, calendar effects, macroeconomic context, predictive
modelling and strategy backtests. The aim is evidence that holds up to
scrutiny, not a dashboard of every available metric.

**Status:** Milestones 0–2 approved. Milestone 3 (crashes and recovery) not started.

## Documents

- [Architecture](docs/ARCHITECTURE.md): data flow, module boundaries, testing standards
- [Dataset inventory](docs/DATASET_INVENTORY.md): sources, observed coverage, known data issues
- [Methodology](docs/METHODOLOGY.md): how each research question will be answered
- [Data dictionary](docs/DATA_DICTIONARY.md): every processed column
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

## Disclaimer

MarketLens describes what has happened historically. It is not investment
advice, and past market behaviour does not guarantee future results.
