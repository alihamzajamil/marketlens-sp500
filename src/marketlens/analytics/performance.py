"""Historical performance tables for Milestone 2.

Every function returns raw numbers in a DataFrame; formatting belongs to the
report and app layers. Price, total and real returns are always measured over
the same period, ending at the last month for which all three exist (real
returns stop when the latest CPI has not been published yet).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from marketlens.analytics.inference import block_bootstrap_share_positive, mean_confidence_interval
from marketlens.analytics.returns import PERIODS_PER_YEAR, cagr, complete_years, period_returns
from marketlens.analytics.risk import (
    annualized_volatility,
    max_drawdown,
    monthly_risk_free,
    sharpe_ratio,
    sortino_ratio,
)
from marketlens.analytics.rolling import horizon_summary
from marketlens.data import ProcessedData
from marketlens.processing.construct import BASIS_AVERAGE, BASIS_CLOSE, PRICE_MONTH_END

# Column names in market_monthly for each return concept.
LEVELS = {"price": "price", "total": "tr_index", "real": "real_tr_index"}
RETURNS = {"price": "price_return", "total": "total_return", "real": "real_total_return"}
MONTHS_PER_YEAR = PERIODS_PER_YEAR["M"]


@dataclass(frozen=True)
class Period:
    """A study window. ``start`` is the month-end level the period grows from."""

    start: pd.Timestamp
    end: pd.Timestamp

    @property
    def label(self) -> str:
        return f"{self.start:%b %Y} to {self.end:%b %Y}"


def common_end(monthly: pd.DataFrame) -> pd.Timestamp:
    complete = monthly[list(LEVELS.values())].dropna()
    return pd.Timestamp(complete.index[-1])


def primary_period(monthly: pd.DataFrame) -> Period:
    """From the first month-end close (Dec 1927): the period with real closing prices."""
    closes = monthly.index[monthly["price_source"] == PRICE_MONTH_END]
    return Period(pd.Timestamp(closes[0]), common_end(monthly))


def extended_period(monthly: pd.DataFrame) -> Period:
    """From 1871, including Shiller's monthly-average prices. Long-horizon returns only."""
    return Period(pd.Timestamp(monthly.index[0]), common_end(monthly))


def _levels(monthly: pd.DataFrame, period: Period) -> pd.DataFrame:
    frame = monthly.loc[period.start : period.end, list(LEVELS.values())]
    return frame.rename(columns={v: k for k, v in LEVELS.items()})


def _monthly_returns(monthly: pd.DataFrame, period: Period) -> pd.DataFrame:
    # Returns *after* the start month: the start month's own return belongs to
    # the previous period.
    frame = monthly.loc[period.start : period.end, list(RETURNS.values())].iloc[1:]
    return frame.rename(columns={v: k for k, v in RETURNS.items()})


def calendar_years(data: ProcessedData, period: Period) -> pd.DataFrame:
    """Complete calendar-year returns (Dec to Dec) for price, total and real, plus inflation."""
    monthly = data.monthly.loc[period.start : period.end]
    columns = {
        name: complete_years(period_returns(monthly[column], "YE"), period.end)
        for name, column in LEVELS.items()
    }
    columns["inflation"] = complete_years(period_returns(monthly["cpi"], "YE"), period.end)
    table = pd.DataFrame(columns)
    table.index = pd.DatetimeIndex(table.index).year
    table.index.name = "year"

    basis = monthly["return_basis"].groupby(pd.DatetimeIndex(monthly.index).year).agg(_basis_label)
    table["basis"] = basis.reindex(table.index)
    return table


def headline_table(data: ProcessedData, period: Period, include_risk: bool = True) -> pd.DataFrame:
    levels = _levels(data.monthly, period)
    returns = _monthly_returns(data.monthly, period)
    years = calendar_years(data, period)

    rows: dict[str, dict[str, float]] = {}
    for name in LEVELS:
        mean, low, high = mean_confidence_interval(years[name])
        rows[name] = {
            "CAGR": cagr(levels[name]),
            "Growth multiple": float(levels[name].iloc[-1] / levels[name].iloc[0]),
            "Mean calendar-year return": mean,
            "Mean calendar-year return, 90% CI low": low,
            "Mean calendar-year return, 90% CI high": high,
            "Share of calendar years positive": float((years[name] > 0).mean()),
            "Share of months positive": float((returns[name] > 0).mean()),
        }
        if include_risk:
            rows[name]["Volatility (monthly returns, annualised)"] = annualized_volatility(
                returns[name], MONTHS_PER_YEAR
            )
            rows[name]["Max drawdown (month-end levels)"] = max_drawdown(levels[name]).depth

    if include_risk:
        # Ratios against T-bills only make sense for nominal returns, and only
        # from 1934 when the T-bill series starts.
        risk_free = monthly_risk_free(data.macro["tbill_3m"])
        for name in LEVELS:
            nominal = name != "real"
            rows[name]["Sharpe ratio (vs T-bills)"] = (
                sharpe_ratio(returns[name], risk_free, MONTHS_PER_YEAR) if nominal else np.nan
            )
            rows[name]["Sortino ratio (vs T-bills)"] = (
                sortino_ratio(returns[name], risk_free, MONTHS_PER_YEAR) if nominal else np.nan
            )

    table = pd.DataFrame(rows)
    table.loc["Calendar years", :] = len(years)
    return table


def drawdown_table(data: ProcessedData, period: Period) -> pd.DataFrame:
    """Largest peak-to-trough decline for each series, on the finest data available."""
    daily = data.daily.loc[: period.end]
    sources = {
        "price (daily close)": daily["close"],
        "total (daily)": daily["tr_index"],
        "real (month-end)": data.monthly.loc[period.start : period.end, "real_tr_index"],
    }
    rows = []
    for label, levels in sources.items():
        result = max_drawdown(levels)
        recovery_years = (
            None if result.recovery is None else (result.recovery - result.peak).days / 365.25
        )
        rows.append(
            {
                "series": label,
                "depth": result.depth,
                "peak": result.peak,
                "trough": result.trough,
                "recovery": result.recovery,
                "years_peak_to_recovery": recovery_years,
            }
        )
    return pd.DataFrame(rows).set_index("series")


def decade_table(data: ProcessedData, end: pd.Timestamp) -> pd.DataFrame:
    monthly = data.monthly.loc[:end]
    first = pd.Timestamp(monthly.index[0])
    rows = []
    for decade in range(first.year // 10 * 10, end.year + 1, 10):
        start = max(pd.Timestamp(f"{decade - 1}-12-31"), first)
        stop = min(pd.Timestamp(f"{decade + 9}-12-31"), end)
        window = monthly.loc[start:stop]
        tr_returns = window["total_return"].iloc[1:]
        # Calendar-year returns inside the decade; a partial final year is left out.
        annual = period_returns(window["tr_index"], "YE")
        annual = complete_years(annual, stop) if len(annual) else annual

        rows.append(
            {
                "decade": f"{decade}s",
                "from": start,
                "to": stop,
                "complete": stop == pd.Timestamp(f"{decade + 9}-12-31"),
                "basis": _basis_label(window["return_basis"].iloc[1:]),
                "price_cagr": cagr(window["price"]),
                "total_cagr": cagr(window["tr_index"]),
                "real_cagr": cagr(window["real_tr_index"]),
                "inflation": cagr(window["cpi"]),
                "dividend_contribution": cagr(window["tr_index"]) - cagr(window["price"]),
                "volatility": annualized_volatility(tr_returns, MONTHS_PER_YEAR),
                "max_drawdown": max_drawdown(window["tr_index"]).depth,
                "best_year": annual.max() if len(annual) else np.nan,
                "worst_year": annual.min() if len(annual) else np.nan,
            }
        )
    return pd.DataFrame(rows).set_index("decade")


def horizon_table(
    data: ProcessedData,
    period: Period,
    horizons: list[int],
    series: str = "total",
    n_boot: int = 2000,
) -> pd.DataFrame:
    """Rolling-horizon return distribution with a bootstrap range on the share positive."""
    levels = _levels(data.monthly, period)[series]
    returns = _monthly_returns(data.monthly, period)[series]
    table = horizon_summary(levels, horizons)
    intervals = [
        block_bootstrap_share_positive(returns, years, n_boot=n_boot) for years in table.index
    ]
    table["share_positive_ci_low"] = [low for low, _ in intervals]
    table["share_positive_ci_high"] = [high for _, high in intervals]
    return table


def frequency_table(data: ProcessedData, period: Period) -> pd.DataFrame:
    """How often returns were positive, at each sampling frequency."""
    daily = data.daily.loc[period.start : period.end, "price_return"].iloc[1:]
    monthly = _monthly_returns(data.monthly, period)
    years = calendar_years(data, period)
    samples = {
        "Daily price return": daily,
        "Monthly total return": monthly["total"],
        "Monthly real total return": monthly["real"],
        "Calendar-year total return": years["total"],
        "Calendar-year real total return": years["real"],
    }
    rows = []
    for label, values in samples.items():
        values = values.dropna()
        rows.append(
            {
                "sample": label,
                "observations": len(values),
                "share_positive": float((values > 0).mean()),
                "average_gain": float(values[values > 0].mean()),
                "average_loss": float(values[values < 0].mean()),
            }
        )
    return pd.DataFrame(rows).set_index("sample")


def extremes(values: pd.Series, n: int = 10) -> pd.DataFrame:
    """The ``n`` best and ``n`` worst observations, side by side."""
    observed = values.dropna()
    best = observed.nlargest(n)
    worst = observed.nsmallest(n)
    return pd.DataFrame(
        {
            "best_date": list(best.index),
            "best": best.to_numpy(),
            "worst_date": list(worst.index),
            "worst": worst.to_numpy(),
        },
        index=pd.RangeIndex(1, len(best) + 1, name="rank"),
    )


def growth_table(
    data: ProcessedData, start_years: list[int], end: pd.Timestamp, amount: float = 10_000
) -> pd.DataFrame:
    """Hypothetical value at ``end`` of ``amount`` invested at the start of each year.

    No fees, taxes or trading costs. Real values are in dollars of the start
    year's purchasing power.
    """
    monthly = data.monthly
    rows = []
    for year in start_years:
        start = pd.Timestamp(f"{year - 1}-12-31")
        window = monthly.loc[start:end]
        row: dict[str, object] = {"start": year}
        for name, column in LEVELS.items():
            row[f"{name}_value"] = amount * window[column].iloc[-1] / window[column].iloc[0]
            row[f"{name}_cagr"] = cagr(window[column])
        rows.append(row)
    return pd.DataFrame(rows).set_index("start")


def _basis_label(basis: pd.Series) -> str:
    kinds = set(basis.dropna())
    if kinds == {BASIS_CLOSE}:
        return "close"
    if kinds == {BASIS_AVERAGE}:
        return "averaged"
    return "mixed"
