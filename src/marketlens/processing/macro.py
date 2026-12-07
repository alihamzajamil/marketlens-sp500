"""Monthly macroeconomic panel, in two views.

``build_macro_monthly`` indexes every value by the period it *describes*:
January's CPI sits at 31 January. That is the right view for descriptive work
("what did markets do while inflation was high").

``lag_to_availability`` re-indexes the same values by the month they were
*published*, using the lags in config/sources.toml. Anything predictive (M5
regressions, M6 features, regime labels used for decisions) must use this
view, otherwise it quietly uses information nobody had at the time.
"""

from __future__ import annotations

import pandas as pd

from marketlens.config import FredSeries

# Daily FRED series that belong in the monthly panel, and their monthly name.
# The other daily series (DTB3, DGS10, VIXCLS) duplicate monthly ones and are
# kept at daily frequency for backtesting and reconciliation only.
MONTHLY_MEANS_OF_DAILY = {"term_spread_10y2y_daily": "term_spread_10y2y"}

# A monthly mean from a handful of days is not a monthly mean. FRED's own
# monthly averages cover every business day; 15 is a floor that excludes the
# current, unfinished month without discarding months with a few holidays.
MIN_DAYS_FOR_MONTHLY_MEAN = 15

# Derived column -> the source columns it is computed from. A derived value is
# only known once all of its inputs are, so it inherits their longest lag.
DERIVED_FROM: dict[str, tuple[str, ...]] = {
    "inflation_yoy": ("cpi_nsa",),
    "real_gdp_growth_yoy": ("real_gdp",),
    "industrial_production_yoy": ("industrial_production",),
    "term_spread_10y3m": ("treasury_10y", "tbill_3m"),
}

# Quarterly values are carried through the two months until the next release
# when re-indexed by availability: that is genuinely the latest number an
# investor could have seen.
QUARTERLY_CARRY_MONTHS = 2


def build_macro_monthly(series: dict[str, pd.Series], specs: dict[str, FredSeries]) -> pd.DataFrame:
    """Combine FRED series into one month-end panel without filling anything."""
    columns: dict[str, pd.Series] = {}
    for column, values in series.items():
        frequency = specs[column].frequency
        if frequency in ("M", "Q"):
            # Quarterly values land on the quarter's last month; the other two
            # months stay NaN in this view.
            columns[column] = values
        elif column in MONTHLY_MEANS_OF_DAILY:
            observed = values.dropna()
            grouped = observed.resample("ME")
            means = grouped.mean().where(grouped.count() >= MIN_DAYS_FOR_MONTHLY_MEAN)
            columns[MONTHLY_MEANS_OF_DAILY[column]] = means

    panel = pd.DataFrame(columns)
    full_range = pd.date_range(panel.index.min(), panel.index.max(), freq="ME", name="date")
    panel = panel.reindex(full_range)

    panel["inflation_yoy"] = panel["cpi_nsa"].pct_change(12)
    panel["industrial_production_yoy"] = panel["industrial_production"].pct_change(12)
    panel["term_spread_10y3m"] = panel["treasury_10y"] - panel["tbill_3m"]
    # Year-over-year GDP growth must be computed on the quarterly series itself;
    # on the monthly grid the in-between NaNs would break pct_change.
    quarterly_gdp = panel["real_gdp"].dropna()
    panel["real_gdp_growth_yoy"] = quarterly_gdp.pct_change(4).reindex(panel.index)

    return panel.dropna(how="all")


def availability_lags(specs: dict[str, FredSeries], panel_columns: list[str]) -> dict[str, int]:
    """Publication lag in months for every panel column that may be used as a feature."""
    lags: dict[str, int] = {}
    for column in panel_columns:
        sources = DERIVED_FROM.get(column, (_source_column(column),))
        source_lags = [specs[source].lag_months for source in sources]
        if any(lag is None for lag in source_lags):
            continue  # e.g. NBER recessions: never usable as a feature
        lags[column] = max(lag for lag in source_lags if lag is not None)
    return lags


def lag_to_availability(
    panel: pd.DataFrame,
    lags: dict[str, int],
    carry_forward: dict[str, int] | None = None,
) -> pd.DataFrame:
    """Re-index each column by the month its value became publicly known.

    The value for reference month *m* with lag *L* appears at month *m + L*.
    Columns without a lag are dropped, so a series flagged as never-a-feature
    cannot leak in by accident.
    """
    expected = pd.date_range(panel.index[0], panel.index[-1], freq="ME")
    if not panel.index.equals(expected):
        # shift() counts rows, so a missing month would shift by the wrong amount.
        raise ValueError("lag_to_availability needs a contiguous month-end index")

    carry_forward = carry_forward or {}
    shifted = {}
    for column, lag in lags.items():
        values = panel[column].shift(lag)
        limit = carry_forward.get(column, 0)
        shifted[column] = values.ffill(limit=limit) if limit else values
    return pd.DataFrame(shifted, index=panel.index)


def quarterly_carry(specs: dict[str, FredSeries], lags: dict[str, int]) -> dict[str, int]:
    quarterly_sources = {column for column, spec in specs.items() if spec.frequency == "Q"}
    carry = {}
    for column in lags:
        sources = DERIVED_FROM.get(column, (_source_column(column),))
        if any(source in quarterly_sources for source in sources):
            carry[column] = QUARTERLY_CARRY_MONTHS
    return carry


def _source_column(panel_column: str) -> str:
    for daily_column, monthly_column in MONTHLY_MEANS_OF_DAILY.items():
        if panel_column == monthly_column:
            return daily_column
    return panel_column
