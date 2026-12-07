"""Drawdown episodes and threshold events.

Two definitions of a "decline" are in common use, and they answer different
questions, so both are implemented:

* **Underwater episodes** run from an all-time high, through the lowest close,
  to the first close back at that high. They answer "how long until I was
  back to even?" and never overlap. Their weakness: once the index is deep
  underwater, later crashes inside the same stretch (1937 inside 1929-54) are
  invisible.

* **Swing declines** run from a local peak to a local trough, and a decline
  ends once the index rebounds by the same percentage it needed to fall. This
  is the convention behind most published bear-market counts, and it does see
  1937. It can split what people remember as one crash: the 1929 crash and
  the 1930-32 slide are two swings because of the 47% rally in between.

Threshold events (the day a decline first reaches 5%, 10%, ...) are dated on
the crossing day, which an investor could observe. Troughs are only known in
hindsight and are never used as event dates.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

# Depth classes, deepest first. Conventions, not natural categories.
DEPTH_CLASSES: tuple[tuple[float, str], ...] = (
    (0.30, "severe bear market"),
    (0.20, "bear market"),
    (0.10, "correction"),
    (0.05, "pullback"),
)

EPISODE_COLUMNS = [
    "peak",
    "trough",
    "recovery",
    "peak_level",
    "trough_level",
    "depth",
    "days_peak_to_trough",
    "days_trough_to_recovery",
    "days_peak_to_recovery",
    "recovered",
    "depth_class",
]


def classify_depth(depth: float) -> str | None:
    """Class name for a (negative) drawdown depth; None if shallower than 5%."""
    decline = -depth
    for threshold, name in DEPTH_CLASSES:
        # The tiny tolerance keeps an exact -10.0% from falling into "pullback"
        # through floating-point noise.
        if decline >= threshold - 1e-12:
            return name
    return None


def _clean(levels: pd.Series) -> pd.Series:
    observed = levels.dropna()
    if observed.empty:
        raise ValueError("No observations")
    if not observed.index.is_monotonic_increasing:
        raise ValueError("Levels must be sorted by date")
    if (observed <= 0).any():
        raise ValueError("Levels must be positive")
    return observed


def underwater_episodes(levels: pd.Series, min_depth: float = 0.05) -> pd.DataFrame:
    """Peak-to-recovery episodes at least ``min_depth`` deep.

    ``recovery`` is the first close at or above the peak, or NaT if the series
    ends before that happens (the episode is right-censored and its durations
    run to the last observation). Durations are calendar days.
    """
    observed = _clean(levels)
    values = observed.to_numpy()
    dates = pd.DatetimeIndex(observed.index)
    last_date = dates[-1]

    # Every close at or above the running maximum starts a new block; the
    # block's first row is the peak and the rest of it is underwater.
    at_high = values >= np.maximum.accumulate(values)
    starts: list[int] = np.flatnonzero(at_high).tolist()

    rows = []
    for i, start in enumerate(starts):
        stop = starts[i + 1] if i + 1 < len(starts) else len(values)
        if stop - start < 2:
            continue  # a new high followed straight by another new high
        trough = start + int(np.argmin(values[start:stop]))
        depth = values[trough] / values[start] - 1.0
        if -depth < min_depth - 1e-12:
            continue
        recovered = stop < len(values)
        end = dates[stop] if recovered else last_date
        rows.append(
            {
                "peak": dates[start],
                "trough": dates[trough],
                "recovery": dates[stop] if recovered else pd.NaT,
                "peak_level": values[start],
                "trough_level": values[trough],
                "depth": depth,
                "days_peak_to_trough": (dates[trough] - dates[start]).days,
                "days_trough_to_recovery": (end - dates[trough]).days,
                "days_peak_to_recovery": (end - dates[start]).days,
                "recovered": recovered,
                "depth_class": classify_depth(depth),
            }
        )
    return pd.DataFrame(rows, columns=EPISODE_COLUMNS)


SWING_COLUMNS = [
    "peak",
    "crossing",
    "trough",
    "end",
    "peak_level",
    "trough_level",
    "depth",
    "days_peak_to_trough",
    "ended",
    "depth_class",
]


def swing_declines(levels: pd.Series, threshold: float) -> pd.DataFrame:
    """Declines of at least ``threshold`` from a local peak.

    A small state machine that only ever looks backwards:

    * rising: track the highest close since the last confirmed trough. When a
      close is ``threshold`` below it, that high is confirmed as a peak and the
      day is recorded as the ``crossing``.
    * falling: track the lowest close. When a close is ``threshold`` above it,
      the low is confirmed as the trough and that day is the ``end``.

    The first observation starts the series in the rising state, so a decline
    already in progress when the data begins is measured from the first close.
    A decline still running at the end has ``end`` = NaT and ``ended`` False.
    """
    if not 0 < threshold < 1:
        raise ValueError("threshold must be a fraction between 0 and 1")
    observed = _clean(levels)
    values = observed.to_numpy()
    dates = pd.DatetimeIndex(observed.index)

    rows = []
    rising = True
    extreme = 0  # position of the running peak (rising) or trough (falling)
    peak = crossing = 0
    for t in range(1, len(values)):
        if rising:
            # >= so that with equal highs the decline starts from the latest,
            # matching underwater_episodes and risk.max_drawdown.
            if values[t] >= values[extreme]:
                extreme = t
            elif values[t] <= values[extreme] * (1.0 - threshold):
                peak, crossing = extreme, t
                rising, extreme = False, t
        else:
            if values[t] < values[extreme]:
                extreme = t
            elif values[t] >= values[extreme] * (1.0 + threshold):
                rows.append(_swing_row(values, dates, peak, crossing, extreme, end=t))
                rising, extreme = True, t
    if not rising:
        rows.append(_swing_row(values, dates, peak, crossing, extreme, end=None))
    return pd.DataFrame(rows, columns=SWING_COLUMNS)


def _swing_row(
    values: np.ndarray,
    dates: pd.DatetimeIndex,
    peak: int,
    crossing: int,
    trough: int,
    end: int | None,
) -> dict[str, object]:
    depth = values[trough] / values[peak] - 1.0
    return {
        "peak": dates[peak],
        "crossing": dates[crossing],
        "trough": dates[trough],
        "end": pd.NaT if end is None else dates[end],
        "peak_level": values[peak],
        "trough_level": values[trough],
        "depth": depth,
        "days_peak_to_trough": (dates[trough] - dates[peak]).days,
        "ended": end is not None,
        "depth_class": classify_depth(depth),
    }


def new_high_events(levels: pd.Series, threshold: float) -> pd.DatetimeIndex:
    """First close at least ``threshold`` below the all-time high, once per episode.

    After an event the next one at the same threshold needs a new all-time
    high first, so a long underwater stretch produces a single event.
    """
    observed = _clean(levels)
    running_high = observed.cummax()
    episode = (observed >= running_high).cumsum()
    breached = observed / running_high - 1.0 <= -threshold + 1e-12
    first_breach = breached & (breached.groupby(episode).cumsum() == 1)
    return pd.DatetimeIndex(observed.index[first_breach.to_numpy()])


def swing_events(levels: pd.Series, threshold: float) -> pd.DatetimeIndex:
    """Crossing dates of swing declines at ``threshold`` (see ``swing_declines``)."""
    return pd.DatetimeIndex(swing_declines(levels, threshold)["crossing"])


@dataclass(frozen=True)
class SurvivalCurve:
    """Kaplan-Meier estimate of the share of episodes *not yet recovered*."""

    table: pd.DataFrame  # time, at_risk, recovered, censored, survival

    def median(self) -> float:
        """First time at which half the episodes had recovered; NaN if never."""
        below = self.table[self.table["survival"] <= 0.5]
        return float(below["time"].iloc[0]) if len(below) else float("nan")

    def survival_at(self, time: float) -> float:
        past = self.table[self.table["time"] <= time]
        return 1.0 if past.empty else float(past["survival"].iloc[-1])


def kaplan_meier(durations: pd.Series, recovered: pd.Series) -> SurvivalCurve:
    """Kaplan-Meier survival estimate for recovery times.

    ``durations`` are times to recovery (or to the end of the data for an
    episode that has not recovered); ``recovered`` marks which ones are
    complete. Dropping the incomplete ones instead would bias recovery times
    down, because the episodes still running are, by construction, the slow
    ones.
    """
    frame = pd.DataFrame(
        {"time": np.asarray(durations, dtype=float), "event": np.asarray(recovered, dtype=bool)}
    )
    if frame.empty:
        raise ValueError("No durations")
    rows = []
    survival = 1.0
    at_risk = len(frame)
    for time in np.unique(frame["time"].to_numpy()):
        group = frame[frame["time"] == time]
        events = int(group["event"].sum())
        censored = len(group) - events
        if events:
            survival *= 1.0 - events / at_risk
        rows.append(
            {
                "time": float(time),
                "at_risk": at_risk,
                "recovered": events,
                "censored": censored,
                "survival": survival,
            }
        )
        at_risk -= len(group)
    return SurvivalCurve(pd.DataFrame(rows))
