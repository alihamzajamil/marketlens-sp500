"""Milestone 4 tables: calendar effects, each with its significance and stability.

Sample choices, and why:

* Month and quarter of year use monthly **total** returns from January 1928
  (month-end closes). Real returns are avoided on purpose: CPI-U is not
  seasonally adjusted, so deflating by it would add the CPI's own seasonal
  pattern to the stock market's. Shiller's pre-1928 monthly averages are left
  out because averaging smears returns across month boundaries.
* Day of week and turn of month use daily **price** returns from 1953. Before
  mid-1952 the NYSE also traded on Saturdays and those sessions are missing
  from the data, so an early "Monday" return spans two sessions (inventory Q2).
* The presidential cycle uses complete calendar-year total returns.

Every family reports raw and Benjamini-Hochberg adjusted p-values, the
smallest effect the sample could detect, and the effect in each sub-period.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from marketlens.analytics import performance as perf
from marketlens.analytics.seasonality import (
    CYCLE_NAMES,
    MONTH_NAMES,
    WEEKDAY_NAMES,
    SubPeriod,
    adjust,
    bucket_statistics,
    kruskal_wallis,
    minimum_detectable_difference,
    presidential_cycle,
    realized_volatility,
    stability,
    turn_of_month,
)
from marketlens.data import ProcessedData

DAILY_START = "1953-01-01"

MONTHLY_PERIODS = [
    SubPeriod("1928-01-01", "1976-12-31"),
    SubPeriod("1977-01-01", "2026-12-31"),
    SubPeriod("1928-01-01", "1952-12-31"),
    SubPeriod("1953-01-01", "1977-12-31"),
    SubPeriod("1978-01-01", "2002-12-31"),
    SubPeriod("2003-01-01", "2026-12-31"),
]
DAILY_PERIODS = [
    SubPeriod("1953-01-01", "1989-12-31"),
    SubPeriod("1990-01-01", "2026-12-31"),
    SubPeriod("1953-01-01", "1977-12-31"),
    SubPeriod("1978-01-01", "2002-12-31"),
    SubPeriod("2003-01-01", "2026-12-31"),
]


@dataclass(frozen=True)
class Family:
    """One calendar effect: the observations, their bucket labels and bucket order."""

    name: str
    returns: pd.Series  # DatetimeIndex
    buckets: np.ndarray
    order: list[str]
    periods: list[SubPeriod]


def families(data: ProcessedData) -> dict[str, Family]:
    primary = perf.primary_period(data.monthly)
    monthly = data.monthly.loc[primary.start : primary.end, "total_return"].iloc[1:]
    months = pd.DatetimeIndex(monthly.index)

    levels = data.monthly.loc[primary.start : primary.end, "tr_index"]
    quarterly = levels.resample("QE").last().pct_change().iloc[1:]
    if months[-1].month % 3 != 0:
        quarterly = quarterly.iloc[:-1]  # the last quarter is not over yet
    quarters = pd.DatetimeIndex(quarterly.index)

    annual = perf.calendar_years(data, primary)["total"]
    annual.index = pd.DatetimeIndex([f"{year}-12-31" for year in annual.index])

    daily = data.daily.loc[DAILY_START:, "price_return"].dropna()
    days = pd.DatetimeIndex(daily.index)

    return {
        "month": Family(
            "Month of year",
            monthly,
            np.array(MONTH_NAMES, dtype=object)[months.month - 1],
            MONTH_NAMES,
            MONTHLY_PERIODS,
        ),
        "quarter": Family(
            "Quarter of year",
            quarterly,
            np.array([f"Q{q}" for q in quarters.quarter], dtype=object),
            ["Q1", "Q2", "Q3", "Q4"],
            MONTHLY_PERIODS,
        ),
        "weekday": Family(
            "Day of week",
            daily,
            np.array(WEEKDAY_NAMES, dtype=object)[days.day_of_week],
            WEEKDAY_NAMES,
            DAILY_PERIODS,
        ),
        "turn_of_month": Family(
            "Turn of month",
            daily,
            np.where(turn_of_month(days), "turn of month", "rest of month").astype(object),
            ["turn of month", "rest of month"],
            DAILY_PERIODS,
        ),
        "cycle": Family(
            "Presidential cycle",
            annual,
            presidential_cycle(pd.DatetimeIndex(annual.index).year),
            CYCLE_NAMES,
            MONTHLY_PERIODS,
        ),
    }


def family_table(family: Family) -> pd.DataFrame:
    """Bucket statistics with BH-adjusted p-values inside the family."""
    table = bucket_statistics(family.returns, family.buckets, family.order)
    table["welch_p_adjusted"] = adjust(table["welch_p"])
    table["hit_rate_p_adjusted"] = adjust(table["hit_rate_p"])
    return table


def power_table(fams: dict[str, Family]) -> pd.DataFrame:
    """Smallest bucket-vs-rest difference each family could detect (80% power, 5%)."""
    rows = []
    for family in fams.values():
        counts = pd.Series(family.buckets).value_counts()
        n_bucket = int(counts.median())
        n_total = int(counts.sum())
        std = float(family.returns.std())
        _, kw_p = kruskal_wallis(family.returns, family.buckets)
        rows.append(
            {
                "family": family.name,
                "observations": n_total,
                "per_bucket": n_bucket,
                "std": std,
                "minimum_detectable_difference": minimum_detectable_difference(
                    std, n_bucket, n_total - n_bucket
                ),
                "kruskal_wallis_p": kw_p,
            }
        )
    return pd.DataFrame(rows).set_index("family")


def stability_table(family: Family) -> pd.DataFrame:
    return stability(family.returns, family.buckets, family.order, family.periods)


def register(fams: dict[str, Family]) -> pd.DataFrame:
    """Every test run in M4, with p-values adjusted within the family and across all of them.

    Listing every test, not just the interesting ones, is the point: a reader
    can see how many chances there were to find something by luck. In a
    two-bucket family the second bucket's mean-vs-rest test is the first one
    mirrored, so it is listed once; counting it twice would dilute the
    adjustment for everything else.
    """
    rows = []
    for family in fams.values():
        table = family_table(family)
        _, kw_p = kruskal_wallis(family.returns, family.buckets)
        rows.append({"family": family.name, "bucket": "all", "test": "Kruskal-Wallis", "p": kw_p})
        mirrored = family.order[1] if len(family.order) == 2 else None
        for bucket, row in table.iterrows():
            if bucket != mirrored:
                rows.append(
                    {
                        "family": family.name,
                        "bucket": bucket,
                        "test": "Welch t, mean vs rest",
                        "p": row["welch_p"],
                        "p_adjusted_in_family": row["welch_p_adjusted"],
                    }
                )
            rows.append(
                {
                    "family": family.name,
                    "bucket": bucket,
                    "test": "binomial, hit rate vs overall",
                    "p": row["hit_rate_p"],
                    "p_adjusted_in_family": row["hit_rate_p_adjusted"],
                }
            )
    frame = pd.DataFrame(rows)
    frame["p_adjusted_all_tests"] = adjust(frame["p"])
    return frame


def month_frequencies(family: Family, big: float = 0.05) -> pd.DataFrame:
    """How often each calendar month was up, and how often it moved more than ``big``."""
    frame = pd.DataFrame({"value": family.returns.to_numpy(), "bucket": family.buckets})
    grouped = frame.groupby("bucket")["value"]
    table = pd.DataFrame(
        {
            "months": grouped.count(),
            "up": grouped.apply(lambda v: (v > 0).mean()),
            f"up more than {big:.0%}": grouped.apply(lambda v: (v > big).mean()),
            f"down more than {big:.0%}": grouped.apply(lambda v: (v < -big).mean()),
        }
    ).reindex(family.order)
    table.index.name = "month"
    return table


def volatility_by_month(data: ProcessedData) -> tuple[pd.DataFrame, float]:
    """Realised volatility by calendar month, tested on log volatility.

    Uses daily price returns from 1928; the missing Saturday sessions before
    1952 distort daily volatility a little, but evenly across months, so the
    comparison between months is unaffected. Returns the table and the
    Kruskal-Wallis p-value across months.
    """
    volatility = realized_volatility(data.daily["price_return"])
    months = np.array(MONTH_NAMES, dtype=object)[pd.DatetimeIndex(volatility.index).month - 1]
    logs = np.log(volatility)
    tested = bucket_statistics(logs, months, MONTH_NAMES)
    grouped = volatility.groupby(months)
    table = pd.DataFrame(
        {
            "months": grouped.count(),
            "median": grouped.median(),
            "mean": grouped.mean(),
            "p90": grouped.quantile(0.9),
        }
    ).reindex(MONTH_NAMES)
    # A difference in mean log volatility is a ratio of typical volatilities.
    table["ratio_vs_rest"] = np.exp(tested["difference_vs_rest"])
    table["welch_p"] = tested["welch_p"]
    table["welch_p_adjusted"] = adjust(tested["welch_p"])
    table.index.name = "month"
    return table, kruskal_wallis(logs, months)[1]


def year_by_month(family: Family) -> pd.DataFrame:
    """Monthly returns as a year x month grid, for the heatmap."""
    index = pd.DatetimeIndex(family.returns.index)
    grid = pd.DataFrame(
        {"year": index.year, "month": index.month, "value": family.returns.to_numpy()}
    )
    table = grid.pivot_table(index="year", columns="month", values="value", aggfunc="first")
    table.columns = [MONTH_NAMES[int(m) - 1] for m in table.columns]
    return table


def early_month_effects(data: ProcessedData) -> pd.DataFrame:
    """Month-of-year statistics for 1871-1927, before the main sample begins.

    A rough out-of-sample check only. These returns run between Shiller's
    monthly *average* prices, so a "September" return spans roughly
    mid-August to mid-September, and an effect tied to calendar September is
    split between the September and October rows.
    """
    primary = perf.primary_period(data.monthly)
    early = data.monthly.loc[: primary.start, "total_return"].iloc[1:-1].dropna()
    months = np.array(MONTH_NAMES, dtype=object)[pd.DatetimeIndex(early.index).month - 1]
    table = bucket_statistics(early, months, MONTH_NAMES)
    table["welch_p_adjusted"] = adjust(table["welch_p"])
    return table
