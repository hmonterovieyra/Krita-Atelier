# ComfyUI models, LoRAs and accelerators for Krita Atelier (CREATE / PAINTERS & STYLES / speed), 6 GB RTX 3060 laptop, Linux, late 2026

Baseline the plugin uses today: SDXL checkpoints with the Hyper-SDXL 8-step CFG LoRA, IP-Adapter SDXL (vit-h), ControlNet Union ProMax, and FLUX.2 Klein 4B Q4_K_M GGUF with a Qwen3 4B fp4 text encoder. A Klein edit takes about 25-35 s on this GPU.

Research budget note: about 16 tool calls. Items marked "UNVERIFIED" come from background knowledge and have no URL found in this session.

## FLUX.2 Klein: variants, steps, quants, nunchaku, caching, LoRAs, reference editing, faster edits on 6 GB

### Takeaway
Klein 4B distilled (4 steps, CFG 1, Apache 2.0) is still the right edit/generation core for 6 GB. The real speed levers are:
- the community SVDQuant INT4 (Nunchaku) build, which supports RTX 30xx through the Vitoom fork and is not official upstream;
- ComfyUI's Dynamic VRAM and async offload defaults;
- fewer reference tokens (smaller reference images).

The 9B and the 9B-KV (KV-cache) variants are faster for multi-reference editing on big GPUs, but they are non-commercial and do not fit 6 GB without heavy offload. No step-cache node (TeaCache, MagCache, EasyCache) was confirmed for FLUX.2.

### Cited Findings
**Variants, steps and speed**
- There are 4 official variants: 4B and 9B, each as Base (undistilled) and Distilled (4-step). Base is meant for fine-tuning and LoRA training; Distilled is meant for speed — [Comfy blog](https://blog.comfy.org/p/flux2-klein-4b-fast-local-image-editing)
- Steps and guidance: Distilled uses 4 steps at guidance 1.0. Base uses about 50 steps at guidance 4.0 in BFL's examples — [BFL flux2 repo](https://github.com/black-forest-labs/flux2); [eachlabs 4B vs 9B](https://www.eachlabs.ai/blog/flux-2-klein-4b-vs-9b)
- RTX 5090 timings: 4B distilled about 1.2 s (4 steps), 4B base about 17 s (50 steps), 9B distilled about 2 s, 9B base about 35 s — [Comfy blog](https://blog.comfy.org/p/flux2-klein-4b-fast-local-image-editing)
- Reference VRAM (BF16 presumably): 4B distilled 8.4 GB, 4B base 9.2 GB, 9B distilled 19.6 GB, 9B base 21.7 GB — [Comfy blog](https://blog.comfy.org/p/flux2-klein-4b-fast-local-image-editing)

**License**
- 4B is Apache 2.0, which allows commercial use. 9B is under the FLUX Non-Commercial License — [eachlabs](https://www.eachlabs.ai/blog/flux-2-klein-4b-vs-9b); [unsloth 4B GGUF card](https://huggingface.co/unsloth/FLUX.2-klein-4B-GGUF)

**Official precisions and ComfyUI templates**
- Official repos ship BF16, FP8 (`FLUX.2-klein-4b-fp8`, `FLUX.2-klein-base-4b-fp8`, ...) and NVFP4 (`FLUX.2-klein-4b-nvfp4`, ...). ComfyUI templates are `image_flux2_klein_text_to_image.json` and `image_flux2_klein_image_edit_{4b,9b}_{base,distilled}.json` — [Comfy blog](https://blog.comfy.org/p/flux2-klein-4b-fast-local-image-editing)
- NVFP4 only runs on Blackwell (RTX 50xx). RTX 30/40 must use INT4 — [tonera Nunchaku card](https://huggingface.co/tonera/FLUX.2-klein-4B-Nunchaku); [HF Nunchaku-Diffusers blog](https://huggingface.co/blog/nunchaku-diffusers)

**GGUF quants**
- Unsloth `FLUX.2-klein-4B-GGUF` (Dynamic 2.0, important layers upcast). Sizes:

  | Quant | Size |
  |---|---|
  | Q2_K | 1.83 GB |
  | Q3_K_M | 2.12 GB |
  | Q4_K_S | 2.58 GB |
  | Q4_K_M | 2.6 GB |
  | Q5_K_M | 3.07 GB |
  | Q6_K | 3.41 GB |
  | Q8_0 | 4.3 GB |
  | BF16 | 7.75 GB |

  It loads through city96 ComfyUI-GGUF — [unsloth 4B GGUF](https://huggingface.co/unsloth/FLUX.2-klein-4B-GGUF)
- 9B GGUF builds also exist — [unsloth 9B GGUF](https://huggingface.co/unsloth/FLUX.2-klein-9B-GGUF); [ChrisColeTech GGUF](https://huggingface.co/ChrisColeTech/flux2-klein-GGUF)
- Reported 8 GB timing: Klein 4B Q4_K_M at 1024², 4 steps, about 15-30 s (GPU not named) — [eastondev low-VRAM guide, citing Local AI Master](https://eastondev.com/blog/en/posts/ai/20260721-comfyui-low-vram-acceleration/)

**Nunchaku / SVDQuant**
- Upstream nunchaku has not merged FLUX.2 Klein (PR #926 still pending). Community INT4/FP4 SVDQuant weights `tonera/FLUX.2-klein-4B-Nunchaku` and `tonera/FLUX.2-klein-9B-Nunchaku` run through the Vitoom fork (`vitoom-nunchaku`, version 1.3.0.dev202606xx, PyTorch 2.11/2.12 builds). The fork is explicitly not an official MIT Han Lab release — [search summary of tonera / vitoom pages](https://huggingface.co/tonera/vitoom-nunchaku)
- ComfyUI setup: the Vitoom Nunchaku plugin needs ComfyUI ≥0.44 started with `--enable-manager`.
  - Nodes: "Vitoom Nunchaku DiT Loader" goes to KSampler, and "Vitoom Nunchaku Text Encoder" uses `svdq-int4-Qwen3-4B-text-Nunchaku.safetensors`. Editing goes through `ReferenceLatent`.
  - Use the INT4 file on RTX 30/40. Recommended settings: 4 steps, guidance 1.0.
  - LoRA support exists (`update_lora_params`, `set_lora_strength`).
  - The Docker path needs a CUDA 13.0 driver.
  - Source: [tonera 4B Nunchaku](https://huggingface.co/tonera/FLUX.2-klein-4B-Nunchaku)
- Reported gain for Klein 9B on DGX Spark: 2.5x faster and 59% less VRAM. This is vendor/forum material, not a 3060 result — [NVIDIA forum](https://forums.developer.nvidia.com/t/flux-2-klein-9b-on-dgx-spark-2-5x-faster-inference-and-59-lower-vram-with-vitoom-nunchaku/374419)
- Diffusers integrated SVDQuant W4A4 natively ("Nunchaku Lite", blog of 2026-07-23), using Klein 4B as the worked example — [HF blog](https://huggingface.co/blog/nunchaku-diffusers)
- Another 4-bit path exists: SDNQ 4-bit dynamic SVD r32 for Klein 9B (Disty0) — [HF](https://huggingface.co/Disty0/FLUX.2-klein-9B-SDNQ-4bit-dynamic-svd-r32)

**Klein 9B-KV**
- `FLUX.2-klein-9b-kv` caches the reference-image K/V at step 0 and reuses them in later steps. BFL claims up to 2.5x faster multi-reference editing and calls it "faster than 4B for multi-reference editing". It has an official ComfyUI template (`image_flux2_klein_9b_kv_image_edit`) and FP8/GGUF builds exist. License: FLUX Non-Commercial — [BFL flux2 README](https://raw.githubusercontent.com/black-forest-labs/flux2/HEAD/README.md); [Comfy workflow](https://www.comfy.org/workflows/image_flux2_klein_9b_kv_image_edit-a931b81d9641); [stablediffusiontutorials](https://www.stablediffusiontutorials.com/2026/03/flux2-klein-9b-kv.html)

**Caching nodes**
- ComfyUI-MagCache lists Wan2.1, HunyuanVideo, FLUX-dev, Flux-Kontext and Chroma (2-3x claimed). FLUX.2 is not on the list — [comfy.icu MagCache](https://comfy.icu/extension/Zehong-Ma__ComfyUI-MagCache)
- ComfyUI has a native EasyCache node and a stated goal of day-0 step-skipping support for new models. No source confirms it on FLUX.2 Klein — [Comfy blog Qwen/EasyCache](https://blog.comfy.org/p/comfyui-now-supports-qwen-image-controlnet)

**Klein LoRAs**
- Relight LoRAs:
  - "Sun Direction LoRA" for Klein 9B — [HF w3ss](https://huggingface.co/w3ss/Sun-Direction-Lora-Flux2Klein9B)
  - BFL "IC-Light V2 Relight" was reported by a capability-map page I could not open (Cloudflare Access), so treat it as unverified.
- Style LoRAs on Civitai are mostly for 9B: Arcane Style, "FLUX.2-klein-9B-FreeStyle-T" multi-style, and others — [Civitai 2371661](https://civitai.com/models/2371661); [Civitai 2343298](https://civitai.com/models/2343298)
- A small 4B LoRA set: [deverstyle/flux.2-klein-loras](https://huggingface.co/deverstyle/flux.2-klein-loras)
- Fine-tune "Flux2-Klein-9B-True-V2" (realism, July 2026), non-commercial base — [comfyui-wiki](https://comfyui-wiki.com//en/news/2026-07-01-flux2-klein-9b-true-v2-news)
- LoRA training notes from 50 runs — [Medium](https://medium.com/@calvinherbst/50-flux-2-klein-lora-training-runs-dev-and-klein-to-see-what-config-parameters-actually-matter-3196e4f64fd5)

**Reference and multi-image editing**
- Supported natively: single-reference and multi-reference, style transformation, object replacement/removal, iterative edits — [ComfyUI docs Klein](https://docs.comfy.org/tutorials/flux/flux-2-klein.md)
- Community enhancer node: ComfyUI-Flux2Klein-Enhancer — [gitee mirror](https://gitee.com/qianger88/ComfyUI-Flux2Klein-Enhancer)

### Inferences
- Klein 4B GGUF is RAM↔VRAM bound on 6 GB. The Q4_K_M DiT is 2.6 GB, and the Qwen3-4B encoder plus the VAE must also fit. Candidate speed-ups, in likely order of payoff:
  1. Keep the text encoder on CPU or cache conditioning when the prompt does not change.
  2. Downscale reference images. Reference tokens are recomputed every step in the non-KV model, per the BFL README mechanism.
  3. Try the Vitoom INT4 Nunchaku build. INT4 matmuls on Ampere should beat GGUF dequantisation, but there is no 3060 benchmark, and the fork is unofficial and may break with ComfyUI updates.
- 25-35 s per edit on a 3060 laptop sits near the reported 8 GB range (15-30 s). Large gains need Nunchaku rather than flags.
- Keep the plugin on the 4B checkpoints to keep commercial use clean. Using 9B, 9B-KV or the "True" fine-tune would put the plugin's outputs under BFL's non-commercial terms.

### Gaps
- There is no 3060 / 6 GB benchmark for Nunchaku Klein INT4, and no peak-VRAM figure.
- No official BFL sampler/scheduler recommendation was found beyond steps and guidance. ComfyUI templates are the de facto reference (UNVERIFIED: euler + the Flux2Scheduler node).
- Whether ComfyUI's native EasyCache works with FLUX.2 is unconfirmed. With only 4 steps, step-skipping caches would save little anyway (inference).
- I could not verify the "IC-Light V2 Relight" Klein LoRA or a dedicated object-removal Klein LoRA.

## Other edit models that could fit 6 GB (Qwen-Image-Edit, Kontext, OmniGen2, Step1X-Edit, BAGEL) vs Klein 4B

### Takeaway
None of the alternatives fits 6 GB comfortably:
- Qwen-Image-Edit-2511 is a 20B model. Its smallest GGUF (Q2_K) is 7.74 GB, so it would run only with heavy offload.
- FLUX.1 Kontext dev Q4_K_S is 6.8 GB (Q2_K is 4.0 GB) and is non-commercial.
- OmniGen2 is about 8 GB on disk, with 17 GB of VRAM documented.

Klein 4B remains the only edit model that is natively sized for this GPU.

### Cited Findings
**Qwen-Image-Edit-2511**
- GGUF sizes on Unsloth (Apache 2.0):

  | Quant | Size |
  |---|---|
  | Q2_K | 7.74 GB |
  | Q3_K_S | 9.27 GB |
  | Q4_K_M | 12.8 GB |
  | Q8_0 | 22.4 GB |

  Source: [unsloth Qwen-Image-Edit-2511-GGUF](https://huggingface.co/unsloth/Qwen-Image-Edit-2511-GGUF)
- Lightning LoRA `Qwen-Image-Edit-2511-Lightning-4steps-V1.0-bf16.safetensors` runs at CFG 1.0 with 4 steps — [lightx2v HF](https://huggingface.co/lightx2v/Qwen-Image-Edit-2511-Lightning); [comfy.org model page](https://comfy.org/hub/models/local/qwen-image-edit-2511-lightning-4steps-v1-0-bf16/)
- A Hugging Face discussion reports the fp8 Lightning variant broken in ComfyUI — [discussion](https://huggingface.co/lightx2v/Qwen-Image-Edit-2511-Lightning/discussions/2)
- A Nunchaku build of 2511 exists — [QuantFunc](https://huggingface.co/QuantFunc/Nunchaku-Qwen-Image-EDIT-2511)
- The only concrete VRAM report found is BF16 running on 10 GB VRAM plus 64 GB RAM — [Civitai](https://civitai.com/models/2247803/qwen-image-edit-2511)

**FLUX.1 Kontext dev**
- GGUF sizes: Q2_K 4.02 GB, Q4_K_S 6.8 GB, Q5_K_S 8.3 GB — [QuantStack](https://huggingface.co/QuantStack/FLUX.1-Kontext-dev-GGUF/tree/main)
- License: FLUX.1-dev non-commercial (UNVERIFIED in this session, but standard for FLUX.1 dev).

**FLUX.1-dev reference timing**
- Q4_K_S with `--lowvram` takes about 90-150 s per 1024² image at 20 steps on an RTX 3060 Ti 8 GB — [eastondev](https://eastondev.com/blog/en/posts/ai/20260721-comfyui-low-vram-acceleration/)
- Inference: Kontext with a turbo LoRA would still be slower than Klein 4B.

**OmniGen2**
- The file is just under 8 GB and the docs cite 17 GB of VRAM. It is faster than Kontext but weaker on consistency and text replacement — [diffusiondoodles review](https://diffusiondoodles.substack.com/p/omnigen2-unified-multimodal-model)

**Newer entrant**
- Boogu-Image-0.1 (Edit/Turbo) GGUFs exist; size and quality were not evaluated — [HF chfm](https://huggingface.co/chfm/Boogu-Image-Edit_GGUFs)

### Inferences
- Qwen-Image-Edit-2511 Q2_K with Lightning would need at least 8 GB of weights streamed through 6 GB. Expect it to be several times slower than Klein 4B, with Q2 quality loss. Not recommended for interactive Krita use.
- Kontext Q2_K/Q3 could technically run, but it is non-commercial and slower (12B, 20+ steps without a turbo LoRA). Klein 4B is newer and smaller.

### Gaps
- No VRAM or speed data was found for Step1X-Edit or BAGEL. Both are large (UNVERIFIED: about 12B and about 14B), so they likely do not fit 6 GB.
- No head-to-head quality benchmark against Klein 4B was found.

## SDXL speed LoRAs (DMD2, Lightning, Hyper, LCM, TCD, PCM): quality and img2img/inpaint

### Takeaway
DMD2 4-step is the strongest-documented SDXL distillation (it matches the teacher's FID). The plugin's current Hyper-SDXL 8-step CFG LoRA is reasonable because it keeps CFG and negative prompts. For img2img and inpaint, every 4-step LoRA loses quality versus 50 steps. No source compares them head-to-head on img2img, so testing locally with a fixed seed and denoise is required.

### Cited Findings
- DMD2: the 4-step SDXL generator reaches FID 19.32 vs 19.36 for the 100-step teacher. The LoRA file is `dmd2_sdxl_4step_lora_fp16.safetensors` — [DMD2 paper](https://arxiv.org/html/2405.14867v2); [tianweiy/DMD2 HF](https://huggingface.co/tianweiy/DMD2/blob/main/README.md?code=true); [GitHub](https://github.com/tianweiy/DMD2)
- TurboFill (CVPR 2025) used the HyperSD LoRA for inpainting because DMD2 only ships an SDXL LoRA. It found that 4-step LoRA-accelerated inpainting shows "a significant performance drop" vs 50 steps — [TurboFill supplement](https://openaccess.thecvf.com/content/CVPR2025/supplemental/Xie_TurboFill_Adapting_Few-step_CVPR_2025_supplemental.pdf)
- SDXL-Lightning: ByteDance says the full UNet gives the best quality, while the LoRA trades quality for portability to other bases — [ByteDance HF](https://huggingface.co/ByteDance/SDXL-Lightning)
- Run a distillation LoRA at its trained step count; 4-step LoRAs at 20 steps get worse — [ucstrategies guide](https://ucstrategies.com/news/sdxl-lightning-speed-benchmarks-4-step-setup-lora-guide-2026/)
- An informal Hyper vs Lightning poll had 113 votes and no clear winner — [Fooocus discussion](https://github.com/lllyasviel/Fooocus/discussions/2813)

### Inferences
- Swapping Hyper 8-step CFG for DMD2 4-step (LCM sampler, CFG 1) would roughly halve UNet time but remove negative prompts and CFG-dependent IP-Adapter strength. Offer it as a "fast draft" preset rather than a default.
- For CREATE text-to-image speed, DMD2 is the best candidate. For inpaint and high-denoise img2img, keep Hyper 8-step.

### Gaps
- I found no 2025-2026 sources on TCD, PCM or LCM-LoRA status. They are effectively superseded by DMD2/Hyper (UNVERIFIED).
- There are no 3060 timings for SDXL speed LoRAs.

## Style transfer: best local approach for "paint this photo in the style of painter X"

### Takeaway
Two practical paths fit 6 GB:
- **(a)** Klein 4B multi-reference edit: photo as image 1, a painting by X as image 2, prompt "Change image 1 to match the style of image 2". This is Apache 2.0 and already in the stack.
- **(b)** SDXL with IP-Adapter style-only block injection plus ControlNet (lineart/depth from Union ProMax) to keep the composition.

Note that ComfyUI_IPAdapter_plus has been maintenance-only since April 2025. Klein-native style LoRAs are mostly 9B (non-commercial).

### Cited Findings
- The Klein edit supports "style transforms" and multi-reference composition. A documented example prompt is "Change image 1 to match the style of image 2" — [ComfyUI docs](https://docs.comfy.org/tutorials/flux/flux-2-klein.md); [scrapbox Klein notes](https://scrapbox.io/work4ai/🦊Flux.2 (klein))
- RunComfy's unified Klein workflow has content and style references feeding separate conditioning blended in a subgraph — [RunComfy](https://www.runcomfy.com/comfyui-workflows/flux2-klein-4b-9b-in-comfyui-unified-high-speed-workflow)
- The Civitai "Style Transfer Prompter" uses a local VLM (QwenVL) to produce style-only prompts from a reference, then runs the Klein 9B edit. This mirrors the plugin's Ollama approach — [Civitai 2742491](https://civitai.com/models/2742491)
- ComfyUI_IPAdapter_plus: on 2025-04-14 the author set the repo to "maintenance only" mode — [GitHub cubiq](https://github.com/cubiq/ComfyUI_IPAdapter_plus)
- Style-oriented 4B/9B Klein LoRAs: see the Klein LoRA findings in the first section.

### Inferences
- Recommended plugin design for PAINTERS & STYLES:
  - **Klein path (preferred for "restyle this photo"):** Klein 4B edit with 1-2 curated public-domain reference paintings per painter, plus an LLM-written style description (palette, brushwork, era). It keeps the subject well and needs no extra model.
  - **SDXL path (preferred for "create new in style X"):** painters checkpoint, plus IP-Adapter "style transfer" weight type (the InstantStyle-style block injection, from memory), plus optional artist LoRA.
- Commercial caveat: painter references should be public-domain works, and Klein 9B style LoRAs are off-limits for commercial outputs.

### Gaps
- I did not verify 2026 status for StyleShot, CSGO, FLUX.1 Redux or InstantStyle. These are 2024-era projects and are likely unmaintained (UNVERIFIED).
- I did not research SDXL artist-style LoRA collections (Civitai). No sourced list.
- No IP-Adapter equivalent for FLUX.2 Klein was found. The reference-latent edit fills that role.

## General accelerators on RTX 30xx under Linux

### Takeaway
ComfyUI now enables async offload and pinned memory by default (Dec 2025) and Dynamic VRAM by default (Mar 2026) on NVIDIA Linux. On a 6 GB card that is the biggest free win, and `--lowvram` is now ignored while Dynamic VRAM is active.

SageAttention 2 supports Ampere, but there is no 3060 benchmark. fp16 accumulation and fp8 matmul mostly target Ada/Blackwell.

### Cited Findings
**ComfyUI built-in memory features**
- Async offload and pinned memory have been on by default for NVIDIA since December. Async offload can be disabled with `--disable-async-offload` — [Comfy blog NVIDIA optimizations](https://blog.comfy.org/p/new-comfyui-optimizations-for-nvidia)
- Dynamic VRAM was merged on 2026-02-01 (`--fast dynamic_vram`) and became default on master around March 2026, for NVIDIA on Windows and Linux. It loads weights by pointer — [Comfy blog Dynamic VRAM](https://blog.comfy.org/p/dynamic-vram-in-comfyui-saving-local); [Gigazine](https://gigazine.net/gsc_news/en/20260401-comfyui-dynamic-vram)
- `--lowvram` is ignored when Dynamic VRAM is active — [promptzone 8GB guide](https://www.promptzone.com/tara_suzuki/how-to-run-flux-on-8gb-vram-in-2026-the-gguf-low-vram-guide-46k8)
- `--fast-disk` prefers disk-backed offload on fast NVMe — [command-line docs (3rd-party mirror)](https://www.mintlify.com/Comfy-Org/ComfyUI/configuration/command-line-args)

**`--fast` options**
- `--fast fp16_accumulation fp8_matrix_mult` selects individual optimisations. Bare `--fast` is experimental and can degrade quality — [command-line docs mirror](https://www.mintlify.com/Comfy-Org/ComfyUI/configuration/command-line-args); [PR #6453](https://github.com/Comfy-Org/ComfyUI/pull/6453)

**SageAttention**
- SageAttention 2: RTX 30xx is listed as fully supported (PyTorch ≥2.4, CUDA ≥12.4). Measured speedups were published for RTX 3090/4090 but not the 3060 — [SageAttention README mirror](https://huggingface.co/nguyendinhduyvlog/comfyui-bundle/blob/main/SageAttention/README.md)
- SageAttention can silently fall back to PyTorch attention, so verify it is actually active — [NVIDIA forum](https://forums.developer.nvidia.com/t/sage-attention-in-comfyui/350220)
- SageAttention2++ fp16-accumulator speedups are kernel-level FP8 results — [arXiv 2505.21136](https://arxiv.org/pdf/2505.21136v3)

**Other reported gains (not 3060-specific)**
- xformers/SDP: 20-30% less VRAM and 5-20% faster.
- Tiled VAE at 512 tiles drops a 2048² decode from about 8 GB to about 1 GB.
- `--preview-method none` saves about 0.5-1 GB.
- Source: [eastondev](https://eastondev.com/blog/en/posts/ai/20260721-comfyui-low-vram-acceleration/)

### Inferences
- **For the plugin:**
  1. Require a recent ComfyUI so Dynamic VRAM and async offload are active.
  2. Install SageAttention 2 on Linux (Triton is available) and launch with `--use-sage-attention`.
  3. Disable live previews, or use the cheap latent2rgb preview.
  4. Use tiled VAE decode for anything above 1024².
- torch.compile on a 6 GB laptop has long first-run compile times, and recompiles whenever resolution or LoRA changes. That is likely net-negative for an interactive Krita plugin.
- fp16_accumulation may help on Ampere fp16 matmuls but can affect quality. Treat it as an A/B experiment.
- Linux makes Triton/Sage/Nunchaku installs easier than on Windows.

### Gaps
- No RTX 3060 (laptop) end-to-end numbers were found for SageAttention, torch.compile or fp16_accumulation. Local A/B measurement is required.
- CUDA graphs and TensorRT for 2026 ComfyUI were not researched.
