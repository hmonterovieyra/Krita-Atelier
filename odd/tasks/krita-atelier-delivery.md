# Krita Atelier: delivering feat/model-choice to main

Objective: land the whole plugin (main holds only the initial commit) as 13 PRs by milestone, in order.
Branch: feat/model-choice, cut into delivery/01..13. Strategy: stacked to main (each PR is opened against main once the one before it is merged). Test runner: stdlib unittest.

## Specs

- S1. User, 2026-11-28: "Sí, armalo" (the plan of PR cuts), then chose "Apilados a main".
- S2. One slicing pass by milestone on the first-parent history; no commit is rewritten. Every PR but 05 exceeds the 400-line budget and needs `size:exception`: main is empty, 32 commits exceed 400 lines alone (the catalog data 5,669, the panel grouping e815dd7 5,648, the GPL text).
- S3. Each PR states its start, end, prior PRs, follow-ups and what is out of scope, with the dependency diagram marking it with 📍.
- S4. Push and PR creation wait for the user: the repository has no remote and `gh` is not installed (2026-11-28).

## Tasks

| ID | Branch | Last commit | Commits | Diff vs previous | Status |
| --- | --- | --- | --- | --- | --- |
| P01 | delivery/01-core | e034262 | 11 | +4721 | branch ready |
| P02 | delivery/02-catalog | e567411 | 1 | +5665 -4 | branch ready |
| P03 | delivery/03-marks-and-picker | 589041c | 8 | +2406 -92 | branch ready |
| P04 | delivery/04-phase2-local-ai | d7aab1b | 35 | +5390 -303 | branch ready |
| P05 | delivery/05-translation-and-server | 0faf4c7 | 8 | +417 -18 | branch ready |
| P06 | delivery/06-tabs-and-hardening | 40fba3f | 12 | +2221 -433 | branch ready |
| P07 | delivery/07-techniques-and-save | 09132a7 | 14 | +1781 -131 | branch ready |
| P08 | delivery/08-detect-details-faceswap | 4e05412 | 21 | +4439 -183 | branch ready |
| P09 | delivery/09-references-and-klein | 1b16234 | 21 | +3097 -84 | branch ready |
| P10 | delivery/10-photo-portrait-landscape | e815dd7 | 9 | +11444 -217 | branch ready |
| P11 | delivery/11-roadmap | 4bd2b61 (merge) | 18 | +3655 -73 | branch ready |
| P12 | delivery/12-photo-tools | 5c579ed | 5 | +1484 -21 | branch ready |
| P13 | delivery/13-license-and-local-models | feat/model-choice | 8+ | +1830 -87 (before this document) | branch ready |

```
main ← P01 ← P02 ← P03 ← P04 ← P05 ← P06 ← P07 ← P08 ← P09 ← P10 ← P11 ← P12 ← P13
```

## Log

- L1 (2026-11-28) Measured: 170 non-merge commits, 51,792 changed lines (30,239 outside tests and docs). Cut points are first-parent commits, so each branch's diff against the one before it holds only its milestone; delivery/13 equals feat/model-choice.
- L2 (2026-11-28) Unit suite on every delivery branch, each in a temporary worktree: 12 of 13 OK on the first run; delivery/05 failed once (errors=1) and then passed 3 of 3. Likely the intermittent progress-callback race recorded in krita-atelier-hardening.md L9, fixed by 0f975c7 in P06 (not confirmed: the failing test's name was not captured). PR 05's description should say so. Krita integration tests were not run per branch (only on the final state: 1036 run, the denoise flake since fixed by e0279ad).
- L3 (2026-11-28) delivery/13 moved to the commit that adds this document. Next: the repository needs a remote (and `gh`, or the web UI) before P01 can be pushed and opened.
