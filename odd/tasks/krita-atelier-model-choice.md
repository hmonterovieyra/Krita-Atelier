# Krita Atelier: choose the model (SDXL or FLUX.2 Klein) in each tab

Objective: every generating tab offers a model menu (SDXL or FLUX.2 Klein); a tab whose function exists in only one model shows it fixed; the separate Edit (Klein) tab goes away and its function moves into Modify.
Branch: feat/model-choice (from feat/reference-roles at c8d9304). Delivery: ask-on-risk (chain strategy asked before any PR). Test runner: stdlib unittest (`python3 -m unittest discover -s tests -t .`); Krita IT with ATELIER_KRITA_IT=1; real ComfyUI with ATELIER_COMFY_IT=1.

## Specs

- S1. "En la pestaña crear debiera haber un menú que indique con cual modelo quieres trabajar, y luego en el resto nde las pestañas lo mismo a no ser que hayan dentro de alguna de las pestañas funcionalidades que solo funcionan con uno de los modelos en cuyo caso la opción cambio de modelo se deshabilia y queda el modelo que permite la funcionalidad." Menu (SDXL default, FLUX.2 Klein) in Create, Painters and styles, Remove, Replace, Modify, Add object and Change face. Expand and Enhance details show SDXL fixed (menu disabled). Upscale, Detect, Finish, Save, References and Settings have no menu. Klein is disabled in the menus, with the missing files named, when the server lacks them.
- S2. Create with Klein: text to image at the document size, guided by the References images (up to 3, as reference latents); the prompt is used as written (Klein reads any language), with the chosen painters and styles appended when "Use the chosen painters and styles" is ticked.
- S3. Painters and styles with Klein: each chosen technique repaints the visible canvas through a Klein edit instruction built from its catalog phrase, one layer per technique mixed at its weight, regions as today.
- S4. Remove, Replace, Modify and Add object with Klein: the same crop around the mark and the same grown, feathered mask as SDXL; Klein edits the crop following an instruction (the mark shown to it in red on a second image) and only the masked area is kept. Modify with Klein and no mark edits the whole visible canvas (what the Edit tab did).
- S5. Change face with Klein: the face of the reference image is put on the faces of the canvas by a Klein edit; the selection and the faces picked limit it like today; Enhance-details of the new face is SDXL only and disabled with Klein.
- S6. "Actualmente es dificil ver como trabajar con la pesta Editar (Klein) ya que no es autosuficiente" The Edit (Klein) tab is removed. References stay in the References tab; with Klein their roles and weights are not used (the tab says so).
- S7. With SDXL chosen (the default) every tab behaves exactly as before: same graphs, uploads, recipes and layers; the existing tests pass unchanged except the tab list.

## Tasks

| ID | Specs | Route | Status | Commit |
| --- | --- | --- | --- | --- |
| T1 | S2, S4, S7 | inline | done (RED then GREEN; the crop edit is klein_edit with the marked crop as image 2) | feat(klein): text to image and instructions |
| T2 | S2–S5, S7 | inline | done (Krita IT: generate, remove, replace, mix, face with the fake engine; SDXL ops unchanged) | feat(klein): operations |
| T3 | S1, S6, S7 | inline | done (Krita UI IT 75 OK incl. model menus; full suite 680 OK) | feat(ui): model menu per tab |
| T4 | S1–S6 | inline | done: real remove and replace on a photo; red-mark approach replaced by plain instructions + What to remove field | fix(klein) |

## Log

- L1 (2026-11-20) "creo que debemos cambiar el uso del nuevo modelo. En la pestaña crear debiera haber un menú que indique con cual modelo quieres trabajar, y luego en el resto nde las pestañas lo mismo a no ser que hayan dentro de alguna de las pestañas funcionalidades que solo funcionan con uno de los modelos en cuyo caso la opción cambio de modelo se deshabilia y queda el modelo que permite la funcionalidad. Actualmente es dificil ver como trabajar con la pesta Editar (Klein) ya que no es autosuficiente, o sea necesita de otras pestañas e alguna nmodalidad para poder traabajar co n ella"
- L2 (2026-11-20) The capability map (table in the conversation) was proposed; "confirmo".
- Risk noted: Klein regenerates the whole crop, only the masked area is kept, so seams must be checked on real images.
- L3 (2026-11-20) Real check: Klein ignored the mark drawn in red on a second image (remove left the fox, replace painted owl spots on it); plain instructions naming the object worked ("remove the fox", "replace the fox with a snowy owl"), and "remove the main object in the center" moved the fox instead of removing it. Fix: Klein gets only the crop centred on the mark; Remove gets a "What to remove" field enabled with Klein and required by it. After the fix: the fox removed with continuous snow and no visible seam; the owl well integrated (its tail kept the fox's tail shape inside the mark).
- L4 (2026-11-20) "en ne menu quitar cuando tenga el modelo FLUX en el espacio\"Que quitar\" seria bueno que ya que está marcado, la IA haga una descripción detallada de lo que se marcó para que la funcionalidad se ejecute de mejor manera" / "pero yo me refiero a la pestaña \"Quitar\"". Done: Describe the mark button (vision model on a crop of the mark) and automatic naming when Remove runs with Klein, an empty field and the local model on. Real check: gemma3:4b named the fox crop "the red fox sitting in snow". Krita IT 75 OK, full suite OK.
- L5 (2026-11-20) "no hay manera de regular el peso del modelo en Pintores y Estilos usando FLUX". Checked on the real model: partial denoise (0.35, 0.55) returns the photo almost unchanged, and wording ("subtle", "halfway") is not monotonic. Done: Strength stays enabled with Klein (0.1–1) and is the opacity of a "Klein techniques" group holding the technique layers; at 1 no group (as before). Krita IT ops 18 OK, UI 75 OK.
