"""Immutable raw-data snapshots.

A snapshot is one download run: every source file saved byte-for-byte under
``data/raw/<snapshot_id>/<source>/`` with a ``manifest.json`` recording where each
file came from and its SHA-256. Processing always reads from a named snapshot,
which is what makes a build reproducible after the sources have moved on.

Snapshots are never modified after creation. A failed download leaves the
manifest marked incomplete, and incomplete snapshots are never picked as
"latest".
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

MANIFEST_NAME = "manifest.json"


class SnapshotError(RuntimeError):
    pass


@dataclass(frozen=True)
class RawFile:
    source: str
    path: str  # relative to the snapshot directory
    url: str
    retrieved_at: str
    sha256: str
    size_bytes: int


def new_snapshot_id(now: datetime | None = None) -> str:
    now = now or datetime.now(UTC)
    return now.strftime("%Y%m%dT%H%M%SZ")


class SnapshotWriter:
    """Writes one snapshot. Create it, ``add`` each file, then ``finalize``."""

    def __init__(self, raw_dir: Path, snapshot_id: str | None = None) -> None:
        self.snapshot_id = snapshot_id or new_snapshot_id()
        self.directory = raw_dir / self.snapshot_id
        if self.directory.exists():
            raise SnapshotError(
                f"Snapshot {self.snapshot_id} already exists; snapshots are immutable"
            )
        self.directory.mkdir(parents=True)
        self.created_at = datetime.now(UTC).isoformat(timespec="seconds")
        self._files: list[RawFile] = []
        self._write_manifest(complete=False)

    def add(self, source: str, filename: str, content: bytes, url: str) -> RawFile:
        if not content:
            raise SnapshotError(f"Refusing to store an empty file for {source}/{filename}")

        relative = Path(source) / filename
        target = self.directory / relative
        if target.exists():
            raise SnapshotError(f"{relative} was already written to snapshot {self.snapshot_id}")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)

        record = RawFile(
            source=source,
            path=relative.as_posix(),
            url=url,
            retrieved_at=datetime.now(UTC).isoformat(timespec="seconds"),
            sha256=hashlib.sha256(content).hexdigest(),
            size_bytes=len(content),
        )
        self._files.append(record)
        # Rewritten after every file so a crash still leaves an accurate record.
        self._write_manifest(complete=False)
        return record

    def finalize(self) -> None:
        self._write_manifest(complete=True)

    def _write_manifest(self, *, complete: bool) -> None:
        manifest = {
            "snapshot_id": self.snapshot_id,
            "created_at": self.created_at,
            "complete": complete,
            "files": [asdict(f) for f in self._files],
        }
        (self.directory / MANIFEST_NAME).write_text(json.dumps(manifest, indent=2) + "\n")


def read_manifest(snapshot_dir: Path) -> dict[str, Any]:
    manifest_path = snapshot_dir / MANIFEST_NAME
    if not manifest_path.exists():
        raise SnapshotError(f"No manifest in {snapshot_dir}")
    manifest: dict[str, Any] = json.loads(manifest_path.read_text())
    return manifest


def list_complete_snapshots(raw_dir: Path) -> list[str]:
    if not raw_dir.exists():
        return []
    complete = []
    for candidate in sorted(p for p in raw_dir.iterdir() if p.is_dir()):
        manifest_path = candidate / MANIFEST_NAME
        if manifest_path.exists() and json.loads(manifest_path.read_text()).get("complete"):
            complete.append(candidate.name)
    return complete


def resolve_snapshot(raw_dir: Path, snapshot: str = "latest") -> Path:
    if snapshot == "latest":
        available = list_complete_snapshots(raw_dir)
        if not available:
            raise SnapshotError(
                f"No complete snapshot in {raw_dir}. Run `scripts/build_data.py --download` first."
            )
        # Ids are UTC timestamps, so lexical order is chronological order.
        return raw_dir / available[-1]

    snapshot_dir = raw_dir / snapshot
    if not read_manifest(snapshot_dir).get("complete"):
        raise SnapshotError(f"Snapshot {snapshot} is incomplete and cannot be processed")
    return snapshot_dir


def verify_snapshot(snapshot_dir: Path) -> None:
    """Re-hash every file against the manifest; raise if anything changed."""
    problems = []
    for entry in read_manifest(snapshot_dir)["files"]:
        path = snapshot_dir / entry["path"]
        if not path.exists():
            problems.append(f"missing {entry['path']}")
        elif hashlib.sha256(path.read_bytes()).hexdigest() != entry["sha256"]:
            problems.append(f"checksum mismatch for {entry['path']}")
    if problems:
        raise SnapshotError(
            f"Snapshot {snapshot_dir.name} failed verification: " + "; ".join(problems)
        )
