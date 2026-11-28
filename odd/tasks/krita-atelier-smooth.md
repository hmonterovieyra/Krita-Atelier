# Krita Atelier: Smooth artifacts (find leftovers on smooth surfaces, fill them without AI)

Objective: a "Smooth artifacts" section in the Remove tab finds what a clean-up leaves on smooth surfaces (sky) into its own mark and fills it from around with Krita/Qt alone.
Branch: feat/model-choice (committed in d282783; the panel grouping in e815dd7). Delivery: ask-on-risk. Test runner: stdlib unittest; Krita IT with ATELIER_KRITA_IT=1.

## Specs

- S1. "Falta también la detección de artefactos, cosas que quedan después de una limpieza en lugares que se nota mucho como el cielo, debiera existir una herramienta que permita remover dichos artefactos, creo que sin la necesidad de IA sino usando las propias herramientas de Krita que pudiese servir para tal efecto." Accepted proposal ("Sí, armala"): detect into a mark, retouch, smooth.
- S2. Find: spots and lines on smooth surfaces (strong detail with few detailed pixels around), inside the active selection or the whole photo, painted into the "smooth" mark (pink); textured areas are left alone.
- S3. Smooth: the mark (or selection) is filled from around (push-pull), only smooth pixels feed it, the photo's grain is put back; "Smoothed" layer with a transparency mask; the mark is consumed; a recipe is saved.
- S4. Every other tab and mark behaves as before.

## Tasks

| ID | Specs | Route | Status | Commit |
| --- | --- | --- | --- | --- |
| T1 | S2, S3 | inline | done (test_artifacts RED then GREEN; strong/rough/union added later with their tests) | d282783 |
| T2 | S2, S3 | inline | done (Krita IT written after the module, RED not observed; tuned on the real cleaned street) | d282783 |
| T3 | S2, S3, S4 | inline | done (UI IT, mark tests updated to eight marks) | d282783 |

## Log

- L1 (2026-11-22) user request quoted in S1; "Sí, armala".
- L2 (2026-11-22) Calibration on the MAT-cleaned street (pass1.png): detail > 16 at scale 4 with a texture share < 40 % at scale 32 marks the sky leftovers and nothing on road, cars or trees; four find-and-fill passes catch most loose cables, dense bundles next to trees are left for the brush; the small sign on the sky is a false positive (erase it). Fill bugs found and fixed: drawing the result over black darkened half-covered pixels (QImage.setAlphaChannel multiplies the old alpha; RGB32 conversion keeps the colour); line halos fed the fill and tinted it grey (pixels with detail > 6 grown 4 px are not sources). Still: in dense cable areas the patch is about 10 levels darker than the light sky near the horizon (it takes colour from higher up).
- L3 (2026-11-22) Checks: full suite with ATELIER_KRITA_IT=1: 780 OK (17 skipped: real ComfyUI). Find 0.2 s and Smooth 0.3 s on a 1216x832 photo.
- Route: inline for all tasks.
- L4 (2026-11-28, docs sync) Commit column filled from git: this document and its tasks landed in d282783; the panel grouping that holds the tab is e815dd7.
