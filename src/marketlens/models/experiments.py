"""Milestone 6: can models forecast the market better than simple rules?

Three forecasting tasks, all scored out of sample from January 1975 with the
walk-forward harness (yearly refits, purge equal to the label horizon,
hyperparameters chosen inside each training window):

* ``up``: will next month's total return beat the T-bill? (1 month)
* ``drawdown``: will the market close 10% or more below today's level at
  some point in the next 12 months? (12 months)
* ``volatility``: next month's realised volatility. (1 month)

Each has two model families, a regularised linear model and gradient-boosted
trees, against baselines that need no model. A fourth task, K-Means regimes,
is descriptive and lives in ``clustering``.

The first test month is fixed so every task and baseline is scored on the
same months. Features start in April 1953, so the first training window has
about 20 years of data.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import StandardScaler

from marketlens.analytics.macro import compare_groups, hac_lags
from marketlens.analytics.seasonality import adjust
from marketlens.data import ProcessedData
from marketlens.models import baselines, clustering, evaluation
from marketlens.models.features import FEATURES, build_features
from marketlens.models.labels import build_labels
from marketlens.models.walkforward import Candidate, WalkForwardResult, walk_forward

FIRST_TEST = pd.Timestamp("1975-01-31")
CLASSIFICATION_TASKS = {"up": 1, "drawdown": 12}  # label -> horizon in months
BOOTSTRAP_BLOCK = {1: 12, 12: 24}  # months per bootstrap block, by horizon


def _boosting_grid(model: type) -> list[Candidate]:
    # Shallow, slow-learning trees with large leaves: a few hundred months of
    # noisy data cannot support anything deeper.
    return [
        Candidate(
            f"depth {depth}, rate {rate}",
            model(
                max_depth=depth,
                learning_rate=rate,
                max_iter=150,
                min_samples_leaf=40,
                l2_regularization=1.0,
                random_state=0,
            ),
        )
        for depth in (2, 3)
        for rate in (0.03, 0.1)
    ]


def classifier_families() -> dict[str, list[Candidate]]:
    return {
        "logistic": [
            Candidate(f"C={c}", make_pipeline(StandardScaler(), LogisticRegression(C=c)))
            for c in (0.01, 0.1, 1.0)
        ],
        "boosting": _boosting_grid(HistGradientBoostingClassifier),
    }


def regressor_families() -> dict[str, list[Candidate]]:
    return {
        "linear": [
            Candidate(f"alpha={a}", make_pipeline(StandardScaler(), Ridge(alpha=a)))
            for a in (1.0, 10.0, 100.0)
        ],
        "boosting": _boosting_grid(HistGradientBoostingRegressor),
    }


def dataset(data: ProcessedData) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Features (from April 1953) and labels (from January 1928) on month-ends."""
    features = build_features(data.daily, data.monthly, data.macro_available)
    labels = build_labels(data.daily, data.monthly, data.macro)
    return features, labels


def _by_block(result: WalkForwardResult, column: str) -> pd.Series:
    """A refit-level value (e.g. the training base rate) repeated over its block's months."""
    refits = result.refits[column]
    dates = pd.DatetimeIndex(result.predictions.index)
    position = refits.index.searchsorted(dates, side="right") - 1
    return pd.Series(refits.to_numpy()[position], index=dates)


@dataclass
class ClassificationResult:
    predictions: pd.DataFrame  # outcome, base rate, each model, threshold
    scores: pd.DataFrame  # one row per forecast
    comparisons: pd.DataFrame  # Diebold-Mariano on Brier loss, model vs base rate
    calibration: dict[str, pd.DataFrame]
    refits: dict[str, pd.DataFrame]
    coefficients: pd.DataFrame  # standardised logistic coefficients per refit


def classification(
    features: pd.DataFrame, labels: pd.DataFrame, label: str, n_boot: int = 1000
) -> ClassificationResult:
    horizon = CLASSIFICATION_TASKS[label]
    fits = {
        family: walk_forward(features, labels[label], candidates, horizon, FIRST_TEST)
        for family, candidates in classifier_families().items()
    }
    test_dates = fits["logistic"].predictions.index
    base_rate = baselines.expanding_base_rate(labels[label].dropna(), horizon)
    predictions = pd.DataFrame(
        {
            "outcome": labels[label].reindex(test_dates),
            "base_rate": base_rate.reindex(test_dates),
            **{family: fit.predictions for family, fit in fits.items()},
            "threshold": _by_block(fits["logistic"], "training_mean"),
        }
    )
    scored = predictions.dropna(subset=["outcome"])
    forecasts = ["base_rate", *fits]
    block = BOOTSTRAP_BLOCK[horizon]

    rows = []
    for name in forecasts:
        p = scored[name]
        row: dict = {"forecast": name, **evaluation.classification_scores(scored["outcome"], p)}
        row["brier_skill"] = evaluation.brier_skill(scored["outcome"], p, scored["base_rate"])
        row["accuracy"] = float(((p > 0.5) == scored["outcome"].astype(bool)).mean())
        if name == "base_rate":
            # A slowly drifting average carries no month-to-month ranking, so
            # its AUC says nothing about skill (it only tracks the drift).
            row["auc"] = row["pr_auc"] = np.nan
        else:
            row.update(evaluation.flag_scores(scored["outcome"], p, scored["threshold"]))
            row.update(_score_intervals(scored, name, block, n_boot))
        rows.append(row)
    share = scored["outcome"].mean()
    rows.append({"forecast": "majority_outcome", "accuracy": float(max(share, 1 - share))})
    scores = pd.DataFrame(rows).set_index("forecast")

    brier_loss = {name: (scored[name] - scored["outcome"]) ** 2 for name in forecasts}
    comparisons = pd.DataFrame(
        [
            {
                "model": family,
                "benchmark": "base_rate",
                **evaluation.diebold_mariano(
                    brier_loss[family], brier_loss["base_rate"], hac_lags(horizon)
                ),
            }
            for family in fits
        ]
    )
    calibration = {
        name: evaluation.calibration(scored["outcome"], scored[name]) for name in forecasts
    }
    coefficients = pd.DataFrame(
        {refit: _logistic(model).coef_[0] for refit, model in fits["logistic"].models.items()},
        index=FEATURES,
    ).T.rename_axis("refit")
    return ClassificationResult(
        predictions=predictions,
        scores=scores,
        comparisons=comparisons,
        calibration=calibration,
        refits={family: fit.refits for family, fit in fits.items()},
        coefficients=coefficients,
    )


def _score_intervals(scored: pd.DataFrame, name: str, block: int, n_boot: int) -> dict[str, float]:
    """Block-bootstrap intervals for a model's AUC and Brier skill."""
    frame = scored[["outcome", name, "base_rate"]].set_axis(
        ["outcome", "forecast", "base_rate"], axis=1
    )

    def auc(sample: pd.DataFrame) -> float:
        return evaluation.classification_scores(sample["outcome"], sample["forecast"])["auc"]

    def skill(sample: pd.DataFrame) -> float:
        return evaluation.brier_skill(sample["outcome"], sample["forecast"], sample["base_rate"])

    auc_low, auc_high = evaluation.block_bootstrap(frame, auc, block, n_boot)
    skill_low, skill_high = evaluation.block_bootstrap(frame, skill, block, n_boot)
    return {
        "auc_low": auc_low,
        "auc_high": auc_high,
        "brier_skill_low": skill_low,
        "brier_skill_high": skill_high,
    }


def _logistic(model: object) -> LogisticRegression:
    assert isinstance(model, Pipeline)
    return model[-1]


@dataclass
class VolatilityResult:
    predictions: pd.DataFrame  # realised and every forecast, as annualised volatility
    scores: pd.DataFrame
    comparisons: pd.DataFrame  # Diebold-Mariano on QLIKE, each model vs each baseline
    refits: dict[str, pd.DataFrame]


VOLATILITY_BASELINES = ["last_month", "ewma", "garch"]


def volatility(
    data: ProcessedData, features: pd.DataFrame, labels: pd.DataFrame, n_boot: int = 1000
) -> VolatilityResult:
    """Models forecast log volatility; forecasts are turned back into volatility.

    If log volatility is normal with mean m and variance s^2, the expected
    variance is exp(2m + 2s^2), so the model's volatility forecast is
    exp(m + s^2), with s^2 taken from the validation errors at each refit.
    Without that correction a log model systematically under-forecasts
    variance, which QLIKE punishes.
    """
    target = labels["log_volatility_next"]
    fits = {
        family: walk_forward(features, target, candidates, 1, FIRST_TEST)
        for family, candidates in regressor_families().items()
    }
    test_dates = pd.DatetimeIndex(fits["linear"].predictions.index)
    month_ends = pd.DatetimeIndex(labels.index)
    returns = data.daily["price_return"]
    predictions = pd.DataFrame(
        {
            "realized": np.exp(target.reindex(test_dates)),
            "last_month": np.exp(features["volatility_1m"].reindex(test_dates)),
            "ewma": baselines.ewma_volatility(returns).reindex(test_dates),
            "garch": baselines.garch_volatility(returns, month_ends, FIRST_TEST).reindex(
                test_dates
            ),
            **{
                family: np.exp(fit.predictions + _by_block(fit, "validation_error_variance"))
                for family, fit in fits.items()
            },
        }
    )
    scored = predictions.dropna(subset=["realized"])
    forecasts = [*VOLATILITY_BASELINES, *fits]
    losses = {name: evaluation.qlike(scored["realized"], scored[name]) for name in forecasts}
    log_realized = np.log(scored["realized"])

    rows = []
    for name in forecasts:
        log_forecast = np.log(scored[name])
        frame = pd.DataFrame({"loss": losses[name]})
        low, high = evaluation.block_bootstrap(frame, lambda f: float(f["loss"].mean()), 12, n_boot)
        rows.append(
            {
                "forecast": name,
                "qlike": float(losses[name].mean()),
                "qlike_low": low,
                "qlike_high": high,
                "rmse_log": float(np.sqrt(np.mean((log_forecast - log_realized) ** 2))),
                "r2_log": float(np.corrcoef(log_forecast, log_realized)[0, 1] ** 2),
                "mean_ratio": float((scored[name] / scored["realized"]).mean()),
            }
        )
    scores = pd.DataFrame(rows).set_index("forecast")
    comparisons = pd.DataFrame(
        [
            {
                "model": family,
                "benchmark": baseline,
                **evaluation.diebold_mariano(losses[family], losses[baseline], hac_lags(1)),
            }
            for family in fits
            for baseline in VOLATILITY_BASELINES
        ]
    )
    return VolatilityResult(
        predictions=predictions,
        scores=scores,
        comparisons=comparisons,
        refits={family: fit.refits for family, fit in fits.items()},
    )


def comparison_register(tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Every model-versus-baseline test in one table, BH-adjusted across all of them."""
    register = pd.concat(
        [table.assign(task=task) for task, table in tables.items()], ignore_index=True
    )
    register["dm_p_adjusted"] = adjust(register["dm_p"])
    return register[
        ["task", "model", "benchmark", "mean_improvement", "dm_statistic", "dm_p", "dm_p_adjusted"]
    ]


CLUSTER_COUNT = 3
STABILITY_ENDS = [pd.Timestamp(f"{year}-12-31") for year in (1975, 1985, 1995, 2005, 2015)]


@dataclass
class ClusterResult:
    labels: pd.Series  # cluster 1..k per month, numbered by average inflation
    silhouettes: pd.Series
    stability: pd.DataFrame  # adjusted Rand index by cluster count: seeds and earlier windows
    profile: pd.DataFrame  # average features per cluster
    outcomes: pd.DataFrame  # what followed: next-month excess return, volatility, drawdowns


def regimes(features: pd.DataFrame, labels: pd.DataFrame) -> ClusterResult:
    """K-Means regimes on economic and market features, and what followed each one.

    Three clusters: the silhouette is highest at two (0.30) and nearly as high
    at three (0.27), and three is the largest number whose clusters survive
    refitting on earlier data. The stability table shows two to five.
    """
    frame = features[clustering.CLUSTER_FEATURES]
    stability = pd.concat(
        {
            k: pd.concat(
                [
                    pd.Series({"seeds_min": clustering.seed_stability(frame, k).min()}),
                    clustering.window_stability(frame, k, STABILITY_ENDS)["adjusted_rand"].rename(
                        lambda end: f"to_{end:%Y}"
                    ),
                ]
            )
            for k in range(2, 6)
        },
        axis=1,
    ).T.rename_axis("clusters")
    model = clustering.fit_kmeans(frame, CLUSTER_COUNT)
    cluster = clustering.ordered_labels(frame, model, "inflation")
    order = sorted(cluster.unique())

    following = compare_groups(labels["excess_next_month"], cluster, order)
    following["mean_volatility_next"] = (
        np.exp(labels["log_volatility_next"]).groupby(cluster).mean().reindex(order)
    )
    following["share_drawdown_12m"] = labels["drawdown"].groupby(cluster).mean().reindex(order)
    following["difference_p_adjusted"] = adjust(following["difference_p"])
    return ClusterResult(
        labels=cluster,
        silhouettes=clustering.silhouettes(frame),
        stability=stability,
        profile=clustering.profile(frame, cluster),
        outcomes=following.rename_axis("cluster"),
    )


TEST_HALVES = [("1975", "2000"), ("2001", "2026")]


def classification_by_period(result: ClassificationResult) -> pd.DataFrame:
    """AUC and Brier skill of each model within each half of the test period."""
    scored = result.predictions.dropna(subset=["outcome"])
    rows = []
    for first, last in TEST_HALVES:
        part = scored.loc[first:last]
        for model in result.refits:
            rows.append(
                {
                    "period": f"{first}-{last}",
                    "model": model,
                    "months": len(part),
                    "event_rate": float(part["outcome"].mean()),
                    "auc": evaluation.classification_scores(part["outcome"], part[model])["auc"],
                    "brier_skill": evaluation.brier_skill(
                        part["outcome"], part[model], part["base_rate"]
                    ),
                }
            )
    return pd.DataFrame(rows)


def volatility_by_period(result: VolatilityResult) -> pd.DataFrame:
    """Average QLIKE of every forecast within each half of the test period."""
    scored = result.predictions.dropna(subset=["realized"])
    forecasts = [*VOLATILITY_BASELINES, *result.refits]
    rows = []
    for first, last in TEST_HALVES:
        part = scored.loc[first:last]
        losses = {
            name: float(evaluation.qlike(part["realized"], part[name]).mean()) for name in forecasts
        }
        rows.append({"period": f"{first}-{last}", "months": len(part), **losses})
    return pd.DataFrame(rows).set_index("period")
