from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from marketlens.processing.parsers import (
    SourceFormatError,
    decimal_date_to_month_end,
    parse_cboe_vix,
    parse_fred_csv,
    parse_shiller,
    parse_yahoo_csv,
)
from tests.helpers import SHILLER_HEADER, write_shiller_workbook


class TestShillerDecimalDates:
    def test_october_is_not_read_as_january(self):
        dates = decimal_date_to_month_end(pd.Series([1871.01, 1871.09, 1871.1, 1871.11, 1871.12]))
        assert list(dates.month) == [1, 9, 10, 11, 12]
        assert dates[2] == pd.Timestamp("1871-10-31")

    def test_float_noise_is_tolerated(self):
        # 1871.1 can come back from Excel as 1871.0999999999999.
        dates = decimal_date_to_month_end(pd.Series([1871.0999999999999]))
        assert dates[0] == pd.Timestamp("1871-10-31")

    def test_impossible_month_raises(self):
        with pytest.raises(SourceFormatError):
            decimal_date_to_month_end(pd.Series([1871.13]))


class TestFred:
    def test_blank_values_stay_missing_and_dates_move_to_month_end(self, tmp_path):
        path = tmp_path / "CPI.csv"
        path.write_text("observation_date,CPI\n2025-09-01,324.8\n2025-10-01,\n2025-11-01,324.1\n")
        series = parse_fred_csv(path, "M")
        assert list(series.index) == list(
            pd.to_datetime(["2025-09-30", "2025-10-31", "2025-11-30"])
        )
        assert np.isnan(series.iloc[1])
        assert series.iloc[2] == pytest.approx(324.1)

    def test_old_format_with_dot_for_missing(self, tmp_path):
        path = tmp_path / "DGS10.csv"
        path.write_text("DATE,DGS10\n1962-01-02,4.06\n1962-01-03,.\n")
        series = parse_fred_csv(path, "D")
        assert series.index[0] == pd.Timestamp("1962-01-02")
        assert series.isna().tolist() == [False, True]

    def test_quarterly_dates_move_to_quarter_end(self, tmp_path):
        path = tmp_path / "GDP.csv"
        path.write_text("observation_date,GDP\n2026-01-01,1\n2026-04-01,2\n2026-07-01,3\n")
        series = parse_fred_csv(path, "Q")
        assert list(series.index.strftime("%Y-%m-%d")) == ["2026-03-31", "2026-06-30", "2026-09-30"]

    def test_garbage_value_is_an_error_not_a_nan(self, tmp_path):
        path = tmp_path / "X.csv"
        path.write_text("observation_date,X\n2025-01-01,abc\n")
        with pytest.raises(ValueError):
            parse_fred_csv(path, "M")

    def test_monthly_dates_must_be_period_starts(self, tmp_path):
        # If FRED ever switched to period-end labels, shifting again would
        # misalign every series by a month. Fail instead.
        path = tmp_path / "X.csv"
        path.write_text("observation_date,X\n2025-01-31,1\n")
        with pytest.raises(SourceFormatError):
            parse_fred_csv(path, "M")


class TestYahoo:
    def test_float32_noise_is_rounded_and_timezone_dropped(self, tmp_path):
        path = tmp_path / "gspc.csv"
        path.write_text(
            "Date,Open,High,Low,Close,Adj Close,Volume\n"
            "1928-01-03 00:00:00-05:00,17.760000228881836,17.760000228881836,"
            "17.760000228881836,17.760000228881836,17.760000228881836,0\n"
        )
        frame = parse_yahoo_csv(path)
        assert frame.index[0] == pd.Timestamp("1928-01-03")
        assert frame.index.tz is None
        assert frame["close"].iloc[0] == 17.76

    def test_duplicate_dates_raise(self, tmp_path):
        path = tmp_path / "gspc.csv"
        row = "2020-01-02 00:00:00-05:00,1,1,1,1,1,0\n"
        path.write_text("Date,Open,High,Low,Close,Adj Close,Volume\n" + row + row)
        with pytest.raises(SourceFormatError):
            parse_yahoo_csv(path)

    def test_unexpected_columns_raise(self, tmp_path):
        path = tmp_path / "gspc.csv"
        path.write_text("Date,Close\n2020-01-02,1\n")
        with pytest.raises(SourceFormatError):
            parse_yahoo_csv(path)


def test_cboe_us_style_dates(tmp_path):
    path = tmp_path / "VIX_History.csv"
    path.write_text("DATE,OPEN,HIGH,LOW,CLOSE\n01/02/1990,17.24,17.24,17.24,17.24\n")
    frame = parse_cboe_vix(path)
    assert frame.index[0] == pd.Timestamp("1990-01-02")
    assert frame["close"].iloc[0] == 17.24


class TestShillerWorkbook:
    @staticmethod
    def _data() -> pd.DataFrame:
        months = pd.date_range("1871-08-31", "1871-12-31", freq="ME")
        return pd.DataFrame(
            {
                "price": [4.8, 4.84, 4.59, 4.64, 4.74],
                "dividend": [0.26] * 4 + [np.nan],
                "earnings": [0.4] * 5,
                "cpi": [12.5] * 5,
                "long_rate": [5.3] * 5,
                "cape": [np.nan] * 5,
            },
            index=months,
        )

    def test_parses_values_dates_and_notes(self, tmp_path):
        path = tmp_path / "ie_data.xlsx"
        write_shiller_workbook(path, self._data(), notes=("Nov/Dec CPI estimated",))
        workbook = parse_shiller(path)

        assert workbook.data.index[2] == pd.Timestamp("1871-10-31")
        assert workbook.data.loc["1871-10-31", "price"] == pytest.approx(4.59)
        assert np.isnan(workbook.data.loc["1871-12-31", "dividend"])  # not filled
        assert workbook.notes == ["Nov/Dec CPI estimated"]

    def test_layout_change_is_detected(self, tmp_path):
        header = SHILLER_HEADER.copy()
        header[2], header[3] = header[3], header[2]  # dividends and earnings swapped
        path = tmp_path / "ie_data.xlsx"
        write_shiller_workbook(path, self._data(), header=header)
        with pytest.raises(SourceFormatError, match="layout changed"):
            parse_shiller(path)
