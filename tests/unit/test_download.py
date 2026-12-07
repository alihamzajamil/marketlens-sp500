from __future__ import annotations

import pytest

from marketlens.config import FredSeries, load_settings
from marketlens.ingest.download import IngestError, find_shiller_link, fred_url

PATTERN = load_settings().shiller_link_pattern


def test_finds_versioned_workbook_link():
    html = (
        '<a href="//img1.wsimg.com/x/downloads/abc/Fig3-1.xls?ver=1">Fig</a>'
        '<a href="//img1.wsimg.com/x/downloads/def/ie_data.xls?ver=1796">Data</a>'
    )
    assert (
        find_shiller_link(html, PATTERN)
        == "https://img1.wsimg.com/x/downloads/def/ie_data.xls?ver=1796"
    )


def test_repeated_identical_link_is_fine():
    link = '<a href="//host/ie_data.xls?ver=1">'
    assert find_shiller_link(link + link, PATTERN) == "https://host/ie_data.xls?ver=1"


def test_missing_link_explains_how_to_pin_the_file():
    with pytest.raises(IngestError, match="file_url"):
        find_shiller_link("<html>moved</html>", PATTERN)


def test_conflicting_links_are_refused():
    html = '<a href="//a/ie_data.xls?ver=1"><a href="//b/ie_data.xls?ver=2">'
    with pytest.raises(IngestError, match="Ambiguous"):
        find_shiller_link(html, PATTERN)


def test_fred_url():
    series = FredSeries("CPIAUCNS", "cpi_nsa", "M", 1)
    assert fred_url("https://fred.example/graph/fredgraph.csv", series).endswith("?id=CPIAUCNS")
