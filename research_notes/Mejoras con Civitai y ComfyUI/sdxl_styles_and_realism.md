# SDXL (and Illustrious/Pony/Klein 4B) checkpoints and LoRAs on Civitai for Krita Atelier's style and realism features

Method note: all Civitai figures (model id, file size of the primary file of the version shown, publish date, downloads `dl`, thumbs-up `up`, trigger words, `allowCommercialUse`) were pulled from the public Civitai API (`https://civitai.com/api/v1/models?...` and `/api/v1/models/{id}`) on 2026-12-05, with `nsfw=false`. Numbers change daily. "Rating" is thumbs-up count (Civitai no longer exposes star ratings in this API). Civitai `allowCommercialUse` values: `Image` = generated images may be sold; `Rent`/`RentCivit` = may be run on paid generation services; `Sell` = the model file itself may be sold; an empty list `[]` = no commercial use of any kind. The underlying SDXL 1.0 base licence is CreativeML OpenRAIL++-M. Nothing here was tested on the target RTX 3060 6 GB; a 218 MB SDXL LoRA adds little VRAM on top of a 6.6 GB fp16 SDXL checkpoint that already runs in the plugin (supuesto: same VRAM profile as today's SDXL graphs).

Items the earlier report ("Modelos ComfyUI para Krita Atelier") already covered are not repeated except where there is new evidence: Klein 4B multi-reference restyle, IP-Adapter plus "maintenance only", DMD2/Hyper-SDXL as presets (new evidence below: DMD2 licence is non-commercial), Klein 4B LoRA scarcity (new evidence below: several Klein 4B style LoRAs now exist on Civitai).

## For each "Popular" style, which SDXL LoRA on Civitai is best rated and small enough, and which work as img2img style transfer on a photo?

### Takeaway
Every Popular style has at least one SFW SDXL LoRA of 20–435 MB on Civitai, but almost all date from 2023–2024 and are text-to-image style LoRAs; only a few creators state img2img use, so photo-to-style needs img2img at denoise ~0.5–0.7 plus structure control (ControlNet / IP-Adapter), which is an inference. The weakest coverage is comic strips (Calvin and Hobbes, Mafalda/Quino, Peanuts) and Franco-Belgian BD, where the only usable models are low-download Illustrious LoRAs or character LoRAs, and franchise styles (Simpsons, Disney, Pixar, GTA, Minecraft, Fortnite, Zelda) carry trademark/IP risk regardless of the LoRA licence.

### Cited Findings

Ranked shortlist per style (best first; all SDXL 1.0 unless stated):

**Pixar-like 3D**
- Pixar Style (SDXL), id 188525, v1.0 2023-11-04, 218 MB, trigger `pixar style`, dl 13,319 / up 578, commercial: Image+Rent. Creator: ≥30 steps recommended, strength 1; some characters are baked in and cars come out in the style of *Cars*; negative-prompt "dinosaur, monster" — [Civitai 188525](https://civitai.com/models/188525)
- 3D模型丨可爱化SDXL版 (cute 3D, Pixar/blind-box), id 138583, v2.0 2023-10-07, 325 MB, trigger `MG_ip`, dl 12,662 / up 1,257, commercial: RentCivit only (images not sellable). Recommended 35 steps, weight 0.8–1.2, DPM++ 2M Karras — [Civitai 138583](https://civitai.com/models/138583)
- PIXAR SLIDER (3D Animation Style), id 888594, SDXL v1.0 2024-10-28, 218 MB, no trigger (slider), dl 5,108 / up 243 — [Civitai 888594](https://civitai.com/models/888594)
- 3D.Redmond (generic 3D render), id 194138, 2023-11-08, 163 MB, triggers `3D Render Style, 3DRenderAF`, dl 6,132 / up 343, Image+Rent — [Civitai 194138](https://civitai.com/models/194138)
- Checkpoint alternative: Samaritan 3d Cartoon v4.0 SDXL, id 81270, 2023-08-20, 6.6 GB, dl 67,345 / up 6,152, commercial: Image only — [Civitai 81270](https://civitai.com/models/81270); its LoRA form "Samaritan 3d Cartoon SDXL", id 121932, 870 MB, dl 13,411 / up 981 — [Civitai 121932](https://civitai.com/models/121932). RealCartoon-XL V7, id 125907, 2024-07-31, 6.97 GB, dl 87,268 / up 7,408 — [Civitai 125907](https://civitai.com/models/125907)

**Classic Disney 2D**
- Disney Mid-Century Animation (ArsMachina), id 2001580, SDXL version 2025-10-15, 218 MB, trigger `Disney Mid-Century Animation`, dl 7,061 / up 545, Image+Rent. Dataset "100% synthetic and was not trained on copyrighted images". Also has a **Flux.2 Klein 4B version (88 MB, 2026-03-19)** — [Civitai 2001580](https://civitai.com/models/2001580)
- Disney Golden Age Style, id 1913233, Illustrious version 2025-08-30, 218 MB, trigger `dgastyle`, dl 10,640 / up 1,405; trained on Snow White, Pinocchio, Fantasia, Dumbo, Bambi; creator says the Klein 4B variant "is really difficult to work with not recommended" — [Civitai 1913233](https://civitai.com/models/1913233)
- Disney Nouveau, id 1030673, 2024-12-25, 218 MB, triggers `ArsMJStyle, Disney Nouveau`, dl 2,850 / up 221 — [Civitai 1030673](https://civitai.com/models/1030673)
- Avoid for style: "All Disney Princess XL" (id 212532, dl 210,769 / up 21,904) is a character LoRA (Ralph Breaks the Internet princesses), not a 2D style — [Civitai 212532](https://civitai.com/models/212532)

**Claymation**
- CLAYMATE v2.0, id 208168, 2023-11-23, 870 MB, trigger `claymation` (also clay, stopmotion, toy, doll, puppet), dl 13,673 / up 1,152, Image+RentCivit. "High CFG scale – Weight between 0.7 and 1" — [Civitai 208168](https://civitai.com/models/208168)
- Clay Animation (Kappa_Neuro), id 59569, 2023-09-04, 218 MB, trigger `Clay Animation page`, dl 5,561 / up 491 — [Civitai 59569](https://civitai.com/models/59569)
- Smallest option: ClaymationX, id 214257, 2023-11-27, **82 MB**, trigger `ClaymationX`, dl 1,091 / up 74 — [Civitai 214257](https://civitai.com/models/214257)
- Related: STOPMO (id 212442, 870 MB) and Stop-Motion Animation (id 78526, 218 MB, dl 4,968 / up 632) — [Civitai 78526](https://civitai.com/models/78526)

**Simpsons-like TV cartoon**
- SDXL Simpsons Style v2.0 (norod78), id 131753, 2023-11-25, 109 MB, trigger `Simpstyle`, dl 3,317 / up 257, Image+Rent: "Make everything look like it's on the Simpsons show" — [Civitai 131753](https://civitai.com/models/131753)
- **Simpson Style (ArsMachina) for Flux.2 Klein 4B**, id 2128972, 2026-02-25, 88 MB, trigger `Simpson Style`, dl 3,658 / up 220, Image+RentCivit; "Dataset is 100% synthetic and does not include actual Simpsons characters/images" — [Civitai 2128972](https://civitai.com/models/2128972)
- Illustrious character packs exist (Simpsons 8-in-1, id 1257887) but are character LoRAs — [Civitai 1257887](https://civitai.com/models/1257887)

**Studio Ghibli**
- StudioGhibli.Redmond v2.0, id 137562, 2023-11-11, 218 MB, triggers `StdGBRedmAF, Studio Ghibli`, dl 15,882 / up 635, Image+Rent; creator republished it in 2026 for Z-Image Turbo, Qwen and Klein 9B (no Klein 4B) — [Civitai 137562](https://civitai.com/models/137562)
- Ghibli style (Kiki's Delivery Service), id 523485, 2024-06-18, 218 MB, trigger `KikiLaPetiteSorciere style`, dl 11,154 / up 680 — [Civitai 523485](https://civitai.com/models/523485)
- Smallest: [SDXL1.0] GHIBLI style V1, id 120860, **45 MB**, trigger `ghibli`, dl 6,193 / up 377, but commercial `[]` (none) — [Civitai 120860](https://civitai.com/models/120860)
- Most popular 2025: Dark Ghibli Fairytales, id 1349631, 2025-05-26, 218 MB, dl 28,594 / up 2,096 (darker fairytale variant, not neutral Ghibli) — [Civitai 1349631](https://civitai.com/models/1349631)

**Comic strips (Mafalda/Quino, Peanuts, Calvin and Hobbes)** — weak coverage
- Calvin and Hobbes IL 2026, **Illustrious**, id 2341184, 2026-01-27, 325 MB, no trigger listed (tag `Calvin_And_Hobbes`, `Calvin_And_Hobbes_Sunday`), dl 195 / up 20, commercial incl. Sell — [Civitai 2341184](https://civitai.com/models/2341184). Only SD 1.5 otherwise (id 16608, dl 737) — [Civitai 16608](https://civitai.com/models/16608)
- Peanuts: SDXL Peanuts Style, id 340961, 2024-03-08, 435 MB, trigger `pampeanut`, dl 294 / up 54 — [Civitai 340961](https://civitai.com/models/340961); Peanuts Style XL, id 237652, **55 MB**, trigger `pnts`, dl 217 / up 30 — [Civitai 237652](https://civitai.com/models/237652); Illustrious "Peanuts Style", id 2469444, 2026-03-16, 244 MB, trigger `Peanuts style, chibi, black eyes, toon(style), artstyle`, dl 179 — [Civitai 2469444](https://civitai.com/models/2469444)
- Mafalda/Quino: no SDXL style LoRA; only character LoRAs (Mafalda-sdxl id 1081267, dl 41; Mafalda Pony & Illustrious id 578083, dl 241) and a "Quino style ultimate" for the **Anima** base (id 2646915, 2026-05-24, 66 MB, dl 94) and a Flux.1 D "quino-style" (id 1028838, commercial none) — [Civitai 578083](https://civitai.com/models/578083); [Civitai 2646915](https://civitai.com/models/2646915)
- Generic fallback: Comic Book Page style (Anime + Manga + Western Comics), id 462611, SDXL v1.5 2025-02-10, 435 MB, triggers `comic strip style, comic strip sequence page, …`, dl 15,122 / up 1,422, RentCivit only (images not sellable) — [Civitai 462611](https://civitai.com/models/462611)

**American comics**
- Eldritch Comics, id 262880, v1.2 2024-01-20, 102 MB, trigger `comic book`, dl 18,242 / up 1,402, Image+RentCivit — [Civitai 262880](https://civitai.com/models/262880)
- Wizard's Vintage Comic Book Cover, id 210095, 2024-01-17, 117 MB, dl 17,574 / up 1,918 (cover layout with title text) — [Civitai 210095](https://civitai.com/models/210095)
- Retro Vintage Comics Style, id 1082272, 2024-12-29, 218 MB, no trigger, dl 13,432 / up 1,264 — [Civitai 1082272](https://civitai.com/models/1082272)
- Illustrious: Western Comic Art Style [Pony/Illustrious] by UOC, id 779355, 55 MB, triggers `w3st3rnc0m1c, westerncomic`, dl 4,104 / up 445, RentCivit only — [Civitai 779355](https://civitai.com/models/779355)

**Bande dessinée (ligne claire / Moebius)**
- Moebius (Jean Giraud) Style, id 74776, 2023-09-08, 218 MB, trigger `Moebius (Jean Giraud) Style page`, dl 7,978 / up 1,079 — [Civitai 74776](https://civitai.com/models/74776)
- Rogue Ligne Claire Comic Book Illustrator, id 1693007, SDXL V1 2025-06-18, 435 MB, trigger `RvR_Comic_Style`, dl 1,488 / up 136; trained on ≈800 AI-generated images; creator uses SDXL+Illustrious versions together with Juggernaut XL / RealCartoon XL — [Civitai 1693007](https://civitai.com/models/1693007)
- Tintin-specific: The Adventures of Tintin style XL, id 500929, 435 MB, dl 139 (low) — [Civitai 500929](https://civitai.com/models/500929). Newer Franco-Belgian LoRAs (Nov 2026) exist only for Krea 2 (id 3055129) and MOSS — [Civitai 3055129](https://civitai.com/models/3055129)

**Manga**
- LineAniRedmond (linear manga), id 127018, v2.0 2023-10-07, 163 MB, triggers `lineart, LineAniAF`, dl 25,992 / up 2,314, Image+Rent — [Civitai 127018](https://civitai.com/models/127018)
- Manga style (anime sketch), id 970066, 2024-11-21, 218 MB, monochrome sketch on white paper, dl 2,578 / up 208, commercial incl. Sell — [Civitai 970066](https://civitai.com/models/970066)
- Zanshou-kin Hoko Manga Style, id 647408, 97 MB, trigger `A black and white manga of`, dl 4,047 — [Civitai 647408](https://civitai.com/models/647408)

**Video games**
- GTA loading-screen art: GTA V loading screen artstyle, id 119307, 2023-07-30, **20 MB**, trigger `gtv style` (per description; API lists none), dl 3,057 / up 264, Image+Rent — [Civitai 119307](https://civitai.com/models/119307)
- Minecraft: FF-Minecraft-XL (LyCORIS), id 147045, 2023-10-17, 265 MB, trigger `minecraft`, dl 2,347 / up 125, incl. Sell — [Civitai 147045](https://civitai.com/models/147045)
- Zelda BotW: no BotW art-style SDXL LoRA found; results are character LoRAs (Zelda, Riju, Midna). "fairytale trip merge" DARE slider (id 294044, 8 MB) mentions "the legend of Zelda" in its prompt — [Civitai 294044](https://civitai.com/models/294044)
- Fortnite: SDXL Fortnite, id 150943, 177 MB, trigger `In the style of frtnte,`, dl 561 / up 51, commercial none — [Civitai 150943](https://civitai.com/models/150943); Fortnite style v2.0, id 1852927, 2025-08-31, 218 MB, trigger `in the style of Fortnite`, dl 121 — [Civitai 1852927](https://civitai.com/models/1852927)
- Borderlands: Borderlands Style (SDXL), id 305023, 2024-02-14, 218 MB, trigger `Borderlands`, dl 367 / up 39 — [Civitai 305023](https://civitai.com/models/305023); new 2026-11-19 multi-base version (id 3057738, SDXL file 81 MB, trigger `BorderlandsStyle_TeraWatt`, dl 92 / up 48) — [Civitai 3057738](https://civitai.com/models/3057738)
- NES 8-bit / pixel: Pixel Art XL, id 120096, v1.1 2023-08-07, 163 MB, dl 122,206 / up 6,303, but commercial `[]` — [Civitai 120096](https://civitai.com/models/120096); PixelArtRedmond Lite 64, id 144684, 163 MB, triggers `Pixel Art, PixArFK`, dl 11,910 / up 830, Image+Rent — [Civitai 144684](https://civitai.com/models/144684); Pixel Art (ArsMachina), id 547343, trigger includes `8bit`, dl 2,470 — [Civitai 547343](https://civitai.com/models/547343)
- PS1 low-poly: PS1 Graphics SDXL v2.0, id 129556, 2023-08-25, 218 MB, trigger `ps1 style`, dl 7,874 / up 1,112, incl. Sell; tested at CFG 7, pairs with a pixel-art LoRA — [Civitai 129556](https://civitai.com/models/129556); smallest: PSX STYLE WIZARD, id 370957, **21 MB**, triggers `low poly, playstation 1 still`, dl 1,418 / up 123 — [Civitai 370957](https://civitai.com/models/370957)

**Hand drawing**
- Coloured pencils: Hyperdetailed Colored Pencil, id 1155749, SDXL version 2025-05-08, 218 MB, triggers `ArsMJStyle, Colored pencil hyperdetailed realism`, dl 49,373 / up 3,589, Image+RentCivit; still maintained (new bases through 2026-11) — [Civitai 1155749](https://civitai.com/models/1155749)
- Child's crayon: Crayon Style (ostris), id 120853, 2023-08-02, **46 MB**, no trigger, weight 1.0, dl 6,663 / up 896, Image+Rent — [Civitai 120853](https://civitai.com/models/120853); Childish – CE, id 1776488, SDXL "V01 - XL" 2025-07-14, 325 MB, triggers `chldshCE_style, a childish crayon drawing`, dl 3,418 / up 249 — [Civitai 1776488](https://civitai.com/models/1776488)
- Felt markers: Vintage Marker, id 276054, 218 MB, trigger `Marker Illustration`, dl 1,190 / up 203, incl. Sell — [Civitai 276054](https://civitai.com/models/276054); Alcohol Markers Style [XL+Pony], id 554681, 218 MB, trigger `novuschroma41 style`, dl 1,180 / up 153 — [Civitai 554681](https://civitai.com/models/554681)
- Ballpoint doodle: Ballpoint Pen Drawings [XL+Pony], id 637018, 2024-08-10, 218 MB, trigger `novuschroma42 style ballpoint pen drawing`; bias toward forest backgrounds — [Civitai 637018](https://civitai.com/models/637018); Ballpoint Pen Painting, id 652055, 102 MB, dl 824 — [Civitai 652055](https://civitai.com/models/652055)
- Chalk on blackboard: Chalkboard Drawing – CE, id 648912, SDXL V1.3, **30 MB**, weight 0.5–1.2, dl 1,755 / up 139; creator asks not to redistribute — [Civitai 648912](https://civitai.com/models/648912); SDXL Chalk Dust Style, id 124016, 218 MB, trigger `chalkdust`, dl 3,350 / up 395 — [Civitai 124016](https://civitai.com/models/124016); Chalkboard art (黒板アート) IL/SDXL, id 1413078, 2025-04-02, 55 MB — [Civitai 1413078](https://civitai.com/models/1413078)

img2img evidence
- A 2026 Civitai img2img workflow for "any SDXL base checkpoint, including Pony and Illustrious" reports it goes "from Anime to Realism and back", with denoise "~.5 for stronger image adherence, ~.7 for more creativity" (v6.2 2026-07-05, SDXL Playground beta 2026-11-15) — [Civitai 2383305](https://civitai.com/models/2383305)
- IP-Adapter's "Style Transfer (SDXL)" weight type and the Precise Style Transfer node (added 2024-06-28, start strength 0.8, style_boost 0.3 in SDXL) give style-only conditioning with less composition bleed — [comfy.icu IPAdapterPreciseStyleTransfer](https://comfy.icu/node/IPAdapterPreciseStyleTransfer); [cubiq README](https://github.com/cubiq/ComfyUI_IPAdapter_plus)

### Inferences
- For photo→style, the practical recipe is: SDXL checkpoint (ZavyChroma for western cartoon/3D; Nova Anime XL for manga/Ghibli) + style LoRA at 0.7–1.0 + img2img denoise 0.5–0.7 + ControlNet Union (lineart/depth) to keep composition. Without ControlNet, denoise high enough to get the style will drift the subject.
- Prefer LoRAs whose Civitai permissions include `Image` (Pixar Style 188525, CLAYMATE, Simpsons 131753, Ghibli.Redmond, Eldritch Comics, PS1 Graphics, Crayon Style, Colored Pencil, Chalkboard CE). Avoid `[]` ones (Pixel Art XL 120096, GHIBLI V1 120860, SDXL Fortnite 150943) if the plugin ever ships commercial output.
- Style names like Simpsons, Disney, Pixar, GTA, Minecraft, Fortnite, Zelda, Peanuts, Calvin and Hobbes are trademarks; independent of the LoRA licence, the UI label "Simpsons-like" is safer than shipping character LoRAs. LoRAs that state a synthetic dataset (ArsMachina Simpson Style, Disney Mid-Century) are a cleaner choice.
- Since Krita Atelier already restyles via Klein 4B multi-reference, the new Klein 4B LoRAs (Simpson Style 2128972, Disney Mid-Century 2001580, Anthropomorphic 969452; 88 MB each) are the most direct way to strengthen the Popular tab inside the existing edit path, which already keeps the subject.

### Gaps
- No LoRA author reports quantitative img2img/photo results; whether each LoRA works on photos must be tested.
- No SDXL Mafalda/Quino, Zelda BotW art-style, or Franco-Belgian (non-Moebius) style LoRA was found; Calvin and Hobbes only for Illustrious (low downloads).
- Training data of most franchise LoRAs is not disclosed (copyright provenance unknown).

## Which SDXL LoRAs/checkpoints best convert drawings/renders to realistic photos ("anything to real", "real skin")?

### Takeaway
There is no dominant SDXL "anything-to-real" LoRA; the 2026 community approach is multi-stage img2img (anime/Illustrious pass → realistic SDXL checkpoint at low denoise, sometimes with depth ControlNet), plus a realism slider such as ostris's Photorealistic Slider (23 MB) or the new "Realize" slider (Sept 2026), and skin-texture LoRAs. Dedicated anime-to-real models (Anime2Reality, Anything2Real) are built on Qwen-Image-Edit, too big for 6 GB.

### Cited Findings
- Photorealistic Slider SDXL (ostris), id 117060, 2023-07-27, **23 MB**, no trigger, weight 0 to 5.0 ("positive: more realistic, negative: less realistic, cartoon, painting"), dl 11,954 / up 911, Image+Rent — [Civitai 117060](https://civitai.com/models/117060)
- Realize: Illustration → 3D / Photoreal Slider for SDXL, id 2920170, v4.0 2026-09-07, 177 MB, no trigger, dl 122 / up 5 (new, little feedback), commercial incl. Sell; moves "illustration → dimensional illustration → polished 3D rendering → photorealistic reinterpretation"; suggested denoise ~0.40–0.60 with weight +1 to +4 (per search summary of the page) — [Civitai 2920170](https://civitai.com/models/2920170)
- Photorealistic portrait slider (ntc), id 248835, 12 MB, no trigger, dl 7,195 / up 461 — [Civitai 248835](https://civitai.com/models/248835)
- Anime to Realism Multi-Stage Workflow (2026-01-25): stage 1 Illustrious/Pony, stage 2 realistic XL checkpoint, "gradually lowering denoise and transitioning checkpoints via latents instead of hard-switching" to avoid identity loss and composition drift; separate face and hand detailing stages — [Civitai 2336064](https://civitai.com/models/2336064)
- ILL-to-REAL-Depth-2Pass (2026-01-03): Illustrious pass then a realistic SDXL checkpoint with depth to "amplify the textures and improve colors and lighting"; can also run in reverse — [Civitai 2244001](https://civitai.com/models/2244001)
- Realistic Skin Texture style (Detailed Skin) XL v4, id 580857, 2024-08-09, 870 MB, triggers `skin texture style, detailed skin pore, detailed skin, realistic skin`, dl 199,454 / up 7,659, commercial: RentCivit only — [Civitai 580857](https://civitai.com/models/580857)
- Skin Realism (Acne, Skin Details, Imperfections) SDXL REWORKED, id 248951, 2024-02-12, 218 MB, dl 26,485 / up 1,187, Image+Rent — [Civitai 248951](https://civitai.com/models/248951)
- Realistic Skin & Face – Professional_photography, id 1426727, SDXL 2025-10-12 (218 MB) and a **Klein 4B** version 2026-07-07 (88 MB), dl 34,136 / up 1,324, RentCivit only — [Civitai 1426727](https://civitai.com/models/1426727)
- Realistic SDXL checkpoints (alternatives/complements to RealVisXL V5, which leads with dl 732,232 / up 18,253 — [Civitai 139562](https://civitai.com/models/139562)): Jib Mix Realistic XL v18.0 "Skin Supreme", id 194768, 2025-07-02, 6.6 GB, dl 105,579 / up 7,103 — [Civitai 194768](https://civitai.com/models/194768); AlbedoBase XL v3.1-Large, id 140737, 2024-11-11 — [Civitai 140737](https://civitai.com/models/140737). "Realism By Stable Yogi (Pony)" has more thumbs-up (18,523) but is a Pony realism model — [Civitai 166609](https://civitai.com/models/166609)
- Anime2Reality / Anything2Real target Qwen Image Edit, not SDXL; Anime2Reality works less well with super-deformed/chibi characters — [HF Anything2RealLCL](https://huggingface.co/jdmontegue/Anything2RealLCL); [HF qwen-image-anime-irl-lora](https://huggingface.co/flymy-ai/qwen-image-anime-irl-lora)

### Inferences
- For "Back to photo" on 6 GB: RealVisXL V5 img2img at denoise 0.45–0.6 + Photorealistic Slider (+2 to +4) + ControlNet Union depth/lineart + skin LoRA at 0.3–0.6, then the face detailer. A second "realistic Klein 4B" route uses the 88 MB Realistic Skin & Face Klein 4B LoRA inside the existing Klein edit (licence: RentCivit only, so images are not cleared for commercial sale).
- The sliders double as a user-facing "how real" knob (negative weights give the reverse: photo→illustration), which maps neatly to a Krita slider.

### Gaps
- No benchmark comparing these LoRAs on illustration→photo; Realize has only 5 thumbs-up.
- Skin LoRA licences (580857, 1426727) do not allow selling images; no commercially-clean high-download skin LoRA was found besides 248951 (Image allowed).

## Style-transfer tools: IP-Adapter style-only/InstantStyle, slider LoRAs as strength knobs, and LCM/Lightning/DMD2/etc. speed LoRAs on 6 GB

### Takeaway
Style-only IP-Adapter ("Style Transfer (SDXL)" weight type and the Precise Style Transfer node) remains the standard SDXL style-reference tool (weights Apache-2.0, node pack in maintenance mode). Slider LoRAs of 3–33 MB give clean strength knobs. For speed, **DMD2 is CC BY-NC 4.0 (non-commercial)**, so SDXL-Lightning (OpenRAIL++), LCM-LoRA (OpenRAIL++) or TCD (MIT) are the licence-clean choices.

### Cited Findings
- IP-Adapter Precise Style Transfer: less style/composition embed bleed, works better in SDXL than SD1.5, start strength 0.8 / boost 0.3 — [comfy.icu](https://comfy.icu/node/IPAdapterPreciseStyleTransfer); weight type "Style Transfer (SDXL)" in IPAdapter Advanced — [RunComfy](https://www.runcomfy.com/sv/comfyui-workflows/comfyui-ipadapter-plus-style-transfer-made-easy)
- h94/IP-Adapter weights: licence apache-2.0 (HF API) — [HF h94/IP-Adapter](https://huggingface.co/h94/IP-Adapter); InstantX/CSGO (style+content composition): apache-2.0, last modified 2024-09-18 — [HF InstantX/CSGO](https://huggingface.co/InstantX/CSGO)
- Detail Tweaker XL, id 122359, 2023-08-07, 218 MB, weights −3 to +3 (positive adds detail, negative removes), start at 1.5; dl 471,046 / up 43,906, Image+Rent — [Civitai 122359](https://civitai.com/models/122359)
- Add Detail – Slider, id 1333749, 2025-03-08, **5 MB**, SDXL/Pony/Illustrious versions, dl 64,500 / up 4,351, RentCivit only — [Civitai 1333749](https://civitai.com/models/1333749); Add Color – Slider, id 1327644, 2025-03-06, **3 MB**, 1.0–2.0 typical, dl 10,215 / up 889 — [Civitai 1327644](https://civitai.com/models/1327644)
- "extremely detailed" slider (ntc), id 229213, v2.0 2024-03-09, 12 MB, range −1 to 1, dl 102,535 / up 10,659, incl. Sell — [Civitai 229213](https://civitai.com/models/229213); "dark (dramatic chiaroscuro lighting)" slider, id 633300, 33 MB, dl 22,837 / up 2,962 — [Civitai 633300](https://civitai.com/models/633300); Multiple XL Sliders (age, weight, hands, brightness), id 238419, 8 MB, dl 92,657, commercial none — [Civitai 238419](https://civitai.com/models/238419)
- Zavy's Dark Atmospheric Contrast (from the ZavyChroma author), id 295530, 217 MB, triggers `dark, chiaroscuro, low-key`, dl 23,537 / up 2,444 — [Civitai 295530](https://civitai.com/models/295530)
- DMD2 Speed LoRA (repost of the official LoRA), id 1608870, 2025-05-22, fp16 376 MB / fp32 751 MB, dl 65,617; poster recommends 8 steps, weight 0.7, LCM sampler, CFG 1.4–1.8 — [Civitai 1608870](https://civitai.com/models/1608870). **Original tianweiy/DMD2 licence: cc-by-nc-4.0** (HF API) — [HF tianweiy/DMD2](https://huggingface.co/tianweiy/DMD2)
- SDXL-Lightning LoRAs 2/4/8-step, 376 MB each, dl 73,297 / up 7,839 — [Civitai 350450](https://civitai.com/models/350450); licence openrail++ — [HF ByteDance/SDXL-Lightning](https://huggingface.co/ByteDance/SDXL-Lightning)
- LCM-LoRA SDXL: openrail++ — [HF latent-consistency/lcm-lora-sdxl](https://huggingface.co/latent-consistency/lcm-lora-sdxl); TCD-SDXL-LoRA: MIT — [HF h1t/TCD-SDXL-LoRA](https://huggingface.co/h1t/TCD-SDXL-LoRA); LEOSAM LCM&TurboMix LoRA, id 216190, **12 MB**, 8-step, dl 48,546 / up 2,727 — [Civitai 216190](https://civitai.com/models/216190)
- Hyper-SD and PCM weights: the HF API returns no licence field — [HF ByteDance/Hyper-SD](https://huggingface.co/ByteDance/Hyper-SD); [HF wangfuyun/PCM_Weights](https://huggingface.co/wangfuyun/PCM_Weights)

### Inferences
- The earlier report proposed DMD2 as a "quick sketch" preset; that is fine for personal use, but a "commercial-only" mode should swap it for SDXL-Lightning 8-step or TCD.
- Thumbnails for the 320 painters + Popular styles could be rendered with Lightning 8-step + style LoRA to cut ~30 steps to 8 (supuesto: style LoRAs trained at 30+ steps, e.g. Pixar Style, may lose colour at low steps, as its author notes for 20 vs 30 steps).
- Slider LoRAs (Detail Tweaker, Photorealistic, Add Color, chiaroscuro) map directly to Krita UI sliders because they are trained for signed weights.

### Gaps
- Hyper-SD and PCM licence text not confirmed.
- No measurement of IP-Adapter style + LoRA + ControlNet together in 6 GB.

## Anthropomorphic/furry SDXL resources to turn an animal photo into an anthro character while keeping it recognisable

### Takeaway
SFW, non-fetish anthro resources are few. The best fit is ArsMachina's "Anthropomorphic" LoRA (cinematic, realistic anthro animals; SDXL 218 MB and Klein 4B 88 MB), and the Ratatoskr checkpoint (animal/creature fine-tune) — but Ratatoskr is declared "SFW and NSFW" and most furry LoRAs/checkpoints (Illustrious/Pony furry) are NSFW-leaning. No source gives a tested recipe for keeping a specific pet recognisable; IP-Adapter tends to trade likeness for quality.

### Cited Findings
- Anthropomorphic (ArsMachina), id 969452, SDXL 2024-12-07, 218 MB, triggers `Anthropomorphic, cinematic setting`, dl 4,918 / up 355, Image+RentCivit; prompt template "Anthropomorphic, cinematic setting, [Animal] dressed as [Anything] in [Setting]"; Klein 4B version 2026-08-25, 88 MB — [Civitai 969452](https://civitai.com/models/969452)
- Ratatoskr (Animal, Creature and Furry), checkpoint, id 192854, V14.1 SDXL 2025-07-14, 6.6 GB, dl 19,882 / up 1,308, Image+RentCivit; fine-tuned for animals/creatures/furries; described as "SFW and NSFW" — [Civitai 192854](https://civitai.com/models/192854)
- XUER Rabbit anthropomorphic, id 456315, 81 MB, dl 472 (rabbit only) — [Civitai 456315](https://civitai.com/models/456315); FurryDalle (style-focused, Illustrious/Anima, linked to YiffyMix ecosystem) — [Civitai 171790](https://civitai.com/models/171790); Fursuit LoRA (costume look) — [Civitai 563588](https://civitai.com/models/563588)
- Pet-portrait ComfyUI write-up: IP-Adapters bias toward quality and "image likeness suffers"; split style and composition references and add ControlNet to keep features — [HackerNoon](https://hackernoon.com/make-masterpiece-pet-portraits-with-comfyui)
- A personal test turning a cat into anime art found the result drifted to a human girl — [DEV Community](https://dev.to/peppercorn_llm/day-11-i-turned-my-cat-into-anime-art-and-the-ai-drew-a-human-girl-instead-one-photo-through-4dkp)

### Inferences
- Best fit for "Humanize": the Klein 4B Anthropomorphic LoRA (88 MB) inside the existing Klein humanize edit, since Klein edits already keep the animal's fur colour and markings; SDXL fallback = RealVisXL/ZavyChroma + Anthropomorphic LoRA + IP-Adapter (plus, ~0.5) on the pet photo + ControlNet depth/canny on the head only.
- Avoid Pony/Illustrious furry checkpoints (YiffyMix-family, Ratatoskr) as defaults because of NSFW leaning; if Ratatoskr is used, force strong SFW negatives.

### Gaps
- No evaluated method or model specifically for "keep this pet recognisable as an anthro"; recipe weights must be tuned locally.
- Ratatoskr licence beyond Civitai permission flags not checked.
