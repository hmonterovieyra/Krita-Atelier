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
| P01 | delivery/01-core | e034262 | 11 | +4721 | merged: #1 (merge commit d5863ca) |
| P02 | delivery/02-catalog | e567411 | 1 | +5665 -4 | merged: #2 (merge commit e35d9ea) |
| P03 | delivery/03-marks-and-picker | 589041c | 8 | +2406 -92 | merged: #3 (merge commit 158c74e) |
| P04 | delivery/04-phase2-local-ai | d7aab1b | 35 | +5390 -303 | merged: #4 (merge commit 33eef4c) |
| P05 | delivery/05-translation-and-server | 0faf4c7 | 8 | +417 -18 | merged: #5 (merge commit dbd84d0) |
| P06 | delivery/06-tabs-and-hardening | 40fba3f | 12 | +2221 -433 | merged: #6 (merge commit fc1b420) |
| P07 | delivery/07-techniques-and-save | 09132a7 | 14 | +1781 -131 | merged: #7 (merge commit e0d3569) |
| P08 | delivery/08-detect-details-faceswap | 4e05412 | 21 | +4439 -183 | merged: #8 (merge commit bc31bbb) |
| P09 | delivery/09-references-and-klein | 1b16234 | 21 | +3097 -84 | merged: #9 (merge commit 8418355) |
| P10 | delivery/10-photo-portrait-landscape | e815dd7 | 9 | +11444 -217 | merged: #10 (merge commit 3afa93b) |
| P11 | delivery/11-roadmap | 4bd2b61 (merge) | 18 | +3655 -73 | merged: #11 (merge commit d7659b0) |
| P12 | delivery/12-photo-tools | 5c579ed | 5 | +1484 -21 | merged: #12 (merge commit fc0bd5a) |
| P13 | delivery/13-license-and-local-models | 37a3f39 | 12 | +1874 -87 | merged: #13 (merge commit 34f07a5) |

```
main ← P01 ← P02 ← P03 ← P04 ← P05 ← P06 ← P07 ← P08 ← P09 ← P10 ← P11 ← P12 ← P13
```

## Log

- L1 (2026-11-28) Measured: 170 non-merge commits, 51,792 changed lines (30,239 outside tests and docs). Cut points are first-parent commits, so each branch's diff against the one before it holds only its milestone; delivery/13 equals feat/model-choice.
- L2 (2026-11-28) Unit suite on every delivery branch, each in a temporary worktree: 12 of 13 OK on the first run; delivery/05 failed once (errors=1) and then passed 3 of 3. Likely the intermittent progress-callback race recorded in krita-atelier-hardening.md L9, fixed by 0f975c7 in P06 (not confirmed: the failing test's name was not captured). PR 05's description should say so. Krita integration tests were not run per branch (only on the final state: 1036 run, the denoise flake since fixed by e0279ad).
- L3 (2026-11-28) delivery/13 moved to the commit that adds this document. Next: the repository needs a remote (and `gh`, or the web UI) before P01 can be pushed and opened.
- L4 (2026-11-28) Remote origin = git@github.com:hmonterovieyra/Krita-Atelier.git (public, was empty). User: "Usá mi clave SSH" (HTTPS had no credentials). Pushed main (c5de702) and delivery/01-core (e034262). The PR is opened from the web (no `gh`).
- L5 (2026-11-28) PR #1 opened by the user from the web (11 commits, +4,721, able to merge, no checks: CI arrives in P06). Merge with "Create a merge commit": a squash or rebase merge gives the commits new identities, and P02's diff would then show P01's work again.
- L6 (2026-11-28) #1 merged with a merge commit (d5863ca); local main fast-forwarded to it. delivery/02-catalog pushed: against main it shows 1 commit, +5,665 -4.
- L7 (2026-11-28) #2 (e35d9ea), #3 (158c74e), #4 (33eef4c) and #5 (dbd84d0) merged with merge commits. P06 brings CI (`on: push` and `pull_request`): its first run on the pushed branch passed on Python 3.10 and 3.12 (run 46216452489).
- L8 (2026-11-29) #6 (fc1b420) to #12 (fc0bd5a) merged with merge commits; CI passed on Python 3.10 and 3.12 on every pushed branch from P06 on. delivery/13 moved to the commit that records this, and pushed. The PR descriptions are kept untracked in odd/prs/ (their text is on GitHub).
- L9 (2026-11-29) #13 merged (34f07a5). Delivery done: origin/main's tree is identical to feat/model-choice (git diff empty); main holds every branch commit plus the 13 merge commits. CI green on 3.10 and 3.12 for P06-P13. This closing record is one docs commit on feat/model-choice, not yet on main.
