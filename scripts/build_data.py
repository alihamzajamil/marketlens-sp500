"""Download (optionally) and build the MarketLens datasets.

Usage:
    uv run python scripts/build_data.py              # rebuild from the latest snapshot
    uv run python scripts/build_data.py --download   # take a new snapshot first
    uv run python scripts/build_data.py --snapshot 20261207T070637Z
"""

from __future__ import annotations

import argparse
import logging
import sys

from marketlens.config import Paths, load_settings
from marketlens.ingest.download import download_snapshot
from marketlens.pipeline import ValidationFailed, build


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    source = parser.add_mutually_exclusive_group()
    source.add_argument(
        "--download", action="store_true", help="download a new snapshot, then build it"
    )
    source.add_argument(
        "--snapshot", help="snapshot id to build (default: from config, usually latest)"
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    settings, paths = load_settings(), Paths.default()

    snapshot = download_snapshot(settings, paths) if args.download else args.snapshot
    try:
        result = build(paths, settings, snapshot)
    except ValidationFailed as exc:
        logging.error("%s", exc)
        return 1

    for name, frame in result.processed.items():
        first, last = frame.index[0], frame.index[-1]
        print(f"{name:<26} {len(frame):>7,} rows  {first:%Y-%m-%d} to {last:%Y-%m-%d}")
    print(f"Quality report: {result.report_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
