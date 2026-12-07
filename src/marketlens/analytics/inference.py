"""Uncertainty around historical estimates.

The historical record is one path. These functions put ranges on statistics
computed from it, so findings can say how much the data actually pins down.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats


def mean_confidence_interval(values: pd.Series, level: float = 0.90) -> tuple[float, float, float]:
    """Mean and t-based confidence interval, for roughly independent observations
    such as calendar-year returns. Not valid for overlapping windows."""
    observed = values.dropna().to_numpy()
    mean = float(observed.mean())
    half_width = stats.t.ppf(0.5 + level / 2, df=len(observed) - 1) * stats.sem(observed)
    return mean, mean - float(half_width), mean + float(half_width)


def block_bootstrap_share_positive(
    monthly_returns: pd.Series,
    years: int,
    n_boot: int = 2000,
    block_months: int | None = None,
    level: float = 0.90,
    seed: int = 20261207,
) -> tuple[float, float]:
    """Confidence interval for the share of ``years``-long windows with a gain.

    Uses a circular block bootstrap: synthetic histories are stitched together
    from blocks of consecutive months, which preserves momentum, mean
    reversion and volatility clustering inside each block. The default block
    is the horizon itself (minimum one year), so a typical resampled window
    still looks like a real stretch of history rather than shuffled months.

    The interval reflects how much the estimate depends on the particular
    history we happened to observe. For long horizons it is wide, which is the
    honest answer: a century holds only a handful of independent 20-year
    periods.
    """
    logs = np.log1p(monthly_returns.dropna().to_numpy())
    n = len(logs)
    months = 12 * years
    if months >= n:
        raise ValueError(f"{years}-year windows need more than {n} months of data")
    block = block_months or max(months, 12)
    n_blocks = -(-n // block)  # ceiling division

    rng = np.random.default_rng(seed)
    offsets = np.arange(block)
    shares = np.empty(n_boot)
    for i in range(n_boot):
        starts = rng.integers(0, n, n_blocks)
        positions = ((starts[:, None] + offsets) % n).ravel()[:n]
        cumulative = np.concatenate([[0.0], np.cumsum(logs[positions])])
        window_sums = cumulative[months:] - cumulative[:-months]
        shares[i] = np.mean(window_sums > 0)

    tail = (1 - level) / 2
    low, high = np.quantile(shares, [tail, 1 - tail])
    return float(low), float(high)
