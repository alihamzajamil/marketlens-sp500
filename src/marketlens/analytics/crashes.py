"""Milestone 3 tables: the crash database, recoveries and returns after declines.

Episodes are detected on the daily price index (the convention behind every
published list of corrections and bear markets). What an investor actually
experienced is then measured on the total-return index, and after inflation
on that index deflated by CPI. Raw numbers only; formatting belongs to the
report.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from marketlens.analytics.drawdowns import (
    DEPTH_CLASSES,
    kaplan_meier,
    new_high_events,
    swing_declines,
    swing_events,
    underwater_episodes,
)
from marketlens.analytics.events import (
    EventTest,
    back_to_even,
    daily_real_index,
    forward_returns,
    shifted_event_test,
)
from marketlens.analytics.returns import DAYS_PER_YEAR
from marketlens.data import ProcessedData

THRESHOLDS = [0.05, 0.10, 0.20, 0.30]
HORIZONS = [1, 3, 5]
CLASS_ORDER = [name for _, name in reversed(DEPTH_CLASSES)]


def daily_series(data: ProcessedData) -> pd.DataFrame:
    """Daily price, total-return and real total-return levels on one index."""
    daily = data.daily
    frame = pd.DataFrame({"price": daily["close"], "total": daily["tr_index"]}).dropna()
    frame["real"] = daily_real_index(frame["total"], data.monthly["cpi"])
    return frame


def episode_database(data: ProcessedData, min_depth: float = 0.05) -> pd.DataFrame:
    """Every price decline of at least ``min_depth`` from an all-time high.

    Adds, for an investor who bought at the price peak, the date they were
    back to even with dividends reinvested and after inflation. Those can
    differ from the price recovery by decades.
    """
    series = daily_series(data)
    episodes = underwater_episodes(series["price"], min_depth)
    for name in ("total", "real"):
        episodes[f"{name}_even"] = back_to_even(series[name], episodes["peak"], episodes["trough"])
    # Unrecovered episodes are measured to the last observation of their own
    # series; for real returns that is the last month with published CPI.
    last = {name: pd.Timestamp(series[name].dropna().index[-1]) for name in series}
    for name, recovery in (
        ("price", episodes["recovery"]),
        ("total", episodes["total_even"]),
        ("real", episodes["real_even"]),
    ):
        end = recovery.fillna(last[name])
        episodes[f"years_to_even_{name}"] = (end - episodes["peak"]).dt.days / DAYS_PER_YEAR
        episodes[f"{name}_recovered"] = recovery.notna()
    episodes.index = pd.RangeIndex(1, len(episodes) + 1, name="episode")
    return episodes


def swing_table(data: ProcessedData, threshold: float) -> pd.DataFrame:
    table = swing_declines(data.daily["close"], threshold)
    table.index = pd.RangeIndex(1, len(table) + 1, name="swing")
    return table


def recovery_by_class(episodes: pd.DataFrame) -> pd.DataFrame:
    """Typical depth and duration for each class, with Kaplan-Meier medians.

    The KM median is the time by which half the episodes in a class had
    recovered, counting episodes still in progress correctly rather than
    dropping them.
    """
    rows = []
    for name in CLASS_ORDER:
        group = episodes[episodes["depth_class"] == name]
        if group.empty:
            continue
        row: dict[str, object] = {
            "class": name,
            "episodes": len(group),
            "not_recovered": int((~group["price_recovered"]).sum()),
            "median_depth": group["depth"].median(),
            "median_months_to_trough": group["days_peak_to_trough"].median() / DAYS_PER_YEAR * 12,
        }
        for series in ("price", "total", "real"):
            curve = kaplan_meier(group[f"years_to_even_{series}"], group[f"{series}_recovered"])
            row[f"median_years_to_even_{series}"] = curve.median()
        row["longest_years_price"] = group["years_to_even_price"].max()
        rows.append(row)
    return pd.DataFrame(rows).set_index("class")


def episodes_by_decade(episodes: pd.DataFrame) -> pd.DataFrame:
    """Count of episodes by the decade of their peak."""
    decade = (episodes["peak"].dt.year // 10 * 10).astype(str) + "s"
    table = pd.crosstab(decade, episodes["depth_class"]).reindex(columns=CLASS_ORDER, fill_value=0)
    table.index.name = "decade"
    table.columns.name = None
    return table


def threshold_events(data: ProcessedData, basis: str) -> dict[float, pd.DatetimeIndex]:
    """Event dates for each threshold. ``basis`` is 'new_high' or 'swing'."""
    detect = {"new_high": new_high_events, "swing": swing_events}[basis]
    close = data.daily["close"]
    return {threshold: detect(close, threshold) for threshold in THRESHOLDS}


def event_list(
    data: ProcessedData, events: dict[float, pd.DatetimeIndex], suspects: pd.DatetimeIndex
) -> pd.DataFrame:
    """One row per event: date, drawdown at the time, and what followed."""
    series = daily_series(data)
    close = series["price"]
    drawdown = close / close.cummax() - 1.0
    # An event on a suspect close or the day after it may be an artefact (D19).
    following = pd.DatetimeIndex(close.index).get_indexer(suspects) + 1
    following = following[(following > 0) & (following < len(close))]
    flagged = set(suspects) | set(close.index[following])
    frames = []
    for threshold, dates in events.items():
        frame = pd.DataFrame({"threshold": threshold, "date": dates})
        frame["drawdown_from_high"] = drawdown.reindex(dates).to_numpy()
        for years in HORIZONS:
            for name in ("total", "real"):
                forward = forward_returns(series[name].dropna(), years)
                frame[f"{name}_{years}y"] = forward.reindex(dates).to_numpy()
        frame["suspect_date"] = [d in flagged for d in dates]
        frames.append(frame)
    return pd.concat(frames, ignore_index=True)


def event_summary(
    data: ProcessedData,
    events: dict[float, pd.DatetimeIndex],
    series_name: str = "total",
    n_shifts: int = 5000,
) -> pd.DataFrame:
    """Forward returns after each threshold event against every day's forward return."""
    levels = daily_series(data)[series_name].dropna()
    rows = []
    for years in HORIZONS:
        everyday = forward_returns(levels, years).dropna()
        rows.append(_summary_row("every day", years, everyday, None))
        for threshold, dates in events.items():
            after = everyday.reindex(dates).dropna()
            test = shifted_event_test(everyday, dates, n_shifts=n_shifts) if len(after) else None
            rows.append(_summary_row(f"{threshold:.0%} decline", years, after, test))
    return pd.DataFrame(rows).set_index(["horizon_years", "after"])


def _summary_row(
    label: str, years: int, values: pd.Series, test: EventTest | None
) -> dict[str, object]:
    row: dict[str, object] = {
        "horizon_years": years,
        "after": label,
        "observations": len(values),
        "mean": values.mean() if len(values) else np.nan,
        "median": values.median() if len(values) else np.nan,
        "p10": values.quantile(0.10) if len(values) else np.nan,
        "p90": values.quantile(0.90) if len(values) else np.nan,
        "worst": values.min() if len(values) else np.nan,
        "share_positive": (values > 0).mean() if len(values) else np.nan,
        "difference_vs_every_day": np.nan,
        "p_value": np.nan,
    }
    if test is not None:
        row["difference_vs_every_day"] = test.difference
        row["p_value"] = test.p_value
    return row


def after_crossing(
    episodes: pd.DataFrame, events: dict[float, pd.DatetimeIndex], close: pd.Series
) -> pd.DataFrame:
    """What followed the day a decline (from the all-time high) crossed each threshold.

    Descriptive and in hindsight: how much further the index fell, how long the
    remaining slide took, and how long until the old high was regained,
    counted from the crossing day. Recovery uses Kaplan-Meier so the episode
    still in progress is not dropped.
    """
    peaks = pd.DatetimeIndex(episodes["peak"])
    last = pd.Timestamp(close.index[-1])
    rows = []
    for threshold, dates in events.items():
        # Each event lies inside exactly one episode: the last one peaking before it.
        owner = episodes.iloc[peaks.searchsorted(dates, side="left") - 1]
        crossing_level = close.reindex(dates).to_numpy()
        further = owner["trough_level"].to_numpy() / crossing_level - 1.0
        to_trough = (pd.DatetimeIndex(owner["trough"]) - dates).days
        recovery = owner["recovery"].fillna(last)
        to_recovery = (pd.DatetimeIndex(recovery) - dates).days / DAYS_PER_YEAR
        curve = kaplan_meier(pd.Series(to_recovery), owner["recovered"])
        rows.append(
            {
                "threshold": threshold,
                "events": len(dates),
                "median_further_decline": float(np.median(further)),
                "worst_further_decline": float(further.min()),
                "share_crossing_was_the_low": float((further >= 0).mean()),
                "median_days_to_trough": float(np.median(to_trough)),
                "median_years_to_old_high": curve.median(),
            }
        )
    return pd.DataFrame(rows).set_index("threshold")
