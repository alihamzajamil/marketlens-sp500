"""M6 building blocks: hand-checked labels and metrics, and the leakage tests.

The leakage tests follow one pattern: change every input after a cut-off
date and assert that nothing dated on or before the cut-off moves. If a
feature, a GARCH forecast or a walk-forward prediction peeked ahead, the
perturbation would show up in it.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.pipeline import make_pipeline

from marketlens.models import baselines, clustering, evaluation
from marketlens.models.features import FEATURES, build_features
from marketlens.models.labels import drawdown_ahead, next_month_excess
from marketlens.models.walkforward import Candidate, walk_forward

CUTOFF = pd.Timestamp("2004-06-30")


def synthetic_inputs(seed: int = 0) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Daily market data, monthly data with CAPE, and an as-published macro table."""
    rng = np.random.default_rng(seed)
    days = pd.bdate_range("2000-01-03", "2007-12-31")
    price_return = pd.Series(rng.normal(0.0003, 0.01, len(days)), index=days)
    close = 100 * (1 + price_return).cumprod()
    daily = pd.DataFrame(
        {
            "close": close,
            "price_return": price_return,
            "tr_index": 100 * (1 + price_return + 0.00008).cumprod(),
        }
    )
    month_ends = pd.date_range("2000-01-31", "2007-12-31", freq="ME")
    monthly = pd.DataFrame({"cape": rng.uniform(15, 30, len(month_ends))}, index=month_ends)
    macro = pd.DataFrame(
        {
            "inflation_yoy": rng.normal(0.02, 0.01, len(month_ends)),
            "unemployment_rate": rng.uniform(4, 8, len(month_ends)),
            "tbill_3m": rng.uniform(0, 5, len(month_ends)),
            "term_spread_10y3m": rng.normal(1, 1, len(month_ends)),
            "industrial_production_yoy": rng.normal(0.02, 0.03, len(month_ends)),
        },
        index=month_ends,
    )
    return daily, monthly, macro


def perturbed_after(frame: pd.DataFrame, cutoff: pd.Timestamp, seed: int) -> pd.DataFrame:
    changed = frame.copy()
    later = changed.index > cutoff
    noise = np.random.default_rng(seed).uniform(0.5, 1.5, size=(int(later.sum()), frame.shape[1]))
    changed.loc[later] = changed.loc[later].to_numpy() * noise
    return changed


def test_features_do_not_change_when_later_data_changes() -> None:
    daily, monthly, macro = synthetic_inputs()
    before = build_features(daily, monthly, macro)
    after = build_features(
        perturbed_after(daily, CUTOFF, 1),
        perturbed_after(monthly, CUTOFF, 2),
        perturbed_after(macro, CUTOFF, 3),
    )
    assert list(before.columns) == FEATURES
    assert len(before.loc[:CUTOFF]) > 20
    pd.testing.assert_frame_equal(before.loc[:CUTOFF], after.loc[:CUTOFF])
    # The test only means something if later rows did change.
    assert not before.loc[CUTOFF:].iloc[1:].equals(after.loc[CUTOFF:].iloc[1:])


def test_cape_feature_is_six_months_old() -> None:
    daily, monthly, macro = synthetic_inputs()
    features = build_features(daily, monthly, macro)
    date = features.index[10]
    assert features.loc[date, "cape_lagged"] == pytest.approx(
        np.log(monthly["cape"].shift(6).loc[date])
    )


def test_next_month_excess_by_hand() -> None:
    dates = pd.date_range("2020-01-31", periods=3, freq="ME")
    total = pd.Series([0.01, 0.03, -0.02], index=dates)
    tbill = pd.Series([12.0, 6.0, 6.0], index=dates)  # 1% and 0.5% a month
    excess = next_month_excess(total, tbill)
    # February's return is set against January's T-bill yield: 1.03 / 1.01 - 1.
    assert excess.iloc[0] == pytest.approx(1.03 / 1.01 - 1)
    assert excess.iloc[1] == pytest.approx(0.98 / 1.005 - 1)
    assert np.isnan(excess.iloc[2])


def test_drawdown_ahead_sees_falls_that_recover_before_month_end() -> None:
    days = pd.to_datetime(["2020-01-31", "2020-02-10", "2020-02-28", "2020-03-15", "2020-03-31"])
    level = pd.Series([100.0, 85.0, 101.0, 95.0, 102.0], index=days)
    month_ends = pd.DatetimeIndex(pd.to_datetime(["2020-01-31", "2020-02-29", "2020-03-31"]))
    worst = drawdown_ahead(level, month_ends, months=1)
    assert worst.iloc[0] == pytest.approx(-0.15)  # the 10 February low, not the month-end close
    assert worst.iloc[1] == pytest.approx(95 / 101 - 1)
    assert np.isnan(worst.iloc[2])  # its window runs past the data


def test_expanding_base_rate_uses_only_completed_labels() -> None:
    dates = pd.date_range("2000-01-31", periods=6, freq="ME")
    labels = pd.Series([1.0, 0.0, 1.0, 1.0, 0.0, 0.0], index=dates)
    rate = baselines.expanding_base_rate(labels, horizon=2, min_periods=1)
    # At the fourth month only the first two labels are complete.
    assert rate.iloc[3] == pytest.approx(0.5)
    assert rate.iloc[5] == pytest.approx(0.75)
    assert np.isnan(rate.iloc[1])


def walk_forward_data(seed: int = 0) -> tuple[pd.DataFrame, pd.Series, pd.Series]:
    rng = np.random.default_rng(seed)
    dates = pd.date_range("1980-01-31", "2010-12-31", freq="ME")
    x = pd.DataFrame(rng.normal(size=(len(dates), 3)), index=dates, columns=["a", "b", "c"])
    signal = x["a"] + 0.5 * x["b"] + rng.normal(scale=0.5, size=len(dates))
    return x, signal, (signal > 0).astype(float)


@pytest.mark.parametrize("horizon", [1, 12])
def test_walk_forward_trains_only_on_completed_labels(horizon: int) -> None:
    x, _, y = walk_forward_data()
    result = walk_forward(
        x, y, [Candidate("logistic", LogisticRegression())], horizon, pd.Timestamp("2000-01-31")
    )
    for refit, row in result.refits.iterrows():
        assert row["trained_through"] <= refit - pd.offsets.MonthEnd(horizon)
    assert result.predictions.index[0] == pd.Timestamp("2000-01-31")
    assert len(result.refits) == 11  # one per calendar year, 2000 to 2010


@pytest.mark.parametrize("horizon", [1, 12])
def test_walk_forward_predictions_ignore_the_future(horizon: int) -> None:
    x, _, y = walk_forward_data()
    # Two candidates, so the tuning step inside each window runs too.
    candidates = [Candidate(f"C={c}", LogisticRegression(C=c)) for c in (0.01, 1.0)]
    first = pd.Timestamp("2000-01-31")
    cutoff = pd.Timestamp("2005-06-30")
    before = walk_forward(x, y, candidates, horizon, first).predictions

    # Labels not yet complete at the cut-off, and every later feature, are scrambled.
    unknown_at_cutoff = y.index > cutoff - pd.offsets.MonthEnd(horizon)
    y_changed = y.copy()
    y_changed[unknown_at_cutoff] = 1 - y_changed[unknown_at_cutoff]
    x_changed = perturbed_after(x, cutoff, 4)
    after = walk_forward(x_changed, y_changed, candidates, horizon, first).predictions

    pd.testing.assert_series_equal(before.loc[:cutoff], after.loc[:cutoff])
    assert not np.allclose(before.loc[cutoff:].iloc[1:], after.loc[cutoff:].iloc[1:])


def test_walk_forward_tuning_prefers_the_better_candidate() -> None:
    x, signal, _ = walk_forward_data()
    good = Candidate("uses a and b", LinearRegression())
    # Column c is pure noise, so a model that sees only c should never win.
    noise_only = make_pipeline(ColumnTransformer([("c", "passthrough", ["c"])]), LinearRegression())
    bad = Candidate("uses c only", noise_only)
    result = walk_forward(x, signal, [bad, good], 1, pd.Timestamp("2000-01-31"))
    assert (result.refits["chosen"] == "uses a and b").all()


def test_garch_forecasts_ignore_later_returns() -> None:
    daily, _, _ = synthetic_inputs()
    month_ends = pd.date_range("2000-01-31", "2007-12-31", freq="ME")
    first = pd.Timestamp("2004-01-31")
    before = baselines.garch_volatility(daily["price_return"], month_ends, first)
    changed = daily["price_return"].copy()
    changed[changed.index > CUTOFF] *= 3
    after = baselines.garch_volatility(changed, month_ends, first)
    pd.testing.assert_series_equal(before.loc[:CUTOFF], after.loc[:CUTOFF])
    assert (after.loc["2005-01-31":] > before.loc["2005-01-31":]).all()


def test_ewma_volatility_by_hand() -> None:
    days = pd.to_datetime(["2020-01-30", "2020-01-31", "2020-02-03"])
    returns = pd.Series([0.01, 0.02, 0.0], index=days)
    volatility = baselines.ewma_volatility(returns, decay=0.9)
    january = 0.9 * 0.01**2 + 0.1 * 0.02**2
    assert volatility.iloc[0] == pytest.approx(np.sqrt(january * 252))
    assert volatility.iloc[1] == pytest.approx(np.sqrt(0.9 * january * 252))


def test_classification_scores_and_brier_skill() -> None:
    outcome = pd.Series([1.0, 0.0, 1.0, 0.0])
    perfect = pd.Series([1.0, 0.0, 1.0, 0.0])
    flat = pd.Series([0.5] * 4)
    scores = evaluation.classification_scores(outcome, perfect)
    assert scores["auc"] == pytest.approx(1.0)
    assert scores["brier"] == pytest.approx(0.0)
    assert evaluation.brier_skill(outcome, perfect, flat) == pytest.approx(1.0)
    assert evaluation.brier_skill(outcome, flat, flat) == pytest.approx(0.0)


def test_flag_scores_by_hand() -> None:
    outcome = pd.Series([1.0, 1.0, 0.0, 0.0, 1.0])
    probability = pd.Series([0.9, 0.2, 0.8, 0.1, 0.7])
    scores = evaluation.flag_scores(outcome, probability, pd.Series([0.5] * 5))
    assert scores["share_flagged"] == pytest.approx(0.6)
    assert scores["precision"] == pytest.approx(2 / 3)
    assert scores["recall"] == pytest.approx(2 / 3)
    assert scores["rate_when_not_flagged"] == pytest.approx(0.5)


def test_qlike_is_zero_for_a_perfect_forecast_and_punishes_low_forecasts_more() -> None:
    realized = pd.Series([0.2, 0.2])
    assert evaluation.qlike(realized, realized).abs().max() == pytest.approx(0.0)
    too_low = evaluation.qlike(realized, realized * 0.8).mean()
    too_high = evaluation.qlike(realized, realized * 1.2).mean()
    assert too_low > too_high > 0


def test_diebold_mariano_detects_a_clearly_better_forecast() -> None:
    rng = np.random.default_rng(5)
    benchmark = pd.Series(rng.uniform(1, 2, 300))
    better = benchmark - 0.5 + pd.Series(rng.normal(scale=0.1, size=300))
    result = evaluation.diebold_mariano(better, benchmark, lags=2)
    assert result["mean_improvement"] == pytest.approx(0.5, abs=0.05)
    assert result["dm_p"] < 1e-6


def test_block_bootstrap_interval_contains_the_estimate() -> None:
    rng = np.random.default_rng(6)
    frame = pd.DataFrame({"value": rng.normal(1.0, 1.0, 400)})
    low, high = evaluation.block_bootstrap(frame, lambda f: float(f["value"].mean()), 12, 300)
    assert low < frame["value"].mean() < high
    assert high - low < 0.5


def test_clusters_are_stable_and_ordered_on_separated_groups() -> None:
    rng = np.random.default_rng(7)
    centres = [(-5, 0), (0, 5), (5, 0)]
    points = np.vstack([rng.normal(c, 0.5, size=(50, 2)) for c in centres])
    dates = pd.date_range("1990-01-31", periods=len(points), freq="ME")
    frame = pd.DataFrame(points, columns=["x", "y"], index=dates)
    model = clustering.fit_kmeans(frame, 3)
    labels = clustering.ordered_labels(frame, model, "x")
    # Numbered by the cluster mean of x: the group centred at x = -5 is cluster 1.
    assert (labels.iloc[:50] == 1).all()
    assert (labels.iloc[100:] == 3).all()
    assert clustering.seed_stability(frame, 3, range(1, 4)).min() == pytest.approx(1.0)
    assert clustering.profile(frame, labels)["spells"].tolist() == [1, 1, 1]
