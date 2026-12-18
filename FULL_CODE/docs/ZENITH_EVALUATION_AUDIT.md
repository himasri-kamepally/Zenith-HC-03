# ZENITH’26 evaluation audit · Lumera HC-03

**Verdict: GO for the documented local HC-03 baseline demonstration. NO-GO for a claim of complete organizer compliance, physical-device verification, or public production readiness.**

Scope includes the official HC-03 problem statement and pack README, the repository’s Prototype Building Guidelines (both pages), the public event site, and the checklist pasted for this audit. The initial audit is recorded at commit `9cf3566`. A follow-up on `feature/lumera-core` reviewed the four supplied on-site Participant Guide photographs (slides 4, 5, 6 and 16). The confidential challenge remains unavailable. The public FAQ permits AI-generated hackathon code when participants understand it, and separately describes stricter Phase 1 PPT screening. The declaration applies to this source submission. [Official event site](https://www.zenith2k26.tech/) · [Official problem statements](https://www.zenith2k26.tech/problem-statements/).

## Compliance matrix

| Requirement | Status | Evidence or action still required |
| --- | --- | --- |
| Pause AWS and unrelated development | PASS | No deployment command was run. Work is isolated on the evaluation branch. |
| Names, imports, obsolete code and configuration | PASS | Removed the passwordless UI and unused hero asset, fixed imports and stale suppressions, bounded sensitive input paths, and split CORS validation from application setup. |
| Whole-repository style and complexity gate | FAIL | Focused Ruff checks and TypeScript checking pass. Broader Ruff and format checks still flag legacy style and large modules, including framework dependency defaults. No blanket suppression was added. |
| Separate UI, core decision logic, and model/data code | PASS | UI, API, wearable orchestration, SQLite persistence and framework-independent training and inference have separate modules and tests. Some service modules are still large. |
| Dependency lockfiles, configuration and schema | PASS | Fresh Python and npm installs used the existing pins. Gradle wrapper and dependency versions are committed. SQLite schema code remains and runtime databases are excluded. |
| Secret management and version-history audit | PASS | Legacy shared demo passwords were removed from current code and docs. Checked 745 named history objects on refs available at audit start, screening text blobs for common provider credentials, private keys and the historical fixtures. See findings below. |
| Backend RBAC, patient scope and bypass removal | PASS | Networked RBAC and patient/staff separation checks passed. Legacy passwordless endpoint always returns 403. Existing enrollment, token isolation and cross-enrollment device tests passed. |
| CORS, TLS defaults, validation and safe data handling | PASS | Explicit origin allowlist, debug disabled, preserved HTTPS certificate validation, restricted static-file resolution, bounded workbook processing and parameterized storage queries. Debug Android HTTP is limited to loopback. |
| Verified model loading and frozen artifacts | PASS | Joblib loading requires a manifest and SHA-256 match. Original evaluator/model/CSV checksums checked. Clean retraining regenerated the exact CSV. |
| README complete and portable | PASS | Root document covers the 29 requested subjects using the architecture diagram, execution steps, evidence, disclosures and links. Tested on Windows with the organizer pack. |
| AI usage, algorithm, runtime and third-party declarations | PASS | Codex assistance, CatBoost, TreeSHAP, deterministic orchestration, local API and dependencies are disclosed. Full MIT notice included for adapted OpenWrist code. |
| Team-wide originality and undisclosed contributor provenance | BLOCKED | The supplied slide 16 permits declared AI assistance, open-source libraries, and starter templates, and prohibits prior-project and other-team application code. The visible source and history support the disclosure. The team must attest to work and tool use outside the repository. |
| Exact archive roots and excluded artifacts | PASS | Git-generated archive with README, .gitignore, FULL_CODE and the one official CSV under submission. Kept development copies of removed tracked caches and screenshots locally. |
| Mandatory calibrated scores, evaluator and actionable explanations | PASS | Exact 5,486 predictions, genuine CatBoost inference for an unseen synthetic discharge and its TreeSHAP explanation. Hidden-test performance is unknown. |
| CSV/XLSX mapping, validation and persistence | PASS | Networked import preview and commit, validation failures, format limits and warm-restart persistence coverage. |
| Top-50 outreach, staff limits, exports and impact | PASS | Networked 50-slot worklist and approval, CSV/PDF downloads, fairness report and impact estimate. Separate regression cases cover capacity, staff constraints and approved-list immutability. |
| Fairness audit and mitigation | PASS | Age, sex and payer analyses and allocation comparisons are supported by held-out data. A cohort ECE of 0.011163 and primary score of 0.515330 were reproduced. Clinical impact is unvalidated. |
| Mobile enrollment, check-in API and reports | PASS | Current live API redeemed the invitation, deduplicated check-in replay and returned daily/weekly reports. Earlier API 36 device test verified UI enrollment and offline replay. The current APK was rebuilt. |
| Fresh physical wearable, Health Connect and notifications | BLOCKED | ADB listed no authorized phone. Current physical pairing, genuine telemetry to hospital diagnostics, Health Connect import and device notification timing require hardware. API provenance and diagnostic isolation passed. |
| Agentic replanning and human approval | PASS | Stable and drift scenarios changed the proposed operation. Staff availability was changed, a reviewer approved the request and the discharge score stayed fixed. The audit chain verified. |
| Offline operation and fault handling | PASS | Headless staff browser signed in with external requests blocked. API validation, replay, rate limit, retry and persistence are regression-tested. Prior Android evidence shows offline collection and upload on reconnection. |
| Fresh-clone baseline verification | PASS | Independent local clone, locked installs, full model reconstruction, staff production build, Android debug build and original CSV match. |
| Supplied on-site guide and confidential challenge | PARTIAL | Four supplied slides have been reviewed against the repository. The unreleased challenge and any other Participant Guide slides remain unavailable. |
| Real-patient or public cloud readiness | BLOCKED | Synthetic prototype only. Production identity, scoped clinician access, deployment of the new credentials, monitoring and operational security need a separate evaluation. AWS remains paused. |

## Security findings and actions

- The old shared role passwords were present in historic source, tests, demo scripts and documentation. Treat all old shared role credentials as public. Current accounts require separately assigned environment passwords. Rotate the credentials wherever a prior version remains accessible, and invalidate old sessions by rotating the relevant signing secret if there was any external exposure. This ZIP contains no Git history. No AWS key, common API token or private signing key matched the historical pattern scan. Pattern screening does not establish that every binary or unrecognized secret format is clean.
- Requests authenticate to the backend. Staff roles control authorization, and patient tokens are checked against the current enrollment. Removed the passwordless shim’s capability, disallowed wildcard and non-loopback plaintext CORS origins, rejected static paths outside the web bundle, removed client-controlled rate-limit identity, and imposed Excel expansion and dimension limits.
- The checksum check protects the configured local model from accidental mismatches. A manifest stored beside an untrusted model is insufficient to establish provenance, so reconstruct from organizer data and reviewed code. Preserve the committed prediction file for submission.
- Current API runs use a synthetic-only SQLite store. Prototype staff roles are shared functional identities, and the audit hash chain is tamper-evident rather than an external immutable ledger.

## Verification evidence

- Full backend run **49 passed**. Separate focused backend rerun covered security and onboarding after follow-up fixes. Fresh-clone frontend **4 passed**. Android debug build and **4 protocol tests** passed. The focused Ruff rule set is clean. The security and onboarding rerun passed 11 tests. Legacy frontend bundle-size and upstream-library warnings remain.
- Live loopback test through the built browser and HTTP API exercised authenticated login, a forbidden operation, synthetic registration, actual inference and explanation, approved XLSX import and mixed-quality CSV mapping, 50-slot worklist and reviewer approval, both exports, fairness and impact, patient token separation, check-in deduplication, recovery reports, scenario change, reviewer approval and audit verification.
- Normalized score comparison with the original frozen model showed maximum difference **0.0** across **5,486 rows**. A fresh model bundle loaded with its own manifest and reproduced the exact committed CSV. The rebuilt model binary has a different SHA-256, so the original byte hash remains the reference for the frozen artifact. [Fresh reconstruction evidence](../reports/zenith_fresh_reconstruction.json).
- The original submission SHA-256 is `6467c9a42d27ae3cab3b959647f4817ed71b5f54ee4d8bf6ba15d6bad700dab2`. The original model SHA-256 is `305e9ceae6c50e142613f7fcacff69c810954e1bbde8e3a4f1cf920257adc986`. The unchanged organizer evaluator SHA-256 is `85aa5ffbd6c48e58c98b146f2dd62085fc8eca5f35473b1ae707a49c84ffbe63`. [Frozen preflight](../reports/phase6_submission_preflight.json).

Use the [root README](../../README.md) for evaluator setup, [AI and attribution disclosure](AI_USAGE_AND_ORIGINALITY.md) for teammate review, and the [jury walkthrough](JURY_10_STEP_DEMO_SCRIPT.md) for the local presentation.

## Participant Guide follow-up (feature/lumera-core)

The follow-up began at commit `40f649e` with separate, uncommitted mentor-feedback changes already present. The earlier fresh-clone and live-demo evidence above belongs to the original evaluation baseline. The following checks cover the current working tree.

| Organizer slide | Follow-up finding |
| --- | --- |
| 4 — Readable code | Focused Ruff checks (`F,E9,I,RUF100`) and TypeScript checking pass. The complete source/test Ruff check reports 265 findings, including 190 FastAPI dependency-default findings. Formatting check reports 48 files requiring formatting. A broad reformat would overlap the ongoing branch changes. |
| 5 — Project organization | Interface, core logic, data/AI and tests remain separated. Dependency lockfiles, configuration and schema remain tracked. The tracked archive roots match the HC-03 submission structure. |
| 6 — Secrets and user data | Scanned 68 new text-sized history blobs since the original audit and 231 tracked working-tree text files for common API and private-key patterns, with zero candidate paths. Corrected stale passwordless login documentation. Added bounded application-level reads for tabular and PDF uploads and checked the JSON column-mapping shape before processing. Multipart request limits at an external gateway remain a deployment concern. |
| 16 — Documentation and originality | README and the AI/originality disclosure cover the required topics and identify the local ML, deterministic coordination, AI coding assistance and third-party components. Team-wide provenance still requires participant confirmation. |

- Frozen submission preflight passed again. All 5,486 rows match the frozen inference engine exactly (maximum absolute difference `0.0`). The original CSV, model and evaluator hashes remain identical to those above.
- Full backend suite on the working tree passed **57 tests** in 8 minutes 30 seconds, including the new mentor-feedback requirements. Four upstream deprecation/future warnings remain. The full run began before the upload hardening edits, so the separate focused rerun covered those edits.
- The frontend test suite passed all four tests. The focused backend upload and core API regression run passed all three tests, including malformed mapping responses and oversized individual/batch uploads.
- A fresh local Uvicorn instance with a temporary synthetic SQLite database passed real HTTP checks for readiness, anonymous denial, disabled demo login, registrar and coordinator login, registry access, invalid mapping (400), and oversized upload (413). The test instance was stopped and its temporary database was cleaned up.
- Rebuilt the Android debug APK using the local Gradle cache. All four protocol unit tests passed and Android's `apksigner` verified the v2 signature. The APK is located at `FULL_CODE/patient_app/app/build/outputs/apk/debug/app-debug.apk` (version `1.1.0-lumera`, minimum SDK 26, target SDK 35). SHA-256 is `ecc7e56976b9fcbe53ac6cdfc3f3d8220963825335768926955494df404243b0`. The API 36 emulator booted to an unauthorized ADB state; the fresh APK installation requires authorization. The earlier local emulator evidence remains available for the original baseline.
- No AWS deployment or resource provisioning took place during this follow-up.
