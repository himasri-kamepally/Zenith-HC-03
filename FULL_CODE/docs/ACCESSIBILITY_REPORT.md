# Accessibility Report — ZENITH'26 HC-03

## 1. Automated WCAG 2.0 A / 2.1 AA Scan (`@axe-core/playwright`)
Executed via `FULL_CODE/frontend/e2e_phase6.mjs` with tags `['wcag2a', 'wcag2aa']` against the live production build:

| Screen | Total Violations | Critical / Serious Violations |
|---|---:|---:|
| Login (`/login`) | 0 | 0 |
| Operations Overview (`/`) | 0 | 0 |
| Monday Call List (`/call-list`) | 0 | 0 |
| Fairness Observatory (`/fairness`) | 0 | 0 |
| Model Laboratory (`/model-lab`) | 0 | 0 |

## 2. Keyboard & Visual Notes
- Patient Intelligence Drawer closes cleanly with `Escape`.
- Form labels on Login and Model Laboratory playground are programmatically associated with their controls.
- High-contrast navy/teal/white palette maintains clear text legibility across desktop and tablet viewports.
