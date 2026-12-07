from __future__ import annotations

import pytest

from marketlens.ingest.snapshot import (
    SnapshotError,
    SnapshotWriter,
    list_complete_snapshots,
    read_manifest,
    resolve_snapshot,
    verify_snapshot,
)


def _complete(raw_dir, snapshot_id):
    writer = SnapshotWriter(raw_dir, snapshot_id)
    writer.add("fred", "CPI.csv", b"observation_date,CPI\n", "https://example.test/cpi")
    writer.finalize()
    return writer


def test_manifest_records_files_and_completion(tmp_path):
    writer = SnapshotWriter(tmp_path, "20260101T000000Z")
    record = writer.add("fred", "CPI.csv", b"abc", "https://example.test/cpi")
    assert read_manifest(writer.directory)["complete"] is False

    writer.finalize()
    manifest = read_manifest(writer.directory)
    assert manifest["complete"] is True
    assert manifest["files"][0]["sha256"] == record.sha256
    assert manifest["files"][0]["size_bytes"] == 3


def test_snapshots_cannot_be_overwritten(tmp_path):
    _complete(tmp_path, "20260101T000000Z")
    with pytest.raises(SnapshotError, match="immutable"):
        SnapshotWriter(tmp_path, "20260101T000000Z")


def test_same_file_cannot_be_written_twice(tmp_path):
    writer = SnapshotWriter(tmp_path, "20260101T000000Z")
    writer.add("fred", "CPI.csv", b"a", "u")
    with pytest.raises(SnapshotError):
        writer.add("fred", "CPI.csv", b"b", "u")


def test_empty_download_is_rejected(tmp_path):
    writer = SnapshotWriter(tmp_path, "20260101T000000Z")
    with pytest.raises(SnapshotError, match="empty"):
        writer.add("fred", "CPI.csv", b"", "u")


def test_latest_ignores_incomplete_snapshots(tmp_path):
    _complete(tmp_path, "20260101T000000Z")
    SnapshotWriter(tmp_path, "20260201T000000Z")  # abandoned mid-download

    assert list_complete_snapshots(tmp_path) == ["20260101T000000Z"]
    assert resolve_snapshot(tmp_path).name == "20260101T000000Z"
    with pytest.raises(SnapshotError, match="incomplete"):
        resolve_snapshot(tmp_path, "20260201T000000Z")


def test_no_snapshot_gives_a_helpful_error(tmp_path):
    with pytest.raises(SnapshotError, match="--download"):
        resolve_snapshot(tmp_path)


def test_verification_detects_modified_files(tmp_path):
    writer = _complete(tmp_path, "20260101T000000Z")
    verify_snapshot(writer.directory)

    (writer.directory / "fred" / "CPI.csv").write_bytes(b"tampered")
    with pytest.raises(SnapshotError, match="checksum"):
        verify_snapshot(writer.directory)
