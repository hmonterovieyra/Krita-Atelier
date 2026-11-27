# People / Portrait features: ComfyUI models, LoRAs and custom nodes (state as of Nov 2026)

Scope: options to improve the Krita Atelier portrait features (local ComfyUI, Linux, RTX 3060 laptop 6 GB). Current stack for comparison: SAM 3.1 text-prompt masks on a 768 px face crop, Krita filter layers, FLUX.2 Klein 4B Q4_K_M GGUF skin tone, push-pull blemish fill, ReActor (inswapper_128 + CodeFormer), SDXL + IP-Adapter plus-face + ControlNet Union ProMax detail re-render, Fooocus inpaint.

Research budget note: about 15 searches/fetches. Many node pages are aggregators (comfy.icu, runcomfy), not primary repos. Those are flagged. VRAM numbers are rarely published; most VRAM fit statements below are inferences.

## 1. Face parsing (eyes/lips/teeth/skin/hair masks) vs SAM 3

### Takeaway
A dedicated face parser (SegFormer `jonathandinu/face-parsing`, 19 CelebAMask-HQ classes) is the best complement to SAM 3. It gives every facial class in one fast pass, including hair, inner mouth and separate upper/lower lip, and it fits easily in 6 GB. SAM 3 stays useful for open-vocabulary prompts. Sapiens2 adds full-body parts (hair, face/neck, hands, feet) if the body features need it.

### Cited Findings
- `jonathandinu/face-parsing` is a semantic segmentation model fine-tuned from `nvidia/mit-b5` (SegFormer) on CelebAMask-HQ for face parsing — [HF model card](https://huggingface.co/jonathandinu/face-parsing)
- Ryuukeisyou/comfyui_face_parsing uses jonathandinu/face-parsing plus a YOLOv8 face detector (`face_yolov8m.pt` from Bingsu/adetailer) to crop the face before parsing. It includes image/mask helper nodes and a guided filter for skin smoothing. It is MIT licensed, has 56 commits and no releases, and shows no dates. `opencv-contrib-python` is needed for the guided filter and can conflict with `opencv-python-headless`. Models auto-download to `models/face_parsing/` and `models/ultralytics/bbox` — [GitHub](https://github.com/Ryuukeisyou/comfyui_face_parsing)
- That pack recommends a tight face crop as input. It has about 194 stars, v1.0.5 listed as latest, and a reported "IMPORT FAILED" after updates that a Manager reinstall fixes. It is listed among Comfy Cloud supported nodes — [comfy.org supported nodes](https://comfy.org/cloud/supported-nodes/comfyui_face_parsing.md); [GitHub](https://github.com/Ryuukeisyou/comfyui_face_parsing)
- isurulkh/comfyui_face_parsing_New uses the same model with 19 regions, aimed at skin retouch, inpaint and makeup masks — [comfy.icu](https://comfy.icu/extension/isurulkh__comfyui_face_parsing_New)
- Bwebbfx/ComfyUI_FaceParsing uses a real BiSeNet model (from yakhyo/face-parsing), not SegFormer — [GitHub](https://github.com/Bwebbfx/ComfyUI_FaceParsing) (summary via search; README not opened)
- 1038lab/ComfyUI-RMBG added a "Face Segment" node in v1.6.0 (Jan 2025) with 19 facial categories, and a Clothes Segment node with 18 categories. `process_res` is the VRAM/quality control — [GitHub](https://github.com/1038lab/ComfyUI-RMBG); [comfy.icu](https://comfy.icu/node/ClothesSegment)
- LayerStyle "Mediapipe Facial Segment (Advance)" segments eyes, eyebrows, lips and teeth as separate toggles using Google Mediapipe — [comfy.icu](https://comfy.icu/node/LayerMask-MediapipeFacialSegment)
- kijai/ComfyUI-Sapiens2 has "Sapiens2 Body-Part Segmentation" (29 classes such as Face_Neck, Hair, Left_Foot) and "Sapiens2 Seg Extract Class". Model sizes are 0.4B/0.8B/1B/5B. A third-party guide says the 1B needs about 3 GB VRAM and the 5B about 10 GB. You need the `_seg` file — [runcomfy](https://www.runcomfy.com/comfyui-nodes/ComfyUI-Sapiens2/sapiens2-seg); [HF AEmotionStudio/sapiens2-seg](https://huggingface.co/AEmotionStudio/sapiens2-seg)
- smthemex/ComfyUI_Sapiens (Sapiens v1) was last updated around March 2025, so it is an older pack — [runcomfy](https://www.runcomfy.com/comfyui-nodes/ComfyUI_Sapiens)
- cozymantis/human-parser-comfyui-node is another human-parsing option (found in search, not inspected) — [GitHub](https://github.com/cozymantis/human-parser-comfyui-node)

### Inferences
- SegFormer-B5 (about 85M params) runs well under 1 GB VRAM at 512 px, so it fits a 6 GB card alongside other models. It should be much faster than several SAM 3 text queries, because one forward pass returns every class. This is an estimate, not a benchmark.
- How to plug it in: run YOLOv8 face crop → FaceParse → class masks (skin, l_brow, r_brow, l_eye, r_eye, eye_g, l_ear, r_ear, ear_r, nose, mouth, u_lip, l_lip, neck, neck_l, cloth, hair, hat) → feather/guided filter → Krita masks. "mouth" (inner mouth) is a usable approximation of teeth plus tongue. The label list comes from CelebAMask-HQ conventions, so check the model's `config.json`.
- Use SAM 3 for anything outside these 19 classes, for example "iris" (the parser's eye class is the whole eye, not the iris) and accessories. Consider parser ∩ SAM for clean lips and skin edges.
- Sapiens2 1B (about 3 GB claimed) fits 6 GB only if nothing else is loaded. Unload it before diffusion.

### Gaps
- The license of the jonathandinu/face-parsing weights was not verified. CelebAMask-HQ is, to my knowledge, a non-commercial research dataset, so this is a commercial caveat to check.
- No head-to-head quality or speed benchmark of BiSeNet vs SegFormer vs SAM 3 on facial parts was found.
- No last-commit dates were found for Ryuukeisyou or Bwebbfx. Sapiens2 license (Meta Sapiens v1 was CC BY-NC) was not verified.

## 2. Hair/skin matting at the hairline

### Takeaway
The standard pattern is a coarse mask (SAM 3, face-parsing hair/skin, or BiRefNet) refined by a trimap matting pass: ViTMatte, PyMatting, a guided filter, or SDMatte. Several maintained packs wrap this pattern, and it removes the hard tone edges at the hairline.

### Cited Findings
- BiRefNet is natively supported in ComfyUI. Official docs say it produces clean masks including hair and fur — [docs.comfy.org](https://docs.comfy.org/tutorials/utility/remove-background-birefnet)
- ComfyUI-RMBG adds BiRefNet_lite-matting and BiRefNet_dynamic. SDMatte Matting arrived in v2.9.0 (Aug 2025) with SDMatte and SDMatte_plus. `process_res` ranges from 256 to 2048 (default 1024) and acts as the VRAM dial. Sources conflict on whether SDMatte weights auto-download — [GitHub](https://github.com/1038lab/ComfyUI-RMBG); [comfy.icu SDMatte](https://comfy.icu/node/AILab_SDMatte)
- LayerStyle "BiRefNetUltra" and "MaskEdgeUltraDetail V2/V3" refine any upstream mask with VITMatte, VITMatte(local), vitmatte-base-composition-1k, PyMatting or GuidedFilter. ViTMatte weights go into `models/vitmatte`. `edge_erode`/`edge_dilate` set the trimap band (wider catches wispy hair but gets mushy) — [comfy.icu BiRefNetUltra](https://comfy.icu/node/LayerMask-BiRefNetUltra); [comfy.icu MaskEdgeUltraDetail V2](https://comfy.icu/node/LayerMask-MaskEdgeUltraDetail-V2)
- "TS Matting (ViTMatte)" (Timesaver nodes) takes a SAM mask. It suggests a trimap dilation of about 20 px, or 32+ px for tight hair masks — [comfy.icu](https://comfy.icu/node/TS_Matting_ViTMatte)
- mtb "Apply Vit Matte": ViTMatte only refines a subject you have already found and fully trusts the trimap — [comfy.icu](https://comfy.icu/node/Apply-Vit-Matte-mtb)

### Inferences
- For the "realistic skin tone" feature, build a trimap from the parser's skin/hair boundary, then run ViTMatte or a guided filter to get an alpha. Use that alpha (not a binary mask) to blend the colour-transferred layer. This addresses the hard tone edges directly.
- ViTMatte-S and guided filter are light. BiRefNet at 1024 px should fit 6 GB. SDMatte (diffusion-based) is heavier, so treat it as optional at reduced `process_res`. These are unverified estimates.
- MODNet was not found in current ComfyUI results. It is older (2020–2021) and superseded by the options above.

### Gaps
- No published VRAM numbers for SDMatte, ViTMatte or BiRefNet-matting on 6 GB. RMBG-2.0's specific hair quality vs BiRefNet-matting was not compared. RMBG-2.0 (BRIA) has a non-commercial license per general knowledge, which was not verified here.

## 3. AI skin retouch / blemish removal / dark circles

### Takeaway
No authoritative open "Retouch4me-like" model was found. Practical options are frequency-separation nodes (deterministic, cheap, preserve pores), the guided-filter skin smoothing in comfyui_face_parsing, and community Klein skin LoRAs. Most of those LoRAs target Klein 9B (non-commercial and heavy for 6 GB), and they add texture rather than remove blemishes.

### Cited Findings
- Frequency-separation nodes:
  - spacepxl ComfyUI-Image-Filters "Frequency Separate" splits low (colour/light) and high (pores) frequencies — [comfy.icu](https://comfy.icu/node/FrequencySeparate)
  - RES4LYF "Frequency Separation Hard Light / Linear Light": Linear Light is the gentler recombine — [comfy.icu](https://comfy.icu/node/Frequency-Separation-Linear-Light)
  - LayerStyle "H/L Frequency Detail Restore" has `keep_high_freq`, `erase_low_freq` and `mask_blur`, described as putting pores back after a generative pass — [comfy.icu](https://comfy.icu/node/LayerUtility-HLFrequencyDetailRestore)
  - "RC High/Low Frequency Skin Smoothing" — [comfy.icu](https://comfy.icu/node/RC_HighLowFrequencySkinSmoothing)
- comfyui_face_parsing ships a guided filter for skin smoothing — [GitHub](https://github.com/Ryuukeisyou/comfyui_face_parsing)
- Klein skin LoRAs (community, sparse docs):
  - "Portrait Engine" (Flux / Flux.2 Klein / Z-Image detailed skin), Klein 9B, published Jun 2 2026 — [Civitai](https://civitai.com/models/2067704/portrait-engine-flux-flux-2-klein-z-image-detailed-skin-lora)
  - "Klein-enhance realistic skin texture v1.1" (9B) — [RunningHub](https://www.runninghub.ai/model/public/2060355823880200193)
  - "F.2 klein 4B realistic skin prompt clarity" (4B) — [RunningHub](https://www.runninghub.ai/model/public/2055613286397300738)
  - "flux2-klein finest portrait retouching" with trigger "professional retouch, natural skin texture, delicate pores, clean skin, even skin tone" — [RunningHub](https://www.runninghub.ai/model/public/2032662148073136130)
- FLUX.2 Klein 4B (and 4B Base) are Apache 2.0. Klein 9B is under the FLUX Non-Commercial License — [BFL blog](https://bfl.ai/blog/flux2-klein-towards-interactive-visual-intelligence); [HF card](https://huggingface.co/black-forest-labs/FLUX.2-klein-4B)
- ReActor supports GFPGAN v1.3/v1.4, CodeFormer v0.1.0, GPEN BFR-512/1024/2048 and RestoreFormer++ in `models/facerestore_models` — [GitHub ReActor](https://github.com/Gourieff/ComfyUI-ReActor)

### Inferences
- Best fit for "blemish removal + keep pores": run frequency separation, heal or blur only the low-frequency layer inside a parser skin mask (minus eyes, brows, lips, nostrils), then recombine with the original high frequency. Dark circles are the same operation on the low-frequency layer under the eyes. This is a cheap, deterministic upgrade on push-pull fill that needs no extra VRAM.
- For generative retouch on 6 GB, prefer 4B-trained LoRAs (Apache base). Check each LoRA's own license; RunningHub and Civitai pages often omit it. 9B LoRAs will not load on the 4B model.
- GFPGAN, CodeFormer, GPEN and RestoreFormer++ hallucinate and smooth the face (identity drift, plastic skin). Use them at reduced visibility, or follow them with "H/L Frequency Detail Restore". GPEN-2048 is the high-res option for large faces. These caveats are well known but not freshly sourced here.

### Gaps
- No open model was found that specifically removes blemishes or dark circles with published evaluation. The "FLUX.3 Image Klein" naming seen on one Civitai page was not verified.

## 4. Skin tone / face relighting

### Takeaway
IC-Light V1 (SD1.5) is the only locally runnable IC-Light. It fits about 6 GB but makes faces mushy. Use it at low weight and restore detail with frequency separation (low frequency from IC-Light, high frequency from the original). IC-Light V2 (FLUX-based) weights are not public.

### Cited Findings
- kijai/ComfyUI-IC-Light runs V1 SD1.5 models and needs an SD1.5 checkpoint (non-SD1.5 errors out). The V2 weights are unpublished and V2 is served only via an HF Space — [comfyui-wiki](https://comfyui-wiki.com/en/models/ic-light); [deepwiki kijai](https://deepwiki.com/kijai/ComfyUI-IC-Light/5-technical-details)
- huchenlei/ComfyUI-IC-Light-Native exists as an alternative implementation — [GitHub](https://github.com/huchenlei/ComfyUI-IC-Light-Native)
- Tutorial claims: about 6 GB minimum (unverified), small faces go mushy, run a separate face pass, keep light weight around 0.10–0.15, and use frequency separation to keep detail — [comfyui-wiki](https://comfyui-wiki.com/en/models/ic-light); [stablediffusiontutorials](https://stablediffusiontutorials.com/2024/07/ic-light.html)
- One guide claims V2 works with SD1.5, which contradicts the other sources — [Apatero](https://www.apatero.com/blog/ic-light-v2-portrait-relighting-comfyui-guide-2025)

### Inferences
- The current Klein colour transfer plus a matte from section 2 is likely a better skin-tone solution than IC-Light. IC-Light is for directional relighting, not tone. If added, take only its low frequency.
- Klein 4B prompt-based edits ("relight with warm window light from the left") are a plausible alternative on the existing model with no new download. This is untested.

### Gaps
- No dedicated colour-transfer node (Reinhard/MKL, for example) was researched within the budget.

## 5. Face swap better than inswapper_128

### Takeaway
The cheapest upgrade is inside ReActor itself: HyperSwap 256 (`hyperswap_1a/1b/1c_256.onnx`) or ReSwapper 256, which have higher native resolution. For generative, lighting-aware head swaps on the existing Klein 4B GGUF, the BFS LoRA `bfs_head_v1_flux-klein_4b.safetensors` (MIT) fits 6 GB in principle. PuLID-Flux and Klein 9B do not fit 6 GB comfortably, and InstantID and PuLID-SDXL nodes are in low maintenance.

### Cited Findings
- ReActor latest is 0.7.2 BETA3 (no date shown), GPL-3.0. It supports inswapper_128 (`models/insightface`), reswapper_128/256 (`models/reswapper`) and hyperswap_1a/1b/1c_256 (`models/hyperswap`). Masking Helper uses YOLOv8 face + SAM (vit_b/vit_l), not face parsing. It includes a nudity detector. The InsightFace models (buffalo_l, inswapper_128) are non-commercial research only — [GitHub](https://github.com/Gourieff/ComfyUI-ReActor)
- HyperSwap support arrived in ReActor 0.6.2 and comes from FaceFusion Labs. The author says inswapper still has the best similarity, but ReSwapper is evolving — [newreleases v0.6.2](https://newreleases.io/project/github/Gourieff/ComfyUI-ReActor/release/v0.6.2)
- reswapper_256.onnx is about 554 MB — [HF fofr mirror](https://huggingface.co/fofr/comfyui/tree/main/reswapper)
- BFS (Best Face Swap) by Alissonerdx, MIT license. Klein files: `bfs_head_v1_flux-klein_4b.safetensors`, `bfs_head_v1.1_optional_flux-klein_4b.safetensors` and 9B variants. Other files cover Qwen Image Edit 2509/2511, Qwen Image 2.1 and Krea 2. Several head releases take the body first and the reference face second. Start at strength 1.0 — [HF model card](https://huggingface.co/Alissonerdx/BFS-Best-Face-Swap)
- A Civitai beginner headswap workflow uses Klein 4B GGUF + BFS — [Civitai](https://civitai.com/models/2320172)
- "One Node · FLUX.2 [klein]" has a faceswap mode that requires a faceswap LoRA — [comfy.icu](https://comfy.icu/extension/yanokusnir-ai__one-node-flux-2-klein)
- Klein 9B face-swap LoRAs (for example ameno-tech SmartCharacterSwap) target 9B, which is non-commercial — [HF](https://huggingface.co/ameno-tech/Flux.2-Klein-9B-SmartCharacterSwap); [BFL blog](https://bfl.ai/blog/flux2-klein-towards-interactive-visual-intelligence)
- balazik/ComfyUI-PuLID-Flux is alpha, with models in `models/pulid/`. A Chroma fork exists. No source confirmed PuLID-Flux with GGUF Flux — [GitHub](https://github.com/balazik/ComfyUI-PuLID-Flux); [jeankassio fork](https://github.com/jeankassio/ComfyUI-PuLID-Flux-Chroma)
- cubiq/PuLID_ComfyUI (SDXL): last dated README update May 2024, last push about Oct 2024. cubiq ComfyUI_InstantID is "maintained only for crucial updates" — [GitHub](https://github.com/cubiq/PuLID_ComfyUI); [SourceForge mirror](https://sourceforge.net/projects/comfyui-instantid.mirror/)
- HyperLoRA (ByteDance, CVPR 2025, SDXL): code GPL-3.0, models CC BY-NC 4.0. It needs ComfyUI_ADV_CLIP_emb + Impact Pack and is not compatible with all SDXL bases — [awesome.ecosyste.ms](https://awesome.ecosyste.ms/projects/github.com%2Fbytedance%2FComfyUI-HyperLoRA); [arXiv 2503.16944](https://arxiv.org/html/2503.16944v1)

### Inferences
- The drop-in upgrade is to switch the ReActor model to hyperswap_1b_256 or 1c_256 (choose by eye), keeping CodeFormer at low visibility or GPEN-512. It is ONNX, about 0.5 GB, and fits 6 GB. HyperSwap's license was not verified. FaceFusion Labs model licensing should be checked; inswapper is non-commercial.
- Klein 4B + BFS: about 2.6 GB Q4_K_M UNet + Qwen3-4B text encoder (GGUF) + a LoRA of unknown size. It needs offload or sequential loading on 6 GB, but it is the same model already in the stack, so the incremental cost is only the LoRA. It gives lighting- and tone-coherent head swaps, with less exact identity than the ONNX swappers. Swap only on the parser face/hair mask region.
- InstantID and PuLID-SDXL fit 6 GB with SDXL in fp16 plus offload, but they are effectively unmaintained. HyperLoRA is non-commercial. PuLID-Flux on Flux.1-dev GGUF is borderline or impractical on 6 GB.
- ACE++ was not researched within the budget. It is Flux.1-Fill based and therefore heavy for 6 GB.

### Gaps
- No identity-similarity benchmarks of HyperSwap vs ReSwapper vs inswapper vs BFS were found. The BFS LoRA file size and the HyperSwap/ReSwapper licenses were not found. No last-commit dates were confirmed for ReActor 0.7.2.

## 6. Face/hand detail re-render

### Takeaway
MeshGraphormer hand refining (controlnet_aux + Impact Pack bbox detector `hand_yolov8s` + depth ControlNet) is still the documented hand-fix path. It is SD1.5-era and fails on badly destroyed hands. Impact Pack FaceDetailer/Detailer remains the generic crop→re-render→paste engine, and Klein-based detailers can reuse it.

### Cited Findings
- MeshGraphormer detects hands, fits a 3D mesh and outputs a depth map plus an inpaint mask for a depth ControlNet. The "With External Detector" variant needs a bbox detector such as Impact Pack + `hand_yolov8s`. It fails if the hand is undetectable, blurred or occluded — [runcomfy](https://www.runcomfy.com/comfyui-workflows/fix-hands-with-mesh-graphormer-controlnet-in-comfyui); [comfy.icu](https://comfy.icu/node/MeshGraphormer-ImpactDetector-DepthMapPreprocessor)
- A 2024 community workflow recommends a generic depth ControlNet rather than the HandRefiner model and "somewhat works" — [Civitai](https://civitai.com/models/471894)
- The Klein 9B "TinyHands" LoRA exists (9B, non-commercial) — [HF](https://huggingface.co/SOLRICKS/tinyhands-flux2-klein-9b-lora)

### Inferences
- The current stack (SDXL + ControlNet Union ProMax depth) can consume MeshGraphormer's depth map directly, since Union ProMax includes depth. Add the MeshGraphormer preprocessor only for the hand route and keep the SDXL re-render.
- For a Klein detailer: crop with an Impact Pack detector or the parser bbox, run Klein 4B image edit on the crop with the reference image, then paste with a matte. This is the same pattern as FaceDetailer.

### Gaps
- No 2026 Impact Pack README was opened, so current FaceDetailer, SEGS and Flux/Klein compatibility is unverified. No newer hand-specific model (2025–2026) was found.

## 7. Eye/iris colour change and teeth whitening

### Takeaway
No dedicated models were found. Mask-driven approaches are used: Mediapipe Facial Segment (teeth toggle), face-parsing "mouth", SAM 3 "iris", then either a deterministic hue/saturation/lightness adjustment or a low-denoise inpaint.

### Cited Findings
- LayerStyle Mediapipe Facial Segment isolates eyes and teeth separately — [comfy.icu](https://comfy.icu/node/LayerMask-MediapipeFacialSegment)
- ComfyUI-Wiki demonstrates eye colour change via Set Latent Noise Mask inpaint — [comfyui-wiki](https://comfyui-wiki.com/en/tutorial/basic/how-to-inpaint-an-image-in-comfyui)
- lip_mask_from_pose provides inner-mouth masks for teeth or smile replacement without changing lip shape — [comfy.icu](https://comfy.icu/extension/Jalen-Brunson__lip_mask_from_pose)

### Inferences
- Teeth whitening is best done non-generatively. Use a teeth mask (Mediapipe or SAM 3 "teeth" ∩ parser "mouth"), then desaturate yellow and lift lightness slightly in Krita filter layers. This needs no VRAM and keeps identity.
- Iris colour: build the mask as SAM 3 "iris" ∩ parser eye minus the pupil and highlight (luminance threshold). Then apply a hue shift or colour blend that preserves the original luminance, so the iris texture survives. Use a Klein or SDXL inpaint at about 0.3–0.4 denoise only for large changes (dark→light).

### Gaps
- No evaluated iris-segmentation model for ComfyUI was found. Mediapipe teeth mask quality was not verified.
