"""Calendar labels and calendar-effect statistics, checked by hand."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from scipy import stats

from marketlens.analytics.calendar_effects import Family, register
from marketlens.analytics.seasonality import (
    SubPeriod,
    adjust,
    bucket_statistics,
    kruskal_wallis,
    minimum_detectable_difference,
    presidential_cycle,
    realized_volatility,
    stability,
    turn_of_month,
)


def test_presidential_cycle_positions() -> None:
    years = [1928, 1929, 1930, 1931, 2024, 2025, 2026, 2027]
    assert list(presidential_cycle(years)) == [
        "election",
        "post-election",
        "midterm",
        "pre-election",
        "election",
        "post-election",
        "midterm",
        "pre-election",
    ]


def test_turn_of_month_window_counts_trading_days() -> None:
    # January 2024 business days, with 1 January (a holiday) removed.
    dates = pd.bdate_range("2024-01-02", "2024-02-07")
    flags = pd.Series(turn_of_month(dates), index=dates)
    assert flags[flags].index.strftime("%m-%d").tolist() == [
        "01-02",
        "01-03",
        "01-04",
        "01-31",  # last trading day of January
        "02-01",
        "02-02",
        "02-05",
        "02-07",  # the series ends here, so it is February's "last" day
    ]


def test_realized_volatility_by_hand() -> None:
    days = pd.bdate_range("2024-01-01", periods=20)
    returns = pd.Series([0.01, -0.01] * 10, index=days)
    short = pd.Series([0.05] * 5, index=pd.bdate_range("2024-02-01", periods=5))
    vol = realized_volatility(pd.concat([returns, short]))
    # Ten +1% and ten -1% days: sample variance 20 * 0.01^2 / 19.
    assert len(vol) == 1  # February has too few days and is dropped
    assert vol.iloc[0] == pytest.approx(0.01 * np.sqrt(20 / 19) * np.sqrt(252))
    assert vol.index[0] == pd.Timestamp("2024-01-31")


def test_bucket_statistics_by_hand() -> None:
    values = pd.Series([0.01, 0.02, 0.03, -0.01, 0.0])
    buckets = np.array(["a", "a", "a", "b", "b"])
    table = bucket_statistics(values, buckets, ["a", "b"])
    a = table.loc["a"]
    assert a["count"] == 3
    assert a["mean"] == pytest.approx(0.02)
    assert a["hit_rate"] == 1.0
    assert a["difference_vs_rest"] == pytest.approx(0.02 - (-0.005))
    expected = stats.ttest_ind([0.01, 0.02, 0.03], [-0.01, 0.0], equal_var=False).pvalue
    assert a["welch_p"] == pytest.approx(expected)
    rank = stats.mannwhitneyu([0.01, 0.02, 0.03], [-0.01, 0.0]).pvalue
    assert a["rank_p"] == pytest.approx(rank)
    # Three of three positive against an overall rate of 3/5.
    assert a["hit_rate_p"] == pytest.approx(stats.binomtest(3, 3, 0.6).pvalue)


def test_benjamini_hochberg_by_hand() -> None:
    # Sorted: 0.005, 0.01, 0.03, 0.04 -> 0.02, 0.02, 0.04, 0.04 after the step-up.
    assert adjust([0.01, 0.04, 0.03, 0.005]).tolist() == pytest.approx([0.02, 0.04, 0.04, 0.02])


def test_kruskal_wallis_separates_shifted_groups() -> None:
    rng = np.random.default_rng(0)
    same = rng.normal(size=300)
    buckets = np.repeat(["a", "b", "c"], 100)
    assert kruskal_wallis(pd.Series(same), buckets)[1] > 0.01
    shifted = same + np.repeat([0.0, 0.0, 1.0], 100)
    assert kruskal_wallis(pd.Series(shifted), buckets)[1] < 1e-6


def test_minimum_detectable_difference_matches_normal_approximation() -> None:
    # For large samples the t-test answer approaches (z_0.975 + z_0.80) * sd * sqrt(2/n).
    approx = (stats.norm.ppf(0.975) + stats.norm.ppf(0.80)) * 0.05 * np.sqrt(2 / 1000)
    assert minimum_detectable_difference(0.05, 1000, 1000) == pytest.approx(approx, rel=0.01)
    # Fewer observations: a larger effect is needed.
    assert minimum_detectable_difference(0.05, 24, 74) > minimum_detectable_difference(
        0.05, 98, 1088
    )


def test_stability_flags_an_effect_that_flips() -> None:
    dates = pd.date_range("2000-12-31", periods=8, freq="YE")
    buckets = np.array(["a", "b"] * 4)
    # "a" beats "b" in 2000-03 and loses to it in 2004-07.
    values = pd.Series([0.03, 0.01, 0.031, 0.011, -0.01, 0.0, -0.011, -0.001], index=dates)
    periods = [SubPeriod("2000-01-01", "2003-12-31"), SubPeriod("2004-01-01", "2007-12-31")]
    table = stability(values, buckets, ["a", "b"], periods)
    assert table.loc["a", "2000-2003"] == pytest.approx(0.02)
    assert table.loc["a", "2004-2007"] == pytest.approx(-0.01)
    assert not table.loc["a", "same_sign"]


def test_stability_rejects_overlapping_labels() -> None:
    dates = pd.date_range("2000-01-31", periods=4, freq="ME")
    periods = [SubPeriod("2000-01-01", "2000-02-28"), SubPeriod("2000-03-01", "2000-04-30")]
    with pytest.raises(ValueError):
        stability(
            pd.Series([1.0, 2.0, 3.0, 4.0], index=dates),
            np.array(["a", "b"] * 2),
            ["a", "b"],
            periods,
        )


def test_register_lists_a_two_bucket_mean_test_once() -> None:
    rng = np.random.default_rng(1)
    dates = pd.bdate_range("2020-01-01", periods=200)
    buckets = np.where(np.arange(200) % 5 == 0, "in", "out").astype(object)
    family = Family("Toy", pd.Series(rng.normal(size=200), index=dates), buckets, ["in", "out"], [])
    tests = register({"toy": family})
    # Kruskal-Wallis, one Welch test (out-vs-in is the same test mirrored), two binomials.
    assert tests["test"].tolist() == [
        "Kruskal-Wallis",
        "Welch t, mean vs rest",
        "binomial, hit rate vs overall",
        "binomial, hit rate vs overall",
    ]
    assert tests.loc[tests["test"].str.startswith("Welch"), "bucket"].tolist() == ["in"]
