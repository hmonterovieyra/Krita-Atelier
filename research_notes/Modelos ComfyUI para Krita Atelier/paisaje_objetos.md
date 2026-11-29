# ComfyUI models, LoRAs and nodes for LANDSCAPE and OBJECTS (Krita Atelier, 6 GB RTX 3060 laptop, Linux), state as of Nov 2026

Scope note: research run on 2026-11-22 with about 19 web calls. Many search results came back as summaries or from aggregators (runcomfy, comfy.icu, comfyui-wiki), so "verified" here means "stated by the cited page", not tested locally. Nothing below was run on the target GPU. VRAM figures are only given where a source states them; everything else is an inference and is labelled as one.

Current stack to compare against: SAM 3.1 text segmentation + colour sky refine; FLUX.2 Klein 4B Q4_K_M sky/sea repaint; Krita colour balance; SAM "clutter" + MAT / Fooocus SDXL / Klein fill; push-pull smoothing; object Remove/Replace/Modify/Add/Integrate with SDXL inpaint (Fooocus + ControlNet Union ProMax) or Klein edit; scene-scale estimates + light direction for Add.

## Sky segmentation/matting, sky replacement, and relighting the foreground to match a new sky

### Takeaway
No dedicated, maintained "sky matting" ComfyUI node turned up; the most useful new piece is native ComfyUI **Depth Anything 3** (Mono-Large / Metric-Large include sky detection), which can act as a second sky-mask opinion next to SAM 3.1, plus **BiRefNet matting** weights (MIT, native in ComfyUI) for soft horizons. For relighting, **IC-Light V1 (SD1.5)** is the only IC-Light runnable locally (V2/FLUX weights unreleased); **LBM relighting** (SDXL-based, 3B, ~5 GB file) is the most practical "relight foreground to match background" model but is **CC BY-NC 4.0** (non-commercial).

### Cited Findings
Sky masks
- ComfyUI natively supports Depth Anything 3; checkpoints go in `ComfyUI/models/geometry_estimation/`: `depth_anything_3_small`, `_base`, `_mono_large` ("Best for monocular depth, includes sky detection") and `_metric_large` ("Metric scale depth in metres, includes sky detection"). Model selected via `LoadDA3Model`. — [ComfyUI docs: Depth Anything 3](https://docs.comfy.org/tutorials/utility/depth-anything-3)
- ComfyUI built-in node reference lists `DA3Inference` and a `DA3Render` node that outputs depth, confidence or sky masks depending on mode (from search summary of the node docs). — [DA3Render docs](https://docs.comfy.org/built-in-nodes/DA3Render.md); [DA3Inference docs](https://docs.comfy.org/built-in-nodes/DA3Inference.md)
- Community pack ComfyUI-DepthAnythingV3 (PozzettiAndrea) exposes metric depth (`depth_raw`), confidence, intrinsics and a sky mask (search summary). — [Comfy docs DA3 search result / community repo reference](https://docs.comfy.org/tutorials/utility/depth-anything-3); alt pack [Ltamann/ComfyUI-DepthAnythingV3-TBG](https://github.com/Ltamann/ComfyUI-DepthAnythingV3-TBG)
- BiRefNet is natively supported in ComfyUI; weights are MIT-licensed; matting variants exist (General Matting swin_v1_large; `BiRefNet_lite-matting`, `BiRefNet_dynamic` in 1038lab/ComfyUI-RMBG). — [ComfyUI docs: BiRefNet](https://docs.comfy.org/tutorials/utility/remove-background-birefnet); [1038lab/ComfyUI-RMBG](https://github.com/1038lab/ComfyUI-RMBG)
- No dedicated BiRefNet sky node or tested BiRefNet sky-replacement workflow was found; comfy.org's own "sky replacement" tutorial is a Wan video-model workflow (synthesizes sky into footage), not a still-image matting node. — [comfy.org sky replacement](https://comfy.org/learning/vfx/sky-replacement.md)

Relighting
- IC-Light V2 is FLUX-based and available only via the official online demo; V2 weights are not released. Local route = V1 (SD1.5) via `kijai/ComfyUI-IC-Light` or `huchenlei/ComfyUI-IC-Light-Native`. — [comfyui-wiki IC-Light](https://comfyui-wiki.com/en/models/ic-light); [comfyui-wiki IC-Light V2](https://comfyui-wiki.com/en/models/ic-light/ic-light-v2); [huchenlei/ComfyUI-IC-Light](https://github.com/huchenlei/ComfyUI-IC-Light)
- A node page states IC-Light V1 has been frozen since May 2024 and that in 2026 most general relighting moved to Qwen-Image-Edit and FLUX.2 Klein. — [comfy.icu ICLightApply](https://comfy.icu/node/ICLightAppply)
- Conflict: an Apatero "IC-Light V2 FLUX" guide claims FLUX relighting with 16-channel VAE; this conflicts with the wiki's "weights unreleased" and reads as promotional. — [Apatero](https://apatero.com/blog/ic-light-v2-flux-complete-relighting-guide-2025) vs [comfyui-wiki](https://comfyui-wiki.com/en/models/ic-light/ic-light-v2)
- `jasperai/LBM_relighting`: relights a foreground to match a provided background via Latent Bridge Matching; fine-tuned from SDXL base 1.0; 3B params BF16; **license CC BY-NC 4.0**; no VRAM figure published. — [HF jasperai/LBM_relighting](https://huggingface.co/jasperai/LBM_relighting)
- LBM ComfyUI routes: `ComfyUI-LBMWrapper` (attributed to Kijai in guides), `1038lab/ComfyUI-LBM` ("Relighting (LBM)" node); model file ~5 GB placed in `models/diffusion_models` as `LBM_relighting.safetensors`. — [comfyui-wiki LBM tutorial](https://comfyui-wiki.com/en/tutorial/advanced/image/relighting/lbm-relighting); [runcomfy ComfyUI-LBM node](https://www.runcomfy.com/comfyui-nodes/ComfyUI-LBM/lbm-relighting)
- ComfyUI ships a built-in "Magnific Image Relight" node (prompt- or reference-driven relight) — it is an API (paid, cloud) node, not local. — [docs.comfy.org MagnificImageRelightNode](https://docs.comfy.org/built-in-nodes/MagnificImageRelightNode.md)
- No dedicated FLUX.2 Klein 4B relighting LoRA was found on HF; closest is an SDR→HDR Klein 4B LoRA (gated). — [HF LAXMAYDAY/flux2-klein4b-sdr2hdr-logc4-lora](https://huggingface.co/LAXMAYDAY/flux2-klein4b-sdr2hdr-logc4-lora)

### Inferences
- VRAM (inference, not verified): IC-Light V1 is SD1.5 (~2 GB UNet fp16) → fits 6 GB comfortably. LBM is a single-step SDXL-sized 3B model at BF16 (~5–6 GB weights) → borderline on 6 GB; needs fp8 cast / ComfyUI's lowvram offload; expect it to run but slowly and possibly OOM at >1024 px.
- Recommended sky pipeline upgrade: keep SAM 3.1 "sky" as primary; intersect/union with DA3 Mono-Large sky mask (depth-based, robust to sky-coloured buildings), then soften the horizon with BiRefNet-matting alpha only along the boundary band. This is cheap (DA3-Large ~0.35B params, assumption) and MIT/Apache-class licensing is likely but DA3 licence was not verified (see Gaps).
- For "match the light" after sky swap: a commercial-safe chain is Krita colour balance (current) + Klein 4B low-denoise edit with prompt like "relight the scene with warm sunset light from the left" (Klein is already loaded, avoids a second model). IC-Light V1 is the only dedicated local relighter that fits 6 GB, but it is SD1.5 quality (detail loss; usually needs detail-transfer back). LBM is best quality-per-second but non-commercial.
- Qwen-Image-Edit (20B) relight approaches named in 2026 sources would not fit 6 GB in usable form (assumption from parameter count; not verified).

### Gaps
- Depth Anything 3 licence per checkpoint (some DA3 variants may be CC BY-NC) — not stated on the ComfyUI docs page; check ByteDance-Seed/Depth-Anything-3 repo.
- No local VRAM benchmark for LBM on 6 GB found.
- No maintained dedicated sky-matting model (e.g. SkyAR successors) with a ComfyUI node was found; SkyAR itself was not checked this round.
- IC-Light V1 licence (believed Apache-2.0 for code; model card not fetched).

## Wire / power-line / cable removal (long thin structures over sky)

### Takeaway
The only dedicated published system found is Adobe's CVPR 2023 "Automatic High Resolution Wire Segmentation and Removal" (WireSegHR dataset, two-stage global+local segmentation and tile-based inpainting); no ComfyUI node and no newer (2025–2026) open model turned up. For the plugin, the practical answer stays: better thin-structure mask (dilated SAM/clutter mask) + LaMa/MAT tile-based fill, with Klein only for large areas.

### Cited Findings
- Adobe's wire system: two-stage segmentation using global and local context + tile-based inpainting tailored to wires; introduces WireSegHR, the first wire segmentation benchmark. — [CVPR 2023 paper](https://openaccess.thecvf.com/content/CVPR2023/html/Chiu_Automatic_High_Resolution_Wire_Segmentation_and_Removal_CVPR_2023_paper.html); [arXiv 2304.00221](https://arxiv.org/abs/2304.00221v1); [Adobe Research](https://research.adobe.com/publication/automatic-high-resolution-wire-segmentation-and-removal)
- Search found no 2025 follow-up paper with code. — [search on power line removal, CVPR 2023 result set](https://cvpr.thecvf.com/virtual/2023/poster/23153)
- `Acly/comfyui-inpaint-nodes` provides LaMa and MAT ("lightweight models for outpainting or object removal"), Fooocus inpaint patch for SDXL, and pre-fill tools; MAT fp16 safetensors hosted by Acly on HF; aggregator lists last push 2024-11-20. — [GitHub Acly/comfyui-inpaint-nodes](https://github.com/Acly/comfyui-inpaint-nodes); [awesome.ecosyste.ms entry](https://awesome.ecosyste.ms/projects/github.com%2FAcly%2Fcomfyui-inpaint-nodes)
- `fplu/comfyui_lama_with_refiner` exists as a LaMa + refiner node. — [GitHub fplu/comfyui_lama_with_refiner](https://github.com/fplu/comfyui_lama_with_refiner)

### Inferences
- Wires over sky are a near-ideal case for LaMa (big-lama): the background is low-frequency, LaMa's FFT convolutions handle long thin masks well, and it runs in <1 GB VRAM. Over sky, LaMa is likely better than MAT (MAT tends to hallucinate texture) and far faster than Klein. Recommend: LaMa first for masks whose width < ~3 % of image, then the existing push-pull smoothing; route to Klein only when a wire crosses trees/buildings.
- The weak link is the mask, not the inpainter: SAM 3.1 "cable"/"power line" prompts often miss 1–3 px wires. A cheap classical add-on (ridge/line detector such as Frangi/Hough restricted to the sky mask, then dilate 2–4 px) would cover more wires than any new model. Assumption; not benchmarked.
- Acly's node pack appears to be in maintenance mode (last push late 2024 per aggregator) but is still the de-facto LaMa/MAT loader (the same author maintains krita-ai-diffusion — known, not re-verified this round).
- Licence caveats (from training knowledge, not verified here): LaMa code/weights Apache-2.0 (commercial-OK); MAT weights trained on Places/CelebA — licence should be checked before commercial use.

### Gaps
- No official code/weights confirmed for the Adobe wire model; no ComfyUI wrapper.
- No 2025–2026 thin-structure (wire) segmentation model with a ComfyUI node found.

## Object removal (incl. shadows/reflections) and available nodes

### Takeaway
Two concrete upgrades exist: (1) **fal's `flux-2-klein-4B-object-remove-lora`** (Apache-2.0, ~58 MB, rank 16, ComfyUI-keyed variant in the source repo) plugs directly into the current Klein 4B GGUF graph; (2) **ObjectClear** (SDXL-inpainting based, removes shadows/reflections, ComfyUI node by smthemex) is the best "object + its effects" remover found but is **NTU S-Lab non-commercial**. OmniEraser (removes object + shadows/reflections, DiT + LoRA) has no ComfyUI node. BrushNet/PowerPaint nodes are stale (last activity 2024–early 2025).

### Cited Findings
- `fal/flux-2-klein-4B-object-remove-lora`: edit LoRA for FLUX.2-klein-4B that removes a highlighted object and fills contextually; licence Apache-2.0; rank 16; ~58 MB; prompt "Remove the highlighted object from the scene"; the source repo contains a ComfyUI-converted variant with `diffusion_model.` key prefix; input must have the object marked/highlighted (colour not specified on the mirror). — [HF mirror xocialize/object-remove-FLUX.2-klein-4B-lora](https://huggingface.co/xocialize/object-remove-FLUX.2-klein-4B-lora); source [HF fal/flux-2-klein-4B-object-remove-lora](https://huggingface.co/fal/flux-2-klein-4B-object-remove-lora)
- `trmz/flux2-klein-alpha`: RGBA VAE + extraction and removal LoRAs for Klein **9B**; removal input = RGBA with alpha 128 on the object; licence FLUX Non-Commercial + S-Lab 1.0 (training data). — [HF trmz/flux2-klein-alpha](https://huggingface.co/trmz/flux2-klein-alpha)
- BFL documents FLUX.2 removing objects/watermarks/blemishes by plain edit prompting, advising to be specific about what to remove and preserve. — [BFL docs: object removal](https://docs.bfl.ai/guides/usecases_editing_object_removal)
- ObjectClear (NTU S-Lab): removes object and its visual effects (shadows, reflections) via object-effect attention; built on `diffusers/stable-diffusion-xl-1.0-inpainting-0.1` + CLIP ViT-L/14 image encoder; `--use_fp16` flag; licence NTU S-Lab License 1.0, non-commercial only; news: inference code 2025.07, benchmarks 2025.09, OBER dataset 2026.02, training code 2026.08 (actively maintained). — [GitHub zjx0101/ObjectClear](https://github.com/zjx0101/ObjectClear); [arXiv 2505.22636](https://arxiv.org/abs/2505.22636)
- ComfyUI wrapper `smthemex/ComfyUI_ObjectClear` (nodes ObjectClearLoader, ObjectClearSampler, ImageToMask), installable via Manager, small (~33 stars per one listing; counts disagree). — [runcomfy ComfyUI_ObjectClear](https://www.runcomfy.com/comfyui-nodes/ComfyUI_ObjectClear); [comfy.icu smthemex ObjectClear](https://comfy.icu/extension/smthemex__ComfyUI_ObjectClear)
- OmniEraser: mask-only input, removes objects with shadows and reflections, uses Object-Background Guidance + LoRA on a pre-trained DiT (FLUX-class); no ComfyUI node found. — [arXiv 2501.07397](https://arxiv.org/html/2501.07397v3)
- A hosted API "Object Eraser" node notes removal often leaves the shadow or a "suspiciously clean patch" — evidence that shadow handling is a common failure. — [comfy.icu SpicyAPI Object Eraser](https://comfy.icu/node/SpicyAPI_spicyapi_object_eraser_v1_edit)
- `nullquant/ComfyUI-BrushNet`: native BrushNet, PowerPaint and RAUNet nodes; last announced changes Apr–May 2024 (BrushNet SDXL); last push 2024-11-11 per one aggregator vs "updated 2025-03-31" per runcomfy; kijai recommends it over his own wrapper. — [GitHub nullquant/ComfyUI-BrushNet README](https://github.com/nullquant/ComfyUI-BrushNet/blob/main/README.md); [runcomfy BrushNet](https://runcomfy.com/comfyui-nodes/ComfyUI-BrushNet); [kijai/ComfyUI-BrushNet-Wrapper](https://github.com/kijai/ComfyUI-BrushNet-Wrapper)
- comfyui-inpaint-nodes (LaMa, MAT, Fooocus) — see wire section. — [GitHub Acly/comfyui-inpaint-nodes](https://github.com/Acly/comfyui-inpaint-nodes)

### Inferences
- Klein removal LoRA is the lowest-friction win: same base already in use (Q4_K_M GGUF), LoRA loads via standard `LoraLoaderModelOnly` on the GGUF UNet (ComfyUI-GGUF supports LoRA on quantized models — known behaviour, not re-verified). Expected VRAM ≈ current Klein edit + ~60 MB. The "highlight" convention needs testing (likely a coloured overlay painted on the reference image; check the fal repo card).
- ObjectClear is SDXL-inpaint-sized (~2.6B UNet) → should fit 6 GB in fp16 with ComfyUI offload, similar to the current Fooocus path (inference). Use only for a "remove with shadow" toggle and flag non-commercial in the UI/licence notes.
- PowerPaint v2 / BrushNet: functional but unmaintained since 2024; offer no clear advantage over Fooocus-inpaint + Klein removal LoRA; not recommended to add.
- Shadow-aware removal without ObjectClear: dilate the mask toward the light-opposite direction using the plugin's existing light-direction estimate (cheap heuristic) before Klein/LaMa fill.

### Gaps
- Whether the Klein removal LoRA also removes shadows/reflections — not documented.
- No ComfyUI node or released weights confirmed for OmniEraser; "Remove Anything" and PowerPaint v2 maintenance not re-checked.
- Kontext-based removal LoRAs (FLUX.1 Kontext 12B) not researched in depth; at 12B they are a poor fit for 6 GB vs Klein 4B (inference).

## Object insertion/compositing with matching light and shadows

### Takeaway
State-of-the-art insertion models (Insert Anything) need ≥10 GB even quantized (Nunchaku int4 FLUX Fill) — **do not fit 6 GB**. The realistic 6 GB path is Klein 4B multi-reference edit (already in stack) plus a classical/learned harmonization pass (`comfyui-libcom-image-composition` with PCT-Net/CDTNet/Harmonizer) and either LBM/IC-Light relighting or a programmatic drop shadow. No local learned shadow-generation ComfyUI node was confirmed.

### Cited Findings
- Insert Anything (FLUX Fill based, in-context editing in DiT): standard version needs 26 GB or 40 GB VRAM; a Nunchaku `svdq-int4-flux.1-fill-dev` version needs ~10 GB; official ComfyUI integration since 2025-05-06 (`ComfyUI_InsertAnything/Node_InsertAnything`). — [comfyui-wiki news](https://comfyui-wiki.com/en/news/2025-05-09-insert-anything-image-insertion-framework); [arXiv 2504.15009](https://arxiv.org/html/2504.15009); [runcomfy InsertAnything node](https://www.runcomfy.com/comfyui-nodes/InsertAnything-ComfyUI-official)
- Harmonization nodes: `comfyui-libcom-image-composition` → "Image Harmonization (Multi-Model)" bundles eight models incl. PCT-Net (strength 0–2, blend mode upstream/mask/attention), models need no separate download; PCT-Net outputs can look dark/checkerboarded; "Image Harmonization (Auto)" only picks CDTNet variants. `sweetndata/ComfyUI-Image-Harmonizer` ports ZHKKKe's Harmonizer (no controls; needs kornia/cv2). — [comfy.icu ImageHarmonization](https://comfy.icu/node/ImageHarmonization); [comfy.icu ImageHarmonizationAuto](https://comfy.icu/node/ImageHarmonizationAuto); [comfy.icu harmonizer](https://comfy.icu/node/harmonizer)
- PCT-Net (Rakuten, CVPR 2023): full-resolution harmonization via pixel-wise colour transformations; official code on GitHub. — [rakutentech/pct-net-image-harmonization](https://github.com/rakutentech/pct-net-image-harmonization); [CVPR 2023](https://openaccess.thecvf.com/content/CVPR2023/html/Guerreiro_PCT-Net_Full_Resolution_Image_Harmonization_Using_Pixel-Wise_Color_Transformations_CVPR_2023_paper.html)
- libcom toolbox (BCMI) covers blending, harmonization, shadow generation (`ShadowGenerationModel`, GPSDiffusion), object placement and generative composition (`ObjectStitchModel`, `ControlComModel`; ObjectStitch fidelity worse than ControlCom per README). — [GitHub bcmi/libcom (mirror)](https://github.imc.re/bcmi/libcom); [libraries.io libcom](https://libraries.io/pypi/libcom)
- Shadow research with no ComfyUI wrapper found: MultiShadow (arXiv 2603.02743, Mar 2026, multi-object shadows in one pass), DESOBAv2 (code/model released), MetaShadow, SpotLight (shadow-guided relighting). — [arXiv 2603.02743](https://arxiv.org/abs/2603.02743); [arXiv 2403.15234](https://arxiv.org/html/2403.15234v1); [MetaShadow arXiv 2412.02635](https://arxiv.org/html/2412.02635v1); [SpotLight arXiv 2411.18665](https://arxiv.org/html/2411.18665v2)
- Local non-learned shadow nodes: `Orion4D_layer_manager` Drop Shadow (direction + blur, returns shadow mask), `ComfyUI-RealProductScene` Composite Product Scene (deterministic shadow layer); `comfyui-koukoutu` AI shadow is a paid cloud API. — [comfy.icu Orion4D_DropShadow](https://comfy.icu/node/Orion4D_DropShadow); [comfy.icu CompositeProductScene](https://comfy.icu/node/CompositeProductScene); [comfy.icu KoukoutuAIShadow](https://comfy.icu/node/KoukoutuAIShadow)
- comfy.org hub has a "Relight Composited Product" workflow. — [comfy.org hub](https://comfy.org/hub/workflows/relight-composited-product-ae12a241076c/)
- `ComfyUI-Omini-Kontext` node exists (OminiControl-style subject insertion on FLUX Kontext). — [runcomfy ComfyUI-Omini-Kontext](https://www.runcomfy.com/comfyui-nodes/ComfyUI-Omini-Kontext)

### Inferences
- Proposed 6 GB "Integrate v2" graph: Klein 4B edit/insert (current) → libcom PCT-Net or Harmonizer pass restricted to object mask (sub-GB models, near-instant) → programmatic drop shadow driven by the plugin's existing light-direction estimate and DA3 depth (shadow length/softness) → optional Klein low-denoise repaint of the contact band. This keeps everything ≤ current peak VRAM.
- libcom licence and the exact model licences inside the libcom ComfyUI pack were not checked; BCMI academic models are often non-commercial — treat as caveat.
- Insert Anything / ACE++ / FLUX Kontext in-context LoRAs: 12B-class FLUX bases → do not fit 6 GB at usable speed; skip (inference from published VRAM tiers).

### Gaps
- Repo URL/maintenance of `comfyui-libcom-image-composition` not confirmed (only comfy.icu node pages).
- No Klein 4B "add object"/insertion LoRA found this round; DucoNet and Harmonizer licences not checked.
- GPSDiffusion (libcom shadow) VRAM and ComfyUI exposure unconfirmed.

## Vegetation/water recolour or enhancement with models

### Takeaway
No dedicated vegetation/water enhancement model or ComfyUI node was found; masks + filters (current approach) plus Klein low-denoise prompted edits remain the sensible route.

### Cited Findings
- None found in this research round; searches on sky/relight/harmonization did not surface vegetation- or water-specific models. — (no source; see Gaps)
- Related: a Klein 4B SDR→HDR LoRA exists that could serve as a global "dynamic range / vividness" enhancer before masks. — [HF LAXMAYDAY/flux2-klein4b-sdr2hdr-logc4-lora](https://huggingface.co/LAXMAYDAY/flux2-klein4b-sdr2hdr-logc4-lora)

### Inferences
- DA3 depth can drive atmospheric-perspective tweaks (haze/desaturation increasing with depth) on vegetation, a model-assisted but filter-based enhancement that fits 6 GB.

### Gaps
- No dedicated search was run for water reflection synthesis or foliage-season change LoRAs (Klein 4B); worth a targeted HF/Civitai search.

## Scale consistency for inserted objects (depth-aware placement)

### Takeaway
Depth Anything 3 is now native in ComfyUI with a **Metric-Large** checkpoint that outputs depth in metres (plus sky detection), which can replace heuristic scene-scale estimates for Add object: object pixel height ≈ focal_px × real_height_m / depth_m at the placement point.

### Cited Findings
- DA3 Metric-Large: "Metric scale depth in metres, includes sky detection"; Small/Base include camera decoder (pose) support. — [ComfyUI docs DA3](https://docs.comfy.org/tutorials/utility/depth-anything-3)
- Community DA3 pack exposes intrinsics alongside metric depth (search summary). — [Ltamann/ComfyUI-DepthAnythingV3-TBG](https://github.com/Ltamann/ComfyUI-DepthAnythingV3-TBG); [PyPI depth-anything-3](https://pypi.org/project/depth-anything-3/)
- libcom includes an object-placement model family (where/how big to place). — [libraries.io libcom](https://libraries.io/pypi/libcom)

### Inferences
- DA3-Large class models (~0.3–0.4B params, assumption) fit easily in 6 GB and run in seconds; run before Klein and unload.
- Combining DA3 metric depth + estimated intrinsics gives physically grounded scale; the existing heuristics can stay as a fallback when DA3 confidence is low.

### Gaps
- DA3 checkpoint licences (some Depth Anything variants are CC BY-NC) and file sizes not verified.
- Accuracy of DA3 metric depth on outdoor landscapes (far range) not checked.
