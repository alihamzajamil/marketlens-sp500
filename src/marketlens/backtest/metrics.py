"""Performance of a backtest, and how much of a difference is luck.

Statistics are computed from month-end wealth, so daily and monthly
strategies are measured the same way, and Sharpe ratios use the monthly
T-bill return as the risk-free rate.

Two tools address the fact that a strategy can look good by chance:

* ``sharpe_difference`` puts a block-bootstrap interval on the Sharpe ratio
  of a strategy minus that of buy-and-hold over the same months.
* ``deflated_sharpe`` (Bailey and Lopez de Prado, 2014) asks whether the best
  of N variants beats a benchmark Sharpe ratio by more than the best of N
  variants would by luck alone.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

from marketlens.analytics.returns import cagr
from marketlens.analytics.risk import max_drawdown
from marketlens.backtest.engine import Backtest

MONTHS = 12
EULER_GAMMA = 0.5772156649


def month_end_wealth(wealth: pd.Series) -> pd.Series:
    """Wealth at each month's last close, indexed by calendar month-end.

    Backtests start on a month's last trading day, so the first value is the
    starting wealth of 1.0.
    """
    last = wealth.groupby(pd.DatetimeIndex(wealth.index).to_period("M")).last()
    last.index = pd.PeriodIndex(last.index).to_timestamp("M")
    return last


def annualised_sharpe(returns: pd.Series, risk_free: pd.Series) -> float:
    excess = (returns - risk_free.reindex(returns.index)).dropna()
    return float(excess.mean() / excess.std() * np.sqrt(MONTHS))


def summary(backtest: Backtest, monthly_risk_free: pd.Series, cpi: pd.Series) -> dict[str, float]:
    """Headline statistics for one backtest.

    ``monthly_risk_free`` is the T-bill return per month (decimal) and
    ``cpi`` a monthly price index, both indexed by month-end. Real CAGR runs
    to the last month with a CPI value.
    """
    levels = month_end_wealth(backtest.wealth)
    returns = levels.pct_change().dropna()
    deflator = cpi.reindex(levels.index).dropna()
    real = (levels.reindex(deflator.index) / deflator).dropna()
    years = len(returns) / MONTHS
    drawdown = max_drawdown(levels)
    excess = returns - monthly_risk_free.reindex(returns.index)
    downside = np.sqrt((np.minimum(excess, 0) ** 2).mean()) * np.sqrt(MONTHS)
    return {
        "cagr": cagr(levels),
        "real_cagr": cagr(real),
        "volatility": float(returns.std() * np.sqrt(MONTHS)),
        "sharpe": annualised_sharpe(returns, monthly_risk_free),
        "sortino": float(excess.mean() * MONTHS / downside),
        "max_drawdown": drawdown.depth,
        "worst_12m": float((levels / levels.shift(12) - 1).min()),
        "time_in_market": float(backtest.weight.iloc[1:].mean()),
        "trades_per_year": backtest.trades / years,
        "turnover_per_year": float(backtest.turnover.sum() / years),
        "final_wealth": float(levels.iloc[-1]),
    }


def sharpe_difference(
    strategy: pd.Series,
    benchmark: pd.Series,
    risk_free: pd.Series,
    block: int = 12,
    n_boot: int = 2000,
    level: float = 0.90,
    seed: int = 20261208,
) -> dict[str, float]:
    """Sharpe(strategy) - Sharpe(benchmark) on the same months, with a bootstrap interval.

    Months are resampled in circular blocks, keeping the strategy, benchmark
    and T-bill returns of each month together. ``p`` is the two-sided
    bootstrap p-value of a zero difference (twice the smaller tail share).
    """
    frame = pd.concat(
        [strategy.rename("s"), benchmark.rename("b"), risk_free.rename("rf")],
        axis=1,
        join="inner",
    ).dropna()
    excess = frame[["s", "b"]].sub(frame["rf"], axis=0).to_numpy()

    def difference(rows: np.ndarray) -> float:
        sample = excess[rows]
        sharpe = sample.mean(axis=0) / sample.std(axis=0, ddof=1)
        return float((sharpe[0] - sharpe[1]) * np.sqrt(MONTHS))

    n = len(excess)
    rng = np.random.default_rng(seed)
    offsets = np.arange(block)
    n_blocks = -(-n // block)
    draws = np.empty(n_boot)
    for i in range(n_boot):
        starts = rng.integers(0, n, n_blocks)
        draws[i] = difference(((starts[:, None] + offsets) % n).ravel()[:n])
    tail = (1 - level) / 2
    low, high = np.quantile(draws, [tail, 1 - tail])
    p = 2 * min((draws <= 0).mean(), (draws >= 0).mean())
    return {
        "sharpe_difference": difference(np.arange(n)),
        "difference_low": float(low),
        "difference_high": float(high),
        "difference_p": float(min(p, 1.0)),
    }


def deflated_sharpe(
    best: pd.Series, trial_sharpes: pd.Series, benchmark_sharpe: float = 0.0
) -> dict[str, float]:
    """Probability that the best variant's true Sharpe ratio beats the benchmark after luck.

    ``best`` holds the chosen variant's per-period excess returns,
    ``trial_sharpes`` the per-period Sharpe ratios of every variant tried
    (the best included) and ``benchmark_sharpe`` the per-period Sharpe ratio
    it has to beat (buy-and-hold's, here). The hurdle SR0 is the benchmark
    plus the expected maximum of that many Sharpe ratios with no true edge,
    given the spread seen across trials. The result also allows for the
    skewness and fat tails of ``best``.
    """
    values = best.dropna().to_numpy()
    n_obs, n_trials = len(values), len(trial_sharpes)
    sharpe = values.mean() / values.std(ddof=1)
    spread = float(np.std(trial_sharpes, ddof=1))
    expected_max = benchmark_sharpe + spread * (
        (1 - EULER_GAMMA) * stats.norm.ppf(1 - 1 / n_trials)
        + EULER_GAMMA * stats.norm.ppf(1 - 1 / (n_trials * np.e))
    )
    skew = stats.skew(values)
    kurtosis = stats.kurtosis(values, fisher=False)
    denominator = np.sqrt(1 - skew * sharpe + (kurtosis - 1) / 4 * sharpe**2)
    z = (sharpe - expected_max) * np.sqrt(n_obs - 1) / denominator
    return {
        "observed_sharpe_annual": float(sharpe * np.sqrt(MONTHS)),
        "hurdle_annual": float(expected_max * np.sqrt(MONTHS)),
        "deflated_sharpe": float(stats.norm.cdf(z)),
    }
