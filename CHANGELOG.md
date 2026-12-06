# Changelog

All notable changes to Krita Atelier are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Develop > **Develop with Klein**: what no filter does (Real HDR, Recover the sky, Clear the
  haze) is ticked, and the sliders go with it in words. FLUX.2 Klein develops the photo; only its
  light is kept, with the photo's own detail, in an Atelier develop (Klein) group under the live
  develop group. The sliders go back to zero (Detail stays) to fine-tune it live, and the group's
  opacity says how much shows.
- Integrate: a pasted object that still sits on its own rectangle of background is cut out
  first. BiRefNet's matte goes on the pasted layer as a "Cut-out" transparency mask (editable,
  nothing erased) and the mark keeps only the object, so SDXL or FLUX.2 Klein integrate the object
  and not the rectangle. Without BiRefNet, or for a layer that is already a shape, nothing changes.
- Back to photo with nothing written in "What it shows": with the local model on, gemma3 first
  describes the picture (subjects, colours, setting, light, no medium or style) into the field,
  and Back to photo runs with it, so the photo keeps what the picture shows.
- Back to photo, Modify and Integrate with FLUX.2 Klein: the Strength is how much Klein changes,
  through the keep LoRA when installed (the layer stays opaque for the fine tuning in Krita), else
  the result layer's opacity. Modify's and Integrate's Strength now work with Klein (0.1 to 1,
  starting at 1, the whole edit) and each model keeps its own value.
- Painters and styles > Strength with FLUX.2 Klein: when the keep LoRA
  (`f2k_4B_consist_20260314.safetensors`) is installed, the strength is said to Klein through it
  (weight 1 - strength), so Klein itself paints less of the style and every value is a whole
  picture; the layers stay at full opacity for the fine tuning in Krita. Without it, the strength
  is still the opacity of the "Klein techniques" group.
- Remove > Cover and fill with nothing named: when the erase-v1 LoRA
  (`erase_v1/erase_v1_diffusers.safetensors`) is installed, Klein erases the marked object with the
  mark as a second image, shadow and reflection included; without it, MAT or LaMa fills the mark
  as before.
- Landscape > Clean up the scene > Remove clutter: **Remove with Klein** comes first. The ticked
  kinds (cables, poles, lamps, signs, trash, cones, antennas, people, cars) and an **Also remove**
  field become a prompt, and FLUX.2 Klein takes them out of the whole photo with no mask. Only
  what Klein changed goes on the Cleaned layer: its colours are matched to the photo's, so no
  silhouette of a pole shows in the sky, and the rest keeps the photo's own pixels. Find, the cyan
  mark and **Fill the mark** (formerly Clean up) stay for what is hard to name.
- **Popular** / **Populares** tab in Painters and styles: 20 new styles in four groups, animation
  (Pixar-style 3D, classic Disney, claymation, a TV cartoon like The Simpsons, Studio Ghibli),
  comics (strips like Mafalda, Peanuts and Calvin and Hobbes), video games (GTA, Minecraft, Zelda:
  Breath of the Wild, Fortnite, Borderlands, NES 8-bit, PlayStation 1 low-poly) and hand drawing
  (coloured pencils, a child's crayons, markers, ballpoint, chalk on a blackboard), next to the
  existing anime, manga, comics, pixel art and cel shading. Each style shows an example the plugin
  rendered itself (`scripts/render_styles.py`); the painting uses only its words, because a whole
  example as a reference leaked its scene into the picture. The two picker modes are now tabs.

- **Fix limbs** / **Corregir extremidades** (People): paint the brown mark over a badly made
  arm, leg or hand and write how it should be; the mark is erased with MAT and FLUX.2 Klein draws
  the limb anew on a "Fixed limbs" layer. On real broken images (a three-legged gymnast, a
  breakdancer's twisted legs) it drew two clean legs with their feet, from Spanish or English
  words. A DWPose skeleton guiding SDXL was tried first and dropped: it fails on such bodies.
- Humanize: **Mark which** / **Marcar cuál** picks which of several animals or objects change,
  with a stroke on each one (the lime mark Wardrobe, Hair and Expression use for the person);
  without strokes every one found changes, as before. With the local model on, the word can be
  left empty: the vision model names what each stroke (or the selection) points at and writes it
  in the field (on a real cat and teapot: "orange cat", "teapot"); strokes on different kinds are
  refused.
- Painters and styles does not offer together styles that FLUX.2 Klein cannot mix (on a real
  portrait it kept only one of oil impasto + watercolour, grisaille + fauvism, pixel art + fresco,
  charcoal + stained glass, photorealism + cubism); Per region still allows them, and painters
  never clash.
- Hair does not offer colours that need length (ombre, balayage; highlights on a buzz or crew
  cut) with a short cut.
- Wardrobe offers whole outfits only for all the clothes and each garment's own kinds otherwise
  (shirts, jackets, coats, dresses, trousers, skirts, shoes, hats); a garment photo replaces the
  catalogue look instead of being added to it with "and".
- Expression is now two choices, the expression and its **Eyes and mouth** action; actions that
  contradict or repeat the expression are not offered, the strength applies to the expression
  only, and four mixes checked with FLUX.2 Klein (bittersweet, nervous smile, tears of joy,
  menacing smile) are named "Mix: …". The details hint no longer suggests a smile.
- Wardrobe, Hair and Expression: a "Mark who" brush dab picks the person to change when the photo
  has several; it is only a reference, not a mask, and a dab that touches nobody says so.
- Objects > Humanize: FLUX.2 Klein gives an animal or an object human traits from a 0-100 %
  control that adds concrete changes in order (eyes, smile, face, arms and hands, standing
  upright, proportions, skin, clothes), each of which can be switched off, keeping the animal's
  fur and colours, ears and tail as chosen. Separate words for animals and objects, a tight crop
  around the subject, and a note when its shape changes a lot.
- Expression has a Strength control, from a barely visible hint to an exaggerated expression
  (5 steps, Natural in the middle as before). FLUX.2 Klein's distilled model cannot change a face
  part way, so the strength is said in words in its instruction and the steps are approximate;
  the recipe keeps the chosen strength.
- Hair shows a thumbnail of each hairstyle in its list and a larger preview of the chosen one;
  the 27 thumbnails were painted once by FLUX.2 Klein on the same neutral head
  (`scripts/render_hairstyles.py`, run again when the hairstyles change).
- The painter and style picker marks with ◆ each painter that FLUX.2 Klein paints from a detail
  of one of their real paintings; the tooltip names the painting, a painter without one says it
  is painted from the name and description only, and a line under the list explains the mark.
- A local quality judge for the variants of Wardrobe, Hair and Expression: the plugin's ComfyUI
  node (`comfyui_nodes/atelier_judge`) measures the face's identity, the seam at the region's
  edge and the change outside it; the best variant comes first and every layer shows its score.

- Photo > Light Lab: a third engine, IC-Light (SD 1.5), with the photo's detail kept on the
  subject; Keep the background uses the photo's own background. Optional: it needs
  ComfyUI-IC-Light, its two models and Realistic Vision V5.1, and says which are missing.

- A wide layout for the docker: floated or widened past 900 px, the groups go to a column on the
  left and the job and status lines to a column on the right.

- Photo > Light Lab: 42 lighting presets in six families fill the controls (direction,
  elevation, intensity, hardness, kelvin or gel colour, ambient fill, shadow depth, fill and rim
  lights); light layers without AI (editable, shaped by DA3 depth) or FLUX.2 Klein's relight with
  the photo's detail kept by frequency separation; whole picture, subject, background or
  selection; before / after and the user's own presets.

- People > Wardrobe, Hair and Expression: FLUX.2 Klein changes only the clothes, the hair or the
  face (the selection, or what SAM 3 finds, with room around it) to a catalogue look and/or the
  user's words; Wardrobe takes a garment photo too and refuses words that remove or reduce
  clothing; up to four variants, each on its own layer.

- Objects > From another image: an object selected (or named, found by SAM 3) in another open
  image is brought into the picture on its own layer, inside the picture's selection or low in
  the middle, its edge optionally refined by BiRefNet; then Krita's Transform tool and Integrate
  finish it.

- Objects > Background: **Remove background** puts the subject (the selection, or Find
  subject's) on its own layer over transparency, the other layers hidden, not changed;
  **Change background** puts a colour, a gradient, the user's photo or one described in words
  (SDXL or FLUX.2 Klein) behind it, with the subject's light matched to it and a contact shadow,
  each on its own layer. **Refine the edge with BiRefNet** follows the photo's edge first.

- Painters and styles with FLUX.2 Klein paints a public-domain painter from a detail of one of
  their real paintings (Wikimedia Commons, public domain), read as image 2: closer brushwork and
  palette. The whole painting leaked its content and the painter's face into the picture; a
  detail with only paint did not. "Paint from a real painting" (on by default) turns it off, and
  the result says which painting was used. 114 of the 163 public-domain painters have a work;
  the others keep the text-only instruction.
- Portrait: with Krita Atelier's face parsing node in ComfyUI (`comfyui_nodes/atelier_faceparse`,
  BiSeNet, code MIT; its CelebAMask-HQ weights are non-commercial and user-downloaded) the eyes,
  eyebrows, nose, lips and skin come from the parser, whose verdict wins for those parts; without
  it SAM 3.1 finds them as before. On a real photo of two faces cut by the frame, SAM found only
  skin (and "lips" around an eye); the parser found eyebrows, eyes and nose, and the under-eyes
  followed.

- Integrate: with Krita Atelier's PCT-Net node in ComfyUI (`comfyui_nodes/atelier_pctnet`,
  PCT-Net CNN, MPL-2.0, 8.8 MB) the colour step harmonizes the object to the photo's light and
  colour, dosed by Colour match; without it the colour match is used. On 12 objects recoloured on
  purpose in real photos the error to the original was 14.1 against 26.0 for the colour match,
  which left halos and once made the object worse; the recipe says which method ran.

- Back to photo: **Passes** (1–10) run it again on its own result, a layer each; with
  **Alternate SDXL and Klein** each pass runs both models, the chosen one first (5 is 5 SDXL and
  5 Klein passes).

- Finish: **Find subjects** lists every person and object in the picture with their parts, the
  same search as Detect; click one or several and their union is the subject of Focus, Depth of
  field and per-object colour, coloured on the canvas. Find subject by name still works and
  replaces the picks.
- Finish: a **strength** slider beside each effect (10–200 %, 100 % the effect as before), on
  once its effect is chosen. It scales the filter itself: brighter shadows for Tone, more
  sharpening for Focus, a wider blur for Depth of field, a darker Vignette, a stronger Grain.
- Develop: **Only in the selection** limits every control to the selected part of the photo
  (Detect → Make it the selection, or drawn; edited with Krita's selection tools); the next
  slider move follows a new or edited selection; unticked, the whole photo again.
- Painters and styles: **Per region** with one technique paints only the selection and keeps the
  rest of the picture; its label and help now say so.
- Masks: **Line** and **Polygon** in every mask panel (marks, Portrait, Landscape). Line takes
  Krita's polyline in the mask's colour and brush (straight lines for cables and wires); Polygon
  takes the polygonal selection tool and paints each closed polygon into the mask.
- Photo: **Back to photo** repaints the whole picture or the selection as one real photograph
  (SDXL image-to-image with a photo prompt and the canvas edges kept, or FLUX.2 Klein), so added,
  drawn or changed parts stop looking painted or pasted; a strength and a "Back to photo" layer.

### Changed

- Wardrobe, Hair, Expression and Humanize: a find that fills almost the whole picture is kept
  when the "who" mark points at it (a close-up cat), instead of being refused.
- Humanize: the shape-changed warning and the kept traits (fur, ears, tail) come only with a
  strong (51 %+) posture, proportions, skin or clothes; a word typed right after the model named
  something stays; clearing the used strokes never touches another image.
- Fix limbs: the user's words follow a colon ("Draw the person's missing limbs exactly as
  described: ..."), so an order the local model keeps reads as well as a description (a real
  breakdancer's "legs spread in a V" stayed a V).
- Humanize: a word the vision model wrote from the strokes is used once. After the run the word
  and the "who" strokes are cleared, so a new stroke makes the model look again instead of
  keeping the previous animal or object; a word typed by the user stays.
- Humanize: **Human traits to add** ticks which traits change (eyes, expression, face and arms
  at first; legs and feet are new, for animals), and each trait has its own strength slider, in
  four steps with concrete words per trait (Klein ignores "half human" or "strongly"). Before, one
  slider added traits in a fixed order. Arms replace the front legs and legs the hind legs, so no extra
  limbs appear. With the local model on, the picture's style is detected first and kept: a pencil
  sketch, a watercolour or a photo (checked on real pictures at 50 and 100 %). The recipe stores
  `strengths` (one per trait), `level` and `medium` instead of `percent`.
- The typed texts follow the image in front: another image starts with empty fields (they kept
  the first image's words until cleared by hand) and switching back brings its own texts again;
  the seed, the save folder and the settings stay.
- Humanize: from 50 % an animal is asked as one named character (a half-human cat, then an
  anthropomorphic cat standing upright) with its human traits listed; on a real cat the separate
  sentences hardly changed it at 50 and 75 %, the new words raised human hands at 50 % and stood
  it upright at 75 % on two seeds. 100 % gives a clothed character standing on two legs.
- Wardrobe, Hair, Expression and Humanize leave out what SAM 3 finds when it covers almost the
  whole picture (it sometimes took all of it for "dress"); when that is all it found, the panel
  asks to select the part instead of changing the whole photo.
- The language guess weighs Spanish against English words, accents and endings, so short
  fields such as "camisa azul" or "pelo corto rizado" are seen as Spanish (they passed as
  English and went untranslated), while a Spanish name in an English text (Coyoacán) does not
  turn it Spanish.
- Landscape > Clean up the scene: its first section, Clean up the photo, is now Remove clutter
  (Quitar estorbos), so it is no longer named like the tab that holds it.
- The Create prompt and the Painters and styles description on FLUX.2 Klein are prepared like
  every other free text when the local model is on.
- One name per concept: the Find tab is Detect and Change is Modify (as the hints already said),
  Enhance is Improve text like on every other tab, a tone's Intensity is Strength, Change face's
  selection option says it means the faces in it; in Spanish, Peinado is Pelo (it also changes
  the colour) and the expressions are nouns (Tristeza, Sorpresa…). The README lists the panel's
  groups.
- Every free text is prepared the same way, whatever its language, when the local model is on:
  translated when needed and improved. FLUX.2 Klein texts (Replace, Modify, Remove, Add object,
  Back to photo, the look details, the generated background, the Light Lab words) become one
  English instruction, and the SAM 3 fields (what to find) a short English noun phrase; they used
  to go as written. **Improve text** follows the tab's model. The check box now shows whenever the
  model changed the text, English included, and its new **Keep my text** button runs your own
  words and remembers that choice.

### Fixed

- Back to photo with Klein: words written as an order in the description ("Remove the vehicles")
  reached Klein as "It shows Remove the vehicles"; they are now sent as "Also: ...".
- Humanize no longer gives an animal a third front leg: on a cat lying on a table, "front legs lifted
  and turned into arms" kept the paws and added a leg. The arms now hold open human hands with five
  fingers in front of the chest at every level from moderate, which drew two hands and no front legs
  on a lying cat, a lying pencil dog, a sitting cat and a watercolour cat. Clothes stay above the
  waist (a shirt and a jacket, then a tie) unless the legs are human: trousers and shoes on an
  animal that keeps its hind legs drew a second, standing body in front of it.
- Back to photo with Klein (and every Klein edit) no longer leaves doubled, blurred edges once
  blended over the photo: the picture being edited is encoded at the size of the result instead
  of being rescaled to one megapixel, which made Klein shift edges by up to ~13 px of a 4032 px
  photo (worst near the borders).
- Light Lab no longer asks for a preset's mood ("red-orange sunset light") once the light
  contradicts it (a cold 9000 K light, a gel, a high sun); Kelvin is off while a gel is on, and
  Words and the depth are off for the engines that ignore them.
- Wardrobe's new clothes did not match their mask: FLUX.2 Klein was told to change "the clothes"
  whatever garment was chosen, so it repainted the whole outfit and the garment's outline kept a
  cut piece of it, and a longer garment or hairstyle was cut by the old outline with a hard
  edge. The instruction now names the garment ("Change only the skirt…"), and in Wardrobe and
  Hair SAM 3 finds the new garment or hair in Klein's result and adds it to the mask (only the
  pieces touching the region, softened like it).
- Painters and styles with FLUX.2 Klein no longer paint new people into the picture when the
  painter is painted from a detail of their painting: the painter's catalog phrase names what
  they painted ("sensual stylized figures" for Klimt), and Klein filled a plain background with
  those figures. The instruction now keeps only the clauses about the paint; the detail of the
  painting already carries the brushwork and the palette. A painter described in words only can
  still add figures of their own.
- The Light Lab's AI relight lost focus and detail: Krita's blur radius is a third of its number
  as a Gaussian's sigma, so the relit picture (about one megapixel, scaled up) brought its own
  soft details and a halo formed at strong edges. The plugin's new light transfer node
  (`comfyui_nodes/atelier_lighttransfer`, a guided filter on the GPU) splits the light and the
  photo's detail along the photo's own edges, over a radius that grows with the scale up; Krita's
  blur stays as the fallback. IC-Light's new background is no longer blurred.

- Back to photo with Klein dressed nude figures of a drawing as it turned them into a photo: its
  instruction now keeps exactly what each person wears, or does not wear. The SDXL prompt names
  no clothing (naming it brings clothing in); a low strength keeps the picture closest.

- Recipes cluttered the Pictures folder: every photo got a `<photo>.atelier` folder next to it.
  They now go to `<Pictures>/Krita Atelier/Recipes/<document> · <tag>`; Save still exports the
  old folders' recipes. The tests write to a temporary Pictures folder (`$ATELIER_PICTURES`).

- Masks: a job that used the active selection left it selected, and the next job (Per region,
  Develop) silently took it; it is now deselected. A mark hidden by the user was deleted by a job
  that used the selection instead; it is now kept. SAM's points and the Portrait/Landscape mask
  groups could reach the engine; every read of the photo now leaves out all of the plugin's
  helper layers.
- Marks: "Touch to remove" only worked for Clean up; every mark job now takes the touched pieces
  out first. A mark that was used up, cleared or replaced forgets its pieces and its Refine edge
  base (moving a Refine slider afterwards rewrote the old, consumed mark).
- Polygon painted a selection already on the canvas into the mask at once and made its mask
  layer active again four times a second; it now takes only new polygons and finds its mask
  once. **Polygon −** takes a polygon out of a mask.
- Mask panels: each colour chip showed a colour of its own table (the Smooth and Replace chips
  did not match their marks); it now shows the colour the mask is painted in, from one table.
  Enhance details has the same mask panel as every mark (Erase, Soften, Line, Polygon, points,
  Refine edge).
- The area line ("Uses: …") kept saying "the painted mark" after a job used the mark up; it is
  refreshed after every job. Remove, and Klein's Remove, Replace and Add, said a missing mark or
  selection only once their job had started; they now say it at once, like Replace with SDXL.
- A Finish subject found on one photo was used on another and failed with a size error; it is
  forgotten there. Enhance details left the regions it had done when a later one failed (a
  retry repainted them twice); it now removes them. Integrate failed as a whole when only its
  contact shadow failed, after its mark was used up; it keeps the integration and warns. A mark
  moved into a group was not found: a second one was made and the moved one reached the engine.

- Remove with Klein and "Cover and fill" left a grey band: the mark was covered by a flat grey
  patch and Klein kept it as an object (on a real photo). With nothing named in "Fill with" the
  mark is now filled by Clean up's MAT/LaMa fill, which continues the surroundings; Klein paints
  only what is named there.
- Polygon left an empty live selection after each polygon: the brush stopped painting and jobs
  could take it as their area. It now deselects, and stops watching while a job runs.

- Finish: **Focus blurred the subject instead of sharpening it**, whatever its strength: Krita's
  Unsharp filter, applied from a script, ignores its amount and blurs. Focus now sharpens by
  unsharp masking built from Krita's Gaussian blur and the Grain extract / Grain merge blend
  modes (on a 4310×2080 photo, edge detail in the subject 3.5 → 5.1 at 100 %, 6.6 at 200 %; the
  background unchanged).

- Apply finishing gave no sign of life: Tone, Focus, Vignette and Grain ran outside the job
  system, Krita froze (33 s on a 12-megapixel photo with all four) and only a last line said it
  was done. Every finishing is now a job: the job line says it started and ended, and the bar
  names each effect ("Grain, step 4 of 4"). Grain is built in one go (22 s → 0.2 s) and the
  vignette's ramp at 512 px, scaled up (4 s → 0.3 s).

### Added

- Refine edge: **Follow the photo** in every mask panel. BiRefNet HR-matting (MIT), through the
  plugin's own ComfyUI node `comfyui_nodes/atelier_birefnet`, mattes the photo around the mask
  and the mask's edge takes the matte (hair included); the core and the far outside stay. It
  works on the mask of an object or of what surrounds it (the matte is used inverted).

- Depth of field follows the photo's depth when ComfyUI has DA3-Small: sharp at the subject's
  depth, more blur the further away, the sky (found by SAM, as DA3-Small has no sky head) as the
  farthest. Without the model it blurs everything outside the subject, as before.

- Clean up the scene: a **Fill with** menu, MAT (the default) or LaMa (`big-lama.pt`,
  Apache-2.0, in `models/inpaint`). Measured on real crops: MAT is closer on thin cables, LaMa on
  pole-sized holes. LaMa chosen but not installed says where the file goes.

- `LICENSE` (GPL-3.0-or-later) and `CREDITS.md`: the software the plugin works with, every
  model it uses with its licence, and the attribution for the CC BY 4.0 models.

- Photo > Reduce noise (before Sharpen): Krita's wavelet noise reducer on a live layer (no AI,
  instant), or the AI method with 1xDeNoise (RealPLKSR, CC BY 4.0) through ComfyUI, its
  strength the layer's opacity. Measured on a real crop with sensor-like noise.

- Photo > Sharpen: three methods on an editable layer, live once applied: High pass (frequency
  separation, an Overlay layer dosed by its opacity), Unsharp mask (amount, radius, threshold)
  and Edges only (contours sharper, skies and skin left smooth). Separate frequencies adds the
  retoucher's Low frequency and High frequency layers, which together rebuild the picture
  exactly (checked on a real photo: no difference); paint on the low one to even the tones.

- Remove: Its shadow too (off by default) with Light from: the mark grows by where the object's
  shadow falls on the ground away from the light (the geometry of Integrate's contact shadow),
  so the fill takes the shadow away with the object. Checked on a real photo: an alien removed
  with most of its shadow.

- Photo > Develop: HDR looks (Natural, Soft, Vivid, Dramatic, Gritty detail) as a starting point
  built on Automatic, every slider movable from there, and a new Detail control (small-scale
  local contrast).

- Photo > Straighten: levels a tilted horizon and makes converging verticals parallel on a new
  "Straightened" layer, zoomed just enough to leave no empty corner. GeoCalib (local, CC BY 4.0
  weights) measures the camera through Krita Atelier's own ComfyUI node
  (comfyui_nodes/atelier_geocalib). On a real photo tilted on purpose, the result measured
  roll -0.08 and pitch -0.13 degrees (from 3.05 and -2.01).
  Fill the corners with AI (ticked by default) keeps the whole picture at its size and lets
  SDXL paint the corners the turn leaves empty, on a "Straightened corners" layer; untick it to
  zoom in instead (no AI, the edges cropped).

- Integrate: Contact shadow (ticked by default) adds a "Contact shadow" layer: the object's
  shadow on the ground away from Light from (long and flat for a side light, toward the viewer
  for a back light, none from above) and a dark contact under its base, never over the object.
  Drawn without a model; lower the layer's opacity to soften it.

- Clean up the scene finds the cables SAM misses: with Cables ticked, the thin dark lines with
  the sky on both sides join the mark as one more piece ("Cables found as lines"), without a
  model. On a street with four cables SAM marked them in parts and the lines completed all four;
  on two photos without cables no line was found (window frames, curbs and facade edges against
  the sky are left out).

- Landscape: 12 more daytime skies (morning, midday, afternoon, fair weather, mackerel sky,
  broken clouds, lenticular clouds, bright sun, hazy summer, tropical, mountain blue, bright
  overcast), with their thumbnails.

- Flatten completely, next to it: after asking, the document becomes one "Flat image" layer
  with every change the screen shows (live previews included); the other layers, hidden ones
  too, and the marks, masks and points are deleted, and the analyzed faces and landscape are
  forgotten.
- Flatten what is visible, below the tabs: what the screen shows (without the plugin's marks,
  masks and points) becomes one "Flat image" layer under them, then "Flat image 2"...; the layers
  that went into it are hidden, never deleted, and the flat image is the image the next jobs use.

- Objects: Integrate is the step after Add. Once an object is added, Integrate it → makes the
  added object Integrate's mark, with its name and its Light from, and brings Integrate to the
  front. For a pasted object, Mark the active layer marks what that layer holds.
- Every mask panel has Points: + Point and − Point paint green or red dots on a points layer, and
  Find from points adds what SAM finds there (leaving out what the red dots touch) to the chosen
  mask as one more piece, listed with the others.
- Clean up the scene: what Find marked is listed piece by piece in the mark's panel (cables,
  poles, lamps...): untick one to take it out of the mark, or use Touch to remove; the touched
  pieces go out whole when Clean up runs.

- Remove with FLUX.2 Klein, Fill without naming: when fal's object-remove LoRA for Klein 4B is
  installed (flux-2-klein-4B-object-remove.safetensors in models/loras), the mark is framed by a
  red box instead of covered by a grey patch; on a real photo the patch made Klein draw a new
  stick where the LoRA filled the background. Fill with (naming what goes there) works as before.
- Upscale uses 4xNomosWebPhoto_RealPLKSR when installed (sharper hair and skin than OmniSR at the
  same speed; x2 is its 4x scaled down), and "Clean JPEG artifacts first" runs 1xDeJPG before.
- Change face: a Swap model menu with ReActor's installed models, HyperSwap 256 first (sharp new
  face, the expression kept, in 3 s; the restoration is unticked for it) and inswapper 128.
- Portrait: a healing brush and dark circles. Paint spots (white mask) over moles and blemishes,
  then hide the masks: every painted spot is filled from the skin around it, with the skin's grain
  put back, no AI, in the preview. Under the eyes: an automatic, editable mask below each eye
  (blue) with Reduce: the area takes the shading of the cheek just below while keeping its own
  detail, so dark circles, their bluish cast and the shadow of the bags fade (it only lightens).
  Apply bakes both with the rest.
- Portrait: Final touch. One button sets the eyes a little brighter and in focus and the lips and
  eyebrows in focus (eyes brightness 20 and sharpness 50, lips sharpness 35, eyebrows sharpness
  40) on the parts found, keeping every other slider; the sliders show the values to adjust.

- Landscape > Clean up the scene: Clean up the photo (cables, poles, lamps, signs) and Smooth
  artifacts moved here from Remove, next to the sky, the water and the vegetation; their marks
  use the shared mask panel too.
- Objects: the marks of Remove, Replace, Change, Add and Integrate use the shared mask panel:
  Mark with brush, Erase, Soften edge, Refine edge (feather, hardness, shift) and Hold to compare.
  A softened mark edge now stays soft in the area the operation uses (it was made binary).
- The panel is organized by subject: six groups (Create, Photo, People, Landscape, Objects,
  Output), each with its sections as a second row of tabs in the order of work; Objects holds
  Find, Remove, Replace, Change (was Modify), Add and Integrate. Every function works as before.
- One mask panel in Portrait and Landscape (the start of a reorganization by subject): Show or
  hide the masks, Hold to compare, one row per mask (Add, Erase, Soften edge) and Refine edge for
  the chosen mask: Feather, Hardness and Shift edge (grow or shrink), always from the mask as it
  was, with Keep this edge to fix it.
- Landscape: what the search found is listed piece by piece in the mask panel (each tree, patch of
  grass, water, sea): untick a piece to take it out of the mask, tick it to put it back; Touch to
  remove takes the eraser, and every piece it touched goes out whole when the masks are hidden.

### Fixed

- Upscale, Clean JPEG artifacts and Remove with Klein never used their installed models from the
  panel (RealPLKSR, 1xDeJPG, the object-remove LoRA): the panel's engine did not list them.

- Landscape and Portrait: the sliders changed nothing on screen. Krita does not redraw a filter
  layer whose filter changed, and the preview had stopped forcing the redraw (to keep Krita
  responsive); it forces it again, after letting the window answer, still under the desktop's
  "not responding" on large photos.

- Landscape: cables kept showing through a new sky because Klein was told to keep them ("keep
  the buildings, trees, cables...") and drew them into the new sky. Klein is now asked to remove
  the cables crossing the sky, and where the analysis found a cable in the sky the new sky is
  filled from the new sky around it, without a model. Checked with the real Klein on a street
  with four cables: gone over the sky and the clouds; left where they cross trees and roofs.

- Landscape: a new sky no longer has lines through it where cables were. SAM and the sky's
  refinement both left every cable out of the sky's mask, so a cable, or what a clean up left of
  it, showed through the new sky; now every gap in the sky thinner than about the photo's long
  side / 400 (11 px on a 4310 px photo) joins it, and poles, lamps and roofs stay in front.
  Checked with the real SAM: three of four drawn cables covered, a 40 px pole kept. Fine twigs
  against the sky are covered too.
- Landscape: cables cleaned after a new sky was shown left lines of the old sky across it (the
  clean up's layer landed on top of the new sky). Clean up, Smooth artifacts and Remove now go
  under the landscape preview, which is drawn again as soon as they end. The preview is no
  longer counted as one of the document's images (it tagged new layers "· Atelier landscape").

- Krita no longer shows "not responding" during heavy jobs on large photos. Measured on 4225 and
  4310 px photos, the longest time the window was held went from 9.2 s to 0.9 s for Portrait's
  Apply (each slider move) and from 4.9 s to 0.5 s for Landscape's Analyze. The previews are
  built hidden and drawn by Krita in its own threads; pixel work and large PNGs run off the
  window's thread; long Krita steps let the window answer between them.

- Landscape: after Clean up the scene, a new sky showed ghosts of the removed lamps, poles and
  cables (the sky's mask, found before, had left them out); the sky's mask now follows what a
  clean up removed over the sky. The new sky's edge no longer leaves a light fringe of the old
  sky around tree tops and cables: only the old-sky part of each edge pixel is replaced.
- Portrait, Under the eyes: Reduce hardly changed a real face (strong only in the middle of a
  narrow oval, and the crease kept as skin detail). The oval now covers the bag and the tear
  trough at full strength, fading at its edge, and dark creases keep a third of their depth.
- The model lists of nodes in ComfyUI's new schema (e.g. the upscale models) were read as the
  letters C, O, M, B, O: the plugin never saw the installed upscale models.
- Landscape and Portrait: each mask has Add to mask (the brush in its colour), Erase (the
  eraser) and Soften edge (Krita's Filter Blur brush: passed along the edge, the mask fades
  there and so does the change) side by side; Edit mask only took the brush and erasing needed
  Krita's E key.
- Portrait: a new skin tone left a visible band where the face meets the hair. Its edge now
  follows the photo: near the mask's edge each pixel takes the tone as much as its colour is the
  skin's around it rather than the hair's, so skin past SAM's edge is toned and hair strands are
  not. The lips: SAM's "lips" found only the upper lip on a closed mouth; "lower lip" is asked
  too, and the lip colour's edge is softer.
- Landscape tab: the sky, the vegetation and the water of a photo. Analyze asks the local model
  which there are (SAM 3.1 found "water" on a street), then finds them with SAM and shows them as
  masks, one colour each, editable like Portrait's; the sky's mask is refined by colour (cables and
  poles stay out, the gaps by the poles join). Each area has live hue, saturation and brightness
  (the sky contrast too) as a preview. New sky: a catalog of 27 skies (day, golden hour, sunsets,
  night, weather, special) shown with thumbnails in the menu, or your own photo; FLUX.2 Klein
  paints the chosen sky once and only the sky's mask takes it, so the cables and the trees stay;
  Match the light leans the rest of the photo toward it. New water: ten sea states (calm turquoise
  or deep blue, glassy, tropical, rolling waves, surf, whitecaps, stormy with foam...), the same
  way. Hold to compare, Apply to the photo (one "Retouched landscape" layer) and Discard.
- Portrait tab: retouch a face part by part, without AI unless asked. Analyze faces lists the
  faces with their size; one smaller than 180 px on its short side is too small and cannot be
  picked. Picking a face finds its eyes, eyebrows, nose, lips and the person's skin (neck and
  chest too) with SAM 3.1 and shows them as masks, one colour each (eyes cyan, eyebrows green,
  nose yellow, lips pink, skin orange). Edit mask paints or erases a part's mask with the brush
  (a part SAM missed, like a lower lip, can be painted); Hide masks reads them back and shows the
  result. Every slider is a live preview that leaves the photo as it is: eyes (brightness,
  sharpness, saturation, and an eye colour palette over the iris only: brown, hazel, green, blue,
  grey, amber), eyebrows (darkness, sharpness), nose (brightness), lips (colour, saturation,
  brightness, sharpness, and a lip colour palette: nude, pink, coral, red, berry, brown), teeth
  when they show (whiteness, brightness; their own purple mask), skin (smoothing, warmth,
  brightness, and the skin tone below). Hold to compare shows the
  photo without it; Apply to the face bakes it into one "Retouched face" layer and removes the
  masks and the preview; Discard removes them. Skin tone: the ten tones of the Monk Skin Tone
  scale (named by tone, from 1 the lightest to 10 the darkest, never by ethnicity), a warm,
  neutral or cool undertone and an intensity; it keeps the skin's texture and leaves out the
  whites of the eyes, the teeth and the pupils (told apart by colour), and fades in from the
  skin's edge over a share of the face so no line shows at the hairline. Every part's edge is
  softened in proportion to the face (lips the most), and the lip colour never reaches the teeth. Realistic: FLUX.2 Klein
  paints the tone once (about 25 s) and only its skin's colours, darkest to lightest, are given to
  the photo's skin, so the face and its features stay the photo's.
- Add object: Size from the scene (on by default). The mark says where the object stands; its
  height comes from the people, cars, doors, buses and bicycles SAM 3.1 finds in the photo (how
  many pixels a metre measures grows the lower the feet are) and the object's real height (a
  table in English and Spanish, else the local model). The result says the height used and how
  many references it rests on; without references or a known height the mark's height is used.
  With FLUX.2 Klein the instruction also says how tall the object is in the crop.
- Light from (Add object and Integrate) has Above, Below and Behind (backlight) besides Left
  and Right, all as the photo is seen. Above casts a short shadow under the object, Below none on
  the ground, Behind darkens the object, rims its whole outline and casts its shadow toward the
  viewer. Add object with FLUX.2 Klein now follows the chosen light (it ignored the menu).
- Remove → Smooth artifacts, without AI: Find paints into a pink mark what is left on smooth
  surfaces after a clean-up (bits of cable in the sky, spots, seams), in the selection or the
  whole photo, and leaves textured areas (foliage, asphalt) alone. Retouch the mark; Smooth fills
  it from around with Krita alone and puts the photo's grain back, on a "Smoothed" layer.
- Develop tab: the first treatment of a photo, without AI. Brightness, Contrast, Shadows (lifts
  only the dark areas), Highlights (tones down only the bright ones), Local contrast (the HDR
  look) and Vibrance become live Krita filter layers in an "Atelier develop" group, editable and
  at the photo's own depth (a 16-bit NEF keeps its gradation). It is live: the photo follows the
  sliders as they move (the layers are built once, then only their filters change). Automatic
  reads the picture's light and sets every control; Reset removes the group.
- Integrate tab: mark a whole object and it is made to belong to the picture. Its colour and
  contrast are matched to its surroundings ("Integrated colour" layer), then it is repainted with
  room for contact shadows, the scene's light from the chosen side, matching grain and fixed
  malformed parts ("Integrated object" layer), with SDXL at a strength or with FLUX.2 Klein.
  "Describe the mark" names the object with the local vision model, also when the field is
  left empty.
- Remove → Clean up the photo: tick what dirties it (cables and power lines, poles, street lamps,
  signs, trash, cones and barriers, antennas and air conditioners, people, cars) and Find paints
  every instance SAM 3.1 finds (up to 40 of each) into a cyan mark. Retouch it with the brush and
  the eraser, then Clean up fills it with MAT, which needs no description, in 512 px tiles on a
  "Cleaned" layer. Leftover bits of cables SAM missed are painted into the mark by hand. With the
  local model on, it first answers yes or no for each ticked kind and SAM looks only for what it
  sees: SAM finds something for any prompt (in a photo of two people it marked the wall, the
  glass and the sunglasses, still at a threshold of 0.7).
- Detect → Mark for Remove and Make it the selection fill Remove's "What to remove" with the
  names of the picked items ("the glass and the straw"), so Klein removes what was picked instead
  of what the vision model guesses.
- Remove with FLUX.2 Klein: Fill without naming. The mark is covered by a flat grey patch and
  Klein fills it with the background, for what is hard to describe (an arm cut by the edge of the
  photo) and that the vision model names wrongly. The optional Fill with names what goes there
  instead (the beige wall): without it Klein continues what surrounds the mark, a person included.
- Remove, Replace, Modify, Add and Details (marked) show which area they will use: the painted
  mark, the active selection (for example from Detect → Make it the selection), or nothing yet.
  When both exist the line says the mark wins over the selection.
- Selection to mark, in the same tabs: the active selection (for example from Detect) becomes
  the tab's mark and is deselected, so the user can add what the detection missed with the brush
  and take out what it caught by mistake with the eraser. (It first left an empty live selection
  behind, so the brush and the eraser painted nowhere; the selection is now removed.)
- Modern graphic styles in the catalog: manga, horror manga, anime, American superhero comics,
  noir graphic novel, Franco-Belgian comics (ligne claire), science-fiction concept art,
  cyberpunk and the modern graphic poster, with 25 of their artists.
- Graphic techniques: pixel art, cel shading, flat vector illustration and halftone print.
- Reference roles in the References tab: each photo can lend everything (as before), its style,
  its composition, its depth structure or its colour palette, and can be limited to the
  selection. "Describe the set" writes the mood the references share, added to the prompt.
- Drag and drop of image files onto the References tab and the Change face tab.
- Settings: Save recipes (on by default) turns off the `<document>.atelier` recipe folders.
- Save: without a folder, one dated folder per save in Pictures/Krita Atelier; asks whether
  to save the recipes too.

### Fixed

- Add object with FLUX.2 Klein left a halo of changed colour around the object and cut it at
  the mark: Klein repaints the whole crop with slightly shifted colours, and the plugin kept that
  repaint wherever the mark was. It now keeps only what Klein added, like SDXL: the object whole
  (past the mark when it is larger) and its shadow, found as the change connected to the mark and
  completed by SAM 3.1 inside its box; the rest of the photo is left as it was.
- SAM 3.1 by box (Detect's boxes, Add object with Klein) was refused by ComfyUI: the box must
  come from a PrimitiveBoundingBox node, not be written into the detector.
- Save everything left out the layers of Clean up (Cleaned), Smooth artifacts (Smoothed),
  Integrate (Integrated colour, Integrated object), Klein's canvas edit (Edited), Add object's
  AI refine and the Klein technique layers inside their group: only the final image was saved.
  Every image layer is saved now, also inside groups; Develop and Portrait stay in the final
  image only, like the finishing.
- A filter layer made without saying where it goes was left out of the document (unused until
  now; Portrait needed it).
- In documents of 16 or 32 bits per channel (a camera NEF opens as 16-bit), the marks, the
  preview and every result layer showed nothing: the plugin wrote 8-bit pixels into layers of
  the document's depth. Its layers are now created in 8-bit sRGB and Krita converts them when it
  composes the image.
- Replace, Modify, Add and Details left a halo past the mark or selection: the mask was grown
  4 % and feathered 3 % outward. They now keep the change inside it, with a small feather on the
  edge; Remove still grows the mask so the object's edge and shadow go too.
- Describe the mark (Remove tab) named whatever stood out in the crop instead of what was
  marked: the vision model never saw the mark. The crop now carries a green outline around the
  marked area and the model names what is inside it. It names everything inside together (a
  glass with its straw was named only "pink plastic drinking straw", so Klein removed only the
  straw).
- Prompts were not translated after a restart: Ollama does not start with the system, and the
  plugin only offered a Start button. It now starts the local model when Krita opens
  (Settings: Start the local model with Krita, on by default).
- A Model menu (SDXL or FLUX.2 Klein 4B) in Create, Painters and styles, Remove, Replace,
  Modify, Add object and Change face; Expand and Enhance details stay on SDXL. With Klein the
  text goes as written in any language and up to three reference images guide it. SDXL stays the
  default and works as before.

## [0.3.0] - 2026-11-14

### Added

- One tab per operation (create, references, painters and styles, remove, replace, modify,
  add object, expand, upscale, finish), each with its own inputs, its own mark where it uses
  one, and its own run button.
- Painters and styles tab that applies every chosen technique to what the canvas shows, with
  a description of the canvas so the subjects are kept.
- "Start server" button that starts the managed ComfyUI server of Krita AI Diffusion when it
  is not running.
- Packaging metadata (`pyproject.toml`), a changelog and a CI workflow that runs the unit
  suite on every push and pull request.

### Fixed

- The expand prompt is translated before the outpaint instead of being sent in Spanish.
- Every noun keeps its exact meaning when the local model translates the prompt.
- An automatic translation is shown and confirmed before the job runs.
- All techniques in a mix use the same seed, so the layers line up without ghosting.
- The local-model switch respects the user's choice and no longer respawns a live server.

## [0.2.0] - 2026-11-01

### Added

- Local LLM adapter (Ollama) with a rule-based fallback, vision analysis of the references and
  the creative interview.
- Recipe v2 with per-operation marks, SAM 3.1 subject segmentation, selective colour and
  finishing effects.
- Technique mixing, thumbnail examples, the verification loop and face references.
- Spanish and English UI, chosen from Krita's locale.

## [0.1.0] - 2026-10-01

### Added

- First MVP: prompt enhancement, generate, remove, replace, modify, add object, expand and
  upscale as new Krita layers, with recipes saved next to the document.
