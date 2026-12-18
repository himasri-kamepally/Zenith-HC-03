"""Initialize or migrate the HC-03 SQLite database and encounter index."""

from __future__ import annotations

import json

from h3_readmission.api.service import H3ApplicationService


def main() -> None:
    svc = H3ApplicationService()
    stats = svc.initialize()
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
