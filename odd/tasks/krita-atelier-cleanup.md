# Krita Atelier: Clean up the photo (find clutter, retouch the mark, fill it)

Objective: a "Clean up the photo" section in the Remove tab finds what dirties a photo (cables, poles, lamps, signs, trash...) into its own mark, the user retouches it, and a prompt-free fill removes it.
Branch: feat/model-choice (committed in 606a0a9; the panel grouping in e815dd7). Delivery: ask-on-risk. Test runner: stdlib unittest (`python3 -m unittest discover -s tests -t .`); Krita IT with ATELIER_KRITA_IT=1.

## Specs

- S1. "en quitar debería haber un quitar para cosas generales que ensucian una foto como por ejemplo cables de postes elećtricos y de iuminación y cualquier otra cosa que se te ocurra pudiese ensuciar una foto" — a section in the Remove tab; the user accepted "primero marcando y después quitando" ("Sí, armalo así").
- S2. Categories to look for, as checkboxes: cables and power lines, poles, street lamps, signs, trash, cones and barriers, antennas and air conditioners, background people, parked cars. The last two start unticked (they are often the subject).
- S3. Find: SAM 3.1 looks for every ticked category (up to 40 instances per concept: 8 found only a few of the cables, checked on a real image) and paints them into the section's own mark ("cleanup", cyan), added to what is painted; the user retouches it with the brush and the eraser, like the other marks (mark row, Selection to mark, area line).
- S4. Clean up: the mark is filled by MAT (no prompt, no description), checked on a real image to remove poles, lamps and most cables where Klein turned the patches into grey beams; tiles of 512 px with overlap at a working size of at most 2048 px on the long side, so the fill is not squeezed into one 512 square. The mask is grown a little (cables are thin), the result goes on its own "Cleaned" layer with a transparency mask; the mark is consumed.
- S6. "Sí, agregalo" (2026-11-21, to: the local model confirms what is there before SAM looks): with the local model on, Find asks it true/false for each ticked kind and looks only for those it sees; none seen: nothing is looked for; the model fails or is off: every ticked kind, as before.
- S5. Recipes, progress and errors work like the other operations; Remove itself and every other tab behave as before.

## Tasks

| ID | Specs | Route | Status | Commit |
| --- | --- | --- | --- | --- |
| T1 | S2, S4 | inline | done (test_clutter RED then GREEN: catalog, tile_boxes, cleanup_size/grow) | 606a0a9 |
| T2 | S3, S4 | inline | done (workflow tests RED then GREEN; Krita IT fake engine written after the module, RED not observed; Detect loop extracted to detect.segment_concepts and reused) | 606a0a9 |
| T4 | S6 | inline | done (test_clutter RED then GREEN; UI IT RED then GREEN; real gemma3:4b: street all six kinds 3/3, couple only 'signs' (the Havana Club stirrer) 3/3) | 606a0a9 |
| T3 | S1, S2, S3, S5 | inline | done (Krita UI IT RED then GREEN; mark tests updated to seven marks) | 606a0a9 |

## Log

- L1 (2026-11-21) "en quitar debería haber un quitar para cosas generales que ensucian una foto como por ejemplo cables de postes elećtricos y de iuminación y cualquier otra cosa que se te ocurra pudiese ensuciar una foto"
- L2 (2026-11-21) Proposal: categories → SAM paints a mark → user retouches → remove. User: "Sí, armalo así".
- L3 (2026-11-21) Real-image checks (Klein-generated street with cables, poles, lamps): SAM 3.1 found poles and lamps fully; cables needed limit 40 (8 found only part). Klein fill of grey patches drew grey beams; SDXL not tried for this; MAT_Places512 removed poles, lamps and most cables, leftovers are cables SAM missed (a second find pass added nothing: to be retouched with the brush). MAT works on a 512 square: whole-image fill gets soft on large photos, hence tiles.
- Route: inline for all tasks (one flow, no parallel units with a writer reason).
- L4 (2026-11-21) Checks: full suite with ATELIER_KRITA_IT=1: 733 OK (17 skipped: real ComfyUI). Real Krita + ComfyUI probe on the street image: find cables/poles/lamps marked 37 power lines, 40 cables, 19 poles, 9 lamps; clean filled 6 tiles; poles and lamps gone, most cables gone, leftover cable bits to retouch by hand. Not checked: a real photo of the user, and a photo larger than 2048 px (scaled path only tested with the fake engine).
- Next: user tests in Krita; commits when the user asks.
- L5 (2026-11-21) User: "no se ve la mascara creada en Quitar objeto al buscar" / "se marcaron 83 elementos pero no se ven las mascaras". Cause: the photo is a 16-bit NEF; plugin layers were created at the document depth and written as 8-bit (fixed in workbench/nodes.new_paint_layer, tests/test_integration_krita_depth.py). Also found: SAM marked 35 % of the couple photo (wall, glass, sunglasses); thresholds 0.5-0.7 lose every cable in the street before the false ones go. User accepted the local-model check: "Sí, agregalo" (S6, T4).
- L6 (2026-11-28, docs sync) Commit column filled from git: this document and its tasks landed in 606a0a9; the panel grouping that holds the tab is e815dd7.
