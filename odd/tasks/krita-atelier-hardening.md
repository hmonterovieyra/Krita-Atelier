# Krita Atelier: professional hardening

Objective: bring the plugin to a professional, installable and supportable state (packaging, settings, server lifecycle, code hygiene, documentation) without changing the creative behaviour the user already validated.
Branch: feat/panel-tabs (continues from 731cf54). Delivery: single PR, decided by the user. Test runner: stdlib unittest; Krita IT with ATELIER_KRITA_IT=1.

## Specs

- S1. "analiza como esta el plugin ahora y corrige de acuerdo a buenas practicas y profesionalimo y haz los cambios que creas pertinene como para uso profesional". The package declares one version (0.3.0), ships a `pyproject.toml` with project metadata, a `CHANGELOG.md` in Keep a Changelog form, a CI workflow that runs the unit suite on push and pull request for Python 3.10 and 3.12, and a `.gitignore` that covers `.atl/` and build output.
- S2. The local ComfyUI server the plugin starts is tracked: it is never spawned twice, a dead child fails the wait immediately instead of after the full timeout, the process the plugin started is terminated when Krita quits, "Start server" is offered only when the plugin can actually start it (loopback URL and a managed install present), and a malformed port is reported as "cannot start" instead of raising. Each of those has a test.
- S3. Generation settings are user-configurable and persisted in `~/.config/krita-atelier/settings.json`: checkpoint, steps, CFG, sampler, scheduler, timeout and ComfyUI URL. Out-of-range or malformed values fall back to the documented defaults instead of failing a job; a missing file means the current defaults. The docker exposes them in a **Settings** tab, passes them to every operation, and the time estimate uses the configured steps. The ComfyUI URL actually configures the client (today the parameter only feeds a label).
- S4. The duplicated Krita helpers (`_top_level`, `_solid`, `_mask_image`) live once in `krita_atelier/workbench/nodes.py`, with no behaviour change, and a test pins the shared behaviour. Every i18n key the UI code references statically exists in both languages.
- S5. `README.md` describes version 0.3.0: status, requirements, install and uninstall, the Settings tab, troubleshooting for a missing server or model, architecture and limitations. `scripts/install.sh --uninstall` removes the symlinks and disables the plugin in `kritarc`.
- S6. `python -m krita_atelier doctor` reports, without Krita, the package version, the Python version, the ComfyUI URL and reachability, the managed install paths, the Ollama model status and the settings file location, so a support request starts from facts.

## Tasks

| ID | Spec | Task | Route | Status | Commit |
|----|------|------|-------|--------|--------|
| T1 | S1 | Version 0.3.0, `pyproject.toml`, `CHANGELOG.md`, CI workflow, `.gitignore` | inline | pending | |
| T2 | S4 | Move `_top_level`/`_solid`/`_mask_image` to `workbench.nodes`; static i18n key test | inline | pending | |
| T3 | S2 | Server lifecycle: tracked process, single spawn, child liveness, stop on quit, startable predicate, port guard | inline | pending | |
| T4 | S3 | `krita_atelier/config.py` settings file, Settings tab, settings passed to every operation, engine URL honoured | inline | pending | |
| T5 | S5 | README for 0.3.0 and `install.sh --uninstall` | inline | pending | |
| T6 | S6 | `python -m krita_atelier doctor` | inline | pending | |

## Log

- L1 (2026-11-14) User: "analiza como esta el plugin ahora y corrige de acuerdo a buenas practicas y profesionalimo y haz los cambios que creas pertinene como para uso profesional".
- L2 (2026-11-14) Baseline audit on `feat/panel-tabs` (clean except untracked `.atl/`): unit suite 421 OK (140 skipped), i18n parity 207/207. Missing: `pyproject.toml`, CI, CHANGELOG, LICENSE; `__version__` still 0.1.0; `.gitignore` lacks `.atl/`; `_top_level`/`_solid`/`_mask_image` duplicated between `selective_color` and `finishing`; the started ComfyUI process is not tracked or stopped; checkpoint/steps/CFG are hardcoded in `OperationSettings` with no UI; `AtelierPanel(server_url=...)` only feeds the status label, the client always uses `DEFAULT_URL`; README still says "Phase 1 (MVP) in progress"; `scripts/install.sh` has no uninstall.
