"""What happened after a decline: forward returns and time back to even.

Forward returns start at the close of the event day. Comparing them with
the forward return from *every* day in the same period gives the baseline,
and the question is whether buying after a decline did better or worse than
buying on an arbitrary day.

Events cluster: a volatile year produces several 5% declines a few weeks
apart, and their 5-year forward returns are nearly the same number. Treating
them as independent would overstate the evidence, so the significance test
below keeps the events' spacing intact (see ``shifted_event_test``).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from marketlens.analytics.returns import DAYS_PER_YEAR


def forward_returns(
    levels: pd.Series, years: int, starts: pd.DatetimeIndex | None = None
) -> pd.Series:
    """Annualised return from each start date over the next ``years``.

    The window ends on the first observation on or after the anniversary.
    Starts whose window runs past the data get NaN. With ``starts`` omitted,
    every date in ``levels`` is a start: the unconditional distribution.
    """
    observed = levels.dropna()
    dates = pd.DatetimeIndex(observed.index)
    starts = dates if starts is None else pd.DatetimeIndex(starts)

    start_pos = dates.get_indexer(starts)
    if (start_pos < 0).any():
        missing = starts[start_pos < 0]
        raise KeyError(f"Start dates not in the series: {list(missing[:3])}")

    targets = starts + pd.DateOffset(years=years)
    end_pos = dates.searchsorted(targets, side="left")
    complete = end_pos < len(dates)

    values = observed.to_numpy()
    result = np.full(len(starts), np.nan)
    begin, end = start_pos[complete], end_pos[complete]
    elapsed = (dates[end] - dates[begin]).days.to_numpy() / DAYS_PER_YEAR
    result[complete] = (values[end] / values[begin]) ** (1.0 / elapsed) - 1.0
    return pd.Series(result, index=starts, name=f"{years}y")


def daily_real_index(daily_levels: pd.Series, monthly_cpi: pd.Series) -> pd.Series:
    """Deflate a daily index by the CPI of each day's calendar month.

    CPI is monthly, so this treats prices as constant within a month: fine
    for multi-year returns, not for anything measured in days. Days in months
    without published CPI come out NaN.
    """
    month_end = pd.DatetimeIndex(daily_levels.index) + pd.offsets.MonthEnd(0)
    cpi = monthly_cpi.reindex(month_end).to_numpy()
    return pd.Series(daily_levels.to_numpy() / cpi, index=daily_levels.index).dropna()


def back_to_even(levels: pd.Series, buy_dates: pd.Series, after: pd.Series) -> pd.Series:
    """First date after ``after[i]`` on which ``levels`` regains its value at ``buy_dates[i]``.

    Used to ask "if you bought at the price peak, when were you back to even
    with dividends reinvested (or after inflation)?". Searching only after the
    price trough avoids counting a dividend-sized wiggle just after the peak
    as a recovery. NaT where it never happened within the data.
    """
    observed = levels.dropna()
    dates = pd.DatetimeIndex(observed.index)
    values = observed.to_numpy()
    result = []
    for buy, floor in zip(buy_dates, after, strict=True):
        buy_pos = dates.searchsorted(buy, side="left")
        if buy_pos >= len(dates):
            result.append(pd.NaT)
            continue
        start = dates.searchsorted(floor, side="right")
        regained = np.flatnonzero(values[start:] >= values[buy_pos])
        result.append(dates[start + regained[0]] if len(regained) else pd.NaT)
    return pd.Series(pd.DatetimeIndex(result), index=buy_dates.index)


@dataclass(frozen=True)
class EventTest:
    events: int
    event_mean: float
    baseline_mean: float
    difference: float
    p_value: float
    placebo_low: float  # 5th percentile of the shifted-event means
    placebo_high: float  # 95th percentile


def shifted_event_test(
    forward: pd.Series,
    event_dates: pd.DatetimeIndex,
    n_shifts: int = 5000,
    seed: int = 20261207,
) -> EventTest:
    """Is the mean forward return after events different from an arbitrary day's?

    The null distribution comes from sliding the whole set of event dates
    along the eligible days by a random offset (wrapping round at the end).
    Every placebo set has exactly the same number of events and the same
    gaps between them as the real one, so clustering is preserved; only the
    link to actual declines is broken. Two-sided p-value on the difference
    from the mean over all days.
    """
    eligible = forward.dropna()
    values = eligible.to_numpy()
    positions = pd.DatetimeIndex(eligible.index).get_indexer(event_dates)
    positions = positions[positions >= 0]
    if len(positions) == 0:
        raise ValueError("No events with a complete forward window")

    baseline = float(values.mean())
    observed = float(values[positions].mean())
    rng = np.random.default_rng(seed)
    offsets = rng.integers(0, len(values), size=n_shifts)
    shifted = (positions[None, :] + offsets[:, None]) % len(values)
    placebo = values[shifted].mean(axis=1)
    # The tolerance stops rounding noise deciding ties (e.g. a flat series).
    extreme = np.abs(placebo - baseline) >= abs(observed - baseline) - 1e-12
    return EventTest(
        events=len(positions),
        event_mean=observed,
        baseline_mean=baseline,
        difference=observed - baseline,
        # +1 in both counts so a p-value is never reported as exactly zero.
        p_value=float((extreme.sum() + 1) / (n_shifts + 1)),
        placebo_low=float(np.quantile(placebo, 0.05)),
        placebo_high=float(np.quantile(placebo, 0.95)),
    )


def further_decline(episode_depths: pd.Series, thresholds: list[float]) -> pd.DataFrame:
    """Of the episodes that reached each threshold, the share that went deeper.

    Rows are the threshold already reached, columns the deeper threshold.
    Only meaningful for non-overlapping episodes (one depth per episode).
    """
    declines = -episode_depths.to_numpy()
    rows = {}
    for reached in thresholds:
        hit = declines >= reached - 1e-12
        row: dict[str, float] = {"episodes": float(hit.sum())}
        for deeper in thresholds:
            if deeper > reached:
                share = (declines[hit] >= deeper - 1e-12).mean() if hit.any() else np.nan
                row[f"reached {deeper:.0%}"] = float(share)
        rows[f"{reached:.0%}"] = row
    frame = pd.DataFrame(rows).T
    frame.index.name = "decline reached"
    return frame
