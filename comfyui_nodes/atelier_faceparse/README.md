# atelier_faceparse

Krita Atelier's ComfyUI node `AtelierFaceParse` ("Face parsing (BiSeNet)"): a class index per
pixel of a face crop, in CelebAMask-HQ's 19 classes. Portrait uses it, when installed, for the
eyes, eyebrows, nose, lips and skin.

`bisenet/` holds `models/bisenet.py` and `models/resnet.py` of
[yakhyo/face-parsing](https://github.com/yakhyo/face-parsing) (MIT, `bisenet/LICENSE`) at commit
`4f0632b17a3e729a7871683aab7c89b6a595da9f`. Krita Atelier's changes:

- `bisenet.py` imports `resnet` relatively and builds its backbone with `weights=None`;
- `resnet.py`'s `resnet18` / `resnet34` default to `weights=None`: upstream they downloaded
  torchvision's ImageNet ResNet on construction, which the parser's own weights replace anyway.

Weights: `resnet18.pt` (55 MB) from the repository's
[weights release](https://github.com/yakhyo/face-parsing/releases/tag/weights) in
`ComfyUI/models/face_parsing`. They were trained on
[CelebAMask-HQ](https://github.com/switchablenorms/CelebAMask-HQ), licensed for non-commercial
research use only: never ship them with the plugin; each user downloads them for their own use.
