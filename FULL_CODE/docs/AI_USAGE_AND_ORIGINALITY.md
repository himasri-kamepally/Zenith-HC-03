# AI usage, originality and third-party attribution

## AI and implementation

- OpenAI Codex assisted with implementation, refactoring, test development, diagnosis, documentation and the evaluation audit. The team is responsible for reviewing and verifying the resulting submission. Earlier use of other assistants, if any, requires team confirmation.
- CatBoost was trained on historical synthetic data supplied by the organizers. Probability calibration uses scikit-learn and explanations use TreeSHAP. Comparing calibration, discrimination and simulated outreach is part of the project’s validation.
- The runtime orchestration applies deterministic policies and typed backend tools. The application uses its own FastAPI routes and local inference. The verified demo requires no LLM service, generative API or Bedrock invocation. The recovery system drafts proposals for human review.
- Repository history contains the HC-03 implementation and its iteration during the project. No separate starter template or application copied from a prior project was identified in the tracked tree review. The team must confirm contributor provenance and whether the official participant rules require any further disclosure. Third-party reuse identified below is declared separately.

## Third-party inventory

| Material | License or source | Attribution and use |
| --- | --- | --- |
| OpenWrist framing and reassembly | MIT, OpenWrist revision `24c72768b6984650fa7f8fc953cb53e98bfea82e` | Adapted framing and constants in `MoyoungProtocol.kt`. The complete [original license notice](../patient_app/NOTICE-OpenWrist.txt) is included. |
| Gadgetbridge, Gadgetbridge-MT863 and open-health-sync | AGPL reference projects | Consulted for protocol and interoperability research. The product does not bundle their source trees or link their applications. |
| DaFit_open and react-native-health-connect | Unlicensed reference and MIT library, respectively | Considered during research. The product uses native Bluetooth and AndroidX Health Connect. |
| AndroidX, Kotlin and Gradle | See upstream notices and build dependencies | Android platform integrations and build tooling. AndroidX Health Connect is Apache-2.0. |
| CatBoost, FastAPI, pandas, scikit-learn, SHAP and pypdf | Apache-2.0, MIT, BSD-3-Clause, BSD-3-Clause, MIT and BSD-3-Clause, respectively | `pypdf` parses text-based synthetic hospital PDFs safely without executing embedded content; versioned dependencies are listed in `FULL_CODE/requirements-lock.txt`. |
| React, TypeScript, Vite and UI/chart packages | Upstream package licenses | Versions and resolved dependencies are listed in the npm lockfile. DM Sans and Instrument Serif are SIL OFL 1.1 and are consumed through Fontsource. |
| BodyParts3D anatomy atlas | CC BY 4.0 for BodyParts3D data; bundled software notices included in the supplied HTML | Integrated the user-provided self-contained atlas into the patient and call-list anatomy panels using an isolated iframe. The original attribution and bundled license notices are preserved in `frontend/public/assets/anatomy-atlas.html`. |
| HC-03 organizer files | Provided competition resources | The archive excludes the official dataset, evaluator and baseline implementation. Reviewers supply their organizer copy locally. |

The repository ships Lumera source and the Gradle wrapper needed for reproducibility. The independent upstream research checkouts, caches, source datasets and physical diagnostic screenshots stay outside the submission. [Hardware provenance details](DEVICE_COMPATIBILITY_AND_LICENSING.md).
