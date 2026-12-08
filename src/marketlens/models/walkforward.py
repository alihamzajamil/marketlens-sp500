"""Expanding-window walk-forward evaluation with a purge equal to the label horizon.

The test period is cut into blocks (a calendar year by default). Before each
block the model is refitted on every earlier month whose label was already
known: a label dated *s* with a ``horizon``-month outcome is complete at
*s + horizon*, so a block starting at *T* trains on *s <= T - horizon*.
Without that purge a 12-month label would let the model see up to a year of
the test period.

Hyperparameters are chosen inside each training window. The last
``validation_months`` of the window are held out, with the same purge between
them and the rows used to fit, and the candidate with the lowest validation
loss is refitted on the whole window. Nothing from the test block is used.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, clone, is_classifier
from sklearn.metrics import log_loss, mean_squared_error


@dataclass(frozen=True)
class Candidate:
    """One hyperparameter setting of a model family."""

    name: str
    estimator: BaseEstimator


@dataclass
class WalkForwardResult:
    predictions: pd.Series  # one forecast per test month, including months with no outcome yet
    refits: pd.DataFrame  # one row per refit: training window, chosen candidate, validation loss
    models: dict[pd.Timestamp, BaseEstimator]  # the fitted model used for each block


def months_before(date: pd.Timestamp, months: int) -> pd.Timestamp:
    return date - pd.offsets.MonthEnd(months)


def predict(estimator: BaseEstimator, x: pd.DataFrame) -> np.ndarray:
    """Probability of the positive class for a classifier, the prediction otherwise."""
    if is_classifier(estimator):
        return estimator.predict_proba(x)[:, 1]  # type: ignore[attr-defined]
    return estimator.predict(x)  # type: ignore[attr-defined]


def validation_loss(estimator: BaseEstimator, y: pd.Series, prediction: np.ndarray) -> float:
    """Log loss for classifiers, mean squared error for regressors."""
    if is_classifier(estimator):
        return float(log_loss(y, np.clip(prediction, 1e-6, 1 - 1e-6), labels=[0, 1]))
    return float(mean_squared_error(y, prediction))


def select(
    candidates: list[Candidate],
    x: pd.DataFrame,
    y: pd.Series,
    horizon: int,
    validation_months: int = 60,
) -> tuple[Candidate, float, float]:
    """The candidate with the lowest loss on the last ``validation_months`` of a window.

    Returns the candidate, its validation loss and the variance of its
    validation errors (used to correct log-scale volatility forecasts).
    """
    if len(candidates) == 1:
        return candidates[0], np.nan, np.nan
    dates = pd.DatetimeIndex(x.index)
    first_validation = months_before(dates.max(), validation_months - 1)
    fit_rows = dates <= months_before(first_validation, horizon)
    validation_rows = dates >= first_validation
    scores = []
    for candidate in candidates:
        model = clone(candidate.estimator).fit(x[fit_rows], y[fit_rows])
        prediction = predict(model, x[validation_rows])
        loss = validation_loss(model, y[validation_rows], prediction)
        error_variance = float(np.var(y[validation_rows].to_numpy() - prediction))
        scores.append((loss, error_variance, candidate))
    loss, error_variance, best = min(scores, key=lambda score: score[0])
    return best, loss, error_variance


def walk_forward(
    x: pd.DataFrame,
    y: pd.Series,
    candidates: list[Candidate],
    horizon: int,
    first_test: pd.Timestamp,
    refit_every: int = 12,
    validation_months: int = 60,
) -> WalkForwardResult:
    """Out-of-sample forecasts for every month from ``first_test`` with complete features.

    ``x`` and ``y`` share a monthly month-end index; ``y`` may be missing
    (unknown outcomes are never trained on, but are still forecast).
    """
    x = x.dropna()
    y = y.reindex(x.index)
    dates = pd.DatetimeIndex(x.index)
    test_dates = dates[dates >= first_test]
    month_number = test_dates.year * 12 + test_dates.month
    block = (month_number - (first_test.year * 12 + first_test.month)) // refit_every

    predictions = []
    refits = []
    models: dict[pd.Timestamp, BaseEstimator] = {}
    for number in np.unique(block):
        block_dates = test_dates[block == number]
        start = months_before(first_test, -int(number) * refit_every)
        cutoff = months_before(start, horizon)
        train = (dates <= cutoff) & y.notna().to_numpy()
        x_train, y_train = x[train], y[train]
        chosen, loss, error_variance = select(
            candidates, x_train, y_train, horizon, validation_months
        )
        model = clone(chosen.estimator).fit(x_train, y_train)
        models[start] = model
        predictions.append(pd.Series(predict(model, x.loc[block_dates]), index=block_dates))
        refits.append(
            {
                "refit": start,
                "trained_through": x_train.index.max(),
                "training_months": len(x_train),
                "chosen": chosen.name,
                "validation_loss": loss,
                "validation_error_variance": error_variance,
                "training_mean": float(y_train.mean()),
            }
        )
    return WalkForwardResult(
        predictions=pd.concat(predictions).rename("prediction"),
        refits=pd.DataFrame(refits).set_index("refit"),
        models=models,
    )
