# FLUX.2 Klein LoRAs, edit-strength techniques and newer edit models for Krita Atelier (6 GB, local)

Method note: Civitai figures come from the public Civitai API (`/api/v1/models`, `/api/v1/models/{id}`), queried 2026-12-05. "dl" means downloads and "th" means thumbs-up. Civitai does not show an SPDX licence. It only shows `allowCommercialUse` flags, and for Klein 4B LoRAs the base model licence is Apache-2.0. Nothing below was tested on the 6 GB GPU. The earlier report (`reports/Modelos ComfyUI para Krita Atelier.md`) already covers these, which are not repeated except where there is new evidence: fal object-remove LoRA, BFS head swap, deverstyle set, Klein 4B Nunchaku, KleinTiledUpscaler, Qwen-2511/Kontext/OmniGen2 VRAM.

## Q1. Which Klein 4B (or 9B) LoRAs exist per plugin feature, and which are rated well?

### Takeaway
Very few dedicated **edit** LoRAs for Klein 4B are well rated. The best evidenced are the Anatomy fixer slider, the Apache-2.0 fal/eric-venti-seeds family (relight, outpaint, zoom), Image Blend Fusion (integration of pasted objects), AniEdit (a multi-task edit fine-tune that includes "anthropomorphize") and several style LoRAs with Klein 4B versions, including Disney Mid-Century, Simpson Style, Colored Pencil and Art Nouveau. Most of the strongest realism, detail, consistency and upscaler LoRAs exist **only for 9B**, which is non-commercial and does not fit 6 GB comfortably.

### Cited Findings

**Anatomy / limbs (feature: fix badly drawn limbs, general quality)**
- **Klein Anatomy / Quality Fixer** (civitai 2324991). The 4B file is `klein4B_slider_anatomy.safetensors` (11 MB, published 2026-01-21). Model stats: 29,670 dl, 681 th, 0 thumbs-down. It is a concept slider: "negative weights have the effect of a negative stable-diffusion prompt". The author recommends weight 2.0 for minor glitches, because it "mostly keeps the seed intact", and 3.0 for more prominent artifacts. The 4B version is "only anatomy". The author also says "I never managed to generate good quality images without the LoRA" on 4B and that 4B behaves similarly to the 9B version. Commercial flags: Image/Rent/Sell allowed. — [Civitai 2324991](https://civitai.com/models/2324991)
- "Asian Portrait Realism – [Limb Restoration]" exists only for Klein 9B (civitai 2804720, 299 dl, 2026-07-25). — [Civitai 2804720](https://civitai.com/models/2804720)

**Integrating a pasted object (feature: Integrate with light/shadows)**
- **Image Blend Fusion Edit** (civitai 2548669). The 4B file is `fusion4b.safetensors` (88 MB, 2026-04-24). Model stats: 5,634 dl, 435 th. Trigger: "Blend the <object> into the image seamlessly". Suggested strength for Klein is 0.8–1.0. The intended input is "a single image that already has a roughly cutout image of objects… make it blend seamlessly into backgrounds". It was inspired by Qwen-Edit-2511 Image Fusion. — [Civitai 2548669](https://civitai.com/models/2548669)

**Relighting (feature: relight)**
- **Sun-Direction-Lora-Flux2Klein4B** (eric-venti-seeds) is Apache-2.0 and made for Klein 4B distilled at 4 steps. Its setup is image 1 = an overcast version of the photo and image 2 = a light-reference ball. The prompt is "match the sun direction from the reference" and the suggested scale is 1.5. — [HF collection lalalalalaa](https://huggingface.co/lalalalalaa/flux2-klein-edit-loras); [original repo](https://huggingface.co/eric-venti-seeds/Sun-Direction-Lora-Flux2Klein4B)
- These relight-style LoRAs are 9B only: Cinematic Dark Lighting (2477155, 4,483 dl), K-Slider: Light control (2569079, 4,230 dl), Cinematic Gobo Shadows (2830511), Klein Chiaroscuro Slider (2327604) and Klein Glow Slider (2329155). The Civitai API search for "relight" returned 0 LoRAs. — [Civitai API query](https://civitai.com/api/v1/models?types=LORA&query=light&baseModels=Flux.2%20Klein%204B&baseModels=Flux.2%20Klein%209B)

**Object removal (feature: remove)**
- **New evidence against the fal object-remove LoRA** recommended earlier: the curator of an Apache-2.0 Klein 4B LoRA pack excluded it "because it removed the marked area rather than the object at 4 steps". — [HF lalalalalaa](https://huggingface.co/lalalalalaa/flux2-klein-edit-loras)
- **SimpleRemover** is 9B only (civitai 2672947, 79 MB, 2026-06-03, 544 dl, 40 th). Its trigger is "remove black masked areas and naturally continue the original texture underneath without changing the scene". — [Civitai 2672947](https://civitai.com/models/2672947)

**Outpaint / zoom (possible new features)**
- **fal/flux-2-klein-4B-outpaint-lora** fills a pure green (#00FF00) border. Its prompt is "Fill the green spaces according to the image.", with scale 1.1 and Apache-2.0. The search summary says it targets the base model, but the lalalalalaa pack uses it on distilled at 4 steps. — [HF fal outpaint](https://huggingface.co/fal/flux-2-klein-4B-outpaint-lora); [HF lalalalalaa](https://huggingface.co/lalalalalaa/flux2-klein-edit-loras)
- **fal/flux-2-klein-4B-zoom-lora** zooms into a red rectangle ("Zoom into the red highlighted area.", scale 1.1, Apache-2.0). — [HF lalalalalaa](https://huggingface.co/lalalalalaa/flux2-klein-edit-loras)
- nomadoor/flux-2-klein-4B-360-erp-outpaint-lora does 360° panorama outpaint on base 4B. — [HF nomadoor](https://huggingface.co/nomadoor/flux-2-klein-4B-360-erp-outpaint-lora)

**Consistency / identity keeping (all edits)**
- **Consistance Edit LoRA** (lrzjason) is Apache-2.0 and has 207 likes. The latest file is `f2k_9B_lcs_consist_20260415.safetensors` (Klein 9B), and it is also offered for Qwen Edit. The author's advice is to use more strength when more consistency is needed and less if the LoRA blocks the edit. — [HF lrzjason](https://huggingface.co/lrzjason/Consistance_Edit_Lora)
- A Klein 4B port, "keep/", exists in an MLX pack at scale 0.6 with the description "Keeps detail, colour, and structure that aren't being edited". It comes via xocialize's mirror `consistence-edit-FLUX.2-klein-4B-lora`. — [HF lalalalalaa](https://huggingface.co/lalalalalaa/flux2-klein-edit-loras); [xocialize mirror](https://huggingface.co/xocialize/consistence-edit-FLUX.2-klein-4B-lora)
- "Flux 2 Klein – Character Consistency LoRA" (civitai 2988766, 9B, 76 MB, 2026-10-06, 1,100 dl) recommends strength 1.6 on Base 9B at 50 steps and 2.4 on other Klein models. — [Civitai 2988766](https://civitai.com/models/2988766)

**Multi-task edit fine-tune, including anthropomorphize (features: humanize, style, expression, hair)**
- **AniEdit (Flux 2 Klein)** (civitai 2332320). The 4B file is `AniEdit-Klein.safetensors` (705 MB, 2026-01-23). Model stats: 3,680 dl, 133 th. It is "a comprehensive finetune of Flux.2-Klein 4B/9B, that works on distilled versions". Listed tasks are art style transfer with up to 4 reference images, real life to anime, clothes, pose, expression, hairstyle, pupils, composing two subjects, "convert to 3d model" and "anthropomorphize". The dataset has 1,500 pairs and "CONTAINS NSFW". The 9B v2 doubled the dataset. It is anime-oriented. — [Civitai 2332320](https://civitai.com/models/2332320)
- "Anthropomorphic" (civitai 969452, 4,918 dl, 355 th) is a **text-to-image** concept for Krea2/Anima/ZImage/Klein 9B, with the trigger "Anthropomorphic, cinematic setting, [Animal] dressed as…". The earlier API listing tagged it as 4B, but the detail page shows only a Klein 9B version. This matches the plugin's finding that it did not help editing. — [Civitai 969452](https://civitai.com/models/969452)

**Expression (feature: expression edits)**
- **Flux2 Klein face expression transfer** (civitai 2363566). The 4B file is `fefk4002.safetensors` (88 MB, 2026-02-04). Model stats: 1,137 dl, 72 th. Trigger: "transfer character face expression in image1 with character face expression in image2". It is mainly trained on illustrations and is "not very good at transfers between realistic images and illustrations". — [Civitai 2363566](https://civitai.com/models/2363566)
- These are 9B only: K-Slider Expression control (2622447, 6,042 dl) and Facial Expression Helper (2608778). — [Civitai API](https://civitai.com/api/v1/models?types=LORA&query=expression&baseModels=Flux.2%20Klein%204B&baseModels=Flux.2%20Klein%209B)

**Slider LoRAs on 4B (feature: wardrobe/hair/body edits with a degree)**
- **Slider-LoRA for Klein4B** (civitai 2416150, 5,141 dl, 96 th) has People, Hair (22 MB, 2026-03-19), Colorful (44 MB) and Weight versions. Weights are typically ±5. The author suspended the 4B series for low demand, and the version note says "Do not use it for any commercial activities". — [Civitai 2416150](https://civitai.com/models/2416150)

**Photorealism / "Back to photo"**
- Klein 4B options:
  - Realistic Skin & Face – Professional photography (1426727): 34,136 dl, 1,324 th, 88 MB.
  - HighQuality (2436859): 19,311 dl, 896 th.
  - Ultra Real – Amateur Selfies (2233658): 10,856 dl.
  - Real Skin (Less Synthetic) (2534398): 7,887 dl, 368 MB.
  - A tiny anime→real character LoRA, `flux-2-klein-4b动漫转写实A2RChar` (2734474): 366 dl, 2026-06-27, oriented to "young girls" only.
  
  Source: [Civitai API, 4B most downloaded](https://civitai.com/api/v1/models?types=LORA&baseModels=Flux.2%20Klein%204B&sort=Most%20Downloaded&limit=100)
- The strongest realism/real-ify edit LoRAs are 9B only:
  - **Klein Realistic / Comic Slider** (2332534, 20 MB). Negative weight makes comic → photorealistic, and the author's example uses −4 with an empty prompt.
  - Anime Girl Turned into Real Person (2349471, 4,316 dl).
  - Anime to real cosplay (2465332).
  - UltraReal (2462105, 61,425 dl).
  
  Source: [Civitai 2332534](https://civitai.com/models/2332534)

**Styles with a Klein 4B version (feature: popular-style / painter repaint)**

| LoRA | Civitai ID | Stats | Notes |
|---|---|---|---|
| Hyperdetailed Colored Pencil | 1155749 | 49,373 dl / 3,589 th | Closest match to "crayons" |
| 80s Fantasy Movie | 789313 | 48,555 dl | |
| Dark Ghibli Fairytales | 1349631 | 28,594 dl | |
| D-ART | 213206 | 23,524 dl / 4,121 th | |
| Art Nouveau | 562604 | 17,049 dl | |
| Impressionism | 545264 | 14,908 dl | |
| Ars MidJourney Watercolor | 551903 | 15,424 dl | |
| Octane Render | 1883576 | 16,581 dl | A "3D/Pixar-like" render look |
| **Disney Mid-Century Animation** | 2001580 | 7,061 dl / 545 th | `DisneyMidCenturyKlein4B_000005000.safetensors`, 88 MB, 2026-03-19, trigger "Disney Mid-Century Animation"; trained on a 100% synthetic dataset |
| Simpson Style | 2128972 | 3,658 dl | 4B 88 MB, trigger "Simpson Style" |
| Gamebook illustration | 1954397 | | |
| Minimalist vector art | 658816 | | |
| Zen Ink Wash Sumi-e | 647926 | | |
| British Claymation | 2294777 | 1,930 dl | 4B 22 MB |
| Edo Era Anime | 572988 | | |

  Source: [Civitai API](https://civitai.com/api/v1/models?types=LORA&baseModels=Flux.2%20Klein%204B&sort=Most%20Downloaded&limit=100); [Civitai 2001580](https://civitai.com/models/2001580); [Civitai 2128972](https://civitai.com/models/2128972)
- Gaps by style: the Civitai search found **no Pixar, Minecraft, LEGO or crayon LoRA for Klein 4B**. Minecraft/voxel exists only for 9B: "Cube World (Minecraft RTX/Voxel Style)" (1822718, 20 MB) and "MCSC Minecraft Skin Creator" (2504687). Comic LoRAs are all 9B (Psionix 90s Comic, Retro comic PULPKHOR, Ibanez). — [Civitai API minecraft query](https://civitai.com/api/v1/models?types=LORA&query=minecraft&baseModels=Flux.2%20Klein%204B&baseModels=Flux.2%20Klein%209B)
- A negative quality signal from a creator: the Disney Golden Age author says "Flux K 4B is really difficult to work with not recommended just stick to 9B". That page now has no 4B file, only 9B/ZIT/Illustrious/MiniMax. — [Civitai 1913233](https://civitai.com/models/1913233)
- "Flux Klein illustration style transfer" (2344427) is 9B only (1,228 dl). "Style > People's Work" (2001848) is 4B, 103 MB, 1,632 dl. — [Civitai API style transfer query](https://civitai.com/api/v1/models?types=LORA&query=style%20transfer&baseModels=Flux.2%20Klein%204B&baseModels=Flux.2%20Klein%209B)

**Upscaling / detail**
- These are 9B only: Ultimate Upscaler Klein-9b (2474084, 237 MB, 11,344 dl, 497 th), Klein Detail Slider (2334190), Elusarca's Detail Enhancer (2442399) and Image Repair Flux.2-Klein9B (2432353). No 4B upscaler LoRA was found. — [Civitai 2474084](https://civitai.com/models/2474084)

### Inferences
- Ranked by expected value to the plugin (4B, commercially clean):
  1. Anatomy Fixer 4B, for limbs and as a general quality booster at weight 2–3.
  2. Image Blend Fusion 4B, for Integrate.
  3. Sun-Direction 4B, for Relight. It needs a "light ball" reference, which the plugin could synthesise from its light-direction estimate.
  4. Consistance "keep" 4B, at 0.6 on every edit.
  5. Disney Mid-Century, Simpson, Colored Pencil, Octane, Watercolor and Impressionism for popular styles.
  6. AniEdit 4B, for anime/anthropomorphize. It is large (705 MB) and NSFW-trained.
- The fal object-remove LoRA should be A/B tested against no LoRA before relying on it, given the contradicting report.
- 9B LoRAs are not usable with the 4B model, because the architecture differs. That is why the 9B-only realism and upscaler LoRAs are out of scope.

### Gaps
- No relight LoRA apart from Sun-Direction, and no object-removal LoRA that is credibly good on 4B distilled at 4 steps, was found.
- No Pixar, Minecraft, LEGO or crayon Klein 4B LoRA was found.
- Exact licences beyond Civitai flags were not checked. The Slider-LoRA author forbids commercial use in the version note.
- The file size of Sun-Direction and of the fal zoom/outpaint LoRAs was not retrieved.

## Q2. How to get a controllable edit strength with Klein distilled (no working partial denoise)?

### Takeaway
There is no official strength knob, but three concrete ComfyUI routes exist. The first scales the **reference latent** with timestep gating (ReferenceLatentPlus). The second scales the reference's **attention K/V** or balances text against reference (capitan01R/Flux2Klein-Enhancer). The third uses a slider-type or consistency LoRA whose weight is the degree. The cheapest deterministic option remains a pixel or latent blend of original and edit in the plugin. Partial denoise with a VAE-encoded start latent may work at higher values (0.7–0.9) than were tested.

### Cited Findings
- **comfyui-ReferenceLatentPlus** (shootthesound) is a drop-in replacement for ReferenceLatent with these inputs:
  - `strength`: −5 to 50, default 0.85, described as "signed scaling of this image's ref latent".
  - `start_percent` / `end_percent`: timestep gating.
  - Masks: MediaPipe auto-masks (face/hair/body/clothes/background), `mask_1..4`, `feather`, `grow` and `mask_fill_mode`.
  - `max_megapixels`: default 1.0.

  It supports Flux2/Klein, Qwen-Image, Z-Image, Wan and others. On Klein 9B, 0.85 was the sweet spot: 1.0 was "slightly too dominant" and below 0.5 was "too subtle". For style or identity it suggests `start_percent=0.6, end_percent=1.0`. The example workflow is Klein 9B distilled at 4 steps. No licence is stated, and there are 11 commits. — [GitHub ReferenceLatentPlus](https://github.com/shootthesound/comfyui-ReferenceLatentPlus)
- **ComfyUI-Flux2Klein-Enhancer** (fork Ezgons123; README clones `capitan01R/ComfyUI-Flux2Klein-Enhancer`) contains:
  - "Ref Latent Controller": scales one reference's attention keys and values, with `spatial_fade`.
  - "Ref Latent Weight".
  - "Text/Ref Balance": neutral at `balance=0.5`.
  - "Mask Ref Controller": multiplies black regions of a reference by `1 − strength`.
  - "Color Anchor": per-channel mean toward a reference, `strength` default 0.5.
  - "Identity Guidance".
  - An experimental shifted-Euler KSampler.

  It is built for 9B but recognises the 7680-wide conditioning of the smaller variant (4B). The identity schedules are tuned for the 9B block layout. — [GitHub Ezgons123 fork](https://github.com/Ezgons123/ComfyUI-Flux2Klein-Enhancer)
- The RunComfy node page for "FLUX.2 Klein Ref Latent Controller" applies strength as a multiplier, with a suggested start of 1.00. One user reports that values of 2 or more lock harder to the reference, and the paired Text/Ref Balance starts near 0.50. It warns the node may not take effect unless the latent is present in the conditioning metadata. — [RunComfy Ref Latent Controller](https://www.runcomfy.com/comfyui-nodes/comfyui-flux2-photomatch/flux2-klein-ref-latent-controller)
- The Nunchaku "FLUX.2 Klein Identity Guidance" node nudges sampling latents toward an identity latent each step, with default strength 0.30 and start/end percent. — [comfy.icu NunchakuKleinIdentityGuidance](https://comfy.icu/node/NunchakuKleinIdentityGuidance)
- KursatAs/ComfyUI-Flux2KontextConditioner encodes up to 3 references with per-image strength, where 1.0 = full influence. — [GitHub KursatAs](https://github.com/KursatAs/ComfyUI-Flux2KontextConditioner)
- **Partial denoise:** a HF discussion on Klein 9B reports that EmptyLatentImage with denoise < ~0.85 gives severe artifacts, while VAEEncode of the input image "resolves the issue at all denoise values". The official distilled edit workflows use denoise 1 with reference conditioning. — [HF FLUX.2-klein-9B discussion 36](https://huggingface.co/black-forest-labs/FLUX.2-klein-9B/discussions/36); [Comfy hub Klein 4B distilled edit](https://comfy.org/ko/hub/workflows/flux-2-klein-4b-distilled-image-edit-ac37ba4d362c/)
- **LoRA weight as a degree:** concept sliders on Klein use weight as a continuous control. Examples are Anatomy fixer 2.0 vs 3.0, Realistic/Comic slider 0 to ±8 and Slider-LoRA 4B ±5. — [Civitai 2324991](https://civitai.com/models/2324991); [Civitai 2332534](https://civitai.com/models/2332534); [Civitai 2416150](https://civitai.com/models/2416150)
- **Consistency LoRA as an inverse strength:** higher strength means more preservation of the original. — [HF lrzjason](https://huggingface.co/lrzjason/Consistance_Edit_Lora)

### Inferences
- **Why 0.35–0.55 denoise returned the photo unchanged (inference):** with only 4 distilled steps and Flux's shifted sigma schedule, denoise 0.5 keeps roughly 2 low-noise steps, where the model only refines texture. Klein distilled edits seem to happen in the high-noise steps. The plausible useful band is therefore 0.75–0.95, not 0.35–0.55. A second option is the **Klein 4B Base** (Apache, non-distilled) at 20–30 steps, CFG ~3–4 and real denoise 0.4–0.7. It costs about 5–8× the time.
- Recommended "Strength" slider design, in order of reliability:
  - (a) Pixel-space blend in Krita between original and full edit (deterministic, free). Best for colour/style; it fails for geometry changes, because ghosting appears.
  - (b) ReferenceLatentPlus `strength` 0.5–1.2 on image 1, possibly gated `start_percent`. For a canvas picture, a **higher** reference strength means **closer to the original**, so the UI must invert it.
  - (c) Consistance "keep" LoRA weight 0–1.2 as "preserve original".
  - (d) Style LoRA weight 0.4–1.0 for style repaints.
  - (e) Denoise 0.7–0.95 with VAEEncode start latent.
- Test ideas:
  - Fix seed and a prompt such as "make it Pixar style". Sweep ReferenceLatentPlus strength over 0.5/0.85/1.2/2.0 and record SSIM vs the original.
  - Sweep denoise over 0.6/0.75/0.85/0.95 with a VAE-encoded latent at 4 steps.
  - Compare the same sweep on Klein 4B Base GGUF at 20 steps.

### Gaps
- No report was found that measures ReferenceLatentPlus or Enhancer specifically on **Klein 4B distilled**. All examples are 9B.
- No ComfyUI node was found for conditioning interpolation between "original" and "edited" prompts specifically for Klein. Generic `ConditioningAverage` exists, but its effect on Klein was not documented in the sources found.
- No source on per-step latent blending or sigma-shift tweaks for Klein strength was found.
- The Civitai workflow 2637283, which claims a "denoise slider that actually works" (0.5–0.65 for subtle edits), could not be read (HTTP 403 / API error), so it is unverified.

## Q3. Newer or better edit models usable in 6 GB?

### Takeaway
The big new item is **FLUX 3 Image Klein** (2026-10-15, 5.6B, distilled plus base). Its FP8 weights are 5.6 GB, it has official day-one ComfyUI support, BFL claims +70 Elo in editing over Klein 9B, and it takes up to 10 references. It falls under the **FLUX Kommunity License**: free commercial use under $5M revenue, not Apache. The official minimum is 8 GB VRAM (INT8), so 6 GB would need GGUF/offload, which is unconfirmed. Qwen-Image 2.1 (7B, edit with 10 images) is non-commercial and quoted at 6–11 GB with GGUF. Qwen-Edit-2511 remains too large.

### Cited Findings
- **FLUX 3 Image Klein:**
  - Released October 15, 2026, with 5.6B parameters.
  - Variants: base (50 steps, for fine-tuning) and step-distilled (benchmarked at **16 steps**).
  - Licence: FLUX Kommunity License, with free commercial use for revenue under $5M.
  - Weights: BF16 11.2 GB, FP8 5.6 GB. INT8 runs "with as little as 8 GB VRAM", and NVFP4 is also released.
  - Features: day-one ComfyUI, up to 10 references, and bounding boxes to confine edits.
  - Speed: distilled INT8 at 1 MP takes under 9 s on an RTX 4070.
  - BFL claims +70 Elo in image editing vs FLUX.2 Klein 9B.
  - HF repos: `black-forest-labs/flux-3-image-klein` and `black-forest-labs/flux-3-image-klein-base`.
  - Edit-strength control is not mentioned.

  Source: [BFL blog](https://bfl.ai/blog/flux-3-image-klein); [AlternativeTo](https://alternativeto.net/news/2026/10/flux-3-image-klein-adds-4k-image-editing-on-8gb-gpus/); [Technobezz](https://www.technobezz.com/news/black-forest-labs-flux-image-klein-parameters)
- **Qwen-Image 2.1** (7B; 14.2 GB BF16, 7.26 GB INT8) does generation plus editing with up to 10 images and is natively supported in ComfyUI. GGUF loads via ComfyUI-GGUF. VRAM claims conflict: Unsloth says 11 GB with GGUFs, and other sources say a Q4 GGUF fits about 8 GB or 6–8 GB. The licence is the Qwen Research License (**non-commercial**). — [Comfy blog Qwen-Image 2.1](https://blog.comfy.org/p/qwen-image-21-in-comfyui-open-weight); [Unsloth docs](https://unsloth.ai/docs/models/qwen-image-2.1); [codersera](https://codersera.com/blog/how-to-run-qwen-image-2-1-locally-2026/)
- The Image Blend Fusion LoRA author ported it to Qwen 2.1 but notes "some things work better on Klein still". — [Civitai 2548669](https://civitai.com/models/2548669)
- **Qwen-Image-Edit-2511 Lightning** (lightx2v) gives a 4-step, CFG-1 path with a claimed ~10× speedup over 40 steps. No source confirms 6 GB with GGUF, and a HF discussion reports a quality gap between 2511 4-step and 2509 Lightning 4-step. — [HF lightx2v 2511 Lightning](https://huggingface.co/lightx2v/Qwen-Image-Edit-2511-Lightning); [HF discussion 2](https://huggingface.co/lightx2v/Qwen-Image-Edit-2511-Lightning/discussions/2)

### Inferences
- FLUX 3 Klein's FP8 diffusion weights (5.6 GB) plus a text encoder will not fit fully in 6 GB. It could run with ComfyUI Dynamic VRAM offload or a community GGUF Q4 (about 3 GB, assumed). At 16 distilled steps vs 4 it is likely about 3–4× slower per image than Klein 4B. It is still the most promising upgrade for edit quality, and its licence is acceptable for a free, non-revenue plugin. All existing Klein 4B LoRAs would be incompatible.
- Test: once a GGUF appears, run the same 10-case plugin benchmark (style, back-to-photo, remove, integrate, relight, humanize) against Klein 4B Q4_K_M and record time and VRAM peak.

### Gaps
- No FLUX 3 Image Klein GGUF or 6 GB measurement was found.
- No independent (non-BFL) benchmark of FLUX 3 Klein was found.
- Whether FLUX 3 Klein has a smaller variant, or reuses the FLUX.2 VAE or text encoder, is not confirmed.
- No new 2026 data on OmniGen2, Step1X-Edit, HiDream-E1 or FLUX.1 Kontext in 6 GB was found beyond the earlier report.
