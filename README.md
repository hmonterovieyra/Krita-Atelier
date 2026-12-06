# Krita Atelier

A Krita plugin that acts as an AI creative director: it enhances your prompt, uses reference images,
and generates, adds, removes or expands content on the local ComfyUI server of
[Krita AI Diffusion](https://github.com/Acly/krita-ai-diffusion), delivering every step as editable
Krita layers.

Status: **0.3.0**. Every operation is implemented and tested against the real Krita and, on demand,
against a real ComfyUI and Ollama; see `CHANGELOG.md` and `odd/tasks/` for the specs and the known
limits.

## Requirements

- Krita 5.2+ (tested with the 5.3.4.1 AppImage in `~/Applications`).
- Krita AI Diffusion with its local managed server, `http://127.0.0.1:8188`.
- Optional: Ollama with `gemma3:4b` for preparing the texts you write (translated and improved),
  reference analysis and the canvas description. Without it the rule-based enhancer runs for SDXL
  and nothing is translated.
- Optional: FLUX.2 Klein 4B for the **Model** menu of the tabs, in the ComfyUI models folder:
  `diffusion_models/flux-2-klein-4b-Q4_K_M.gguf` (unsloth/FLUX.2-klein-4B-GGUF),
  `text_encoders/qwen_3_4b_fp4_flux2.safetensors` and `vae/flux2-vae.safetensors`
  (Comfy-Org/Flux-2-Klein-4B), plus the ComfyUI-GGUF node. Apache 2.0.
- Optional: LaMa for **Fill with** in Clean up the scene (MAT is the default and comes with Krita
  AI Diffusion): `big-lama.pt` (206 MB, Apache-2.0) from the
  [comfyui-inpaint-nodes README](https://github.com/Acly/comfyui-inpaint-nodes) into
  `models/inpaint`.
- Optional: **Follow the photo** (Refine edge, in every mask panel) needs BiRefNet in ComfyUI.
  Link `comfyui_nodes/atelier_birefnet` into `ComfyUI/custom_nodes`, run
  `pip install --no-deps timm` with ComfyUI's Python, put `birefnet.py`, `BiRefNet_config.py`,
  `config.json` and `model.safetensors` (444 MB) from
  [ZhengPeng7/BiRefNet_HR-matting](https://huggingface.co/ZhengPeng7/BiRefNet_HR-matting) (MIT)
  into `ComfyUI/models/birefnet/BiRefNet_HR-matting` and restart ComfyUI. The node runs that
  folder's own `birefnet.py`.
- Optional: the **quality judge** (ranks variants) needs the plugin's node: link
  `comfyui_nodes/atelier_judge` into `ComfyUI/custom_nodes` and restart ComfyUI. Identity uses
  InsightFace's `buffalo_l`, already installed with ReActor (its licence is non-commercial
  research use, see CREDITS); without it the judge measures only the seam and the drift.
- Optional, recommended for the Light Lab's AI relight: the plugin's light transfer node keeps
  the photo in focus under the new light: link `comfyui_nodes/atelier_lighttransfer` into
  `ComfyUI/custom_nodes` and restart ComfyUI (it only uses torch). Without it Krita's blur and
  high pass split the light and the detail, softer and with halos at strong edges.
- Optional: the **IC-Light** engine of the Light Lab needs
  [kijai/ComfyUI-IC-Light](https://github.com/kijai/ComfyUI-IC-Light) (Apache-2.0; it only needs
  opencv) cloned into `ComfyUI/custom_nodes`, `iclight_sd15_fc.safetensors` and
  `iclight_sd15_fbc.safetensors` (1.7 GB each, from
  [lllyasviel/ic-light](https://huggingface.co/lllyasviel/ic-light)) in the diffusion models
  folder, `Realistic_Vision_V5.1_fp16-no-ema.safetensors` (2.1 GB, from
  [SG161222/Realistic_Vision_V5.1_noVAE](https://huggingface.co/SG161222/Realistic_Vision_V5.1_noVAE))
  in the checkpoints folder, and BiRefNet (above). The weights are CreativeML OpenRAIL-M.
- Optional: **Portrait** takes the eyes, eyebrows, nose, lips and skin from a face parser when
  ComfyUI has it (SAM 3.1 finds the parts otherwise). Link `comfyui_nodes/atelier_faceparse`
  into `ComfyUI/custom_nodes`, put `resnet18.pt` (55 MB) from
  [yakhyo/face-parsing](https://github.com/yakhyo/face-parsing/releases/tag/weights) (code MIT)
  into `ComfyUI/models/face_parsing` and restart ComfyUI. Those weights were trained on
  CelebAMask-HQ, licensed for **non-commercial research use only**: they are never shipped with
  the plugin, and each user decides whether to download them for their own use.
- Optional: **Integrate** harmonizes the object's colour and light with PCT-Net when ComfyUI has
  it (otherwise its colour match is used). Link `comfyui_nodes/atelier_pctnet` into
  `ComfyUI/custom_nodes`, put `PCTNet_CNN.pth` (8.8 MB) from
  [rakutentech/pct-net-image-harmonization](https://github.com/rakutentech/pct-net-image-harmonization/tree/main/pretrained_models)
  (MPL-2.0) into `ComfyUI/models/harmonization` and restart ComfyUI. Nothing is pip-installed.
- Optional: **Straighten** (Photo) needs GeoCalib in ComfyUI. Link
  `comfyui_nodes/atelier_geocalib` into `ComfyUI/custom_nodes`, run
  `pip install --no-deps git+https://github.com/cvg/GeoCalib` with ComfyUI's Python (torch,
  kornia and opencv come with the usual nodes) and restart ComfyUI; the weights (116 MB) download
  on first use. GeoCalib by Veicht et al., ETH Zurich: code Apache-2.0, weights CC BY 4.0
  (https://github.com/cvg/GeoCalib).

## Install

```bash
scripts/install.sh
```

The script symlinks the plugin into `~/.local/share/krita/pykrita/` and enables it in
`~/.config/kritarc` (`KRITA_PYKRITA_DIR` and `KRITA_RC` override both paths). Restart Krita, then
open **Settings > Dockers > Krita Atelier**.

To remove it:

```bash
scripts/install.sh --uninstall
```

That deletes the two symlinks and sets `enable_krita_atelier=false` in `kritarc`; other plugins and
your documents are untouched. The repository itself is never modified.

## Detecting people, objects and their parts

The **Detect** tab finds what can be selected on the canvas, in three steps:

1. **Detect**. With the local model on, the vision model lists the people and objects with their
   parts (a woman: face, hair, hands, dress; a clock: dial), named in your language and reading
   also what you type in **Look for**; with it off, your text (`clock: dial, hands; person: face`)
   or a standard list (people and animals with their body parts) is used. SAM 3.1 segments every
   concept in one ComfyUI graph (about 45 s for 20 concepts on a 6 GB GPU) and each part hangs
   from the object that contains it.
2. **Click items in the list**: what you pick turns magenta on the canvas (a locked "Atelier
   preview" layer; click again to drop an item, **Clear the choice** to start over). The preview
   is only a view: it disappears on another tab and before any job, and is never exported.
3. **Mark for Remove / Replace / Modify** paints the picked items into that operation's mark, in
   its colour and added to what is already painted, and shows its tab so you can retouch the mark
   and run it; **Make it the selection** turns them into the Krita selection instead.

## Enhancing faces, hands and feet

The **Enhance details** tab finds every face, hand and foot (tick which) with SAM 3.1 in one graph
and repaints each one big enough (24 px or more, up to 8 per kind) on a crop enlarged with the 4x
upscale model (OmniSR) to 1024 px, with that body part's own prompt (eyes; five fingers; five toes)
at **Strength** 0.2–0.7 (default 0.4: cleans up and sharpens; higher redraws fingers and eyes but
may change the expression). Each part becomes its own "Enhanced face/hand/foot" layer with a soft
mask; the original layers and your marks are left as they were. A plain enlargement before
repainting left faces softer than the original, which is why the upscale model is used.

When the detection misses a part (small, in profile, covered), choose **Only what I mark**: paint the
orange details mark (or make a selection) over it, say what the marked areas are (face, hand or
foot) and press **Enhance**. Each separate painted area is repainted on its own crop with that
part's prompt, and the details mark is discarded afterwards.

## Fixing arms, legs and hands

**Fix limbs** (People) redraws a badly made arm, leg or hand: an extra arm, three legs, a leg
bent the wrong way. Paint the brown mark (or select) over the limb and write in **How it should
be** which limb, its position and what covers it, in any language (for example "both legs
together, raised straight up, green leggings, bare feet"), then press **Fix limbs**.

The marked area is erased first with the MAT inpaint model (the one Remove clutter uses) and
FLUX.2 Klein draws the limb anew from your words, on the usual crop around the mark; the result is
a new "Fixed limbs" layer with a soft mask, and the mark is used up. Erasing first is what makes
it work: on real images with broken limbs, Klein editing the limb as it was kept the three legs,
and a skeleton read by DWPose was wrong exactly on those bodies (arms swapped, stray hand lines),
so guiding SDXL with it made them worse. The position has to be written: with only "correct
anatomy, natural for her pose" Klein drew no legs on a gymnast and an extra head on a
breakdancer. Klein only; an extra limb that should simply go is a job for **Remove**.

## Changing a face

The **Change face** tab puts the face of a **Reference face** image (chosen, or dragged onto the
tab) on **Every face** in the canvas,
on **The faces picked**, or on **Only the selection** (draw it, or use **Detect → Make it the
selection** on a person). **Find faces** lists every face left to right ("Face 1", "Face 2"...);
clicking one colours it on the canvas and picks it, and only the picked faces change (a face
between two picked ones is left alone, the detail pass included). It uses
ReActor's `inswapper_128.onnx` and, with **Restore the face** on (the default), CodeFormer for a
sharper result: the new face is also boosted before it is pasted, since inswapper draws faces
at 128 px and a large face came out blurred. **Detail pass on the new faces** (on by default)
then finds each new face again and repaints it lightly (0.35) at full resolution like **Enhance
details**, with the photo or painting model of the image, so texture and brushwork match the
rest; it adds about a minute per face. **Take the tone of the original face** and **Take the
texture of the original face** (both on) lay the face being replaced over the new one, limited
to the changed faces with a soft edge: in Color mode on an "Original tone" layer (the new face
takes its skin tone and colours) and high-passed (a radius of about 1/80 of the face) in Overlay
mode on an "Original texture" layer (its brushwork, pores or cracks). Lower either layer's
opacity to soften it. What the canvas shows is read (marks hidden) and the result goes on a new
"Swapped face" layer; with a selection that layer gets a "Swapped face area" transparency mask.
ReActor repaints a square around each face, so what touches a face (a glass at the chin) may
change slightly. It needs the `ComfyUI-ReActor` custom node in ComfyUI, `inswapper_128.onnx` in
`ComfyUI/models/insightface` and `codeformer-v0.1.0.pth` in `ComfyUI/models/facerestore_models`;
without them the tab says what is missing. Use it with faces of people who agree to it.

## Removing or changing the background

**Objects > Background** works on the subject: the active selection, else the subject that
**Find subject** finds (in this tab or in Finish). **Refine the edge with BiRefNet** first moves
the subject's edge to the photo's, hair included (the plugin's ComfyUI node
`comfyui_nodes/atelier_birefnet`). The photo is never changed:

- **Remove background**: the subject on a new "Subject" layer with a transparency mask, and every
  other top-level layer hidden (not changed). Export as PNG to keep the transparency.
- **Change background**: a **Colour**, a **Gradient** (top to bottom), **My photo** (placed behind
  the subject, covering the picture) or one **Described in words** (SDXL fills everything but the
  subject; FLUX.2 Klein repaints the photo with the new background). The layers, bottom to top:
  "New background", "Contact shadow" (with **Contact shadow**, off by default: for a subject
  standing on a ground, not a portrait cut by the frame), "Subject", and "Subject light", the
  subject's colour moved towards the new background around it by **Match the light** (0 leaves it
  out). Each is its own layer, to dose with its opacity or turn off.

To blur the background instead, use **Photo > Finish > Depth of field**.

## Bringing an object from another image

**Objects > From another image** takes an object out of another open image and brings it into
the picture in front. Open the other image (**Open an image…** opens it in Krita), select the
object there with any Krita tool (or write its name in **Object** and SAM 3 finds it), come back
to the picture and press **Bring to the picture**. With **Refine the object's edge with BiRefNet**
its edge follows the photo first. The object lands on its own "Transferred object" layer (a
transparency mask holds its edge), inside the picture's selection when there is one, else low in
the middle at no more than its own size, and becomes the active layer. Move, scale, rotate or
put it in perspective with Krita's Transform tool (Ctrl+T), then **Integrate > Mark the active
layer** and **Integrate** match its light and add its shadow. Neither image's layers change.

## Changing clothes, hair or expression

**People > Wardrobe**, **People > Hair** and **People > Expression** change one region of the
person with FLUX.2 Klein and keep the rest. Choose a look from the catalogue (25 whole outfits for all the clothes and 4 or 5 kinds for each
garment; 27
hairstyles and 14 hair colours; 12 expressions and 8 eye and mouth actions), add your own words in
**Details** (any language), or both. The region is the active selection when there is one, else
what SAM 3 finds: the garment chosen in **Change** (all the clothes, a jacket, a dress…), the hair
or the face. **Room around** grows it (by default 15 % for hair, 5 % for clothes) so a longer
hairstyle or a wider garment fits. The looks follow **Change**: all the clothes offers whole
outfits, one garment offers only its own kinds (a hat never becomes a suit). Wardrobe can also take
a **Garment photo**, which Klein reads as image 2: it replaces the catalogue look, and the details
only describe it ("in navy blue"). Klein is told which garment to change ("Change only the skirt…"), and in Wardrobe and
Hair SAM 3 looks for the new garment or hair in Klein's result and adds it to the region, so
longer clothes or a longer hairstyle are kept whole. With more than one person, paint a dab on the one to change with **Mark who** (a lime "Atelier mark: who" layer): it only says who, it is not a mask. SAM 3 then keeps only the garment, hair or face the dab touches, and a piece found in Klein's result is added only when at least half of it overlaps that region, so a neighbour's clothes stay out. A dab that touches none says so; clear it to change everyone. Each result is a new "New clothes", "New
hair" or "New expression" layer whose transparency mask is that region, over the untouched photo; with **Variants** above 1 each version
(a different seed) is a layer in a group, only the first shown. With the quality judge installed
(see Requirements) the variants are ranked: the best is first and shown, and each layer's name
ends with its score out of 100, from how well the face keeps its identity (InsightFace's ArcFace
embedding against the original), how invisible the edge of the region is and how little changed
outside it. Without the judge they stay in seed order and the result says so. Wardrobe changes clothes into
other clothes: words that remove or reduce clothing are refused, in English or Spanish.
Hair shows a thumbnail of each hairstyle (the cut, not the chosen colour), and colours that need
length (an ombre, a balayage, highlights on a buzz cut) are not offered with a short cut. Expression is two choices: the **Expression** itself,
with a **Strength** from a barely visible hint to an exaggerated expression, and optionally **Eyes
and mouth** (looking left, a wink, the mouth open…), which also works alone. Only actions that fit
the expression are offered: a sad face does not wink, and a surprised one already raises its
eyebrows. Four expressions are mixes of two feelings that Klein paints well (bittersweet, nervous
smile, tears of joy, menacing smile); they show as "Mix: …".

## Humanizing an animal or an object

**Objects > Humanize** gives an animal or an object human traits with FLUX.2 Klein. Write which one
(the word SAM 3 looks for, English works best) or select it, say whether it is **An animal** or
**An object**. **Human traits and their strength** lists the traits: eyes, expression, face,
arms and hands, legs and feet (animals only), standing upright, proportions, skin (animals only)
and clothes, each with its own slider. Tick the ones to change and set how much of each you want
(1 to 100 %, in four steps: subtle 1-25 %, moderate 26-50 %, strong 51-75 %, full 76-100 %);
eyes, expression, face and arms are ticked at first, all at 50 %. The strongest trait says how far
the whole change goes ("some human traits" up to "a strongly humanized character"), and it stands
up only when its standing-upright slider is strong. Each trait has its own words at each step (arms: paws with longer toes, then
human arms holding open hands with five fingers in front of the chest, then longer arms with
shoulders), because Klein ignores words such as "half human" or "strongly"; the line under the
sliders shows each trait with its strength and step. From moderate on, arms and hands replace the front legs and
legs replace the hind legs, so the result never has extra limbs: with both, only two arms and two legs are left.
Clothes stay above the waist (a shirt, a jacket, a tie) unless the legs are human too: trousers
and shoes on an animal that keeps its hind legs drew a second, standing body in front of it.
With the local model on, the vision model first looks at the picture's style, and Klein is told
to keep it: a pencil sketch or a watercolour stays one, a photo stays photorealistic (on real
pictures it named "pencil sketch", "watercolor painting" and "digital photo"); the result says
which style was kept, or that it could not tell. **Keep** names the animal's fur and colours, ears
and tail when its posture, proportions, skin or clothes are at 51 % or more. An object stays made of the same
material and colours. The crop Klein sees is kept tight around the subject (with the usual
context a small cat hardly changed), **Room around** is 10 % by default, and the result is a new
"Humanized" layer over the untouched photo, with **Variants** as in Wardrobe. Standing upright and
proportions from 51 % change its shape a lot and the result says so: the colours and the traits kept are
what still make it the same animal or object. With several of them in the photo, **Mark which** works like Wardrobe's
**Mark the person**: paint a stroke on each one to humanize, and only those SAM 3 finds under a
stroke change, whole; without strokes, every one found changes. With the local model on, the
word can be left empty: the vision model names what each stroke (or the selection) points at,
writes it in the field, where you can correct it, and Humanize runs with it. That word and the strokes are used once: after the run both are cleared, so the next stroke
starts from zero and the model looks at it again (a word you type yourself stays). Strokes on different
kinds of things (a cat and a teapot) are refused: Klein turns one kind at a time.

## Changing the light (Light Lab)

**Photo > Light Lab** changes the lighting of a photo or a drawing. Choose a **Family** (time of
day, weather, studio portrait, indoor, cinematic, colour gels, or your own) and a **Preset**: it
fills the controls below, which you can then change: where the key light comes from (eight
sides, front or behind), its **Elevation**, **Intensity**, **Hardness**, **Temperature** in kelvin
or a **Gel colour**, the **Ambient fill** and the **Shadow depth**, and whether a **Fill light**
(the opposite side) and a **Rim light** (from behind) join it. **Light** limits it to the whole
picture, the subject (Find subject), the background or the selection. Three engines:

- **Light layers (no AI, editable)**: an "Atelier light" group over the untouched picture with
  "Shadows" (Multiply) and one coloured layer per light (key and fill in Color dodge, so darks
  stay dark as with real light; the rim in Screen, around the subject's outline). With **Shape
  by depth (DA3)** near things catch more light than far ones. Dim, recolour or turn off any of
  them afterwards.
- **AI relight (FLUX.2 Klein)**: Klein repaints the picture with the light in words (**Mood**
  adds your own); an "Atelier relight" group keeps Klein's picture only as light ("Relit
  light") and brings the photo's own detail back ("Original detail", in Grain merge), so skin,
  texture and faces stay. With the light transfer node (see Requirements) both are split along
  the photo's own edges: a new shadow keeps the shape of what casts it, nothing of Klein's own
  detail (other freckles, a shifted contour) comes through and no halo forms at strong edges.
- **AI relight (IC-Light, SD 1.5)**: faster (about 20 s against Klein's 40 s on a 4K photo) and
  more cinematic. BiRefNet finds the subject; by default IC-Light starts from the key light's
  gradient and paints a new background to match, and the photo's detail comes back only on the
  subject ("Subject detail" mask); elsewhere IC-Light's background shows as painted ("New
  background"). **Keep the background** lights the subject to match the
  photo's own background instead (little changes in front of a plain wall). Same "Atelier
  relight" group as Klein. Klein keeps the person more faithfully; IC-Light may soften or
  reshape the face where the detail layer does not reach. Needs its files (see Requirements).

**Before / after** turns the last light off and on; **Save preset** keeps the controls under a
name in My presets (`light_presets.json` next to the settings file).

The controls stay coherent with each other: a preset's words for the AI relights ("red-orange
sunset light") are left out once the light contradicts them (a gel, more than 500 K colder or
warmer, the sun more than 15° higher or lower); a gel replaces the colour temperature, so
**Kelvin** is off with it; **Words** only reach Klein and IC-Light, and the depth only the light
layers, so each is off for the other engines.

## Choosing the model: SDXL or FLUX.2 Klein

Every tab that generates starts with a **Model** menu: **SDXL** (the default, the pipeline
described in this README with all its options) or **FLUX.2 Klein** (needs its files, see
Requirements). **Expand** and **Enhance details** only work with SDXL, so their menu shows SDXL
and cannot change; Upscale, Detect, Finish, Save, References and Settings have no menu. While
the server lacks the Klein files, Klein is disabled in the menus and its tooltip names the
missing ones.

With Klein and the local model on, the text is prepared like every other text (see
[Text preparation](#text-preparation)): one clear English instruction for Klein, checked before
the job; with the local model off it goes as written, in any language (Klein's Qwen3 text encoder
reads it). Up to three images of the **References** tab guide the result (their role,
weight and the shared mood are SDXL options). Options that only exist in SDXL are disabled while
Klein is chosen (fidelity, people and faces in Painters and styles; strength in Modify; restore,
detail, tone and texture in Change face).

- **Create**: text to image at the document size, the chosen painters and styles after the prompt.
- **Painters and styles**: each technique repaints the visible canvas, one layer each, mixed at
  their weights and per region like with SDXL. **Strength** (0.1–1) is how much of the repaint
  shows: Klein's distilled model cannot repaint part way (a partial denoise gives the photo back,
  checked on real images), so below 1 the layers go in a "Klein techniques" group at that
  opacity, which you can still change in Krita.
- **Remove, Replace, Modify, Add object**: the same crop around the mark and the same softened
  mask as SDXL; Klein edits the crop, centred on the mark, from a plain instruction, and only the
  marked area is kept. Klein needs the name of what to remove (**What to remove**, enabled with
  Klein): it ignores a mark it is shown, so the words say what and the mark says where.
  **Describe the mark** asks the local vision model to name what the mark covers (e.g. "the red
  fox sitting in snow"), editable before removing; with the local model on, **Remove** with an
  empty field names it first and then removes.
  **Modify** without a mark edits the whole visible canvas from the instruction.
- **Change face**: the reference face on the person of the canvas, limited by the selection or the
  faces picked.

On an RTX 3060 Laptop (6 GB) a Klein image takes about 12 seconds and an edit about 25 seconds,
peaking at 4.4 GB of VRAM. A rough drawing is reinterpreted freely; a photo keeps its layout more
closely.

## Saving everything

The **Save** tab writes every layer the plugin painted (hidden alternatives too) and, optionally,
the final image (what the canvas shows, without the marks) as PNG files, named after the document,
the painters and the styles:

| Layer | File |
|-------|------|
| Generated | `mi-perro_01_generated.png` |
| Technique: Vincent van Gogh — Saint-Rémy period | `mi-perro_02_vincent-van-gogh-saint-remy-period.png` |
| Final image (visible techniques) | `mi-perro_final_andy-warhol+vincent-van-gogh.png` |

Without a folder, each save gets its own dated folder, `Pictures/Krita Atelier/2026-11-21 10-30 ·
mi-perro` (a `-2`, `-3`... suffix when two saves fall in the same minute), so the saves sort by date.
When the document has recipes, Save asks **Images only** or **Images and recipes**; the recipes are
copied to a `recipes` folder inside the save folder (Cancel saves nothing).
Your own layers, the marks and the finishing adjustments are not saved alone (the finishing is in
the final image), and an existing file is never overwritten: a `-2`, `-3`... suffix is added.

### Several images in one document

Every layer a job adds is tagged with the image it came from, after ` · `: `Removed object ·
foto bar`, `Technique: Goya · retrato`. The images are your own layers (any layer the plugin did
not make) and the images in the tags of the visible layers, so the tag follows what is visible
when the job runs. With two images visible at once the layer carries both (`foto1+foto2`) and the
panel says so; leave only the image you work on visible. Saved files include the image:
`doc_02_retrato_goya.png`.

**Consolidate into a final image** (Save tab) takes the chosen **Image** and its own visible
changes, without the other images, the marks or the Detect preview, into a `Final image ·
<image>` layer on top. The layers that went into it are hidden, never deleted; consolidating the
same image again replaces its final image.

## Settings

The **Settings** tab holds the parameters every operation shares:

| Field | Default | Notes |
|-------|---------|-------|
| Checkpoint | `RealVisXL_V5.0_fp16.safetensors` | the diffusion model file in ComfyUI; with the next switch on, used only when no installed model fits |
| Choose the model by style | on | photos use RealVisXL, painters and styles ZavyChroma XL, anime or manga Nova Anime XL (Illustrious, Animagine also match), among the checkpoints ComfyUI lists; edits keep the model of the document's last generation or technique; the tab shows the model of each kind |
| Steps | 30 | 1–150; the time estimate uses this value |
| CFG | 5.0 | 0–30 |
| Sampler | `dpmpp_2m` | the usual ComfyUI samplers |
| Scheduler | `karras` | `normal`, `karras`, `exponential`, … |
| Timeout | 600 s | 30–3600; how long one ComfyUI job may take |
| ComfyUI URL | `http://127.0.0.1:8188` | loopback lets the plugin start the server itself |
| Save recipes | on | after each job, how it was made (prompt, model, seed, settings) goes to `<Pictures>/Krita Atelier/Recipes/<document> · <tag>` (never next to the photo); off, nothing is written |
| Start the local model with Krita | on | when Krita opens and Ollama is not running, the plugin starts it once, so prompts are translated from the first job; if it cannot, the **Start** button stays |

**Save settings** writes `~/.config/krita-atelier/settings.json` (or `$XDG_CONFIG_HOME/krita-atelier/`)
atomically and applies the values immediately; a new URL rebuilds the client and the thumbnails.
The file is optional and validated field by field: an unknown key, a wrong type, an out-of-range
number, an unknown sampler or a malformed URL falls back to its default instead of failing a job.
Edit it by hand if you prefer, then reopen Krita.

Only SDXL checkpoints are chosen: the operations use SDXL IP-Adapter, Fooocus inpaint and ControlNet
models, so SD 1.5 and v-prediction checkpoints installed for Krita AI Diffusion are never
chosen. Every result line and recipe names the checkpoint it used.

## Using the docker

Open **Settings > Dockers > Krita Atelier** with a document open. The panel follows Krita's
language (English or Spanish).

The docker has two layouts. Narrow (docked beside the canvas) it stacks everything: the groups
and their sections on top, the job and status lines below. Float it (or drag it to a second
monitor) and widen it past 900 px and it switches to the wide layout: the groups in a column on
the left, the section in the middle and the seed, progress and status in a column on the right,
with the canvas still in view.

The texts you type belong to the image in front: open or switch to another image and its fields
start empty; come back and the first image's texts are there again. The seed, the save folder
and the settings are the same for every image.

The panel groups its tabs by subject, each tab with its own inputs and its own run button:
**Create** (Create, References, Painters and styles, Expand); **Photo** (Straighten, Develop,
Reduce noise, Sharpen, Finish, Back to photo, Light Lab, Upscale); **People** (Portrait, Enhance
details, Fix limbs, Change face, Wardrobe, Hair, Expression); **Landscape** (Landscape, Clean up the scene,
with Remove clutter and Smooth artifacts);
**Objects** (Detect, Background, From another image, Remove, Replace, Modify, Humanize, Add
object, Integrate); **Output** (Save, Settings). Above the tabs sits the local-model switch; below them sit **Seed** (empty for a random seed), **Cancel**, the progress
bar and the status lines, shared by every tab. The progress bar starts at the click: while the local model prepares a text or describes the canvas it says so, Cancel drops that preparation, and the box to check a prepared text appears under the tabs, scrolled into view.

1. **Create**: write a prompt and press **Improve text**: the positive and negative prompts appear and can
   be edited. With **Use the local LLM (Ollama)** ticked the local model translates and rewrites it
   (off the GUI thread) and a notice says which engine wrote the prompts; without it, a prompt that
   is not in English is used as written. Choose **Photorealism** (the photographic model, RealVisXL) or
   **Drawing or painting** (the artistic model, ZavyChroma XL; Nova Anime XL for anime or manga).
   With a drawing or painting, tick **Use the chosen painters and styles** to generate with the
   painters and styles chosen in their tab.
2. **References**: add images (with the button, or by dragging image files onto the tab; weight 0.6
   by default) that guide generation and the painters and
   styles, and analyze them to answer the creative interview. Each row says what its photo lends:
   **Everything** (the default, IP-Adapter as before), **Style** (IP-Adapter style transfer: the
   look, not the content), **Composition** (IP-Adapter composition: the layout), **Structure
   (depth)** (the 3D layout of the photo, read by Depth Anything V2 and followed through the SDXL
   union ControlNet; the weight is its strength) or **Colour palette** (its dominant colours are
   named and added to the prompt; the weight is their emphasis). **Only in selection** keeps the
   current selection as the area an Everything, Style or Composition photo guides. **Describe the
   set** asks the local vision model for the look the references share; the **Shared mood** field
   (editable, English phrases) is added to the prompt of Create and Painters and styles when it is
   not empty.
3. **Painters and styles**: browse the tabs **By style** (movements and techniques with their
   painters), **By painter** (with periods such as Picasso's Blue Period or La Tauromaquia) or
   **Popular** (animation such as Pixar-style 3D or classic Disney, comics such as Mafalda or
   Peanuts strips with their authors, video games such as GTA or Minecraft, and hand drawing such as
   coloured pencils or a child's crayons; each shows an example the plugin rendered itself, only to
   show the style: FLUX.2 Klein paints from its words, since a whole example leaked its scene into
   the picture), or type in the
   search box (accent- and typo-tolerant, English or Spanish names). Add items with double-click or
   **Add selected** and set each weight (0.1–2.0). **Apply to canvas** repaints what the canvas shows
   with every chosen technique (image-to-image at **Strength** 0.1–0.95, default 0.8: low keeps the
   picture, high lets the technique repaint it). The prompt leads with the painter or style and its
   own technique, then the description, so each painter keeps their look. A painter lends the
   technique, never their face: the prompt asks for a painting *in the style of* the painter and the
   negative prompt pushes away their self-portrait, so the people in the canvas keep their own
   faces. A strong repaint still redraws faces as other people, so **Keep the faces** (0–1,
   default 0.6; 0 is off) finds each face with SAM 3.1 and guides the repaint with a crop of it
   through the face IP-Adapter, acting only in a soft ellipse around that face (up to 4 faces):
   the people stay recognisable while everything, bodies and clothes included, takes the full
   technique. Higher keeps the faces closer to the photo (0.9 is a photo). With **Paint the
   people with a painting model** (on by default when `PaintersCheckpoint_1.1.safetensors`,
   Painter's Checkpoint from Civitai, is installed) a painting technique repaints the canvas a
   second time with that model and keeps its people, faces too, over the first repaint through
   the soft-edged people mask: the people look painted and stay recognisable while the rest keeps
   the painter's look (ZavyChroma). It takes twice the time when the canvas has people. **Technique on
   people** (0–0.95, default off) can also repaint the people SAM finds more lightly than the
   rest (for example 0.4): both repaints run in one graph and are joined through the people mask
   with a soft edge, so each technique is still one layer. **Style image** (0–1,
   off by default) adds the technique's example image as an IP-Adapter style guide: flatter and more
   graphic, useful for pop art, but painters then look more alike. **Keep the image** (0–1, default 0.45; 0 is off)
   holds the outlines of the canvas with the SDXL union ControlNet
   (`xinsir-controlnet-union-sdxl-1.0-promax`, installed by Krita AI Diffusion), so a high strength
   changes the painting technique without redrawing the scene; without that file the technique
   repaints without it. Each technique becomes a "Technique: …" layer mixed
   at its weight, and **Per region** puts the first technique only in the selection (the subject)
   and a second one, if chosen, outside it; with one technique the rest of the picture stays as it
   is. The subject is the active selection (drawn by hand, or **Detect → Make it the
   selection** for several people or objects); without a selection, the subject found in **Finish**. The **Description** says what the canvas shows, so the subjects are kept. **Describe** asks the local vision model to write it (only when you press it; read and edit the sentence before applying). Under it, **Techniques** lists each chosen painter or style with its share of the image in percent and what it brings. A description you write is translated like the other texts. With **Keep the image** on, the description may stay empty; otherwise you are asked to write it or press Describe. An empty canvas is refused. **Show technique examples** renders a thumbnail per
   technique. The catalog has 320 painters and graphic artists, 48 periods and 120 styles, among them
   manga, anime, comics, science-fiction concept art, cyberpunk and graphic techniques such as pixel
   art, cel shading and halftone (`krita_atelier/catalog/catalog.json`).
   Styles that FLUX.2 Klein cannot mix are not offered together, because on a real portrait it kept
   only one of each pair: a monochrome look and a vivid colour one (grisaille and fauvism), two
   physical media (oil impasto and watercolour, pixel art and fresco), a photographic finish and a
   fragmented or abstract one (photorealism and cubism). The picker says which one is in the way;
   with **Per region** they paint two places, so they are allowed. Painters never clash: mixing a
   painter with a style is the point (`krita_atelier/catalog/style_clashes.py`).
4. **Remove**, **Replace**, **Modify** and **Add object** each have their own **Mark with brush** and
   **Clear mark**, with their own mark layer and colour: remove red (`Atelier mark: remove`), replace
   blue (`Atelier mark: replace`), modify green (`Atelier mark: modify`) and add-object yellow
   (`Atelier mark: add`). The button creates (or shows again) that semi-transparent layer, makes it
   active and switches to Krita's freehand brush with the operation's colour; paint over the target.
   Every mask panel (marks, Portrait, Landscape) also has **Line** (Krita's polyline in the mask's
   colour and brush: click the start, each bend, double-click the end; for cables and wires) and
   **Polygon** / **Polygon −** (Krita's polygonal selection tool: each new closed polygon is
   painted into the mask, or taken out of it; a selection already there is left alone; it stops
   when another tool is chosen, the tab changes or a job starts).
   Remove, Replace and Modify use the painted pixels of their own mark as their mask (without a
   visible mark they use the active selection). A job that succeeds uses its area up: the mark is
   deleted, or the selection is deselected (a mark you hid is then kept); Add object takes the feet (bottom centre) and height
   of the object from the yellow mark. Every mark is hidden while a job reads the image; after a
   successful job only that operation's mark is discarded, and a failed or cancelled job keeps it to
   retry. A Phase 1 document with a single `Atelier mark` layer gets it renamed to the operation's
   mark with its paint intact.
   **Replace** works in two steps, because filling the mark with the new object's description often
   painted background only: what the mark covers is removed like **Remove** does (the "Replaced
   object" layer), then the new object is added like **Add object** does, generated alone, standing
   on the bottom centre of the mark and as tall as it. A failure in either step leaves no layer and
   keeps the mark.
5. The texts of **Replace** (the new object), **Modify** (the change, with **Strength** 0.2–0.9,
   default 0.55), **Add object** (with the light side) and **Expand** (an optional description of what
   continues outside, plus the pixels per side) are prepared automatically before
   their job, or on demand with **Improve text**, for the model the tab runs on (SDXL or FLUX.2
   Klein); the prepared text is checked before the job (once per text, see
   [Text preparation](#text-preparation)), and the recipe keeps the original typed text. **Upscale** offers
   ×2 and ×4.
6. **Finish**: choose the subject, then apply colour (full, black and white, sepia, colour only on
   the subject) and finishing effects as layers. **Find subjects** lists every person and object in
   the picture with their parts (Detect's own search; the subject field, when filled, says what to
   look for): click one or several and together they are the subject, coloured on the canvas.
   **Find subject** still finds one by name, and replaces the picks.
   Each effect has a **strength** slider (10–200 %). **Develop** works on the whole photo or,
   with **Only in the selection**, on the selected part only: select it with **Detect → Make it the
   selection** or by hand, add (Shift) or take away (Alt) parts with Krita's selection tools. The
   next slider move follows a new or edited selection (**Use the selection again** redraws at once).
   **Back to photo** repaints the whole picture, or only the selection, as one real camera
   photograph, so what was added, drawn or changed takes the photo's light, shadows, colour, grain
   and focus. SDXL repaints at a denoise from the **Strength** (0.2–0.65) keeping the canvas edges
   with the union ControlNet when installed; FLUX.2 Klein edits the canvas into a photo and the
   strength is its layer's opacity. The result is a "Back to photo" layer. **Passes** (1–10) run
   it again on its own result, a layer each; with **Alternate SDXL and Klein** each pass runs both
   models, the chosen one first (5 is 5 SDXL and 5 Klein passes: a drawing gets to a photo fastest
   that way).
7. While a job runs, the progress bar shows its stage (Uploading, Generating 12/30, Refining 5/30,
   Adding layers) and the step of the operation (e.g. "step 2 of 3"); the sampler steps come from
   ComfyUI's websocket, and the bar stays busy when the websocket is not available. The status lines
   show whether ComfyUI is reachable, the running job, the last result (new layer, recipe path or the
   unsaved-document warning) and errors. **Cancel** interrupts the running ComfyUI job.

Note: **Generate** uses your edited positive/negative prompts as long as the prompt, style and
techniques are unchanged since **Improve text**; otherwise it improves it again and refreshes both fields.

### When the server is not running

Krita AI Diffusion terminates its managed ComfyUI when Krita closes, so after a restart nothing
listens on 8188 until a server starts. When the status line says ComfyUI is not reachable and the URL
is loopback, the panel offers **Start server**: it runs the same command AI Diffusion uses (its
virtualenv, `main.py --port <port>`, `ONEDNN_MAX_CPU_ISA=AVX2`) in the background, waits for it and
logs to `~/.cache/krita-atelier/comfyui.log` (rotated at 2 MB). The plugin stops only the server it
started, when Krita quits. A remote or cloud URL never shows the button: that server is used as
written and started elsewhere.

## Diagnostics

```bash
python3 -m krita_atelier doctor
```

Prints the package and Python versions, the settings file and whether it exists, the ComfyUI URL and
reachability, whether the managed install is present and can be started, the start-log path and the
local model state. It needs neither Krita nor PyQt5, and every probe degrades to a readable value, so
it works exactly when something is broken.

## Operations

`krita_atelier/operations/` holds the use cases that run inside Krita on the active document. Each one
adds new, named layers made with Krita's tools, never changes existing layers, and returns an
`OperationResult` (layer, recipe, recipe path, warnings). The recipe is saved to
`<Pictures>/Krita Atelier/Recipes/<document> · <tag>/` (`export_names.recipe_folder`; the tag
keeps two photos named alike apart; `$ATELIER_PICTURES` overrides the Pictures folder, as the
tests do); an unsaved document gets the `document_not_saved` warning instead. Save → recipes also
copies the `<document>.atelier/` folders older versions wrote next to the photo.

| Function | Module | Result |
|----------|--------|--------|
| `generate(doc, prompt, style, techniques, references, seed)` | `generate` | "Generated" layer at the document size; references are IP-Adapter photos (path or `(path, weight)`) |
| `remove(doc, selection, prompt="")` | `remove_object` | "Removed object" layer with a "Removed area" transparency mask from the grown, feathered selection |
| `expand(doc, left, top, right, bottom, prompt="")` | `expand_canvas` | canvas grown with Krita's resize; "Expanded area" layer masked to the new area |
| `upscale(doc, factor)` | `upscale` | document scaled x2/x4 with Krita; "AI upscale" layer on top |
| `add_object(doc, prompt, feet_x, feet_y, height, light_from)` | `add_object` | "Added object" group (shadows, filter masks, rim light) plus an "AI refine" layer |
| `replace(doc, selection, prompt)` | `replace_object` | "Replaced object" layer (the old object removed) with a "Replaced area" transparency mask, then the new object as an "Added object" group and its "AI refine" layer |
| `modify(doc, selection, prompt, strength=0.55)` | `modify_area` | "Modified area" layer (inpaint at denoise = strength, 0.2–0.9, guided by the existing content) with a "Modified area mask" |
| `mix(doc, prompt, choices, masks, source="prompt", strength=0.7, fidelity=None)` | `technique_mix` | one "Technique: …" layer per chosen technique, mixed at its weight; `source="canvas"` repaints the visible canvas (image-to-image) instead of generating from the prompt, and `fidelity` (0–1) keeps its edges through the SDXL union ControlNet |
| `background.remove(doc, subject, refine=False)` | `background` | "Subject" layer (the picture with a transparency mask from the subject's Grayscale8 mask, optionally refined by BiRefNet) on top; the other top-level layers hidden |
| `background.change(doc, subject, backdrop, light=0.5, light_from="left", shadow=False, refine=False, klein=False)` | `background` | "New background" (`workbench.backdrop.Backdrop`: colour, gradient, image or generated), "Contact shadow", "Subject" and "Subject light" over the untouched photo |
| `transfer.transfer(source, mask, target, refine=False, box=None)` | `transfer` | "Transferred object" layer in `target`: the object (a Grayscale8 mask over `source`) cut out of `source`, scaled into `box` or set low in the middle, made the active layer |
| `looks.wardrobe(doc, words, garment="clothes", reference=None, region=None, room=None, variants=1)` | `looks` | "New clothes" layer limited to the garment (the region, else what SAM 3 finds), from catalogue phrases and/or a garment photo; refuses words that remove or reduce clothing |
| `looks.hair(doc, words, region=None, room=None, variants=1)` / `looks.expression(...)` | `looks` | "New hair" / "New expression" layer limited to the hair or the face; with `variants` > 1 a group of numbered layers, the first shown |
| `light_lab.light_layers(doc, setup, region="whole", mask=None, depth=None)` | `light_lab` | "Atelier light" group: "Shadows" and one layer per light of `setup` (workbench.light.Setup), shaped by its field and the depth, limited to the region |
| `light_lab.relight(doc, setup, words="", region="whole", mask=None, seed=None)` | `light_lab` | "Atelier relight" group: Klein's relit picture as low frequencies, the photo's high pass in Grain merge |
| `light_lab.iclight_relight(doc, setup, words="", region="whole", mask=None, keep_background=False, seed=None)` | `light_lab` | The same group from IC-Light (SD 1.5): new light and background (the detail only on the subject) or the photo's own background kept |

`mark.mask_selection(doc, operation)` gives the selection for remove / replace / modify: the painted
pixels of that operation's visible mark (`mark.ensure_mark(doc, operation)`,
`mark.clear_mark(doc, operation)`), else the active selection; `mark.mark_bbox(doc, "add")` gives the
yellow placement box. Each operation also takes `on_progress`, called with `progress.ProgressEvent`
(stage, index, count, sampler value/maximum) for every stage and step.

The colour and finishing use cases add or remove only their own named layers:
`selective_color.apply_color(doc, mode, masks, keep_in_colour=True)` adds "Atelier desaturate"
(Saturation blend) and, for sepia, "Atelier sepia tint" (Color blend), with a transparency mask for
per-object colour; `finishing.apply_finishing(doc, options, subject_mask)` adds "Atelier tone",
"Atelier focus", "Atelier depth of field", "Atelier vignette" and "Atelier grain";
`options.strength` (effect → percent, 10–200, 100 when missing) scales each filter's own values
through `plan.finishing_settings` (gamma, sharpening amount, blur radius; the vignette's and the
grain's opacity), the panel's slider beside each effect. Focus and depth of
field need the subject mask from `vision.segment`; `clear_colour`/`clear_finishing` remove them.
With DA3-Small in ComfyUI (`models/geometry_estimation/depth_anything_3_small.safetensors`,
Apache-2.0) `finishing.depth_area` measures the photo's depth and SAM's sky, and depth of field
blurs more the further a place is from the subject's depth; without it, everything outside the
subject is blurred alike.

Every function also takes `engine` (anything with `upload`, `run`, `download`; default
`ComfyClient()`; `run(graph, timeout, progress=callback)` is used only when progress is requested) and
`settings` (`jobs.OperationSettings`: checkpoint, steps, CFG, sampler, timeout), which the docker
fills from the Settings tab. With a selection, `plan.placement_from_selection(x, y, w, h)` gives the
feet and height for `add_object`. Operations are synchronous and call Krita, so they run on the GUI
thread; the docker moves their engine calls to a worker thread (`krita_atelier/ui/worker.py`).

## Architecture

| Path | Responsibility |
|------|----------------|
| `krita_atelier/ui/` | the docker (tabs, worker threads, i18n, payload texts) |
| `krita_atelier/operations/` | one use case per file: new layers only, recipes, progress events |
| `krita_atelier/workbench/` | thin helpers over Krita's node, filter and mask API |
| `krita_atelier/comfyui/` | HTTP + websocket client, workflow graphs, managed server start/stop |
| `krita_atelier/prompting/`, `interview/`, `vision/` | prompt enhancement (rules and Ollama), the creative interview, segmentation and analysis |
| `krita_atelier/catalog/` | painters and styles catalog with accent- and typo-tolerant search |
| `krita_atelier/config.py` | the validated settings file |
| `krita_atelier/__main__.py` | `doctor` |

Pure modules (prompting, recipes, comfyui, catalog, config) import without Krita; only the docker and
the operations need it.

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| The docker is not in **Settings > Dockers** | rerun `scripts/install.sh`, restart Krita, check `kritarc` has `enable_krita_atelier=true` |
| "ComfyUI not reachable" | press **Start server** for a loopback URL, or start the server in Krita AI Diffusion |
| "Start server" fails | read `~/.cache/krita-atelier/comfyui.log`; the managed install must be complete (Krita AI Diffusion can reinstall it) |
| ComfyUI is reachable but every job fails | `python3 -m krita_atelier doctor`; check the checkpoint name in **Settings** exists in ComfyUI |
| "Local model not running" | `scripts/ollama.sh start`; the model is `gemma3:4b` |
| "The graphics card ran out of memory" | a job that runs out of GPU memory already freed ComfyUI's cached models and ran once more; close other GPU work (Krita AI Diffusion, games) and retry |
| "The job was cancelled in ComfyUI" | another program using the same server (Krita AI Diffusion) cancelled it; run it again |
| Everything is slow | close other GPU work; the local model unloads after each answer, SDXL does not |

Common engine failures are shown as what to do; hover the message for ComfyUI's own text.
Run `python3 -m krita_atelier doctor` first for any of these; paste its output in a report.

## Known limitations

- **Cancel** marks the job cancelled and sends ComfyUI `/interrupt`, but it cannot abort an HTTP
  request already in flight: the docker shows the cancellation when the request returns or reaches
  `request_timeout` (30 s by default).
- ComfyUI's `/interrupt` is server-wide: it also stops whatever job the server is running, including
  one queued by another client.
- Closing or switching the document while a job runs ends that job and shows an error; layers the job
  already added stay in the document it started on.
- Sampler-step progress comes from ComfyUI's websocket. When `/ws` is not reachable the job still
  finishes by polling, but the bar stays busy with no step count until it ends.
- "Mark with brush" switches Krita to the freehand brush, its color and size only when a real window
  with a view exists; headless Krita can only create the mark layer.
- One job at a time: the panel ignores a second request while a job runs.
- Technique thumbnails are cached per subject, checkpoint, steps and references; changing any of them
  renders them again.
- A remote ComfyUI URL is used as written; the plugin never starts or stops a server it did not start.

## Weighting a phrase

Any prompt can give a phrase more or less weight with ComfyUI's syntax: `(red hat:1.4)` (40 % more),
`(red hat)` (1.1), `((red hat))` (1.21), `(background:0.7)` (less). Keep weights between 0.7 and
1.5; above about 1.6 colours burn and shapes deform. The weights reach the model as written,
also through the local model's translation: it is told to keep them, a weight written without
brackets (`red hat:1.4`) is bracketed again, and a weight it drops is put back on the translated
phrase (translated on its own when needed); nothing is added in the user's language.

## Local LLM (optional)

The local model powers text preparation, reference analysis, the vision check and the interview.
It is optional: without it the rule-based enhancer runs for SDXL and nothing is translated (the
docker says so).

### Text preparation

With **Use the local LLM (Ollama)** on, every text you write is prepared the same way, whatever its
language: translated when needed and improved for the model that reads it.

- SDXL texts (the prompt, Replace, Modify, Add object, Expand, Back to photo with SDXL, the
  description of Painters and styles) become an English prompt with its negative.
- FLUX.2 Klein texts (the Create prompt and the Painters and styles description on Klein,
  Replace, Modify, Remove and Add object on Klein, Back to photo with Klein alone, the look details of Wardrobe, Hair and Expression, the generated background, the Light Lab
  words for Klein and IC-Light) become one clear English instruction, never a list of tags; the
  model is told what the words describe (the new hairstyle, the light…), so a fragment such as
  "con raya al costado" stays about the hair.
- SAM 3 texts, what to find (the Background and Finish subject, Transfer's and Integrate's object,
  the Humanize subject), become a short English noun phrase ("camisa azul" → "blue shirt").

When the prepared text differs from what you wrote, the box under the tabs shows both before the
job: **Use prepared text** runs it, **Keep my text** runs your words as written and remembers that
choice for that exact text, and **Edit text** leaves the prepared text in the field to correct.
**Improve text** prepares the field on demand for the tab's model. With the local model off, SDXL
texts are improved by the rules and Klein and SAM 3 texts are used as written; when the model does
not answer, the notice says your text is used as written.

This machine has a **user-space** install, no sudo and no systemd service:

- Ollama v0.40.15 at `~/.local/opt/ollama`, server at `http://127.0.0.1:11434`.
- `scripts/ollama.sh start|stop|status` starts it after a reboot (it does not start by itself).
- `gemma3:4b` (3.4 GB, text + image) is the model.
  `~/.local/opt/ollama/bin/ollama pull gemma3:4b` if it is missing.
- The client sends `keep_alive: 0`, so the model leaves the 6 GB of VRAM after each answer and never
  shares it with SDXL.

## Development

Run the unit tests (stdlib only, no Krita needed; the Krita and server tests skip themselves):

```bash
python3 -m unittest discover -s tests -t .
```

CI runs the same command plus a byte-compile for Python 3.10 and 3.12 on every push and pull request
(`.github/workflows/tests.yml`).

Run a module with Krita's scripting API headless (used by the Krita tests in `tests/krita/`):

```bash
ATELIER_RESULT=/tmp/result.txt KRITA_EXTRA_PATH="$PWD/tests/krita" scripts/krita-headless.sh plugin_loads
```

### Krita integration tests

The workbench adapter (`krita_atelier/workbench/`) builds layers, groups, filter masks and
transparency masks with Krita's own API. Its integration tests drive the real Krita AppImage headless
(they need a display, e.g. `DISPLAY=:0`) and are skipped unless enabled:

```bash
ATELIER_KRITA_IT=1 python3 -m unittest tests.test_integration_krita -v
```

Each run writes a `.kra` and a PNG into a fresh temporary directory and removes it afterwards.

The operations run against a fake engine in Krita; add `ATELIER_COMFY_IT=1` (ComfyUI at
`http://127.0.0.1:8188`) for a real `generate`:

```bash
ATELIER_KRITA_IT=1 python3 -m unittest tests.test_integration_krita_ops -v
ATELIER_KRITA_IT=1 ATELIER_COMFY_IT=1 python3 -m unittest tests.test_integration_krita_ops -v
```

The docker panel is driven programmatically in Krita with a fake engine; the progress bar, the brush
mark and replace/modify have their own module:

```bash
ATELIER_KRITA_IT=1 python3 -m unittest tests.test_integration_krita_ui tests.test_integration_krita_mark -v
```

The real ComfyUI websocket progress (a 512x512, 4-step job) is checked with:

```bash
ATELIER_COMFY_IT=1 python3 -m unittest tests.test_integration_comfy_progress -v
```

The real Ollama path (translation and analysis) is checked with:

```bash
ATELIER_OLLAMA_IT=1 python3 -m unittest tests.test_integration_ollama -v
```

## License

Krita Atelier is free software: you can redistribute it and/or modify it under the terms of the GNU
General Public License as published by the Free Software Foundation, either version 3 of the
License, or (at your option) any later version. See `LICENSE`.

The plugin ships no model weights. The models it uses are downloaded by you under their own
licences, some of them non-commercial; `CREDITS.md` lists them with the software the plugin works
with and the attribution the CC BY 4.0 models ask for.
