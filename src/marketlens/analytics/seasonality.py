"""Calendar labels and the statistics used to test calendar effects.

Calendar patterns are the easiest place in finance to find something that
isn't there: split a century of returns into enough buckets and a few will
look special. Everything here is built to make that hard. Each bucket is
compared with all the others rather than with zero, p-values are adjusted
for the number of buckets tested, and the stability of an effect across
sub-periods is reported next to it.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.power import TTestIndPower

MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
WEEKDAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri"]
CYCLE_NAMES = ["post-election", "midterm", "pre-election", "election"]


def presidential_cycle(years: pd.Index | pd.Series | np.ndarray) -> np.ndarray:
    """Name of each year's position in the US presidential cycle.

    Presidential elections are held in years divisible by four (every one
    since 1792), so the cycle is pure arithmetic: an election year, then the
    post-election year, the midterm year and the pre-election year.
    """
    position = (np.asarray(years, dtype=int) - 1) % 4  # 1 for 2025: post-election
    return np.array(CYCLE_NAMES, dtype=object)[position]


def turn_of_month(dates: pd.DatetimeIndex, last_days: int = 1, first_days: int = 3) -> np.ndarray:
    """True for the last ``last_days`` and first ``first_days`` trading days of each month.

    Counted in trading days of the series itself, so holidays shift the window
    the way they would for an investor.
    """
    months = pd.Series(np.asarray(dates.to_period("M")), index=dates)
    rank_from_start = months.groupby(months).cumcount().to_numpy()
    rank_from_end = months.groupby(months).cumcount(ascending=False).to_numpy()
    return (rank_from_start < first_days) | (rank_from_end < last_days)


def realized_volatility(daily_returns: pd.Series, min_days: int = 15) -> pd.Series:
    """Annualised standard deviation of daily returns within each calendar month.

    Months with fewer than ``min_days`` observations (the edges of the data)
    are dropped rather than estimated from a handful of days.
    """
    observed = daily_returns.dropna()
    grouped = observed.groupby(pd.DatetimeIndex(observed.index).to_period("M"))
    volatility = grouped.std() * np.sqrt(252)
    volatility = volatility[grouped.count() >= min_days]
    volatility.index = volatility.index.to_timestamp("M")
    return volatility.rename("realized_volatility")


def bucket_statistics(
    values: pd.Series, buckets: pd.Series | np.ndarray, order: list
) -> pd.DataFrame:
    """Per-bucket summary with each bucket tested against all the others.

    ``welch_p``: Welch t-test of the bucket mean against the pooled mean of
    every other bucket. ``rank_p``: Mann-Whitney test of the same comparison,
    which a few extreme values cannot drive. ``hit_rate_p``: two-sided binomial
    test of the bucket's share of positive values against the share across all
    buckets.
    Raw p-values only; ``adjust`` adds the multiple-comparison correction.
    """
    frame = pd.DataFrame({"value": np.asarray(values, dtype=float), "bucket": np.asarray(buckets)})
    frame = frame.dropna(subset=["value"])
    overall_hit = float((frame["value"] > 0).mean())
    rows = []
    for name in order:
        inside = frame.loc[frame["bucket"] == name, "value"]
        outside = frame.loc[frame["bucket"] != name, "value"]
        if inside.empty:
            continue
        positives = int((inside > 0).sum())
        rows.append(
            {
                "bucket": name,
                "count": len(inside),
                "mean": inside.mean(),
                "median": inside.median(),
                "std": inside.std(),
                "hit_rate": positives / len(inside),
                "difference_vs_rest": inside.mean() - outside.mean(),
                "welch_p": float(stats.ttest_ind(inside, outside, equal_var=False).pvalue),
                "rank_p": float(stats.mannwhitneyu(inside, outside).pvalue),
                "hit_rate_p": float(stats.binomtest(positives, len(inside), overall_hit).pvalue),
            }
        )
    return pd.DataFrame(rows).set_index("bucket")


def kruskal_wallis(values: pd.Series, buckets: pd.Series | np.ndarray) -> tuple[float, float]:
    """Rank-based test that all buckets share one distribution. Returns (H, p)."""
    frame = pd.DataFrame({"value": np.asarray(values, dtype=float), "bucket": np.asarray(buckets)})
    groups = [g["value"].dropna().to_numpy() for _, g in frame.groupby("bucket")]
    result = stats.kruskal(*groups)
    return float(result.statistic), float(result.pvalue)


def adjust(p_values: pd.Series | np.ndarray) -> np.ndarray:
    """Benjamini-Hochberg adjusted p-values (false discovery rate)."""
    raw = np.asarray(p_values, dtype=float)
    return multipletests(raw, method="fdr_bh")[1]


def minimum_detectable_difference(
    std: float, n_bucket: int, n_rest: int, alpha: float = 0.05, power: float = 0.80
) -> float:
    """Smallest bucket-vs-rest difference in means a two-sample t-test would detect.

    With the given sample sizes, a true difference this large would be found
    significant at ``alpha`` with probability ``power``. Smaller real effects
    are likely to be missed, so "not significant" says little about them.
    """
    effect = TTestIndPower().solve_power(
        effect_size=None, nobs1=n_bucket, ratio=n_rest / n_bucket, alpha=alpha, power=power
    )
    return float(np.asarray(effect).item()) * std


@dataclass(frozen=True)
class SubPeriod:
    start: str
    end: str

    @property
    def label(self) -> str:
        return f"{self.start[:4]}-{self.end[:4]}"


def stability(
    values: pd.Series, buckets: pd.Series | np.ndarray, order: list, periods: list[SubPeriod]
) -> pd.DataFrame:
    """Bucket-minus-rest difference in each sub-period, and whether its sign held.

    ``values`` must have a DatetimeIndex. ``same_sign`` is True when the
    difference has the same sign in every sub-period as over the full sample.
    """
    labels = [p.label for p in periods]
    if len(set(labels)) != len(labels):
        raise ValueError(f"Sub-period labels must be unique, got {labels}")
    frame = pd.DataFrame({"value": values.to_numpy(dtype=float), "bucket": np.asarray(buckets)})
    frame.index = values.index
    full = bucket_statistics(frame["value"], frame["bucket"], order)["difference_vs_rest"]
    table = pd.DataFrame({"full_sample": full})
    for period in periods:
        part = frame.loc[period.start : period.end]
        table[period.label] = bucket_statistics(part["value"], part["bucket"], order)[
            "difference_vs_rest"
        ]
    signs = np.sign(table[labels].to_numpy())
    full_sign = np.sign(table["full_sample"].to_numpy())[:, None]
    table["same_sign"] = (signs == full_sign).all(axis=1)
    return table
