# Krita Atelier

A Krita plugin that acts as an AI creative director: it enhances your prompt, uses reference images, and generates, adds, removes or expands content on the local ComfyUI server of [Krita AI Diffusion](https://github.com/Acly/krita-ai-diffusion), delivering every step as editable Krita layers.

Status: Phase 1 (MVP) in progress. See `odd/tasks/krita-atelier-phase1.md` and `PROMPT_krita_studio.md`.

## Requirements

- Krita 5.2+ (tested with the 5.3.4.1 AppImage in `~/Applications`).
- Krita AI Diffusion with its local managed server running (`http://127.0.0.1:8188`).

## Install

```bash
scripts/install.sh
```

The script symlinks the plugin into `~/.local/share/krita/pykrita/` and enables it in `~/.config/kritarc`. Restart Krita, then open **Settings > Dockers > Krita Atelier**.

## Using the docker

Open **Settings > Dockers > Krita Atelier** with a document open. The panel follows Krita's language (English or Spanish).

The panel has one tab per operation, each with its own inputs and its own run button: **Create**, **References**, **Painters and styles**, **Remove**, **Replace**, **Modify**, **Add object**, **Expand**, **Upscale** and **Finish**. Above the tabs sit the local-model switch and the translation check; below them sit **Seed** (empty for a random seed), **Cancel**, the progress bar and the status lines, shared by every tab.

1. **Create**: write a prompt and press **Enhance**: the positive and negative prompts appear and can be edited. With **Use the local LLM (Ollama)** ticked the local model translates and rewrites it (off the GUI thread) and a notice says which engine wrote the prompts; without it, a prompt that is not in English is kept as written. Tick **Use the chosen painters and styles** to generate with the painters and styles chosen in their tab; otherwise **Generate** makes a photo.
2. **References**: add images (weight 0.6 by default) that guide generation and the painters and styles through IP-Adapter, and analyze them to answer the creative interview.
3. **Painters and styles**: browse **By style** (movements and techniques with their painters) or **By painter** (with periods such as Picasso's Blue Period or La Tauromaquia), or type in the search box (accent- and typo-tolerant, English or Spanish names). Add items with double-click or **Add selected** and set each weight (0.1–2.0). **Apply to canvas** repaints what the canvas shows with every chosen technique (image-to-image at **Strength** 0.1–0.95, default 0.7: low keeps the picture, high lets the technique repaint it); each technique becomes a "Technique: …" layer mixed at its weight, and **Per region** puts the first technique on the subject found in **Finish** and the second on the background. The **Description** says what the canvas shows, so the subjects are kept: it is translated like the other texts, and when it is empty the local model describes the canvas (the sentence appears in the field, editable); with the local model off you are asked to write it. An empty canvas is refused. **Show technique examples** renders a thumbnail per technique. The catalog has 295 painters, 48 periods and 107 styles (`krita_atelier/catalog/catalog.json`).
4. **Remove**, **Replace**, **Modify** and **Add object** each have their own **Mark with brush** and **Clear mark**, with their own mark layer and colour: remove red (`Atelier mark: remove`), replace blue (`Atelier mark: replace`), modify green (`Atelier mark: modify`) and add-object yellow (`Atelier mark: add`). The button creates (or shows again) that semi-transparent layer, makes it active and switches to Krita's freehand brush with the operation's colour; paint over the target. Remove, Replace and Modify use the painted pixels of their own mark as their mask (without a visible mark they use the active selection); Add object takes the feet (bottom centre) and height of the object from the yellow mark. Every mark is hidden while a job reads the image; after a successful job only that operation's mark is discarded, and a failed or cancelled job keeps it to retry. A Phase 1 document with a single `Atelier mark` layer gets it renamed to the operation's mark with its paint intact.
5. The texts of **Replace** (the new object), **Modify** (the change, with **Strength** 0.2–0.9, default 0.55), **Add object** (with the light side) and **Expand** (an optional description of what continues outside, plus the pixels per side) are translated and improved automatically before their job, or on demand with **Improve text**; the recipe keeps the original typed text. **Upscale** offers ×2 and ×4.
6. **Finish**: find the subject, then apply colour (full, black and white, sepia, colour only on the subject) and finishing effects as layers.
7. While a job runs, the progress bar shows its stage (Uploading, Generating 12/30, Refining 5/30, Adding layers) and the step of the operation (e.g. "step 2 of 3"); the sampler steps come from ComfyUI's websocket, and the bar stays busy when the websocket is not available. The status lines show whether ComfyUI is reachable at `http://127.0.0.1:8188`, the running job, the last result (new layer, recipe path or the unsaved-document warning) and errors. **Cancel** interrupts the running ComfyUI job.

Note: **Generate** uses your edited positive/negative prompts as long as the prompt, style and techniques are unchanged since **Enhance**; otherwise it enhances again and refreshes both fields.

## Operations

`krita_atelier/operations/` holds the use cases that run inside Krita on the active document. Each one adds new, named layers made with Krita's tools, never changes existing layers, and returns an `OperationResult` (layer, recipe, recipe path, warnings). The recipe is saved to `<document>.atelier/` next to the `.kra`; an unsaved document gets the `document_not_saved` warning instead.

| Function | Module | Result |
|----------|--------|--------|
| `generate(doc, prompt, style, techniques, references, seed)` | `generate` | "Generated" layer at the document size; references are IP-Adapter photos (path or `(path, weight)`) |
| `remove(doc, selection, prompt="")` | `remove_object` | "Removed object" layer with a "Removed area" transparency mask from the grown, feathered selection |
| `expand(doc, left, top, right, bottom, prompt="")` | `expand_canvas` | canvas grown with Krita's resize; "Expanded area" layer masked to the new area |
| `upscale(doc, factor)` | `upscale` | document scaled x2/x4 with Krita; "AI upscale" layer on top |
| `add_object(doc, prompt, feet_x, feet_y, height, light_from)` | `add_object` | "Added object" group (shadows, filter masks, rim light) plus an "AI refine" layer |
| `replace(doc, selection, prompt)` | `replace_object` | "Replaced object" layer (inpaint at denoise 1.0 with the prompt) with a "Replaced area" transparency mask |
| `modify(doc, selection, prompt, strength=0.55)` | `modify_area` | "Modified area" layer (inpaint at denoise = strength, 0.2–0.9, guided by the existing content) with a "Modified area mask" |
| `mix(doc, prompt, choices, masks, source="prompt", strength=0.55)` | `technique_mix` | one "Technique: …" layer per chosen technique, mixed at its weight; `source="canvas"` repaints the visible canvas (image-to-image) instead of generating from the prompt |

`mark.mask_selection(doc, operation)` gives the selection for remove / replace / modify: the painted pixels of that operation's visible mark (`mark.ensure_mark(doc, operation)`, `mark.clear_mark(doc, operation)`), else the active selection; `mark.mark_bbox(doc, "add")` gives the yellow placement box. Each operation also takes `on_progress`, called with `progress.ProgressEvent` (stage, index, count, sampler value/maximum) for every stage and step.

The colour and finishing use cases add or remove only their own named layers: `selective_color.apply_color(doc, mode, masks, keep_in_colour=True)` adds "Atelier desaturate" (Saturation blend) and, for sepia, "Atelier sepia tint" (Color blend), with a transparency mask for per-object colour; `finishing.apply_finishing(doc, options, subject_mask)` adds "Atelier tone", "Atelier focus", "Atelier depth of field", "Atelier vignette" and "Atelier grain". Focus and depth of field need the subject mask from `vision.segment`; `clear_colour`/`clear_finishing` remove them.

Every function also takes `engine` (anything with `upload`, `run`, `download`; default `ComfyClient()`; `run(graph, timeout, progress=callback)` is used only when progress is requested) and `settings` (`jobs.OperationSettings`: checkpoint, steps, CFG, sampler, timeout). With a selection, `plan.placement_from_selection(x, y, w, h)` gives the feet and height for `add_object`. Operations are synchronous and call Krita, so they run on the GUI thread; the docker moves their engine calls to a worker thread (`krita_atelier/ui/worker.py`).

## Known limitations (Phase 1)

- **Cancel** marks the job cancelled and sends ComfyUI `/interrupt`, but it cannot abort an HTTP request already in flight: the docker shows the cancellation when the request returns or reaches `request_timeout` (30 s by default).
- ComfyUI's `/interrupt` is server-wide: it also stops whatever job the server is running, including one queued by another client.
- Closing or switching the document while a job runs ends that job and shows an error; layers the job already added stay in the document it started on.
- Sampler-step progress comes from ComfyUI's websocket. When `/ws` is not reachable the job still finishes by polling, but the bar stays busy with no step count until it ends.
- "Mark with brush" switches Krita to the freehand brush, its color and size only when a real window with a view exists; headless Krita can only create the mark layer.

## Local LLM (optional)

The local model powers prompt translation and enhancement, reference analysis, the vision check and the interview. It is optional: without it the rule-based enhancer runs and nothing is translated (the docker says so).

This machine has a **user-space** install, no sudo and no systemd service:

- Ollama v0.40.15 at `~/.local/opt/ollama`, server at `http://127.0.0.1:11434`.
- `scripts/ollama.sh start|stop|status` starts it after a reboot (it does not start by itself).
- `gemma3:4b` (3.4 GB, text + image) is the model; `qwen3-vl:4b` is installed but unused. `~/.local/opt/ollama/bin/ollama pull gemma3:4b` if it is missing.
- The client sends `keep_alive: 0`, so the model leaves the 6 GB of VRAM after each answer and never shares it with SDXL.

## Development

Run the unit tests (stdlib only, no Krita needed):

```bash
python3 -m unittest discover -s tests -t .
```

Run a module with Krita's scripting API headless (used by the Krita tests in `tests/krita/`):

```bash
ATELIER_RESULT=/tmp/result.txt KRITA_EXTRA_PATH="$PWD/tests/krita" scripts/krita-headless.sh plugin_loads
```

### Krita integration tests

The workbench adapter (`krita_atelier/workbench/`) builds layers, groups, filter masks and transparency masks with Krita's own API. Its integration tests drive the real Krita AppImage headless (they need a display, e.g. `DISPLAY=:0`) and are skipped unless enabled:

```bash
ATELIER_KRITA_IT=1 python3 -m unittest tests.test_integration_krita -v
```

Each run writes a `.kra` and a PNG into a fresh temporary directory and removes it afterwards.

The operations run against a fake engine in Krita; add `ATELIER_COMFY_IT=1` (ComfyUI at `http://127.0.0.1:8188`) for a real `generate`:

```bash
ATELIER_KRITA_IT=1 python3 -m unittest tests.test_integration_krita_ops -v
ATELIER_KRITA_IT=1 ATELIER_COMFY_IT=1 python3 -m unittest tests.test_integration_krita_ops -v
```

The docker panel is driven programmatically in Krita with a fake engine; the progress bar, the brush mark and replace/modify have their own module:

```bash
ATELIER_KRITA_IT=1 python3 -m unittest tests.test_integration_krita_ui tests.test_integration_krita_mark -v
```

The real ComfyUI websocket progress (a 512x512, 4-step job) is checked with:

```bash
ATELIER_COMFY_IT=1 python3 -m unittest tests.test_integration_comfy_progress -v
```
