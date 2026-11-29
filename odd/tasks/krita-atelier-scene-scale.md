# Krita Atelier: Size from the scene (Add object)

Objective: an added object gets the height it would have where it stands, measured on things of known height in the photo, instead of the mark's height.
Branch: feat/model-choice (committed in 35edf06; the panel grouping in e815dd7). Delivery: ask-on-risk. Test runner: stdlib unittest; Krita IT with ATELIER_KRITA_IT=1.

## Specs

- S1. "otro tema, le solicite agregar personas subiendo una calle y lo hizo pero los tamaños no encajan, las personas quedaron muy pequeñas. El modelo debiera verificar los tamaños, en el caso de solicitar objetos conocidos, y en relación a eso agregar los cambios solicitados" Accepted proposal: "Sí, armala".
- S2. References found by SAM 3.1 (person 1.7 m, car 1.5, door 2.05, bus 3.0, bicycle 1.05); boxes cut by the frame, tiny ones and car doors are left out; px per metre fitted linearly against the feet's height, outliers dropped; one reference (or no usable line): camera at eye level (1.5 m).
- S3. Real height of the object: a table (English and Spanish), else the local model (metres, temperature 0).
- S4. Add object (SDXL and Klein): the mark gives the feet; with "Size from the scene" (on by default) the height is the scene's; the result says the height, the mark's and how many references; unknown height or no references: the mark's height, said so. Klein's instruction says the object's height as a share of the crop.

## Tasks

| ID | Specs | Route | Status | Commit |
| --- | --- | --- | --- | --- |
| T1 | S2, S3 | inline | done (test_scale RED then GREEN, incl. outlier and one-line cases) | 35edf06 |
| T2 | S2, S4 | inline | done (operations/scene_scale.measure; real street probe) | 35edf06 |
| T3 | S4 | inline | done (klein_text height_share RED then GREEN; UI IT written after the panel code, RED not observed) | 35edf06 |

## Log

- L1 (2026-11-22) user request quoted in S1, with a screenshot (people too small next to the doors).
- L2 (2026-11-22) Real street: SAM found 20 references, 11 usable (car doors and frame-cut boxes out); horizon y 646 of 832, camera 1.2 m; a person at feet 800 is 213 px, a 1.5 m car there is 210 px. Klein add with the scaled area (60 px mark → 197 px): a woman in scale with the cars at her depth. Measuring takes about 20 s.
- L3 (2026-11-22) Checks: full suite with ATELIER_KRITA_IT=1: 818 OK (17 skipped). Not checked: the user's Valparaíso photo (doors and walls, few cars), SDXL add with the scale on a real photo.
- Route: inline for all tasks.
- L4 (2026-11-28, docs sync) Commit column filled from git: this document and its tasks landed in 35edf06; the panel grouping that holds the tab is e815dd7.
