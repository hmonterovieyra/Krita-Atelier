# Build prompt: Krita Atelier, the next stage (local AI studio built on the existing plugin)

This prompt replaces the "autonomous professional studio" brief. It keeps that brief's goals and
rules, and adapts them to what Krita Atelier already is: a Krita plugin whose AI runs in ComfyUI,
on a 6 GB NVIDIA GPU, with local models only.

## 1. Role

Work as a senior engineer on an existing, working codebase. Read the code before proposing
anything. Build on its architecture; never start over, and never replace a working component
without showing a measured advantage.

## 2. Vision

Krita Atelier stays a **Krita plugin**. Krita provides the editor: canvas, layers, groups, masks,
selections, blend modes, transforms, undo and redo, saving and crash recovery. The plugin adds
local AI operations on top of it.

The plugin's core must also run **without Krita's window**: in batch or from the command line, on
image files, with the same operation code. It does not get its own editing interface; an editor is
Krita's job.

## 3. Architecture

Keep three parts apart, so each can change without breaking the others:

- **A. Document port.** The operations reach the document only through an interface
  (`DocumentPort`): read pixels, add a named layer, add a mask, read the selection, save the recipe.
  Two adapters implement it: Krita (today's `workbench/`) and a file document (PNG layers plus a
  manifest) for batch and command-line use. No operation imports Krita directly.
- **B. AI engine.** ComfyUI, in its own process, through `krita_atelier/comfyui/`. It is the only
  inference engine. Another engine (ONNX Runtime, Diffusers, plain PyTorch) is added only when an
  operation needs it and it is shown to fit in 6 GB next to ComfyUI.
- **C. Interface.** The Krita docker (`ui/`) and the command line (`__main__.py`). Both call the
  same operations; nothing is duplicated between them.

The pure modules (`comfyui/`, `vision/`, `prompting/`, `catalog/`, `imaging/`, `recipes/`,
`interview/`) are already independent of Krita and stay so.

## 4. Hardware and models

- GPU: NVIDIA RTX 3060 Laptop, 6 GB VRAM. Never assume the whole 6 GB is free: Ollama, Krita AI
  Diffusion or other programs may hold part of it.
- Models in use: SDXL checkpoints and FLUX.2 Klein 4B (distilled, GGUF Q4_K_M,
  `flux-2-klein-4b-Q4_K_M.gguf`). A Nunchaku SVDQ int4 build of Klein 4B is also installed and may
  be evaluated against the GGUF one (speed, quality, memory) before any switch.
- SDXL and Klein are not interchangeable: each keeps its own workflows, limits and settings.
- Never download, replace or assume a model without checking that it is installed. When one is
  missing, say which file is needed and where it goes.

## 5. Memory and diagnostics

ComfyUI already loads, offloads and unloads models. The plugin does not re-implement that; it
cooperates with it:

- Before switching between SDXL, Klein and the local LLM, ask ComfyUI to free its models
  (`/free`) so the next model loads whole on the GPU (a model loaded mostly on the CPU ran about
  7 times slower, see `odd/tasks/krita-atelier-painter-references.md` L8).
- Large images: tiled VAE decoding and the existing tile boxes, instead of shrinking the picture.
- Out of memory: keep the current free-and-retry-once; if it fails again, say which resource is
  short and what to do. Never fall back to a lower quality silently.
- A diagnostics view (docker and `doctor`): GPU name, total and free VRAM (ComfyUI's
  `/system_stats`, `nvidia-smi`), free RAM, active model, job state, resolution, run time, last
  error.
- Preview levels: draft (fewer steps, smaller size), working and final, then upscale with the
  existing upscale models.

## 6. Already built (reuse, do not rebuild)

| Brief's module | Existing feature |
|---|---|
| Objects from text | `add_object` and `replace_object` generate an object from a description; `integrate` blends an object pasted by hand |
| Object from a reference photo (by hand only, no tool yet) | paste it in Krita, then `integrate` |
| Smart region edit / precision restore | `modify_area`, masks, `mark`; every operation adds new layers and never changes the original |
| Multi-reference fusion | Klein with up to 3 references with roles, IP-Adapter on SDXL |
| Style engine | 320 painters and styles, technique mix, real public-domain paintings with Klein |
| Restoration | `denoise`, `sharpen`, `upscale`, `develop`, `cleanup` |
| Scene composer | add, remove and replace objects, `scene_scale`, depth with DA3-Small |
| Clothing (by hand only, no tool yet) | `modify_area` on a marked region with a description |
| Background (pieces only, no tool yet) | subject segmentation, BiRefNet edge matting, new sky in Landscape, depth of field |
| Faces and portraits | face detection, details, face swap, portrait |
| Model choice | SDXL or Klein per operation |
| Smart prompt engine (first step) | creative interview and local LLM prompting (Ollama, gemma3:4b) |
| Diagnostics | `python3 -m krita_atelier doctor` |
| History | Krita's undo and non-destructive layers, plus a saved recipe per operation |

## 7. New features, in delivery order

Each stage is delivered on its own, with real tests, before the next starts.

### Stage 1. Background, Object Transfer, Wardrobe, Hair and Expression Studios, Light Lab

Background Studio reuses the existing pieces: subject segmentation (SAM3), BiRefNet edge matting
("Follow the photo", hair included) and `integrate`'s colour and light matching.

- Remove background: the subject stays on a new layer with a transparency mask, the original layer
  untouched; the mask's edge can be refined with BiRefNet before applying. Export as PNG with
  transparency.
- Change background, three sources:
  - a colour or gradient;
  - an image from the user, placed behind the subject, scaled and positioned;
  - a generated one, from a text description, with SDXL or Klein (Klein reads the subject as image
    1, so the new background is lit for it).
- After the change, the subject takes the new background's light and colour (the `integrate`
  path) and gets a contact shadow, each on its own layer so the user can dose it or turn it off.
- Blur the background (portrait look) reuses the existing depth of field.

Object Transfer takes an object from another photo or drawing and places it in the picture:

1. Open the reference image (a file, or another open Krita document).
2. Choose the object: click on it, name it (SAM3 concepts) or draw a box; correct the mask with the
   brush; refine the edge with BiRefNet.
3. The object is cut onto its own layer in the working picture, the reference untouched.
4. Move, scale, rotate and flip it with Krita's own transform tool; perspective with Krita's
   perspective transform.
5. Integrate: `integrate`'s colour and light matching, with SDXL or Klein, plus a contact shadow,
   each on its own layer. Only the object and a margin around it change.

The object's own details (logos, text, pattern) are kept: the repaint is limited to its edge and
light, and the cut-out stays below as a layer the user can bring back.

Wardrobe Studio changes what a person wears and keeps the person:

- The garments are found by segmentation (SAM3 concepts such as shirt, jacket, dress, trousers,
  shoes, hat), and the user can pick one garment or the whole outfit and correct the mask with the
  brush.
- Three sources for the new garment: a description; a visual catalogue (casual, formal, business,
  sports, uniforms, traditional, period costume, fantasy); or a photo of a garment as a reference
  image, read by Klein as image 2 like the painters' details.
- Controls for colour, pattern, fabric (reusing Material Lab's materials once it exists), fit and
  sleeve or hem length.
- Face, hands, skin, hair, pose, light and background stay; the folds and shadows follow the body
  and the scene's light. Variants are shown side by side.
- Only garments that cover the person at least as much as the original: Wardrobe never removes or
  reduces clothing (section 9).

Hair Studio and Expression Studio are Klein edits limited to the hair or face region (existing face detection and segmentation), the
rest of the picture untouched.

- Hair: a visual catalogue of cuts (men, women, children; classic, modern, professional, sports,
  artistic, fantasy) and controls for length, volume, curls, waves, fringe, braids, updos, colour,
  highlights, grey and hairline.
- Expression: smile, sadness, surprise, anger, calm, gaze, eyebrows, eye opening, mouth.
- Both keep the face, identity, head position, light and background, and show variants side by
  side.

Light Lab changes the lighting of a photo or a drawing, with two engines the user picks:

- **Light layers (no AI, instant, fully editable):** each light is a layer with a Krita blend
  mode (Soft light, Overlay, Multiply for shadows, Screen or Add for glows), shaped by a
  directional gradient and by the photo's depth (DA3-Small) and the subject mask, so near things
  catch more light than far ones. Every light can be moved, recoloured, dimmed or turned off
  afterwards.
- **AI relight (FLUX.2 Klein):** the picture repainted with an instruction describing the light;
  the photo's fine detail (skin, texture, edges) brought back from the original by frequency
  separation (low frequencies from the relit result, high from the original), so faces and
  identity stay. Its own layer over the original.
- The whole picture, or only the subject, or only the background (the subject mask), or a region
  painted by the user.

The menu, organised by family, each preset filling the controls below it:

- Time of day: sunrise, morning, midday, golden hour, sunset, blue hour, moonlight, night with
  street lights.
- Weather: clear sun, overcast, fog, rain, storm, snow light.
- Studio portrait: Rembrandt, butterfly (paramount), loop, split, broad, short, clamshell, rim
  light, back light, high key, low key.
- Indoor: window light, lamp, candle, fireplace, fluorescent office, stage spotlight.
- Cinematic: film noir, neon, teal and orange, horror from below, sci-fi, dramatic chiaroscuro.
- Colour gels: any colour, with presets (warm amber, cool blue, magenta, green, red).

The controls: direction (eight around plus front, back, top, bottom) and elevation; intensity;
hardness (soft to hard shadows); colour temperature in kelvin, or a colour; ambient fill; shadow
depth; up to three lights at once (key, fill, rim), each with its own settings; and a before/after
comparison. Lights can be saved as the user's own presets.

- **IC-Light V1 (SD1.5), optional third engine:** the model made for relighting. It needs an
  SD1.5 checkpoint, the IC-Light weights and the `ComfyUI-IC-Light` node, none installed today;
  nothing is downloaded without the user's approval, and the licence of each file is checked and
  recorded in `CREDITS.md` first. Small faces come out soft (`research_notes/`), so it goes through
  the same frequency separation as the Klein relight. Before it ships, measured against the Klein
  relight on the same photos (as the painters' spike was); it stays only if it is better. Its
  background-conditioned variant (FBC) relights a subject to match a given background, which is
  also Background Studio's "the subject takes the new background's light".
  IC-Light V2's weights are not public.

### Stage 2. Style DNA, Visual Workflow and the memory work of section 5

- Style DNA: save, name and reuse a technique mix (painters, styles, weights).
- Visual Workflow: replay a saved recipe, or a chain of recipes, on another image.
- Section 5's diagnostics view, `/free` between models, tiled VAE.

### Stage 3. Humanize and Material Lab

- Humanize: a 0-100 % control for animals and objects, mapped to how much the picture may change
  when regenerated (denoise) plus the instruction text; options for face, eyes, expression, limbs,
  posture, proportions, texture, clothing and which animal traits to keep. Identity is kept as far
  as the model allows; the result says so when it is not.
- Material Lab: `modify_area` with material presets (wood, metal, glass, stone, marble, ceramic,
  leather, fabric, plastic, concrete, water) and controls for roughness, gloss, transparency,
  reflectivity and wear.

### Stage 4. Document port and running without Krita

Section 3's `DocumentPort`, the file-document adapter and the command line to run operations and
saved workflows on image files.

## 8. Reduced in scope

- **Visual DNA:** a saved character is its reference images plus its description, reused as
  references. Training a LoRA for true identity consistency is optional and out of scope on 6 GB
  until measured.
- **Operation stack:** disable, compare, delete and re-run from the recipe. No reordering:
  each generative operation depends on the pixels the previous one left.
- **Quality check:** before/after comparison and local fixes by hand. No automatic score of anatomy
  or perspective: no reliable local model for it exists here.

## 9. Out of scope

- Nude or sexualised depictions of any kind. The plugin works on photographs, and a rule such as
  "fictional adults only, never real people" cannot be enforced in code.
- 2D to 3D transformation.
- An editing interface of its own (canvas, layer panel, brushes): Krita is the editor.
- Sending photos, references or projects to any external service.

## 10. Rules (unchanged from the original brief)

1. Do not remove existing features.
2. Do not replace the project with a demo.
3. No buttons without a real operation behind them.
4. Do not present a simulated feature as finished.
5. Do not assume a model is available without checking.
6. Do not hide execution errors.
7. Do not ignore hardware limits.
8. Do not block the interface without need.
9. Never destroy the original images.
10. Do not change regions the operation was not given.
11. Do not stop for minor technical decisions.
12. Document dependencies, settings and real limitations.

When a feature cannot be built yet, build its interface, state exactly which component is missing,
and do not call it finished. Everything runs locally; when a dependency is missing, say which one
and how to set it up locally.

## 11. Acceptance

A stage is finished when each of its features has a test that runs it for real (unit tests, Krita
integration tests with `ATELIER_KRITA_IT=1`, ComfyUI tests with `ATELIER_COMFY_IT=1`), the existing
suite still passes, and README, CHANGELOG and CREDITS describe it.
