# Faces, upscaling, restoration and VLMs for Krita Atelier (6 GB, local, free) — research notes 2026-12-05

Scope note: the earlier report `reports/Modelos ComfyUI para Krita Atelier.md` already covers HyperSwap/ReSwapper in ReActor, BFS head LoRA for Klein 4B, PuLID-Flux (alpha), GPEN/RestoreFormer++ as CodeFormer alternatives, Nomos2 DAT2/RealPLKSR, NomosWebPhoto, 1x DeNoise/DeJPG, FBCNN, SCUNet, SeedVR2 3B GGUF Q4_K_M (custom node), KleinTiledUpscaler and SUPIR (<10 GB, ruled out). These notes add only new evidence. 15 tool calls were used; no claim was tested on the target GPU.

## Face swap / identity and face restore

### Takeaway
Within ReActor, the cheapest upgrade is the restore stage and a model A/B rather than a new swapper: ReActor 0.7.x supports HyperSwap 1a/1b/1c, ReSwapper 128/256 and GFPGAN 1.3/1.4, GPEN 512/1024/2048 and RestoreFormer++, and its own author still rates inswapper highest on identity. The only new identity route found for Klein is "PuLID Flux2" (v0.4.0, MIT tag, Klein weights v1/v2), which is unproven but the most stack-coherent candidate. Every InsightFace-derived swapper (inswapper, likely HyperSwap) is non-commercial.

### Cited Findings
- ReActor latest is 0.7.2 BETA3; swap models: inswapper_128, ReSwapper 128/256, HyperSwap 1a/1b/1c 256; restorers: GFPGAN 1.3/1.4, CodeFormer, GPEN 512/1024/2048, RestoreFormer++; `ReActorFaceBoost` restores and scales the swapped face before pasting; `ReActorMaskHelper` (since 0.5.0) uses face_yolov8m + SAM vit_b/vit_l for occlusion masks — [ReActor GitHub](https://github.com/Gourieff/ComfyUI-ReActor)
- ReActor author: "Inswapper still has the best similarity" (0.5.2); 0.7.0 moved to a new ReActor Core without InsightFace and the author reports slightly higher face-embedding similarity but says it is hard to tell if results are better — [ReActor GitHub](https://github.com/Gourieff/ComfyUI-ReActor)
- ReActor credits table marks inswapper_128, buffalo_l and CodeFormer as non-commercial; plugin code GPL-3.0 — [ReActor GitHub](https://github.com/Gourieff/ComfyUI-ReActor)
- HyperSwap variant guidance (third-party opinions, not benchmarks): 1a fastest, 1b balanced, 1c highest fidelity; another guide recommends 1b "best quality in most cases; use without face enhancer" — [search summary of FaceFusion/HyperSwap pages](https://huggingface.co/prstyaDev/FaceFusion-Face-Swap-Hyperswap); [MorphStream README](https://huggingface.co/latark/MorphStream/blob/main/README.md)
- HyperSwap licence is contradictory: one re-host says non-commercial/research (InsightFace components); MorphStream re-host lists MIT; upstream FaceFusion model terms described as OpenRAIL-AS/ResearchRAIL. Official terms not retrieved — [MorphStream README](https://huggingface.co/latark/MorphStream/blob/main/README.md); [facefusion models-3.3.0](https://www.huggingface.co/facefusion/models-3.3.0/tree/main); [wavespeed overview 2026](https://wavespeed.ai/blog/posts/open-source-face-swap-software/)
- PuLID Flux2: "Consistent identity for FLUX.2 (Klein & Dev)", v0.4.0, files `pulid_flux2_klein_v1/v2.safetensors` in `models/pulid/`, node repo iFayens/ComfyUI-PuLID-Flux2, licence tag MIT (PuLID Apache-2.0; uses InsightFace embeddings + EVA-CLIP), strength 1.0 normal / 1.4 recommended; no file sizes, VRAM, metrics or example images in the card; Klein parameter size (4B vs 9B) not stated — [HF Pulid-Flux2](https://huggingface.co/Shivammesh26/Pulid-Flux2)
- Community Klein workflows claim one-photo character consistency via reference-latent injection (claim, no benchmark) — [wizdroid workflows](https://huggingface.co/wizdroid/comfyui-workflows)
- A Klein face-swap checkpoint exists only for 9B (non-commercial FLUX licence, too large) — [search result: Klein 9B Blitz](https://huggingface.co/kkangnom/FLUX.2-klein-9B-Blitz-ComfyUI)
- Face restore evidence: on CelebA-Test GPEN LPIPS 0.3667 / FID 45.42 vs GFPGAN 0.3646 / 42.62 — [arXiv 2312.15736](https://arxiv.org/pdf/2312.15736)
- CodeFormer++ (Oct 2025) says GFPGAN and CodeFormer tend to generate artificial spectacles and VQFR/RestoreFormer++/DAEFR hallucinate features — [arXiv 2510.04410](https://arxiv.org/pdf/2510.04410)
- Practitioner guidance: GFPGAN to keep likeness, CodeFormer for very bad faces — [Replicate guide](https://replicate.com/guides/upscaling-images/gfpgan-and-codeformer); CodeFormer "more detail, sometimes less identity fidelity" — [Upsampler 2025](https://upsampler.com/blog/ai-face-restoration-models-comparison)

### Inferences
- Ranked actions for the plugin's Face swap / Restore features:
  1. Expose restorer choice (GFPGAN 1.4 default for "keep likeness", CodeFormer w≈0.5–0.7 for heavily degraded faces, GPEN-1024 for large faces) plus a visibility/blend slider; zero new VRAM (~<0.5 GB each, assumption). Test: 10 portraits, ArcFace cosine similarity to source + visual check of spectacles/teeth artifacts.
  2. A/B HyperSwap 1b vs 1c vs inswapper_128 with FaceBoost on/off; measure identity cosine and time per face. Test: same 10 pairs, report mean cosine and seconds.
  3. Try PuLID Flux2 Klein v2 on Klein 4B GGUF at strength 1.0/1.4 as a "re-generate face consistent with lighting" mode, after confirming it loads with the 4B model and fits with EVA-CLIP (~0.8–1 GB extra, assumption). Test: 5 identities × 3 prompts, identity cosine vs BFS LoRA.
- Use `ReActorMaskHelper` to fix occluded swaps (hands/hair over face) instead of custom masking code.
- Commercial-safe mode should disable inswapper, CodeFormer and probably HyperSwap; GFPGAN 1.4 (Apache-2.0, assumption from training knowledge, not verified here) and GPEN would remain.

### Gaps
- No source found on InfiniteYou, ACE++ or "Klein face LoRAs" for 4B in 2025-2026 within budget.
- No 2025 head-to-head benchmark of HyperSwap 1b vs 1c vs inswapper; no official HyperSwap licence text retrieved.
- PuLID Flux2 VRAM, size and 4B compatibility unverified; GFPGAN/GPEN licences not re-verified.
- DiffBIR-face / Impact "FaceDetailer" with Klein not researched in depth.

## Upscale (6 GB)

### Takeaway
SeedVR2 is now native in ComfyUI (PR #14424, Apache-2.0) with an FP8 3B checkpoint of 3.4 GB plus 0.5 GB VAE and INT8 image-upscale templates, which makes it a realistic "generative photo upscale" option on 6 GB without the third-party GGUF node; it still needs local timing. For fast deterministic upscale, no 2025 photo model clearly beats the Nomos/RealWebPhoto set already recommended; 4x-UltraSharpV2 (2025-05-23) is the notable new general model.

### Cited Findings
- Native SeedVR2: files `seedvr2_3b_fp16` 6.8 GB, `seedvr2_3b_fp8_e4m3fn` 3.4 GB, `seedvr2_7b_fp8` 8.2 GB, shared VAE 0.5 GB; INT8, MXFP8, NVFP4 and "sharp" variants listed; FP8/INT8 ≈ half the VRAM of FP16; NVFP4 runs anywhere but only accelerates on FP4 GPUs; image-upscale workflows for 3B INT8 and 7B INT8; licence Apache 2.0; added via PR #14424 — [Comfy docs SeedVR2](https://docs.comfy.org/tutorials/utility/seedvr2.md)
- 6 GB evidence for SeedVR2 GGUF is anecdotal: 3–10 min per 480p clip on an RTX 4050 6 GB — [TheLocalLab Patreon](https://www.patreon.com/TheLocalLab/posts/free-seedvr2-ai-141334892); 3B Q4_K_M GGUF 1.91 GB — [mirror](https://huggingface.co/carzy99921/SeedVR2-models)
- OpenModelDB: RealPLKSR = higher quality/slower, MoSR = faster/lower quality, both in Sharp/Soft — [OpenModelDB](https://openmodeldb.info)
- 4x-UltraSharpV2, dated 2025-05-23, general-purpose; its Lite version uses RealPLKSR instead of DAT2 — [OpenModelDB UltraSharpV2](https://openmodeldb.info/models/4x-UltraSharpV2)
- 4xRealWebPhoto_v4_dat2 (Apr 2024, stronger noise) and 4xRealWebPhoto_v3_atd ("recommended to try out", handles jpg/webp, noise, lens blur) — [Phhofm releases](https://github.com/Phhofm/models/releases/4xRealWebPhoto_v4_dat2)
- RealPLKSR also shipped as ONNX by darktable (photo editor adopting it) — [darktable-org/upscale-realplksr-onnx](https://huggingface.co/darktable-org/upscale-realplksr-onnx)
- PMRF upscaler advertised at 3.3 GB VRAM (vendor marketing) — [RunComfy PMRF](https://www.runcomfy.com/comfyui-workflows/comfyui-pmrf-low-vram-upscaler-ultra-fast-image-enhancer)

### Inferences
- Ranked: (1) native SeedVR2 3B FP8/INT8 as "Upscale — generative (slow)" for photos, with tiled VAE and `--reserve-vram`; test 3 photos 512→2048, record peak VRAM, seconds, and compare with Nomos2 DAT2 on face/texture crops. (2) 4x-UltraSharpV2 / UltraSharpV2 Lite as the illustration/general default; test on 5 illustrations vs OmniSR. (3) Keep RealPLKSR as "fast photo", DAT2/ATD as "quality photo".
- Photos: RealWebPhoto/Nomos (DAT2/ATD/RealPLKSR) and SeedVR2. Illustrations: UltraSharpV2 (general, assumption it suits art); generative tile with Klein for both.
- darktable's adoption suggests RealPLKSR ONNX could even run outside ComfyUI via onnxruntime in Krita's Python (assumption).

### Gaps
- No 2025-2026 benchmark ranking RealPLKSR vs DAT2 vs ATD found; SeedVR2 native on 6 GB not timed by any source; SUPIR-lightning and Flux tiled upscale not newly evaluated; UltraSharpV2 licence not checked.

## Denoise / deblur / JPEG / old-photo restoration and colourization

### Takeaway
Colourization is a clean gap to fill: DDColor (Apache-2.0 per one source, ModelScope checkpoint ~912 MB) has several ComfyUI wrappers, though they are old (2024) and Comfy publishes an official "restore old photos" workflow. Diffusion restorers that fit are DiffBIR (fp16, 8 GB claim) and HYPIR (SD2.1 LoRA, non-commercial); neither is proven at 6 GB.

### Cited Findings
- DDColor wrappers: hay86 (512 input, `ddcolor_paper_tiny.pth`, last updated 2024) — [comfy.icu D_DDColor](https://comfy.icu/node/D_DDColor); kijai/ComfyUI-DDColor (`DDColor_Colorize`, updated 2024-05-21) — [RunComfy](https://www.runcomfy.com/comfyui-nodes/ComfyUI-DDColor/DDColor_Colorize)
- Pipeline "Bringing-Old-Photos-Back-to-Life for scratches → DDColor colour → upscale"; nodes Jun 2025; DDColor ModelScope checkpoint ~912 MB Apache 2.0; flags CodeFormer as non-commercial — [localaimaster](https://localaimaster.com/blog/restore-old-photos-locally)
- Official Comfy "Restore old photos" workflow exists on comfy.org hub (contents not read) — [comfy.org workflow](https://comfy.org/workflows/use-cases/restore-old-photos/)
- DiffBIR ComfyUI port: fp16 inference, "now it can run on an 8GB GPU" — [ComfyUI-DiffBIR](https://gitee.com/dxal0001/ComfyUI-DiffBIR)
- HYPIR: SD2.1 + `HYPIR_sd2.pth` LoRA, 1–8× upscale then restore, tiled (patch_size/stride for OOM), 2× of a 3544² scan in ~135 s on RTX 6000 96 GB, upstream "non-commercial use only"; Comfyui-HYPIR updated 2025-08-03 — [comfy.icu HYPIR](https://comfy.icu/extension/EricRollei__HYPIR-ComfyUI); [RunComfy HYPIR](https://www.runcomfy.com/comfyui-nodes/Comfyui-HYPIR)
- SUPIR VRAM claims conflict (12 GB+ vs 8 GB preset) — [Apatero](https://www.apatero.com/blog/supir-image-restoration-upscaling-comfyui-guide-2025); [comfy.icu workflow](https://comfy.icu/models/524740/ComfyUI-SUPIR-Upscale-Workflow)

### Inferences
- Ranked: (1) New "Old photo" feature: scratch repair (BOPBTL or Klein inpaint with the plugin's mask) → DDColor tiny/large → GFPGAN on faces → Nomos upscale. DDColor is small (<1 GB) and deterministic. Test: 5 scanned B/W photos, compare DDColor vs Klein "colorize this photo" prompt for skin and sky realism and time. (2) DiffBIR as experimental restorer only if 6 GB works with tiles. (3) HYPIR only for personal use (NC).
- Keep the already-recommended 1x DeJPG/DeNoise/SCUNet/FBCNN for deterministic denoise; nothing newer surfaced. NAFNet/Restormer deblur nodes were not found in this pass.

### Gaps
- NAFNet, Restormer deblur ComfyUI nodes, BOPBTL licence and DDColor wrapper maintenance in 2025-2026 not verified; no 6 GB measurement of DiffBIR.

## Vision-language models replacing gemma3:4b (~4–6 GB)

### Takeaway
A dated Ollama benchmark (PhotoPrism, 2026-08-08, RTX 4060 8 GB) shows that gemma3:4b is no longer the best small option: `qwen3.5:4b` (3.4 GB, vision+tools+thinking) has the best label coverage and is faster, `qwen3-vl:4b-instruct` (3.3 GB) is best when asked for a fixed number of labels, and `gemma4:e2b` and `minicpm-v4.6:1b` are the fastest captioners. Avoid reasoning/thinking builds for interactive use.

### Cited Findings
- Benchmark setup: Ollama 0.32.6, 4096 ctx, 16 images at 720 px, RTX 4060 8 GB, 2026-08-08 — [PhotoPrism model comparison](https://docs.photoprism.app/developer-guide/vision/model-comparison/)
- Built-in label prompt coverage/p50: qwen3.5:4b 88% / 2.5 s (3.4 GB); gemma4 e4b 84% / 2.6 s (9.6 GB); minicpm-v4.5:8b 84% / 4.5 s (6.1 GB); gemma4:e2b 81% / 2.2 s (7.2 GB); gemma3:4b 81% / 3.0 s (3.3 GB); qwen3-vl:4b-instruct 75% / 2.4 s; qwen2.5vl:7b 56% — [PhotoPrism](https://docs.photoprism.app/developer-guide/vision/model-comparison/)
- With a stated label count: qwen3-vl:4b-instruct 97% / 5.2 s; gemma3:4b 91% / 8.3 s; qwen3.5:4b 91% / 5.0 s — [PhotoPrism](https://docs.photoprism.app/developer-guide/vision/model-comparison/)
- Captions p50: minicpm-v4.6:1b 0.6 s; gemma4:e2b 0.7 s; qwen3.5:4b 0.9 s; qwen3-vl:4b-instruct 1.2 s; gemma3:4b 1.4 s; qwen3-vl:4b reasoning 6.4 s — [PhotoPrism](https://docs.photoprism.app/developer-guide/vision/model-comparison/)
- PhotoPrism recommends qwen3.5:4b for labels, gemma4:e2b for captions, avoids qwen3-vl reasoning build and qwen2.5vl:7b; notes Gemma 4 mislabels uncommon wildlife and no self-hosted model met the non-English bar — [PhotoPrism](https://docs.photoprism.app/developer-guide/vision/model-comparison/)
- Ollama library lists Gemma 4 (vision, tools, thinking, audio; e2b/e4b/26b/31b) and Qwen 3.5 (vision, tools, thinking; 0.8b–122b) — [Ollama search](https://registry.ollama.ai/search)
- Qwen3.5 4B: vision input and reasoning, LM Studio lists ~4 GB minimum memory — [LM Studio qwen3.5-4b](https://lmstudio.ai/models/qwen/qwen3.5-4b)

### Inferences
- Ranked: (1) `qwen3.5:4b` as the drop-in replacement for describing the picture and detecting style/medium (same ~3.4 GB as gemma3:4b, faster, better coverage); disable thinking for latency. (2) `qwen3-vl:4b-instruct` when the plugin asks for a fixed list (e.g. "return 5 style tags"). (3) `minicpm-v4.6:1b` (1.6 GB) as a "lite" fallback that can coexist with ComfyUI in 6 GB. gemma4:e2b's 7.2 GB footprint in that table exceeds 6 GB (possibly unquantized tag; check a smaller quant).
- Test idea: 30 plugin images (paintings in known media, photos), ask each model for medium/style/subject in JSON; score exact medium accuracy, JSON validity, latency, and Spanish output quality (the plugin is bilingual; benchmark warns non-English is weak).
- Prompt rewriting/expansion: the same Qwen3.5 4B text model can replace gemma3 for rewriting; no dedicated prompt-expansion model was researched.
- VRAM contention: unload Ollama model (`keep_alive: 0`) before ComfyUI jobs on 6 GB (assumption).

### Gaps
- Moondream 3, Gemma 3n and Qwen2.5-VL 3B not covered by the benchmark; no art-medium/style-specific evaluation found; Ollama licence terms per model (Qwen/Gemma) not re-checked.

## Companion apps and techniques worth borrowing

### Takeaway
Krita AI Diffusion (Acly) is the closest peer: 1.47.0 added FLUX.2 Klein and Z-Image Turbo, and 1.53.0 (reported 2026-08-22) adds region-aware segmentation control and int4 quantization; its graph patterns are the most transferable. darktable adopting RealPLKSR ONNX shows a no-ComfyUI upscale path.

### Cited Findings
- Krita AI Diffusion 1.53.0 reported 2026-08-22: region-aware segmentation control, int4 quantization, EU AI Act measures (for its cloud service) — [LinuxCompatible](https://www.linuxcompatible.org/story/krita-ai-diffusion-1530-adds-int4-quantization-eu-ai-act-compliance-and-semantic-segmentation-control/); [PromptQuorum review](https://www.promptquorum.com/power-local-llm/krita-ai-diffusion-review)
- 1.47.0 added Flux 2 Klein and Z-Image Turbo; 1.49.1 fixed a Klein refine bug — [newreleases v1.47.0](https://newreleases.io/project/github/Acly/krita-ai-diffusion/release/v1.47.0)
- darktable ships RealPLKSR as ONNX — [HF darktable-org](https://huggingface.co/darktable-org/upscale-realplksr-onnx)

### Inferences
- Read Acly's int4 path (likely Nunchaku/SVDQuant, unverified) and segmentation-region code before building Klein INT4 support; reuse his upscale-tiling graph patterns.
- chaiNNer, Upscayl and IOPaint were not researched this pass; Upscayl/chaiNNer mainly reuse OpenModelDB models already listed.

### Gaps
- Krita AI Diffusion's exact upscale/face features in 1.53 not confirmed from the GitHub changelog; chaiNNer/Upscayl/IOPaint 2025-2026 changes not checked.
