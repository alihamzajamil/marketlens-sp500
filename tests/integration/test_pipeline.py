"""End-to-end build on a synthetic snapshot: raw files -> interim -> processed -> report."""

from __future__ import annotations

import json
import re

import pandas as pd
import pytest

from marketlens.config import PROJECT_ROOT, Paths
from marketlens.pipeline import ValidationFailed, build
from marketlens.processing.construct import BASIS_MIXED, TR_OFFICIAL
from tests.helpers import build_synthetic_snapshot


@pytest.fixture
def built(tmp_path, settings):
    paths = Paths(tmp_path)
    snapshot_id = build_synthetic_snapshot(paths.raw, settings)
    return paths, snapshot_id, build(paths, settings)


def test_outputs_are_written(built):
    paths, snapshot_id, result = built
    assert result.snapshot_id == snapshot_id
    for name in ["market_daily", "market_monthly", "macro_monthly", "macro_monthly_available"]:
        assert (paths.processed / f"{name}.parquet").exists()
    assert (paths.interim / "shiller_monthly.parquet").exists()
    assert json.loads((paths.processed / "build.json").read_text())["snapshot_id"] == snapshot_id


def test_parquet_round_trip_preserves_tables(built):
    paths, _, result = built
    reloaded = pd.read_parquet(paths.processed / "market_monthly.parquet")
    pd.testing.assert_frame_equal(reloaded, result.processed["market_monthly"], check_freq=False)


def test_splices_land_where_the_sources_change(built):
    _, _, result = built
    daily, monthly = result.processed["market_daily"], result.processed["market_monthly"]

    # The official index starts 1928-03-01, so its first *return* is the next day.
    assert daily["tr_source"].loc["1928-03-02"] == TR_OFFICIAL
    assert daily["tr_source"].loc["1928-03-01"] != TR_OFFICIAL

    assert monthly.index[0] == pd.Timestamp("1927-06-30")
    assert monthly.loc["1927-12-31", "return_basis"] == BASIS_MIXED
    assert monthly.loc["1927-12-31", "price"] == 100.0  # the 1927-12-30 close


def test_known_cpi_gap_is_interpolated_and_flagged(built):
    _, _, result = built
    monthly = result.processed["market_monthly"]
    assert monthly["cpi_interpolated"].sum() == 1
    assert monthly.loc["1928-03-31", "cpi_interpolated"]
    # The fixture's CPI grows 1% a month, so the geometric midpoint is exact.
    assert monthly.loc["1928-03-31", "inflation"] == pytest.approx(0.01)


def test_macro_values_appear_after_their_publication_lag(built):
    _, _, result = built
    reference, available = (
        result.processed["macro_monthly"],
        result.processed["macro_monthly_available"],
    )
    assert available.loc["1928-02-29", "cpi_nsa"] == reference.loc["1928-01-31", "cpi_nsa"]
    assert "nber_recession" not in available.columns


def test_report_records_the_build(built):
    paths, snapshot_id, _ = built
    report = (paths.reports / "data_quality_report.md").read_text()
    assert snapshot_id in report
    assert "0 fail" in report
    assert "Splices, fills and exclusions" in report
    assert "Synthetic workbook for tests" in report


def test_every_processed_column_is_documented(built):
    _, _, result = built
    dictionary = (PROJECT_ROOT / "docs" / "DATA_DICTIONARY.md").read_text()
    documented = set(re.findall(r"`([a-z0-9_]+)`", dictionary))
    for name, frame in result.processed.items():
        undocumented = set(frame.columns) - documented
        assert not undocumented, f"{name} has undocumented columns: {sorted(undocumented)}"


def test_failed_validation_publishes_nothing(tmp_path, settings):
    # An official index drifting 1bp a day away from the construction breaks the
    # tracking tolerance; the build must stop before writing processed data.
    paths = Paths(tmp_path)
    build_synthetic_snapshot(paths.raw, settings, official_drift=0.0001)
    with pytest.raises(ValidationFailed, match="tracking"):
        build(paths, settings)
    assert not (paths.processed / "market_daily.parquet").exists()
    assert "FAILED" in (paths.reports / "data_quality_report.md").read_text()
