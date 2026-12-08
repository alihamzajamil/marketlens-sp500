"""Daily backtest of a strategy that holds stocks and T-bills, nothing else.

Timing, which is where most backtests go wrong:

* A strategy produces a *target* equity weight at the close of day *t*,
  using data up to and including that close.
* The trade happens at the close of day *t + 1*. Reacting at the same close
  as the signal would assume the closing price is known before the close.
* Between trades the portfolio drifts with the market; it is not silently
  rebalanced every day.

A target of NaN means "no instruction", so the position is left alone. A
strategy that only decides at month-ends emits NaN on every other day.

Costs are charged on the value traded at each rebalance: ``cost_bps`` basis
points of |change in equity weight| x portfolio value. There is no leverage
(weights are clipped to 0-1), no shorting and no tax.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class Backtest:
    wealth: pd.Series  # portfolio value at each close, after costs; 1.0 at the start
    weight: pd.Series  # equity weight held over each day's return
    turnover: pd.Series  # |change in equity weight| traded at each close
    cost_bps: float

    @property
    def trades(self) -> int:
        return int((self.turnover > 1e-12).sum())


def daily_cash_returns(trading_days: pd.DatetimeIndex, monthly_rate: pd.Series) -> pd.Series:
    """T-bill return for each trading day, spreading each month's rate evenly.

    ``monthly_rate`` is the month's return as a decimal, indexed by month-end
    (``analytics.risk.monthly_risk_free``), which is already set by the
    previous month's yield.
    """
    month = pd.Series(trading_days.to_period("M"), index=trading_days)
    days_in_month = month.map(month.value_counts())
    rate_index = pd.PeriodIndex(pd.DatetimeIndex(monthly_rate.index), freq="M")
    rate = pd.Series(monthly_rate.to_numpy(), index=rate_index)
    month_rate = month.map(rate)
    return ((1 + month_rate) ** (1 / days_in_month) - 1).rename("cash_return")


def run(
    equity_returns: pd.Series,
    cash_returns: pd.Series,
    targets: pd.Series,
    cost_bps: float = 5.0,
) -> Backtest:
    """Simulate the strategy over the index of ``equity_returns``.

    The first day is the starting close: wealth is 1.0, all in cash, and the
    first instruction can be acted on at the next close. Returns, cash and
    targets must share the trading-day index (targets may be sparse).
    """
    days = pd.DatetimeIndex(equity_returns.index)
    equity = equity_returns.to_numpy(dtype=float)
    cash = cash_returns.reindex(days).to_numpy(dtype=float)
    target = targets.reindex(days).clip(0.0, 1.0).to_numpy(dtype=float)
    if np.isnan(equity[1:]).any() or np.isnan(cash[1:]).any():
        raise ValueError("equity and cash returns must be complete after the first day")

    cost = cost_bps / 10_000
    n = len(days)
    wealth = np.empty(n)
    held = np.zeros(n)
    traded = np.zeros(n)
    value, weight, pending = 1.0, 0.0, np.nan
    for i in range(n):
        if i > 0:
            held[i] = weight
            growth = 1 + weight * equity[i] + (1 - weight) * cash[i]
            weight = weight * (1 + equity[i]) / growth
            value *= growth
        if not np.isnan(pending):
            change = abs(pending - weight)
            value *= 1 - cost * change
            traded[i] = change
            weight = pending
        wealth[i] = value
        pending = target[i]
    return Backtest(
        wealth=pd.Series(wealth, index=days, name="wealth"),
        weight=pd.Series(held, index=days, name="weight"),
        turnover=pd.Series(traded, index=days, name="turnover"),
        cost_bps=cost_bps,
    )
