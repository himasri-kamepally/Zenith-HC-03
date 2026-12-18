"""Safe demo workflow reset script (requires explicit confirmation)."""

from __future__ import annotations

import argparse

from h3_readmission.api.service import H3ApplicationService


def main() -> None:
    ap = argparse.ArgumentParser(description="Reset simulated HC-03 workflow state")
    ap.add_argument("--confirm", required=True, help="Must equal RESET_DEMO_WORKFLOW")
    args = ap.parse_args()
    if args.confirm != "RESET_DEMO_WORKFLOW":
        raise SystemExit("Aborted: pass --confirm RESET_DEMO_WORKFLOW to proceed.")
    svc = H3ApplicationService()
    svc.initialize()
    assert svc.engine is not None
    svc.db.reset_demo_state("cli_admin", "admin", str(svc.cfg.get("version", "1.0.0")), svc.engine.version)
    print("Demo workflow state reset successfully.")


if __name__ == "__main__":
    main()
