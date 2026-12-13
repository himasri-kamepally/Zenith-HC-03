# Team Lead & System Architecture Briefing — Manas

## Role & Ownership
- Overall system architecture, end-to-end integration (ML engine -> FastAPI -> SQLite -> React/Vite), live demo execution, and surprise-challenge coordination.

## Key Technical Decisions to Defend
1. **Local-First Offline Architecture:** Zero external AI APIs. Frozen `CatBoostClassifier` (`h3_prod_v1.0.0`), `ICD10Normalizer`, TreeSHAP, and built React `dist/` all run on `127.0.0.1` via `launch_demo.bat` / `launch_app.py`.
2. **Two Explicit Ranking Modes:** Official evaluation mode (`select_official_top_k_encounters`) preserves every encounter ID for scoring; Operational mode (`build_operational_weekly_call_list`) collapses HIGH-confidence duplicates so 50 unique patients are contacted.
3. **Persistence & Auditability:** SQLite (`CareAppDB`) with transactional state transitions, optimistic conflict protection, and SHA-256 hash-chained audit logs.
4. **Known Limitations:** Prototype RBAC (not HIPAA/hospital SSO), semi-independent internal holdout, and `390px` mobile horizontal table scroll.
