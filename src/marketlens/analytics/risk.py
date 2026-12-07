"""Risk and risk-adjusted return measures.

Conventions (see docs/METHODOLOGY.md, section 1):
- volatility is the sample standard deviation of simple returns, scaled by
  the square root of periods per year;
- Sharpe and Sortino use returns in excess of the T-bill, and are annualised
  as (mean x periods) / (deviation x sqrt(periods));
- Sortino's downside deviation is the root mean square of negative excess
  returns over *all* periods, with positive periods counting as zero.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


def annualized_volatility(returns: pd.Series, periods_per_year: int) -> float:
    observed = returns.dropna()
    if len(observed) < 2:
        raise ValueError("Volatility needs at least two returns")
    return float(observed.std(ddof=1) * np.sqrt(periods_per_year))


def drawdown(levels: pd.Series) -> pd.Series:
    """Fractional distance below the running peak: 0 at a new high, -0.5 at half."""
    observed = levels.dropna()
    return observed / observed.cummax() - 1.0


@dataclass(frozen=True)
class MaxDrawdown:
    depth: float  # negative, e.g. -0.86
    peak: pd.Timestamp
    trough: pd.Timestamp
    recovery: pd.Timestamp | None  # first date back at the old peak; None if not yet

    @property
    def peak_to_trough_days(self) -> int:
        return (self.trough - self.peak).days

    @property
    def peak_to_recovery_days(self) -> int | None:
        return None if self.recovery is None else (self.recovery - self.peak).days


def max_drawdown(levels: pd.Series) -> MaxDrawdown:
    observed = levels.dropna()
    dd = drawdown(observed)
    dates = pd.DatetimeIndex(observed.index)

    trough_pos = int(np.argmin(dd.to_numpy()))
    # The peak is the last date at the running maximum before the trough; with
    # repeated equal highs, the drawdown starts from the most recent one.
    before = observed.to_numpy()[: trough_pos + 1]
    peak_pos = int(np.flatnonzero(before == before.max())[-1])
    peak_level = observed.iloc[peak_pos]

    after = observed.iloc[trough_pos:]
    recovered = after[after >= peak_level]
    recovery = pd.DatetimeIndex(recovered.index)[0] if len(recovered) else None
    return MaxDrawdown(
        depth=float(dd.iloc[trough_pos]),
        peak=dates[peak_pos],
        trough=dates[trough_pos],
        recovery=recovery,
    )


def monthly_risk_free(tbill_yield_pct: pd.Series) -> pd.Series:
    """Monthly T-bill return implied by the 3-month yield (FRED TB3MS, percent).

    The return earned during month *t* was locked in by the yield available
    when the bill was bought, so month *t* uses month *t-1*'s average yield.
    Dividing the annual yield by 12 ignores intra-year compounding and the
    discount-basis quote convention; both effects are a few basis points a
    year, far below the precision of any conclusion drawn from it.
    """
    return (tbill_yield_pct.shift(1) / 100.0 / 12.0).rename("risk_free")


def excess_returns(returns: pd.Series, risk_free: pd.Series) -> pd.Series:
    joined = pd.concat([returns.rename("r"), risk_free.rename("rf")], axis=1, join="inner").dropna()
    return joined["r"] - joined["rf"]


def sharpe_ratio(returns: pd.Series, risk_free: pd.Series, periods_per_year: int) -> float:
    excess = excess_returns(returns, risk_free)
    annual_mean = excess.mean() * periods_per_year
    return float(annual_mean / (excess.std(ddof=1) * np.sqrt(periods_per_year)))


def downside_deviation(excess: pd.Series, periods_per_year: int) -> float:
    shortfall = np.minimum(excess.dropna().to_numpy(), 0.0)
    return float(np.sqrt(np.mean(shortfall**2)) * np.sqrt(periods_per_year))


def sortino_ratio(returns: pd.Series, risk_free: pd.Series, periods_per_year: int) -> float:
    excess = excess_returns(returns, risk_free)
    return float(excess.mean() * periods_per_year / downside_deviation(excess, periods_per_year))
