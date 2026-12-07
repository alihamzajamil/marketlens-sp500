"""Episode detection on short paths whose answers can be worked out by hand."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from marketlens.analytics.crashes import after_crossing
from marketlens.analytics.drawdowns import (
    classify_depth,
    kaplan_meier,
    new_high_events,
    swing_declines,
    swing_events,
    underwater_episodes,
)
from marketlens.analytics.risk import max_drawdown


def path(values: list[float]) -> pd.Series:
    return pd.Series(values, index=pd.bdate_range("2020-01-01", periods=len(values)), dtype=float)


# Peak 110 -> trough 88 (-20%) -> back to 110; peak 120 -> 108 (-10%) -> 121;
# then a 4.96% dip from 121 that has not recovered when the data ends.
UNDERWATER = path([100, 110, 99, 88, 105, 110, 120, 114, 108, 121, 115])


@pytest.mark.parametrize(
    ("depth", "expected"),
    [
        (-0.049, None),
        (-0.05, "pullback"),
        (-0.0999, "pullback"),
        (-0.10, "correction"),
        (-0.2999, "bear market"),
        (-0.30, "severe bear market"),
        (-0.86, "severe bear market"),
    ],
)
def test_depth_classes(depth: float, expected: str | None) -> None:
    assert classify_depth(depth) == expected


def test_underwater_episodes_by_hand() -> None:
    dates = UNDERWATER.index
    episodes = underwater_episodes(UNDERWATER, min_depth=0.04)

    assert len(episodes) == 3
    first, second, third = (episodes.iloc[i] for i in range(3))

    assert (first["peak"], first["trough"], first["recovery"]) == (dates[1], dates[3], dates[5])
    assert first["depth"] == pytest.approx(-0.20)
    assert first["depth_class"] == "bear market"
    assert first["days_peak_to_recovery"] == (dates[5] - dates[1]).days

    assert (second["peak"], second["trough"], second["recovery"]) == (dates[6], dates[8], dates[9])
    assert second["depth"] == pytest.approx(-0.10)
    assert second["depth_class"] == "correction"

    # Still underwater at the end: censored, durations run to the last date.
    assert not third["recovered"]
    assert pd.isna(third["recovery"])
    assert third["depth"] == pytest.approx(115 / 121 - 1)
    assert third["days_peak_to_recovery"] == (dates[10] - dates[9]).days


def test_min_depth_filters_shallow_episodes() -> None:
    assert len(underwater_episodes(UNDERWATER, min_depth=0.05)) == 2
    assert len(underwater_episodes(UNDERWATER, min_depth=0.15)) == 1


def test_equal_high_counts_as_recovery() -> None:
    # Regaining the old peak exactly ends the episode; it does not need to exceed it.
    episodes = underwater_episodes(path([100, 90, 100, 97]), min_depth=0.05)
    assert len(episodes) == 1
    assert episodes.iloc[0]["recovered"]


def test_swing_declines_by_hand() -> None:
    # 100 -> 80 (-20%, crossing the threshold on the trough day), rebound to 97
    # ends it (+21%); 120 -> 90 crosses -20% (-25%), a +11% bounce is not
    # enough to end it, and the data stops at 85 (-29.2%) still falling.
    levels = path([100, 90, 80, 97, 120, 100, 90, 100, 85])
    dates = levels.index
    swings = swing_declines(levels, 0.20)

    assert len(swings) == 2
    first, second = swings.iloc[0], swings.iloc[1]
    assert (first["peak"], first["crossing"], first["trough"], first["end"]) == (
        dates[0],
        dates[2],
        dates[2],
        dates[3],
    )
    assert first["depth"] == pytest.approx(-0.20)
    assert first["ended"]

    assert (second["peak"], second["crossing"], second["trough"]) == (dates[4], dates[6], dates[8])
    assert pd.isna(second["end"])
    assert not second["ended"]
    assert second["depth"] == pytest.approx(85 / 120 - 1)
    assert second["depth_class"] == "bear market"


def test_swing_sees_a_crash_inside_an_underwater_stretch() -> None:
    # The 1937 case in miniature: the index never regains its first peak, so
    # there is one underwater episode, but two separate 30%+ swing declines.
    levels = path([100, 50, 60, 80, 40, 60])
    assert len(underwater_episodes(levels)) == 1
    swings = swing_declines(levels, 0.30)
    assert len(swings) == 2
    assert swings.iloc[1]["depth"] == pytest.approx(40 / 80 - 1)


def test_new_high_events_one_per_episode() -> None:
    dates = UNDERWATER.index
    # -10% is reached on day 2 (99/110) and again on day 8 (108/120); day 3's
    # deeper -20% is the same episode and must not create a second event.
    assert list(new_high_events(UNDERWATER, 0.10)) == [dates[2], dates[8]]
    assert list(new_high_events(UNDERWATER, 0.15)) == [dates[3]]
    assert new_high_events(UNDERWATER, 0.25).empty


def test_swing_threshold_must_be_a_fraction() -> None:
    with pytest.raises(ValueError):
        swing_declines(UNDERWATER, 20)


def test_kaplan_meier_without_censoring_is_the_empirical_curve() -> None:
    curve = kaplan_meier(pd.Series([1, 2, 3, 4]), pd.Series([True] * 4))
    assert curve.table["survival"].tolist() == pytest.approx([0.75, 0.5, 0.25, 0.0])
    assert curve.median() == 2


def test_kaplan_meier_with_censoring_by_hand() -> None:
    # t=1: 4 at risk, 1 recovers -> 0.75. t=2: 3 at risk, 1 recovers and 1 is
    # censored -> 0.75 * 2/3 = 0.5. t=3: 1 at risk, recovers -> 0.
    curve = kaplan_meier(pd.Series([1, 2, 2, 3]), pd.Series([True, False, True, True]))
    assert curve.table["survival"].tolist() == pytest.approx([0.75, 0.5, 0.0])
    assert curve.table["at_risk"].tolist() == [4, 3, 1]
    assert curve.median() == 2
    assert curve.survival_at(1.5) == pytest.approx(0.75)
    assert curve.survival_at(0.5) == 1.0


def test_kaplan_meier_median_is_nan_when_most_are_censored() -> None:
    curve = kaplan_meier(pd.Series([5, 6, 7]), pd.Series([True, False, False]))
    assert np.isnan(curve.median())


# --- properties on random paths --------------------------------------------------

random_paths = st.lists(
    st.floats(min_value=-0.15, max_value=0.15, allow_nan=False), min_size=5, max_size=120
).map(lambda steps: path(list(100 * np.cumprod(1 + np.array(steps)))))


@settings(max_examples=200, deadline=None)
@given(random_paths)
def test_underwater_episodes_are_ordered_and_consistent(levels: pd.Series) -> None:
    episodes = underwater_episodes(levels, min_depth=0.0)
    previous_end = levels.index[0]
    for row in episodes.itertuples():
        assert previous_end <= row.peak < row.trough
        assert row.depth == pytest.approx(row.trough_level / row.peak_level - 1)
        assert levels.loc[row.peak : row.trough].min() == row.trough_level
        if row.recovered:
            assert row.trough < row.recovery
            assert levels.loc[row.recovery] >= row.peak_level
            previous_end = row.recovery
    if not episodes.empty:
        # The deepest episode is the maximum drawdown from M2.
        assert episodes["depth"].min() == pytest.approx(max_drawdown(levels).depth)


@settings(max_examples=200, deadline=None)
@given(random_paths, st.sampled_from([0.05, 0.10, 0.20]))
def test_swing_declines_respect_their_definition(levels: pd.Series, threshold: float) -> None:
    swings = swing_declines(levels, threshold)
    previous_end = levels.index[0]
    for row in swings.itertuples():
        assert previous_end <= row.peak < row.crossing <= row.trough
        assert row.depth <= -threshold + 1e-12
        assert levels.loc[row.crossing] <= row.peak_level * (1 - threshold)
        if row.ended:
            assert levels.loc[row.end] >= row.trough_level * (1 + threshold)
            previous_end = row.end


@settings(max_examples=100, deadline=None)
@given(random_paths, st.sampled_from([0.05, 0.10, 0.20]), st.integers(min_value=2))
def test_events_never_use_future_data(levels: pd.Series, threshold: float, cut: int) -> None:
    # Events found on a truncated history must be exactly the events the full
    # history reports up to that date: nothing after a date changes it.
    cut = 2 + cut % (len(levels) - 1)
    truncated = levels.iloc[:cut]
    last = truncated.index[-1]
    for detect in (swing_events, new_high_events):
        full = detect(levels, threshold)
        assert list(detect(truncated, threshold)) == list(full[full <= last])


def test_after_crossing_by_hand() -> None:
    dates = UNDERWATER.index
    episodes = underwater_episodes(UNDERWATER, min_depth=0.04)
    table = after_crossing(episodes, {0.10: new_high_events(UNDERWATER, 0.10)}, UNDERWATER)
    row = table.loc[0.10]
    # Crossings on day 2 (99, then a trough of 88) and day 8 (108, itself the trough).
    assert row["events"] == 2
    assert row["median_further_decline"] == pytest.approx(((88 / 99 - 1) + 0) / 2)
    assert row["share_crossing_was_the_low"] == pytest.approx(0.5)
    assert row["median_days_to_trough"] == pytest.approx(((dates[3] - dates[2]).days + 0) / 2)
