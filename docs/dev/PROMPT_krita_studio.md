# Build prompt: Krita Atelier (AI creative-director plugin for Krita)

## Vision

Build **Krita Atelier**, a **Krita plugin** (docker panel inside Krita, plus a CLI for scripted use) that acts as an **AI creative director**:

1. The user gives a rough prompt (often in Spanish) and optional reference photos, drawings and face photos.
2. Atelier **analyzes** the prompt and every reference (subjects, faces, pose, composition, palette, lighting, style, medium).
3. Atelier **interviews** the user with short, concrete questions built from that analysis (never a generic form), offering visual menus where possible.
4. It turns the answers into an explicit, reproducible **recipe** and executes it **with Krita's own tools plus local AI**, producing a non-destructive layer stack the user can keep editing by hand.

The value is not one new trick: it is bringing together, in one guided workflow inside Krita, capabilities that today are scattered across many tools, and adding a few things that are rare or missing.

## The creative interview (core feature)

After analysis, Atelier asks only what is relevant, one screen at a time, with sensible defaults preselected:

- **What to take from each reference**: per reference, a checklist of what was detected (face/identity, pose, composition, color palette, lighting, clothing, a specific object, background, artistic style). Example: "From photo 2 use: face ✓, palette ✓, background ✗."
- **Rendering mode**: photorealistic, or a painting/drawing technique.
- **Technique menu**: a visual menu of techniques, each with a short description, reference painters (public-domain masters, e.g. Caravaggio chiaroscuro, Leonardo sfumato, Van Gogh impasto, Seurat pointillism, Turner watercolor, Hokusai ukiyo-e, Sargent alla prima, Rembrandt glazing) and **example thumbnails generated locally** for the user's own subject, so the choice is seen, not imagined.
- **Mix techniques**: choose several with weights (e.g. 70% oil impasto + 30% watercolor), and optionally **per region** (background in watercolor, subject in oil).
- **Color**: full color, black and white, sepia, or **per object** (e.g. everything in B&W except the red cards). Objects are picked from the detected list.
- **Finishing**: sharpen focus on the subject, depth of field / background blur, HDR tone mapping, film grain, lens/vignette, upscale x2/x4.
- **Confirm**: show the enhanced prompt (editable), the recipe summary and an estimate of time on this GPU before running.

## Editing operations

All available from the docker and the CLI, all producing layers:

- Generate from text (+ references).
- **Remove** objects (pick from detected objects or select in Krita).
- **Add** objects, animals or people (see the proven pipeline below).
- **Expand canvas** (outpaint) in any direction, guided by the image and the prompt.
- **Face reference**: keep a person's identity from a face photo.
- Upscale, relight, change time of day, style transfer onto an existing image.

## What should be genuinely distinctive (validate each with the user before building)

1. **Analyze → interview → recipe**: the questions are generated from what was detected in the references and prompt; nothing else in Krita does this.
2. **Recipe as a file**: every result has a JSON recipe (references, chosen elements, techniques and weights, per-object color, seeds, models) that can be reapplied to another image or shared.
3. **Technique layers**: each technique is rendered as its own Krita layer with a mask, so the user blends techniques by painting the mask with a brush, instead of re-generating.
4. **Per-object color and technique** driven by automatic segmentation, editable as masks.
5. **Self-verification loop**: after each step a vision check confirms the request was met ("is there a ferret standing on the table?"); if not, it retries with another strategy and reports why.
6. **Explainable edit stack**: every layer is named after the step that created it and why (e.g. "Ferret / Match lamp color").
7. Exploratory (Phase 3): **stroke-based rendering**: turn a painterly result into real Krita brush strokes, replayable as a painting timelapse and editable stroke by stroke.

Never claim that a feature exists nowhere else; present them as the combination that makes the plugin different.

## Krita is the workbench, not a viewer (core principle)

Every edit is built **with Krita's own tools** through its Python API (`from krita import Krita`); the AI only does what Krita cannot do alone (create new content, refine).

- Each element on its own **layer** or group; never bake into the background.
- **Layer masks / transparency masks** and **selections** define where edits apply.
- **Transform** (scale, rotate, perspective) places inserted objects correctly.
- **Filter masks** (color balance, HSV, levels, curves, blur) match color, exposure and depth.
- **Blend modes**: Multiply for shadows, Overlay/Soft Light for light, Screen for glows; **inherit alpha** to clip effects to one object.
- Reuse the **Krita AI Diffusion** plugin's server and features where they fit; do not modify that plugin.

### Proven "add object" pipeline (already working on this machine)

1. Generate the object alone, lit like the target scene, on a flat green background (SDXL, 832x1216).
2. Key out the background (HSV-based key + largest connected component + despill). A background-removal model would be better; ask before downloading one.
3. In Krita: new group; object layer scaled/placed with feet on the target surface; **color balance** and **HSV** filter masks to match the scene; **rim light** layer with inherit alpha in Overlay; **cast shadow** (silhouette squashed and sheared away from the light) and **contact shadow** layers in Multiply, softened with Krita's **Gaussian blur** filter.
4. Export the composite, run a low-denoise (~0.42) Fooocus inpaint pass on an upscaled crop around the object, and add it back as an **"AI refine" layer with a transparency mask**.
5. Save `.kra` with the full stack plus a PNG.

Reference implementation: `~/.local/share/krita/pykrita/kstudio_add_ferret.py` and `kstudio_add_refine.py`.

## Environment (facts verified on the target machine)

- Zorin OS 18.1 (Ubuntu 24.04 base), Wayland session; Qt in the Krita AppImage only ships the `xcb` platform plugin.
- GPU NVIDIA RTX 3060 Laptop **6 GB VRAM**; RAM 30 GB; disk 700 GB free.
- Krita 5.3.4.1 AppImage: `~/Applications/krita-5.3.4.1-x86_64.AppImage`. Python plugins: `~/.local/share/krita/pykrita/`.
- Headless Krita works with `kritarunner` from the mounted AppImage (`--appimage-mount`) using: `LD_LIBRARY_PATH=$M/usr/lib:$M/usr/lib/x86_64-linux-gnu QT_QPA_PLATFORM=xcb PYTHONHOME=$M/usr PYTHONPATH=~/.local/share/krita/pykrita:$M/usr/lib/krita-python-libs:$M/usr/lib/python3.13 kritarunner -s <module>`. `print` output is swallowed: log to a file. Do not leak these variables into other Python processes.
- Krita filters available by script include `colortoalpha`, `colorbalance`, `hsvadjustment`, `levels`, `gaussian blur`, `lens blur`, `motion blur`, `colortransfer`.
- Krita AI Diffusion 1.53.0; its ComfyUI at `~/.local/share/krita/ai_diffusion/server`, API `http://127.0.0.1:8188`; its venv (`server/venv/bin/python`) has numpy, scipy and PIL (system Python has no numpy).
- Checkpoints: `RealVisXL_V5.0_fp16` (SDXL photoreal), `serenity_v21`. Nodes: comfyui-inpaint-nodes (Fooocus inpaint, MAT), IPAdapter_plus (`ip-adapter_sdxl_vit-h` + `clip-vision_vit-h`), controlnet_aux, GGUF, tooling-nodes; built-in `RemoveBackground` and `SAM3_Detect` exist but have no models installed.
- Not installed: face-identity models, background-removal/segmentation models, a local LLM/vision model (Ollama), `uv`. Ask before installing any of them, with name, size and source.

## Lessons learned (apply them)

1. Text-to-image SDXL 1216x832, 30 steps, `dpmpp_2m` + `karras`, CFG 5: ~40 s.
2. Adding a new object by inpainting a small region fails: the model repaints the surroundings. Use the pipeline above.
3. Pasting pixels outside Krita looked bad (halo, wrong light, floating object). Krita layers, filter masks and shadows fixed it.
4. ComfyUI "success" does not mean the request was met: always verify visually.

## Architecture

Clean/hexagonal, screaming structure (top-level folders are use cases).

- Core use cases: `analyze_references`, `interview`, `build_recipe`, `enhance_prompt`, `generate`, `add_object`, `remove_object`, `expand_canvas`, `apply_techniques`, `apply_selective_color`, `finish` (focus, HDR, grain, upscale), `verify_result`.
- Ports: `ImageEngine` (ComfyUI), `Vision` (captioning, detection, segmentation), `PromptEnhancer` (LLM, rule-based fallback), `KritaWorkbench` (layers, masks, filters, transforms), `RecipeStore`.
- Adapters: ComfyUI HTTP/websocket; Krita API live (inside the plugin) and headless (`kritarunner`); Ollama (optional); a fake engine for tests.
- Plugin UI: a Krita docker (PyQt5) with the interview screens and technique menu; long jobs run off the UI thread with progress and cancel.
- 6 GB VRAM: never keep an LLM/vision model and SDXL in VRAM together; one job at a time.

## Phases

- **Phase 1 (MVP, end to end)**: docker panel; prompt enhancement; generate; add object (proven pipeline); remove; expand canvas; upscale; references via IP-Adapter with weight; results as layers; recipe JSON saved next to the `.kra`.
- **Phase 2**: reference analysis + interview screens; technique menu with locally generated thumbnails; technique mixing; per-object color/B&W; focus/HDR/grain finishing; face reference; self-verification loop.
- **Phase 3**: technique layers blended by mask painting; recipe reuse across images; relight; stroke-based rendering (exploratory).

## Constraints

- Local only unless the user opts in. Never modify or delete the user's existing layers. Do not modify Krita AI Diffusion.
- Ask before downloading any model (name, size, source).
- Code, identifiers and comments in English; UI strings via i18n with Spanish as a first-class language.
- Tests: unit tests for prompt enhancement, recipe building and workflow graphs (JSON snapshots); headless Krita tests via `kritarunner`; integration tests against the real ComfyUI behind a marker.

## How to work

Explore first, propose the folder layout and the Phase 1 task list, then build Phase 1 task by task with tests. Stop and ask before Phase 2 and before any model download.
