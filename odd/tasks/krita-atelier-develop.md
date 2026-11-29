# Krita Atelier: Develop tab (tone and light as editable filter layers)

Objective: a "Develop" tab that gives a photo its first treatment (brightness, contrast, shadows, highlights, local contrast, vibrance, and an automatic setting) with Krita's own filters as live, editable filter layers. Geometry (horizon, verticals) is a later stage.
Branch: feat/model-choice (committed in 794e17d, the tab wired in e815dd7; HDR looks in 748eacc). Delivery: ask-on-risk. Test runner: stdlib unittest (`python3 -m unittest discover -s tests -t .`); Krita IT with ATELIER_KRITA_IT=1.

## Specs

- S1. "Otra cosa es poder tener controles para mejorar la foto. Quizás un HDR automático, Contraste, Brillo, nivelació nautomática de zonas oscuras (mucha sombra) y zonas claras (Mucho brillo por luz artificial o sol), cosas como esa para dar un retoque a la fota para ser tratada." Accepted proposal ("ok"): a Develop tab first, geometry later.
- S2. Controls: Brightness, Contrast, Shadows (lift), Highlights (recover), Local contrast, Vibrance. Each becomes a Krita filter layer (Levels, Levels limited to the dark areas, Levels limited to the bright areas, Unsharp mask with a large radius, HSV saturation) in one pass-through group, so it stays editable and works at the document's depth (a 16-bit NEF keeps its gradation). No ComfyUI.
- S3. Automatic: reads the luminance histogram of the picture and sets the six controls, then applies them.
- S4. Apply replaces the previous develop group in place (no stacking); all controls at zero removes it. Reset sets every control to zero and removes it.
- S5. Every other tab behaves as before.
- S6. "la pestaña revelar debiera funcionar en tiempo real ya que hay que ver como se va viendo la imagen" (2026-11-22): the sliders redraw the photo as they move, without an Apply button.

## Tasks

| ID | Specs | Route | Status | Commit |
| --- | --- | --- | --- | --- |
| T1 | S2, S3 | inline | done (test_tone RED then GREEN; auto brightness bound RED then GREEN after the street check) | 794e17d feat(develop) |
| T2 | S2, S4 | inline | done (Krita IT at U8 and U16 written after the module, RED not observed) | 794e17d feat(develop) |
| T3 | S1, S3, S4, S5 | inline | done (UI IT written after the tab, RED not observed; tab order test updated) | 794e17d; e815dd7 (panel wiring) |
| T4 | S4, S6 | inline | done (test_tone keep_neutral/shown RED then GREEN; Krita and UI IT updated after the code, RED not observed) | 794e17d feat(develop) |

## Log

- L1 (2026-11-22) "Otra cosa es poder tener controles para mejorar la foto. Quizás un HDR automático, Contraste, Brillo, nivelació nautomática de zonas oscuras (mucha sombra) y zonas claras (Mucho brillo por luz artificial o sol), cosas como esa para dar un retoque a la fota para ser tratada. También podría haber una corrección de de geometría, contrab línmea horizonte por ejemplo. Dame tu opinión de que podríamos hacer"
- L2 (2026-11-22) Proposal: Develop tab with Krita filter layers first, geometry (line on the horizon, verticals) later. User: "ok".
- L3 (2026-11-22) Probe in headless Krita: filter layers DO apply from scripts when created with a non-empty selection (nodes.add_filter_layer defaulted to an empty Selection(), which explains the finishing note that they "do not apply"). A graded selection scales the effect per pixel; a group needs pass-through mode for its filter layers to reach the layers below. Levels, HSV and Unsharp take their properties; per-channel curves ignore setProperty (not used). Dodge/burn are global, not used.
- Route: inline for all tasks (one flow, no parallel units with a writer reason).
- L4 (2026-11-22) Checks: full suite with ATELIER_KRITA_IT=1: 763 OK (17 skipped: real ComfyUI). Real Krita at U8 and U16: shadows 80 lifts luminance 10 to 37 and leaves 220/250 untouched; highlights 80 takes 250 to 195 and leaves 10/40/128 untouched. Automatic on real pictures: couple contrast 18, vibrance 13; the daylight street (median 167) was darkened by 40, so a median up to 175 now keeps the brightness and auto darkening is capped at 20. Also fixed nodes.add_filter_layer (empty selection by default) and the finishing note. Not checked: the user's NEF in the GUI.
- L5 (2026-11-22) User, mid-task: "Falta también la detección de artefactos, cosas que quedan después de una limpieza en lugares que se nota mucho como el cielo, debiera existir una herramienta que permita remover dichos artefactos, creo que sin la necesidad de IA sino usando las propias herramientas de Krita que pudiese servir para tal efecto." Proposal pending the user's answer.
- L6 (2026-11-22) "la pestaña revelar debiera funcionar en tiempo real ya que hay que ver como se va viendo la imagen". Probe: FilterLayer.setFilter changes a layer in place; rebuilding the group took 10.6 s on a 12-megapixel 16-bit photo (the dark/bright areas are read again), a filter change only re-renders. Now: the group is built once with all five layers (zero = hidden), sliders change filters live after a 150 ms pause, Apply removed, Reset removes the group (the next move reads the areas again). Suite: 788 OK (17 skipped). Not checked: the feel in the GUI on the NEF (first move builds the group, about 10 s on 12 MP).
- L7 (2026-11-28, docs sync) Committed: 794e17d (tone, develop, tests, this document) and e815dd7 (panel wiring). Then 748eacc: an "HDR look" menu (natural, soft, vivid, dramatic, detail) as a starting point: tone.hdr_look(look, base) takes Automatic and raises shadows, highlights, local contrast and detail to at least the recipe, moves contrast and vibrance by steps; the sliders stay live; a new Detail control. L5 (artifacts after a clean up, with Krita's tools) became the Smooth feature (d282783, see krita-atelier-smooth.md).
