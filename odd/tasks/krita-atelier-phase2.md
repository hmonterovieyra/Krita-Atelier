# Krita Atelier — Phase 2 (creative director)

Objective: turn the Phase 1 MVP into the guided creative director: analyze the prompt and every reference, interview the user with concrete questions, and run the answers as a reproducible recipe (translation + LLM enhancement, technique menu with local thumbnails, technique mixing, per-object color, finishing, face identity, self-verification), still delivering only new named Krita layers.
Branch: `feat/phase2-interview` (to create from `feat/phase1-mvp`). Delivery: ask-on-risk. Test runner: stdlib `unittest` (`python3 -m unittest discover -s tests -t .`); Krita code headless with `kritarunner`; real ComfyUI/Ollama behind `ATELIER_COMFY_IT=1` / `ATELIER_OLLAMA_IT=1`.
Full product prompt: `PROMPT_krita_studio.md`. Phase 1: `odd/tasks/krita-atelier-phase1.md`. Handoff: `HANDOFF_OPENCODE.md`.

## Specs

- S1 Local LLM translation and enhancement: a prompt in any language (usually Spanish) becomes an English positive + negative prompt written by a local LLM, both shown and editable, with the rule-based enhancer as the fallback when the LLM is down. Prompt: "The user gives a rough prompt (often in Spanish)". User (Phase 1 S2): "un prompt puesto por el usuario pero mejorado notablemente".
- S2 Reference analysis: every reference image (photo, drawing, face photo) is analyzed for subjects, faces, pose, composition, palette, lighting, style and medium, and the result is exposed to the interview. Prompt: "Atelier **analyzes** the prompt and every reference (subjects, faces, pose, composition, palette, lighting, style, medium)."
- S3 Creative interview: short concrete questions built from that analysis (never a generic form), one screen at a time, with sensible defaults preselected, including a per-reference checklist of what to take. Prompt: "After analysis, Atelier asks only what is relevant, one screen at a time, with sensible defaults preselected"; "**What to take from each reference**: per reference, a checklist of what was detected (face/identity, pose, composition, color palette, lighting, clothing, a specific object, background, artistic style). Example: "From photo 2 use: face ✓, palette ✓, background ✗.""
- S4 Recipe as the execution plan: analysis, answers, techniques and weights, per-object color, finishing, seeds and models are saved as one JSON recipe (`<doc>.atelier/`), versioned, readable back and reapplied to another image. Prompt: "It turns the answers into an explicit, reproducible **recipe**"; "**Recipe as a file**: every result has a JSON recipe (references, chosen elements, techniques and weights, per-object color, seeds, models) that can be reapplied to another image or shared."
- S5 Technique menu with locally generated thumbnails: each technique shows a short description, its reference painters and an example rendered from the user's own subject, so the choice is seen. Prompt: "a visual menu of techniques, each with a short description, reference painters ... and **example thumbnails generated locally** for the user's own subject, so the choice is seen, not imagined."
- S6 Technique mixing: several techniques with weights, optionally per region (subject vs background). Prompt: "**Mix techniques**: choose several with weights (e.g. 70% oil impasto + 30% watercolor), and optionally **per region** (background in watercolor, subject in oil)."
- S7 Per-object color: full color, black and white, sepia, or per object chosen from the detected objects, applied with Krita masks. Prompt: "**Color**: full color, black and white, sepia, or **per object** (e.g. everything in B&W except the red cards). Objects are picked from the detected list."
- S8 Finishing: focus on the subject, depth of field / background blur, HDR tone mapping, film grain, lens/vignette, upscale x2/x4, each as its own layer or filter mask. Prompt: "**Finishing**: sharpen focus on the subject, depth of field / background blur, HDR tone mapping, film grain, lens/vignette, upscale x2/x4."
- S9 Face reference: keep a person's identity from a face photo inside 6 GB VRAM. Prompt: "**Face reference**: keep a person's identity from a face photo"; "GPU NVIDIA RTX 3060 Laptop **6 GB VRAM**".
- S10 Self-verification loop: after each step a vision check confirms the request was met; if not, retry with another strategy and report why. Prompt: "**Self-verification loop**: after each step a vision check confirms the request was met ("is there a ferret standing on the table?"); if not, it retries with another strategy and reports why."
- S11 Confirm screen: the enhanced prompt (editable), the recipe summary and an estimate of time on this GPU before running. Prompt: "**Confirm**: show the enhanced prompt (editable), the recipe summary and an estimate of time on this GPU before running."
- S12 VRAM wall: never keep an LLM/vision model and SDXL in VRAM together; one job at a time. Prompt: "6 GB VRAM: never keep an LLM/vision model and SDXL in VRAM together; one job at a time."
- S13 Non-destructive and explainable: every new element is its own named layer or group with masks and filter masks; user layers are never modified; layer names say what created them and why. Prompt: "Each element on its own **layer** or group; never bake into the background."; "**Explainable edit stack**: every layer is named after the step that created it and why".
- S14 Local only, consent before installs: nothing leaves the machine; any model download or software install is approved first with name, size and source. User: "Pregunta antes de descargar modelos o instalar paquetes." Prompt: "Local only unless the user opts in."; "Ask before downloading any model (name, size, source)."
- S15 A mark per operation: remove, replace, modify and add-object each get their own "Mark with brush" and "Clear mark", on their own layer with their own colour (remove red "Atelier mark: remove", replace blue "Atelier mark: replace", modify green "Atelier mark: modify", add-object yellow "Atelier mark: add", which sets where and how big the object is instead of the selection). Each operation uses only its own mark, with the active selection as fallback; two marks of different operations coexist and never interfere; no mark reaches the engine image; after a successful job only that operation's mark is discarded, and on failure it is kept so the user can retry. User: "cada modificador, borrar, agregar, modificar, etc, debiera tener su 'marcar con pincel' y 'borrar marca'".

Assumptions (not user requirements): thumbnails are cached outside the document in `~/.cache/krita-atelier/thumbnails/` keyed by a hash of subject + technique + seed; the self-verification retries at most once per operation; the LLM runs with `keep_alive: 0` and is unloaded before any ComfyUI job; the rule-based enhancer keeps working with no Ollama installed.

## Pending decisions (need the user before implementation)

Model/software choices; the sizes and sources below were verified on 2026-11-08 and nothing is downloaded until the user approves.

| # | Purpose | Proposal | Size | Source | Extra software |
|---|---------|----------|------|--------|----------------|
| D1 | Translation, prompt enhancement, reference analysis, verification (one multimodal model) | `qwen3-vl:4b` (Q4, 256K context, text + image, Apache 2.0) | 3.3 GB | `ollama.com/library/qwen3-vl` | Ollama ≥ 0.12.7 (official installer) |
| D2 | Higher-quality LLM/vision option (does not fit 6 GB comfortably) | `qwen3-vl:8b` | 6.2 GB | same | same |
| D3 | Open-vocabulary segmentation: detected object list, per-object masks, per-region technique masks, "is the object there" checks | `sam3.1_multiplex_fp16.safetensors` (SAM 3.1, 0.9B) | 1.75 GB | `huggingface.co/Comfy-Org/sam3.1` → `models/checkpoints/` | none (ComfyUI core `SAM3_Detect`) |
| D4 | Face identity, best quality | `ip-adapter-faceid-plusv2_sdxl.bin` + `ip-adapter-faceid-plusv2_sdxl_lora.safetensors` + InsightFace `buffalo_l` | 1.49 GB + 372 MB + ~280 MB | `huggingface.co/h94/IP-Adapter-FaceID`, `github.com/deepinsight/insightface` releases | `insightface` + `onnxruntime` into the ComfyUI venv |
| D5 | Face identity, no new Python packages | `ip-adapter-plus-face_sdxl_vit-h.safetensors` (CLIP-ViT-H face crop) | 847 MB | `huggingface.co/h94/IP-Adapter` | none (CLIP-ViT-H already installed) |
| D6 | Optional: cleaner object cutout for add-object (replaces the HSV key) | BiRefNet repack for ComfyUI's `RemoveBackground` | ~1 GB (verify) | Comfy-Org on Hugging Face | none |

Recommendation: approve D1 + D3 first (5.05 GB total, no Python packages); D3 unlocks S7 and per-region S6 without a second model. Choose D5 first and D4 only if identity is not good enough; D6 only if the eyes say the HSV key is the weak point.

## Tasks

| ID | Specs | Unit | Route | Status |
|----|-------|------|-------|--------|
| T1 | S1, S12, S14 | `prompting.llm`: Ollama chat client (stdlib HTTP, timeouts, JSON mode, `keep_alive: 0`, unload), translation + enhancement, rule-based fallback, fake server tests | inline | pending |
| T2 | S2, S14 | `vision.analyze`: one image → validated analysis JSON (subjects, faces, pose, composition, palette, lighting, style, medium, objects with boxes), robust JSON extraction, fake server tests | inline | pending |
| T3 | S3 | `interview` use case (pure): analysis + prompt → ordered questions with defaults; answers → recipe sections; no UI | inline | pending |
| T4 | S4 | Recipe v2: read v1 unchanged, new analysis/interview/techniques/color/finishing/verification blocks, reapply to another document, recipe summary text | inline | pending |
| T5 | S2, S7 | `vision.segment`: SAM3 graph builder + mask parsing + Krita transparency mask/selection; fake engine, real IT behind `ATELIER_COMFY_IT=1` | inline | pending |
| T6 | S7, S13 | Per-object color: full/B&W/sepia/per object from detected objects, as named filter-mask groups; headless Krita tests | inline | pending |
| T7 | S8, S13 | Finishing: focus, depth of field, HDR tone mapping, grain, vignette as layers/filter masks on top of the result; headless Krita tests + real smoke | inline | pending |
| T8 | S5 | Technique thumbnails: render subject + technique at small size, disk cache, progress and cancel; unit tests for cache keys, real render behind the marker | inline | pending |
| T9 | S6, S13 | Technique mixing: weighted layers per technique, per-region masks from T5; headless Krita tests | inline | pending |
| T10 | S9 | Face reference: face crop from the vision boxes + IP-Adapter face workflow (D4 or D5), workflow snapshot tests, real IT | inline | pending |
| T11 | S10, S4 | `verify_result`: vision check of the result against the request, one retry with a different strategy, report in the recipe and the status area; fake-vision tests | inline | pending |
| T12 | S3, S5, S7, S8, S11, S13 | Docker UI: interview screens, thumbnail grid, weights, per-object color, finishing, confirm screen with estimate; i18n en/es; headless UI tests | inline | pending |
| T13 | all | Real-model acceptance run (one document end to end, checked by eye), README, independent verifier over the whole feature | delegated (verifier) | pending |
| T14 | S15 | Per-operation marks: own layer name, colour and buttons per section, own mask with selection fallback, add-mark placement, hidden from every engine image, discarded only on success; coexistence tests | inline | pending |

Route evidence: sequential dependent units on one machine and one GPU; no parallel writer trigger. T13 delegates only the independent verification (risk list items 2/4/6 touched by new threads and new model graphs).

## Log

- L1 (2026-11-08) User: "Lee HANDOFF_OPENCODE.md, PROMPT_krita_studio.md y odd/tasks/krita-atelier-phase1.md. Trabaja con el flujo ODD de Gentle AI. Primero resuelve los pendientes de la fase 1 (seccion Open items) y despues proponme el plan de la fase 2 en odd/tasks/krita-atelier-phase2.md antes de escribir codigo. Pregunta antes de descargar modelos o instalar paquetes."
- L2 (2026-11-08) Facts checked on the machine: no Ollama, no `uv`, no InsightFace and no segmentation model; ComfyUI 0.33.3 has core `SAM3_Detect` and `RemoveBackground` with no models; RTX 3060 Laptop 6 GB, torch 2.13 CUDA in the ComfyUI venv; SDXL checkpoints, IP-Adapter SDXL ViT-H, CLIP-ViT-H, MAT/Fooocus inpaint and an SDXL ControlNet union are installed.
- L3 (2026-11-08) Decision to make before T1 starts: approve D1+D3 (recommended), D4 vs D5 for faces, D6 optional. No download or install happens before that answer.
- L4 (2026-11-08) New requirement while T1-T4 were in progress: "cada modificador, borrar, agregar, modificar, etc, debiera tener su 'marcar con pincel' y 'borrar marca'". Design accepted from the proposal: one mark layer per operation with its own colour, own Mark/Clear buttons in each panel section, add-object mark defines placement and size instead of the selection, each operation uses only its own mark (selection fallback), two marks coexist without interference, only that mark is discarded after a successful job and kept on failure. Recorded as S15/T14. The phase-1 mark mechanism must keep working (paint defines the mask, selection fallback, brush activation).
