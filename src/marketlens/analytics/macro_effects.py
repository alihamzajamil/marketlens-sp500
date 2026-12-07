"""Milestone 5 tables: the stock market against inflation, rates, jobs, growth and recessions.

Data choices, and why:

* Market returns are monthly total returns from January 1928 (month-end
  closes), and calendar-year returns for the annual comparisons. Real returns
  are deflated by CPI-U.
* *Contemporaneous* work uses ``data.macro``, dated by the period each value
  describes. Quarterly GDP growth is spread over the three months of its
  quarter.
* *Predictive* work uses ``data.macro_available``, dated by when each value
  was published (lags in ``config/sources.toml``). Forward returns are log
  returns over the T-bill rate.
* NBER recession dates are announced months after the fact, so they appear
  only in descriptive tables, never as a predictor.
* Regimes split inflation and growth at their median. The descriptive version
  uses the full-sample median, which is only known with hindsight; the
  real-time version uses the median of the data published so far.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
import pandas as pd

from marketlens.analytics import performance as perf
from marketlens.analytics.macro import (
    REGIME_NAMES,
    clark_west,
    compare_groups,
    correlation,
    episodes,
    event_paths,
    expanding_median,
    forward_excess_return,
    hac_lags,
    hac_ols,
    out_of_sample_forecasts,
    out_of_sample_r2,
    regime_labels,
)
from marketlens.analytics.risk import monthly_risk_free
from marketlens.analytics.seasonality import adjust, realized_volatility
from marketlens.data import ProcessedData

# Changes and growth rates are in percentage points so slopes read "per point".
ANNUAL_DRIVERS = {
    "inflation": "Inflation (Dec to Dec)",
    "gdp_growth": "Real GDP growth (Q4 to Q4)",
    "ip_growth": "Industrial production growth",
    "unemployment_change": "Change in unemployment rate",
    "tbill_change": "Change in 3-month T-bill yield",
    "fed_funds_change": "Change in fed funds rate",
    "treasury_10y_change": "Change in 10-year Treasury yield",
}
# Band edges and names; inflation bands include their upper edge, VIX bands their lower.
INFLATION_BANDS = ([-np.inf, 0, 2, 4, 6, np.inf], ["below 0%", "0-2%", "2-4%", "4-6%", "above 6%"])
VIX_BANDS = ([0, 15, 20, 30, np.inf], ["below 15", "15-20", "20-30", "30 and above"])
REGIME_GROWTH = {
    "gdp": ("gdp_growth", "Real GDP growth, 1948 onward"),
    "ip": ("ip_growth", "Industrial production growth, 1928 onward"),
}
HORIZONS = [1, 12]
RATE_DIRECTION = ["rising", "roughly flat", "falling"]


def market_returns(data: ProcessedData) -> pd.DataFrame:
    """Monthly total, real and excess returns from January 1928."""
    primary = perf.primary_period(data.monthly)
    monthly = data.monthly.loc[primary.start : primary.end]
    frame = monthly[["total_return", "real_total_return"]].iloc[1:]
    frame.columns = ["total", "real"]
    risk_free = monthly_risk_free(data.macro["tbill_3m"]).reindex(frame.index)
    frame["risk_free"] = risk_free
    frame["excess"] = frame["total"] - risk_free
    return frame


def annual_panel(data: ProcessedData) -> pd.DataFrame:
    """Calendar-year returns next to the same year's economic data."""
    primary = perf.primary_period(data.monthly)
    years = perf.calendar_years(data, primary)
    macro = data.macro
    december = macro[pd.DatetimeIndex(macro.index).month == 12]
    december.index = pd.DatetimeIndex(december.index).year

    panel = pd.DataFrame(
        {
            "total_return": years["total"],
            "real_return": years["real"],
            "inflation": december["inflation_yoy"] * 100,
            "gdp_growth": december["real_gdp_growth_yoy"] * 100,
            "ip_growth": december["industrial_production_yoy"] * 100,
            "unemployment_change": december["unemployment_rate"].diff(),
            "tbill_change": december["tbill_3m"].diff(),
            "fed_funds_change": december["fed_funds_rate"].diff(),
            "treasury_10y_change": december["treasury_10y"].diff(),
        }
    ).loc[years.index]
    recession = macro["nber_recession"].groupby(pd.DatetimeIndex(macro.index).year).sum()
    panel["recession_months"] = recession.reindex(panel.index).astype(int)
    panel.index.name = "year"
    return panel


def annual_correlations(panel: pd.DataFrame) -> pd.DataFrame:
    """Correlation of each year's real (and nominal) return with that year's economy."""
    rows = []
    for column, label in ANNUAL_DRIVERS.items():
        real = correlation(panel[column], panel["real_return"])
        nominal = correlation(panel[column], panel["total_return"])
        rows.append(
            {
                "driver": label,
                "first_year": int(panel[column].dropna().index[0]),
                "years": real["observations"],
                "pearson_real": real["pearson"],
                "pearson_real_p": real["pearson_p"],
                "spearman_real": real["spearman"],
                "spearman_real_p": real["spearman_p"],
                "pearson_nominal": nominal["pearson"],
                "pearson_nominal_p": nominal["pearson_p"],
            }
        )
    return pd.DataFrame(rows).set_index("driver")


def inflation_band_labels(inflation: pd.Series) -> pd.Series:
    edges, names = INFLATION_BANDS
    return pd.Series(pd.cut(inflation, edges, labels=names), index=inflation.index).astype(object)


def inflation_bands(panel: pd.DataFrame) -> pd.DataFrame:
    """Calendar-year returns grouped by that year's inflation."""
    frame = panel.assign(band=inflation_band_labels(panel["inflation"]))
    grouped = frame.groupby("band")
    table = pd.DataFrame(
        {
            "years": grouped.size(),
            "mean_total": grouped["total_return"].mean(),
            "mean_real": grouped["real_return"].mean(),
            "median_real": grouped["real_return"].median(),
            "share_real_negative": grouped["real_return"].apply(lambda v: (v < 0).mean()),
            "worst_real": grouped["real_return"].min(),
        }
    ).reindex(INFLATION_BANDS[1])
    table.index.name = "inflation"
    return table


def monthly_panel(data: ProcessedData) -> pd.DataFrame:
    """Monthly returns and realised volatility next to that month's economic data."""
    returns = market_returns(data)
    macro = data.macro.reindex(returns.index)
    # A quarter's GDP growth describes all three of its months.
    gdp = data.macro["real_gdp_growth_yoy"].bfill(limit=2).reindex(returns.index)
    panel = returns.assign(
        inflation=macro["inflation_yoy"] * 100,
        gdp_growth=gdp * 100,
        ip_growth=macro["industrial_production_yoy"] * 100,
        recession=macro["nber_recession"],
        realized_volatility=realized_volatility(data.daily["price_return"]).reindex(returns.index),
    )
    return panel


def regimes(panel: pd.DataFrame, growth: str) -> tuple[pd.Series, dict[str, float]]:
    """Hindsight regime labels: each measure split at its median over the sample used."""
    column, _ = REGIME_GROWTH[growth]
    both = panel[["inflation", column]].dropna()
    thresholds = {
        "inflation": float(both["inflation"].median()),
        "growth": float(both[column].median()),
    }
    labels = regime_labels(
        both["inflation"], both[column], thresholds["inflation"], thresholds["growth"]
    )
    return labels, thresholds


def regime_table(panel: pd.DataFrame, labels: pd.Series) -> pd.DataFrame:
    """Returns and volatility in each regime, real returns tested against the other regimes."""
    real = compare_groups(panel["real"], labels, REGIME_NAMES)
    nominal = compare_groups(panel["total"], labels, REGIME_NAMES)
    volatility = panel["realized_volatility"].groupby(labels).median().reindex(real.index)
    return pd.DataFrame(
        {
            "months": real["months"],
            "share_of_time": real["share_of_time"],
            "annual_mean_nominal": nominal["annual_mean"],
            "annual_mean_real": real["annual_mean"],
            "annual_mean_real_se": real["annual_mean_se"],
            "real_difference_vs_rest": real["difference_vs_rest"],
            "real_difference_p": real["difference_p"],
            "real_difference_p_adjusted": adjust(real["difference_p"]),
            "real_hit_rate": real["hit_rate"],
            "annual_volatility": real["annual_volatility"],
            "median_realized_volatility": volatility,
        }
    ).rename_axis("regime")


def realtime_regimes(data: ProcessedData, panel: pd.DataFrame) -> tuple[pd.DataFrame, float]:
    """Regimes as they could have been identified at the time, and the month that followed.

    Inflation and GDP growth are taken as published (CPI a month late, GDP
    two months after the quarter) and split at the median of everything
    published so far. The returned table describes the *next* month's real
    return; the float is the share of months whose real-time label matched
    the hindsight one.
    """
    available = data.macro_available
    inflation = available["inflation_yoy"] * 100
    growth = available["real_gdp_growth_yoy"] * 100
    labels = regime_labels(
        inflation, growth, expanding_median(inflation.dropna()), expanding_median(growth.dropna())
    )
    labels = labels.loc[panel.index[0] :]
    following = panel["real"].shift(-1)
    table = compare_groups(following, labels, REGIME_NAMES)
    table["difference_p_adjusted"] = adjust(table["difference_p"])

    hindsight, _ = regimes(panel, "gdp")
    both = pd.concat([labels.rename("now"), hindsight.rename("later")], axis=1).dropna()
    return table.rename_axis("regime"), float((both["now"] == both["later"]).mean())


def recession_table(data: ProcessedData) -> pd.DataFrame:
    """Each NBER recession since 1928 and what the stock market did around it.

    ``return_during`` runs from the month-end before the first recession month
    to the last one. ``market_peak`` is the highest month-end in the two years
    before the recession (not the all-time high, which for 1937 would be
    1929), and the market's low is searched from the month before the
    recession to twelve months after it ended.
    """
    primary = perf.primary_period(data.monthly)
    levels = data.monthly.loc[primary.start : primary.end, ["tr_index", "real_tr_index"]]
    flags = data.macro["nber_recession"].loc[levels.index[1] : levels.index[-1]]
    rows = []
    for spell in episodes(flags).to_dict("records"):
        start, end = pd.Timestamp(spell["start"]), pd.Timestamp(spell["end"])
        before = _month_before(levels.index, start)
        window = levels["tr_index"].loc[start - pd.DateOffset(months=24) : before]
        peak = pd.Timestamp(window.index[int(window.argmax())])
        search = levels["tr_index"].loc[before : end + pd.DateOffset(months=12)]
        low = pd.Timestamp(search.index[int(search.argmin())])
        growth = levels.loc[end] / levels.loc[before] - 1
        rows.append(
            {
                "start": start,
                "end": end,
                "months": spell["months"],
                "return_during": growth["tr_index"],
                "real_return_during": growth["real_tr_index"],
                "market_peak": peak,
                "peak_months_before_start": _months_between(peak, start),
                "market_low": low,
                "low_months_from_end": _months_between(end, low),  # negative: before the end
                "decline_to_low": search.min() / window.max() - 1,
            }
        )
    return pd.DataFrame(rows)


def _months_between(first: pd.Timestamp, second: pd.Timestamp) -> int:
    return (second.year - first.year) * 12 + (second.month - first.month)


def _month_before(index: pd.Index, date: pd.Timestamp) -> pd.Timestamp:
    position = int(index.get_indexer(pd.DatetimeIndex([date]))[0])
    return pd.Timestamp(index[position - 1])


def recession_paths(data: ProcessedData, before: int = 12, after: int = 24) -> pd.DataFrame:
    """Total-return index around each recession start, relative to the month before it."""
    primary = perf.primary_period(data.monthly)
    levels = data.monthly.loc[primary.start : primary.end, "tr_index"]
    starts = recession_table(data)["start"]
    anchors = pd.DatetimeIndex([_month_before(levels.index, s) for s in starts])
    paths = event_paths(levels, anchors, before, after)
    paths.columns = [f"{s:%Y-%m}" for s in starts]
    return paths


def recession_months(panel: pd.DataFrame) -> pd.DataFrame:
    labels = panel["recession"].map({0.0: "expansion", 1.0: "recession"})
    table = compare_groups(panel["real"], labels, ["expansion", "recession"])
    table["median_realized_volatility"] = (
        panel["realized_volatility"].groupby(labels).median().reindex(table.index)
    )
    return table.rename_axis("state")


def rate_direction(data: ProcessedData, panel: pd.DataFrame, band: float = 0.5) -> pd.DataFrame:
    """Next month's real return after the fed funds rate rose, fell or held over a year.

    The 12-month change is known at each month-end (rates have no publication
    lag), so this is a comparison an investor could have made at the time.
    """
    change = data.macro["fed_funds_rate"].diff(12).reindex(panel.index)
    labels = pd.Series(
        np.select([change > band, change < -band], ["rising", "falling"], default="roughly flat"),
        index=panel.index,
    ).where(change.notna())
    table = compare_groups(panel["real"].shift(-1), labels, RATE_DIRECTION)
    table["difference_p_adjusted"] = adjust(table["difference_p"])
    return table.rename_axis("fed funds over the past year")


def yield_curve_inversions(data: ProcessedData) -> pd.DataFrame:
    """Each spell of a negative 10-year minus 3-month spread, and what followed."""
    spread = data.macro["term_spread_10y3m"].dropna()
    inverted = episodes((spread < 0).astype(int))
    recessions = episodes(data.macro["nber_recession"])
    primary = perf.primary_period(data.monthly)
    levels = data.monthly.loc[primary.start : primary.end, "real_tr_index"]
    rows = []
    for spell in inverted.to_dict("records"):
        start = pd.Timestamp(spell["start"])
        later = recessions.loc[recessions["start"] > start, "start"]
        lead = _months_between(start, pd.Timestamp(later.iloc[0])) if len(later) else None
        within = lead is not None and lead <= 24
        ahead = start + pd.offsets.MonthEnd(12)
        real_12m = levels.get(ahead, np.nan) / levels.loc[start] - 1
        rows.append(
            {
                "first_month": start,
                "months_inverted": spell["months"],
                "next_recession": pd.Timestamp(later.iloc[0]) if within else pd.NaT,
                "months_to_recession": lead if within else np.nan,
                "real_return_next_12m": real_12m,
            }
        )
    return pd.DataFrame(rows)


def stock_bond(data: ProcessedData, panel: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    """Correlation of monthly stock returns with the month's change in the 10-year yield.

    Returns a table by decade and the rolling five-year correlation.
    """
    change = data.macro["treasury_10y"].diff().reindex(panel.index)
    frame = pd.DataFrame({"stocks": panel["total"], "yield_change": change}).dropna()
    decade = pd.DatetimeIndex(frame.index).year // 10 * 10
    rows = []
    for start in np.unique(decade):
        part = frame[decade == start]
        result = correlation(part["yield_change"], part["stocks"])
        rows.append({"decade": f"{start}s", **result})
    rolling = frame["stocks"].rolling(60).corr(frame["yield_change"]).dropna()
    return pd.DataFrame(rows).set_index("decade"), rolling.rename("correlation")


def vix_monthly(data: ProcessedData) -> pd.DataFrame:
    """Month-end VIX against the next month's realised volatility and returns."""
    month_end = data.daily["vix_close"].dropna().resample("ME").last().dropna()
    realized = realized_volatility(data.daily["price_return"]) * 100
    returns = market_returns(data)
    frame = pd.DataFrame(
        {
            "vix": month_end,
            "realized_next_month": realized.shift(-1).reindex(month_end.index),
            "excess_next_12m": forward_excess_return(
                returns["total"], returns["risk_free"], 12
            ).reindex(month_end.index),
        }
    )
    return frame


def vix_summary(frame: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """How well VIX anticipated volatility, and what followed each VIX level."""
    pair = frame[["vix", "realized_next_month"]].dropna()
    fit = hac_ols(pair["realized_next_month"], pair["vix"], lags=hac_lags(1))
    forecast = pd.DataFrame(
        {
            "months": [len(pair)],
            "mean_vix": [pair["vix"].mean()],
            "mean_realized_next_month": [pair["realized_next_month"].mean()],
            "share_vix_above_realized": [(pair["vix"] > pair["realized_next_month"]).mean()],
            "correlation": [pair["vix"].corr(pair["realized_next_month"])],
            "slope": [fit.params["vix"]],
            "slope_p": [fit.p_values["vix"]],
            "r_squared": [fit.r_squared],
        }
    )
    edges, names = VIX_BANDS
    labels = pd.Series(pd.cut(frame["vix"], edges, labels=names, right=False), index=frame.index)
    grouped = frame.groupby(labels.astype(object))
    bands = pd.DataFrame(
        {
            "months": grouped.size(),
            "mean_realized_next_month": grouped["realized_next_month"].mean(),
            "mean_excess_next_12m": grouped["excess_next_12m"].mean(),
            "share_excess_next_12m_positive": grouped["excess_next_12m"].apply(
                lambda v: (v.dropna() > 0).mean()
            ),
        }
    ).reindex(names)
    bands.index.name = "month-end VIX"
    return forecast, bands


Predictor = Callable[[pd.DataFrame], pd.Series]

PREDICTORS: dict[str, tuple[str, Predictor]] = {
    "inflation": ("Inflation, year over year (%)", lambda m: m["inflation_yoy"] * 100),
    "tbill_3m": ("3-month T-bill yield (%)", lambda m: m["tbill_3m"]),
    "fed_funds": ("Fed funds rate (%)", lambda m: m["fed_funds_rate"]),
    "treasury_10y": ("10-year Treasury yield (%)", lambda m: m["treasury_10y"]),
    "term_spread": ("10-year minus 3-month spread (pp)", lambda m: m["term_spread_10y3m"]),
    "unemployment": ("Unemployment rate (%)", lambda m: m["unemployment_rate"]),
    "unemployment_change": (
        "Change in unemployment over 12 months (pp)",
        lambda m: m["unemployment_rate"].diff(12),
    ),
    "ip_growth": (
        "Industrial production growth (%)",
        lambda m: m["industrial_production_yoy"] * 100,
    ),
    "gdp_growth": ("Real GDP growth (%)", lambda m: m["real_gdp_growth_yoy"] * 100),
}


def predictive_regressions(
    data: ProcessedData, horizons: list[int] = HORIZONS, min_train: int = 240
) -> tuple[pd.DataFrame, dict[tuple[str, int], pd.DataFrame]]:
    """Each published macro value against the excess return that followed it.

    Per predictor and horizon: in-sample slope with HAC errors, the same
    regression on non-overlapping observations, and the out-of-sample R-squared
    against the historical mean with its Clark-West p-value. The second value
    returned holds every out-of-sample forecast, for plotting.
    """
    returns = market_returns(data)
    rows, forecasts = [], {}
    for key, (label, build) in PREDICTORS.items():
        predictor = build(data.macro_available).reindex(returns.index)
        for horizon in horizons:
            target = forward_excess_return(returns["total"], returns["risk_free"], horizon) * 100
            pair = pd.concat([target.rename("y"), predictor.rename("x")], axis=1).dropna()
            lags = hac_lags(horizon)
            fit = hac_ols(pair["y"], pair["x"], lags)
            separate = pair.iloc[::horizon]
            # One observation per horizon, so no overlap; White errors only.
            separate_fit = hac_ols(separate["y"], separate["x"], lags=0)
            oos = out_of_sample_forecasts(target, predictor, horizon, min_train)
            forecasts[(key, horizon)] = oos
            rows.append(
                {
                    "predictor": label,
                    "horizon_months": horizon,
                    "first_month": pair.index[0],
                    "observations": fit.observations,
                    "slope": fit.params["x"],
                    "slope_p": fit.p_values["x"],
                    "r_squared": fit.r_squared,
                    "slope_p_nonoverlapping": (
                        separate_fit.p_values["x"] if horizon > 1 else np.nan
                    ),
                    "oos_first_month": oos.index[0],
                    "oos_r2": out_of_sample_r2(oos),
                    "clark_west_p": clark_west(oos, lags),
                }
            )
    table = pd.DataFrame(rows)
    # Nine predictors at two horizons: eighteen chances to find something.
    table["clark_west_p_adjusted"] = adjust(table["clark_west_p"])
    return table, forecasts
