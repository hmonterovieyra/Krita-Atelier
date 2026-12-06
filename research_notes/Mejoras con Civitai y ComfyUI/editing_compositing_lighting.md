# ComfyUI nodes, models and techniques for object editing, compositing and lighting (2025-2026), Krita Atelier, 6 GB GPU

Scope note: these notes add to the earlier report `reports/Modelos ComfyUI para Krita Atelier.md`. That report already covered: the fal Klein 4B object-remove LoRA, ObjectClear (non-commercial), Insert Anything (does not fit), libcom/PCT-Net harmonization, LBM relighting (CC BY-NC, about 5 GB), BiRefNet HR-matting, RMBG-2.0 (NC), ViTMatte (NC), Impact Pack with SAM3, the face parser, DA3, and a Klein-prompt relight chain. Only new evidence follows. Nothing was tested on the target 6 GB GPU. VRAM numbers without a source are marked as an assumption. About 16 tool calls were made, so coverage is not exhaustive.

## Removal: is there something better than MAT/LaMa for large objects and their shadows or reflections in 6 GB?

### Takeaway
The best new candidate is **slopshop/erase-v1**. It is an Apache-2.0 rank-32 LoRA for the *distilled* Klein 4B (4 steps, no CFG), takes a mask as a second reference image, and claims to remove shadows and reflections too. It is the first Klein 4B removal LoRA that targets the distilled model the plugin already runs, and it directly addresses the fal LoRA's known shadow weakness. OmniEraser is the best research method for "object plus effects", but it has no ComfyUI node and is FLUX.1-based (too big). MiniMax-Remover has a ComfyUI node, but its weights are CC BY-NC and video-oriented.

### Cited Findings
- **fal/flux-2-klein-4B-object-remove-lora** (already in the earlier report). New evidence: its own card warns that reflections and shadows of removed objects may persist, and it works best with clearly highlighted or masked objects. Apache-2.0. — [HF fal](https://huggingface.co/fal/flux-2-klein-4B-object-remove-lora)
- **slopshop/erase-v1** — [HF](https://huggingface.co/slopshop/erase-v1):
  - Base and steps: FLUX.2 Klein 4B distilled ("turbo"), 4 Euler steps on the resolution-shifted sigmas, no guidance.
  - Size and licence: rank 32, alpha 32, 100 layers. Apache-2.0, distilled from Klein base 4B plus the fal object-remove LoRA and trained on the CORNE set (Apache-2.0).
  - Mask input: the mask is a *second reference image* in RGB, white for remove and black for keep. The output is composited back only inside the selection. The card recommends growing the selection by about 2% of the longer side, or using the convex hull, because tight masks leave a faint remnant.
  - Effects: the card claims it fills the selection with the surrounding background, object shadows and reflections included. This is the author's claim with no benchmark.
  - Shipping: it comes with a precomputed `prompt_embeds.safetensors`, so no text encoder is needed. It is used by the open-source SlopShop editor through ONNX Runtime. The card does not mention ComfyUI and gives no date or download count. The file is `erase_v1_diffusers.safetensors`, in diffusers key format, so it may need conversion or an aware loader in ComfyUI (assumption).
- **Other Klein removal LoRAs found:** `luc-melaye/rawmakase-flux-klein-remove` and `lalalalalaa/flux2-klein-edit-loras` (not inspected). `TR-MZ/flux2-klein-alpha` offers a remove LoRA only for Base 9B, and for 4B only an "extract to transparent PNG" LoRA with an RGBA VAE. A search summary reported a fork noting that most 4B removal LoRAs were trained on Base, and that on the distilled model at 4 steps one removed the highlight mark rather than the object. — [search results: luc-melaye](https://huggingface.co/luc-melaye/rawmakase-flux-klein-remove), [TR-MZ](https://github.com/TR-MZ/flux2-klein-alpha), [lalalalalaa](https://huggingface.co/lalalalalaa/flux2-klein-edit-loras)
- **OmniEraser** (PRIS-CV, arXiv 2501.07397) — [arXiv](https://arxiv.org/abs/2501.07397), [GitHub](https://github.com/PRIS-CV/Omnieraser):
  - Method: it needs only an object mask and removes the object together with its shadows and reflections. It is trained on the Video4Removal paired video-frame dataset, and its Object-Background Guidance avoids shape-like artifacts.
  - Repo: project page 2025-03-15, base weights 2025-04-06, ControlNet weights 2025-04-12, 139 stars. The code is a FLUX control LoRA (`train_control_lora_flux.py`, `pipeline_flux_control_removal.py`). No licence and no ComfyUI node are stated.
- **MiniMax-Remover** — [1038lab/ComfyUI-MiniMax-Remover](https://github.com/1038lab/ComfyUI-MiniMax-Remover), [HF zibojia/minimax-remover](https://huggingface.co/zibojia/minimax-remover):
  - ComfyUI node (1038lab): GPL-3.0, 100 stars, 22 commits, an image node and a video node. It needs "6GB+ GPU memory", runs 6–12 steps without CFG, and float16 halves memory.
  - Weights: about 1B parameters, F16, **CC BY-NC 4.0**. The paper is dated 2025-05-30 (arXiv 2505.24873). The quick-start is video (81 frames, Wan VAE). Shadows are not mentioned.
- **Instruction-based removal:** the nomadoor ComfyUI guide notes that instruction editors (its workflow uses Qwen-Image-Edit-2509) remove shadows and reflections in glass without needing a mask, which is the hard part for mask-based inpainting. It also notes that plain diffusion inpainting sometimes adds a new object instead of removing one. — [nomadoor](https://comfyui.nomadoor.net/en/ai-capabilities/object-removal/)

### Inferences
- Rank 1 for removal: test erase-v1 on the existing Klein 4B GGUF path. It needs a ComfyUI-loadable key format and a two-reference graph (photo plus mask image), which the plugin already builds for multi-reference edits. It is licence-clean and costs about zero extra VRAM (assumption).
- Shadow handling: keep LaMa/MAT as the fast deterministic first pass. Use a "mask = object ∪ dilated shadow region" convention, for example with SAM3 text prompts "object" plus "shadow of object", grown by about 2% as erase-v1 recommends, so any removal model gets the shadow inside the mask.
- Licences: skip MiniMax-Remover and ObjectClear unless the plugin adds a "non-commercial models" toggle. OmniEraser is not viable on 6 GB, because it is FLUX.1-dev class at 12B (assumption based on the code names).
- **Test idea:** take 10 photos of objects with hard shadows or glass reflections. Compare LaMa, fal LoRA, erase-v1 and Klein prompt-only at 4 steps. Score whether the shadow and reflection are removed, whether an object comes back, and the seam quality.

### Gaps
- The PowerPaint, BrushNet and RORem status for 2025-2026 was not re-checked. The earlier report said BrushNet is losing maintenance.
- The OmniEraser licence and VRAM were not found.
- No independent evidence was found for erase-v1's shadow claim, nor a ComfyUI conversion of it.

## Integration: harmonization, contact shadows and reflections for a pasted object

### Takeaway
Two licence-clean shadow pieces are new. **GPSDiffusion** (CVPR 2025, MIT, inside libcom, with an SDXL variant from 2025-07-02) learns geometry-aware cast shadows for composites, but has no ComfyUI node and weights only on Baidu/Dropbox. **EnragedAntelope/comfyui-relight** (MIT, no models) gives a deterministic mask-based cast shadow plus coloured light, which suits a cheap "Integrate v2" step. No ComfyUI shadow-generation node with a learned model was found.

### Cited Findings
- **GPSDiffusion** (bcmi), "Shadow Generation Using Diffusion Model with Geometry Prior", CVPR 2025 — [GitHub](https://github.com/bcmi/GPSDiffusion-Object-Shadow-Generation), [paper](https://openaccess.thecvf.com/content/CVPR2025/papers/Zhao_Shadow_Generation_Using_Diffusion_Model_with_Geometry_Prior_CVPR_2025_paper.pdf):
  - Method: it predicts a rotated bounding box and matched shadow shapes, then injects that geometry into ControlNet.
  - Repo: MIT licence, 152 stars. GPSDiffusion-SDXL was announced 2025-07-02. Weights are a zip on Baidu/Dropbox. The authors warn that quality varies, so generate several results and pick one. The DESOBAv2 dataset is 256×256.
  - Integration: it is exposed in libcom as `ShadowGenerationModel`. — [libcom docs](https://libcom.readthedocs.io/en/latest/_modules/libcom/shadow_generation/shadow_generation.html)
- **SGDiffusion** (CVPR 2024) is GPSDiffusion's predecessor, and also ControlNet-based. — [arXiv 2403.15234](https://arxiv.org/abs/2403.15234)
- **VSDiffusion** (2026, arXiv 2603.08020): visibility-constrained diffusion for shadow generation. Only the paper was found, with no code status checked. — [arXiv](https://arxiv.org/pdf/2603.08020)
- **EnragedAntelope/comfyui-relight** — [GitHub](https://github.com/EnragedAntelope/comfyui-relight):
  - Approach: relights without regenerating, "pure image processing, no diffusion pass, no models to download".
  - Controls: 1–3 positionable lights, colour correction or coloured light, rim mode and presets. A mask-aware cast shadow (`shadow_strength` 0–1, `shadow_length` as a fraction of the short side, traced away from the light) is available only in rim/back-light mode.
  - Repo: MIT, 112 stars, v4.0.1, needs ComfyUI ≥0.3.48, and declares no dependencies beyond core.
- **Simpler 2D shadows:** LayerStyle DropShadow and a "Drop Shadow Composite" node (mask → offset and blur) exist. These are 2D effects, not physical shadows. — [comfy.icu DropShadowNode](https://comfy.icu/node/DropShadowNode), [LayerStyle guide](https://www.runcomfy.com/comfyui-nodes/ComfyUI_LayerStyle)
- **Workflow trick from a background-fusion workflow:** when regenerating the floor-shadow area, feed the subject *outline* instead of Canny edges to ControlNet, because Canny constrains the shadow shape and makes it come out "shattered". — [researchgraph](https://hub.researchgraph.org/comfyui-background-fusion-workflow/)

### Inferences
- An "Integrate v2" that fits 6 GB and is licence-clean could run:
  1. Klein multi-reference placement (current).
  2. PCT-Net harmonization (current).
  3. comfyui-relight for a directional colour cast toward the scene light (zero VRAM).
  4. A programmatic contact shadow (mask → perspective squash → blur → multiply).
  5. A low-denoise Klein or SDXL pass over the contact band, with the ControlNet outline trick.
- GPSDiffusion is worth a spike only through libcom in a separate process, since it uses SD-class ControlNet (fits 6 GB, assumption). Mark it as experimental because quality varies.
- **Test idea:** insert 10 cut-outs on floors and tables. Compare the drop shadow, comfyui-relight's shadow and GPSDiffusion (libcom). Have a person rate the plausibility of shadow direction and contact.

### Gaps
- No open-weights ObjectStitch, "IC-Light for compositing" or reflection-generation model fitting 6 GB was found in this pass.
- The GPSDiffusion-SDXL VRAM and resolution are not stated.
- Intrinsic decomposition nodes (albedo or shading) were not researched.

## Relighting: anything newer than IC-Light SD1.5 that fits 6 GB?

### Takeaway
There is still no open SDXL or Flux IC-Light. IC-Light V2 (Flux) weights were never released, and it is reachable only through the online demo or the paid fal API. The realistic options are:
- **LBM** via the 1038lab node. It is CC BY-NC, as noted in the earlier report. The node can also output depth and normals.
- **Deterministic normal/depth relight nodes**, with no models.
- **Klein delight LoRAs**, which remove existing lighting. They are mostly for Base, not the distilled model.

### Cited Findings
- **IC-Light:** V1 is three SD1.5 checkpoints. The Flux-based V2 was announced, but its weights were never released, and the project is described as frozen since May 2024. One source lists V2 as non-commercial, and licence descriptions are inconsistent across sources. A community node reaches V2 only through the paid fal.ai API. — [comfyui-wiki IC-Light](https://comfyui-wiki.com/en/models/ic-light), [IC-Light Discussion #98](https://github.com/lllyasviel/IC-Light/discussions/98)
- **LBM nodes:** 1038lab/ComfyUI-LBM wraps the single-step relighting model and can also generate depth and normal maps. It supports fp32, bf16 and fp16, and weights download automatically. The author recommends low bridge noise for relighting and higher noise for depth/normal. kijai has another LBM node. A MyAIForce blog claims LBM beats IC-Light (one blog's opinion). — [1038lab/ComfyUI-LBM](https://github.com/1038lab/ComfyUI-LBM), [MyAIForce](https://myaiforce.com/lbm-relighting-vs-ic-light/)
- **tritant/ComfyUI_Relight_Img:** uses a normal map plus a depth map to simulate 3D lighting with several configurable lights. It is non-diffusion. — [GitHub](https://github.com/tritant/ComfyUI_Relight_Img)
- **kijai/ComfyUI-DiffusionLight:** a GPL-3.0 port of DiffusionLight that estimates a light probe (chrome-ball) with a converted SDXL LoRA. It is useful for *estimating* scene light direction and colour for insertion. — [GitHub](https://github.com/kijai/ComfyUI-DiffusionLight)
- **Comfyui-LG_Relight:** real-time 3D lighting node. The listing is about 656 days old, so it may be stale. — [runcomfy](https://www.runcomfy.com/comfyui-nodes/Comfyui-LG_Relight)
- **Klein lighting LoRAs:**
  - `linoyts/Flux2-Klein-Delight-LoRA` (prompt: relight to remove all existing lighting) has a usage snippet on the 9B base. — [HF](https://huggingface.co/linoyts/Flux2-Klein-Delight-LoRA)
  - `DirtScan/trail-delight-klein4b` removes shadows and lighting from trail photos, for Klein **Base** 4B, not distilled. — [HF](https://huggingface.co/DirtScan/trail-delight-klein4b)
  - No dedicated 4B relight LoRA (add directional light) was found.

### Inferences
- For Light Lab, a two-stage design is plausible:
  1. Depth Anything (current), or LBM's normal output, feeds a deterministic normal-based relight (tritant node, or the plugin's own numpy shading) for controllable light direction.
  2. A low-denoise Klein or IC-Light pass for realism.
  This keeps a licence-clean path and gives the user exact control of the light position, which prompt-only relighting lacks.
- DiffusionLight could be used to auto-estimate light direction for "Integrate" (match the inserted object's lighting to the scene). Its VRAM is SDXL-class (assumption: fits with offload).
- **Test idea:** take 5 portraits and 5 product shots. Compare IC-Light fc, Klein prompt relight, the normal-map relight node followed by a Klein 0.3 denoise, and LBM (NC). Check the light-direction accuracy against the requested direction.

### Gaps
- Not checked in this pass: DiffusionRenderer (NVIDIA), Qwen or Kontext relight LoRAs (they do not fit 6 GB according to the earlier report), and the VRAM of the LBM node in bf16.
- No source was found for an IC-Light SDXL community port.

## Hands and limbs: what works in 2025-2026?

### Takeaway
The evidence favours **YOLO hand detection, then a bounding-box (not tight) mask, then a regenerative inpaint**. A maintained hand-fixing repo dropped MeshGraphormer because its glove-tight masks just "enhanced the bad hand". For the plugin, that means: hand YOLO box, crop factor about 2.5, Klein or SDXL inpaint at denoise about 0.5. This is preferable to HandRefiner/MeshGraphormer.

### Cited Findings
- **jjdejong/ComfyUI-Hand-Fixing** — [README](https://github.com/jjdejong/ComfyUI-Hand-Fixing/blob/main/workflows/README.md):
  - Why MeshGraphormer was dropped: its masks were "tight and glove-like" and followed the malformed contours, so it enhanced the bad hands instead of regenerating them. The author found it inferior and replaced it with FaceDetailer in BBOX-only mode.
  - Hand settings: `hand_yolov8s.pt`, denoise 0.5, cfg 6, `bbox_crop_factor` 2.5 (3.0 added too much context and more hallucination), `bbox_threshold` 0.5.
  - Dates: fixes dated 2025-11-21.
- **HandFixer** (Xiangyu-CAS): FLUX/FLUX-Fill hand repair for ComfyUI and diffusers. FLUX-dev sometimes leaves boundary artifacts, while FLUX-Fill handles boundaries better but generates with lower performance. — [GitHub](https://github.com/Xiangyu-CAS/HandFixer)
- A ComfyUI.org guide (May 2025) shows a ≤8 GB Flux hand-repair workflow: SAM hand mask, local Flux inpaint, blend. — [comfyui.org](https://comfyui.org/en/hand-repair-workflow-boosting-ai-image-quality)
- The HandRefiner pipeline is MediaPipe, then MeshGraphormer, then a depth map. An HF discussion suggests swapping MediaPipe for a YOLO model trained on bad hands. — [HF discussion](https://huggingface.co/hr16/ControlNet-HandRefiner-pruned/discussions/3)

### Inferences
- The plugin's "fix limbs/hands" should default to a YOLO hand bbox (Impact Subpack), with a SAM3 mask only as a soft feather, crop factor 2.5 and Klein inpaint. MeshGraphormer adds dependencies for worse results.
- Ultralytics is AGPL, as noted in the earlier report, which matters only if bundled.
- **Test idea:** take 20 SDXL images with bad hands. Compare a tight SAM3 mask with a bbox ×2.5 mask, each at Klein denoise 0.5 and 0.7. Count the hands that end up with correct finger counts.

### Gaps
- No Klein 4B hand-anatomy LoRA was found.
- DWPose-guided hand ControlNet results on SDXL union were not re-checked.

## Matting and segmentation: better than BiRefNet for hair?

### Takeaway
**BEN2** (base model MIT) is the main commercially safe hair-matting challenger. The evidence is mixed: its vendor claims the best hair matting, while one ComfyUI tester found BiRefNet-HR better on hair but prone to over-correcting, yet personally preferred BEN2. **BEN3** (released 2026-12-01, about 465 MB, MIT "subject to third-party terms", with a DINOv3 encoder) is too new to adopt. RMBG-2.0 stays non-commercial.

### Cited Findings
- **BEN2:** the base model is MIT and free for commercial use, while the full model is a paid API. The vendor claims superior hair matting. In BEN's own Disk5k table, BiRefNet is marked "not tested in house". — [GitHub PramaLLC/BEN2](https://github.com/PramaLLC/BEN2), [HF BEN2 README](https://huggingface.co/PramaLLC/BEN2/blob/main/README.md?code=true)
- **ComfyUI tester:** BiRefNet-HR "definitely appears to do much better with hair" but "sometimes over-corrects", and the tester personally preferred BEN2. — [Medium code-canvas](https://medium.com/code-canvas/background-removal-in-comfyui-just-got-really-really-good-2a12717ff0db)
- **BEN3:** released 2026-12-01.
  - Checkpoint `ben3.pth` is about 464.5 MB and uses a DINOv3 encoder. The licence is declared MIT "subject to applicable third-party licensing terms", but the GitHub repo had no LICENSE file at writing time, and DINOv3 carries Meta's own licence.
  - No VRAM figure, no ComfyUI node and no BEN3 score versus BiRefNet are given. The article's DIS-TE table: BiRefNet wF 0.858, DiffDIS 0.892.
  - — [pasqualepillitteri.it](https://pasqualepillitteri.it/en/news/38497/ben3-background-removal-photo-video-open-model)
- **BiRefNet licence:** sources disagree (MIT vs Apache). Both are permissive. — [runflow](https://www.runflow.io/blog/best-background-remover-api), [invideo comparison](https://invideo.io/blog/ai-background-removal-models/)

### Inferences
- Add BEN2 base as an alternative matte engine. ComfyUI-RMBG (1038lab) is a likely carrier, but that was not verified in this pass. A/B it against BiRefNet-HR on hair crops.
- Watch BEN3 until there is a ComfyUI node and the DINOv3 licence is resolved.
- **Test idea:** take 15 portraits with flyaway hair on busy backgrounds. Compute an alpha MAE against manual Krita mattes, or rate visually, for BiRefNet-HR, BEN2 base, and SAM3 mask + BiRefNet-matting inside the bbox.

### Gaps
- No independent hair-matting benchmark was found that covers BEN2, BiRefNet-HR and BEN3 together.
- SAM 3 tricks (point prompts) are covered in the earlier report. Nothing new was found.

## Ranked shortlist (for the report writer)

| Rank | Item | URL | Licence | 6 GB fit | Plugin feature | Test idea |
|---|---|---|---|---|---|---|
| 1 | slopshop/erase-v1 (Klein 4B distilled, r32) | huggingface.co/slopshop/erase-v1 | Apache-2.0 | Yes, LoRA on the current Klein (assumption) | Remove / clutter cleanup incl. shadows | 10 shadow/reflection photos vs LaMa and fal LoRA |
| 2 | Hand fix as YOLO bbox ×2.5, denoise 0.5 (drop MeshGraphormer) | github.com/jjdejong/ComfyUI-Hand-Fixing | Workflow; Ultralytics AGPL | Yes | Fix limbs/hands | bbox vs tight mask on 20 images |
| 3 | EnragedAntelope/comfyui-relight | github.com/EnragedAntelope/comfyui-relight | MIT | Zero VRAM | Integrate (light cast, rim shadow), Light Lab preview | Pre-pass before a Klein low-denoise relight |
| 4 | BEN2 base | github.com/PramaLLC/BEN2 | MIT | Small (assumption) | Matte / background replace / portrait hair | Hair A/B vs BiRefNet-HR |
| 5 | Normal/depth relight node (tritant) + LBM normals | github.com/tritant/ComfyUI_Relight_Img | Not checked | Zero VRAM | Light Lab directional control | Light-direction accuracy |
| 6 | GPSDiffusion(-SDXL) via libcom | github.com/bcmi/GPSDiffusion-Object-Shadow-Generation | MIT | SD-class (assumption) | Integrate: learned cast shadow | Shadow plausibility vs drop shadow |
| 7 | kijai/ComfyUI-DiffusionLight | github.com/kijai/ComfyUI-DiffusionLight | GPL-3.0 node | SDXL LoRA (assumption) | Estimate scene light for Integrate/Relight | Compare estimated vs true light direction |
| 8 | Klein delight LoRAs (DirtScan 4B Base; linoyts 9B) | huggingface.co/DirtScan/trail-delight-klein4b | Not checked | Base 4B only | Light Lab "flatten light" first step | Check on distilled 4B |
| — | MiniMax-Remover | github.com/1038lab/ComfyUI-MiniMax-Remover | Node GPL-3.0, weights CC BY-NC | "6GB+" | Remove (NC only) | Only behind an NC toggle |
| — | OmniEraser | github.com/PRIS-CV/Omnieraser | Not stated | FLUX.1-class, unlikely | — | Skip |
| — | BEN3 | huggingface.co/PramaLLC/BEN3 | MIT + DINOv3 terms | Unknown | Matte | Wait for a node and benchmarks |
| — | IC-Light V2 | — | Weights unreleased | — | — | Not available locally |
