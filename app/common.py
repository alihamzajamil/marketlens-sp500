"""Shared layout for the dashboard pages: cached loading, tables, sources and caveats.

Pages only arrange precomputed results. Every number on screen comes from
``data/processed/`` or ``data/results/``, written by the scripts in
``scripts/``; nothing here estimates anything.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from marketlens.config import PROJECT_ROOT
from marketlens.data import ProcessedData, load_processed
from marketlens.results import MissingResultError, load_result

FINDINGS = PROJECT_ROOT / "reports" / "findings"
DISCLAIMER = (
    "Historical analysis only: not investment advice. Past market behaviour does not "
    "guarantee future results."
)


@st.cache_data(show_spinner=False)
def result(milestone: str, name: str) -> pd.DataFrame:
    return load_result(milestone, name)


@st.cache_resource(show_spinner=False)
def processed() -> ProcessedData:
    # Cached as a resource: the frames are read-only here and too large to copy per rerun.
    return load_processed()


def guarded(body: Callable[[], None]) -> None:
    """Run a page body; if a table it needs is missing, say how to build it."""
    try:
        body()
    except MissingResultError as exc:
        st.warning(f"This section's results have not been generated yet. {exc}")
    except FileNotFoundError as exc:
        st.warning(str(exc))


def header(title: str, question: str, summary: str) -> None:
    st.title(title)
    st.markdown(f"**The question.** {question}")
    st.markdown(summary)


def chart(figure: go.Figure) -> None:
    st.plotly_chart(figure, width="stretch", config={"displaylogo": False})


def table(
    frame: pd.DataFrame,
    percent: Iterable[str] = (),
    decimals: dict[str, int] | None = None,
    labels: dict[str, str] | None = None,
    index: bool = True,
    height: int | None = None,
) -> None:
    """A results table with percentages shown as percentages and readable headers.

    Values stay numeric so columns still sort; ``percent`` columns are scaled by 100.
    """
    shown = frame.copy()
    config: dict[str, object] = {}
    labels = labels or {}
    for column in percent:
        if column in shown:
            shown[column] = shown[column] * 100
            config[column] = st.column_config.NumberColumn(
                labels.get(column, column), format="%.1f%%"
            )
    for column, places in (decimals or {}).items():
        if column in shown:
            config[column] = st.column_config.NumberColumn(
                labels.get(column, column), format=f"%.{places}f"
            )
    for column in shown.columns:
        if pd.api.types.is_datetime64_any_dtype(shown[column]) and column not in config:
            config[column] = st.column_config.DateColumn(
                labels.get(column, column), format="YYYY-MM-DD"
            )
    if index and isinstance(shown.index, pd.DatetimeIndex):
        shown.index = shown.index.strftime("%Y-%m-%d")
    for column, label in labels.items():
        if column in shown and column not in config:
            config[column] = st.column_config.Column(label)
    kwargs: dict[str, object] = {"column_config": config, "hide_index": not index}
    if height is not None:
        kwargs["height"] = height
    st.dataframe(shown, width="stretch", **kwargs)  # type: ignore[arg-type]


def how_to_read(text: str) -> None:
    st.caption(text)


def footer(caveats: list[str], sources: list[str], findings: str | None = None) -> None:
    """Caveats, data sources and the written findings: the same block ends every page."""
    st.divider()
    st.subheader("Caveats")
    st.markdown("\n".join(f"- {c}" for c in caveats))
    st.subheader("Sources")
    st.markdown("\n".join(f"- {s}" for s in sources))
    build = processed().build
    st.caption(
        f"Data snapshot {build.get('snapshot_id', 'unknown')}, built "
        f"{str(build.get('built_at', 'unknown'))[:10]}. {DISCLAIMER}"
    )
    if findings:
        path = FINDINGS / findings
        if path.exists():
            with st.expander(f"Full written findings ({path.relative_to(PROJECT_ROOT)})"):
                st.markdown(_read(path))


@st.cache_data(show_spinner=False)
def _read(path: Path) -> str:
    return path.read_text()


# Source lines reused across pages.
SOURCE_YAHOO = "S&P 500 daily closes (`^GSPC`) and total-return index (`^SP500TR`): Yahoo Finance"
SOURCE_SHILLER = (
    "Monthly prices, dividends, earnings and CPI from 1871: Robert Shiller, *Irrational "
    "Exuberance* data"
)
SOURCE_FRED = (
    "Inflation, interest rates, unemployment, industrial production, GDP and NBER recession "
    "dates: FRED, Federal Reserve Bank of St. Louis"
)
SOURCE_CBOE = "VIX: Cboe (daily, from 1990)"
