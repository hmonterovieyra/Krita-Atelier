# Krita Atelier — Phase 1 (MVP)

Objective: Krita plugin (docker) that enhances a prompt and runs generate / add / remove / expand / upscale / reference jobs on the local ComfyUI server, delivering non-destructive Krita layers.
Branch: `feat/phase1-mvp`. Delivery: ask-on-risk. Test runner: stdlib `unittest` (`python3 -m unittest discover -s tests -t .`); Krita-dependent code verified headless with `kritarunner`.
Full product prompt: `PROMPT_krita_studio.md`.

## Specs

- S1 Plugin installable in Krita (`~/.local/share/krita/pykrita/`), shows a "Krita Atelier" docker. User: "que esta aplicación pueda ser puesta como un plugin dentro de krita".
- S2 Prompt enhancement: user prompt (often Spanish) becomes a detailed positive + negative prompt; both shown and editable. User: "un prompt puesto por el usuario pero mejorado notablemente".
- S3 Generate from text, result as a new layer in Krita. User: "generar la imagen que se le diga".
- S4 Reference images (IP-Adapter) with weight. User: "permotir poner fotos de referencia para obtener imágenes o rostros de referencia" (face identity is Phase 2: needs models not installed).
- S5 Remove objects in a selected region. User: "Debe además permitir sacar objetos".
- S6 Add objects/animals/people with the Krita-native pipeline (layers, transform, filter masks, shadows, AI refine). User: "poner objetos, animales o personas".
- S7 Expand canvas guided by image and prompt. User: "agrandar imágenes creando el espacio vacío en base a la imagen y el prompt".
- S8 Upscale x2/x4.
- S9 Use Krita's own tools, never only as a viewer. User: "debes hacer uso de todas las herramientas que Krita tiene para hacer lo solicitado. No tiene sentido usar a Krita unicamente para dejar el contenido gráfico de lo realizado".
- S10 Each job saves a JSON recipe (inputs, prompts, seeds, models) next to the document.
- S11 Progress bar in the docker showing the real advance of the running job (stage and sampler steps). User: "una barra de estado que muestre e avance".
- S12 Mark the target with a brush: the docker activates a brush with which the user paints over the object; the painted area is the mask for remove / replace / modify (a rectangular selection still works as fallback). User: "Que el pincel que se mmuestre sea el que permita marcar eol objeto a quitar o cambiar por otro 9o mopdificar".
- S13 Replace the marked object by another one described by a prompt, as new non-destructive layers. User: "cambiar por otro".
- S14 Modify the marked area (keep its shape/identity, change it per a prompt with an adjustable strength), as new non-destructive layers. User: "mopdificar".
- S15 Large catalog of painters and styles: many painters with their facets/periods (e.g. Picasso: Tauromaquia, cubism, color periods), Salvador Dalí, Roberto Matta, photorealists, more surrealists, and all main movements/styles. User: "te falrta agregar más artistas como picasso en sus diferentes facetas Tauromancia, cubismo, colores, etc, falta Salvador Dali, Matta, algunos fotorealistas, más pintores surealistas".
- S16 Choose from a menu organized by style or by painter. User: "la idea es tener un menu por estilo o por pintor, y tener una lista larga de pintores y todos los estilos posibles".
- S17 Search that makes finding painters/styles easy (accent- and case-insensitive, Spanish and English names, typo-tolerant). User: "buscadores que permitan hacer la busqueda facil".

Assumption: without a local LLM, the enhancer is rule-based and cannot translate Spanish; it flags non-English prompts (Ollama adapter is a later decision).

## Tasks

| ID | Specs | Route | Status | Commit |
|----|-------|-------|--------|--------|
| T1 | S1 | inline | done | b0d21b0 |
| T2 | S2, S10 | inline | done | 8316b94 |
| T3 | S3, S4, S5, S7, S8 | inline | done | 02f9fab |
| T4 | S6, S9 | delegated (context backstop) | done | d79c141 |
| T5 | S3-S8, S10 | delegated (context backstop) | done | c9cd224 |
| T6 | S1, S2 (+ S3-S8, S10 via UI) | delegated (context backstop) | done | da97108 |

| T7 | S11-S14 | delegated (context backstop) | done | 5b1c864 |
| T8 | S15, S17 (catalog + search + enhancer) | delegated (parallel with T7, disjoint surfaces) | done | e567411 |
| T9 | S16, S17 (docker menu + search UI) | inline | done | a471c85 |

Route evidence: single writer, sequential dependent units; no Writer trigger.

## Log

- L1 (2026-11-08) User request: "haz con opencode y gentle AI una aplicación con una interfaz para texto y gráfica que permita, a través de Krita, generar la imagen que se le diga. La interfaz debe permotir poner fotos  de referencia para obtener imágenes o rostros de referencia y a través de todo esto y un prompt puesto por el usuario pero mejorado notablemente obtener resultados en Krita. [...] Debe además permitir sacar objetos, poner objetos, animales o personas, agrandar imágenes creando el espacio vacío en base a la imagen y el prompt, y toda cosa novedosa y exótica que ninguna otra aplicación del mercado tenga"
- L2 User: "debes hacer uso de todas las herramientas que Krita tiene para hacer lo solicitado. No tiene sentido usar a Krita unicamente para dejar el contenido gráfico de lo realizado"
- L3 User: "que esta aplicación pueda ser puesta como un plugin dentro de krita, que además te pregunte, despues de analizar las fotos dibujos de referencia y el rompt, que en particular deseas usar como referencia [...]" (interview, technique menu, per-object color, focus, HDR: Phase 2).
- L4 User: "Sí, empezá" → Phase 1 started on `feat/phase1-mvp`.
- L5 Evidence: no pytest on the machine → stdlib unittest. Node names verified via `/object_info`: `IPAdapterAdvanced`, `IPAdapterModelLoader`, `CLIPVisionLoader`, `ImagePadForOutpaint`, `UpscaleModelLoader`, `ImageUpscaleWithModel`, `INPAINT_*` Fooocus nodes.
- L6 T1 evidence: 4 unittest cases green (install links + kritarc idempotent); headless Krita imports plugin and registers docker (`plugin_loads` → "OK 0.1.0").
- L7 T2 evidence: RED (ModuleNotFoundError for prompting/recipes) → GREEN 17/17. Rule-based enhancer flags Spanish (`prompt_not_english`), supports 8 painting techniques with weights; recipes saved to `<doc>.atelier/<stamp>-<op>.json` without overwriting.
- L8 T3 evidence: RED (ModuleNotFoundError comfyui) → GREEN 35 unit tests; real ComfyUI integration (ATELIER_COMFY_IT=1) 5/5 OK in 24 s: txt2img 512², txt2img+IP-Adapter, Fooocus inpaint, outpaint right=128 → 640x512, upscale x2 → 1024². Engram mirror: pending (not written this session).
- L9 T4 evidence: RED (ModuleNotFoundError `krita_atelier.workbench.geometry`; 8/8 Krita IT failures) → GREEN 15 geometry unit tests + 9/9 headless Krita IT (ATELIER_KRITA_IT=1): `compose_object` builds group "Ferret" = Cast shadow (multiply, 178, gaussian blur) / Contact shadow (multiply, 217) / object + filter masks colorbalance, hsvadjustment / Lamp rim light (overlay, 115, inherit alpha); `add_refine_layer` adds "AI refine" + transparencymask "Refine area"; .kra reopens with the same tree, PNG 160x120 renders the stack.
- L10 Parent spot check of T4: unit suite OK (64, 14 skipped); `ATELIER_KRITA_IT=1` Krita integration 9/9 OK; diff limited to allowed surfaces.
- L11 T5 evidence: RED (ModuleNotFoundError `krita_atelier.imaging` / `krita_atelier.operations`; 11/11 Krita ops IT failures) → GREEN: unit suite 116 OK (26 skipped; +10 keying, +30 pure ops); `ATELIER_KRITA_IT=1` Krita IT 21/21 OK (9 workbench + 11 ops with fake engine: layer names/order, existing layers byte-identical, transparency masks, canvas 260x170 after expand and 520x340 after x2, recipes in `ops.atelier/`, `document_not_saved` warning); real `generate` 512x512 4 steps with ATELIER_COMFY_IT=1 OK (12/12, 17 s). Pure-Python green key on 832x1216: ~0.48 s. Krita adds a global "Selection Mask" node on `setSelection`; tests ignore `selectionmask` nodes.
- L12 Parent spot check of T5: unit suite 116 OK (26 skipped); `ATELIER_KRITA_IT=1` operations 11 OK (1 skipped). Real-model quality of remove/expand/upscale/add_object not yet checked by eye (Risk item 6) → real smoke run next.
- L13 Real-model smoke (headless Krita + ComfyUI, scene gato_perro_cartas.png): add_object ferret integrated with shadows (slightly bright), remove chip stacks → clean continuous felt, expand right=320 → seamless armchair/wall. Checked by eye; Risk item 6 accepted. Open: kritarunner aborts (exit 134) during teardown after work and saves complete.
- L14 T6 evidence: RED (ImportError `krita_atelier.ui.i18n`; AttributeError `ComfyClient.interrupt`/`is_reachable`; 13/13 Krita UI IT failing with ModuleNotFoundError `krita_atelier.ui.panel`) → GREEN: unit suite 151 run OK (39 skipped; +19 pure UI, +3 client); `ATELIER_KRITA_IT=1` Krita IT 34 OK (1 skipped) incl. 13 panel tests: enhance fills editable fields, Spanish notice visible, technique weights reach the enhancer, references reach `generate`, Generate/Remove/Add/Expand/Upscale layers, no-selection messages with no engine call, engine calls off the GUI thread, Cancel mid-job (timer fires during the job) interrupts once and re-enables buttons, errors as text. Open: operations re-enhance from the raw prompt, so edits to the positive/negative fields are not used by jobs (needs an operations change outside T6 surfaces).
- L15 Parent spot check of T6: unit 151 OK (39 skipped); UI headless 13 OK. Gap found: edited positive/negative prompts are ignored by operations (S2 'editable') → fix in follow-up commit.
- L16 S2 gap fixed: `generate(enhanced=...)`; panel passes edited fields when prompt/style/techniques match the last Enhance, else re-enhances. RED: 2 new UI tests failed (original prompt used) → GREEN: unit OK (41 skipped), Krita IT 36 OK (1 skipped).
- L17 Independent verifier (whole feature, baseline c5de702): S1–S10 met. Blocker B1 (panel destroyed mid-job → RuntimeError to Krita excepthook) fixed; advisories fixed: re-entrancy guard in `_run`, add_object rolls back its group when refine fails. RED: 3 new tests failed as reported → GREEN: unit OK (44 skipped), Krita IT 39 OK (1 skipped). Open advisories (documented): Cancel cannot abort an in-flight HTTP request (ends at request_timeout), /interrupt is server-wide, closing the document mid-job gives a generic error. Engram mirror still pending.
- L18 (2026-11-08) User: "faltan varias cosas, una barra de estado que muestre e avance. Que el pincel que se mmuestre sea el que permita marcar eol objeto a quitar o cambiar por otro 9o mopdificar" → S11–S14, T7.
- L19 (2026-11-08) User: "te falrta agregar más artistas como picasso en sus diferentes facetas Tauromancia, cubismo, colores, etc, falta Salvador Dali, Matta, algunos fotorealistas, más pintores surealistas, la idea es tener un menu por estilo o por pintor, y tener una lista larga de pintores y todos los estilos posibles y buscadores que permitan hacer la busqueda facil" → S15–S17, T8 (now, parallel), T9 (after T7).
- L20 T7 evidence: RED at base (scratch copy of HEAD + new tests): ImportError `comfyui.websocket`, `operations.progress`, `operations.mark`; 15/15 Krita mark/progress IT failing → GREEN: unit 233 OK (60 skipped; +12 websocket/progress-over-ws with a fake socketserver ws server incl. 16/64-bit lengths, ping/pong, close, other-prompt filter, fallback to polling; +13 stages/i18n/strength); `ATELIER_KRITA_IT=1` Krita IT 54 OK (1 skipped; 39 existing unchanged + 15 new: bar 467/1000 and "Generating 12/30 (step 2 of 3)" mid-job, reset after done/error/cancel; mark layer on top at opacity 128, reused once; remove/replace/modify masks follow the painted L (inside 255, bbox-only 0), mark hidden at upload and after success, shown again on failure; no mark + no selection → message, 0 graphs; recipes replace/modify with strength 0.4); `ATELIER_COMFY_IT=1` real websocket progress 512² 4 steps OK (26 s). `remove` refactored onto shared `masked.inpaint_selection`; its tests unchanged and green. Not verifiable headless: active node, brush tool switch, color and size (no window/view; checked with a stand-in view). Deviation: stage text in a new label above the bar (the existing job label keeps "running...", pinned by the cancel test); a hidden mark is not used as mask.
- L21 Parent spot check: unit OK (233, 60 skipped); Krita IT 54 OK (1 skipped) incl. 15 new mark/progress tests. T8 committed e567411 (295 artists, 48 facets, 107 styles; legacy enhancer output identical on 156 cases). Pending: brush tool/color/size activation needs one check in the real Krita window (not observable headless); independent verifier for T7 threads (Risk item 4) not run to save tokens at user's request.
- L22 T9: CatalogPicker (search + By style\/By painter tree + chosen items with weights) inside the Painting box; choices merge with the quick techniques into enhance(). Pure model tests RED (ImportError) → GREEN 10\/10; Krita UI tests 19 OK incl. 2 picker tests (written with the code, RED not observed). Unit OK (62 skipped); Krita IT ops\/mark\/workbench OK.
- L23 User chose OpenCode + Gentle AI for Phase 2 → handoff written in HANDOFF_OPENCODE.md.
