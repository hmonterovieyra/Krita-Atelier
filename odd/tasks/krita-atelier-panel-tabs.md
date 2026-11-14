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

## Tasks

| ID | Specs | Route | Status | Commit |
| --- | --- | --- | --- | --- |
| T1 | S3, S4 | inline | done (RED then GREEN: 6 pure + 9 Krita mix tests) | 326176e |
| T2 | S1, S2, S5, S6 | inline | done (Krita UI 46 OK, full suite 419 OK with ATELIER_KRITA_IT=1) | 34c5484 |

## Log

- L1 (2026-11-13, user, verbatim): "corrige el plugin para que cada modificador tenga su propia pestaña con su parametrización y boton generar y etc. La tecnica pistórica no tiene sentido que tenga estilo y despues pintores y estilos. Deja pintores y estilos con todas las características tambien en una pestaña por separado y que se aplique a lo mque se esté mostrando en ese momento en pantalla. Si no se ha generado nada y no se ha subido alñhguna imagen de referencia le aplicará la tecnica a lo que se muestra e pantalla. Bueno ya tienes la idea, mejora esto de acuerdo a etándares profesionales y corrige el plugin"
- L2: T1 adds `wf.image_to_image` and a `source="canvas"` mode to `technique_mix.mix` (reuses its layers, opacities, region masks and recipe). T2 rebuilds `ui/panel.py` around a QTabWidget, keeping the widget attribute names the tests use where the widget survives.
- L3: Verification: `python3 -m unittest` 419 OK (138 skipped); `ATELIER_KRITA_IT=1 python3 -m unittest` 419 OK (16 skipped, real ComfyUI only). A headless render of the panel in Spanish checked the tab layout. The catalog shows some details ("Technique", date ranges) in English in the Spanish UI; that comes from catalog.json and is out of scope.
