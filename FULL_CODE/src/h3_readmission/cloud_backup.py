"""SQLite snapshot backup and verification utility (local filesystem and optional Amazon S3)."""

from __future__ import annotations

import gzip
import hashlib
import os
import shutil
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def _sha256_bytes(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def create_sqlite_snapshot(db_path: Path, backup_dir: Path, compress: bool = True) -> dict[str, Any]:
    """Create a transactionally consistent hot snapshot using SQLite online backup API."""
    if not db_path.exists():
        raise FileNotFoundError(f"SQLite database not found: {db_path}")
    backup_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    raw_snap = backup_dir / f"{db_path.stem}_{ts}.db"

    with closing(sqlite3.connect(db_path, timeout=30.0)) as src, closing(sqlite3.connect(raw_snap)) as dst:
        src.backup(dst)

    # Verify snapshot integrity before archiving
    with closing(sqlite3.connect(raw_snap)) as chk:
        integrity = chk.execute("PRAGMA integrity_check;").fetchone()[0]
        if str(integrity).lower() != "ok":
            raise RuntimeError(f"Backup SQLite integrity check failed: {integrity}")

    source_bytes = db_path.stat().st_size
    final_path = raw_snap
    if compress:
        gz_path = backup_dir / f"{raw_snap.name}.gz"
        with open(raw_snap, "rb") as f_in, gzip.open(gz_path, "wb", compresslevel=6) as f_out:
            shutil.copyfileobj(f_in, f_out)
        raw_snap.unlink()
        final_path = gz_path

    return {
        "snapshot_path": str(final_path),
        "source_bytes": source_bytes,
        "size_bytes": final_path.stat().st_size,
        "sha256": _sha256_bytes(final_path),
        "created_at_utc": ts,
        "integrity_check": "ok",
    }


def restore_sqlite_snapshot(snapshot_path: Path, target_db_path: Path, expected_sha256: str | None = None) -> dict[str, Any]:
    """Restore and verify a compressed or raw SQLite snapshot to target_db_path."""
    if not snapshot_path.exists():
        raise FileNotFoundError(f"Snapshot missing: {snapshot_path}")
    actual_sha = _sha256_bytes(snapshot_path)
    if expected_sha256 and actual_sha != expected_sha256:
        raise ValueError("Snapshot SHA-256 verification failed before restore.")

    target_db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_restore = target_db_path.with_suffix(".restoring.db")
    if snapshot_path.suffix == ".gz":
        with gzip.open(snapshot_path, "rb") as f_in, open(tmp_restore, "wb") as f_out:
            shutil.copyfileobj(f_in, f_out)
    else:
        shutil.copy2(snapshot_path, tmp_restore)

    with closing(sqlite3.connect(tmp_restore)) as chk:
        integrity = chk.execute("PRAGMA integrity_check;").fetchone()[0]
        if str(integrity).lower() != "ok":
            raise RuntimeError(f"Restored DB failed integrity check: {integrity}")
        n_enc = int(chk.execute("SELECT COUNT(*) FROM encounters_index").fetchone()[0])

    tmp_restore.replace(target_db_path)
    return {"restored_db_path": str(target_db_path), "integrity_check": "ok", "encounters_count": n_enc}


def upload_snapshot_to_s3(snapshot_path: Path, bucket: str, key_prefix: str = "backups/sqlite", region: str = "ap-south-1") -> dict[str, Any]:
    """Upload a local SQLite backup archive to encrypted Amazon S3 using boto3."""
    try:
        import boto3  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError("boto3 is required for S3 backup upload (install in cloud image or runtime).") from exc

    key = f"{key_prefix.strip('/')}/{snapshot_path.name}"
    client = boto3.client("s3", region_name=region)
    client.upload_file(
        str(snapshot_path),
        bucket,
        key,
        ExtraArgs={"ServerSideEncryption": "AES256"},
    )
    return {"s3_uri": f"s3://{bucket}/{key}", "bucket": bucket, "key": key, "sse": "AES256"}


if __name__ == "__main__":
    import json
    import sys

    db = Path(os.environ.get("H3_DB_PATH", "FULL_CODE/data/h3_app.db"))
    out_dir = Path(os.environ.get("H3_BACKUP_DIR", "FULL_CODE/reports/backups"))
    meta = create_sqlite_snapshot(db, out_dir, compress=True)
    bucket = os.environ.get("H3_BACKUP_S3_BUCKET", "").strip()
    if bucket:
        meta["s3"] = upload_snapshot_to_s3(
            Path(meta["snapshot_path"]),
            bucket=bucket,
            region=os.environ.get("AWS_REGION", "ap-south-1"),
        )
    print(json.dumps(meta, indent=2))
    sys.exit(0)
