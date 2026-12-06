Objective: one coherent mask model (create, edit, read, consume) so fixing one place stops breaking another.
Branch: feat/mask-model (from feat/region-edits). Delivery: ask-on-risk, work-unit commits. Test runner: `python3 -m unittest discover -s tests -t .` plus the Krita suites (`ATELIER_KRITA_IT=1`).

## Specs

- S1 One canvas read: every job and preview reads the photo with every plugin helper hidden (operation marks, SAM points, Detect preview, Portrait and Landscape mask groups), through one function. Source of the request: "creo que hay que mejorar todo el concepto máscaras. Hemos ido creciendo de manera poco orgánica y se mojran algunas cosas y otras se empeoran. Mejor da una revisión completa y mejora todo lo que se deba mejorar".
- S2 One mask-layer module: reading a mask from a layer's alpha, writing it (add or replace), and the selection as document-sized bytes / "is there a selection" each exist once and are reused by marks, Portrait, Landscape, Integrate and the panel.
- S3 The selection as a job's area: user decision "Usarla y luego quitarla (Recommended)": when there is no painted mark, a mask job uses the active selection and deselects it when it succeeds. A mark the job did not use (hidden) is not discarded.
- S4 Mark lifecycle: when a mark is consumed, cleared or replaced, its pieces list and its Refine edge base are forgotten; "Touch to remove" applies to every mark job, not only Clean up.
- S5 Polygon: the target mask is resolved once when chosen; a selection already present when it is chosen is not painted in; it only paints into its own panel's mask; it can add or take away.
- S6 Every mark panel offers the same tools (Details included).
- S7 One colour table: the panel's colour chips match the painted masks.
- S8 The area line ("Uses: …") is current after every job; a missing area is reported before the job starts, with the same message wording.
- S9 Smaller found bugs: the Finish subject mask is forgotten when another document is used; Enhance details does not leave half its regions on failure; Integrate's shadow step cannot fail after its mark was consumed; marks moved into a group are still found.

## Tasks

| ID | Specs | Route | Status | Commit |
|---|---|---|---|---|
| T1 | S1 | inline | done (RED: SAM points reached the read; GREEN; full suite 1064 OK) | 4658dee |
| T2 | S2 | inline | done (behaviour kept: full suite with Krita OK) | 69089c5 |
| T3 | S3 | inline | done (RED: hidden mark deleted, selection left; GREEN; full suite OK) | 444e41b |
| T4 | S4 | inline | done (RED: Touch to remove not applied by Remove; GREEN; full suite OK) | 2b56c00 |
| T5 | S5 | inline | done (tests written with the code, run after it; full suite OK) | 5082027 |
| T6 | S6, S7 | inline | done (RED: no Details panel, chips off; GREEN; full suite OK) | 5198daa |
| T7 | S8 | inline | done (RED: stale "Uses: the painted mark"; GREEN; full suite OK) | a36c4f7 |
| T8 | S9 | inline | done (RED: Details left a region; the others written with the code; full suite OK) | 098b0bf |

Route evidence: one understood behaviour per task, done in sequence by the parent (no writer trigger: tasks share panel.py and mark.py).

## Log

- L1 (2026-11-29) User: "creo que hay que mejorar todo el concepto máscaras. Hemos ido creciendo de manera poco orgánica y se mojran algunas cosas y otras se empeoran. Mejor da una revisión completa y mejora todo lo que se deba mejorar"
- L2 (2026-11-29) Read-only map of the mask code: 8 versions of "hide the plugin's layers before reading the canvas" (mark.hidden_marks, technique_mix._visible_canvas, detect._canvas, develop._undeveloped, mask_points._canvas, sources.photo_projection, preview.hidden, export); 4 mask writers, 5 alpha readers, 8 "is there a selection" checks, 6 colour tables (chips do not match the smooth and replace marks); 12 bugs with scenarios (stale selection taken by the next job, polygon re-activating the mark every 250 ms and painting a selection already present, Refine edge rewriting a consumed mark, Touch to remove ignored by Remove/Replace/…, a hidden mark discarded by a job that used the selection, SAM point dots reaching the engine, the Finish subject kept across documents, Details half-done on failure, Integrate's shadow after the mark is gone, marks in a group not found). Spot-checked: _mask_target calls ensure_mark on every polygon tick.
- L3 (2026-11-29) User decision on the selection: "Usarla y luego quitarla (Recommended)".
- L4 (2026-11-29) T1–T8 done, one commit each, the full suite with Krita (1066 tests) green after every task. Changed behaviour the user chose: a job that used the active selection deselects it (tests that chained jobs on one selection now select again). Not checked in a Krita window: Polygon / Polygon − switching tools and polygons drawn by hand. Next: the user tries masks in Krita; push and PR are the user's decision.
