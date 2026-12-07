"""Rolling-horizon returns: "if you had invested in month X and held for N years".

Rolling windows overlap heavily. Every summary produced here reports the
number of *independent* (non-overlapping) windows next to the overlapping
count, so nobody mistakes 900 overlapping 20-year windows for 900 data points.
"""

from __future__ import annotations

import pandas as pd


def _require_monthly(levels: pd.Series) -> pd.Series:
    observed = levels.dropna()
    expected = pd.date_range(observed.index[0], observed.index[-1], freq="ME")
    if not pd.DatetimeIndex(observed.index).equals(expected):
        raise ValueError("Rolling returns need a contiguous month-end series without gaps")
    return observed


def rolling_cagr(levels: pd.Series, years: int) -> pd.Series:
    """Annualised return from each start month over the following ``years``.

    Indexed by the *start* month. A window starting at the month-end level
    L_s ends at L_{s + 12 * years}, so the last start month is ``years`` before
    the end of the data.
    """
    observed = _require_monthly(levels)
    months = 12 * years
    end_levels = observed.shift(-months)
    return ((end_levels / observed) ** (1.0 / years) - 1.0).dropna().rename(f"{years}y")


def horizon_summary(levels: pd.Series, horizons: list[int]) -> pd.DataFrame:
    """Distribution of rolling annualised returns for each holding period."""
    observed = _require_monthly(levels)
    available_months = len(observed) - 1  # returns, not levels
    rows = []
    for years in horizons:
        windows = rolling_cagr(observed, years)
        if windows.empty:
            continue
        starts = pd.DatetimeIndex(windows.index)
        rows.append(
            {
                "horizon_years": years,
                "windows": len(windows),
                "independent_windows": available_months // (12 * years),
                "worst": windows.min(),
                "p10": windows.quantile(0.10),
                "median": windows.median(),
                "mean": windows.mean(),
                "p90": windows.quantile(0.90),
                "best": windows.max(),
                "share_positive": (windows > 0).mean(),
                "worst_start": starts[int(windows.to_numpy().argmin())],
                "best_start": starts[int(windows.to_numpy().argmax())],
            }
        )
    return pd.DataFrame(rows).set_index("horizon_years")
