"""Macro statistics checked by hand, including the out-of-sample leakage rule."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from marketlens.analytics.macro import (
    REGIME_NAMES,
    clark_west,
    compare_groups,
    episodes,
    event_paths,
    expanding_median,
    forward_excess_return,
    hac_ols,
    out_of_sample_forecasts,
    out_of_sample_r2,
    regime_labels,
)


def months(n: int, start: str = "2000-01-31") -> pd.DatetimeIndex:
    return pd.date_range(start, periods=n, freq="ME")


def test_hac_ols_slope_matches_ordinary_least_squares() -> None:
    rng = np.random.default_rng(3)
    x = pd.Series(rng.normal(size=200), index=months(200))
    y = 0.5 + 2.0 * x + pd.Series(rng.normal(scale=0.1, size=200), index=x.index)
    fit = hac_ols(y, x.rename("x"), lags=6)
    slope, intercept = np.polyfit(x, y, 1)
    assert fit.params["x"] == pytest.approx(slope)
    assert fit.params["const"] == pytest.approx(intercept)
    assert fit.observations == 200
    assert fit.p_values["x"] < 1e-10


def test_forward_excess_return_by_hand() -> None:
    index = months(4)
    total = pd.Series([0.10, -0.05, 0.02, 0.03], index=index)
    risk_free = pd.Series([0.01, 0.01, 0.00, 0.01], index=index)
    ahead = forward_excess_return(total, risk_free, 2)
    # Stored at the first month: the excess returns of the second and third.
    expected = np.log(0.95) - np.log(1.01) + np.log(1.02)
    assert ahead.iloc[0] == pytest.approx(expected)
    assert ahead.iloc[2:].isna().all()


def test_out_of_sample_training_uses_only_completed_outcomes() -> None:
    rng = np.random.default_rng(5)
    index = months(30)
    x = pd.Series(rng.normal(size=30), index=index)
    y = pd.Series(rng.normal(size=30), index=index)
    horizon, min_train = 3, 5
    forecasts = out_of_sample_forecasts(y, x, horizon, min_train)

    # First forecast at t = 7: outcomes starting at 0..4 are complete by then.
    first = forecasts.iloc[0]
    assert forecasts.index[0] == index[7]
    slope, intercept = np.polyfit(x.iloc[:5], y.iloc[:5], 1)
    assert first["model"] == pytest.approx(intercept + slope * x.iloc[7])
    assert first["benchmark"] == pytest.approx(y.iloc[:5].mean())

    # Outcomes not yet complete at t = 7 (starting at 5 or later) cannot matter.
    altered = y.copy()
    altered.iloc[5:] = 100.0
    again = out_of_sample_forecasts(altered, x, horizon, min_train).iloc[0]
    assert again["model"] == pytest.approx(first["model"])
    assert again["benchmark"] == pytest.approx(first["benchmark"])


def test_out_of_sample_r2_reference_points() -> None:
    actual = pd.Series([1.0, -1.0, 2.0, 0.0])
    benchmark = pd.Series([0.5] * 4)
    same = pd.DataFrame({"actual": actual, "model": benchmark, "benchmark": benchmark})
    assert out_of_sample_r2(same) == pytest.approx(0.0)
    perfect = same.assign(model=actual)
    assert out_of_sample_r2(perfect) == pytest.approx(1.0)


def test_clark_west_separates_a_useful_model_from_a_useless_one() -> None:
    rng = np.random.default_rng(11)
    signal = rng.normal(size=400)
    actual = signal + rng.normal(scale=0.5, size=400)
    useful = pd.DataFrame({"actual": actual, "model": signal, "benchmark": np.zeros(400)})
    assert clark_west(useful, lags=2) < 0.001
    noise = useful.assign(model=rng.normal(scale=0.5, size=400))
    assert clark_west(noise, lags=2) > 0.05


def test_expanding_median_uses_only_the_past() -> None:
    values = pd.Series([5.0, 1.0, 3.0, 10.0, 2.0])
    medians = expanding_median(values, min_periods=2)
    assert np.isnan(medians.iloc[0])
    assert medians.tolist()[1:] == [3.0, 3.0, 4.0, 3.0]


def test_regime_labels_cover_all_four_quadrants() -> None:
    index = months(5)
    inflation = pd.Series([5.0, 5.0, 1.0, 1.0, np.nan], index=index)
    growth = pd.Series([4.0, 1.0, 4.0, 1.0, 2.0], index=index)
    labels = regime_labels(inflation, growth, 3.0, 2.0)
    assert labels.tolist() == REGIME_NAMES  # the missing month is dropped

    # A threshold series moves the line month by month.
    moving = pd.Series([6.0, 6.0, 0.0, 0.0, 0.0], index=index)
    shifted = regime_labels(inflation, growth, moving, 2.0)
    assert shifted.tolist() == [
        "low inflation, high growth",
        "low inflation, low growth",
        "high inflation, high growth",
        "high inflation, low growth",
    ]


def test_compare_groups_annualises_and_compares_with_the_rest() -> None:
    index = months(6)
    returns = pd.Series([0.02, 0.04, -0.01, 0.01, -0.03, 0.0], index=index)
    labels = pd.Series(["a", "a", "b", "b", "b", "b"], index=index)
    table = compare_groups(returns, labels, ["a", "b"], lags=1)
    assert table.loc["a", "months"] == 2
    assert table.loc["a", "annual_mean"] == pytest.approx(0.03 * 12)
    assert table.loc["a", "difference_vs_rest"] == pytest.approx((0.03 - (-0.0075)) * 12)
    assert table.loc["b", "share_of_time"] == pytest.approx(4 / 6)


def test_episodes_mark_incomplete_spells() -> None:
    flags = pd.Series([1, 0, 1, 1, 0, 1], index=months(6))
    spells = episodes(flags)
    assert spells["months"].tolist() == [1, 2, 1]
    assert spells["complete"].tolist() == [False, True, False]
    assert spells.loc[1, "start"] == pd.Timestamp("2000-03-31")
    assert spells.loc[1, "end"] == pd.Timestamp("2000-04-30")


def test_event_paths_by_hand() -> None:
    levels = pd.Series([100.0, 110.0, 99.0, 121.0], index=months(4))
    paths = event_paths(levels, pd.DatetimeIndex([levels.index[1]]), before=1, after=3)
    assert paths.iloc[:, 0].tolist()[:3] == pytest.approx([100 / 110, 1.0, 0.9])
    assert paths.iloc[:, 0].tolist()[3] == pytest.approx(1.1)
    assert np.isnan(paths.iloc[4, 0])  # beyond the data
    with pytest.raises(ValueError):
        event_paths(levels, pd.DatetimeIndex(["2001-01-31"]), 1, 1)
