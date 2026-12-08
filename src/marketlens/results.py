"""Read the precomputed tables in ``data/results/`` (used by the dashboard).

The analysis scripts write every table as Parquet (index kept) and CSV. M2
predates that convention and wrote CSV only, so a table is read from Parquet
when it exists and from CSV otherwise. Nothing here computes anything: a
missing table means its milestone script has not been run.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from marketlens.config import Paths

# The script that writes each milestone's results, for error messages.
RUNNERS = {
    "m2": "scripts/run_m2_analysis.py",
    "m3": "scripts/run_m3_analysis.py",
    "m4": "scripts/run_m4_analysis.py",
    "m5": "scripts/run_m5_analysis.py",
    "m6": "scripts/run_m6_analysis.py",
    "m7": "scripts/run_m7_analysis.py",
}


class MissingResultError(FileNotFoundError):
    """A results table that the dashboard needs has not been generated."""

    def __init__(self, milestone: str, name: str, directory: Path) -> None:
        runner = RUNNERS.get(milestone, "the analysis scripts")
        super().__init__(
            f"No result table '{name}' in {directory}. Run `uv run python {runner}` first."
        )
        self.milestone = milestone
        self.name = name


def results_dir(milestone: str, paths: Paths | None = None) -> Path:
    paths = paths or Paths.default()
    return paths.root / "data" / "results" / milestone


def load_result(milestone: str, name: str, paths: Paths | None = None) -> pd.DataFrame:
    """One results table, e.g. ``load_result("m3", "crash_database")``."""
    directory = results_dir(milestone, paths)
    parquet = directory / f"{name}.parquet"
    if parquet.exists():
        return pd.read_parquet(parquet)
    csv = directory / f"{name}.csv"
    if csv.exists():
        return pd.read_csv(csv)
    raise MissingResultError(milestone, name, directory)


def available(milestone: str, paths: Paths | None = None) -> bool:
    """Whether a milestone's results have been generated at all."""
    directory = results_dir(milestone, paths)
    return directory.is_dir() and any(directory.iterdir())
