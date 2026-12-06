# Credits

Krita Atelier is free software under the GNU General Public License v3.0 or later (see
`LICENSE`). It ships no model weights: every model below is downloaded by you, into your own
ComfyUI or Ollama, under its own licence. Read each licence before using a model, and especially
before any commercial use.

## Software the plugin works with

- [Krita](https://krita.org) and its Python scripting API.
- [Krita AI Diffusion](https://github.com/Acly/krita-ai-diffusion) by Acly, whose local managed
  ComfyUI server runs every generation.
- [ComfyUI](https://github.com/comfyanonymous/ComfyUI) and the custom nodes the tabs use:
  ComfyUI-GGUF (FLUX.2 Klein), ReActor (Change face) and
  [ComfyUI-IC-Light](https://github.com/kijai/ComfyUI-IC-Light) by kijai (Apache-2.0, Light Lab).
- [timm](https://github.com/huggingface/pytorch-image-models) (Apache-2.0), which BiRefNet's code
  needs.
- [Ollama](https://ollama.com) with `gemma3:4b` for translation, prompt rewriting and image
  descriptions.
- [GeoCalib](https://github.com/cvg/GeoCalib) by Veicht et al., ETH Zurich, through the plugin's
  own node in `comfyui_nodes/atelier_geocalib`.
- [face-parsing](https://github.com/yakhyo/face-parsing) by Yakhyokhuja Valikhujaev (BiSeNet,
  code MIT): its model code is shipped in `comfyui_nodes/atelier_faceparse/bisenet` with the
  changes its README lists. Its weights are not shipped (CelebAMask-HQ, non-commercial).
- [PCT-Net](https://github.com/rakutentech/pct-net-image-harmonization) by Guerreiro, Nakazawa
  and Stenger (CVPR 2023), Rakuten Group, MPL-2.0: the files its CNN model needs are shipped in
  `comfyui_nodes/atelier_pctnet/pctnet` with only their imports changed (see its README).

## Paintings

With FLUX.2 Klein, Painters and styles paints a public-domain painter from a detail of one of
their real paintings, shipped in `krita_atelier/assets/paintings/`. Each detail is a crop of a work
on Wikimedia Commons whose file page states it is in the public domain;
`krita_atelier/catalog/paintings.json` lists every work with its title, year, Commons page and
licence, and `tests/test_paintings.py` refuses any work that is not public domain or whose
painter died in 1956 or later.

## Style examples

The examples of the **Popular** tab (`krita_atelier/assets/styles/`) were rendered by this plugin
with ZavyChroma XL, one shared scene per style (`scripts/render_styles.py`); none is a copy of a
work. Studio, game and author names only describe a style in the prompt; they belong to their
owners, and the plugin is not affiliated with any of them.

## Models

The licence column says where it was checked. "Model card" means it was not checked for this file:
read the model's page before you use it.

| Model | Used by | Licence |
| --- | --- | --- |
| GeoCalib `pinhole.tar` | Photo > Straighten | Code Apache-2.0, weights CC BY 4.0 (GeoCalib README) |
| PCT-Net `PCTNet_CNN.pth` (8.8 MB) | Objects > Integrate (colour step) | MPL-2.0 (PCT-Net repository) |
| face-parsing `resnet18.pt` (55 MB, optional, user-downloaded) | People > Portrait (face parts) | Code MIT; trained on CelebAMask-HQ: non-commercial research use only, never shipped |
| `1xDeNoise_realplksr_otf` by Phhofm | Photo > Reduce noise | CC BY 4.0 (its release page) |
| `1xDeJPG_realplksr_otf`, `4xNomosWebPhoto_RealPLKSR` | Smooth, Upscale | Model card |
| FLUX.2 Klein 4B (`flux-2-klein-4b-Q4_K_M.gguf`, `qwen_3_4b_fp4_flux2`, `flux2-vae`) | Model menu: FLUX.2 Klein | Apache-2.0 |
| `flux-2-klein-4B-object-remove` LoRA by fal | Remove with Klein | Apache-2.0 |
| SAM 3.1 (`sam3.1_multiplex_fp16`) by Meta | Detect, masks, Clean up, Landscape, Portrait | Meta's SAM License (model card) |
| RealVisXL V5.0 | SDXL generation | Model card |
| Fooocus inpaint head | SDXL inpaint | Model card |
| `xinsir-controlnet-union-sdxl-1.0-promax` | SDXL control | Model card |
| IP-Adapter SDXL (`ip-adapter_sdxl_vit-h`, `ip-adapter-plus-face_sdxl_vit-h`) and `clip-vision_vit-h` | References, faces | Model card |
| MAT Places512 | Clean up (Fill with MAT) | Model card |
| BiRefNet HR-matting (ZhengPeng7/BiRefNet_HR-matting) | Refine edge: Follow the photo | MIT (model card) |
| IC-Light `iclight_sd15_fc`, `iclight_sd15_fbc` by lllyasviel | Light Lab: IC-Light | CreativeML OpenRAIL-M (lllyasviel/ic-light model card); code Apache-2.0 |
| Realistic Vision V5.1 (`Realistic_Vision_V5.1_fp16-no-ema`) by SG161222 | Light Lab: IC-Light base model | CreativeML OpenRAIL-M (SG161222/Realistic_Vision_V5.1_noVAE model card) |
| InsightFace `buffalo_l` (detection and ArcFace `w600k_r50`) | Quality judge: identity | Non-commercial research use (InsightFace model zoo); installed with ReActor |
| LaMa `big-lama.pt` | Clean up (Fill with LaMa) | Apache-2.0 (advimman/lama on GitHub) |
| OmniSR X2/X4 | Upscale fallback | Model card |
| Depth Anything V2 Small | Depth guide for SDXL | Model card |
| Depth Anything 3 Small (`depth_anything_3_small.safetensors`) | Depth of field | Apache-2.0 (DA3-Small model card) |
| `inswapper_128`, `hyperswap_1a_256` | Change face (ReActor) | Model card; `inswapper_128` is commonly reported as non-commercial |
| CodeFormer v0.1.0 | Change face restore | Model card; commonly reported as non-commercial |
| Gemma 3 4B (`gemma3:4b`) by Google | Local LLM | Gemma Terms of Use (model card) |

Attribution for the CC BY 4.0 models: GeoCalib weights © Veicht et al., ETH Zurich; 1xDeNoise ©
Phhofm. No changes were made to either model.
