"""Forecasts that need no model, which every M6 model has to beat.

* For probabilities: the historical base rate, using only labels already
  complete at the decision date.
* For volatility: last month's realised volatility, an exponentially weighted
  average of squared daily returns (RiskMetrics, lambda 0.94), and a
  GARCH(1,1) refitted once a year on daily returns.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from arch import arch_model

from marketlens.models.walkforward import months_before

TRADING_DAYS = 252
DAYS_PER_MONTH = 21


def expanding_base_rate(labels: pd.Series, horizon: int, min_periods: int = 60) -> pd.Series:
    """Share of positive labels among those complete at each date.

    A label dated *s* is known at *s + horizon*, so the rate at *t* averages
    labels dated up to *t - horizon*.
    """
    months = pd.date_range(labels.index.min(), labels.index.max(), freq="ME")
    known = labels.reindex(months).shift(horizon)
    return known.expanding(min_periods=min_periods).mean().rename("base_rate")


def ewma_volatility(daily_returns: pd.Series, decay: float = 0.94) -> pd.Series:
    """Annualised EWMA volatility at the last trading day of each month."""
    squared = daily_returns.dropna() ** 2
    variance = squared.ewm(alpha=1 - decay, adjust=False).mean()
    last = variance.groupby(pd.DatetimeIndex(variance.index).to_period("M")).last()
    last.index = pd.PeriodIndex(last.index).to_timestamp("M")
    return np.sqrt(last * TRADING_DAYS).rename("ewma")


def garch_volatility(
    daily_returns: pd.Series,
    month_ends: pd.DatetimeIndex,
    first_refit: pd.Timestamp,
    refit_every: int = 12,
) -> pd.Series:
    """Next-month volatility forecast from a GARCH(1,1), refitted every ``refit_every`` months.

    Each fit uses daily returns up to the last trading day before its block
    starts; within the block the fitted parameters are fixed and the variance
    recursion is updated with each new day, as it would be in practice. The
    forecast is the average of the next 21 daily variance forecasts,
    annualised.
    """
    returns = 100 * daily_returns.dropna()
    days = pd.DatetimeIndex(returns.index)
    month_ends = pd.DatetimeIndex(month_ends[month_ends >= first_refit])
    forecasts = []
    block_start = first_refit
    while block_start <= month_ends.max():
        block_end = months_before(block_start, -(refit_every - 1))
        in_block = month_ends[(month_ends >= block_start) & (month_ends <= block_end)]
        if len(in_block):
            training_end = months_before(block_start, 1)
            # Daily data up to the block's last month-end; parameters from data before it.
            sample = returns[days <= in_block.max()]
            model = arch_model(sample, mean="constant", vol="garch", p=1, q=1, rescale=False)
            last_obs = int(pd.DatetimeIndex(sample.index).searchsorted(training_end, "right"))
            fit = model.fit(last_obs=last_obs, disp="off")
            origins = [_last_day_on_or_before(sample.index, end) for end in in_block]
            forecast = fit.forecast(horizon=DAYS_PER_MONTH, start=min(origins), reindex=False)
            variance = forecast.variance.loc[origins].mean(axis=1).to_numpy()
            forecasts.append(pd.Series(np.sqrt(variance * TRADING_DAYS) / 100, index=in_block))
        block_start = months_before(block_start, -refit_every)
    return pd.concat(forecasts).rename("garch")


def _last_day_on_or_before(days: pd.Index, date: pd.Timestamp) -> pd.Timestamp:
    index = pd.DatetimeIndex(days)
    return index[int(index.searchsorted(date, side="right")) - 1]
