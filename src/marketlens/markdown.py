"""Minimal Markdown table rendering for generated reports."""

from __future__ import annotations

import datetime
from collections.abc import Callable, Mapping

import numpy as np
import pandas as pd

Formatter = Callable[[object], str]


def pct(decimals: int = 1, signed: bool = False) -> Formatter:
    sign = "+" if signed else ""
    return lambda v: "" if pd.isna(v) else f"{v:{sign}.{decimals}%}"  # type: ignore[arg-type]


def num(decimals: int = 2) -> Formatter:
    return lambda v: "" if pd.isna(v) else f"{v:,.{decimals}f}"  # type: ignore[arg-type]


def date(fmt: str = "%Y-%m-%d") -> Formatter:
    def render(value: object) -> str:
        # Missing dates (an unrecovered drawdown, say) render as an empty cell.
        if not isinstance(value, datetime.date | np.datetime64 | str) or pd.isna(value):
            return ""
        return f"{pd.Timestamp(value):{fmt}}"

    return render


def table(
    frame: pd.DataFrame,
    formats: Mapping[str, Formatter] | None = None,
    index: bool = True,
    escape_pipes: bool = True,
) -> str:
    """Render ``frame`` as a Markdown table, formatting columns by name."""
    formats = formats or {}
    data = frame.reset_index() if index else frame
    header = "| " + " | ".join(str(c) for c in data.columns) + " |"
    divider = "|" + "|".join("---" for _ in data.columns) + "|"
    body = []
    for row in data.itertuples(index=False):
        cells = []
        for column, value in zip(data.columns, row, strict=True):
            text = formats[column](value) if column in formats else _default(value)
            cells.append(text.replace("|", "\\|") if escape_pipes else text)
        body.append("| " + " | ".join(cells) + " |")
    return "\n".join([header, divider, *body])


def _default(value: object) -> str:
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, int):
        return f"{value:,}"
    if isinstance(value, float):
        return "" if pd.isna(value) else f"{value:,.4g}"
    if isinstance(value, pd.Timestamp):
        return f"{value:%Y-%m-%d}"
    return "" if value is None else str(value)
