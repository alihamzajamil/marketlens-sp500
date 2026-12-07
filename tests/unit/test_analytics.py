"""Formula checks against examples small enough to verify by hand."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from hypothesis import given
from hypothesis import strategies as st

from marketlens.analytics.inference import block_bootstrap_share_positive, mean_confidence_interval
from marketlens.analytics.returns import (
    cagr,
    complete_years,
    growth_of,
    period_returns,
    years_between,
)
from marketlens.analytics.risk import (
    annualized_volatility,
    downside_deviation,
    drawdown,
    excess_returns,
    max_drawdown,
    monthly_risk_free,
    sharpe_ratio,
    sortino_ratio,
)
from marketlens.analytics.rolling import horizon_summary, rolling_cagr


def _months(values, start="2020-01-31"):
    return pd.Series(
        values, index=pd.date_range(start, periods=len(values), freq="ME"), dtype=float
    )


class TestReturns:
    def test_cagr_over_exactly_four_years(self):
        # 2000-01-01 to 2004-01-01 is 1,461 days = 4 x 365.25.
        levels = pd.Series([100.0, 146.41], index=pd.to_datetime(["2000-01-01", "2004-01-01"]))
        assert years_between(levels.index[0], levels.index[1]) == 4.0
        assert cagr(levels) == pytest.approx(0.10)

    def test_cagr_ignores_missing_ends(self):
        levels = pd.Series(
            [np.nan, 100.0, 146.41],
            index=pd.to_datetime(["1999-01-01", "2000-01-01", "2004-01-01"]),
        )
        assert cagr(levels) == pytest.approx(0.10)

    def test_annual_returns_start_from_the_first_year_end(self):
        levels = pd.Series(
            [100.0, 110.0, 120.0, 90.0],
            index=pd.to_datetime(["1927-12-30", "1928-06-29", "1928-12-31", "1929-12-31"]),
        )
        annual = period_returns(levels, "YE")
        assert annual.tolist() == pytest.approx([0.20, -0.25])
        assert list(annual.index.year) == [1928, 1929]

    def test_partial_final_year_is_dropped(self):
        annual = pd.Series([0.1, 0.2], index=pd.to_datetime(["2025-12-31", "2026-12-31"]))
        assert len(complete_years(annual, pd.Timestamp("2026-11-30"))) == 1
        assert len(complete_years(annual, pd.Timestamp("2026-12-31"))) == 2

    def test_growth_of_scales_from_the_first_level(self):
        assert growth_of(10_000, _months([50.0, 75.0, 100.0])).tolist() == [10_000, 15_000, 20_000]


class TestRisk:
    def test_volatility(self):
        # Sample variance of (0.01, -0.01, 0.02, 0.00) is 5e-4 / 3.
        returns = _months([0.01, -0.01, 0.02, 0.0])
        assert annualized_volatility(returns, 12) == pytest.approx(np.sqrt(5e-4 / 3 * 12))

    def test_max_drawdown_dates_and_depth(self):
        levels = _months([100, 120, 90, 60, 100, 130, 125])
        result = max_drawdown(levels)
        assert result.depth == pytest.approx(-0.5)
        assert result.peak == levels.index[1]
        assert result.trough == levels.index[3]
        assert result.recovery == levels.index[5]  # 100 is not enough, 130 is

    def test_drawdown_counts_from_the_latest_equal_high(self):
        levels = _months([100, 120, 110, 120, 60, 70])
        result = max_drawdown(levels)
        assert result.peak == levels.index[3]
        assert result.recovery is None

    def test_sharpe(self):
        # Excess returns 0.02, 0, 0.04, -0.02: mean 0.01, sample variance 2e-3 / 3.
        returns = _months([0.02, 0.0, 0.04, -0.02])
        risk_free = _months([0.0] * 4)
        expected = np.sqrt(12) * 0.01 / np.sqrt(2e-3 / 3)
        assert sharpe_ratio(returns, risk_free, 12) == pytest.approx(expected)

    def test_sortino_counts_every_period_in_the_downside_deviation(self):
        # Only -0.02 is below zero: RMS over four periods is 0.01 a month.
        returns = _months([0.02, 0.0, 0.04, -0.02])
        risk_free = _months([0.0] * 4)
        assert downside_deviation(returns, 12) == pytest.approx(0.01 * np.sqrt(12))
        assert sortino_ratio(returns, risk_free, 12) == pytest.approx(np.sqrt(12))

    def test_risk_free_uses_previous_month_yield(self):
        rf = monthly_risk_free(_months([6.0, 12.0]))
        assert np.isnan(rf.iloc[0])
        assert rf.iloc[1] == pytest.approx(0.005)

    def test_excess_returns_use_only_months_with_a_risk_free_rate(self):
        returns = _months([0.02, 0.03, 0.04])
        risk_free = _months([0.01, 0.01], start="2020-02-29")
        excess = excess_returns(returns, risk_free)
        assert list(excess.index) == list(risk_free.index)
        assert excess.tolist() == pytest.approx([0.02, 0.03])

    @given(st.lists(st.floats(min_value=1, max_value=1e6), min_size=2, max_size=60))
    def test_drawdown_invariants(self, values):
        dd = drawdown(_months(values))
        assert (dd <= 1e-12).all()
        at_high = _months(values) == _months(values).cummax()
        assert np.allclose(dd[at_high], 0.0)


class TestRolling:
    def test_rolling_cagr_on_steady_doubling(self):
        levels = _months([2 ** (m / 12) for m in range(37)])
        one_year = rolling_cagr(levels, 1)
        assert len(one_year) == 25
        assert one_year.to_numpy() == pytest.approx(1.0)
        assert one_year.index[0] == levels.index[0]  # indexed by start month

    def test_summary_counts_independent_windows(self):
        levels = _months([2 ** (m / 12) for m in range(37)])  # 36 monthly returns
        summary = horizon_summary(levels, [1, 3])
        assert summary.loc[1, "windows"] == 25
        assert summary.loc[1, "independent_windows"] == 3
        assert summary.loc[3, "windows"] == 1
        assert summary.loc[3, "share_positive"] == 1.0

    def test_gaps_are_rejected(self):
        levels = pd.Series([1.0, 2.0], index=pd.to_datetime(["2020-01-31", "2020-03-31"]))
        with pytest.raises(ValueError, match="contiguous"):
            rolling_cagr(levels, 1)


class TestInference:
    def test_mean_confidence_interval(self):
        # Mean 3, standard error sqrt(2.5 / 5); t(0.95, df=4) = 2.131847.
        mean, low, high = mean_confidence_interval(pd.Series([1.0, 2, 3, 4, 5]), level=0.90)
        assert mean == 3.0
        assert high - mean == pytest.approx(2.131847 * np.sqrt(0.5), rel=1e-6)
        assert mean - low == pytest.approx(high - mean)

    def test_bootstrap_degenerate_cases(self):
        assert block_bootstrap_share_positive(_months([0.01] * 60), 1, n_boot=50) == (1.0, 1.0)
        assert block_bootstrap_share_positive(_months([-0.01] * 60), 1, n_boot=50) == (0.0, 0.0)

    def test_bootstrap_is_reproducible_and_brackets_a_mixed_history(self):
        rng = np.random.default_rng(1)
        returns = _months(rng.normal(0.005, 0.04, 240))
        first = block_bootstrap_share_positive(returns, 1, n_boot=300)
        assert first == block_bootstrap_share_positive(returns, 1, n_boot=300)
        assert 0.0 < first[0] < first[1] < 1.0

    def test_horizon_longer_than_history_is_rejected(self):
        with pytest.raises(ValueError):
            block_bootstrap_share_positive(_months([0.01] * 12), 1)
