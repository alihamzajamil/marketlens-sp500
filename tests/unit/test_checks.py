from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from marketlens.quality.checks import (
    check_agreement,
    check_isolated_reversals,
    check_large_moves,
    check_missing_periods,
    check_range,
    find_isolated_reversals,
    tracking_stats,
)


def _monthly(values):
    return pd.Series(values, index=pd.date_range("2025-07-31", periods=len(values), freq="ME"))


class TestMissingPeriods:
    def test_unexplained_gap_warns(self):
        result = check_missing_periods("cpi", _monthly([1.0, np.nan, 3.0]), "M")
        assert result.status == "warn"
        assert "2025-08-31" in result.detail

    def test_known_gap_passes_with_reason(self):
        known = {pd.Timestamp("2025-08-31"): "not published"}
        result = check_missing_periods("cpi", _monthly([1.0, np.nan, 3.0]), "M", known)
        assert result.status == "pass"
        assert "not published" in result.detail

    def test_absent_row_counts_as_a_gap(self):
        series = pd.Series([1.0, 3.0], index=pd.to_datetime(["2025-07-31", "2025-09-30"]))
        assert check_missing_periods("cpi", series, "M").status == "warn"


def test_range_failure_names_the_dates():
    result = check_range("rate", _monthly([1.0, 250.0]), 0, 25)
    assert result.status == "fail"
    assert "2025-08-31" in result.detail


def test_isolated_reversal_is_flagged_but_a_real_selloff_is_not():
    rng = np.random.default_rng(7)
    days = pd.bdate_range("1935-01-02", periods=120)
    close = pd.Series(10 * np.exp(np.cumsum(rng.normal(0, 0.008, len(days)))), index=days)
    close.iloc[80] *= 0.90  # a single bad print: -10%, then straight back
    close.iloc[100:] *= 0.90  # a genuine level shift that stays down

    flagged = find_isolated_reversals(close)
    assert list(flagged) == [days[80]]
    assert check_isolated_reversals("spx", close).status == "warn"


def test_large_moves_are_informational():
    close = pd.Series([100.0, 79.0, 80.0], index=pd.bdate_range("1987-10-16", periods=3))
    result = check_large_moves("spx", close, 0.10)
    assert result.status == "info"
    assert "-21.0%" in result.detail


class TestAgreement:
    def test_within_tolerance(self):
        assert (
            check_agreement("vix", _monthly([20.0, 21.0]), _monthly([20.0, 21.004]), 0.005).status
            == "pass"
        )

    def test_outside_tolerance(self):
        assert (
            check_agreement("vix", _monthly([20.0, 21.0]), _monthly([20.0, 21.1]), 0.005).status
            == "fail"
        )

    def test_relative_comparison(self):
        result = check_agreement(
            "cpi", _monthly([100.0]), _monthly([100.0 * (1 + 1e-7)]), 1e-6, relative=True
        )
        assert result.status == "pass"

    def test_no_overlap_fails(self):
        left = _monthly([1.0])
        right = pd.Series([1.0], index=[pd.Timestamp("2030-01-31")])
        assert check_agreement("x", left, right, 1.0).status == "fail"


def test_tracking_stats_of_identical_series_are_zero():
    returns = pd.Series(0.001, index=pd.bdate_range("2020-01-01", "2021-12-31"))
    stats = tracking_stats(returns, returns)
    assert stats.cagr_difference == pytest.approx(0.0)
    assert stats.tracking_error_monthly == pytest.approx(0.0)
    assert stats.max_abs_annual_difference == pytest.approx(0.0)
