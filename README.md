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

1. Write a prompt and press **Enhance**: the positive and negative prompts appear and can be edited. A prompt that is not in English is kept as written and a notice says it works best in English.
2. Pick **Photo** or **Painting**; for Painting, tick techniques (each shows its reference painter) and set their weights (0.1–2.0).
3. Add **References** (images, weight 0.6 by default) to guide **Generate** through IP-Adapter.
4. Run an operation: **Generate**; **Remove object** (select it first); **Add object** (describe it, choose the light side, select where it should stand: its feet go at the bottom center of the selection); **Expand** (pixels per side); **Upscale ×2/×4**. Leave **Seed** empty for a random seed.
5. The status area shows whether ComfyUI is reachable at `http://127.0.0.1:8188`, the running job, the last result (new layer, recipe path or the unsaved-document warning) and errors. **Cancel** interrupts the running ComfyUI job.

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

Every function also takes `engine` (anything with `upload`, `run`, `download`; default `ComfyClient()`) and `settings` (`jobs.OperationSettings`: checkpoint, steps, CFG, sampler, timeout). With a selection, `plan.placement_from_selection(x, y, w, h)` gives the feet and height for `add_object`. Operations are synchronous and call Krita, so they run on the GUI thread; the docker moves their engine calls to a worker thread (`krita_atelier/ui/worker.py`).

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

The docker panel is driven programmatically in Krita with a fake engine:

```bash
ATELIER_KRITA_IT=1 python3 -m unittest tests.test_integration_krita_ui -v
```
