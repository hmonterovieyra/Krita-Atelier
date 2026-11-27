# Masks and graph structure: ComfyUI segmentation, matting, mask refinement, inpainting and VRAM for Krita Atelier (late 2026, 6 GB RTX 3060 laptop, Linux)

Compared against the current stack: SAM 3.1 multiplex fp16 via built-in `SAM3_Detect` (text + `PrimitiveBoundingBox` boxes, `individual_masks`), feather/hardness/shift done in Python/Krita, colour-based sky refine, Fooocus inpaint + ControlNet Union ProMax (SDXL), MAT, FLUX.2 Klein 4B Q4 GGUF, graphs built in Python, models loaded per job.

Research budget note: about 15 tool calls. Statements marked "(assumption)" come from prior knowledge and were NOT verified in this session.

## 1. Segmentation and matting models and their ComfyUI nodes

### Takeaway
Keep built-in `SAM3_Detect` as the selector: it already accepts positive/negative point JSON, so "touch to select/subtract" needs no new pack, only filling `positive_coords`/`negative_coords` from Krita clicks. For hair-accurate edges, add a second matting stage (BiRefNet HR-matting, MIT) or a trimap refine (ViTMatte, but weights are non-commercial), rather than replacing SAM. ComfyUI-RMBG (1038lab, v3.3.1, 2026-11-16, GPL-3.0) is the most complete, actively maintained single pack hosting all candidates.

### Cited Findings
**Built-in SAM3_Detect (what the plugin already uses)**
- Inputs: `model`, `image` (batched frames), optional `conditioning` (from CLIPTextEncode, for text), `bboxes` (BOUNDING_BOX: one, list, or per-frame lists; without text it segments inside each box), `positive_coords` / `negative_coords` (STRING JSON pixel points, e.g. `[{"x": 100, "y": 200}]`), `threshold` (0–1, default 0.5, filters text detections), `refine_iterations` (0–5, default 2; 0 = raw detector masks), `individual_masks` (default False). Outputs `masks` and `bboxes` (x, y, width, height, score). Prompt types can be combined (text + boxes restricts text detections to those areas); points are scaled to the model's internal resolution automatically — [ComfyUI docs SAM3_Detect](https://docs.comfy.org/built-in-nodes/SAM3_Detect)
- The docs page does not document VRAM or the video tracking/loader nodes — [ComfyUI docs SAM3_Detect](https://docs.comfy.org/built-in-nodes/SAM3_Detect)
- `sam3.1_multiplex_fp16` file is ~1.63 GiB and is a bundled checkpoint placed in `models/checkpoints/` — [Comfy hub listing](https://comfy.org/hub/models/local/sam3-1-multiplex-fp16/); [Comfy-Org/sam3.1 HF](https://huggingface.co/Comfy-Org/sam3.1/blob/main/README.md)
- Runtime VRAM ~4 GB fp16 vs ~8 GB fp32 is claimed by a secondary source without a benchmark — [Medium SAM 3.1](https://medium.com/@priyadarshinichavan/sam-3-1-is-here-and-it-changes-everything-about-real-time-object-tracking-7336ad0bd748)
- Community INT8 (~0.84 GB) and INT4 ConvRot quantizations of SAM 3.1 multiplex exist — [ussoewwin/SAM3.1-ConvRot-INT8](https://huggingface.co/ussoewwin/SAM3.1-ConvRot-INT8); [Sparknight/sam3.1-int8-int4-convrot](https://huggingface.co/Sparknight/sam3.1-int8-int4-convrot)
- SAM 3.x ships under Meta's own SAM License with gated checkpoints, not a standard OSS license (secondary source; license text not read) — [invideo comparison](https://invideo.io/blog/ai-background-removal-models/)

**Point-prompt / interactive selection packs**
- PozzettiAndrea/ComfyUI-SAM3: nodes SAM3 Point Collector (left-click positive, Shift/right-click negative, normalizes to image size), SAM3 Create Point, SAM3 Combine Points (up to 10 points), SAM3 Point Segmentation; listed v0.1.21, updated May 2026 — [search summary of Comfy Cloud/comfy.icu listings](https://comfy.icu/node/SAM3PointCollector); [comfy.icu SAM3CombinePoints](https://comfy.icu/node/SAM3CombinePoints)
- Its README names a `SAM3PointsEditor` adapted from kijai's KJNodes (Apache 2.0 portion), no releases, and warns install uses the experimental `comfy-env` package and the pixi package manager — [GitHub PozzettiAndrea/ComfyUI-SAM3](https://github.com/PozzettiAndrea/ComfyUI-SAM3)
- yolain/ComfyUI-Easy-Sam3: image and video point mode with positive/negative clicks, compatible with KJNodes Points Editor output — [GitHub yolain/ComfyUI-Easy-Sam3](https://github.com/yolain/ComfyUI-Easy-Sam3)
- KJNodes: GPL-3.0, 1,401 commits, latest dated changelog entry March 19 2026 (Set/Get rewrite); docs live in node tooltips (the README does not list mask nodes) — [GitHub kijai/ComfyUI-KJNodes](https://github.com/kijai/ComfyUI-KJNodes)

**ComfyUI-RMBG (1038lab) — one pack with most candidates**
- Version v3.3.1 dated 2026/11/16 (v3.3.0 2026/10/20, v3.2.0 2026/09/30, v3.0.0 2026/01/01) — actively maintained — [GitHub 1038lab/ComfyUI-RMBG](https://github.com/1038lab/ComfyUI-RMBG)
- Nodes: RMBG, Segment (SAM + GroundingDINO text), SAM2Segment, SAM3 Multiplex (merged or separate masks, confidence threshold, segment picking), VRMBG (video matting), FeyNoBg (fine matting for hair/semi-transparent), Finegrain Box Segmenter (1024 px box-promptable matting fed by Florence-2/YOLO boxes), YOLO Segmentation (YOLO26-seg, YOLO11-seg), Florence-2, Clothes/Fashion/Face Segment, Mask Enhancer/Combiner/Extractor, ObjectRemover, CropObject, ImageMaskResize — [GitHub 1038lab/ComfyUI-RMBG](https://github.com/1038lab/ComfyUI-RMBG)
- Models: RMBG-2.0, VRMBG-3.0, FeyNoBg, INSPYRENET, BEN, BEN2; BiRefNet general, 512, portrait, matting, HR (up to 2560×2560), HR-matting, lite, lite-2K, lite-matting, dynamic, toonOut; Lucida (MIT BiRefNet fine-tune for transparent objects/text/illustrations); SDMatte (+plus); SAM vit_h/l/b; SAM2 Tiny/Small/Base+/Large; SAM3 and sam3.1_multiplex_fp16; GroundingDINO SwinT/SwinB; Big-LaMa — [GitHub 1038lab/ComfyUI-RMBG](https://github.com/1038lab/ComfyUI-RMBG)
- Memory controls: processing resolution 256–2048 (default 1024), `unload_model` toggle on all nodes, native fp16 for RMBG-2.0 and BiRefNet; mask blur 0–64, mask offset −20..20, "Refine Foreground" colour estimation; no GB figures given; repo is GPL-3.0 — [GitHub 1038lab/ComfyUI-RMBG](https://github.com/1038lab/ComfyUI-RMBG)

**Matting models and licenses**
- BiRefNet variants are trimap-free, up to 2048×2048 weights; variants general/portrait/matting/dis5k — [matting landscape post (2026-04-13)](https://ice-ice-bear.github.io/posts/2026-04-13-matting-libraries/)
- BiRefNet_HR-matting / Lucida weights listed as MIT, usable commercially — [MatteDesk](https://github.com/fishfinger44/MatteDesk)
- ViTMatte needs a trimap; described as "significantly more accurate on hair, fur, and translucent edges"; recommended pipeline BiRefNet → erode/dilate to trimap → ViTMatte; add FBA-style foreground estimation to fix colour fringes — [matting landscape post](https://ice-ice-bear.github.io/posts/2026-04-13-matting-libraries/)
- ViTMatte weights flagged as optional, non-commercial in MatteDesk; MatAnyone2 under NTU S-Lab 1.0 (research) license — [MatteDesk](https://github.com/fishfinger44/MatteDesk)
- A ViTMatte node notes that 4K input needs ~25 GB VRAM for a single attention matrix, so a resolution cap is required; suggested trimap dilation 32+ for tight masks around hair — [search summary citing comfy.icu TS_Matting_ViTMatte](https://comfy.icu/node/TS_Matting_ViTMatte)
- MatAnyone (CVPR 2025) is video matting with memory propagation (not needed for stills) — [matting landscape post](https://ice-ice-bear.github.io/posts/2026-04-13-matting-libraries/)
- pymatting (MIT, CPU, closed-form/KNN/large-kernel + fast multi-level foreground estimation) — [matting landscape post](https://ice-ice-bear.github.io/posts/2026-04-13-matting-libraries/)
- RMBG-2.0: CC BY-NC 4.0, commercial use requires a BRIA agreement — [HF briaai/RMBG-2.0](https://huggingface.co/briaai/RMBG-2.0); [GitHub Bria-AI/RMBG-2.0](https://github.com/Bria-AI/RMBG-2.0)
- BEN2 Base reported MIT (secondary sources, primary license file not checked) — [Erlenfall issue #72](https://github.com/Gamperle/Erlenfall/issues/72); [invideo comparison](https://invideo.io/blog/ai-background-removal-models/)
- Code2Collapse/ComfyUI-CustomNodePacks offers "SAM + ViTMatte" image node and "SeC + MatAnyone2"; self-described experimental — [GitHub Code2Collapse](https://github.com/Code2Collapse/ComfyUI-CustomNodePacks/)

### Inferences
- Lowest-cost upgrade for "touch to select/subtract": map Krita clicks to `positive_coords`/`negative_coords` JSON on the existing `SAM3_Detect` node; no custom pack, no new model download. Custom point-editor widgets (KJNodes/SAM3PointsEditor) are only useful inside the ComfyUI web UI, not when Krita builds the graph.
- Hair-grade edges: chain SAM3 mask → (optional) bbox crop → BiRefNet HR-matting or BiRefNet-matting limited to the SAM region (multiply/intersect) → keep plugin's feather/shift. All fit 6 GB if run sequentially at 1024 processing resolution (assumption; no GB figure published).
- For a commercial-safe default, prefer BiRefNet/Lucida (MIT) over RMBG-2.0 (NC) and ViTMatte (NC weights); the ComfyUI-RMBG node code itself is GPL-3.0, which matters only if the plugin redistributes it (the plugin sends graphs over HTTP, so likely no linking issue — assumption).
- Grounding DINO + SAM and Florence-2 + SAM are superseded by SAM 3's native text prompts for this use; keep them only as fallbacks.

### Gaps
- No measured VRAM/latency on a 6 GB card for SAM 3.1, BiRefNet HR, BEN2, InSPyReNet, SDMatte; none published in the sources read.
- SAM 3.1 license text and SAM 2.1 (Apache-2.0, assumption) license not verified.
- Sapiens, InSPyReNet maintenance status and FeyNoBg/Finegrain licenses not researched.
- Whether ComfyUI-SAM3 (Pozzetti) supports SAM 3.1 multiplex not stated on its README.

## 2. Mask refinement nodes (coarse mask → soft matte)

### Takeaway
The plugin's Python feather/hardness/shift already covers grow/blur. What it lacks is edge-aware refinement guided by the RGB image; LayerStyle `MaskEdgeUltraDetail V2/V3` (VITMatte / PyMatting / GuidedFilter) is the established node for that, and MIT-licensed.

### Cited Findings
- ComfyUI_LayerStyle (chflame163) is MIT; "Ultra" nodes upgraded to V2 with a VITMatte edge method for semi-transparent areas; MaskEdgeUltraDetailV2 black/white point sliders; VitMatte on CUDA ~5× faster; MaskEdgeUltraDetailV3 takes a trimap mask; original MaskEdgeUltraDetail "process[es] rough masks to ultra fine edges" — [GitHub chflame163/ComfyUI_LayerStyle](https://github.com/chflame163/ComfyUI_LayerStyle)
- BiRefNetUltra, SegmentAnythingUltra, SAM2Ultra moved to ComfyUI_LayerStyle_Advance; MaskEdgeUltraDetail stays in the main repo — [GitHub chflame163/ComfyUI_LayerStyle](https://github.com/chflame163/ComfyUI_LayerStyle)
- Impact Pack offers `Gaussian Blur Mask` for feathering and `MASK to SEGS` — [GitHub ltdrdata/ComfyUI-Impact-Pack](https://github.com/ltdrdata/ComfyUI-Impact-Pack)
- ComfyUI-RMBG exposes Mask Enhancer/Combiner/Extractor and "Refine Foreground" — [GitHub 1038lab/ComfyUI-RMBG](https://github.com/1038lab/ComfyUI-RMBG)

### Inferences
- A guided filter (OpenCV `ximgproc.guidedFilter` or pymatting closed-form) can be done in the plugin's Python side without a node, keeping the graph lean; this would be the most "plugin-native" upgrade (assumption: opencv-contrib availability inside Krita's Python).
- KJNodes `GrowMaskWithBlur` (assumption — not confirmed in README) duplicates what the plugin already does in Python; no gain from moving it to ComfyUI unless masks must be refined before sampling inside one graph.

### Gaps
- LayerStyle MaskEdgeUltraDetail V2 parameters (detail_erode/dilate, max_megapixels, device) were in the truncated part of the README; not verified.
- comfyui_essentials mask ops status (repo was reported unmaintained in 2025 — assumption, not checked).

## 3. Inpainting graph structures (seams/halos)

### Takeaway
Wrap every masked edit in `Inpaint Crop` → sampler → `Inpaint Stitch` (lquesada, maintained, 2026-05-25), and use a blurred mask + built-in `DifferentialDiffusion` + `InpaintModelConditioning` instead of VAE-Encode-for-Inpainting. That removes seams and lets denoise < 1.

### Cited Findings
- Inpaint Crop: context (`context_from_mask_extend_factor`), `mask_expand_pixels`, `mask_blend_pixels` (grow+blur stitch mask to avoid seams), `output_resize_to_target_size` (e.g. 1024 for SDXL/Flux), hipass filter, fill holes, outpaint extension; Inpaint Stitch pastes back without changing unmasked pixels — [GitHub lquesada/ComfyUI-Inpaint-CropAndStitch](https://github.com/lquesada/ComfyUI-Inpaint-CropAndStitch)
- Its seam advice: use an inpaint model, use `InpaintModelConditioning` not `VAE Encode (for Inpainting)` (allows denoise < 1), keep the sampled mask fully opaque, use blend for the stitch edge — [same](https://github.com/lquesada/ComfyUI-Inpaint-CropAndStitch)
- Last update 2026-05-25 switched default device to CPU for compatibility (2026-01-09 had made GPU default, claimed 30–100× speedup) — [same](https://github.com/lquesada/ComfyUI-Inpaint-CropAndStitch)
- Differential diffusion: gradient mask replaces binary mask so edits ramp in; typical chain Gaussian Blur Mask → InpaintModelConditioning → DifferentialDiffusion; denoise 0.6–0.8 start; too much blur spills edits outside the target; node has a strength setting; it fixes edges, not model understanding — [promptingpixels soft inpainting](https://promptingpixels.com/soft-inpainting-in-comfyui/); [Promptus](https://www.promptus.ai/blog/master-differential-diffusion-comfyui-pro-results); [comfy.icu DifferentialDiffusion](https://comfy.icu/node/DifferentialDiffusion)

### Inferences
- Note the tension: Crop&Stitch wants a fully opaque sampling mask, DifferentialDiffusion wants a soft one. Practical structure: hard (binary, slightly grown) mask for sampling region / Fooocus patch, soft mask only for the final stitch blend (`mask_blend_pixels`) — or soft mask into DifferentialDiffusion with Krita-side compositing using the plugin's feathered mask.
- Crop&Stitch also reduces VRAM because sampling happens at 1024 crop instead of full canvas — important on 6 GB.
- Since the plugin composites in Krita already, the Stitch node is optional; the Crop node (context + resize) is the main win.

### Gaps
- Fooocus inpaint patch, BrushNet/PowerPaint, FLUX.1 Fill: no sources retrieved this session. Assumptions: BrushNet/PowerPaint (ComfyUI-BrushNet by nullquant) is low-activity since 2024; FLUX.1 Fill dev is 12B and exceeds 6 GB without heavy GGUF quantization + offload, and is non-commercial (FLUX.1-dev license) — verify before adopting.

## 4. Detailer pipelines (Impact Pack, Ultralytics)

### Takeaway
Impact Pack V9.1 now loads SAM3 natively via SAMLoader, so FaceDetailer/Detailer(SEGS) could reuse the same SAM 3.1 file; YOLO bbox detectors need the separate Impact Subpack. YOLO detection is far lighter than SAM for face/hand boxes (assumption: tens of MB models).

### Cited Findings
- FaceDetailer, FaceDetailer (pipe), Detailer (SEGS), MASK to SEGS exist; UltralyticsDetectorProvider is not part of Impact Pack and requires ComfyUI-Impact-Subpack, not auto-installed since V8.0 — [GitHub ltdrdata/ComfyUI-Impact-Pack](https://github.com/ltdrdata/ComfyUI-Impact-Pack)
- V9.1: SAMLoader loads files starting with `sam3` (requires ComfyUI v0.21.0+, no extra package); SAM2 needs optional `requirements-sam2.txt`; GPL-3.0; 112 open issues — [same](https://github.com/ltdrdata/ComfyUI-Impact-Pack)
- ComfyUI-RMBG also ships YOLO26-seg / YOLO11-seg segmentation with RGBA cutout and YOLOv8/YOLO11 detection — [GitHub 1038lab/ComfyUI-RMBG](https://github.com/1038lab/ComfyUI-RMBG)

### Inferences
- For the plugin's portrait/face_parts flows, a face_yolov8 bbox → `bboxes` input of `SAM3_Detect` gives fast, precise per-face masks without text-prompt ambiguity.
- Ultralytics library is AGPL-3.0 (assumption) — a commercial caveat if the plugin bundles it.

### Gaps
- No measured speed comparison YOLO vs SAM 3.1 on a 3060 laptop found.

## 5. VRAM and performance structure for 6 GB

### Takeaway
Modern ComfyUI (2026) defaults to dynamic VRAM, async offload and pinned memory on Nvidia, so `--lowvram` is now a no-op in that mode; the useful knobs are `--reserve-vram`/`--vram-headroom`, cache mode, and `--fast`/`--use-sage-attention`. Keeping models cached between jobs means not unloading them (avoid `unload_model`/free calls per job) and letting `--cache-ram` manage RAM.

### Cited Findings
- `--lowvram` has no effect when dynamic VRAM is active; `--novram` minimal; `--reserve-vram GB`; `--vram-headroom GB` (extra free VRAM including other apps); `--cache-lru N`; `--cache-ram [GB] [GB]` is the default RAM-pressure-aware cache; `--cache-none`; `--cache-classic`; `--enable/--disable-dynamic-vram` (auto on supported systems; disabling reverts to estimate-based loading); `--async-offload [NUM_STREAMS]` default on Nvidia/AMD, 2 streams; `--disable-pinned-memory`; `--fast` (fp16_accumulation, fp8_matrix_mult, cublas_ops, autotune); `--use-sage-attention`; fp8 unet/text-enc storage flags; `--disable-smart-memory`; `--highvram`; VRAM mode flags are mutually exclusive — [ComfyUI startup flags](https://docs.comfy.org/development/comfyui-server/startup-flags)
- Changelog: "Dynamic VRAM mode is now the default" — [ComfyUI changelog](https://docs.comfy.org/changelog)
- Dynamic VRAM uses comfy-aimdo to keep weights in host pinned memory with virtual address remapping — [DeepWiki ComfyUI memory](https://deepwiki.com/Comfy-Org/ComfyUI/2.6-memory-and-device-management)
- Adaptive model loading PR (reduce RAM, fix VRAM OOMs) — [PR #11845](https://github.com/Comfy-Org/ComfyUI/pull/11845); blog dates landing 2026-02-01 and default 2026-02-28 (secondary, unverified) — [localaimaster](https://localaimaster.com/blog/comfyui-out-of-memory-dynamic-vram)
- Async offload + pinned memory default on NVIDIA since Dec 2025; they lower the cost of offloading but do not speed up models that already fit — [Comfy blog](https://blog.comfy.org/p/new-comfyui-optimizations-for-nvidia)

### Inferences
- Recommended launch for this laptop: default dynamic VRAM + `--reserve-vram 0.6–1.0` (Krita/desktop compositor share the GPU) + `--use-sage-attention` if sageattention installed + `--fast fp16_accumulation`; do not pass `--lowvram`.
- SAM result caching: ComfyUI caches node outputs when inputs are identical; if the plugin re-sends the same image (same LoadImage hash) and same SAM inputs, `SAM3_Detect` is not re-executed. Changing only refinement params downstream reuses SAM output — structure graphs so SAM inputs are stable (same uploaded filename/content) to exploit this (assumption based on ComfyUI execution cache semantics; `--cache-ram` default).
- "Models loaded per job" is fine with dynamic VRAM, but avoid explicit unload nodes or `/free` calls between consecutive mask jobs so SAM 3.1 stays resident.

### Gaps
- No benchmark of FLUX.2 Klein 4B Q4 + SAM 3.1 co-residency on 6 GB found.
- torch.compile node usefulness on 6 GB laptop GPU not researched.
