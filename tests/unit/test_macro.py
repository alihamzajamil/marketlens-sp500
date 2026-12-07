from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from marketlens.config import FredSeries
from marketlens.processing.macro import (
    availability_lags,
    build_macro_monthly,
    lag_to_availability,
    quarterly_carry,
)

SPECS = {
    "cpi_nsa": FredSeries("CPIAUCNS", "cpi_nsa", "M", 1),
    "industrial_production": FredSeries("INDPRO", "industrial_production", "M", 1),
    "treasury_10y": FredSeries("GS10", "treasury_10y", "M", 0),
    "tbill_3m": FredSeries("TB3MS", "tbill_3m", "M", 0),
    "real_gdp": FredSeries("GDPC1", "real_gdp", "Q", 2),
    "nber_recession": FredSeries("USREC", "nber_recession", "M", None),
    "term_spread_10y2y_daily": FredSeries("T10Y2Y", "term_spread_10y2y_daily", "D", 0),
}


def _panel_inputs() -> dict[str, pd.Series]:
    months = pd.date_range("2024-01-31", "2025-12-31", freq="ME")
    quarters = pd.date_range("2024-03-31", "2025-12-31", freq="QE")
    days = pd.bdate_range("2025-11-01", "2025-12-05")
    return {
        "cpi_nsa": pd.Series(100 * 1.002 ** np.arange(len(months)), index=months),
        "industrial_production": pd.Series(100.0, index=months),
        "treasury_10y": pd.Series(4.0, index=months),
        "tbill_3m": pd.Series(3.5, index=months),
        "real_gdp": pd.Series(1000 * 1.005 ** np.arange(len(quarters)), index=quarters),
        "nber_recession": pd.Series(0.0, index=months),
        "term_spread_10y2y_daily": pd.Series(0.5, index=days),
    }


def test_panel_derives_growth_rates_without_filling():
    panel = build_macro_monthly(_panel_inputs(), SPECS)

    assert panel.loc["2025-01-31", "inflation_yoy"] == pytest.approx(1.002**12 - 1)
    assert panel.loc["2025-12-31", "real_gdp_growth_yoy"] == pytest.approx(1.005**4 - 1)
    assert np.isnan(panel.loc["2025-11-30", "real_gdp"])  # not a quarter end, not filled
    assert panel.loc["2025-12-31", "term_spread_10y3m"] == pytest.approx(0.5)


def test_monthly_mean_needs_enough_days():
    panel = build_macro_monthly(_panel_inputs(), SPECS)
    assert panel.loc["2025-11-30", "term_spread_10y2y"] == pytest.approx(0.5)
    assert np.isnan(panel.loc["2025-12-31", "term_spread_10y2y"])  # only 5 days of December


def test_lags_skip_descriptive_only_series_and_derived_inherit_the_longest():
    panel = build_macro_monthly(_panel_inputs(), SPECS)
    lags = availability_lags(SPECS, list(panel.columns))
    assert "nber_recession" not in lags
    assert lags["inflation_yoy"] == 1
    assert lags["real_gdp_growth_yoy"] == 2
    assert lags["term_spread_10y3m"] == 0
    assert lags["term_spread_10y2y"] == 0


def test_values_appear_only_once_published():
    months = pd.date_range("2025-01-31", periods=4, freq="ME")
    panel = pd.DataFrame({"cpi_nsa": [1.0, 2.0, 3.0, 4.0]}, index=months)
    available = lag_to_availability(panel, {"cpi_nsa": 1})
    # January's CPI is only known at the end of February.
    assert np.isnan(available["cpi_nsa"].iloc[0])
    assert available["cpi_nsa"].tolist()[1:] == [1.0, 2.0, 3.0]


def test_quarterly_values_carry_until_the_next_release():
    months = pd.date_range("2025-03-31", "2025-09-30", freq="ME")
    gdp = pd.Series(np.nan, index=months)
    gdp.loc["2025-03-31"], gdp.loc["2025-06-30"] = 100.0, 101.0
    panel = pd.DataFrame({"real_gdp": gdp})

    lags = {"real_gdp": 2}
    available = lag_to_availability(panel, lags, quarterly_carry(SPECS, lags))["real_gdp"]
    # Q1 released end of May, still the latest figure in June and July;
    # Q2 replaces it at the end of August.
    assert available.loc["2025-05-31":"2025-07-31"].tolist() == [100.0, 100.0, 100.0]
    assert available.loc["2025-08-31"] == 101.0
    assert np.isnan(available.loc["2025-04-30"])


def test_irregular_index_is_rejected():
    panel = pd.DataFrame({"x": [1.0, 2.0]}, index=pd.to_datetime(["2025-01-31", "2025-03-31"]))
    with pytest.raises(ValueError, match="contiguous"):
        lag_to_availability(panel, {"x": 1})
