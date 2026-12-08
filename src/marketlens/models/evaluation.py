"""Scoring out-of-sample forecasts, with uncertainty that respects time order.

Monthly forecast errors are autocorrelated (volatility clusters, and a
12-month label overlaps its neighbours), so:

* metric intervals come from a circular block bootstrap of whole stretches of
  months, not of single months;
* forecast comparisons use the Diebold-Mariano test with Newey-West errors.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats
from sklearn.metrics import average_precision_score, brier_score_loss, log_loss, roc_auc_score

EPSILON = 1e-6


def classification_scores(outcome: pd.Series, probability: pd.Series) -> dict[str, float]:
    """AUC, PR-AUC, Brier score and log loss of probability forecasts."""
    y = outcome.to_numpy()
    p = probability.to_numpy()
    return {
        "auc": float(roc_auc_score(y, p)),
        "pr_auc": float(average_precision_score(y, p)),
        "brier": float(brier_score_loss(y, p)),
        # Clipped so that one confident miss cannot make the loss infinite.
        "log_loss": float(log_loss(y, np.clip(p, EPSILON, 1 - EPSILON), labels=[0, 1])),
    }


def brier_skill(outcome: pd.Series, probability: pd.Series, reference: pd.Series) -> float:
    """1 - Brier(forecast) / Brier(reference). Positive means better than the reference."""
    model = np.mean((probability.to_numpy() - outcome.to_numpy()) ** 2)
    benchmark = np.mean((reference.to_numpy() - outcome.to_numpy()) ** 2)
    return float(1 - model / benchmark)


def flag_scores(outcome: pd.Series, probability: pd.Series, threshold: pd.Series) -> dict:
    """Precision and recall when a month is flagged whenever the forecast exceeds ``threshold``.

    The threshold is set in-sample (the training base rate at each refit), so
    "flagged" means "riskier than usual" by the model's own past standard.
    """
    flagged = probability.to_numpy() > threshold.to_numpy()
    y = outcome.to_numpy().astype(bool)
    return {
        "share_flagged": float(flagged.mean()),
        "precision": float(y[flagged].mean()) if flagged.any() else np.nan,
        "recall": float(flagged[y].mean()) if y.any() else np.nan,
        "rate_when_not_flagged": float(y[~flagged].mean()) if (~flagged).any() else np.nan,
    }


def calibration(outcome: pd.Series, probability: pd.Series, bins: int = 5) -> pd.DataFrame:
    """Observed frequency against the average forecast, in bins of equal size."""
    frame = pd.DataFrame({"y": outcome.to_numpy(), "p": probability.to_numpy()})
    frame["bin"] = pd.qcut(frame["p"].rank(method="first"), bins, labels=False) + 1
    grouped = frame.groupby("bin")
    return pd.DataFrame(
        {
            "mean_forecast": grouped["p"].mean(),
            "observed_rate": grouped["y"].mean(),
            "months": grouped.size(),
        }
    )


def qlike(realized_volatility: pd.Series, forecast_volatility: pd.Series) -> pd.Series:
    """QLIKE loss on variances: robust to noise in the realised measure (Patton, 2011).

    Zero for a perfect forecast; it punishes forecasts that are too low more
    than forecasts that are too high.
    """
    ratio = (realized_volatility / forecast_volatility) ** 2
    return ratio - np.log(ratio) - 1


def diebold_mariano(loss_model: pd.Series, loss_benchmark: pd.Series, lags: int) -> dict:
    """Mean loss reduction of the model over the benchmark, and its two-sided p-value.

    Positive ``mean_improvement`` means the model's losses were lower. The
    t-statistic uses Newey-West errors with ``lags`` lags.
    """
    difference = (loss_benchmark - loss_model).dropna().to_numpy()
    fit = sm.OLS(difference, np.ones(len(difference))).fit(
        cov_type="HAC", cov_kwds={"maxlags": lags}
    )
    return {
        "mean_improvement": float(difference.mean()),
        "dm_statistic": float(fit.tvalues[0]),
        "dm_p": float(2 * stats.norm.sf(abs(fit.tvalues[0]))),
    }


def block_bootstrap(
    frame: pd.DataFrame,
    statistic: Callable[[pd.DataFrame], float],
    block: int,
    n_boot: int = 1000,
    level: float = 0.90,
    seed: int = 20261208,
) -> tuple[float, float]:
    """Percentile interval for ``statistic`` from a circular block bootstrap of rows.

    Rows are months in time order; each resample stitches blocks of
    ``block`` consecutive months together. Resamples where the statistic
    cannot be computed (an AUC with one class only) are skipped.
    """
    n = len(frame)
    n_blocks = -(-n // block)
    rng = np.random.default_rng(seed)
    offsets = np.arange(block)
    values = []
    for _ in range(n_boot):
        starts = rng.integers(0, n, n_blocks)
        rows = ((starts[:, None] + offsets) % n).ravel()[:n]
        try:
            values.append(statistic(frame.iloc[rows]))
        except ValueError:
            continue
    tail = (1 - level) / 2
    low, high = np.quantile(values, [tail, 1 - tail])
    return float(low), float(high)
