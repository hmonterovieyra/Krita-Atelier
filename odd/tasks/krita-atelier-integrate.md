# Krita Atelier: Integrate tab (make a marked object belong to the scene)

Objective: a new Integrate tab takes a marked object and corrects its colour, light, shadows, quality and badly made parts so it blends into the picture it sits in.
Branch: feat/model-choice (committed in 3bc917c; the panel grouping in e815dd7). Delivery: ask-on-risk. Test runner: stdlib unittest (`python3 -m unittest discover -s tests -t .`); Krita IT with ATELIER_KRITA_IT=1.

## Specs

- S1. "en la pestaña debiera haber un mejorador de consistencia, es decir, marcar un objeto completo y corregir detalles , sombras, colores, calidad, partes mal realizadas, etc para que se integre perfectamente a la composición de la gráfica en la cual está inserto" — a new tab "Integrate" ("Integrar"), placed after Add; the user answered "Sí, pestaña nueva".
- S2. Marking: the tab has its own mark (Mark with brush, Clear mark, Selection to mark, the area line), falling back to the active selection like the other marked tabs.
- S3. Step 1, match colour: the marked object takes the mean and contrast of each colour channel of a ring around it, mixed by a "Colour match" amount (0 = off, default 0.7); added as its own layer limited to the object.
- S4. Step 2, integrate with the model chosen in the tab menu (SDXL default, FLUX.2 Klein): the object plus a margin for contact shadows and edges is repainted over the colour-matched picture. SDXL: Fooocus inpaint at a "Strength" (default 0.4) with a prompt asking for consistent light from the chosen side, matching colour grading, contact shadows, same grain and sharpness, and fixed malformed parts, plus the optional description. Klein: an instruction saying the same. Added as its own layer.
- S5. "Light from" (left, right) is chosen by the user, as in Add; an optional "What it is" field names the object.
- S8. "la descripción la debiera hacer el modelo igual que ya lo hicimos antes" — a Describe the mark button next to What it is (the local vision model names the marked object, as in Remove); with the field empty and the local model on, Integrate names it first and then runs.
- S6. Assumption (proposed and accepted): faces and hands are not repainted by this tab; the tab hint points to Details for them.
- S7. Recipes, progress and errors work like the other marked operations; every other tab behaves as before.

## Tasks

| ID | Specs | Route | Status | Commit |
| --- | --- | --- | --- | --- |
| T1 | S3 | inline | done (pure colour_match_tables RED then GREEN; Krita IT: colour layer took the surroundings) | 3bc917c |
| T2 | S2, S4, S5, S7 | inline | done (prompt/instruction/margin RED then GREEN; Krita IT fake engine: SDXL denoise 0.4, Klein instruction, colour 0 skips layer, errors) | 3bc917c |
| T4 | S8 | inline | done (Krita UI IT RED then GREEN: button names it without running; empty field names then integrates; full suite 715 OK) | 3bc917c |
| T3 | S1, S2, S5, S6 | inline | done (Krita UI IT: tab, area line, SDXL and Klein calls, no-area error; mark tests updated to six marks) | 3bc917c |

## Log

- L1 (2026-11-21) "en la pestaña debiera haber un mejorador de consistencia, es decir, marcar un objeto completo y corregir detalles , sombras, colores, calidad, partes mal realizadas, etc para que se integre perfectamente a la composición de la gráfica en la cual está inserto, no se si se puede o que piensas tu"
- L2 (2026-11-21) Proposal: three steps (colour match without AI, generative pass over the object plus a ring for shadows, Details for faces/hands), each on its own layer; light side chosen by the user; own tab rather than a Modify mode. User: "Sí, pestaña nueva".
- Route: inline for all tasks (one developer flow, no parallel units with a writer reason).
- L3 (2026-11-21) Checks: unit suite 715 OK; full suite with ATELIER_KRITA_IT=1: 715 OK (17 skipped: real ComfyUI). Not checked: a real ComfyUI run on a photo (quality of the integration). The integrate operation test was written before the module but its RED was not run separately (it would fail on the missing module).
- Next: user tests in Krita with the real engine; commits when the user asks.
- L4 (2026-11-21) "la descripción la debiera hacer el modelo igual que ya lo hicimos antes" — S8 added, T4 done.
- L5 (2026-11-28, docs sync) Commit column filled from git: this document and its tasks landed in 3bc917c; the panel grouping that holds the tab is e815dd7.
