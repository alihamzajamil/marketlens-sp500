"""The results loader and the dashboard's figure builders."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from marketlens.config import Paths
from marketlens.results import MissingResultError, available, load_result
from marketlens.viz import interactive


def write(root: Path, milestone: str) -> Path:
    directory = root / "data" / "results" / milestone
    directory.mkdir(parents=True)
    return directory


def test_parquet_is_preferred_and_keeps_its_index(tmp_path: Path) -> None:
    directory = write(tmp_path, "m3")
    frame = pd.DataFrame({"depth": [-0.1, -0.3]}, index=pd.Index([1, 2], name="episode"))
    frame.to_parquet(directory / "crash_database.parquet")
    pd.DataFrame({"depth": [9.9]}).to_csv(directory / "crash_database.csv", index=False)
    loaded = load_result("m3", "crash_database", Paths(tmp_path))
    pd.testing.assert_frame_equal(loaded, frame)


def test_csv_is_read_when_there_is_no_parquet(tmp_path: Path) -> None:
    directory = write(tmp_path, "m2")
    pd.DataFrame({"year": [1928], "total": [0.43]}).to_csv(directory / "years.csv", index=False)
    loaded = load_result("m2", "years", Paths(tmp_path))
    assert loaded.loc[0, "total"] == pytest.approx(0.43)


def test_missing_table_names_the_script_to_run(tmp_path: Path) -> None:
    write(tmp_path, "m7")
    with pytest.raises(MissingResultError, match="run_m7_analysis.py"):
        load_result("m7", "grid", Paths(tmp_path))
    assert not available("m6", Paths(tmp_path))


def test_growth_explorer_rebases_every_series_to_the_amount() -> None:
    dates = pd.date_range("2000-01-31", periods=4, freq="ME")
    levels = pd.DataFrame({"total": [1.0, 2.0, 4.0, 8.0], "real": [5.0, 5.0, 10.0, 10.0]}, dates)
    figure = interactive.growth_explorer(levels, dates[1], 100.0, "t")
    assert [trace.y[0] for trace in figure.data] == [100.0, 100.0]
    assert list(figure.data[0].y) == [100.0, 200.0, 400.0]
    assert figure.data[1].y[-1] == pytest.approx(200.0)


def test_annual_bars_colour_losses_red() -> None:
    figure = interactive.annual_bars(pd.Series([0.1, -0.2], index=[2000, 2001]), "t", "y")
    colors = list(figure.data[0].marker.color)
    assert colors[0] != colors[1]
    assert colors[1] == interactive.LOSS


def test_horizon_ranges_bar_spans_p10_to_p90() -> None:
    table = pd.DataFrame(
        {
            "horizon_years": [1, 5],
            "p10": [-0.1, 0.0],
            "p90": [0.3, 0.15],
            "median": [0.1, 0.08],
            "worst": [-0.6, -0.1],
            "best": [1.0, 0.3],
            "share_positive": [0.7, 0.9],
        }
    )
    bar = interactive.horizon_ranges(table, "t").data[0]
    total = np.asarray(bar.base, dtype=float) + np.asarray(bar.y, dtype=float)
    np.testing.assert_allclose(total, table["p90"])


def test_bucket_bars_darken_only_flagged_buckets() -> None:
    values = pd.Series([0.01, -0.02, 0.0], index=["Jan", "Sep", "Dec"])
    flagged = pd.Series([False, True, False], index=values.index)
    colors = list(interactive.bucket_bars(values, flagged, "t", "y").data[0].marker.color)
    assert colors == ["#b3b3b3", interactive.TEXT, "#b3b3b3"]


def test_calibration_and_risk_return_draw_one_trace_per_group() -> None:
    calibration = pd.DataFrame(
        {
            "forecast": ["base_rate", "base_rate", "logistic", "logistic"],
            "mean_forecast": [0.2, 0.4, 0.1, 0.5],
            "observed_rate": [0.25, 0.35, 0.2, 0.4],
            "months": [10, 10, 10, 10],
        }
    )
    # The diagonal plus one line per forecast.
    assert len(interactive.calibration_explorer(calibration, "t").data) == 3

    grid = pd.DataFrame(
        {
            "strategy": ["buy and hold", "200-day average", "50-day average"],
            "family": ["buy and hold", "moving average (daily)", "moving average (daily)"],
            "headline": [True, True, False],
            "volatility": [0.15, 0.11, 0.10],
            "cagr": [0.11, 0.10, 0.08],
            "sharpe": [0.5, 0.6, 0.4],
            "max_drawdown": [-0.5, -0.25, -0.3],
            "time_in_market": [1.0, 0.7, 0.6],
        }
    )
    figure = interactive.risk_return_explorer(grid, {}, "t")
    assert [trace.name for trace in figure.data] == ["buy and hold", "moving average (daily)"]
    assert list(figure.data[1].marker.size) == [14, 9]


def test_probability_explorer_works_without_a_detail_column() -> None:
    dates = pd.date_range("2000-01-31", periods=3, freq="ME")
    predictions = pd.DataFrame(
        {"outcome": [1.0, 0.0, np.nan], "base_rate": 0.6, "logistic": [0.5, 0.7, 0.6]}, dates
    )
    figure = interactive.probability_explorer(predictions, ["logistic"], None, "t")
    assert "worst fall" not in figure.data[0].hovertemplate
