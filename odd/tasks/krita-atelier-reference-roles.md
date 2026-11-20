# Krita Atelier: reference roles, regions and alternatives

Objective: let each reference photo say what it lends (look, layout, depth structure, colour palette), act only inside a selection, and be summed up as a mood, without changing what today's references do; then offer FLUX.2 Klein as an alternative engine next to IP-Adapter and ReActor.
Branch: feat/reference-roles (from feat/panel-tabs at 8d0d32f). Delivery: ask-on-risk (chain strategy asked before any PR). Test runner: stdlib unittest (`python3 -m unittest discover -s tests -t .`); Krita IT with ATELIER_KRITA_IT=1.

## Specs

- S1. "me gustaría agregar algo como subir algunas fotos de referencia para que puedan integrarse a la creación al momento de crear" Each reference row in the References tab gets a role: general (today's behaviour), style (IP-Adapter "style transfer"), composition (IP-Adapter "composition"), structure (depth of the photo through the SDXL union ControlNet, Depth Anything V2 Small, already installed) and palette (dominant colours of the photo added to the prompt). Create and Painters and styles both use them.
- S2. Reference by region: a row can be limited to the current selection, captured when the option is ticked; it applies to the IP-Adapter roles (general, style, composition) through `attn_mask`.
- S3. Describe the set: a button in the References tab asks the local model for the look the references share, as short English visual phrases in an editable field; when the field is not empty it is added to the prompt of Create and Painters and styles.
- S4. "hazlo de la manera adeuada para que nada de lo actual se rompa. La idea es agregar nuevas funcionalidades no romper cosas por agregar otras" A row left on general, without region, produces exactly today's payload `(path, weight)`, graph, recipe entry and thumbnail key; the existing tests keep passing unchanged.
- S5. "más que hacer el cambio la idea es dejar las alternativas" New engines are added as alternatives, never replacing IP-Adapter or ReActor. FLUX.2 Klein 4B (Apache 2.0, supported by the installed ComfyUI 0.33.3) is first measured on the 6 GB GPU; its files are downloaded only with the user's permission.

## Tasks

| ID | Specs | Route | Status | Commit |
| --- | --- | --- | --- | --- |
| T1 | S1, S4 | inline | done (RED 9 errors, then GREEN; full suite OK, 205 Krita IT skipped) | feat(references): roles in workflows |
| T2 | S1, S2, S4 | inline | done (pure RED then GREEN; Krita IT ops 15 OK incl. new roles case, mix OK) | feat(references): generate and mix use roles |
| T3 | S1, S2, S3, S4 | inline | done (pure RED then GREEN; Krita UI IT 73 OK, the 72 existing unchanged) | feat(references): role, region and mood in the tab |
| T4 | S5 | inline | blocked: needs download permission | |

T1 workflows (Reference weight type, depth Structure from a reference, text_to_image structures) and pure helpers (reference specs, palette). T2 generate and mix take specs. T3 the References tab (role, region, describe the set) and the panel payload.

## Log

- L1 (2026-11-20) "me gustaría agregar algo como subir algunas fotos de referencia para que puedan integrarse a la creación al momento de crear. Dime que podríamos hacer con esta idea, que se te ocurre"
- L2 (2026-11-20) "y en que pestaña crees tu quedaría mejor incluir esto y que no fuese redundante con lo que ya existe" Answer: extend the References tab; its rows feed Create and Painters and styles.
- L3 (2026-11-20) "hazlo de la manera adeuada para que nada de lo actual se rompa. La idea es agregar nuevas funcionalidades no romper cosas por agregar otras"
- L4 (2026-11-20) "el reactor al igual que IP adapter, son nodos bastante antiguos. Igual estudia en detalle lo que la comunidad ha realizado con nuevos nodos o nuevas técnicas para mejorar la funcionalidad actual" Research: IP-Adapter Plus is maintenance-only since April 2025; multi-reference editing models (FLUX.2 Klein 4B, Qwen-Image-Edit 2511) now cover references and face swap. Klein 4B Q4 GGUF is about 2.6 GB and plausible on 6 GB (unmeasured); Qwen Edit needs about 8 GB.
- L5 (2026-11-20) "más que hacer el cambio la idea es dejar las alternativas"
- L6 (2026-11-20) "más que hacer el ambio la idea es dejar las alternativas" (repeated; S5 unchanged).
- Verification (2026-11-20): full suite with ATELIER_KRITA_IT=1: 658 OK, 16 skipped (real ComfyUI). Differential check against 8d0d32f (scratch copy, outside the worktree): Krita modules operations_fake and mix give identical output except the order of recipe files written in the same second (file names are second-resolution timestamps), not a regression.
- Independent verifier (2026-11-20): S1–S5 PASS, no blockers; graphs byte-identical to 8d0d32f without roles. Advisories fixed: a region is recorded only for IP-Adapter roles, and a zero-strength structure photo is no longer uploaded. Left as is: the region mask is captured when ticked (documented in the tooltip).
- T4 files proposed (not downloaded): unsloth/FLUX.2-klein-4B-GGUF flux-2-klein-4b-Q4_K_M.gguf 2.6 GB; Comfy-Org/Flux-2-Klein-4B qwen_3_4b_fp4_flux2.safetensors 3.85 GB and flux2-vae.safetensors 0.34 GB (Apache 2.0, not gated). 641 GB free.
- Evidence: Depth Anything V2 Small weights are installed (`depth_anything_v2_vits.pth`), DWPose weights are not (they would download on first use), so structure uses depth. IPAdapterAdvanced offers the "style transfer" and "composition" weight types.
