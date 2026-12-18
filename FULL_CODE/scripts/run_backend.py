"""Start the local offline HC-03 FastAPI backend (127.0.0.1:8000)."""

from __future__ import annotations

import os

import uvicorn


def main() -> None:
    host = os.environ.get("H3_HOST", "127.0.0.1")
    port = int(os.environ.get("H3_PORT", "8000"))
    uvicorn.run("h3_readmission.api.app:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    main()
