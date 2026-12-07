"""Download every configured source into a new snapshot.

Each fetcher returns the response body untouched. Parsing happens later in
``marketlens.processing``; keeping the two apart means a parser bug can be fixed
and re-run against the same bytes without downloading again.
"""

from __future__ import annotations

import logging
import re
from urllib.parse import urlencode

import requests
import yfinance as yf
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from marketlens.config import FredSeries, HttpSettings, Paths, Settings
from marketlens.ingest.snapshot import SnapshotWriter

log = logging.getLogger(__name__)


class IngestError(RuntimeError):
    pass


def build_session(http: HttpSettings) -> requests.Session:
    retry = Retry(
        total=http.retries,
        backoff_factor=2.0,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({"GET"}),
    )
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=retry))
    session.mount("http://", HTTPAdapter(max_retries=retry))
    return session


def fetch(session: requests.Session, url: str, timeout: float) -> bytes:
    response = session.get(url, timeout=timeout)
    response.raise_for_status()
    if not response.content:
        raise IngestError(f"Empty response from {url}")
    return response.content


def fred_url(base_url: str, series: FredSeries) -> str:
    return f"{base_url}?{urlencode({'id': series.series_id})}"


def find_shiller_link(page_html: str, pattern: str) -> str:
    """Return the workbook URL from the shillerdata.com landing page."""
    matches = re.findall(pattern, page_html)
    if not matches:
        raise IngestError(
            "Could not find the ie_data.xls link on the Shiller page. The page layout may "
            "have changed; set shiller.file_url in config/sources.toml to pin the file."
        )
    if len(set(matches)) > 1:
        raise IngestError(f"Ambiguous Shiller workbook links: {sorted(set(matches))}")
    link = matches[0]
    return f"https:{link}" if link.startswith("//") else link


def download_yahoo(settings: Settings, writer: SnapshotWriter) -> None:
    for name, ticker in settings.yahoo_tickers.items():
        log.info("Yahoo: %s (%s)", ticker, name)
        frame = yf.Ticker(ticker).history(
            start=settings.yahoo_start, interval="1d", auto_adjust=False, actions=False
        )
        if frame.empty:
            raise IngestError(f"yfinance returned no rows for {ticker}")
        # yfinance hands back a DataFrame rather than the HTTP body, so its CSV
        # serialisation is our raw form. The provenance string records exactly how
        # it was requested.
        provenance = (
            f"yfinance {yf.__version__}: Ticker({ticker!r}).history("
            f"start={settings.yahoo_start!r}, interval='1d', auto_adjust=False)"
        )
        writer.add("yahoo", f"{name}.csv", frame.to_csv().encode(), provenance)


def download_fred(settings: Settings, session: requests.Session, writer: SnapshotWriter) -> None:
    for series in settings.fred_series:
        url = fred_url(settings.fred_base_url, series)
        log.info("FRED: %s", series.series_id)
        writer.add(
            "fred",
            f"{series.series_id}.csv",
            fetch(session, url, settings.http.timeout_seconds),
            url,
        )


def download_cboe(settings: Settings, session: requests.Session, writer: SnapshotWriter) -> None:
    log.info("CBOE: VIX history")
    content = fetch(session, settings.cboe_vix_url, settings.http.timeout_seconds)
    writer.add("cboe", "VIX_History.csv", content, settings.cboe_vix_url)


def download_shiller(settings: Settings, session: requests.Session, writer: SnapshotWriter) -> None:
    url = settings.shiller_file_url
    if not url:
        page = fetch(session, settings.shiller_page_url, settings.http.timeout_seconds)
        url = find_shiller_link(
            page.decode("utf-8", errors="replace"), settings.shiller_link_pattern
        )
    log.info("Shiller: %s", url)
    writer.add("shiller", "ie_data.xls", fetch(session, url, settings.http.timeout_seconds), url)


def download_snapshot(settings: Settings, paths: Paths) -> str:
    """Download all sources into a new snapshot and return its id.

    Any failure aborts the run and leaves the snapshot marked incomplete; a
    partial snapshot is never processed.
    """
    writer = SnapshotWriter(paths.raw)
    log.info("Creating snapshot %s", writer.snapshot_id)
    with build_session(settings.http) as session:
        download_yahoo(settings, writer)
        download_fred(settings, session, writer)
        download_cboe(settings, session, writer)
        download_shiller(settings, session, writer)
    writer.finalize()
    return writer.snapshot_id
