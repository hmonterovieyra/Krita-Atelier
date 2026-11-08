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
