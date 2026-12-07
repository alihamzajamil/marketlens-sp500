"""Build interim and processed datasets from a raw snapshot.

Stages:
  1. resolve and verify the snapshot (checksums against its manifest)
  2. parse every raw file -> data/interim/
  3. construct market and macro panels
  4. validate; refuse to publish processed data if any check fails
  5. write data/processed/ and reports/data_quality_report.md

Nothing here touches the network, so a build is fully reproducible from a
snapshot.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from marketlens.config import Paths, Settings
from marketlens.ingest.snapshot import read_manifest, resolve_snapshot, verify_snapshot
from marketlens.processing.construct import build_daily_market, build_monthly_market
from marketlens.processing.macro import (
    availability_lags,
    build_macro_monthly,
    lag_to_availability,
    quarterly_carry,
)
from marketlens.processing.sources import parse_snapshot
from marketlens.quality.report import render_report, summarize_tables
from marketlens.quality.validation import validate

log = logging.getLogger(__name__)

REPORT_NAME = "data_quality_report.md"


class ValidationFailed(RuntimeError):
    pass


@dataclass(frozen=True)
class BuildResult:
    snapshot_id: str
    processed: dict[str, pd.DataFrame]
    report_path: Path


def build(paths: Paths, settings: Settings, snapshot: str | None = None) -> BuildResult:
    snapshot_dir = resolve_snapshot(paths.raw, snapshot or settings.active_snapshot)
    verify_snapshot(snapshot_dir)
    manifest = read_manifest(snapshot_dir)
    as_of = pd.Timestamp(manifest["created_at"]).tz_convert(None).normalize()
    log.info("Building from snapshot %s", snapshot_dir.name)

    parsed = parse_snapshot(snapshot_dir, settings)
    interim = parsed.interim_tables()
    _write_tables(interim, paths.interim)

    specs = settings.fred_by_column()
    daily = build_daily_market(parsed.sp500_price, parsed.sp500_tr, parsed.vix, parsed.shiller.data)
    monthly = build_monthly_market(daily, parsed.shiller.data, parsed.fred["cpi_nsa"])
    macro = build_macro_monthly(parsed.fred, specs)
    lags = availability_lags(specs, list(macro.columns))
    macro_available = lag_to_availability(macro, lags, quarterly_carry(specs, lags))

    processed = {
        "market_daily": daily,
        "market_monthly": monthly,
        "macro_monthly": macro,
        "macro_monthly_available": macro_available,
    }

    validation = validate(parsed, settings, daily, monthly, as_of)
    built_at = datetime.now(UTC).isoformat(timespec="seconds")
    report = render_report(
        manifest,
        built_at,
        summarize_tables(interim),
        summarize_tables(processed),
        validation,
        parsed.shiller.notes,
    )
    paths.reports.mkdir(parents=True, exist_ok=True)
    report_path = paths.reports / REPORT_NAME
    report_path.write_text(report)

    if validation.failed:
        # The report is still written so the failure can be investigated, but
        # processed data from a failed build is never published.
        names = "; ".join(f"{c.dataset}: {c.check}" for c in validation.failed)
        raise ValidationFailed(
            f"{len(validation.failed)} checks failed ({names}). See {report_path}."
        )

    _write_tables(processed, paths.processed)
    (paths.processed / "build.json").write_text(
        json.dumps(
            {
                "snapshot_id": manifest["snapshot_id"],
                "built_at": built_at,
                "tables": {name: len(frame) for name, frame in processed.items()},
                "availability_lags_months": lags,
            },
            indent=2,
        )
        + "\n"
    )
    log.info("Build complete; report at %s", report_path)
    return BuildResult(
        snapshot_id=manifest["snapshot_id"], processed=processed, report_path=report_path
    )


def _write_tables(tables: dict[str, pd.DataFrame], directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for name, frame in tables.items():
        frame.to_parquet(directory / f"{name}.parquet")
