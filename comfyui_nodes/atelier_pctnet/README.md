# atelier_pctnet

Krita Atelier's ComfyUI node `AtelierPCTNet` ("Harmonize (PCT-Net)"): the pasted or added object
(the mask) takes the light and colour of the photo around it.

`pctnet/` holds the files of [PCT-Net](https://github.com/rakutentech/pct-net-image-harmonization)
(Guerreiro, Nakazawa, Stenger, CVPR 2023, Rakuten Group) that its CNN model needs, at commit
`1572176ed1a72217dad7395391615329b98d30c7`, under the Mozilla Public License 2.0
(`pctnet/LICENSE`). Krita Atelier's changes, all to imports:

- `iharm.model...` imports became relative to `pctnet/`;
- `pct_functions.py` no longer imports kornia (only its HSV / YUV colour spaces used it; the CNN
  model works in RGB);
- `pct_net.py` no longer imports the `idih` and `ViT` backbones (not shipped) and no longer
  prints its depth.

Weights: `PCTNet_CNN.pth` (8.8 MB, from the same repository's `pretrained_models`) in
`ComfyUI/models/harmonization`.
