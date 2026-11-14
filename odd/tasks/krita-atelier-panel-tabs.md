# Krita Atelier: one tab per operation, painters and styles applied to the canvas

Objective: reorganise the docker into tabs, one per operation with its own parameters and run button, and move painters and styles into their own tab that applies the chosen technique to what the canvas shows.
Branch: feat/panel-tabs (from feat/phase2-interview at 0faf4c7). Delivery: single PR, decided by the user. Test runner: stdlib unittest; Krita IT with ATELIER_KRITA_IT=1.

## Specs

- S1. "cada modificador tenga su propia pestaña con su parametrización y boton generar y etc." Every operation (create, remove, replace, modify, add object, expand, upscale, painters and styles, finishing) gets its own tab with its own inputs, its own marks where it uses one, and its own run button.
- S2. "La tecnica pistórica no tiene sentido que tenga estilo y despues pintores y estilos." The photo/painting radio buttons and the eight fixed technique checkboxes are removed; the painter and style catalog (search, menu by style or painter, weights) is the only technique picker. All eight old techniques exist in the catalog, so nothing is lost.
- S3. "Deja pintores y estilos con todas las características tambien en una pestaña por separado y que se aplique a lo mque se esté mostrando en ese momento en pantalla." The painters and styles tab keeps every feature (catalog, weights, mixing by regions, examples, estimate) and its main button applies the chosen techniques to the visible canvas (image-to-image over the document projection), one layer per technique mixed at its weight.
- S4. "Si no se ha generado nada y no se ha subido alñhguna imagen de referencia le aplicará la tecnica a lo que se muestra e pantalla." The source is always what the canvas shows. Assumption: reference photos, when present, guide the result through IP-Adapter; they are not the source. An empty (single-colour) canvas is rejected with a clear message.
- S5. The create tab can still generate with the chosen painters and styles through an explicit "use the chosen painters and styles" option (replaces the old painting radio).
- S6. Shared controls stay outside the tabs: the local-model switch and status, the seed, the translation confirmation, progress, cancel and the job, result and error lines. The expand tab gets its own optional description field, translated like the other modifiers.

- S8. "parta el otro plugin ya descargué varios modelos, mbúscalos y haz uso de ellos dependiendo lo que se esté solicitando o el estilmpictórico requerido" Each job uses the installed SDXL checkpoint of its family (photo: RealVisXL, painting: ZavyChroma XL, anime: Nova Anime XL), read from ComfyUI; edits of a canvas keep the family of its last generation or technique; a Settings switch turns it off. SD 1.5 (DreamShaper 8, Serenity) and v-prediction (NoobAI-XL Vpred) files are not used: the operations need SDXL IP-Adapter and Fooocus inpaint.
- S9. "cuando se le pone mayor intensidad al artista, no solo aplica con mayor intensidad la técnica pistórica sino que cambia la imagen. La idea es aplicar la técnica pero conservando la imagen de referencia que pa este caso es el lienzo" Applying a technique keeps the canvas composition at any strength: the SDXL union ControlNet holds the canvas edges.

- S7. Applying a technique keeps the subjects of the canvas: the description is required; with the local model on and the field empty, the vision model writes it from the canvas (shown and editable). Default strength 0.7.

## Tasks

| ID | Specs | Route | Status | Commit |
| --- | --- | --- | --- | --- |
| T1 | S3, S4 | inline | done (RED then GREEN: 6 pure + 9 Krita mix tests) | 326176e |
| T2 | S1, S2, S5, S6 | inline | done (Krita UI 46 OK, full suite 419 OK with ATELIER_KRITA_IT=1) | 176bb01 |
| T3 | S3, S7 | inline | done (RED then GREEN: Krita UI + pure) | feat(techniques): describe the canvas |
| T4 | S8 | inline | done (RED then GREEN: 15 pure, client, config, Krita UI; 487 + 51 OK) | feat(models): choose the checkpoint by style |
| T5 | S9 | inline | done (RED then GREEN: workflows, plan, Krita mix + UI; real engine) | feat(techniques): keep the canvas edges |

## Log

- L1 (2026-11-13, user, verbatim): "corrige el plugin para que cada modificador tenga su propia pestaña con su parametrización y boton generar y etc. La tecnica pistórica no tiene sentido que tenga estilo y despues pintores y estilos. Deja pintores y estilos con todas las características tambien en una pestaña por separado y que se aplique a lo mque se esté mostrando en ese momento en pantalla. Si no se ha generado nada y no se ha subido alñhguna imagen de referencia le aplicará la tecnica a lo que se muestra e pantalla. Bueno ya tienes la idea, mejora esto de acuerdo a etándares profesionales y corrige el plugin"
- L2: T1 adds `wf.image_to_image` and a `source="canvas"` mode to `technique_mix.mix` (reuses its layers, opacities, region masks and recipe). T2 rebuilds `ui/panel.py` around a QTabWidget, keeping the widget attribute names the tests use where the widget survives.
- L3: Verification: `python3 -m unittest` 419 OK (138 skipped); `ATELIER_KRITA_IT=1 python3 -m unittest` 419 OK (16 skipped, real ComfyUI only). A headless render of the panel in Spanish checked the tab layout. The catalog shows some details ("Technique", date ranges) in English in the Spanish UI; that comes from catalog.json and is out of scope.
- L4: Real-engine check (RealVisXL, Van Gogh, 608x416, seed 4): without a description at 0.55 and 0.7 the model replaced the scene (the cat became a bear, then a gallery); with "a cat and a dog playing cards at a green table, a lamp" at 0.7 the subjects stayed. The style is still mostly photographic because the checkpoint is a photo model; a painting checkpoint would need a download, so it is left to the user. The real vision model described the test image as "A cat and a dog are playing cards at a green table."
- L5: Gentle AI review assess of 0faf4c7..HEAD (committed only, untracked `.atl/` excluded): risk medium (executable change in `comfyui/workflows.py`), 14 paths, 1113 changed lines, review_due false (under_budget). No native review started. Risk: none of the high-risk items (no stored data, security, published contract, concurrency or delivery change; every changed behaviour has a test).
- L6 (2026-11-14, user, verbatim): "parta el otro plugin ya descargué varios modelos, mbúscalos y haz uso de ellos dependiendo lo que se esté solicitando o el estilmpictórico requerido"
- L7 (2026-11-14, user, verbatim): "cuando se le pone mayor intensidad al artista, no solo aplica con mayor intensidad la técnica pistórica sino que cambia la imagen. La idea es aplicar la técnica pero conservando la imagen de referencia que pa este caso es el lienzo"
- L8: Installed checkpoints read from the headers: SDXL RealVisXL, ZavyChroma XL v8, Nova Anime XL (Illustrious), NoobAI-XL Vpred (v-prediction); SD 1.5 DreamShaper 8 and Serenity. ControlNet: xinsir union SDXL promax is installed, so T5 uses it with ComfyUI's core Canny node.
- L9: Real engine, Van Gogh on gato_perro_cartas.png, strength 0.85, seed 4: RealVisXL without fidelity turned the cat into a dog; ZavyChroma without fidelity painted it but moved the scene; ZavyChroma with fidelity 0.65 kept the lamp, the cat, the dog, the table and the chips, painted. Verification: `python3 -m unittest` OK; Krita UI 52 OK, Krita mix 10 OK with ATELIER_KRITA_IT=1. Risk: none of the high-risk items (an optional settings field and an optional mix argument are added; every changed behaviour has a test).
