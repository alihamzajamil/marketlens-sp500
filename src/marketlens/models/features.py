"""Features known at each month-end, for the M6 models.

A row dated *t* may use only what an investor could have seen at the close of
the last trading day of month *t*:

* market features come from daily closes up to and including that day;
* economic features come from ``macro_monthly_available``, which is dated by
  publication, not by the period the value describes;
* CAPE is taken from six months earlier. Shiller's earnings arrive one to two
  quarters late, so the current CAPE in his file was not computable at the
  time.

``tests/unit/test_models.py`` checks this by changing every input after a
cut-off date and asserting that no earlier feature moves.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from marketlens.analytics.seasonality import realized_volatility

MARKET_FEATURES = [
    "return_1m",
    "return_3m",
    "return_12m",
    "volatility_1m",
    "volatility_3m",
    "volatility_12m",
    "drawdown",
    "trend_10m",
    "cape_lagged",
]
MACRO_FEATURES = [
    "inflation",
    "unemployment_change",
    "tbill",
    "tbill_change",
    "term_spread",
    "ip_growth",
]
FEATURES = MARKET_FEATURES + MACRO_FEATURES

FEATURE_LABELS = {
    "return_1m": "Total return, past month (log)",
    "return_3m": "Total return, past 3 months (log)",
    "return_12m": "Total return, past 12 months (log)",
    "volatility_1m": "Realised volatility, past month (log)",
    "volatility_3m": "Realised volatility, past 3 months (log)",
    "volatility_12m": "Realised volatility, past 12 months (log)",
    "drawdown": "Distance below the all-time high",
    "trend_10m": "Price relative to its 10-month average",
    "cape_lagged": "CAPE six months earlier (log)",
    "inflation": "Inflation, year over year (%)",
    "unemployment_change": "Unemployment rate, change over 12 months (points)",
    "tbill": "3-month T-bill yield (%)",
    "tbill_change": "T-bill yield, change over 12 months (points)",
    "term_spread": "10-year minus 3-month yield (points)",
    "ip_growth": "Industrial production, year over year (%)",
}

# CAPE needs earnings that Shiller publishes with a lag of up to two quarters.
CAPE_LAG_MONTHS = 6
# The as-published table has a gap only where a release never happened (the
# October 2025 CPI). The latest figure then is the one before it.
MACRO_CARRY_MONTHS = 2


def month_end_last(daily: pd.Series) -> pd.Series:
    """The last daily value in each calendar month, indexed by month-end."""
    observed = daily.dropna()
    last = observed.groupby(pd.DatetimeIndex(observed.index).to_period("M")).last()
    last.index = pd.PeriodIndex(last.index).to_timestamp("M")
    return last


def market_features(daily: pd.DataFrame, monthly: pd.DataFrame) -> pd.DataFrame:
    """Momentum, volatility, drawdown, trend and valuation at each month-end from 1928.

    Only months that ``monthly`` treats as complete are returned, so a
    partially observed current month never produces a row.
    """
    tr_level = month_end_last(daily["tr_index"])
    price = month_end_last(daily["close"])
    record = month_end_last(daily["tr_index"].cummax())

    log_tr = np.log(tr_level)
    variance = realized_volatility(daily["price_return"]) ** 2
    frame = pd.DataFrame(
        {
            "return_1m": log_tr.diff(1),
            "return_3m": log_tr.diff(3),
            "return_12m": log_tr.diff(12),
            # Averaging variances, not volatilities, keeps a crash month's weight honest.
            "volatility_1m": 0.5 * np.log(variance),
            "volatility_3m": 0.5 * np.log(variance.rolling(3).mean()),
            "volatility_12m": 0.5 * np.log(variance.rolling(12).mean()),
            "drawdown": tr_level / record - 1,
            "trend_10m": price / price.rolling(10).mean() - 1,
        }
    )
    frame = frame.reindex(frame.index.intersection(monthly.index))
    frame["cape_lagged"] = np.log(monthly["cape"].shift(CAPE_LAG_MONTHS)).reindex(frame.index)
    return frame


def macro_features(macro_available: pd.DataFrame) -> pd.DataFrame:
    """Economic features as they stood at each month-end, from the as-published table."""
    published = macro_available.ffill(limit=MACRO_CARRY_MONTHS)
    return pd.DataFrame(
        {
            "inflation": published["inflation_yoy"] * 100,
            "unemployment_change": published["unemployment_rate"].diff(12),
            "tbill": published["tbill_3m"],
            "tbill_change": published["tbill_3m"].diff(12),
            "term_spread": published["term_spread_10y3m"],
            "ip_growth": published["industrial_production_yoy"] * 100,
        }
    )


def build_features(
    daily: pd.DataFrame, monthly: pd.DataFrame, macro_available: pd.DataFrame
) -> pd.DataFrame:
    """Every feature, one row per complete month; rows with any gap are dropped.

    With the 10-year yield starting in April 1953, the first complete row is
    April 1953.
    """
    market = market_features(daily, monthly)
    macro = macro_features(macro_available).reindex(market.index)
    return pd.concat([market, macro], axis=1)[FEATURES].dropna()
