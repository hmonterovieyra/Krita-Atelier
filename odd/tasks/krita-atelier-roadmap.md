# Krita Atelier: the research roadmap, items that need no download

Objective: the roadmap items of reports/Modelos ComfyUI para Krita Atelier.md that need no new model, one by one; items that need a download are listed for the user to approve.
Branch: feat/roadmap (worktree .claude/worktrees/roadmap, so the user's checkout stays as tested). Delivery: ask-on-risk. Test runner: stdlib unittest; Krita IT with ATELIER_KRITA_IT=1.

## Specs

- S1. "mientras pruebo esto comienza a trabajar en el resto de las cosas que aun no se hacen" (2026-11-27).
- S2. Clean up the scene finds the cables SAM misses: thin dark lines over a light background (the sky) join the cleanup mark, listed as pieces like the rest. Roadmap: "mejorar la máscara con un detector clásico de líneas o crestas (Frangi/Hough) dentro del cielo y dilatar 2–4 px". Assumption: no OpenCV or numpy in Krita's Python (checked: PyQt5 only), so pure Python and Qt at a working size.
- S3. Remove: the object's cast shadow can be taken with it (roadmap: "dilatar la máscara en la dirección opuesta a la luz"). Assumption: pending design (Remove has no light setting today).
- S4. Portrait: frequency separation for the healing brush and under the eyes (roadmap #8), so the skin's pores stay while spots and shading go.
- S5. Integrate v2 without new models: a programmatic contact shadow from Light from (roadmap #13, step 3).
- S7. "y que podríamos agregar ahora ?" / "si dale" / "Yes, install": Photo > Straighten with GeoCalib (roadmap #15). The user also said: "recuerda que este proyecto hasta ahora desde el punto de vista del uso, no de la energía gastada, debe ser gratis".
- S6. Needs a download, to ask the user: LaMa for cables (Acly inpaint nodes), DA3-Small for depth of field, BiRefNet matting for mask edges, GeoCalib for horizon and verticals.

## Tasks

| ID | Specs | Route | Status | Commit |
| --- | --- | --- | --- | --- |
| T1 | S2 | inline | done (test_cables RED then GREEN; Krita ops IT RED then GREEN; real SAM on three photos) | feat(cleanup): cables as lines |
| T2 | S3 | inline | pending | - |
| T3 | S4 | - | covered by existing work (face_parts.lift, smooth.with_grain); no change | - |
| T4 | S5 | inline | done (test_shadow RED then GREEN; Krita ops IT RED then GREEN; UI IT after the code; real person checked) | feat(integrate): contact shadow |
| T5 | S6 | ask | GeoCalib approved and done (T6); LaMa, DA3-Small, BiRefNet not asked | - |
| T6 | S7 | inline | done (test_upright after the code; Krita ops IT and UI IT after the code: RED not observed; real photo checked end to end) | feat(photo): straighten |

## Log

- L1 (2026-11-27) User: "mientras pruebo esto comienza a trabajar en el resto de las cosas que aun no se hacen". Today's work committed on feat/model-choice in five units (c33e9a1..2ac8539); new work in a worktree on feat/roadmap so the user's Krita (which loads the plugin from the main checkout) is not touched while testing. Order: cables first (the user's current pain), then the no-download items; downloads asked before.
- L2 (2026-11-27) T1. No numpy or OpenCV in Krita's Python. Lines: darker than the surroundings (blurred at the working long side / 100) by 25 over surroundings of at least 90, thin (Qt shrink-and-grow thickness test), at least the long side / 20 long, grown 2 px, at 1600 px. First real probe without the sky: 4 drawn cables found but 54 false lines on prueba_111 (window frames, curbs, facade edges). Then only in the sky SAM finds ("sky" asked in the same graph) closed over thin gaps: a facade edge against the sky (sky on one side) still came in; with the sky closed (grown then shrunk) only gaps with sky on both sides: cables.jpg 4 lines (the four cables, end to end), prueba_111 and prueba_101 0. Find on 4310 px: 31 s, the lines off the GUI thread.
- L3 (2026-11-27) T3 checked: Under the eyes (face_parts.lift) already trades the blurred shading (low frequency) for the cheek's and keeps each pixel's detail (high frequency), dark creases at DARK_KEEP; the healing brush fills the spots and puts the skin's grain back (smooth.with_grain). That is the roadmap's frequency separation: nothing to add. T2 (Remove's shadow: Remove has no light direction) and T4 (Integrate's contact shadow: on by default or a choice?) need a product decision; T5 needs downloads approved.
- L4 (2026-11-27) User: "Contact shadow". Done as its own "Contact shadow" layer (like Integrate's other two layers, dosed by opacity), a checkbox ticked by default; the operation's contact_shadow stays False by default so other callers are unchanged. workbench.shadow.cast: each object pixel cast at its height above the base (side light: 0.8 heights long, 0.22 deep; behind: toward the viewer 0.35; bottom: back 0.35; top: no cast), fading 70 % to the top, plus a contact under the lowest tenth; drawn at 512 px off the GUI thread, blurred by height / 25, 60 % at most, never over the object. Real check: SAM's person on prueba_101 (a street in shade): a soft streak from the feet to the right with light from the left, a short one toward the viewer from behind.
- L5 (2026-11-27) T6. GeoCalib: code Apache-2.0, weights CC BY 4.0 (README of cvg/GeoCalib); free and local. Installed in the ai_diffusion ComfyUI venv with --no-deps (every dependency was there; snapshot pip-freeze-before-geocalib.txt; only geocalib added); weights pinhole.tar 116 MB from the official release. Own node comfyui_nodes/atelier_geocalib (not ComfyUI-PanoTools, a 7-star pack), linked into custom_nodes; ComfyUI must restart to load it. Signs found with GeoCalib itself: the tilted copy straightened measured roll -0.01, pitch 0.13; through straighten.apply in Krita: 3.05/-2.01 to -0.08/-0.13, zoom 1.21. Not run through ComfyUI yet (needs its restart).
- L6 (2026-11-27) User: "creo mque lo que está faltando es agrandar la foto y que la IA haga un outpaint, o algo así". Straighten's Fill the corners with AI (ticked by default): no zoom, the empty corners (grown by long side / 100, carried past the document's border because Krita's feather counts the outside as unselected: the corner pixels came out 83/255) inpainted by SDXL Fooocus at denoise 1 with masked.inpaint_selection (tight border, no mark) on "Straightened corners". Fake engine and UI IT green (982 OK). Not checked with the real SDXL: ComfyUI was down (Krita closed at 21:24).
- L7 (2026-11-27) ComfyUI restarted with Krita: the AtelierGeoCalib node loaded (0.0 s, no error). Real end to end through ComfyUI: prueba_101 measured roll -1.64, pitch -1.33 in 1.4 s; corners filled by SDXL in 29 s with no visible seam (wall, sky, door, pavement continued); the tilted test photo straightened likewise (its own black PIL corners stay: they are part of that picture).
