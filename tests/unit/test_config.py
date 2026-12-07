from __future__ import annotations

import pytest

from marketlens.config import DEFAULT_CONFIG, load_settings


def test_project_config_loads(settings):
    assert settings.yahoo_tickers["sp500_price"] == "^GSPC"
    columns = settings.fred_by_column()
    assert columns["cpi_nsa"].series_id == "CPIAUCNS"
    # NBER dates are published long after the fact and must never get a lag.
    assert columns["nber_recession"].lag_months is None


def test_unknown_frequency_is_rejected(tmp_path):
    config = tmp_path / "sources.toml"
    config.write_text(DEFAULT_CONFIG.read_text().replace('frequency = "Q"', 'frequency = "W"'))
    with pytest.raises(ValueError, match="unknown frequency"):
        load_settings(config)
