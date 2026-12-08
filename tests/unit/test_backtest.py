"""M7 backtester: hand-checked accounting, timing, accumulation and leakage tests."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as hs

from marketlens.backtest import accumulation, metrics, strategies
from marketlens.backtest.engine import daily_cash_returns, run


def days(n: int, start: str = "2020-01-01") -> pd.DatetimeIndex:
    return pd.bdate_range(start, periods=n)


def test_trade_happens_at_the_close_after_the_signal() -> None:
    index = days(4)
    equity = pd.Series([0.0, 0.10, 0.10, -0.05], index=index)
    cash = pd.Series([0.0, 0.01, 0.01, 0.01], index=index)
    targets = pd.Series([1.0, np.nan, np.nan, np.nan], index=index)
    result = run(equity, cash, targets, cost_bps=0.0)
    # Signal at the first close, trade at the second close: day 1 earns cash.
    expected = [1.0, 1.01, 1.01 * 1.10, 1.01 * 1.10 * 0.95]
    assert result.wealth.to_numpy() == pytest.approx(expected)
    assert result.weight.tolist() == [0.0, 0.0, 1.0, 1.0]
    assert result.trades == 1


def test_costs_are_charged_on_the_value_traded() -> None:
    index = days(4)
    equity = pd.Series([0.0, 0.0, 0.0, 0.0], index=index)
    cash = pd.Series(0.0, index=index)
    targets = pd.Series([1.0, 0.5, np.nan, np.nan], index=index)
    result = run(equity, cash, targets, cost_bps=10.0)
    # Buy all (100% traded) at close 1, sell half at close 2: 10 bps of each.
    assert result.wealth.iloc[1] == pytest.approx(1 - 0.001)
    assert result.wealth.iloc[2] == pytest.approx((1 - 0.001) * (1 - 0.0005))
    assert result.turnover.sum() == pytest.approx(1.5)


def test_weights_drift_between_trades() -> None:
    index = days(4)
    equity = pd.Series([0.0, 0.0, 1.0, 0.0], index=index)  # stocks double on day 2
    cash = pd.Series(0.0, index=index)
    targets = pd.Series([0.5, np.nan, np.nan, np.nan], index=index)
    result = run(equity, cash, targets, cost_bps=0.0)
    assert result.weight.iloc[2] == pytest.approx(0.5)
    assert result.weight.iloc[3] == pytest.approx(1.0 / 1.5)  # not reset to 0.5
    assert result.wealth.iloc[-1] == pytest.approx(1.5)


@settings(max_examples=50, deadline=None)
@given(hs.lists(hs.floats(-0.2, 0.2), min_size=3, max_size=60))
def test_zero_cost_buy_and_hold_reproduces_the_index(returns: list[float]) -> None:
    index = days(len(returns) + 1)
    equity = pd.Series([0.0, *returns], index=index)
    cash = pd.Series(0.0, index=index)
    result = run(equity, cash, strategies.buy_and_hold(index), cost_bps=0.0)
    level = (1 + equity).cumprod()
    # Invested from the second close onward.
    expected = level / level.iloc[1]
    assert result.wealth.iloc[1:].to_numpy() == pytest.approx(expected.iloc[1:].to_numpy())


def test_daily_cash_compounds_to_the_monthly_rate() -> None:
    index = pd.bdate_range("2020-01-01", "2020-02-28")
    monthly = pd.Series([0.012, 0.006], index=pd.to_datetime(["2020-01-31", "2020-02-29"]))
    daily = daily_cash_returns(index, monthly)
    january = (1 + daily.loc["2020-01"]).prod() - 1
    assert january == pytest.approx(0.012)
    assert (1 + daily.loc["2020-02"]).prod() - 1 == pytest.approx(0.006)


def random_market(seed: int = 0) -> tuple[pd.Series, pd.Series]:
    rng = np.random.default_rng(seed)
    index = pd.bdate_range("2000-01-03", "2006-12-29")
    returns = pd.Series(rng.normal(0.0004, 0.012, len(index)), index=index)
    return returns, 100 * (1 + returns).cumprod()


CUTOFF = pd.Timestamp("2003-06-30")


@pytest.mark.parametrize(
    "build",
    [
        lambda r, p: strategies.moving_average_daily(p, 200),
        lambda r, p: strategies.moving_average_monthly(p, 10),
        lambda r, p: strategies.momentum(p, pd.Series(1.0001, index=r.index).cumprod(), 12),
        lambda r, p: strategies.volatility_target(r, 0.15),
    ],
    ids=["ma_daily", "ma_monthly", "momentum", "vol_target"],
)
def test_signals_do_not_change_when_later_prices_change(build) -> None:
    returns, prices = random_market()
    before = build(returns, prices)
    changed_returns = returns.copy()
    changed_returns[changed_returns.index > CUTOFF] *= -3
    changed_prices = 100 * (1 + changed_returns).cumprod()
    after = build(changed_returns, changed_prices)
    pd.testing.assert_series_equal(before.loc[:CUTOFF], after.loc[:CUTOFF])
    assert not before.loc[CUTOFF:].iloc[1:].equals(after.loc[CUTOFF:].iloc[1:])


def test_backtest_wealth_does_not_depend_on_later_data() -> None:
    returns, prices = random_market()
    cash = pd.Series(0.0001, index=returns.index)
    targets = strategies.moving_average_daily(prices, 50)
    before = run(returns, cash, targets).wealth
    changed_returns = returns.copy()
    changed_returns[changed_returns.index > CUTOFF] *= -3
    changed_targets = targets.copy()
    changed_targets[changed_targets.index > CUTOFF] = 1 - changed_targets
    after = run(changed_returns, cash, changed_targets).wealth
    pd.testing.assert_series_equal(before.loc[:CUTOFF], after.loc[:CUTOFF])


def test_monthly_signals_only_on_last_trading_days() -> None:
    _, prices = random_market()
    signal = strategies.moving_average_monthly(prices, 10).dropna()
    ends = strategies.month_end_days(pd.DatetimeIndex(prices.index))
    assert set(signal.index) <= set(ends)


def test_momentum_by_hand() -> None:
    index = strategies.month_end_days(pd.bdate_range("2020-01-01", "2020-04-30"))
    stocks = pd.Series([100.0, 103.0, 101.0, 99.0], index=index)
    bills = pd.Series([1.0, 1.0, 1.01, 1.02], index=index)
    signal = strategies.momentum(stocks, bills, 2)
    # March: stocks +1% vs bills +1% -> not above, out; April: -3.9% vs +2% -> out.
    assert signal.tolist()[2:] == [0.0, 0.0]
    stocks.iloc[2] = 102.0
    assert strategies.momentum(stocks, bills, 2).iloc[2] == 1.0


def test_volatility_target_is_capped_at_fully_invested() -> None:
    index = pd.bdate_range("2020-01-01", "2020-12-31")
    calm = pd.Series(np.tile([0.001, -0.001], len(index))[: len(index)], index=index)
    weights = strategies.volatility_target(calm, 0.15).dropna()
    assert (weights == 1.0).all()


def test_instalments_by_hand() -> None:
    months = pd.to_datetime(["2020-01-31", "2020-02-29", "2020-03-31"])
    stocks = pd.Series([0.10, -0.10, 0.20], index=months)
    cash = pd.Series([0.01, 0.01, 0.01], index=months)
    table = accumulation.lump_sum_vs_instalments(stocks, cash, instalments=2, horizon=2)
    first = table.iloc[0]
    assert first["lump_sum"] == pytest.approx(1.10 * 0.90)
    # Half bought at the start; half waits a month in bills, then buys.
    assert first["instalments"] == pytest.approx(0.5 * 1.10 * 0.90 + 0.5 * 1.01 * 0.90)


def test_buy_the_dip_measures_the_fall_from_the_start_or_from_the_record() -> None:
    index = pd.bdate_range("2020-01-01", periods=6)
    stocks = pd.Series([200.0, 100.0, 110.0, 95.0, 120.0, 130.0], index=index)
    cash = pd.Series(1.0, index=index)
    starts = pd.DatetimeIndex([index[1]])
    ends = pd.Series([index[5]], index=starts)
    since_start = accumulation.buy_the_dip(stocks, cash, starts, 0.10, ends)
    # From 110 (the high since the start) to 95 is -13.6%: buy at the next close, 120.
    assert since_start["dip_strategy"].iloc[0] == pytest.approx(130 / 120)
    record = accumulation.buy_the_dip(stocks, cash, starts, 0.10, ends, from_all_time_high=True)
    # Already 50% below the record of 200: buy at once, at the next close (110).
    assert record["dip_strategy"].iloc[0] == pytest.approx(130 / 110)
    assert since_start["lump_sum"].iloc[0] == pytest.approx(1.30)


def test_sharpe_difference_of_a_strategy_with_itself_is_zero() -> None:
    rng = np.random.default_rng(1)
    months = pd.date_range("1990-01-31", periods=240, freq="ME")
    returns = pd.Series(rng.normal(0.008, 0.04, 240), index=months)
    rf = pd.Series(0.002, index=months)
    result = metrics.sharpe_difference(returns, returns, rf, n_boot=200)
    assert result["sharpe_difference"] == pytest.approx(0.0)
    assert result["difference_low"] == pytest.approx(0.0)


def test_deflated_sharpe_falls_as_more_variants_are_tried() -> None:
    rng = np.random.default_rng(2)
    best = pd.Series(rng.normal(0.01, 0.04, 600))
    few = metrics.deflated_sharpe(best, pd.Series(rng.normal(0.15, 0.05, 3)))
    many = metrics.deflated_sharpe(best, pd.Series(rng.normal(0.15, 0.05, 300)))
    assert many["hurdle_annual"] > few["hurdle_annual"]
    assert many["deflated_sharpe"] < few["deflated_sharpe"]
    higher_bar = metrics.deflated_sharpe(best, pd.Series(rng.normal(0.15, 0.05, 3)), 0.2)
    assert higher_bar["deflated_sharpe"] < few["deflated_sharpe"]


def test_month_end_wealth_starts_at_one() -> None:
    index = pd.bdate_range("2020-01-31", "2020-03-31")
    wealth = pd.Series(np.linspace(1.0, 1.2, len(index)), index=index)
    levels = metrics.month_end_wealth(wealth)
    assert list(levels.index) == list(pd.to_datetime(["2020-01-31", "2020-02-29", "2020-03-31"]))
    assert levels.iloc[0] == 1.0
