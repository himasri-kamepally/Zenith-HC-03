"""Cloud infrastructure sizing benchmark for ZENITH'26 HC-03 Lumera.

Measures actual backend startup latency, process RSS memory footprint,
single-patient inference latency (p50/p95), 500-patient batch scoring latency,
concurrent 10-thread API access, and verified SQLite backup/restore timings.
"""

from __future__ import annotations

import concurrent.futures
import io
import json
import os
import secrets
import statistics
import sys
import tempfile
import time
from pathlib import Path

import pandas as pd
from fastapi.testclient import TestClient

from h3_readmission.api.app import create_app
from h3_readmission.cloud_backup import create_sqlite_snapshot, restore_sqlite_snapshot
from h3_readmission.config import get_paths


def _get_rss_mb() -> float:
    """Return current process resident set size (RSS) in MiB."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD),
                ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        counters = PROCESS_MEMORY_COUNTERS()
        counters.cb = ctypes.sizeof(PROCESS_MEMORY_COUNTERS)
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        k32.K32GetProcessMemoryInfo.argtypes = [
            wintypes.HANDLE,
            ctypes.POINTER(PROCESS_MEMORY_COUNTERS),
            wintypes.DWORD,
        ]
        k32.K32GetProcessMemoryInfo.restype = wintypes.BOOL
        handle = k32.GetCurrentProcess()
        if k32.K32GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb):
            return round(counters.WorkingSetSize / (1024 * 1024), 2)
    status_file = Path("/proc/self/status")
    if status_file.exists():
        for line in status_file.read_text(encoding="utf-8").splitlines():
            if line.startswith("VmRSS:"):
                kb = float(line.split()[1])
                return round(kb / 1024.0, 2)
    return 0.0


def main() -> None:
    os.environ["H3_LOCAL_DEMO_MODE"] = "0"
    os.environ["H3_REQUIRE_PROD_SECRET"] = "1"
    os.environ["H3_AUTH_SECRET"] = secrets.token_urlsafe(32)
    os.environ["H3_STAFF_PASSWORD_ADMIN"] = secrets.token_urlsafe(24)
    os.environ["H3_RATE_LIMIT_ENABLED"] = "0"

    paths = get_paths()
    paths.reports_dir.mkdir(parents=True, exist_ok=True)
    rss_before_mb = _get_rss_mb()

    single_payload = {
        "admit_date": "2025-11-20",
        "discharge_date": "2025-11-24",
        "age": 72,
        "sex": "M",
        "payer_type": "PM-JAY (Ayushman Bharat)",
        "admission_type": "Emergency",
        "department": "General Medicine",
        "primary_dx_code": "I50.0",
        "n_secondary_dx": 2,
        "length_of_stay_days": 4,
        "prior_admissions_6m": 2,
        "prior_admissions_12m": 3,
        "prior_ed_visits_12m": 1,
        "discharge_disposition": "Home",
        "n_discharge_medications": 9,
        "followup_scheduled": "N",
    }

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        tmp_path = Path(tmp)
        db_path = tmp_path / "cloud_sizing.db"

        t0 = time.perf_counter()
        app_cold = create_app(db_path=db_path)
        with TestClient(app_cold) as client:
            cold_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            rss_after_load_mb = _get_rss_mb()

            ready = client.get("/api/v1/health/ready")
            assert ready.status_code == 200, ready.text

            tok = client.post(
                "/api/v1/auth/login",
                json={"username": "admin", "password": os.environ["H3_STAFF_PASSWORD_ADMIN"]},
            ).json()["access_token"]
            hdr = {"Authorization": f"Bearer {tok}"}

            # Single-patient inference latency over 15 requests (skip first JIT warmup)
            single_latencies: list[float] = []
            for idx in range(16):
                payload = dict(single_payload, age=60 + idx)
                ts = time.perf_counter()
                res = client.post("/api/v1/predictions/single", headers=hdr, json=payload)
                assert res.status_code == 200, res.text
                elapsed_ms = (time.perf_counter() - ts) * 1000.0
                if idx > 0:
                    single_latencies.append(elapsed_ms)

            # 500-patient batch upload CSV benchmark (slice from official synthetic test schema)
            batch_df = pd.read_csv(paths.test_csv).head(500).copy()
            batch_df["encounter_id"] = [f"CLOUD-BENCH-{i:04d}" for i in range(len(batch_df))]
            csv_bytes = batch_df.to_csv(index=False).encode("utf-8")
            ts_batch = time.perf_counter()
            res_batch = client.post(
                "/api/v1/predictions/upload",
                headers=hdr,
                files={"file": ("batch_500.csv", io.BytesIO(csv_bytes), "text/csv")},
            )
            assert res_batch.status_code == 200, res_batch.text
            batch_500_ms = round((time.perf_counter() - ts_batch) * 1000.0, 2)

            # Concurrent 10-thread dashboard/read latency
            concurrent_latencies: list[float] = []

            def _worker(i: int) -> float:
                url = "/api/v1/dashboard" if i % 2 == 0 else "/api/v1/patients?page=1&page_size=25"
                s = time.perf_counter()
                r = client.get(url, headers=hdr)
                assert r.status_code == 200, r.text
                return (time.perf_counter() - s) * 1000.0

            t_conc = time.perf_counter()
            with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
                concurrent_latencies = list(pool.map(_worker, range(20)))
            concurrent_total_ms = round((time.perf_counter() - t_conc) * 1000.0, 2)

            # SQLite snapshot + restore verification
            backup_dir = tmp_path / "backups"
            snap_meta = create_sqlite_snapshot(db_path, backup_dir, compress=True)
            restored_db = tmp_path / "restored.db"
            restore_meta = restore_sqlite_snapshot(
                Path(snap_meta["snapshot_path"]),
                restored_db,
                expected_sha256=snap_meta["sha256"],
            )

        t1 = time.perf_counter()
        app_warm = create_app(db_path=db_path)
        with TestClient(app_warm) as client_w:
            warm_ms = round((time.perf_counter() - t1) * 1000.0, 2)
            assert client_w.get("/api/v1/health/ready").status_code == 200

        rss_peak_mb = _get_rss_mb()

    sorted_single = sorted(single_latencies)
    p95_idx = min(len(sorted_single) - 1, max(0, int(0.95 * len(sorted_single)) - 1))
    sorted_conc = sorted(concurrent_latencies)
    conc_p95_idx = min(len(sorted_conc) - 1, max(0, int(0.95 * len(sorted_conc)) - 1))

    result = {
        "cold_startup_ms": cold_ms,
        "warm_startup_ms": warm_ms,
        "rss_before_load_mb": rss_before_mb,
        "rss_after_load_mb": rss_after_load_mb,
        "rss_peak_mb": rss_peak_mb,
        "single_inference_p50_ms": round(statistics.median(single_latencies), 2),
        "single_inference_p95_ms": round(sorted_single[p95_idx], 2),
        "batch_500_predictions_ms": batch_500_ms,
        "batch_500_per_record_ms": round(batch_500_ms / 500.0, 3),
        "concurrent_20_reqs_10_threads_total_ms": concurrent_total_ms,
        "concurrent_req_p95_ms": round(sorted_conc[conc_p95_idx], 2),
        "sqlite_db_bytes": snap_meta["source_bytes"],
        "sqlite_snapshot_gz_bytes": snap_meta["size_bytes"],
        "backup_integrity_check": snap_meta["integrity_check"],
        "restore_verified": restore_meta["integrity_check"] == "ok",
        "recommended_ecs_task": {
            "cpu": "512 (0.5 vCPU)",
            "memory_mb": 2048,
            "headroom_factor": round(2048 / max(rss_peak_mb, 1.0), 2),
        },
    }

    out_path = paths.reports_dir / "cloud_sizing_benchmark.json"
    out_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
