# Handoff to OpenCode + Gentle AI: Krita Atelier Phase 2

Read this first, then `PROMPT_krita_studio.md` (product vision) and `odd/tasks/krita-atelier-phase1.md` (Phase 1 specs S1–S17, tasks T1–T9 and the full log with evidence). Work with the Gentle AI ODD workflow: create `odd/tasks/krita-atelier-phase2.md` before the first source write.

## Where things stand (branch `feat/phase1-mvp`, all committed)

Phase 1 is built and tested: a Krita docker ("Krita Atelier") that enhances prompts, uses IP-Adapter reference photos, and runs generate / remove / replace / modify / add object / expand / upscale on the local ComfyUI server of Krita AI Diffusion, delivering every result as new named Krita layers with masks (never modifying user layers), plus a progress bar, brush marking ("Atelier mark" layer) and a searchable catalog of 295 painters, 48 periods and 107 styles.

Layout (screaming architecture):

| Path | What |
|---|---|
| `krita_atelier/prompting/` | rule-based enhancer (no translation), catalog ids as techniques |
| `krita_atelier/catalog/` | `catalog.json` + loader + search (pure Python) |
| `krita_atelier/comfyui/` | workflow builders, HTTP client, minimal websocket for progress |
| `krita_atelier/workbench/` | Krita layer/mask/filter helpers, `compose_object` |
| `krita_atelier/operations/` | use cases (one module per operation), pure planning in `plan.py`, `jobs.py`, `progress.py` |
| `krita_atelier/ui/` | docker panel, worker thread + nested event loop, i18n (en/es), catalog picker |
| `krita_atelier/recipes/` | JSON recipe saved next to the document (`<doc>.atelier/`) |

## How to run and test

- Install into Krita (symlinks + kritarc): `scripts/install.sh`, then restart Krita → Settings/Preferencias > Dockers/Paneles > Krita Atelier.
- Unit tests (system Python 3.12, stdlib only, no numpy/pytest; never install packages): `python3 -m unittest discover -s tests -t .`
- Headless Krita tests (needs DISPLAY=:0): `ATELIER_KRITA_IT=1 python3 -m unittest tests.test_integration_krita tests.test_integration_krita_ops tests.test_integration_krita_ui tests.test_integration_krita_mark`
- Real ComfyUI tests: `ATELIER_COMFY_IT=1 python3 -m unittest tests.test_integration_comfy tests.test_integration_comfy_progress`. Start the server if Krita is not running it: `cd ~/.local/share/krita/ai_diffusion/server/ComfyUI && ../venv/bin/python -su main.py --port 8188`. Never call `/interrupt` on the real server in tests.
- `scripts/krita-headless.sh <module>` runs a module with Krita's API (kritarunner). It swallows stdout (write results to a file) and may exit 134 during teardown after finishing: judge by the result file.

Key facts: Krita 5.3.4.1 AppImage (Python 3.13 + PyQt5, no numpy); GPU RTX 3060 Laptop 6 GB VRAM (one job at a time; never keep an LLM and SDXL in VRAM together); checkpoint `RealVisXL_V5.0_fp16`; Fooocus inpaint, IP-Adapter SDXL, OmniSR upscalers installed; no face-identity, segmentation or background-removal models, no Ollama.

## Open items from Phase 1 (check first)

1. Verify in the real Krita window that "Mark with brush" activates the brush tool with a visible color and size (not observable headless).
2. Independent review of the T7 threads (websocket listener and cross-thread progress relay): not run yet.
3. Review catalog facts (years, series names) in `krita_atelier/catalog/catalog.json`.
4. Known limits: Cancel cannot abort an in-flight HTTP request (ends at `request_timeout`); ComfyUI `/interrupt` is server-wide; closing the document mid-job shows a generic error.
5. Push / PR / merge of `feat/phase1-mvp` are the user's decision.

## Phase 2 scope (from `PROMPT_krita_studio.md`, validate with the user before building)

- Prompt translation and real enhancement with a local LLM (Ollama): ask the user before installing; name, size and source of every model.
- Reference analysis + creative interview: what to take from each reference (face, pose, palette, composition, background, object).
- Technique menu with locally generated example thumbnails per technique/painter; technique mixing per region.
- Per-object color / black and white; finishing: focus, depth of field, HDR, grain.
- Face reference (identity) with a model that fits 6 GB VRAM.
- Self-verification loop: check that the result matches the request, retry with another strategy.

## Rules that the user set

- Krita is the workbench, not a viewer: build every edit with Krita's own tools (layers, masks, filters, transforms, blend modes); AI only creates or refines content.
- Never modify or delete the user's layers; everything new goes on named layers.
- Code, identifiers and comments in English; UI strings via i18n with Spanish as a first-class language.
- Test-first with stdlib `unittest`; headless Krita tests for Krita-dependent code; check real image results by eye.
- Ask before downloading models or installing anything.
