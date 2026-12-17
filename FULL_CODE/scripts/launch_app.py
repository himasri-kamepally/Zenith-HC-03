"""Single-command offline launcher for Chandrapuri District Hospital HC-03 Workbench."""

from __future__ import annotations

import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser

import uvicorn

from h3_readmission.config import get_paths


def main() -> None:
    paths = get_paths()
    dist_index = paths.full_code_root / "frontend" / "dist" / "index.html"
    if not dist_index.exists():
        print("ERROR: Production frontend build not found at FULL_CODE/frontend/dist/index.html.")
        print("Build it first: cd FULL_CODE/frontend && npm run build")
        sys.exit(1)

    if not paths.test_csv.exists():
        print(f"ERROR: Official dataset missing at {paths.test_csv}")
        sys.exit(1)

    prod_model = paths.project_root / "models" / "production" / "production_model.joblib"
    if not prod_model.exists():
        print(f"ERROR: Production model missing at {prod_model}")
        print("Reconstruct via: python -m h3_readmission.phase2_finalize")
        sys.exit(1)

    host = os.environ.get("H3_HOST", "127.0.0.1")
    if host in ("127.0.0.1", "localhost", "::1"):
        os.environ.setdefault("H3_LOCAL_DEMO_MODE", "1")
    if "H3_PORT" in os.environ:
        port = int(os.environ["H3_PORT"])
    else:
        port = 8000
        for candidate in [8000, 8010, 8011, 8012, 8020]:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                if sock.connect_ex((host, candidate)) != 0:
                    port = candidate
                    break
        if port != 8000:
            print(f"INFO: Port 8000 is occupied; using available local port {port}.")
    url = f"http://{host}:{port}"

    def _open_when_ready() -> None:
        for _ in range(60):
            try:
                with urllib.request.urlopen(f"{url}/api/v1/health", timeout=2) as resp:
                    if resp.status == 200:
                        print(f"HC-03 Workbench ready at {url}")
                        webbrowser.open(url)
                        return
            except Exception:
                time.sleep(0.5)

    threading.Thread(target=_open_when_ready, daemon=True).start()
    uvicorn.run("h3_readmission.api.app:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    main()
