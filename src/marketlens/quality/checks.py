"""Generic data checks. Each returns a ``CheckResult``; none of them modify data.

Statuses:
- ``pass``: as expected.
- ``info``: worth recording, needs no action (e.g. genuine extreme market days).
- ``warn``: needs a human look before relying on the data.
- ``fail``: the build should not be used; the pipeline refuses to publish it.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

import numpy as np
import pandas as pd

Status = Literal["pass", "info", "warn", "fail"]


@dataclass(frozen=True)
class CheckResult:
    dataset: str
    check: str
    status: Status
    detail: str


def _dates(index: pd.Index, limit: int = 8) -> str:
    shown = ", ".join(pd.DatetimeIndex(index[:limit]).strftime("%Y-%m-%d"))
    return shown + (f" (+{len(index) - limit} more)" if len(index) > limit else "")


def check_index(dataset: str, index: pd.Index) -> CheckResult:
    if index.has_duplicates:
        return CheckResult(
            dataset, "index", "fail", f"duplicate dates: {_dates(index[index.duplicated()])}"
        )
    if not index.is_monotonic_increasing:
        return CheckResult(dataset, "index", "fail", "dates are not sorted")
    return CheckResult(dataset, "index", "pass", "unique and sorted")


def check_range(dataset: str, values: pd.Series, low: float, high: float) -> CheckResult:
    observed = values.dropna()
    outside = observed[(observed < low) | (observed > high)]
    if not outside.empty:
        return CheckResult(
            dataset,
            "value range",
            "fail",
            f"{len(outside)} values outside [{low}, {high}]: {_dates(outside.index)}",
        )
    return CheckResult(
        dataset,
        "value range",
        "pass",
        f"all within [{low}, {high}] (observed {observed.min():g} to {observed.max():g})",
    )


def check_missing_periods(
    dataset: str,
    values: pd.Series,
    frequency: str,
    known_gaps: Mapping[pd.Timestamp, str] | None = None,
) -> CheckResult:
    """Look for blank values and absent periods between the first and last observation.

    Gaps listed in ``known_gaps`` (with a reason) are reported but not flagged.
    Anything else is a warning: missing data is a fact about the world, not a
    bug, but nobody should discover it by accident later.
    """
    known_gaps = known_gaps or {}
    observed = values.dropna()
    if observed.empty:
        return CheckResult(dataset, "missing periods", "fail", "no observations")

    expected = pd.date_range(
        observed.index[0], observed.index[-1], freq="QE" if frequency == "Q" else "ME"
    )
    missing = expected.difference(pd.DatetimeIndex(observed.index))
    unexplained = missing.difference(pd.DatetimeIndex(list(known_gaps)))
    explained = missing.intersection(pd.DatetimeIndex(list(known_gaps)))

    notes = [f"{d:%Y-%m}: {known_gaps[d]}" for d in explained]
    if not unexplained.empty:
        detail = f"{len(unexplained)} unexplained gaps: {_dates(unexplained)}"
        if notes:
            detail += "; known: " + "; ".join(notes)
        return CheckResult(dataset, "missing periods", "warn", detail)
    if notes:
        return CheckResult(
            dataset, "missing periods", "pass", "only known gaps - " + "; ".join(notes)
        )
    return CheckResult(dataset, "missing periods", "pass", f"none in {len(expected)} periods")


def check_large_moves(dataset: str, close: pd.Series, threshold: float) -> CheckResult:
    returns = close.pct_change()
    large = returns[returns.abs() >= threshold]
    if large.empty:
        return CheckResult(dataset, f"daily moves >= {threshold:.0%}", "pass", "none")
    listed = ", ".join(f"{d:%Y-%m-%d} ({r:+.1%})" for d, r in large.items())
    return CheckResult(dataset, f"daily moves >= {threshold:.0%}", "info", listed)


def find_isolated_reversals(
    close: pd.Series, sigmas: float = 6.0, reversed_share: float = 0.75, window: int = 60
) -> pd.DatetimeIndex:
    """Dates whose close looks like a bad print: a jump that is undone the next day.

    A day is flagged when its log return exceeds ``sigmas`` times the standard
    deviation of the previous ``window`` days and at least ``reversed_share`` of
    it reverses on the following day. Genuine panics move several days in the
    same direction or reverse only partly; a single mistyped close snaps back.
    This only identifies suspects; it cannot prove a value wrong.
    """
    log_return = pd.Series(np.log(close.to_numpy()), index=close.index).diff()
    recent_sigma = log_return.rolling(window, min_periods=window * 2 // 3).std().shift(1)
    following = log_return.shift(-1)
    undone = 1.0 - (log_return + following).abs() / log_return.abs()
    flagged = (
        (log_return.abs() > sigmas * recent_sigma)
        & (np.sign(following) == -np.sign(log_return))
        & (undone >= reversed_share)
    )
    return pd.DatetimeIndex(close.index[flagged.to_numpy()])


def check_isolated_reversals(dataset: str, close: pd.Series) -> CheckResult:
    suspects = find_isolated_reversals(close)
    if suspects.empty:
        return CheckResult(dataset, "isolated reversals", "pass", "none")
    returns = close.pct_change()
    listed = ", ".join(f"{d:%Y-%m-%d} ({returns[d]:+.1%})" for d in suspects)
    return CheckResult(
        dataset,
        "isolated reversals",
        "warn",
        f"{len(suspects)} probable bad closes (jump >6 sd, >=75% undone next day): {listed}. "
        "Left unchanged; daily extremes and daily volatility are affected, "
        "multi-day returns are not.",
    )


def check_staleness(
    dataset: str, last_date: pd.Timestamp, as_of: pd.Timestamp, max_days: int
) -> CheckResult:
    age = (as_of - last_date).days
    status: Status = "warn" if age > max_days else "pass"
    return CheckResult(
        dataset,
        "freshness",
        status,
        f"last observation {last_date:%Y-%m-%d}, {age} days before snapshot",
    )


def check_same_calendar(name: str, left: pd.Index, right: pd.Index) -> CheckResult:
    only_left, only_right = left.difference(right), right.difference(left)
    if only_left.empty and only_right.empty:
        return CheckResult(name, "trading calendar", "pass", f"identical ({len(left)} dates)")
    return CheckResult(
        name,
        "trading calendar",
        "fail",
        f"{len(only_left)} dates only in first ({_dates(only_left)}), "
        f"{len(only_right)} only in second ({_dates(only_right)})",
    )


def check_agreement(
    name: str, left: pd.Series, right: pd.Series, tolerance: float, relative: bool = False
) -> CheckResult:
    """Compare two sources for the same quantity on their common dates."""
    joined = pd.concat(
        [left.rename("left"), right.rename("right")], axis=1, join="inner", sort=True
    ).dropna()
    if joined.empty:
        return CheckResult(name, "cross-source agreement", "fail", "no overlapping observations")
    diff = (
        (joined["left"] / joined["right"] - 1.0) if relative else (joined["left"] - joined["right"])
    )
    position = int(np.argmax(diff.abs().to_numpy()))
    worst, worst_date = abs(float(diff.iloc[position])), pd.Timestamp(diff.index[position])
    unit = "relative" if relative else "absolute"
    detail = (
        f"{len(joined)} common dates; max {unit} difference {worst:.6g} on {worst_date:%Y-%m-%d}"
    )
    status: Status = "pass" if worst <= tolerance else "fail"
    return CheckResult(
        name, "cross-source agreement", status, detail + f" (tolerance {tolerance:g})"
    )


@dataclass(frozen=True)
class TrackingStats:
    start: pd.Timestamp
    end: pd.Timestamp
    cagr_candidate: float
    cagr_reference: float
    tracking_error_monthly: float  # annualised std of monthly return differences
    max_abs_annual_difference: float
    worst_year: int

    @property
    def cagr_difference(self) -> float:
        return self.cagr_candidate - self.cagr_reference


def tracking_stats(candidate: pd.Series, reference: pd.Series) -> TrackingStats:
    """How closely one daily return series tracks another over their common span."""
    both = pd.concat(
        [candidate.rename("c"), reference.rename("r")], axis=1, join="inner", sort=True
    ).dropna()
    years = (both.index[-1] - both.index[0]).days / 365.25
    growth = 1.0 + both
    cagr = growth.prod() ** (1.0 / years) - 1.0
    monthly = growth.resample("ME").prod() - 1.0
    annual = growth.resample("YE").prod() - 1.0
    annual_diff = (annual["c"] - annual["r"]).abs()
    dates = pd.DatetimeIndex(both.index)
    return TrackingStats(
        start=dates[0],
        end=dates[-1],
        cagr_candidate=float(cagr["c"]),
        cagr_reference=float(cagr["r"]),
        tracking_error_monthly=float((monthly["c"] - monthly["r"]).std() * np.sqrt(12)),
        max_abs_annual_difference=float(annual_diff.max()),
        worst_year=pd.DatetimeIndex(annual_diff.index)[int(np.argmax(annual_diff.to_numpy()))].year,
    )
