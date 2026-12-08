"""Strategies as functions from market data to target equity weights.

Each returns a Series on trading days: the weight wanted from the next close,
decided with data up to and including that day's close, or NaN for "no
instruction". The engine adds the one-day execution lag, so nothing here
should shift signals forward.

Signals use the price index (what a chart shows), and returns use the
total-return index, which is how the rules are usually stated and traded.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

TRADING_DAYS = 252


def month_end_days(days: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """The last trading day of each calendar month in ``days``."""
    month = days.to_period("M")
    last = pd.Series(days, index=days).groupby(month).max()
    return pd.DatetimeIndex(last.to_numpy())


def buy_and_hold(days: pd.DatetimeIndex) -> pd.Series:
    """Fully invested from the first close."""
    targets = pd.Series(np.nan, index=days)
    targets.iloc[0] = 1.0
    return targets


def moving_average_daily(close: pd.Series, window: int) -> pd.Series:
    """In the market while the close is above its ``window``-day average, checked daily."""
    average = close.rolling(window).mean()
    return (close > average).astype(float).where(average.notna())


def moving_average_monthly(close: pd.Series, months: int) -> pd.Series:
    """In the market while the month-end close is above its ``months``-month average.

    Checked only on the last trading day of each month (the "10-month rule").
    """
    ends = month_end_days(pd.DatetimeIndex(close.index))
    month_close = close.loc[ends]
    average = month_close.rolling(months).mean()
    signal = (month_close > average).astype(float).where(average.notna())
    return signal.reindex(close.index)


def momentum(tr_index: pd.Series, cash_index: pd.Series, months: int) -> pd.Series:
    """In the market when the past ``months`` months' total return beat T-bills.

    Absolute (time-series) momentum, checked at month-ends. ``cash_index`` is
    the cumulative T-bill return on the same trading days.
    """
    ends = month_end_days(pd.DatetimeIndex(tr_index.index))
    stocks = tr_index.loc[ends].pct_change(months)
    bills = cash_index.loc[ends].pct_change(months)
    signal = (stocks > bills).astype(float).where(stocks.notna() & bills.notna())
    return signal.reindex(tr_index.index)


def volatility_target(
    daily_returns: pd.Series, target: float, lookback_days: int = 63
) -> pd.Series:
    """Equity weight target / recent volatility, capped at 1, reset at month-ends.

    Recent volatility is the standard deviation of the last ``lookback_days``
    daily returns (about three months), annualised.
    """
    realised = daily_returns.rolling(lookback_days).std() * np.sqrt(TRADING_DAYS)
    weight = (target / realised).clip(upper=1.0)
    ends = month_end_days(pd.DatetimeIndex(daily_returns.index))
    return weight.loc[ends].reindex(daily_returns.index)


def from_monthly_signal(signal: pd.Series, days: pd.DatetimeIndex) -> pd.Series:
    """Place a month-end-dated signal on the last trading day of its month.

    Used for the M6 forecasts, which are dated by calendar month-end and known
    at that month's last close.
    """
    ends = month_end_days(days)
    by_month = pd.Series(ends, index=ends.to_period("M"))
    periods = pd.DatetimeIndex(signal.index).to_period("M")
    placed = pd.Series(signal.to_numpy(), index=by_month.reindex(periods).to_numpy())
    placed = placed[placed.index.notna()]
    return placed.reindex(days)
