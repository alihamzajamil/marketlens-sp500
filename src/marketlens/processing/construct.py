"""Construct the canonical market series from parsed sources.

Two outputs, matching decision D5 in docs/DECISIONS.md:

- ``build_daily_market``: daily price and total return from 1928. Before the
  official S&P 500 total-return index starts (1988) the total return is
  constructed from Shiller dividends (D6); from then on the official index is
  used directly.
- ``build_monthly_market``: monthly price, total and real total return from
  1871. Month-end closes are used from 1928; Shiller's monthly *average* prices
  only before that.

Every place where two sources meet carries a column saying which source a row
came from, so no splice is invisible to downstream analysis.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

TR_CONSTRUCTED = "constructed"
TR_OFFICIAL = "official"

PRICE_MONTH_END = "month_end_close"
PRICE_SHILLER_AVERAGE = "shiller_monthly_average"

BASIS_AVERAGE = "average_to_average"
BASIS_MIXED = "average_to_close"
BASIS_CLOSE = "close_to_close"

CPI_BLS = "bls_cpi_u_nsa"
CPI_SHILLER = "shiller"


def returns_to_index(returns: pd.Series, base: float) -> pd.Series:
    """Compound simple returns into an index level starting at ``base``.

    NaNs before the first and after the last valid return are allowed (they are
    the start of the series and data not yet published). A NaN in between is an
    error: pandas' cumprod would skip it, which silently treats a missing
    period as a 0% return.
    """
    valid = np.flatnonzero(returns.notna().to_numpy())
    if valid.size == 0:
        raise ValueError("Cannot build an index from an all-NaN return series")
    first, last = int(valid[0]), int(valid[-1])
    interior = returns.iloc[first : last + 1]
    if interior.isna().any():
        gaps = [str(label) for label in interior.index[interior.isna()][:5]]
        raise ValueError(f"Return series has interior gaps, first few: {gaps}")

    levels = np.full(len(returns), np.nan)
    levels[first : last + 1] = base * (1.0 + interior.to_numpy()).cumprod()
    # The period before the first return is the base date.
    if first > 0:
        levels[first - 1] = base
    return pd.Series(levels, index=returns.index, name=returns.name)


def month_end_close(close: pd.Series) -> pd.Series:
    """Last available close in each calendar month, labelled by month-end date."""
    return close.dropna().resample("ME").last()


def construct_daily_total_return(close: pd.Series, annual_dividend: pd.Series) -> pd.Series:
    """Approximate daily total return by spreading each month's dividend evenly.

    ``annual_dividend`` is Shiller's dividend at an annual rate, in index points,
    indexed by month-end. One twelfth of it is paid out across the month's
    trading days, and each day's slice is expressed as a yield on the previous
    close. Real dividends arrive on ex-dates, so individual days are wrong in
    detail; the monthly and annual totals are what this is for, and they are
    checked against the official index in the quality report.
    """
    month_end = pd.DatetimeIndex(close.index) + pd.offsets.MonthEnd(0)
    trading_days = close.groupby(month_end).transform("size")
    dividend_per_day = (
        annual_dividend.reindex(month_end).to_numpy() / 12.0 / trading_days.to_numpy()
    )

    price_return = close.pct_change()
    dividend_return = dividend_per_day / close.shift(1).to_numpy()
    return (price_return + dividend_return).rename("tr_return")


def splice_total_return(constructed: pd.Series, official_level: pd.Series) -> pd.DataFrame:
    """Use the official total-return index wherever it has a return; the constructed one before."""
    official_return = official_level.pct_change().reindex(constructed.index)
    switch = official_return.first_valid_index()
    if switch is None:
        raise ValueError("Official total-return series has no usable returns")

    use_official = constructed.index >= switch
    return pd.DataFrame(
        {
            "tr_return": np.where(use_official, official_return, constructed),
            "tr_source": np.where(use_official, TR_OFFICIAL, TR_CONSTRUCTED),
        },
        index=constructed.index,
    )


def interpolate_single_month_gaps(series: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Fill isolated one-month gaps by geometric interpolation; leave all else alone.

    Exists for CPI: October 2025 was never published, and without a value every
    real return after it would be undefined. The geometric midpoint keeps the
    two-month change exactly right, so cumulative real returns are unaffected;
    only the split between the two months is an estimate. Longer gaps and
    leading/trailing NaNs are not touched.
    """
    previous, following = series.shift(1), series.shift(-1)
    isolated = series.isna() & previous.notna() & following.notna()
    filled = series.copy()
    filled[isolated] = np.sqrt(previous[isolated] * following[isolated])
    return filled, isolated.rename(f"{series.name}_interpolated")


def splice_cpi(bls_cpi: pd.Series, shiller_cpi: pd.Series) -> pd.DataFrame:
    """CPI-U from BLS (via FRED) where it exists, Shiller's series before 1913.

    Shiller's recent CPI values are his own estimates for months BLS has not
    published yet, so Shiller is only used *before* the first BLS month.
    """
    observed = pd.DatetimeIndex(bls_cpi.dropna().index)
    if observed.empty:
        raise ValueError("BLS CPI series is empty")
    first_bls = observed[0]
    ratio = bls_cpi.loc[first_bls] / shiller_cpi.loc[first_bls]
    early = shiller_cpi.loc[: first_bls - pd.offsets.MonthEnd(1)] * ratio

    cpi = pd.concat([early, bls_cpi.loc[first_bls:]]).rename("cpi")
    source = pd.Series(CPI_BLS, index=cpi.index, name="cpi_source")
    source.loc[early.index] = CPI_SHILLER

    cpi, interpolated = interpolate_single_month_gaps(cpi)
    return pd.DataFrame({"cpi": cpi, "cpi_source": source, "cpi_interpolated": interpolated})


def drop_incomplete_final_month(
    monthly: pd.DataFrame, last_trading_day: pd.Timestamp
) -> pd.DataFrame:
    """Drop the last month if daily data stops before its final business day.

    A half-finished month would otherwise enter monthly statistics as if it
    were a full month. Exchange holidays are ignored here, which errs on the
    side of dropping a month that was in fact complete; it reappears on the
    next build.
    """
    final_business_day = pd.offsets.BMonthEnd().rollback(monthly.index[-1])
    if last_trading_day < final_business_day:
        return monthly.iloc[:-1]
    return monthly


def build_daily_market(
    price: pd.DataFrame,
    official_tr: pd.DataFrame,
    vix: pd.DataFrame,
    shiller: pd.DataFrame,
) -> pd.DataFrame:
    close = price["close"].dropna()
    constructed = construct_daily_total_return(close, shiller["dividend"])
    total_return = splice_total_return(constructed, official_tr["close"])

    daily = pd.DataFrame(
        {
            "close": close,
            "price_return": close.pct_change(),
            "tr_return": total_return["tr_return"],
            "tr_index": returns_to_index(total_return["tr_return"], base=float(close.iloc[0])),
            "tr_source": total_return["tr_source"],
            # VIX is aligned to equity trading days; it is NaN before 1990.
            "vix_close": vix["close"].reindex(close.index),
        }
    )
    daily.index.name = "date"
    return daily


def build_monthly_market(
    daily: pd.DataFrame,
    shiller: pd.DataFrame,
    bls_cpi: pd.Series,
) -> pd.DataFrame:
    close_me = month_end_close(daily["close"])
    tr_index_me = month_end_close(daily["tr_index"])
    first_close_month = close_me.index[0]

    months = pd.date_range(shiller.index[0], close_me.index[-1], freq="ME", name="date")
    frame = pd.DataFrame(index=months)

    early = months < first_close_month
    frame["price"] = np.where(early, shiller["price"].reindex(months), close_me.reindex(months))
    frame["price_source"] = np.where(early, PRICE_SHILLER_AVERAGE, PRICE_MONTH_END)
    frame["dividend"] = shiller["dividend"].reindex(months)
    frame["earnings"] = shiller["earnings"].reindex(months)
    frame["cape"] = shiller["cape"].reindex(months)
    frame["price_return"] = frame["price"].pct_change()

    # Up to and including the first month-end close, total return comes from
    # Shiller's formula (P_t + D_t / 12) / P_{t-1} - 1. That first month compares
    # a month-end close with November's average, hence its own basis label.
    # After it, monthly total return is compounded from the daily series, so
    # monthly and daily results agree by construction.
    shiller_formula = (frame["price"] + frame["dividend"] / 12.0) / frame["price"].shift(1) - 1.0
    from_daily = tr_index_me.reindex(months).pct_change()
    up_to_splice = months <= first_close_month
    frame["total_return"] = np.where(up_to_splice, shiller_formula, from_daily)
    frame["return_basis"] = np.select(
        [early, months == first_close_month], [BASIS_AVERAGE, BASIS_MIXED], default=BASIS_CLOSE
    )

    cpi = splice_cpi(bls_cpi, shiller["cpi"]).reindex(months)
    frame["cpi"] = cpi["cpi"]
    frame["cpi_source"] = cpi["cpi_source"]
    frame["cpi_interpolated"] = cpi["cpi_interpolated"].fillna(False).astype(bool)
    frame["inflation"] = frame["cpi"].pct_change()
    frame["real_total_return"] = (1.0 + frame["total_return"]) / (1.0 + frame["inflation"]) - 1.0

    base_price = float(frame["price"].iloc[0])
    frame["tr_index"] = returns_to_index(frame["total_return"], base=base_price)
    frame["real_tr_index"] = returns_to_index(frame["real_total_return"], base=base_price)
    frame["vix_close"] = month_end_close(daily["vix_close"]).reindex(months)

    return drop_incomplete_final_month(frame, daily.index[-1])
