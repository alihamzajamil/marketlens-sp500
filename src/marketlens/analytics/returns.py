"""Return calculations on index levels.

Everything here takes a level series (price index, total-return index, real
total-return index) rather than returns. Levels make the start and end of a
period explicit, which is where most return-calculation mistakes happen.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

DAYS_PER_YEAR = 365.25
PERIODS_PER_YEAR = {"D": 252, "M": 12, "Y": 1}


def years_between(start: pd.Timestamp, end: pd.Timestamp) -> float:
    """Calendar time in years. CAGR uses this, never a count of observations,
    because trading-day counts per year have changed over the century."""
    return (end - start).days / DAYS_PER_YEAR


def cagr(levels: pd.Series) -> float:
    """Compound annual growth rate from the first to the last valid level."""
    observed = levels.dropna()
    if len(observed) < 2:
        raise ValueError("CAGR needs at least two observations")
    dates = pd.DatetimeIndex(observed.index)
    years = years_between(dates[0], dates[-1])
    if years <= 0:
        raise ValueError("CAGR needs a positive time span")
    return float((observed.iloc[-1] / observed.iloc[0]) ** (1.0 / years) - 1.0)


def total_growth(levels: pd.Series) -> float:
    """Growth multiple over the whole series, e.g. 2.0 for a doubling."""
    observed = levels.dropna()
    return float(observed.iloc[-1] / observed.iloc[0])


def growth_of(amount: float, levels: pd.Series) -> pd.Series:
    """Value over time of ``amount`` invested at the first level (no costs or taxes)."""
    observed = levels.dropna()
    return amount * observed / observed.iloc[0]


def period_returns(levels: pd.Series, frequency: str) -> pd.Series:
    """Returns between the last levels of consecutive periods ("ME" or "YE").

    The first period has no prior period end and is omitted, so a daily series
    starting on 1927-12-30 yields annual returns from 1928. The final period
    may be incomplete; use ``complete_years`` to drop it from annual figures.
    """
    period_end = levels.dropna().resample(frequency).last().dropna()
    return period_end.pct_change().iloc[1:]


def complete_years(annual: pd.Series, last_observation: pd.Timestamp) -> pd.Series:
    """Drop the final calendar year if the data stops before its last business day."""
    last_year_end = pd.offsets.BYearEnd().rollforward(pd.Timestamp(annual.index[-1]))
    if last_observation < last_year_end:
        return annual.iloc[:-1]
    return annual


def log_returns(levels: pd.Series) -> pd.Series:
    observed = levels.dropna()
    return pd.Series(np.log(observed.to_numpy()), index=observed.index).diff().iloc[1:]
