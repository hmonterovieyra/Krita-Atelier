# Fix limbs

Objective: repaint a badly made arm, leg or hand the user marks, guided by the body's skeleton, so the limb comes out with correct anatomy; SDXL with the pose guide, or FLUX.2 Klein. Branch `feat/fix-limbs` (from `feat/coherence-review`). Delivery: ask-on-risk. Runners: `python3 -m unittest discover -s tests -t .`; Krita ITs with `ATELIER_KRITA_IT=1`.

## Specs

- S1 User: "hay alguna manera de mejorar completamente la anatomia umana sobre todo cuando la ia no deja buenas extremidades como piernas o brazos", then "Sí, armala" to the proposal: "Marcás con el pincel el brazo o la pierna que salió mal. DWPose saca el esqueleto del cuerpo, y en las manos MeshGraphormer da la forma 3D. Se vuelve a pintar solo lo marcado, guiado por ese esqueleto. Así el brazo sale con la articulación en su lugar y no se copia la deformación. Una segunda opción usa Klein con una orden ("corregí la anatomía del brazo izquierdo")."
- S2 Out of scope (proposal, "segunda etapa"): moving the skeleton's points by hand before painting.
- S4 Decision after the spike (L2): "Sí, armala así" to: "Marcás la extremidad y escribís en pocas palabras cómo tiene que quedar. El plugin la borra y Klein la redibuja. Dejaría afuera el esqueleto automático." The text is required. Replaces the skeleton and SDXL parts of S1.
- S3 Local and free; UI strings in English and Spanish ("usted"); README and CHANGELOG.

## Tasks

| ID | Specs | Route | Status | Commit |
| --- | --- | --- | --- | --- |
| T1 | S1 | inline | done (L2): the skeleton fails on broken bodies; erase + Klein redraw from a described position works | - |
| T2 | S4 | inline | done: wf.klein_edit(erase=) erases the first image's mask with MAT; klein_text.limbs_instruction (text required); test_workflows and test_klein_text RED then GREEN | this commit |
| T3 | S4 | inline | done: klein_edit.fix_limbs, brown "limbs" mark; Krita ops IT (layer, uploads, MAT, errors) GREEN | this commit |
| T4 | S4, S3 | inline | done: People > Fix limbs tab, texts en/es, README, CHANGELOG; UI IT and mark IT updated; all Krita ITs OK | this commit |
| T5 | S4 | inline | done (L3) | - |

## Log

- L1 (2026-12-04) User: "hay alguna manera de mejorar completamente la anatomia umana sobre todo cuando la ia no deja buenas extremidades como piernas o brazos", then "Sí, armala". Installed in ComfyUI: DWPreprocessor (DWPose, weights download on first use), MeshGraphormer-DepthMapPreprocessor, the SDXL union ControlNet (openpose type). The GPU has 6 GB.
- L2 (2026-12-04) Spike (scratchpad limbs, RealVisXL images with real broken limbs: three arms, a three-legged gymnast, twisted breakdance legs). DWPose reads a clean two-arm skeleton when one limb is extra, but on the truly broken bodies it fails exactly where it matters: the breakdancer's arms swapped, the gymnast's hand points drawn as long stray lines. SDXL inpaint with the openpose guide (strength 0.8, denoise 1.0 and 0.85) redrew the extra arm instead of removing it and made the gymnast's legs worse than plain SDXL. Klein editing the marked legs kept the three legs (it copies what it sees). What worked: erase the mark first with MAT (the Remove clutter model), then Klein draws the limb from a text that says its position ("both legs together raised straight up"): two clean legs with feet, grass behind (seeds 7 and 3). With a generic text ("correct anatomy, natural for her pose") Klein drew no legs on the gymnast and an extra head on the breakdancer. Asked the user how to go on (the approved plan relied on the skeleton).
- L3 (2026-12-04) User: "Sí, armala así". Built S4; the pose guide written for the spike was dropped (never committed). Real check in headless Krita with ComfyUI (seed 7): the three-legged gymnast became two clean legs with feet from the Spanish text "las dos piernas juntas, estiradas hacia arriba, calzas verdes, pies descalzos" and from its English version; the breakdancer's twisted legs became two legs in a V with sneakers. No seam at the mask edge on a 1:1 crop. Checks: unit suite OK, all Krita ITs OK.
- L4 (2026-12-05) Review: with the local model on, gemma3 kept an order as an order ("corregí las piernas, que queden juntas y estiradas hacia arriba" -> "correct the legs to be together and stretched upwards"), which "Draw the person's {text}" broke. Real check in headless Krita (seed 7): "Draw the erased part of the person anew: {text}" drew clean legs but lost the breakdancer's V; "Draw the person's missing limbs exactly as described: {text}" drew two clean legs from the order, two green legs from the description and kept the V. Kept the latter.
