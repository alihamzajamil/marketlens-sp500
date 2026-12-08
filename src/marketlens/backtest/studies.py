"""Milestone 7: do simple trading rules beat buying and holding the S&P 500?

The rules, and the full grid of their settings, run on identical dates from
the close of 31 January 1934 (the T-bill series starts that month) to the
last complete month. The "headline" setting of each rule is the conventional
one, fixed before any results were seen: the 200-day and 10-month moving
averages, 12-month momentum and a 15% volatility target. Every other cell of
the grid is reported too.

The two rules built on the M6 forecasts can only start once those forecasts
exist (January 1975), so they are compared with buy-and-hold over that
shorter window.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import partial

import numpy as np
import pandas as pd

from marketlens.analytics.risk import monthly_risk_free
from marketlens.analytics.seasonality import adjust
from marketlens.backtest import accumulation, metrics, strategies
from marketlens.backtest.engine import Backtest, daily_cash_returns, run
from marketlens.data import ProcessedData

START = pd.Timestamp("1934-01-31")
FORECAST_START = pd.Timestamp("1974-12-31")
COSTS_BPS = [0.0, 5.0, 10.0, 25.0]
BASE_COST_BPS = 5.0
BUY_AND_HOLD = "buy and hold"


@dataclass(frozen=True)
class Market:
    """Daily inputs on trading days, cut at the last complete month."""

    stock_returns: pd.Series  # daily total return
    cash_returns: pd.Series  # daily T-bill return
    close: pd.Series  # price index, for signals
    tr_index: pd.Series
    cash_index: pd.Series
    monthly_stock: pd.Series  # monthly total return, month-end index
    monthly_risk_free: pd.Series
    cpi: pd.Series

    @property
    def days(self) -> pd.DatetimeIndex:
        return pd.DatetimeIndex(self.stock_returns.index)


def market(data: ProcessedData) -> Market:
    last_month = data.monthly.index.max()
    daily = data.daily.loc[:last_month]
    days = pd.DatetimeIndex(daily.index)
    risk_free = monthly_risk_free(data.macro["tbill_3m"]).dropna()
    cash = daily_cash_returns(days, risk_free)
    cash_index = (1 + cash.fillna(0.0)).cumprod()
    monthly = data.monthly.loc["1928-01-31":last_month]
    return Market(
        stock_returns=daily["tr_return"],
        cash_returns=cash,
        close=daily["close"],
        tr_index=daily["tr_index"],
        cash_index=cash_index,
        monthly_stock=monthly["total_return"],
        monthly_risk_free=risk_free,
        cpi=data.monthly["cpi"],
    )


@dataclass(frozen=True)
class Variant:
    family: str
    setting: str
    targets: Callable[[Market], pd.Series]
    headline: bool = False

    @property
    def name(self) -> str:
        return f"{self.family}, {self.setting}"


def _moving_average_daily(mkt: Market, window: int) -> pd.Series:
    return strategies.moving_average_daily(mkt.close, window)


def _moving_average_monthly(mkt: Market, months: int) -> pd.Series:
    return strategies.moving_average_monthly(mkt.close, months)


def _momentum(mkt: Market, months: int) -> pd.Series:
    return strategies.momentum(mkt.tr_index, mkt.cash_index, months)


def _volatility_target(mkt: Market, target: float) -> pd.Series:
    return strategies.volatility_target(mkt.stock_returns, target)


def rule_variants() -> list[Variant]:
    """The full grid; ``headline`` marks the conventional setting of each rule."""
    return [
        *(
            Variant(
                "moving average (daily)",
                f"{window} days",
                partial(_moving_average_daily, window=window),
                headline=window == 200,
            )
            for window in (50, 100, 150, 200)
        ),
        *(
            Variant(
                "moving average (monthly)",
                f"{months} months",
                partial(_moving_average_monthly, months=months),
                headline=months == 10,
            )
            for months in (6, 8, 10, 12)
        ),
        *(
            Variant(
                "momentum",
                f"{months} months",
                partial(_momentum, months=months),
                headline=months == 12,
            )
            for months in (3, 6, 9, 12)
        ),
        *(
            Variant(
                "volatility target",
                f"{target:.0%}",
                partial(_volatility_target, target=target),
                headline=target == 0.15,
            )
            for target in (0.10, 0.15, 0.20)
        ),
    ]


def start_day(days: pd.DatetimeIndex, month_end: pd.Timestamp) -> pd.Timestamp:
    """The last trading day on or before ``month_end``."""
    return days[days <= month_end].max()


def backtest(mkt: Market, targets: pd.Series, start: pd.Timestamp, cost_bps: float) -> Backtest:
    first = start_day(mkt.days, start)
    return run(
        mkt.stock_returns.loc[first:],
        mkt.cash_returns.loc[first:],
        targets.loc[first:],
        cost_bps,
    )


def buy_and_hold_targets(mkt: Market, start: pd.Timestamp) -> pd.Series:
    first = start_day(mkt.days, start)
    return strategies.buy_and_hold(mkt.days[mkt.days >= first])


@dataclass
class GridResult:
    summary: pd.DataFrame  # one row per strategy and cost
    monthly: dict[str, pd.Series]  # month-end wealth at the base cost, by strategy
    weights: dict[str, pd.Series]  # daily equity weight at the base cost


def grid(mkt: Market) -> GridResult:
    """Every rule variant and buy-and-hold, at every cost level."""
    candidates: dict[str, pd.Series] = {BUY_AND_HOLD: buy_and_hold_targets(mkt, START)}
    for variant in rule_variants():
        candidates[variant.name] = variant.targets(mkt)
    headline = {v.name for v in rule_variants() if v.headline}
    families = {v.name: v.family for v in rule_variants()}

    rows, monthly, weights = [], {}, {}
    for name, targets in candidates.items():
        for cost in COSTS_BPS:
            result = backtest(mkt, targets, START, cost)
            rows.append(
                {
                    "strategy": name,
                    "family": families.get(name, BUY_AND_HOLD),
                    "headline": name in headline or name == BUY_AND_HOLD,
                    "cost_bps": cost,
                    **metrics.summary(result, mkt.monthly_risk_free, mkt.cpi),
                }
            )
            if cost == BASE_COST_BPS:
                monthly[name] = metrics.month_end_wealth(result.wealth)
                weights[name] = result.weight
    return GridResult(summary=pd.DataFrame(rows), monthly=monthly, weights=weights)


def against_buy_and_hold(monthly: dict[str, pd.Series], risk_free: pd.Series) -> pd.DataFrame:
    """Each strategy's Sharpe ratio minus buy-and-hold's, at the base cost.

    BH adjustment across every rule variant, since all of them were tried.
    """
    benchmark = monthly[BUY_AND_HOLD].pct_change().dropna()
    rows = []
    for name, levels in monthly.items():
        if name == BUY_AND_HOLD:
            continue
        returns = levels.pct_change().dropna()
        rows.append(
            {
                "strategy": name,
                **metrics.sharpe_difference(returns, benchmark, risk_free),
                "return_difference": float((returns - benchmark).mean() * 12),
            }
        )
    table = pd.DataFrame(rows).set_index("strategy")
    table["difference_p_adjusted"] = adjust(table["difference_p"])
    return table


def deflated_best(monthly: dict[str, pd.Series], risk_free: pd.Series) -> pd.DataFrame:
    """Deflated Sharpe ratio of the best rule against buy-and-hold's Sharpe ratio.

    "Best" is the variant with the highest Sharpe ratio, picked after the
    fact from all of them, which is exactly the selection the deflation
    corrects for.
    """
    excess = {
        name: (levels.pct_change() - risk_free.reindex(levels.index)).dropna()
        for name, levels in monthly.items()
    }
    ratios = pd.Series({name: r.mean() / r.std() for name, r in excess.items()})
    rules = ratios.drop(BUY_AND_HOLD)
    best = str(rules.idxmax())
    result = metrics.deflated_sharpe(excess[best], rules, float(ratios[BUY_AND_HOLD]))
    return pd.DataFrame(
        [
            {
                "best_variant": best,
                "variants_tried": len(rules),
                "buy_and_hold_sharpe": float(ratios[BUY_AND_HOLD] * np.sqrt(12)),
                **result,
            }
        ]
    )


def by_decade(monthly: dict[str, pd.Series], names: list[str]) -> pd.DataFrame:
    """Compound annual return of each strategy within each calendar decade."""
    table = {}
    for name in names:
        returns = monthly[name].pct_change().dropna()
        decade = (pd.DatetimeIndex(returns.index).year // 10) * 10
        grouped = (1 + returns).groupby(decade)
        table[name] = grouped.prod() ** (12 / grouped.size()) - 1
    frame = pd.DataFrame(table)
    frame.index = [f"{d}s" for d in frame.index]
    return frame.rename_axis("decade")


def by_state(
    monthly: dict[str, pd.Series],
    weights: dict[str, pd.Series],
    names: list[str],
    labels: pd.Series,
    order: list[str],
) -> pd.DataFrame:
    """Annualised mean monthly return and time in the market for each state.

    ``labels`` maps month-ends to a state (an economic regime, or recession
    and expansion). Means are 12 x the average monthly return, so they can
    be compared across states of different length.
    """
    rows = []
    for name in names:
        returns = monthly[name].pct_change().dropna()
        exposure = (
            weights[name].groupby(pd.DatetimeIndex(weights[name].index).to_period("M")).mean()
        )
        exposure.index = pd.PeriodIndex(exposure.index).to_timestamp("M")
        frame = pd.DataFrame(
            {"r": returns, "w": exposure.reindex(returns.index), "state": labels}
        ).dropna()
        for state in order:
            part = frame[frame["state"] == state]
            rows.append(
                {
                    "strategy": name,
                    "state": state,
                    "months": len(part),
                    "annual_mean": float(part["r"].mean() * 12),
                    "annual_volatility": float(part["r"].std() * np.sqrt(12)),
                    "time_in_market": float(part["w"].mean()),
                }
            )
    return pd.DataFrame(rows)


def forecast_rules(
    mkt: Market, up: pd.DataFrame, drawdown: pd.DataFrame
) -> tuple[pd.DataFrame, dict[str, pd.Series], pd.DataFrame]:
    """Rules driven by the M6 out-of-sample forecasts, from January 1975.

    * "up model": in the market when the forecast chance of beating T-bills
      next month is above 50%.
    * "drawdown model": out of the market when the forecast chance of a 10%
      fall within a year is above the training base rate (the M6 flag).

    Both are compared with buy-and-hold and the headline rules over the same
    months.
    """
    days = mkt.days
    up_signal = (up["logistic"] > 0.5).astype(float).where(up["logistic"].notna())
    flag = drawdown["logistic"] > drawdown["threshold"]
    dd_signal = (~flag).astype(float).where(drawdown["logistic"].notna())
    candidates = {
        BUY_AND_HOLD: buy_and_hold_targets(mkt, FORECAST_START),
        "up model (logistic)": strategies.from_monthly_signal(up_signal, days),
        "drawdown model (logistic)": strategies.from_monthly_signal(dd_signal, days),
    }
    for variant in rule_variants():
        if variant.headline:
            candidates[variant.name] = variant.targets(mkt)
    rows, monthly = [], {}
    for name, targets in candidates.items():
        result = backtest(mkt, targets, FORECAST_START, BASE_COST_BPS)
        rows.append({"strategy": name, **metrics.summary(result, mkt.monthly_risk_free, mkt.cpi)})
        monthly[name] = metrics.month_end_wealth(result.wealth)
    comparison = against_buy_and_hold(monthly, mkt.monthly_risk_free)
    return pd.DataFrame(rows).set_index("strategy"), monthly, comparison


INSTALMENTS = [6, 12, 24]
HORIZON_MONTHS = [12, 60, 120, 240]
DIP_THRESHOLDS = [0.05, 0.10, 0.15, 0.20, 0.30]
DIP_HORIZON_MONTHS = [36, 120]


def instalment_study(mkt: Market) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Lump sum against monthly instalments, from every start month since January 1934.

    Returns the summary table and every start's result for the 12-month plan
    held 10 years.
    """
    stocks = mkt.monthly_stock.loc["1934-02-28":]
    cash = mkt.monthly_risk_free.reindex(stocks.index)
    rows, detail = [], pd.DataFrame()
    for n in INSTALMENTS:
        for horizon in HORIZON_MONTHS:
            if horizon < n:
                continue
            table = accumulation.lump_sum_vs_instalments(stocks, cash, n, horizon)
            rows.append(
                {
                    "instalments": n,
                    "horizon_months": horizon,
                    **accumulation.comparison_summary(table, "instalments"),
                }
            )
            if n == 12 and horizon == 120:
                detail = table
    return pd.DataFrame(rows), detail


def dip_study(mkt: Market) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Waiting for a dip against investing at once, from every month-end since January 1934.

    The fall is measured from the highest close since the investor started
    waiting (main version) and from the all-time high (check). Returns the
    summary table and every start's result for a 10% fall since the start
    and a 10-year horizon.
    """
    first = start_day(mkt.days, START)
    days = mkt.days[mkt.days >= first]
    stock_level = mkt.tr_index.loc[first:]
    # The all-time high includes the years before the start of the study.
    history = mkt.tr_index.loc[:first]
    stock_level = pd.concat([history.iloc[:-1], stock_level])
    cash_level = mkt.cash_index.reindex(stock_level.index).ffill().fillna(1.0)
    ends = strategies.month_end_days(days)
    rows, detail = [], pd.DataFrame()
    for reference, from_high in (("since start", False), ("all-time high", True)):
        for horizon in DIP_HORIZON_MONTHS:
            valid = ends[: len(ends) - horizon]
            horizon_end = pd.Series(ends[horizon:], index=valid)
            for threshold in DIP_THRESHOLDS:
                table = accumulation.buy_the_dip(
                    stock_level, cash_level, valid, threshold, horizon_end, from_high
                )
                rows.append(
                    {
                        "fall_measured_from": reference,
                        "dip": threshold,
                        "horizon_months": horizon,
                        **accumulation.comparison_summary(table, "dip_strategy"),
                        "share_never_bought": float(1 - table["bought"].mean()),
                        "median_days_waited": float(table["days_waited"].median()),
                    }
                )
                if not from_high and threshold == 0.10 and horizon == 120:
                    detail = table
    return pd.DataFrame(rows), detail
