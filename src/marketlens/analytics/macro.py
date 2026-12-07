"""Statistics for relating market returns to economic conditions.

Two kinds of question are kept apart throughout M5:

* *Contemporaneous*: how did the market behave while inflation was high, or
  during a recession? Macro values are dated by the period they describe.
* *Predictive*: did a value that was public at the time say anything about
  returns that came after? Macro values are dated by when they were
  published, and the forecasts are checked out of sample.

Neither kind of result says what caused what. A correlation between
inflation and returns is compatible with inflation hurting stocks, with both
responding to something else, or with chance.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

REGIME_NAMES = [
    "high inflation, high growth",
    "high inflation, low growth",
    "low inflation, high growth",
    "low inflation, low growth",
]


@dataclass(frozen=True)
class HacFit:
    """An OLS fit with Newey-West (HAC) standard errors."""

    params: pd.Series
    std_errors: pd.Series
    p_values: pd.Series
    r_squared: float
    observations: int
    lags: int


def hac_ols(y: pd.Series, x: pd.DataFrame | pd.Series, lags: int) -> HacFit:
    """Regress ``y`` on ``x`` plus a constant, with HAC standard errors.

    Rows with any missing value are dropped. Overlapping multi-month returns
    have autocorrelated errors by construction, which ordinary standard
    errors ignore; Newey-West errors with enough lags allow for it.
    """
    regressors = x.to_frame() if isinstance(x, pd.Series) else x
    frame = pd.concat([y.rename("_y"), regressors], axis=1, join="inner").dropna()
    model = sm.OLS(frame["_y"], sm.add_constant(frame.drop(columns="_y")))
    fit = model.fit(cov_type="HAC", cov_kwds={"maxlags": lags})
    return HacFit(
        params=fit.params,
        std_errors=fit.bse,
        p_values=fit.pvalues,
        r_squared=float(fit.rsquared),
        observations=int(fit.nobs),
        lags=lags,
    )


def hac_lags(horizon: int) -> int:
    """Newey-West lags for a ``horizon``-month overlapping return: 1.5 x horizon, at least 2."""
    return max(2, int(np.ceil(1.5 * horizon)))


def forward_excess_return(total_return: pd.Series, risk_free: pd.Series, months: int) -> pd.Series:
    """Log return over the T-bill rate from month-end *t* to *t + months*, stored at *t*.

    Stored at the decision date so that a predictor dated *t* lines up with
    the return that followed it. The last ``months`` values are missing.
    """
    joined = pd.concat([total_return, risk_free], axis=1, join="inner")
    excess = np.log1p(joined.iloc[:, 0]) - np.log1p(joined.iloc[:, 1])
    ahead = excess.rolling(months).sum().shift(-months)
    return ahead.rename(f"excess_{months}m")


def out_of_sample_forecasts(
    y: pd.Series, x: pd.Series, horizon: int, min_train: int = 240
) -> pd.DataFrame:
    """Expanding-window forecasts of ``y`` from ``x``, against the historical mean.

    At each month *t* the regression is fitted only on pairs whose outcome was
    already known at *t*: a ``horizon``-month return that starts at *s* is
    not complete until *s + horizon*, so training uses *s <= t - horizon*.
    Skipping that rule is one of the common ways overlapping-return studies
    leak future data. Forecasts start once ``min_train`` complete pairs exist.

    Returns columns ``actual``, ``model`` and ``benchmark`` (the training mean).
    """
    frame = pd.concat([y.rename("y"), x.rename("x")], axis=1, join="inner").dropna(subset=["x"])
    values_y = frame["y"].to_numpy()
    values_x = frame["x"].to_numpy()
    rows = []
    for t in range(len(frame)):
        last_known = t - horizon  # the latest start whose outcome is complete at t
        if last_known + 1 < min_train or np.isnan(values_y[t]):
            continue
        train_y = values_y[: last_known + 1]
        train_x = values_x[: last_known + 1]
        keep = ~np.isnan(train_y)
        if keep.sum() < min_train:
            continue
        slope, intercept = np.polyfit(train_x[keep], train_y[keep], 1)
        rows.append(
            {
                "date": frame.index[t],
                "actual": values_y[t],
                "model": intercept + slope * values_x[t],
                "benchmark": train_y[keep].mean(),
            }
        )
    return pd.DataFrame(rows).set_index("date")


def out_of_sample_r2(forecasts: pd.DataFrame) -> float:
    """Campbell-Thompson R-squared: 1 - SSE(model) / SSE(historical mean).

    Positive means the predictor beat the historical average out of sample;
    negative means an investor would have done better ignoring it.
    """
    model_error = ((forecasts["actual"] - forecasts["model"]) ** 2).sum()
    benchmark_error = ((forecasts["actual"] - forecasts["benchmark"]) ** 2).sum()
    return float(1.0 - model_error / benchmark_error)


def clark_west(forecasts: pd.DataFrame, lags: int) -> float:
    """One-sided p-value of the Clark-West test that the model beats the mean.

    The plain comparison of squared errors is biased against the larger model
    when the benchmark is nested inside it; Clark and West (2007) add back
    the noise from estimating the extra parameter. HAC errors handle the
    overlap in multi-month forecasts.
    """
    actual, model, benchmark = (forecasts[c] for c in ("actual", "model", "benchmark"))
    adjusted = (actual - benchmark) ** 2 - ((actual - model) ** 2 - (benchmark - model) ** 2)
    fit = sm.OLS(adjusted.to_numpy(), np.ones(len(adjusted))).fit(
        cov_type="HAC", cov_kwds={"maxlags": lags}
    )
    return float(stats.norm.sf(fit.tvalues[0]))


def expanding_median(values: pd.Series, min_periods: int = 120) -> pd.Series:
    """Median of every value up to and including each date: a threshold known in real time."""
    return values.expanding(min_periods=min_periods).median()


def regime_labels(
    inflation: pd.Series,
    growth: pd.Series,
    inflation_threshold: float | pd.Series,
    growth_threshold: float | pd.Series,
) -> pd.Series:
    """One of the four ``REGIME_NAMES`` per date; missing where an input is missing.

    Values above the threshold count as high. Thresholds are a number (a
    full-sample median, for description) or a series aligned with the inputs
    (an expanding median, for anything used in real time).
    """
    frame = pd.DataFrame({"inflation": inflation, "growth": growth})
    frame["inflation_threshold"] = inflation_threshold
    frame["growth_threshold"] = growth_threshold
    frame = frame.dropna()
    high_inflation = frame["inflation"] > frame["inflation_threshold"]
    high_growth = frame["growth"] > frame["growth_threshold"]
    names = np.select(
        [high_inflation & high_growth, high_inflation, high_growth],
        REGIME_NAMES[:3],
        default=REGIME_NAMES[3],
    )
    return pd.Series(names, index=frame.index, name="regime")


def compare_groups(
    returns: pd.Series, labels: pd.Series, order: list, lags: int = 12, periods_per_year: int = 12
) -> pd.DataFrame:
    """Annualised mean and volatility per group, each tested against all other groups.

    ``difference_p`` comes from regressing returns on a dummy for the group
    with HAC errors. Economic regimes last for years, so months inside one are
    not independent draws, and a plain t-test would overstate the evidence.
    ``annual_mean_se`` is the HAC standard error of the group's own mean.
    """
    frame = pd.concat([returns.rename("r"), labels.rename("g")], axis=1, join="inner").dropna()
    rows = []
    for name in order:
        inside = frame["g"] == name
        if not inside.any():
            continue
        group = frame.loc[inside, "r"]
        fit = hac_ols(frame["r"], inside.astype(float).rename("dummy"), lags)
        own = sm.OLS(group.to_numpy(), np.ones(len(group))).fit(
            cov_type="HAC", cov_kwds={"maxlags": lags}
        )
        rows.append(
            {
                "group": name,
                "months": int(inside.sum()),
                "share_of_time": float(inside.mean()),
                "annual_mean": group.mean() * periods_per_year,
                "annual_mean_se": float(own.bse[0]) * periods_per_year,
                "annual_volatility": group.std() * np.sqrt(periods_per_year),
                "hit_rate": float((group > 0).mean()),
                "difference_vs_rest": fit.params["dummy"] * periods_per_year,
                "difference_p": float(fit.p_values["dummy"]),
            }
        )
    return pd.DataFrame(rows).set_index("group")


def correlation(x: pd.Series, y: pd.Series) -> dict[str, float | int]:
    """Pearson and Spearman correlation of two series on their common dates."""
    frame = pd.concat([x.rename("x"), y.rename("y")], axis=1, join="inner").dropna()
    pearson = stats.pearsonr(frame["x"], frame["y"])
    spearman = stats.spearmanr(frame["x"], frame["y"])
    return {
        "observations": len(frame),
        "pearson": float(pearson.statistic),
        "pearson_p": float(pearson.pvalue),
        "spearman": float(spearman.statistic),
        "spearman_p": float(spearman.pvalue),
    }


def episodes(flags: pd.Series) -> pd.DataFrame:
    """Start and end of each run of 1s in a 0/1 series (e.g. NBER recession months).

    A run that is already under way at the first date or still going at the
    last is kept, with ``complete`` set to False.
    """
    on = flags.fillna(0).astype(int).to_numpy()
    dates = pd.DatetimeIndex(flags.index)
    edges = np.diff(np.concatenate([[0], on, [0]]))
    starts, ends = np.flatnonzero(edges == 1), np.flatnonzero(edges == -1) - 1
    return pd.DataFrame(
        {
            "start": dates[starts],
            "end": dates[ends],
            "months": ends - starts + 1,
            "complete": (starts > 0) & (ends < len(on) - 1),
        }
    )


def event_paths(
    levels: pd.Series, events: pd.DatetimeIndex, before: int, after: int
) -> pd.DataFrame:
    """Index level relative to each event month, for months ``-before`` to ``+after``.

    One column per event, one row per offset; 1.0 at offset 0. Offsets that
    fall outside the data are missing.
    """
    positions = levels.index.get_indexer(events)
    if (positions < 0).any():
        raise ValueError("every event must be a date in the level series")
    values = levels.to_numpy()
    offsets = np.arange(-before, after + 1)
    paths = {}
    for event, position in zip(events, positions, strict=True):
        index = position + offsets
        inside = (index >= 0) & (index < len(values))
        path = np.full(len(offsets), np.nan)
        path[inside] = values[index[inside]] / values[position]
        paths[event] = path
    return pd.DataFrame(paths, index=pd.Index(offsets, name="months_from_event"))
