# ComfyUI models and nodes for the photo features (develop/tone, upscaling, smoothing, depth of field, geometry), 6 GB RTX 3060 laptop on Linux, late 2026

Scope note: 15 tool calls. Many node descriptions come from aggregator sites (comfy.icu, runcomfy), not the repos themselves. Lines marked "(assumption)" or under "Gaps" are not verified by a fetched source.

## AI auto tone, exposure, white balance and colour grading (compared with the current Krita filter layers)

### Takeaway
No maintained ComfyUI node runs a learned image-adaptive 3D LUT or DeepLPF model with pretrained weights. The usable local options are deterministic auto white balance and auto-adjust nodes (Darkroom, LayerStyle, MD), restoration weights packaged by WAS (Retinexformer, NAFNet, HVI-CIDNet, DarkIR), and static .cube LUT apply nodes. A learned per-image LUT (Zeng et al. 3D-LUT, AdaInt) would need a custom node. These models are tiny (they run on a downsampled image), so VRAM is not the limit.

### Cited Findings
- Image-adaptive 3D LUT (Zeng et al., TPAMI): a small CNN on a downsampled input predicts weights that fuse several basis 3D LUTs into a per-image LUT. Code: github.com/HuiZeng/Image-Adaptive-3DLUT. — [arXiv 2009.14468](https://www.arxiv.org/pdf/2009.14468)
- AdaInt also learns image-adaptive sampling intervals for 3D LUTs, for real-time enhancement. — [arXiv 2204.13983](https://arxiv.org/pdf/2204.13983)
- Prompt-guided image-adaptive neural implicit LUTs: a later research direction (interpretable enhancement). — [arXiv 2408.11055](https://arxiv.org/pdf/2408.11055)
- A search found no ComfyUI node that wraps a pretrained image-adaptive LUT model. The existing nodes only apply a fixed LUT file: ImageApplyLUT+ (ComfyUI_essentials, with gamma and blend), LC Apply LUT (.cube, strength 0 to 2), LayerColor: LUT Apply (ComfyUI_LayerStyle), Olm LUT, BilboX LUT. — [runcomfy ImageApplyLUT+](https://www.runcomfy.com/comfyui-nodes/ComfyUI_essentials/ImageApplyLUT-), [comfy.icu LCApplyLUT](https://comfy.icu/node/LCApplyLUT), [LayerStyle LUT Apply](https://runcomfy.com/comfyui-nodes/ComfyUI_LayerStyle/LayerColor--LUT-Apply), [Olm LUT](https://www.runcomfy.com/comfyui-nodes/ComfyUI-OlmLUT/olm-lut)
- The WAS Node Suite weights repo packages Retinexformer checkpoints (MIT), HVI-CIDNet and DarkIR low-light models, NAFNet weights from megvii-research converted to safetensors, and SCUNet (`scunet_color_real_psnr.pth`) for denoising. — [HF WAS/was-node-suite-weights](https://huggingface.co/WAS/was-node-suite-weights)
- Retinexformer: a one-stage Retinex-based transformer for low-light enhancement. — [arXiv 2303.06705](https://arxiv.org/pdf/2303.06705)
- ComfyUI-Darkroom (jeremieLouvaert) has an Auto White Balance node that estimates the scene illuminant from the image. It is pure numpy with no learned weights. — [GitHub ComfyUI-Darkroom](https://github.com/jeremieLouvaert/ComfyUI-Darkroom), [runcomfy listing](https://www.runcomfy.com/comfyui-nodes/ComfyUI-Darkroom)
- mdColorAutoWhiteBalance does a per-channel percentile stretch and takes no parameters. — [comfy.icu](https://comfy.icu/node/mdColorAutoWhiteBalance)
- ComfyUI_LayerStyle (chflame163) has an AutoAdjust node for automatic contrast and white balance. — [GitHub ComfyUI_LayerStyle](https://github.com/chflame163/ComfyUI_LayerStyle)
- The CoLIE LowLight Enhance node (FM_nodes) uses a neural implicit representation and is fitted per image. — [comfy.icu CoLIE](https://comfy.icu/node/CoLIE_LowLight_Enhance)

### Inferences
- Krita's own Levels, Curves and HSV filters already cover what Darkroom, MD and LayerStyle AutoAdjust do (statistics-based auto). A learned model is the only real improvement over the current Develop. The cheapest one is a ported Image-Adaptive-3DLUT (Zeng). Its CNN outputs a 33³ LUT that Krita could apply as a non-destructive LUT or filter layer, which fits the current develop model better than baking pixels in ComfyUI.
- Retinexformer and HVI-CIDNet suit a "rescue an underexposed photo" option. They are restoration models, not grading models, and they bake pixels.
- NAFNet (SIDD denoise, GoPro deblur) is restoration, not tone. It belongs under "Smooth artifacts".

### Gaps
- No verified pretrained weights for Zeng 3D-LUT or AdaInt (trained on FiveK) were confirmed. Their license and maintenance were not checked (both repos are from 2020 to 2022 and are probably inactive; assumption).
- DeepLPF and CLIP-based grading nodes: not found in this research.
- Which WAS node actually runs Retinexformer or NAFNet in a graph (node name, inputs), and whether that suite is maintained in 2026: not verified.

## Upscaling that fits 6 GB (compared with OmniSR x2/x4 and 4x NMKD Superscale)

### Takeaway
For quality per VRAM, a modern feed-forward model from OpenModelDB (Nomos2 DAT2 for clean photos, RealPLKSR for compressed ones) is the drop-in upgrade over OmniSR. It runs in the existing ComfyUI "Upscale Image (using Model)" graph with no VRAM issue. Generative upscaling at 6 GB is borderline: SeedVR2 3B GGUF Q4 with BlockSwap and tiled VAE is officially supported at "8 GB or less" but not stated for 6 GB. SUPIR needs about 10 GB with fp8. A Klein tiled upscaler is the most plausible generative route, because the plugin already uses Klein.

### Cited Findings
**Feed-forward (OpenModelDB / Phips)**
- 4xNomos2_hq_dat2: a DAT2 4x model trained on and meant for non-degraded photos. — [HF Phips/4xNomos2_hq_dat2](https://huggingface.co/Phips/4xNomos2_hq_dat2)
- 4xNomos2_realplksr_dysample: RealPLKSR, handles JPEG down to quality 70, preserves depth of field. — [HF Phips/4xNomos2_realplksr_dysample](https://huggingface.co/Phips/4xNomos2_realplksr_dysample)
- 4xNomosWebPhoto_RealPLKSR: trained with realistic noise, lens blur, and JPEG/WebP recompression, for web photos. — [OpenModelDB](https://openmodeldb.info/models/4x-NomosWebPhoto-RealPLKSR), [HF](https://huggingface.co/Phips/4xNomosWebPhoto_RealPLKSR/tree/main)
- 4xBHI_dat2_real: DAT2, handles noise, some blur and JPEG/WebP. — [HF Phips/4xBHI_dat2_real](https://huggingface.co/Phips/4xBHI_dat2_real)
- The Phips model cards list licences inconsistently (CC-BY-4.0, and a typo "CC-BY-0.4"). Check each card before commercial use. — [search summary of HF cards](https://huggingface.co/Phips/4xNomos2_hq_dat2/blob/main/README.md?code=true)

**SeedVR2 (numz/ComfyUI-SeedVR2_VideoUpscaler)**
- Version 2.5.24 was released 2025-12-24. Licence Apache-2.0 (changed back from MIT in 2.5.9 to match ByteDance Seed). — [GitHub numz/ComfyUI-SeedVR2_VideoUpscaler](https://github.com/numz/ComfyUI-SeedVR2_VideoUpscaler)
- Hardware tiers in the README: "Minimal VRAM (8GB or less)" = GGUF Q4_K_M + BlockSwap + VAE tiling. 12–16 GB = FP8 + BlockSwap or tiling. 24 GB+ = FP16. No 6 GB figure is given. — [GitHub](https://github.com/numz/ComfyUI-SeedVR2_VideoUpscaler)
- BlockSwap `blocks_to_swap` ranges 0–32 for 3B and 0–36 for 7B, and needs an `offload_device` (cpu). `swap_io_components` saves more. Tiled `encode_tiled`/`decode_tiled` default to tile 1024 with overlap 128. Variants: 3B and 7B in FP16, FP8 (e4m3fn) and GGUF (Q4_K_M, Q8_0), plus 7B "sharp". Nodes: SeedVR2 (Down)Load DiT Model, SeedVR2 (Down)Load VAE Model, SeedVR2 Torch Compile Settings, SeedVR2 Video Upscaler. Single images are supported (an image batch of 1). — [GitHub](https://github.com/numz/ComfyUI-SeedVR2_VideoUpscaler)
- 3B Q4_K_M GGUF is about 1.91 GB, and 3B FP8 is about 3.39 GB. — [HF carzy99921/SeedVR2-models mirror](https://huggingface.co/carzy99921/SeedVR2-models)
- Anecdote: an RTX 4050 6 GB with GGUF takes about 3–10 minutes for a 480p clip (unofficial). — [HF numz/SeedVR2_comfyUI README](https://huggingface.co/numz/SeedVR2_comfyUI/blob/main/README.md)
- Comfy's official tutorial covers 3B FP16/FP8 and an INT8 "convrot" variant (a comfyorg/comfyui_seedvr2 node pack also exists). — [docs.comfy.org SeedVR2](https://docs.comfy.org/tutorials/utility/seedvr2), [GitHub comfyorg/comfyui_seedvr2](https://github.com/comfyorg/comfyui_seedvr2)

**SUPIR (kijai/ComfyUI-SUPIR)**
- The author reports that fp8 works for the UNet, with 512p to 2048 using under 10 GB VRAM. fp8 VAE causes artifacts, so use tiled_vae instead. Pruned safetensors: HF Kijai/SUPIR_pruned. — [GitHub kijai/ComfyUI-SUPIR](https://github.com/kijai/ComfyUI-SUPIR)
- Memory scales with input resolution. Tiled samplers are "very slow" but save VRAM. — [Visionatrix SUPIR docs](https://visionatrix.github.io/VixFlowsDocs/Flows/SupirUpscaler.html)
- A user reports needing a lot of system RAM (tested with 64 GB, and suspects under 32 GB causes problems). — [search summary, kijai repo issues](https://github.com/kijai/ComfyUI-SUPIR)

**Tiled diffusion / Klein**
- ComfyUI_KleinTiledUpscaler (Gavr728): an inpainting-based tiled upscaler for FLUX.2 Klein. It works sequentially tile by tile, so VRAM stays low. Last update 2026-05-26 per the RunComfy listing. — [comfy.icu extension](https://comfy.icu/extension/Gavr728__ComfyUI_KleinTiledUpscaler), [runcomfy](https://www.runcomfy.com/comfyui-nodes/ComfyUI_KleinTiledUpscaler)
- A Civitai "Flux.2 Klein Tiled Upscale" workflow, published 2026-06-29 (HiresFix style). — [civitai](https://civitai.com/models/2768464)
- A Flux Nunchaku + Ultimate SD Upscale workflow states 8 GB+ (12 GB recommended), 768 px tiles for 8 GB cards, and denoise 0.2. — [civitai 1894172](https://civitai.com/models/1894172)

### Inferences
- Best quick win: replace or add OmniSR with 4xNomos2_hq_dat2 (clean) and 4xNomosWebPhoto_RealPLKSR (degraded). Spandrel-based loading in core ComfyUI should handle DAT2 and RealPLKSR (assumption, not verified this session). DAT2 is much slower than OmniSR or RealPLKSR, so keep RealPLKSR as the "fast" choice.
- SeedVR2 3B GGUF Q4 + BlockSwap 32 + tiled VAE 512 is the only one-step generative upscaler likely to run on 6 GB, slowly (minutes per image). Expect heavy system-RAM use. Mark it "experimental / may OOM".
- SUPIR will not fit 6 GB in practice (about 10 GB reported with fp8) and needs SDXL plus lots of RAM. Flag it as not supported.
- The Klein tiled upscaler reuses the models the plugin already installs. It is the best generative option to fit the existing stack, but needs a test on 6 GB.

### Gaps
- No measured 6 GB result was found for SeedVR2 single-image upscaling or for the Klein tiled upscaler.
- SUPIR licence (believed to be non-commercial research terms; assumption, not verified).
- Maintenance status of ssitu/ComfyUI_UltimateSDUpscale and TiledDiffusion in 2026: not found.
- HAT, Swin2SR, 4x-UltraSharp and RealESRGAN were not re-checked. They are older; Nomos2 DAT2/RealPLKSR are their newer equivalents (assumption).

## Denoise and JPEG artifact removal for "Smooth artifacts"

### Takeaway
Small 1x OpenModelDB models (DeJPG/DeNoise RealPLKSR or SRFormer) are the best fit. They load in the same Upscale-with-Model graph, need very little VRAM, and run fast. FBCNN is an option when the JPEG quality factor is known. SCUNet and NAFNet are available as weights through WAS.

### Cited Findings
- 1x-DeNoise-realplksr-otf (Philip Hofmann, 2024-08-08): purpose "Restoration, Denoise", handles some JPEG. For stronger JPEG, the card points to 1xDeJPG_realplksr_otf. — [OpenModelDB](https://openmodeldb.info/models/1x-DeNoise-realplksr-otf)
- 1x-DeJPG-SRFormer-light (Helaman): JPEG artifact removal, trained on compression 40–95, then 80–100. — [OpenModelDB](https://openmodeldb.info/models/1x-DeJPG-SRFormer-light)
- 1x-DeJPG-OmniSR (Helaman, 2023): an older JPEG artifact remover. — [OpenModelDB](https://openmodeldb.info/models/1x-DeJPG-OmniSR)
- ComfyUI-FBCNN (Miosp): JPEG artifact removal node that takes a compression estimate between 0 and 100. — [GitHub Miosp/ComfyUI-FBCNN](https://github.com/Miosp/ComfyUI-FBCNN)
- SCUNet `scunet_color_real_psnr.pth` (cszn) and NAFNet weights are in the WAS weights repo. — [HF WAS weights](https://huggingface.co/WAS/was-node-suite-weights)

### Inferences
- Pipeline: 1xDeJPG_realplksr_otf or 1x-DeNoise-realplksr-otf, through ImageUpscaleWithModel at scale 1, then mask-blend in Krita. This keeps the existing upscaler plumbing.
- SCUNet is a blind real-noise denoiser. Use it as a "strong denoise" preset for high-ISO photos.

### Gaps
- No head-to-head benchmark among these 1x models was found.
- Licences of the 1x models (often CC-BY-4.0 on OpenModelDB) were not checked per model.

## Depth for depth of field (compared with Depth Anything V2 small)

### Takeaway
Depth Anything 3 is now native in ComfyUI core. DA3-Small and DA3-Base are Apache-2.0; Large and Giant are CC BY-NC. DA3-Small/Base are a licence-safe swap for DA2-small. For bokeh edges, Depth Pro claims better boundary recall than DA2 and Marigold, but has an Apple licence and is heavier. There are many lens-blur nodes; JH-PixelPro Depth: Lens Blur and RealisticBokeh simulate a real circle of confusion.

### Cited Findings
- ComfyUI natively supports DA3. Nodes: LoadDA3Model, DA3Inference, DA3Render (depth, confidence or sky mask). Checkpoints `depth_anything_3_small/base/mono_large/metric_large.safetensors` go in `models/geometry_estimation/`. Small and Base give confidence plus a camera decoder; Mono-Large and Metric-Large give a sky mask. — [docs.comfy.org DA3](https://docs.comfy.org/tutorials/utility/depth-anything-3), [DA3Inference](https://docs.comfy.org/built-in-nodes/DA3Inference.md)
- DA3-Small and DA3-Base are Apache-2.0. DA3-Large, Giant and Nested Giant-Large are CC BY-NC 4.0. The -1.1 retrained checkpoints are preferred, and the originals are deprecated. — [HF DA3-BASE card](https://huggingface.co/depth-anything/DA3-BASE/blob/main/README.md), [HF da3-giant](https://huggingface.co/depth-anything/da3-giant), [DA3 README](https://raw.githubusercontent.com/ByteDance-Seed/Depth-Anything-3/main/README.md)
- Depth Pro reports boundary recall clearly above Depth Anything v2 and Marigold on fine structures (hair, fur, vegetation). — [arXiv 2410.02073](https://arxiv.org/abs/2410.02073)
- MoGe-2 argues that DA2 looks sharp in 2D but sacrifices geometric accuracy, and that Depth Pro is sharper but still weaker geometrically. — [arXiv 2507.02546](https://arxiv.org/html/2507.02546v1)
- Depth Pro uses Apple's own licence for code and weights; check before commercial use (secondary source). — [Ultralytics blog](https://www.ultralytics.com/it/blog/best-depth-estimation-models)
- Lens-blur nodes: JHPixelProDepthLensBlur (disc kernel circle of confusion, can run its own depth model); Virtuoso "Lens Blur with Depth Map" (bokeh shapes, heavy); Radiance Depth of Field (halos with noisy depth); ComfyUI-RealisticBokeh "Realistic Bokeh / Depth of Field (advanced)" (f-stop, focal length, focus distance, per-pixel circle of confusion); Majoor Image Ops Defocus (aperture shapes); NKD Lens Blur (click to focus); ProPostDepthMapBlur. — [comfy.icu JH](https://comfy.icu/node/JHPixelProDepthLensBlur), [Virtuoso](https://comfy.icu/node/LensBlurDepth), [Radiance](https://www.runcomfy.com/comfyui-nodes/radiance/radiance-depth-of-field), [RealisticBokeh](https://comfy.icu/node/RealisticBokehDOF), [Majoor](https://comfy.icu/node/ImageOpsDefocus), [NKD](https://comfy.icu/node/NKDLensBlurNode), [ProPost](https://www.runcomfy.com/comfyui-nodes/comfyui-propost/ProPostDepthMapBlur)

### Inferences
- Upgrade path: DA2-small, then DA3-Base through the core nodes (no custom node, Apache-2.0, and it adds a sky mask only on Large, which is NC). Small/Base should fit 6 GB easily (assumption based on the DA2 small/base sizes; no VRAM figure was published in the docs).
- Bokeh halos come more from the depth edge than the blur kernel. Refine the depth with a guided filter or the subject mask before the blur, whichever depth model is used.

### Gaps
- Licences and ComfyUI nodes for Lotus, Marigold and Video Depth Anything were not found in this session.
- Depth Pro VRAM at 1536 px and the state of its ComfyUI wrapper: not verified.
- No VRAM numbers for DA3 variants.

## Geometry: horizon and vertical correction (no current feature)

### Takeaway
GeoCalib (ETH/Microsoft, ECCV 2024) is the best fit. It estimates gravity (roll, pitch) and focal length from a single image, takes priors, and already has a ComfyUI wrapper (ComfyUI-PanoTools). Line-based alternatives exist as nodes (JH-PixelPro Auto: Upright with LSD, Arch Forge straightener). Straightening is then a rotation (roll) plus a rotation-only homography (pitch), which Krita can apply as a transform.

### Cited Findings
- GeoCalib (github.com/cvg/GeoCalib): `pip install -e .`, Python 3.9+. `model.calibrate(image)` returns `camera` (intrinsics) and `gravity`. It supports pinhole, simple_radial and simple_divisional models, takes gravity or focal priors, and has `weights="distorted"` for lens distortion. Training code is in the separate siclib. — [GitHub cvg/GeoCalib](https://github.com/cvg/GeoCalib), [arXiv 2409.06704](https://arxiv.org/pdf/2409.06704), [HF Space](https://huggingface.co/spaces/veichta/GeoCalib/blob/main/README.md)
- Perspective Fields (CVPR 2023): per-pixel up-vector and latitude. ParamNet derives roll, pitch, FoV and principal point. — [project page](https://jinlinyi.github.io/PerspectiveFields), [CVPR paper](https://openaccess.thecvf.com/content/CVPR2023/papers/Jin_Perspective_Fields_for_Single_Image_Camera_Calibration_CVPR_2023_paper.pdf)
- ComfyUI-PanoTools (9nate-drake) estimates roll, pitch and vFoV from one image with GeoCalib, horizon detection or vertical-line detection (the last two "mostly untested"), and allows manual fine-tuning. — [GitHub ComfyUI-PanoTools](https://github.com/9nate-drake/ComfyUI-PanoTools)
- JHPixelProAutoUpright uses LSD line segments to level the horizon or make verticals parallel, and outputs a confidence from 0 to 1 (0 leaves the image unchanged). — [comfy.icu](https://comfy.icu/node/JHPixelProAutoUpright)
- Arch Forge has a perspective straightener that estimates roll and pitch from vertical structure and applies a rotation-only homography. — [comfy.icu Arch Forge](https://comfy.icu/extension/jilt__ArchForge)

### Inferences
- Integration: run GeoCalib in a small ComfyUI node or directly in the plugin's Python (CPU is possible for one image; assumption). Convert gravity to roll and pitch. Apply roll as a Krita rotate + crop and pitch as a perspective transform with focal length f: H = K·R·K⁻¹. Use the LSD-based Auto: Upright confidence as a fallback when GeoCalib is unsure.
- GeoCalib licence was not checked. cvg repos are often Apache-2.0 (assumption, verify).

### Gaps
- GeoCalib VRAM and runtime, its licence, and M-LSD / HAWP / DeepLSD nodes: not covered in this session.
- PanoTools maintenance status and exact node names: not verified.
