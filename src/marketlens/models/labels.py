"""What each M6 model tries to predict, stored at the decision date *t*.

A label describes what happened *after* *t*, so it is unknown at *t*. The
walk-forward harness relies on ``horizon``: a label dated *t* is complete
only at *t + horizon* months, and training never uses it before then.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from marketlens.analytics.risk import monthly_risk_free
from marketlens.analytics.seasonality import realized_volatility

DRAWDOWN_THRESHOLD = 0.10
DRAWDOWN_MONTHS = 12


def next_month_excess(total_return: pd.Series, tbill_yield_pct: pd.Series) -> pd.Series:
    """Next month's total return over the T-bill, stored at the month before.

    The T-bill return for month *t + 1* is set by the yield at *t*, so the
    hurdle is known at the decision date even though the outcome is not.
    """
    risk_free = monthly_risk_free(tbill_yield_pct).reindex(total_return.index)
    excess = (1 + total_return) / (1 + risk_free) - 1
    return excess.shift(-1).rename("excess_next_month")


def drawdown_ahead(
    daily_level: pd.Series, month_ends: pd.DatetimeIndex, months: int = DRAWDOWN_MONTHS
) -> pd.Series:
    """Worst daily close over the next ``months`` months, relative to the close at *t*.

    Measured on daily closes, so a fall that recovers before month-end still
    counts. Missing where the window runs past the last complete month.
    """
    level = daily_level.dropna()
    dates = pd.DatetimeIndex(level.index)
    values = level.to_numpy()
    last_complete = month_ends.max()
    worst = np.full(len(month_ends), np.nan)
    for i, end in enumerate(month_ends):
        horizon_end = end + pd.offsets.MonthEnd(months)
        if horizon_end > last_complete:
            continue
        start = dates.searchsorted(end, side="right")
        stop = dates.searchsorted(horizon_end, side="right")
        if start == 0 or stop <= start:
            continue
        worst[i] = values[start:stop].min() / values[start - 1] - 1
    return pd.Series(worst, index=month_ends, name=f"worst_{months}m")


def next_month_log_volatility(daily_returns: pd.Series) -> pd.Series:
    """Log of next month's realised volatility (annualised), stored at the month before."""
    volatility = realized_volatility(daily_returns)
    # Shift by calendar month, not by row, in case a month is missing.
    months = pd.date_range(volatility.index.min(), volatility.index.max(), freq="ME")
    return np.log(volatility.reindex(months)).shift(-1).rename("log_volatility_next")


def build_labels(daily: pd.DataFrame, monthly: pd.DataFrame, macro: pd.DataFrame) -> pd.DataFrame:
    """All targets on the month-ends from January 1928.

    * ``up``: 1 if next month's total return beat the T-bill (from 1934,
      when the T-bill series starts).
    * ``drawdown``: 1 if the market closed at least 10% below its level at
      *t* at some point in the next 12 months.
    * ``log_volatility_next``: next month's realised volatility, logged.
    """
    month_ends = pd.DatetimeIndex(monthly.index[monthly.index >= "1928-01-31"])
    excess = next_month_excess(monthly["total_return"], macro["tbill_3m"]).reindex(month_ends)
    worst = drawdown_ahead(daily["tr_index"], month_ends)
    volatility = next_month_log_volatility(daily["price_return"]).reindex(month_ends)
    return pd.DataFrame(
        {
            "excess_next_month": excess,
            "up": (excess > 0).astype(float).where(excess.notna()),
            "worst_12m": worst,
            "drawdown": (worst <= -DRAWDOWN_THRESHOLD).astype(float).where(worst.notna()),
            "log_volatility_next": volatility,
        }
    )
