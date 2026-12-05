# Quantized image generation/edit models other than SDXL and FLUX.2 Klein for a 6 GB ComfyUI setup (2025-2026)

Scope note: research done 2026-12-05 with web sources only. Nothing was run on the target GPU (RTX 3060 laptop, 6 GB). "Runs on 6 GB" below means a cited source says so. Where the only evidence is file size, the claim is marked as an inference. Items the earlier report (`reports/Modelos ComfyUI para Krita Atelier.md`) already covered (Qwen-Image-Edit-2511 Q2_K = 7.74 GB, Kontext Q4_K_S = 6.8 GB, OmniGen2 17 GB, Insert Anything, Klein Nunchaku) are only repeated where there is new evidence.

## Ranked shortlist (summary for the report writer)

| Rank | Model | Quantized files (URL) | Size per quant | Licence | 6 GB evidence | Steps / speed | ComfyUI support | Best plugin feature |
|---|---|---|---|---|---|---|---|---|
| 1 | **Z-Image-Turbo** (Tongyi, 6B, released 2025-11-26) | GGUF: [jayn7/Z-Image-Turbo-GGUF](https://huggingface.co/jayn7/Z-Image-Turbo-GGUF), [unsloth/Z-Image-Turbo-GGUF](https://hg.istephan-squireso.workers.dev/unsloth/Z-Image-Turbo-GGUF), [leejet/Z-Image-GGUF](https://shzhoutlhf.pages.dev/leejet/Z-Image-GGUF); Nunchaku INT4: [nunchaku-ai/nunchaku-z-image-turbo](https://huggingface.co/nunchaku-ai/nunchaku-z-image-turbo) | Q4_K_M 4.98 GB (one repo); Q3_K_S used for 6 GB; INT4 r32/r128/r256 sizes not found | Apache-2.0 | Yes: user guide on 6 GB (RTX 3060) with Q3_K_S plus Qwen3-4B Q4_K_M encoder, ~15 s per 1024² image | 8 DiT passes (8-10 steps), CFG 1 | Native, plus ComfyUI-GGUF; Nunchaku via ComfyUI-nunchaku ≥ v1.1.0 | Text-to-image (photo realism, portraits, landscapes), **img2img restyle with a real denoise knob**, "back to photo" |
| 2 | **Qwen-Image-Edit-2509** Nunchaku INT4 + Lightning 4/8-step | [nunchaku-tech/nunchaku-qwen-image-edit-2509](https://huggingface.co/nunchaku-tech/nunchaku-qwen-image-edit-2509) | sizes not listed; one project reports ~12.7 GB checkpoint | Apache-2.0 | Indirect: ComfyUI-nunchaku async offload cuts Qwen-Image transformer VRAM "to as little as 3 GiB"; no user report on 6 GB found | 4 or 8 steps (Lightning) | ComfyUI-nunchaku (custom node) | Instruction edits: add/remove/replace objects, wardrobe, expression, multi-reference |
| 3 | **Qwen-Image-2.1** (7B, generation + edit in one checkpoint, 2026-09-20) | [unsloth/Qwen-Image-2.1-GGUF](https://huggingface.co/unsloth/Qwen-Image-2.1-GGUF), [leejet/Qwen-Image-2.1-GGUF](https://huggingface.co/leejet/Qwen-Image-2.1-GGUF), [Comfy-Org/Qwen-Image-2.1](https://huggingface.co/Comfy-Org/Qwen-Image-2.1) | Q2_K 2.47, Q3_K_M 3.17, Q4_K_M 4.20, Q5_K_M 5.39, Q6_K 6.27, Q8_0 7.64 GB; text encoder Qwen3-VL 8B (w4a8 6.31 GB, Q4 GGUF ~5.2 GB) | **Non-commercial** (Qwen Research License) | Partial: Q3_K_M/Q2_K "6-8 GB with visible quality loss"; Q4_K_M tested on RTX 4060 Laptop (8 GB); Unsloth says FP8 runs on 6 GB with offload, "<2x slower" | Default 40 steps (ComfyUI template 25); no Lightning yet | Native ComfyUI | Edits with up to 10 references, **RGBA output** (object/cutout insertion), 2K output |
| 4 | **Chroma1-HD / Chroma1-Flash** (8.9B FLUX.1-schnell derivative) | [silveroxides/Chroma1-HD-GGUF](https://huggingface.co/silveroxides/Chroma1-HD-GGUF), [QuantStack/Chroma1-Flash-GGUF](https://huggingface.co/QuantStack/Chroma1-Flash-GGUF/blob/main/README.md) | Q4_K_S transformer 5.1 GB; T5-XXL fp16 9.1 GB (must go to RAM or be quantized) | Apache-2.0 | None found; inference from sizes | Flash: low-step, CFG baked in | ComfyUI-GGUF + native Chroma | Text-to-image painterly/illustration styles, uncensored anatomy |
| 5 | **FLUX.1 Kontext dev** Nunchaku INT4 | [mit-han-lab/nunchaku-flux.1-kontext-dev](https://huggingface.co/mit-han-lab/nunchaku-flux.1-kontext-dev) | not found | **Non-commercial** (FLUX.1 dev) | None found for 6 GB; GGUF said to start at 8 GB | ~3x faster than BF16 on RTX 30 (general Nunchaku claim) | ComfyUI-nunchaku ≥ v0.3.3 | Instruction edits; mostly superseded by Klein 4B for this plugin |
| 6 | **Anima** (anime/illustration, 2026) | not found | not found | **Non-commercial** (CircleStone) model; images usable commercially | Guide says "6-8 GB is enough" | Turbo variant exists | not found | Anime / comic style creation |
| — | Not viable on 6 GB: LongCat-Image-Edit (~17-19 GB even with CPU offload), Boogu-Image 0.1 (12 GB min), HiDream-I1 (16-24 GB), SD3.5 Large (12-16 GB), FireRed-Image-Edit-1.1 (size unverified, ~30 GB full pipeline), MiniMax H3-Image (64B) | | | | | | | |

## Which of these really run on 6 GB (with evidence from users) and how fast per image at ~1 MP?

### Takeaway
Only **Z-Image-Turbo** has a concrete user report on a 6 GB card at 1024²: about 15 s per image with a Q3_K_S GGUF (one other guide estimates 30-70 s on an RTX 2060 6 GB). Qwen-Image-Edit (20B) via Nunchaku and Qwen-Image-2.1 (7B) via low-bit GGUF are plausible on 6 GB only through heavy offload to system RAM, and no user on 6 GB reports a time for them. Chroma, Kontext and the rest have no 6 GB evidence.

### Cited Findings
- Z-Image-Turbo 6 GB recipe: UNet `z_image_turbo-q3_k_s.gguf`, text encoder `qwen3-4b-q4_k_m.gguf`, `ae.safetensors` VAE, 1024×1024, 8-10 steps, CFG 1.0, euler/simple, batch 1, "~15 sec per image on 6GB"; workflow tied to an RTX 3060; published 2026-02-01, updated 2026-10-29 — [civarchive guide](https://civarchive.com/articles/25600/z-image-turbo-6b-on-6gb-gpu-settings-workflow-source-for-beginners)
- A second estimate for Z-Image GGUF: 30-70 s on an RTX 2060 6 GB at 1024 px; ~15 s claimed elsewhere; a May 2026 test on a GTX 1060 6 GB says batch generation is not practical on 6 GB — [DEV guide](https://dev.to/gary_yan_86eb77d35e0070f5/z-image-turbo-quantized-complete-guide-to-running-professional-ai-image-generation-on-low-vram-gpus-45fb); [DEV guide 2](https://dev.to/ryan_n_a9ec3d0a1a357a89/z-image-gguf-practical-guide-unlock-top-tier-ai-art-with-consumer-gpus-beginner-version-45lc); [GTX 1060 guide](https://t.me/s/rStableDiffusion/62295)
- Z-Image-Turbo Q4_K_M is 4.98 GB in one repo; a GitHub workflow for <8 GB uses Q3_K_M — [search summary of jayn7/martin-rizzo repos](https://github.com/martin-rizzo/AmazingZImageWorkflow); [jayn7](https://huggingface.co/jayn7/Z-Image-Turbo-GGUF)
- Official Z-Image README: Turbo released 2025-11-26, 8 NFEs, no CFG, "fits within 16G VRAM consumer devices"; stable-diffusion.cpp claims Z-Image runs on 4 GB — [Tongyi-MAI/Z-Image](https://github.com/Tongyi-MAI/Z-Image)
- ComfyUI-nunchaku v1.0.0 (2025-09-04): Qwen-Image asynchronous offloading "cutting Transformer VRAM usage to as little as 3 GiB"; v1.1.0 (2025-12-26) adds 4-bit Z-Image-Turbo; v1.2.0 (2026-01-12) improves Z-Image speed 20-30%, adds native-node LoRA support and INT4 on RTX 20 series — [ComfyUI-nunchaku](https://github.com/nunchaku-tech/ComfyUI-nunchaku)
- Nunchaku Z-Image offload parameter raises NotImplementedError (so Z-Image INT4 has no offload path) — [DeepWiki](https://deepwiki.com/nunchaku-ai/nunchaku/4.4-z-image-models)
- Qwen-Image-Edit-2509 4-bit Lightning described as working in an 8 GB environment — [comfyui-wiki news 2025-09-26](https://comfyui-wiki.com/en/news/2025-09-26-nunchaku-4bit-lightning-qwen-image-edit-2509-models-released)
- Qwen-Image-Edit GGUF Q4 files are about 11.9-13.1 GB; guides expect 60-180 s per image at 8 GB with Q2/Q3 — [QuantStack/Qwen-Image-Edit-GGUF](https://huggingface.co/QuantStack/Qwen-Image-Edit-GGUF/tree/main); [DEV Qwen-Image-2512 guide](https://dev.to/gary_yan_86eb77d35e0070f5/qwen-image-2512-gguf-complete-guide-to-running-ai-image-generation-on-consumer-hardware-1l6c)
- Qwen-Image-Edit-2511 local guide: RTX 3060 12 GB minimum; FP8 + Lightning LoRA "Slow, but it runs" — [lilting.ch](https://lilting.ch/en/articles/qwen-image-edit-2511-local-specs)
- Qwen-Image-2.1 VRAM table (article estimates at 1024²): Q4_K_M 8 GB (community-tested on RTX 4060 Laptop), Q3_K_M/Q2_K 6-8 GB with visible quality loss; Unsloth: FP8 on 6 GB with offloading, "<2x slower"; no measured speeds — [codersera](https://codersera.com/blog/how-to-run-qwen-image-2-1-locally-2026/)
- Qwen-Image-2.1 on a DGX Spark: 54 s per 1024² at 40 steps, 31.6 GB — [NVIDIA forum](https://forums.developer.nvidia.com/t/qwen-image-2-1-on-dgx-spark-54-s-per-1024-image-40-steps-31-6-gb-and-a-fix-for-the-pink-vertical-line/384774.md)
- Chroma1-HD Q4_K_S transformer 5.1 GB plus 9.1 GB fp16 T5-XXL; users put T5 (FP16 or Q8 GGUF) in RAM — [Chroma1-HD-iOS bundle](https://huggingface.co/jc-builds/Chroma1-HD-iOS); [localaimaster guide](https://localaimaster.com/blog/chroma-local-guide)
- A 2026 VRAM guide puts Chroma at ~12 GB fp8, Z-Image at 12-16 GB, Qwen-Image GGUF 12-16 GB, Kontext GGUF 8 GB, HiDream 16-24 GB, SD3.5 Medium 8-10 GB, and lists only Anima as fitting 6-8 GB — [tutorial3d](https://www.tutorial3d.it/en/ai-artificial-intelligence/comfyui-image-models-guide/) (note: this conflicts with the user reports for Z-Image on 6 GB; the guide does not account for GGUF Q3/offload)
- LongCat-Image-Edit custom node: ~24 GB+ standard, ~17-19 GB with CPU offload; BF16 file is native in ComfyUI; Turbo GGUF credited to vantagewithai but not confirmed — [comfy.icu extension](https://comfy.icu/extension/sooxt98__comfyui_longcat_image); [runcomfy](https://www.runcomfy.com/comfyui-workflows/longcat-image-edit-turbo-in-comfyui-8-step-fast-photo-editing); [vantagewithai/longcat-image-gguf](https://huggingface.co/vantagewithai/longcat-image-gguf)

### Inferences
- Z-Image-Turbo Q3_K_S/Q4_K_M is the only new model that should give a Klein-like turnaround (15-30 s) on the 3060 laptop. It has the same text encoder family as Klein 4B (Qwen3-4B), so the plugin's existing encoder GGUF can probably be shared (check the exact file the plugin uses).
- Qwen-Image-Edit (20B) on 6 GB means the transformer streams from RAM every step. Even with Lightning 4 steps, expect well above a minute per edit (inferred from the 60-180 s figures for 8 GB). 32 GB system RAM is a hard requirement there, and 64 GB is safer when the encoder (Qwen2.5-VL 7B) and the model are both cached.
- Qwen-Image-2.1 Q4_K_M (4.2 GB) plus a Qwen3-VL 8B encoder (≥5.2 GB) cannot coexist in 6 GB, so ComfyUI must swap the encoder out between encode and sample. That is workable but adds seconds per job.

### Gaps
- No user report times Qwen-Image-Edit (any version), Qwen-Image-2.1, Chroma or Kontext on an actual 6 GB card at 1 MP.
- Nunchaku INT4 file sizes for Z-Image-Turbo and Qwen-Image-Edit-2509 were not listed on their pages.
- Whether Nunchaku's 3 GiB async offload applies to the Edit variants in ComfyUI (it is documented for Qwen-Image) was not confirmed.

## Which give the best instruction-based editing at this budget, and which have an edit strength / partial denoise that works?

### Takeaway
For instruction edits on 6 GB, the realistic contenders are **Qwen-Image-Edit-2509 Nunchaku Lightning** (slow, Apache-2.0) and **Qwen-Image-2.1** (one model for generation and editing, RGBA output, but non-commercial). Neither has a documented "edit strength" knob. The model with a documented, working partial denoise is **Z-Image-Turbo img2img**: restyle at about 0.30-0.38, polish at 0.18-0.25. That makes it the best fit for the plugin's "repaint in style X with controllable strength" gap, which Klein cannot fill.

### Cited Findings
- Z-Image-Turbo img2img: strength 0.30-0.38 for restyle, 0.18-0.25 for polish, seed locked; 0.35 used in an example; at 0.18-0.22 "a smarter filter" that keeps geometry. This is vendor-blog evidence (WaveSpeed) — [WaveSpeed](https://wavespeed.ai/blog/posts/blog-z-image-turbo-img2img-strength-denoise)
- Diffusers ships `ZImageImg2ImgPipeline`; Replicate's Z-Image-Turbo img2img uses strength 0-1, default 0.6; a GGUF-loader custom node "Z-Image img2img" exists; a GGUF img2img ComfyUI workflow was published 2025-12-13 — [Diffusers docs](https://huggingface.co/docs/diffusers/main/en/api/pipelines/z_image); [Replicate](https://replicate.com/prunaai/z-image-turbo-img2img/versions/7142e836070262fece6f2c4356aec87e9aec27bf31c65ef6b3983e0153e9518c/api); [comfy.icu ZImageImg2Img](https://comfy.icu/node/ZImageImg2Img); [kombitz](https://www.kombitz.com/2025/12/13/image-to-image-workflow-for-z-image-turbo-gguf-in-comfyui/)
- Z-Image-Edit and Z-Image-Omni-Base are still "To be released" on the official README (Z-Image base came out 2026-01-27, 50 steps) — [Tongyi-MAI/Z-Image](https://github.com/Tongyi-MAI/Z-Image)
- Qwen-Image-Edit-2509 Nunchaku files: INT4/FP4 at rank 32 and 128; Lightning 4-step and 8-step (251115 release and v2.0); Apache-2.0; news dated 2025-09-24, 2025-09-25, 2025-11-15 — [nunchaku-tech/nunchaku-qwen-image-edit-2509](https://huggingface.co/nunchaku-tech/nunchaku-qwen-image-edit-2509)
- Qwen-Image-Edit-2511 has community Nunchaku builds (QuantFunc, with separate RTX 30/40 Lightning 4-step files) but no official nunchaku-tech release; ComfyUI-nunchaku news does not mention 2511 — [QuantFunc](https://huggingface.co/QuantFunc/Nunchaku-Qwen-Image-EDIT-2511); [ComfyUI-nunchaku](https://github.com/nunchaku-tech/ComfyUI-nunchaku)
- Qwen-Image-2.1: 7B, one checkpoint for generation and editing, up to 10 reference images, RGBA output with a real alpha channel, native 2048², native in ComfyUI since 2026-09-20 (template `image_qwen_image_2_1_image_edit`) — [Comfy blog](https://blog.comfy.org/p/qwen-image-21-in-comfyui-open-weight)
- Qwen-Image-2.1 licence: "Qwen Research License Agreement", "FOR NON-COMMERCIAL PURPOSES ONLY"; vendor benchmark 60.28 vs Nano Banana 2.0 59.82 (Qwen's own bench) — [codersera](https://codersera.com/blog/how-to-run-qwen-image-2-1-locally-2026/)
- FireRed-Image-Edit-1.1 is Apache-2.0 with GGUF builds, but the only VRAM figure is ~30 GB for the full pipeline — [vantagewithai GGUF](https://huggingface.co/vantagewithai/FireRed-Image-Edit-1.1-GGUF); [immers.cloud](https://en.immers.cloud/ai/FireRedTeam/FireRed-Image-Edit-1.1/)
- Other 2026 edit releases noticed but not evaluated: JoyAI image edit GGUF on Civitai, Boogu-Image 0.1 (10B, Apache-2.0, June 2026, 12 GB min with offload, Turbo 3-4 steps) — [Civitai JoyAI](https://civitai.com/models/2558028/rebels-joyai-image-edit-gguf); [tutorial3d](https://www.tutorial3d.it/en/ai-artificial-intelligence/comfyui-image-models-guide/)

### Inferences
- In ComfyUI, any flow-matching edit model sampled through a standard KSampler can take a VAE-encoded latent with denoise < 1. So a "partial edit" for Qwen-Image-Edit (reference image as conditioning plus the same image as the starting latent at denoise 0.5-0.8) should be technically possible. No source documents its quality; it must be tested.
- The most practical design for the plugin's strength slider is a two-model split: Klein 4B keeps full instruction edits, and Z-Image-Turbo img2img (denoise 0.2-0.5) handles "repaint in style X at N%", optionally with Klein's output as the init image so the slider blends between the photo and Klein's full restyle.
- Qwen-Image-2.1's RGBA output is the closest thing found to a native "generate an object with transparency to integrate" feature, but its licence rules it out for a commercial plugin.

### Gaps
- No source compares instruction-edit quality of Qwen-Image-Edit-2509/2511 vs Klein 4B at matched VRAM.
- No measured results for Qwen-Image-Edit with denoise < 1.
- No date or weights for Z-Image-Edit; it may still be unreleased as of December 2026.

## Which are better than Klein 4B for keeping identity, style transfer, realism or anatomy?

### Takeaway
The evidence is weak and mostly indirect. Z-Image-Turbo is widely cited for photo realism (it ranked #1 among open models on Artificial Analysis in December 2025), so it is the best candidate for "back to photo", portraits and landscapes. Qwen-Image-Edit is the strongest open instruction editor for multi-reference identity, but on 6 GB it is slow. No head-to-head against Klein 4B was found.

### Cited Findings
- Z-Image-Turbo ranked 8th overall and #1 open-source on the Artificial Analysis text-to-image leaderboard (2025-12-08) — [Tongyi-MAI/Z-Image](https://github.com/Tongyi-MAI/Z-Image)
- Qwen-Image-Edit-2511 is described by a community author as clearly better than 2509 and close to Nano Banana Pro (opinion, not a benchmark) — [DEV, Furkan Gözükara](https://dev.to/furkangozukara/qwen-image-edit-2511-free-and-open-source-crushes-qwen-image-edit-2509-and-challenges-nano-banana-5bam)
- Chroma is Apache-2.0 and a FLUX.1-schnell derivative; Q8 is close to BF16, "Q4 is where you start noticing", Q2 is "an emergency" — [localaimaster](https://localaimaster.com/blog/chroma-local-guide); [tutorial3d](https://www.tutorial3d.it/en/ai-artificial-intelligence/comfyui-image-models-guide/)
- Kontext dev is under the FLUX.1 [dev] Non-Commercial licence — [tutorial3d](https://www.tutorial3d.it/en/ai-artificial-intelligence/comfyui-image-models-guide/)

### Inferences
- Realism/"back to photo": Z-Image-Turbo img2img at about 0.25-0.4 over a Klein or SDXL result is the most promising upgrade over RealVisXL. It is a 6B model with a Qwen3-4B encoder, so it should follow prompts better than SDXL.
- Anatomy/hands: no evidence that any of these beats Klein for fixing limbs. Z-Image img2img at low denoise inside an Inpaint Crop region is worth a test.
- Style transfer of named painters: Chroma (uncensored, broad art training per community) and Z-Image could replace PaintersCheckpoint for generation. Neither takes a reference image natively the way Klein does.

### Gaps
- No published identity-preservation metric (e.g. face similarity) comparing Klein 4B, Qwen-Image-Edit and Kontext.
- No evidence on anthropomorphic "humanize animals" quality for any candidate.

## What ComfyUI tooling (ComfyUI-GGUF, ComfyUI-nunchaku, MultiGPU/DisTorch offload, block swap) makes them fit, and what are the costs?

### Takeaway
GGUF (city96 ComfyUI-GGUF, or leejet's fork for Qwen-Image-2.1) plus ComfyUI's own dynamic offload is enough for Z-Image-Turbo and Qwen-Image-2.1. ComfyUI-nunchaku ≥ v1.2.0 adds INT4 Z-Image-Turbo (no offload) and INT4 Qwen-Image(-Edit) with async offload down to ~3 GiB. The cost is speed (offloaded steps run at PCIe/RAM bandwidth) and system RAM. No source was found that pairs MultiGPU/DisTorch with these models on 6 GB.

### Cited Findings
- ComfyUI-GGUF is the required node for Z-Image GGUF; GGUF example workflows exist on HF — [felipedpm](https://huggingface.co/felipedpm/z-image-turbo-GGUF-confyui); [jayn7 workflow](https://huggingface.co/jayn7/Z-Image-Turbo-GGUF/blob/main/example_workflow.json)
- Qwen-Image-2.1 GGUF uses the leejet ComfyUI-GGUF fork; the ComfyUI KV cache node can store the cache as int8 (about half) or int4 (about a quarter, roughly double per-step error) — [codersera](https://codersera.com/blog/how-to-run-qwen-image-2-1-locally-2026/); [leejet/ComfyUI-GGUF](https://github.com/leejet/ComfyUI-GGUF)
- Nunchaku INT4 is for pre-Blackwell GPUs; NVFP4 only for RTX 50; rank 32 is faster, rank 128 better quality; Z-Image FP4 beats INT4 at the same rank, rank 256 INT4-only — [nunchaku-qwen-image-edit-2509](https://huggingface.co/nunchaku-tech/nunchaku-qwen-image-edit-2509); [DeepWiki Z-Image](https://deepwiki.com/nunchaku-ai/nunchaku/4.4-z-image-models)
- Nunchaku Z-Image needs the "Nunchaku Z-Image DiT Loader" node — [Civitai Z-Image quantizations](https://civitai.com/models/2169712/z-image-turbo-quantizations)
- Users report CUDA out-of-memory issues with Nunchaku Qwen even with offload — [Apatero troubleshooting](https://www.apatero.com/blog/nunchaku-qwen-issues-fixes-troubleshooting-2025)
- Chroma on low VRAM: T5-XXL as FP8/Q8 GGUF kept in RAM — [localaimaster](https://localaimaster.com/blog/chroma-local-guide)
- Nunchaku INT4 is about 3x faster than BF16 on RTX 30 (generic hardware table, not Kontext-specific) — [DeepWiki hardware](https://deepwiki.com/nunchaku-ai/nunchaku/2.2-hardware-requirements)

### Inferences
- With 32 GB system RAM: Z-Image-Turbo (≈5 GB model + ≈2.5 GB encoder) and Qwen-Image-2.1 Q3/Q4 (≈3-4 GB + ≈5 GB encoder) fit comfortably. Qwen-Image-Edit Nunchaku (≈12.7 GB) plus a Qwen2.5-VL 7B encoder plus Klein still cached will push 32 GB. Recommend 48-64 GB, or unload Klein before switching.
- Mixing Nunchaku and GGUF nodes in one ComfyUI install adds a compiled wheel dependency (torch/CUDA-version locked). That is a maintenance risk for a free plugin that auto-installs nodes.

### Gaps
- No measured cost of DisTorch/MultiGPU or block swap for these models on 6 GB.
- No Nunchaku timing on an RTX 3060 for any of these models.

## Feature mapping and test ideas

| Plugin feature | Candidate that may beat today's model | Why | Short test idea |
|---|---|---|---|
| Repaint in painter/popular styles with a **strength slider** | Z-Image-Turbo img2img (GGUF Q4_K_M or Q3_K_S) | Documented denoise 0.18-0.38 behaviour; Klein has no partial repaint | Same photo, prompts "Pixar 3D render", "crayon drawing", "Minecraft voxel"; denoise 0.2/0.35/0.5/0.7, fixed seed; compare structure kept vs Klein full restyle and SDXL img2img |
| "Back to photo" realism | Z-Image-Turbo img2img 0.25-0.4 | #1 open model on AA leaderboard (Dec 2025); strong photo prior | Run on 10 cartoon/painted inputs, compare with RealVisXL img2img at matched denoise |
| Text-to-image portraits/landscapes | Z-Image-Turbo t2i, 8 steps | Faster than SDXL 25-30 steps at similar or better realism (inferred) | Time 1024² on 3060 Q3_K_S vs Q4_K_M; blind A/B against RealVisXL V5 |
| Comic/anime styles | Anima (non-commercial), Chroma Flash GGUF (Apache-2.0) | Style-specialised; Chroma fully open | Check that Chroma Q4 + T5 in RAM finishes under 60 s; compare with Nova Anime XL |
| Remove/replace/add objects, wardrobe, expression edits | Qwen-Image-Edit-2509 Nunchaku INT4 r32 Lightning 4-step (Apache-2.0) | Strongest open instruction editor that has a 6 GB path via 3 GiB offload | Measure s/edit and peak RAM on 3060 + 32 GB; compare 10 edits against Klein 4B for identity and prompt adherence |
| Integrate objects / cutouts with alpha | Qwen-Image-2.1 RGBA output (non-commercial only) | Native alpha channel | Only if the user accepts the non-commercial licence: Q3_K_M + w4a8 encoder, time one 1024² edit |
| Faces / identity | none proven better than Klein + BFS | No head-to-head evidence | — |
| Outpaint / background replace | Z-Image-Turbo inpaint via Inpaint Crop + DifferentialDiffusion (inferred) | Real denoise control | Outpaint 256 px border at denoise 1.0 vs Klein; check seam |

Licence flags: non-commercial = Qwen-Image-2.1, FLUX.1 Kontext dev, Anima (model weights), Klein 9B (from earlier report). Commercial-safe = Z-Image-Turbo/Z-Image (Apache-2.0), Qwen-Image-Edit-2509 Nunchaku (Apache-2.0), Chroma (Apache-2.0), FireRed-Image-Edit (Apache-2.0, too big), Boogu-Image (Apache-2.0, too big), HiDream (MIT, too big), SD3.5 (Stability Community, free under $1M revenue).

Not researched in depth for lack of budget (no 6 GB evidence surfaced in searches): SANA/SANA-Sprint, Lumina-Image 2.0 / Neta Lumina (2.6B, Apache-2.0, described as lightweight), OmniGen2 (already covered), Step1X-Edit, BAGEL, HunyuanImage 2.1/3, Wan 2.2 5B for stills, Ovis-U1, Kandinsky 5, PixArt-Sigma, Playground. SANA-Sprint and Lumina 2.0 are small enough to deserve a follow-up check.
