# Stage 2: Move the camera and the quality judge

Objective: move the camera of a finished photo (depth reprojection, FLUX.2 Klein fills what was hidden) and a local quality judge that picks the best variant. Branch `feat/stage2-camera-quality` (from `feat/stage1-studios`). Delivery: ask-on-risk. Runners: `python3 -m unittest discover -s tests -t .`; Krita ITs with `ATELIER_KRITA_IT=1`; the ComfyUI node's tests with ComfyUI's venv Python (torch).

## Specs

- S1 Move the camera. User: "Mover cámara y calidad" (choosing idea 1: "Mover la cámara: con la profundidad, gira o desplaza un poco el punto de vista de una foto ya sacada. Klein rellena lo que antes no se veía"). Local only. Scope: small and medium moves (orbit about ±20°, tilt, dolly in or out, sideways and up or down), the photo's DA3 depth reprojects its pixels in a ComfyUI node of the plugin, FLUX.2 Klein fills only the uncovered areas, the result is an editable group over the untouched photo. Acceptance: a move with no change returns the photo itself; near things shift more than far ones (parallax); the uncovered area is filled by Klein and the seen area keeps the photo's pixels; missing node or depth model says so; the photo never changes.
- S2 Quality judge. User: "Mover cámara y calidad" (idea 8: "genera 3–4 variantes; un modelo de visión mejor elige la que mantiene la identidad y no tiene artefactos ... y descarta el resto"). Local, no API (S3): objective scores per variant: identity (face embedding similarity with the original), seam (difference across the edge of the edited region), drift (change outside the region); the best variant is shown first and each variant layer says its score. Assumption: it applies first to the variants of Wardrobe, Hair and Expression and to the relight engines.
- S3 User: "por ahora dejemos el uso de API en espera mientras estudio cual es el más recomendado". No paid API code in this stage; the judge's interface leaves room for one later.
- S4 README, CHANGELOG, CREDITS and the UI strings in English and Spanish ("usted") for every new control.

## Tasks

| ID | Specs | Route | Status | Commit |
| --- | --- | --- | --- | --- |
| T1 | S1 | inline | done: reprojection node `comfyui_nodes/atelier_reproject` (torch); 7 tests with ComfyUI's Python (written before the node; one failed first on pixel rounding, then GREEN) | feat(camera) commit |
| T2 | S1, S4 | inline | done with fake engine: workbench/camera.py, wf.camera_move, operations/camera.py, Photo > Move the camera tab, README, CHANGELOG (test_camera and test_workflows RED then GREEN; Krita camera IT RED then GREEN; UI IT RED then GREEN); real check in T4 | feat(camera) commit |
| T3 | S2, S3, S4 | inline | pending: local quality judge and its use in variants | |
| T4 | S1, S2 | inline | pending: real ComfyUI checks (after the user's own tests, to keep the GPU free) | |

## Log

- L1 (2026-12-04) User: "Mover cámara y calidad". Then: "por ahora dejemos el uso de API en espera mientras estudio cual es el más recomendado".
- L2 (2026-12-04) Research: no multi-angle LoRA for FLUX.2 Klein was found; lovis93/Flux-2-Multi-Angles-LoRA-v2 is for FLUX.2-dev (too big for 6 GB) and fal.ai hosts it as a paid API. So the camera is a 2.5D reprojection with DA3 depth plus a Klein fill: honest for small and medium moves, not for a profile from a front view. The judge is local and objective (InsightFace's ArcFace embedding, already installed with ReActor, plus seam and drift measures) instead of a paid vision model. Real GPU checks wait until the user finishes testing.
- L3 (2026-12-04) T1 and T2 built. The node lifts each pixel with a pinhole camera (horizontal field of view 50°), distance 1 / (0.15 + depth) from DA3's min-max depth, the pivot the median distance of the middle fifth; four quarter-pixel samples per pixel splat with a z-buffer (scatter amin), cracks with at least five seen neighbours are closed, the rest are holes. DA3 runs at 1008 for the camera (twice the default) for sharper depth edges; the reprojection works at up to 2048 px. The operation skips Klein when nothing is uncovered; the seen area is feathered about 6 px into the holes. Checks: node tests 7 OK (ComfyUI venv); unit suite 1163 OK (skipped 351); Krita camera IT 4 OK; UI IT 101 OK. The node is not linked into ComfyUI yet: that needs a ComfyUI restart, kept for after the user's tests.
