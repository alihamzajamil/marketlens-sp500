"""Putting a sum of money to work: all at once, in instalments, or after a dip.

Each comparison is run from every possible start month, not from one chosen
date, because the answer depends heavily on when one starts. Money waiting
to be invested earns the T-bill rate; ignoring that would make waiting look
worse than it is.

Every dollar is bought exactly once in each approach, so a per-trade cost
in basis points affects all of them equally and is left out.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def _cumulative(returns: pd.Series) -> np.ndarray:
    return np.concatenate([[1.0], np.cumprod(1 + returns.to_numpy())])


def lump_sum_vs_instalments(
    stock_returns: pd.Series, cash_returns: pd.Series, instalments: int, horizon: int
) -> pd.DataFrame:
    """Wealth after ``horizon`` months from investing 1.0 at once or in equal monthly parts.

    Monthly returns are indexed by month-end. For each start month-end *s*:
    the lump sum buys at *s*; the instalment plan buys 1/n at *s* and at each
    of the next n - 1 month-ends, holding the rest in T-bills meanwhile.
    Both are valued at *s + horizon*. Starts whose horizon runs past the data
    are dropped.
    """
    frame = pd.concat([stock_returns.rename("s"), cash_returns.rename("c")], axis=1).dropna()
    stocks, cash = _cumulative(frame["s"]), _cumulative(frame["c"])
    # Position k in the cumulative arrays is the month-end before return k.
    dates = pd.DatetimeIndex([frame.index[0] - pd.offsets.MonthEnd(1), *frame.index])
    rows = []
    for start in range(len(dates) - horizon):
        end = start + horizon
        lump = stocks[end] / stocks[start]
        staged = 0.0
        for k in range(instalments):
            buy = start + k
            # Cash earns T-bills from the start until its purchase month-end.
            staged += cash[buy] / cash[start] * stocks[end] / stocks[buy] / instalments
        rows.append({"start": dates[start], "lump_sum": lump, "instalments": staged})
    table = pd.DataFrame(rows).set_index("start")
    table["ratio"] = table["instalments"] / table["lump_sum"]
    return table


def buy_the_dip(
    stock_level: pd.Series,
    cash_level: pd.Series,
    starts: pd.DatetimeIndex,
    threshold: float,
    horizon_days: pd.Series,
    from_all_time_high: bool = False,
) -> pd.DataFrame:
    """Wait in T-bills for a fall of ``threshold``, then buy and hold.

    ``stock_level`` and ``cash_level`` are daily total-return and T-bill
    indexes. By default the fall is measured from the highest close since
    the investor started waiting ("I'll buy after a 10% drop"). With
    ``from_all_time_high`` it is measured from the all-time high instead, so
    a market already that far below its peak triggers a purchase at once.

    The purchase is at the close after the first close that meets the rule,
    and the position is held to the horizon end given by ``horizon_days``
    (start -> end trading day). If no dip comes in time, the money stays in
    T-bills. Compared with buying at the start.
    """
    days = pd.DatetimeIndex(stock_level.index)
    stocks = stock_level.to_numpy()
    cash = cash_level.to_numpy()
    below_record = stocks / np.maximum.accumulate(stocks) - 1
    start_positions = days.get_indexer(starts)
    end_positions = days.get_indexer(pd.DatetimeIndex(horizon_days.reindex(starts)))
    rows = []
    for start_day, start, end in zip(starts, start_positions, end_positions, strict=True):
        window = stocks[start : end + 1]
        if from_all_time_high:
            fall = below_record[start : end + 1]
        else:
            fall = window / np.maximum.accumulate(window) - 1
        hits = np.flatnonzero(fall <= -threshold)
        # Trade at the close after the dip is seen; "never" is past the horizon.
        buy = start + int(hits[0]) + 1 if len(hits) else end
        bought = buy < end
        if bought:
            dip = cash[buy] / cash[start] * stocks[end] / stocks[buy]
        else:
            dip = cash[end] / cash[start]
        rows.append(
            {
                "start": start_day,
                "lump_sum": stocks[end] / stocks[start],
                "dip_strategy": dip,
                "bought": bought,
                "days_waited": buy - start if bought else np.nan,
            }
        )
    table = pd.DataFrame(rows).set_index("start")
    table["ratio"] = table["dip_strategy"] / table["lump_sum"]
    return table


def comparison_summary(table: pd.DataFrame, challenger: str) -> dict[str, float]:
    """How often, and by how much, the challenger beat the lump sum."""
    ratio = table["ratio"]
    return {
        "starts": len(table),
        "first_start": table.index.min(),
        "last_start": table.index.max(),
        "share_lump_sum_ahead": float((table["lump_sum"] > table[challenger]).mean()),
        "median_ratio": float(ratio.median()),
        "mean_ratio": float(ratio.mean()),
        "ratio_p10": float(ratio.quantile(0.10)),
        "ratio_p90": float(ratio.quantile(0.90)),
    }
