# Krita Atelier: the three approved models (LaMa, DA3-Small, BiRefNet HR-matting)

Objective: put the roadmap's S6 downloads to work: LaMa fills what Clean up removes, DA3-Small gives Depth of field a real depth, BiRefNet HR-matting lets Refine edge follow the photo.
Branch: feat/model-choice. Delivery: ask-on-risk. Test runner: stdlib unittest (`python3 -m unittest discover -s tests -t .`); Krita IT with ATELIER_KRITA_IT=1; real ComfyUI with ATELIER_COMFY_IT=1.

## Specs

- S1. User, 2026-11-28, asked which downloads to approve (DA3-Small, BiRefNet HR-matting, LaMa): "DA3-Small,BiRefNet HR-matting,LaMa". Then: "Sí, sigamos". Every model stays free and local ("recuerda que este proyecto hasta ahora desde el punto de vista del uso, no de la energía gastada, debe ser gratis").
- S2. LaMa (advimman/lama, Apache-2.0; `big-lama.pt`, 205,669,692 bytes, from the comfyui-inpaint-nodes README link) loads through the installed comfyui-inpaint-nodes `INPAINT_LoadInpaintModel`, into `models/inpaint`. Clean up the scene gets a Fill with menu (MAT, LaMa), MAT by default (user, 2026-11-28: "Menú, MAT por defecto (Recommended)"); LaMa chosen but not installed is an error that says where the file goes. (First assumption, LaMa better for thin structures, did not hold: L4.)
- S3. DA3-Small (`depth_anything_3_small.safetensors`, already in `ComfyUI/models/geometry_estimation`, Apache-2.0, ComfyUI core nodes) gives Depth of field a graded blur: more blur the further a pixel's depth is from the subject's. Without the model (or ComfyUI) Depth of field keeps today's behaviour (the inverted subject mask). Assumption: the ControlNet depth guide keeps Depth Anything V2 (the union ControlNet was trained on that kind of map).
- S4. BiRefNet HR-matting (ZhengPeng7/BiRefNet_HR-matting, MIT, `model.safetensors` 444,473,596 bytes) runs through the plugin's own ComfyUI node (like atelier_geocalib), not the ComfyUI-RMBG pack (its requirements add groundingdino, onnxruntime-gpu, diffusers, SAM2). The only package missing from the ComfyUI venv is `timm` (installed with --no-deps after a pip freeze snapshot). Refine edge gets a way to follow the photo: the mask's edge band is replaced by BiRefNet's alpha, inside the grown mask. Assumption: run at 2048 px if it fits the 6 GB GPU, otherwise 1024.
- S5. Every other tab and operation behaves as before; CREDITS.md and the README list the new models with their licences.

## Tasks

| ID | Specs | Route | Status | Commit |
| --- | --- | --- | --- | --- |
| T1 | S2, S5 | inline | done (workflow tests RED then GREEN; Krita ops IT RED then GREEN for the first version, rewritten for the menu and run after the code; UI IT written before the code, run after it) | feat(cleanup): fill with LaMa |
| T2 | S3, S5 | inline | pending | - |
| T3 | S4, S5 | inline | pending | - |

Route: inline for all three (they share workflows.py, panel.py and i18n.py, so no disjoint units for parallel writers). Risk: item 5 (downloads and a package added to the ComfyUI venv) for T1 and T3.

## Log

- L1 (2026-11-28) User: "sigue" after the licence commit, then chose all three downloads and "Sí, sigamos".
- L2 (2026-11-28) Checked before downloading: DA3-Small is already installed and ComfyUI core has nodes_depth_anything_3. comfyui-inpaint-nodes is installed and its README links LaMa (advimman/lama: GitHub API says Apache-2.0). BiRefNet_HR-matting: HF card MIT; its birefnet.py imports torch, torchvision, transformers, kornia, einops, numpy and timm; the venv has all but timm. Today Depth of field does not use depth at all: it blurs the inverted subject mask.
- L3 (2026-11-28) T1: big-lama.pt downloaded into the server's models/inpaint (205,669,692 bytes, sha256 344c77bb...9ea9); ComfyUI listed it without a restart. Built: ComfyClient.inpaint_models (INPAINT_LoadInpaintModel choices, [] when unlisted), ThreadedEngine passthrough, wf.LAMA_MODEL, wf.fill_model(installed), mat_fill(model=...), cleanup.clean fills with fill_model and records it in the recipe. Tests: test_comfy_client and test_workflows RED (5 errors) then GREEN; cleanup Krita IT RED (recipe MAT) then GREEN.
- L4 (2026-11-28) Real comparison through ComfyUI on 512 px crops of prueba_111, truth = the photo before drawing on it, mean absolute error inside the mask: thin cables (4 px, mask grown to ~10 px) sky+building MAT 4.07 / LaMa 6.16, sky+trees MAT 1.44 / LaMa 2.34; pole-sized holes (40 px) sky+building MAT 14.88 / LaMa 13.44, sky+trees MAT 3.07 / LaMa 3.35. Both about 1 s per tile. By eye both remove cables cleanly; LaMa leaves a faint trace in a flat sky and rebuilds a spire slightly better behind a pole. S2's assumption (LaMa is better for thin structures) did not hold: no clear winner. Asked the user how Clean up should choose.
- L5 (2026-11-28) User chose "Menú, MAT por defecto (Recommended)". Done: wf.FILLS ("mat", "lama"), wf.fill_model(choice, installed) (LaMa missing raises "LaMa is not installed: put big-lama.pt in ComfyUI's models/inpaint", unknown choice raises), cleanup.clean(fill="mat") asks the server's list only for LaMa, Clean up's "Fill with" / "Rellenar con" combo sends its choice. Checks: unit suite OK (297 skipped); cleanup Krita ops IT and UI IT OK; the existing MAT assertions still hold (default unchanged). CREDITS, README (optional LaMa) and CHANGELOG updated.
