"""UI strings for the docker panel in English and Spanish (pure Python).

The language comes from Krita's/Qt's locale name (e.g. "es_AR"); anything that is not Spanish
falls back to English, and a missing key falls back to English, then to the key itself.
"""

STRINGS = {
    "en": {
        "title": "Krita Atelier",
        "prompt": "Prompt",
        "prompt_placeholder": "Describe the image (works best in English)",
        "enhance": "Enhance",
        "llm_toggle": "Use the local LLM (Ollama)",
        "llm_tooltip": "Translate and rewrite the prompt with the local model; it falls back to "
                       "the rules when Ollama is not running.",
        "llm_unknown": "Local model: checking...",
        "llm_ready": "Local model ready ({model})",
        "llm_missing": "Local model missing ({model}): pull it with ollama pull {model}",
        "llm_down": "Local model not running",
        "llm_starting": "Starting the local model...",
        "llm_start_failed": "The local model did not start; run scripts/ollama.sh start",
        "start_llm": "Start local model",
        "translation_title": "Check the translation",
        "translation_original": "Original: {text}",
        "translation_text": "Translation: {text}",
        "use_translation": "Use translation",
        "edit_translation": "Edit text",
        "enhancing": "Enhancing with the local model...",
        "improve": "Improve text",
        "improving": "Improving the text...",
        "enhanced_with": "Enhanced with the {engine} engine.",
        "notice_llm_fallback": "The local model is not available: the rule-based enhancer was used.",
        "positive": "Positive prompt",
        "negative": "Negative prompt",
        "notice_not_english": "Your prompt is not in English: it is kept as written. "
                              "Prompts work best in English.",
        "style": "Style",
        "photo": "Photo",
        "painting": "Painting",
        "catalog_title": "Painters and styles",
        "catalog_search": "Search painter, style, period or technique...",
        "by_style": "By style",
        "by_painter": "By painter",
        "catalog_add": "Add selected",
        "catalog_selected": "Chosen painters and styles (weight)",
        "references": "References",
        "add_reference": "Add reference...",
        "remove_reference": "Remove",
        "reference_weight": "Weight",
        "drop_references": "Or drag image files onto this tab",
        "model_menu": "Model",
        "technique_strength_klein": "With FLUX.2 Klein: how much of its full repaint shows over the "
                                    "canvas (the opacity of the \"Klein techniques\" group, which "
                                    "you can still change in Krita). 1 shows the whole repaint.",
        "remove_what": "What to remove",
        "remove_what_placeholder": "e.g. the fox, the lamp post (FLUX.2 Klein)",
        "remove_what_tooltip": "FLUX.2 Klein needs the name of what to remove; SDXL fills the mark "
                               "from its surroundings without it",
        "error_empty_remove_klein": "With FLUX.2 Klein, write what to remove.",
        "remove_fill": "Fill without naming",
        "remove_fill_tooltip": "Nothing has to be named: the mark is filled with the background "
                               "around it (Clean up's MAT or LaMa fill). For what is hard to "
                               "describe, like an arm cut by the edge of the photo.",
        "remove_fill_with": "Fill with",
        "remove_fill_with_placeholder": "optional, e.g. the beige wall",
        "remove_fill_with_tooltip": "Optional: what should be there instead, e.g. \"the beige "
                                    "wall\"; then Klein paints it. Empty, the surroundings are "
                                    "continued (leave it empty for that, do not write it).",
        "describe_marked": "Describe the mark",
        "describe_marked_tooltip": "The local vision model names what the mark covers; you can "
                                   "correct it before running.",
        "prepare.describe_marked": "Preparing: the local model names what is marked...",
        "error_describe_marked_failed": "The local model could not name what is marked: write it "
                                        "in the field yourself.",
        "marked_described": "Marked: {text}",
        "model_sdxl": "SDXL",
        "model_klein": "FLUX.2 Klein",
        "model_tooltip": "SDXL: the classic pipeline with all its options. FLUX.2 Klein: edits "
                         "from an instruction in any language, guided by up to 3 references.",
        "model_sdxl_only": "This tab only works with SDXL",
        "model_klein_missing": "FLUX.2 Klein is not installed: missing {files}.",
        "references_klein_note": "With FLUX.2 Klein only the images are used (up to 3); the role, "
                                 "the weight and the shared mood are for SDXL.",
        "error_klein_missing": "The FLUX.2 Klein files are missing on the server (the model menu "
                               "names them); choose SDXL.",
        "drop_face_reference": "Or drag an image file here",
        "reference_role": "What this photo lends to the image",
        "reference_role_general": "Everything",
        "reference_role_style": "Style",
        "reference_role_composition": "Composition",
        "reference_role_structure": "Structure (depth)",
        "reference_role_palette": "Colour palette",
        "reference_region": "Only in selection",
        "reference_region_tooltip": "Keep the current selection as the area this photo guides",
        "error_no_reference_region": "Select the area this photo should guide first.",
        "mood": "Shared mood",
        "describe_mood": "Describe the set",
        "mood_placeholder": "e.g. golden hour light, warm earthy tones",
        "mood_tooltip": "Added to the prompt of Create and Painters and styles when not empty",
        "describing_mood": "Describing what the references share…",
        "choose_references": "Choose reference images",
        "seed": "Seed",
        "seed_placeholder": "empty = random",
        "generate": "Generate",
        "remove_object": "Remove object",
        "add_object": "Add object",
        "object_prompt": "Object to add",
        "light_from": "Light from",
        "left": "Left",
        "light.left": "Left",
        "add_scale": "Size from the scene",
        "add_scale_tooltip": "The mark says where the object stands; its height comes from the "
                             "people, cars and doors found in the photo and the object's real "
                             "height (a person 1.7 m). Off: as tall as the mark.",
        "size_from_scene": "Size from the scene: {metres} m tall is {px} px where it stands "
                           "(the mark was {mark} px), measured on {count} people, cars or doors "
                           "of the photo.",
        "size_no_references": "Size from the scene: no people, cars or doors found to measure "
                              "the photo; the mark's height was used.",
        "size_unknown": "Size from the scene: the real height of that is unknown; the mark's "
                        "height was used.",
        "light.right": "Right",
        "light.top": "Above (overhead)",
        "light.bottom": "Below",
        "light.behind": "Behind (backlight)",
        "light_from_tooltip": "Where the light comes from, as you look at the photo: Left is the "
                              "left of the image. Above casts a short shadow under the object, "
                              "Below casts none on the ground, Behind darkens the object, gives "
                              "it a bright outline and casts its shadow toward you.",
        "right": "Right",
        "top": "Top",
        "bottom": "Bottom",
        "expand": "Expand",
        "upscale_x2": "Upscale ×2",
        "upscale_x4": "Upscale ×4",
        "cancel": "Cancel",
        "check_server": "Check server",
        "start_server": "Start server",
        "starting_server": "Starting ComfyUI...",
        "server_start_failed": "ComfyUI did not start; open Krita AI Diffusion and start its server.",
        "server_unknown": "Server: checking...",
        "server_ok": "Server: ComfyUI reachable at {url}",
        "server_down": "Server: ComfyUI not reachable at {url}",
        "job_idle": "Job: none",
        "job_running": "Job: {job} running...",
        "job_done": "Job: {job} finished",
        "job_failed": "Job: {job} failed",
        "job_cancelled": "Job: {job} cancelled",
        "result_none": "Last result: none",
        "result_layer": "Layer created: {layer}",
        "result_recipe": "Recipe saved: {path}",
        "warning_document_not_saved": "The document is not saved, so no recipe was written. "
                                      "Save the document to keep recipes.",
        "error_comfy": "ComfyUI error: {detail}",
        "error_gpu_memory": "The graphics card ran out of memory, even after freeing it and trying again. Close other programs that use it (for example Krita AI Diffusion or a game) and try again.",
        "error_comfy_unreachable": "ComfyUI is not running. Press Start server (next to Check server, at the bottom of the panel).",
        "error_comfy_interrupted": "The job was cancelled in ComfyUI, probably by another program using it (for example Krita AI Diffusion). Try again.",
        "error_comfy_missing_model": "ComfyUI does not have a model this job needs. Check the models in Settings, or turn on choosing the model by style.",
        "error_comfy_timeout": "ComfyUI took longer than the time limit. Try a smaller image, or raise the time limit in Settings.",
        "error_value": "Invalid input: {detail}",
        "error_other": "Unexpected error ({kind}): {detail}",
        "error_no_document": "Open a document first.",
        "error_empty_prompt": "Write a prompt first.",
        "error_empty_object": "Describe the object to add first.",
        "error_no_selection_remove": "Mark the object to remove with the brush or select it first "
                                     "(no mark and no active selection).",
        "error_no_mask_replace": "Mark the object to replace with the brush or select it first "
                                 "(no mark and no active selection).",
        "error_no_mask_modify": "Mark the area to modify with the brush or select it first "
                                "(no mark and no active selection).",
        "error_empty_replace": "Describe the new object first.",
        "error_empty_modify": "Describe the change first.",
        "error_no_selection_add": "Mark where the object should stand (its feet at the bottom of "
                                  "the paint) or select that area first.",
        "error_invalid_seed": "The seed must be a whole number from 0 to 2147483647, or empty.",
        "cancelled": "Cancelled.",
        "interview": "Creative interview",
        "analyze_references": "Analyze references",
        "analyzing": "Analyzing references with the local model...",
        "interview_analyzed": "Analyzed {count} reference(s).",
        "apply_answers": "Apply answers",
        "interview_take_from": "From photo {photo} use:",
        "interview_color": "Colour",
        "interview_finishing": "Finishing",
        "interview_none": "Analyze the references first.",
        "interview_ready": "Answers applied: {take}",
        "error_no_references": "Add at least one reference image to analyze.",
        "aspect_subjects": "Subjects",
        "aspect_faces": "Faces / identity",
        "aspect_pose": "Pose",
        "aspect_composition": "Composition",
        "aspect_palette": "Colour palette",
        "aspect_lighting": "Lighting",
        "aspect_clothing": "Clothing",
        "aspect_objects": "Objects",
        "aspect_background": "Background",
        "aspect_style": "Artistic style",
        "finish": "Colour and finishing",
        "subject": "Subject to find",
        "subject_placeholder": "subject for segmentation (default: the prompt)",
        "find_subject": "Find subject",
        "find_subjects": "Find subjects",
        "find_subjects_tooltip": "Lists every person and object in the picture with their parts "
                                 "(the field above, when filled, is what to look for); click one "
                                 "or several: together they are the subject of Focus and Depth "
                                 "of field.",
        "subjects_picked": "Subject: {names}",
        "subject_none": "Subject: none found",
        "subject_found": "Subject: {name} ({count} match(es))",
        "colour": "Colour",
        "colour_full": "Full colour",
        "colour_bw": "Black and white",
        "colour_sepia": "Sepia",
        "colour_per_object": "Per object (keep the subject in colour)",
        "apply_colour": "Apply colour",
        "colour_done": "Colour layers: {count}",
        "finish_tone": "Tone",
        "finish_focus": "Focus",
        "finish_depth_of_field": "Depth of field",
        "finish_vignette": "Vignette",
        "finish_grain": "Grain",
        "finish_strength_tooltip": "How strong this effect is: 100 % is the usual effect; more "
                                   "makes the filter itself stronger (more sharpening, more blur, "
                                   "brighter shadows), not only its layer more opaque.",
        "apply_finishing": "Apply finishing",
        "finishing_done": "Finishing layers: {count}",
        "finishing_depth": "Depth of field followed the photo's depth (Depth Anything 3).",
        "mix": "Mix techniques",
        "mix_regions": "Per region: the first technique only in the selection (a second one, outside it)",
        "show_examples": "Show technique examples",
        "rendering_examples": "Rendering technique examples...",
        "examples_done": "Technique examples ready: {count}",
        "mix_done": "Technique layers: {layers}",
        "summary_style": "Style: {style}",
        "summary_techniques": "Techniques: {techniques}",
        "summary_references": "References: {count}",
        "summary_colour": "Colour: {colour}",
        "summary_finishing": "Finishing: {finishing}",
        "estimate": "Estimate: about {seconds} s for {images} image(s) at {steps} steps.",
        "error_no_subject": "Find the subject first (Find subject).",
        "error_no_techniques": "Choose at least one technique to mix.",
        "error_empty_subject": "Write the subject to find first.",
        "error_no_finishing": "Tick at least one finishing effect.",
        "mark_brush": "Mark with brush",
        "clear_mark": "Clear mark",
        "selection_to_mark": "Selection to mark",
        "selection_to_mark_tooltip": "Paint the active selection (e.g. from Detect) into this "
                                     "tab's mark, so you can add parts with the brush or take "
                                     "them out with the eraser (E).",
        "selection_marked": "The selection is now the mark: paint to add parts, use the eraser "
                            "(E) on the mark to take them out.",
        "error_no_selection_to_mark": "Nothing is selected: select an area (or use Detect → "
                                      "Make it the selection) first.",
        "mark_tooltip": "Paints on this operation's own mark layer, in its own colour.",
        "mark_add_tooltip": "Paint where the object goes: its feet at the bottom of the paint and "
                            "its height equal to the painted height.",
        "mark_ready": "Paint over the object on this operation's own {colour} mark layer.",
        "mark_ready_brush": "Paint over the object on this operation's own mark layer: "
                            "brush ready, {colour}, {size} px.",
        "colour.red": "red",
        "colour.blue": "blue",
        "colour.green": "green",
        "colour.yellow": "yellow",
        "prepare.translate": "Preparing: the local model translates and improves the text...",
        "prepare.describe": "Preparing: the local model describes the canvas...",
        "prepare.confirm": "Waiting for you: check the translation under the tabs and confirm it.",
        "job_preparing": "Job: {job} preparing...",
        "mark_ready_place": "Paint where the object should stand on the {colour} mark layer "
                            "(feet at the bottom of the paint).",
        "mark_ready_add": "Paint where the object should stand on the yellow mark layer "
                          "(feet at the bottom of the paint): brush ready, {size} px.",
        "mark_cleared": "Mark removed.",
        "area.mark": "Uses: the painted mark.",
        "area.mark_over_selection": "Uses: the painted mark (it wins over the active selection; "
                                    "clear the mark to use the selection).",
        "area.selection": "Uses: the active selection.",
        "area.none": "Nothing marked or selected yet.",
        "area.canvas": "Nothing marked or selected: the whole image changes.",
        "mark_none": "There is no mark to clear.",
        "replace": "Replace",
        "replace_prompt": "New object",
        "modify": "Modify",
        "modify_prompt": "Change to make",
        "modify_strength": "Strength",
        "stage.upload": "Uploading",
        "stage.generate": "Generating",
        "stage.refine": "Refining",
        "stage.upscale": "Upscaling",
        "stage.segment": "Segmenting",
        "stage.cut": "Cutting out",
        "stage.masks": "Building masks",
        "stage.layers": "Adding layers",
        "stage.tone": "Tone",
        "stage.focus": "Focus",
        "stage.depth_of_field": "Depth of field",
        "stage.vignette": "Vignette",
        "stage.grain": "Grain",
        "stage_steps": "{stage} {value}/{maximum}",
        "stage_line": "{stage} (step {index} of {count})",
        "tech.oil_impasto": "Oil impasto",
        "tech.chiaroscuro": "Chiaroscuro",
        "tech.sfumato": "Sfumato",
        "tech.watercolor": "Watercolor",
        "tech.pointillism": "Pointillism",
        "tech.ukiyo_e": "Ukiyo-e",
        "tech.alla_prima": "Alla prima",
        "tech.glazing": "Glazing",
        "tab_create": "Create",
        "tab_references": "References",
        "tab_techniques": "Painters and styles",
        "tab_remove": "Remove",
        "tab_replace": "Replace",
        "tab_modify": "Change",
        "group_create": "Create",
        "group_photo": "Photo",
        "group_people": "People",
        "group_landscape": "Landscape",
        "tab_scene_cleanup": "Clean up the scene",
        "hint_scene_cleanup": "Cables, poles, lamps, signs and what a cleanup left behind: "
                              "found, marked and filled from around them.",
        "group_objects": "Objects",
        "group_output": "Output",
        "tab_add": "Add object",
        "tab_expand": "Expand",
        "tab_upscale": "Upscale",
        "tab_denoise": "Reduce noise",
        "denoise_method": "Method",
        "denoise_method_tooltip": "Krita's wavelet reducer: instant, no AI. AI: a small model that "
                                  "cleans the noise keeping more detail (1xDeNoise, through "
                                  "ComfyUI, a few seconds).",
        "denoise.wavelet": "Krita (no AI)",
        "denoise.ai": "AI (1xDeNoise)",
        "denoise_strength": "Strength",
        "denoise_strength_tooltip": "How much noise goes; too much washes the detail. Moving it "
                                    "changes the photo at once.",
        "denoise": "Reduce noise",
        "denoise_remove": "Remove",
        "denoise_done": "Noise reduced: {layer}. Move Strength to adjust it.",
        "denoise_removed": "Noise reduction removed.",
        "denoise_none": "There was no noise reduction to remove.",
        "error_denoise_model_missing": "The AI model 1xDeNoise_realplksr_otf.safetensors is not "
                                       "in ComfyUI's upscale_models folder.",
        "tab_sharpen": "Sharpen",
        "sharpen_method": "Method",
        "sharpen_method_tooltip": "High pass: frequency separation, natural and fine. Unsharp mask: "
                                  "the classic one. Edges only: contours sharper, skies and skin "
                                  "left smooth.",
        "sharpen.high_pass": "High pass (frequency separation)",
        "sharpen.unsharp": "Unsharp mask",
        "sharpen.edges": "Edges only",
        "sharpen_amount": "Amount",
        "sharpen_amount_tooltip": "How strong: the high pass layer's opacity, or the unsharp "
                                  "mask's amount.",
        "sharpen_radius": "Radius",
        "sharpen_radius_tooltip": "How fine the detail sharpened: small for textures, larger for "
                                  "outlines.",
        "sharpen_threshold": "Threshold",
        "sharpen_threshold_tooltip": "Leaves small differences (noise, grain) unsharpened.",
        "sharpen": "Sharpen",
        "sharpen_remove": "Remove",
        "sharpen_done": "Sharpened: {layer}. Move the controls to adjust it.",
        "sharpen_removed": "Sharpening removed.",
        "sharpen_none": "There was no sharpening to remove.",
        "separate_frequencies": "Separate frequencies (to retouch)",
        "separate_frequencies_tooltip": "Adds Low frequency (the picture blurred at Radius) and "
                                        "High frequency (its texture): paint on the low one to even "
                                        "tones and spots, the texture stays.",
        "separate_done": "\"{group}\" added: paint on Low frequency to even the tones.",
        "tab_straighten": "Straighten",
        "straighten_intro": "Levels a tilted horizon and makes converging verticals (buildings "
                            "shot looking up) parallel. GeoCalib measures the camera; the result "
                            "is a new layer, its empty corners painted by the AI or zoomed away.",
        "straighten_level": "Level the horizon",
        "straighten_level_tooltip": "Undo the camera's tilt (roll).",
        "straighten_verticals": "Straighten the verticals",
        "straighten_verticals_tooltip": "Undo the camera looking up or down (pitch): walls and "
                                        "poles become parallel.",
        "straighten": "Straighten",
        "straighten_fill": "Fill the corners with AI (no crop)",
        "straighten_fill_tooltip": "Keep the whole picture at its size and let SDXL paint the "
                                   "corners the turn leaves empty, on a layer of their own. "
                                   "Untick to zoom in instead: no AI, but the edges are cropped.",
        "straighten_done_filled": "Tilt {roll}°, looking up or down {pitch}°: corrected, the empty "
                                  "corners painted by the AI.",
        "straighten_done": "Tilt {roll}°, looking up or down {pitch}°: corrected, zoomed {zoom} %.",
        "error_straighten_nothing": "Tick the horizon, the verticals or both.",
        "error_geocalib_missing": "ComfyUI has no Camera calibration (GeoCalib) node: link "
                                  "comfyui_nodes/atelier_geocalib into ComfyUI/custom_nodes, install "
                                  "GeoCalib there and restart ComfyUI.",
        "upscale_clean": "Clean JPEG artifacts first",
        "upscale_clean_tooltip": "Removes the blocks and halos of JPEG compression before "
                                 "upscaling (1xDeJPG; about 10 s more on a 2.6 MP photo).",
        "tab_finish": "Finish",
        "tab_photoreal": "Back to photo",
        "photoreal_intro": "Repaint the picture, or the selected part, as one real photograph: "
                           "what was added, drawn or changed takes the photo's light, shadows, "
                           "colour, grain and focus, and stops looking painted or pasted. The "
                           "result is a new \"Back to photo\" layer.",
        "photoreal_description": "What it shows",
        "photoreal_description_placeholder": "Optional, e.g. a woman on a beach at sunset",
        "photoreal_strength": "Strength",
        "photoreal_strength_tooltip": "Low only evens out what was added; high makes everything "
                                      "a photograph but changes more details (faces too). With "
                                      "Klein it is the result layer's opacity.",
        "photoreal_zone": "Only in the selection",
        "photoreal_zone_tooltip": "Only the selected part becomes a photo, the rest stays as it "
                                  "is. Select it first: Find → Make it the selection, or Krita's "
                                  "selection tools (Shift adds, Alt takes away).",
        "photoreal_passes": "Passes",
        "photoreal_passes_tooltip": "How many times it runs, each pass on the previous result: a "
                                    "drawing gets closer to a photo each time. Each pass leaves "
                                    "its own layer. With Alternate, each pass runs both models "
                                    "(5 is 5 SDXL and 5 Klein passes).",
        "photoreal_alternate": "Alternate SDXL and Klein",
        "photoreal_alternate_tooltip": "Each pass runs both models, the one chosen above first "
                                       "(SDXL, Klein, SDXL, Klein…): in trials it got to a photo "
                                       "fastest.",
        "back_to_photo": "Back to photo",
        "tab_portrait": "Portrait",
        "tab_landscape": "Landscape",
        "hint_landscape": "The sky, the vegetation and the water of the photo: their colour, and "
                          "a new sky. Analyze first; every change is a preview until Apply.",
        "landscape_analyze": "Analyze the landscape",
        "landscape_analyze_tooltip": "Finds the sky, the vegetation and the water (the local "
                                     "model first says which there are) and shows them as "
                                     "masks.",
        "landscape_masks_tooltip": "The areas found, one colour each. Hiding them reads back what "
                                   "you painted or erased on them, and the preview follows.",
        "prepare.landscape_check": "Preparing: the local model checks what the photo shows...",
        "landscape_none_seen": "The local model sees no sky, vegetation or water in the photo: "
                               "nothing was looked for.",
        "landscape_found": "Found: {areas}. Move the sliders: the photo follows them.",
        "landscape_nothing": "Nothing found: paint the masks with Edit mask.",
        "landscape_done": "Landscape: {count} retouch layers (a preview: the photo is unchanged "
                          "until Apply).",
        "landscape_apply": "Apply to the photo",
        "landscape_apply_tooltip": "Bakes every change into one Retouched landscape layer and "
                                   "removes the masks and the preview.",
        "landscape_applied": "Landscape retouched: one Retouched landscape layer.",
        "landscape_nothing_to_apply": "Landscape: nothing to apply yet.",
        "landscape_discarded": "The landscape is as it was.",
        "area.sky": "Sky",
        "area.vegetation": "Vegetation",
        "area.water": "Water",
        "scene_control.hue": "Hue",
        "scene_control.saturation": "Saturation",
        "scene_control.brightness": "Brightness",
        "scene_control.contrast": "Contrast",
        "new_sky": "New sky",
        "sky_look.clear": "Clear",
        "sky_look.clear_light": "Pale clear",
        "sky_look.clouds": "Cumulus clouds",
        "sky_look.scattered": "Scattered clouds",
        "sky_look.cirrus": "Cirrus",
        "sky_look.towering": "Towering clouds",
        "sky_look.morning": "Morning",
        "sky_look.midday": "Midday",
        "sky_look.afternoon": "Afternoon",
        "sky_look.fair_weather": "Fair weather",
        "sky_look.mackerel": "Mackerel sky",
        "sky_look.broken_clouds": "Broken clouds",
        "sky_look.lenticular": "Lenticular clouds",
        "sky_look.sun": "Bright sun",
        "sky_look.hazy_summer": "Hazy summer",
        "sky_look.tropical_day": "Tropical",
        "sky_look.mountain": "Mountain blue",
        "sky_look.bright_overcast": "Bright overcast",
        "sky_look.overcast": "Overcast",
        "sky_look.golden_hour": "Golden hour",
        "sky_look.sunrise": "Sunrise",
        "sky_look.pastel": "Pastel",
        "sky_look.sunset": "Sunset",
        "sky_look.fiery": "Fiery sunset",
        "sky_look.purple_sunset": "Purple sunset",
        "sky_look.sunset_clear": "Clear sunset",
        "sky_look.blue_hour": "Blue hour",
        "sky_look.dusk": "Dusk",
        "sky_look.moon": "Full moon",
        "sky_look.stars": "Starry night",
        "sky_look.milky_way": "Milky Way",
        "sky_look.storm": "Storm",
        "sky_look.lightning": "Lightning",
        "sky_look.rain": "Rain",
        "sky_look.fog": "Fog",
        "sky_look.snow": "Snow",
        "sky_look.rainbow": "Rainbow",
        "sky_look.aurora": "Northern lights",
        "sky_look.dramatic": "Sunbeams",
        "water_look.calm_turquoise": "Calm turquoise",
        "water_look.calm_deep": "Calm deep blue",
        "water_look.glassy": "Glassy",
        "water_look.tropical": "Tropical",
        "water_look.waves": "Rolling waves",
        "water_look.surf": "Surf",
        "water_look.teal_waves": "Teal waves",
        "water_look.whitecaps": "Whitecaps",
        "water_look.stormy": "Stormy with foam",
        "water_look.dark_storm": "Dark storm sea",
        "new_water": "New water",
        "own_photo": "Your own photo…",
        "error_own_photo": "That file could not be read as an image.",
        "sky_replace": "Use this sky",
        "sky_replace_tooltip": "FLUX.2 Klein paints the chosen sky (about 25 s, once per sky), or "
                               "your own photo is used as it is; only the sky's mask takes it.",
        "water_replace": "Use this water",
        "water_replace_tooltip": "FLUX.2 Klein paints the chosen water (about 25 s, once per "
                                 "look), or your own photo is used; only the water's mask takes "
                                 "it.",
        "sky_strength_tooltip": "How much of the new sky shows.",
        "water_strength_tooltip": "How much of the new water shows.",
        "sky_job": "Painting the new sky with FLUX.2 Klein",
        "water_job": "Painting the new water with FLUX.2 Klein",
        "error_no_water": "There is no water mask: Analyze, or paint the water's mask with Edit "
                          "mask.",
        "sky_match": "Match the light",
        "sky_match_tooltip": "The rest of the photo leans toward the new sky's light (warmer at "
                             "sunset, cooler at dusk).",
        "error_no_sky": "There is no sky mask: Analyze, or paint the sky's mask with Edit mask.",
        "hint_portrait": "Retouch a face part by part, live: eyes, eyebrows, nose, lips and skin. "
                         "Analyze faces first: only faces big enough can be retouched this way "
                         "(for small ones, use Details).",
        "portrait_analyze": "Analyze faces",
        "portrait_analyze_tooltip": "Finds the faces of the photo and says which are big enough "
                                    "to retouch part by part.",
        "portrait_parts": "Finding the face's parts",
        "portrait_face": "Face {number} · {width}×{height} px",
        "portrait_too_small": "Face {number} · {width}×{height} px — too small (needs {min} px)",
        "portrait_found": "Faces: {count}, {eligible} big enough. Pick one to find its parts.",
        "portrait_none": "No faces found in the photo.",
        "portrait_none_eligible": "No face is big enough to retouch part by part (it needs {min} "
                                  "px). Use Details to repaint small faces.",
        "portrait_parts_found": "Face {number}: {parts}. Move the sliders: the face follows them.",
        "portrait_parts_none": "Face {number}: no part was found; it cannot be retouched here.",
        "portrait_done": "Face {number}: {count} retouch layers (a preview: the photo is "
                         "unchanged until Apply to the face).",
        "portrait_parts_missing": "Not found: {parts}. Paint their masks with Add if you "
                                  "want them.",
        "portrait_masks_show": "Show masks",
        "portrait_masks_hide": "Hide masks · see the result",
        "portrait_masks_tooltip": "The parts found, one colour each. Hiding them reads back what "
                                  "you painted or erased on them, and the preview follows.",
        "portrait_masks_shown": "The masks show what each slider changes. Paint or erase them "
                                "with Edit mask, then hide them to see the result.",
        "portrait_compare": "Hold to compare",
        "portrait_compare_tooltip": "While pressed, the photo without the retouch.",
        "portrait_edit_mask": "Add",
        "portrait_edit_mask_tooltip": "The brush in the mask's colour: what you paint is added "
                                      "to the mask. Hide the masks to see the result.",
        "portrait_editing": "Adding to the {part} mask: paint in {colour} over what should "
                            "change. Erase takes parts out, Soften edge blurs the border. Hide the masks to "
                            "see the result.",
        "masks_title": "Masks",
        "pieces_title": "Found in this mask",
        "pieces_tooltip": "What the search found, piece by piece: untick one to take it out of "
                          "the mask, tick it to put it back. What you painted or erased stays.",
        "pieces_pick": "Touch to remove",
        "pieces_pick_tooltip": "The eraser on this mask: touch each piece you do not want; when "
                               "the masks are hidden, every touched piece goes out whole.",
        "pieces_picking": "Touch to remove on the {part} mask: touch each piece you do not want "
                          "with the eraser, then hide the masks.",
        "pieces_removed": "Taken out whole: {pieces}.",
        "add_integrate": "Integrate it →",
        "add_integrate_tooltip": "The next step: the object just added becomes Integrate's mark, "
                                 "with its name and its light.",
        "integrate_step_ready": "The added object is marked in purple: adjust it, then Integrate.",
        "integrate_layer": "Mark the active layer",
        "integrate_layer_tooltip": "For a pasted object: what is painted on the active layer (or "
                                   "what its transparency mask shows) becomes the mark.",
        "integrate_layer_ready": "Marked in purple: what layer {layer} holds. Then Integrate.",
        "error_integrate_no_layer": "Choose the layer with the object (a paint layer) in Krita's "
                                    "Layers docker first.",
        "error_integrate_layer_empty": "That layer has nothing painted to integrate.",
        "error_integrate_no_added": "The added object's layer is gone: mark the object or use "
                                    "Mark the active layer.",
        "points_title": "Points",
        "points_tooltip": "Paint dots on the photo: a green dot on what to take into this mask, a "
                          "red dot on what to leave out; Find from points adds what they touch.",
        "points_add": "+ Point",
        "points_add_tooltip": "The brush in green on a points layer: a dot on what to take in.",
        "points_subtract": "− Point",
        "points_subtract_tooltip": "The brush in red on a points layer: a dot on what to leave out.",
        "points_find": "Find from points",
        "points_find_tooltip": "SAM looks at what the points touch and adds it to this mask as "
                               "one more piece.",
        "points_placing_add": "Paint a green dot on each thing to take into the {part} mask, "
                              "then Find from points.",
        "points_placing_subtract": "Paint a red dot on what to leave out of the {part} mask, "
                                   "then Find from points.",
        "points_none": "Paint at least one green point (+ Point) on what to take in.",
        "points_nothing": "SAM found nothing at those points: move them and try again.",
        "points_outside": "What the points touch is outside the {part} mask's area.",
        "points_added": "Added to the {part} mask: what the points touch.",
        "concept.picked": "picked with points",
        "clutter.picked": "Picked with points",
        "clutter.lines": "Cables found as lines",
        "integrate_shadow": "Contact shadow",
        "integrate_shadow_tooltip": "Adds a \"Contact shadow\" layer: the object's shadow on the "
                                    "ground, away from Light from, and a dark contact under its "
                                    "base. Lower the layer's opacity to soften it.",
        "pieces_picking_mark": "Touch to remove on the {part} mark: touch each piece you do not "
                               "want with the eraser; they go out whole when you run it.",
        "piece_out": "{piece} left out of the {part} mask.",
        "piece_in": "{piece} back in the {part} mask.",
        "concept.sky": "sky",
        "concept.tree": "tree",
        "concept.forest": "forest",
        "concept.grass": "grass",
        "concept.water": "water",
        "concept.sea": "sea",
        "refine_title": "Refine edge",
        "refine_tooltip": "Feather, harden or move the edge of the whole mask. The sliders always "
                          "start from the mask as it was; Keep fixes the result.",
        "refine_mask": "Mask",
        "refine_feather": "Feather",
        "refine_feather_tooltip": "A softer edge all around: the change fades out.",
        "refine_hardness": "Hardness",
        "refine_hardness_tooltip": "A harder edge: the soft part of the border goes in or out.",
        "refine_shift": "Shift edge",
        "refine_shift_tooltip": "Grow (right) or shrink (left) the mask.",
        "refine_keep": "Keep this edge",
        "refine_keep_tooltip": "Fix the refined mask; the sliders start again from it.",
        "refine_done": "Refined the {part} mask. Hide the masks to see the result.",
        "refine_follow": "Follow the photo",
        "refine_follow_tooltip": "BiRefNet (in ComfyUI) traces the edge of the object in the photo, "
                                 "hair included, and the mask's edge takes it. Works on the mask "
                                 "of an object or of what surrounds it.",
        "refine_followed": "The {part} mask follows the photo's edge. Hide the masks to see "
                           "the result.",
        "mask_line": "Line",
        "mask_line_tooltip": "Straight lines on this mask (a cable, a wire, an edge): click where "
                             "it starts, click at each bend, double-click where it ends. As wide "
                             "as the brush.",
        "mask_lining": "Lines on the {part} mask: click the start, each bend, double-click the "
                       "end. Hide the masks to see the result.",
        "mask_polygon": "Polygon",
        "mask_polygon_tooltip": "An exact outline on this mask: click each corner and "
                                "double-click to close; the polygon is painted into the mask. "
                                "Draw as many as you need.",
        "mask_polygoning": "Polygons on the {part} mask: click each corner, double-click to "
                           "close; each one is painted into the mask.",
        "mask_polygon_minus": "Polygon −",
        "mask_polygon_minus_tooltip": "Take an exact outline out of this mask: click each "
                                      "corner and double-click to close; the polygon is taken "
                                      "out. Draw as many as you need.",
        "mask_polygon_erasing": "Taking polygons out of the {part} mask: click each corner, "
                                "double-click to close.",
        "mask_soften": "Soften edge",
        "mask_soften_tooltip": "A blur brush on this mask: pass it along the edge and the mask "
                               "fades there instead of stopping sharply.",
        "mask_softening": "Softening the {part} mask: pass the brush along its edge. Hide the "
                          "masks to see the result.",
        "mask_erase": "Erase",
        "mask_erase_tooltip": "The eraser on this mask: what you paint over is taken out of it.",
        "mask_erasing": "Erasing from the {part} mask: paint over what should not change. Add "
                        "paints again. Hide the masks to see the result.",
        "portrait_apply": "Apply to the face",
        "portrait_apply_tooltip": "Bakes every change into one Retouched face layer and removes "
                                  "the masks and the preview.",
        "portrait_applied": "Face {number} retouched: one Retouched face layer.",
        "portrait_nothing_to_apply": "Face {number}: nothing to apply yet.",
        "portrait_discard": "Discard",
        "portrait_discard_tooltip": "Removes the preview and the masks: the photo as it was.",
        "portrait_discarded": "Face {number} is as it was.",
        "lip_colour": "Colour",
        "lip.nude": "Nude",
        "lip.pink": "Pink",
        "lip.coral": "Coral",
        "lip.red": "Red",
        "lip.berry": "Berry",
        "lip.brown": "Brown",
        "lip_strength_tooltip": "How much of the colour shows over the lips.",
        "eye_colour": "Colour",
        "eye.brown": "Brown",
        "eye.hazel": "Hazel",
        "eye.green": "Green",
        "eye.blue": "Blue",
        "eye.grey": "Grey",
        "eye.amber": "Amber",
        "eye_strength_tooltip": "How much of the colour shows over the iris (the whites keep "
                                "theirs).",
        "part.teeth": "Teeth",
        "face_control.whiteness": "Whiteness",
        "part.heal": "Spots and moles",
        "part.under_eyes": "Under the eyes",
        "face_control.reduce": "Reduce",
        "portrait_final_touch": "Final touch",
        "portrait_final_touch_tooltip": "Eyes a little brighter and in focus, lips and eyebrows "
                                        "in focus. The sliders show the values: adjust them.",
        "portrait_final_touch_done": "Final touch on: {parts}. Adjust the sliders if you like.",
        "portrait_final_touch_none": "No eyes, lips or eyebrows found: paint their masks first.",
        "portrait_heal_paint": "Paint spots",
        "portrait_heal_tooltip": "Paint over moles, spots and blemishes with the brush; the "
                                 "eraser (E) takes a stroke out.",
        "portrait_heal_hint": "Paint over each spot, then hide the masks: the spots are filled "
                              "from the skin around them.",
        "colour.white": "white",
        "part.eyes": "Eyes",
        "part.eyebrows": "Eyebrows",
        "part.nose": "Nose",
        "part.lips": "Lips",
        "part.skin": "Skin",
        "face_control.brightness": "Brightness",
        "face_control.sharpness": "Sharpness",
        "face_control.saturation": "Saturation",
        "face_control.darkness": "Darkness",
        "face_control.colour": "Colour",
        "face_control.warmth": "Warmth",
        "face_control.smoothing": "Smoothing",
        "tone": "Tone",
        "tone_none": "None",
        "tone_swatch": "Monk skin tone {number} of 10 (1 the lightest, 10 the darkest)",
        "tone_tooltip": "Skin tone on the Monk scale: the colour of the face, neck and chest "
                        "changes, their texture stays. Small steps look natural; a jump of many "
                        "tones looks painted (lower the intensity).",
        "undertone": "Undertone",
        "undertone.warm": "Warm",
        "undertone.neutral": "Neutral",
        "undertone.cool": "Cool",
        "tone_strength": "Intensity",
        "tone_strength_tooltip": "How much of the tone shows over the skin.",
        "tone_realistic": "Realistic (FLUX.2 Klein, about 25 s per tone)",
        "tone_realistic_tooltip": "FLUX.2 Klein paints the tone with real skin shading; only its "
                                  "colours are taken, so the face, its features and its texture "
                                  "stay the photo's. Each tone is painted once; the intensity is "
                                  "then live.",
        "tone_realistic_job": "Painting the skin tone with FLUX.2 Klein",
        "tab_develop": "Develop",
        "hint_develop": "First treatment of a photo: light, contrast and colour as Krita filter "
                        "layers in the \"Atelier develop\" group, editable and at the photo's "
                        "own depth. No AI.",
        "develop_auto": "Automatic",
        "develop_auto_tooltip": "Reads the picture's light and sets every control, then applies "
                                "them. Then move the sliders: the photo follows them.",
        "develop_brightness": "Brightness",
        "develop_brightness_tooltip": "Lighter or darker mid tones (Levels gamma).",
        "develop_contrast": "Contrast",
        "develop_contrast_tooltip": "Deeper blacks and brighter whites, or softer below zero.",
        "develop_shadows": "Shadows",
        "develop_shadows_tooltip": "Lifts only the dark areas (deep shade), not the rest.",
        "develop_highlights": "Highlights",
        "develop_highlights_tooltip": "Tones down only the bright areas (sun, artificial light).",
        "develop_local_contrast": "Local contrast",
        "develop_local_contrast_tooltip": "Detail and depth in every area: the HDR look.",
        "develop_detail": "Detail",
        "develop_detail_tooltip": "Fine textures stand out (small-scale local contrast): the "
                                  "gritty HDR look.",
        "develop_hdr": "HDR look",
        "develop_hdr_tooltip": "A starting point: Automatic for this photo with an HDR look on "
                               "top (lifted shadows, held highlights, local contrast, detail and "
                               "colour). Every slider can be moved from there.",
        "develop_hdr_choose": "Choose a look...",
        "develop_hdr_done": "HDR {look}: move the sliders from here.",
        "hdr.natural": "Natural",
        "hdr.soft": "Soft",
        "hdr.vivid": "Vivid",
        "hdr.dramatic": "Dramatic",
        "hdr.detail": "Gritty detail",
        "develop_vibrance": "Vibrance",
        "develop_vibrance_tooltip": "More or less colour saturation.",
        "develop_zone": "Only in the selection",
        "develop_zone_tooltip": "Develop only the selected part of the photo. Select it first: "
                                "Find → pick the object → Make it the selection, or draw it; "
                                "Krita's selection tools add (Shift) or take away (Alt) parts.",
        "develop_zone_update": "Use the selection again",
        "develop_zone_update_tooltip": "Redraw now with the current selection (moving a slider "
                                       "also follows a new or edited selection).",
        "develop_zone_done": "Develop limited to the selection.",
        "error_no_selection_zone": "Select a part of the photo first (Find → Make it the "
                                   "selection, or Krita's selection tools).",
        "develop_reset": "Reset",
        "develop_reset_tooltip": "Every control to zero and the develop layers removed. Use it "
                                 "after retouching the photo: the next move reads its dark and "
                                 "bright areas again.",
        "develop_done": "Develop layers: {count}",
        "develop_removed": "Develop removed: the photo is as it was.",
        "hint_create": "Describe the image, enhance the prompt if you want to edit it, and generate "
                       "it as a new layer.",
        "hint_references": "Reference photos guide generation and techniques. Analyze them to "
                           "answer the creative interview.",
        "hint_techniques": "Choose painters and styles, then apply them to what the canvas shows. "
                           "Each technique becomes its own layer, mixed at its weight.",
        "hint_remove": "Paint over the object with the brush (or select it) and remove it.",
        "hint_replace": "Paint over the object, describe what goes in its place and replace it.",
        "hint_modify": "Paint over the area, describe the change and choose how strong it is.",
        "hint_add": "Describe the object and paint where it stands: the mark gives its position "
                    "and height.",
        "hint_expand": "Choose how many pixels to add on each side. The description is optional.",
        "hint_upscale": "Enlarge the whole document with the AI upscaler.",
        "hint_finish": "Find the subject, then apply colour and finishing effects as layers.",
        "create_photo": "Photorealism",
        "create_photo_tooltip": "A photograph: the photographic model and photo terms.",
        "create_painting": "Drawing or painting",
        "create_painting_tooltip": "A drawing or painting: the artistic model and painting terms.",
        "use_techniques": "Use the chosen painters and styles",
        "use_techniques_tooltip": "Generate with the painters and styles chosen in their tab.",
        "technique_description": "Description (optional)",
        "technique_description_placeholder": "what the canvas shows, e.g. a woman in a café",
        "technique_strength": "Strength",
        "technique_strength_tooltip": "How much the technique repaints the canvas. With \"Keep the image\" on, a high strength changes the painting, not the drawing.",
        "technique_fidelity": "Keep the image",
        "technique_fidelity_tooltip": "How strictly the outlines of the canvas are kept (SDXL union ControlNet). With it you can raise the strength to get more of the technique without changing what is drawn. 0 turns it off.",
        "technique_fidelity_off": "Off",
        "technique_style_reference": "Style image",
        "technique_style_reference_tooltip": "Adds the technique's example image as a style guide: flatter and more graphic (useful for pop art), but painters look more alike. 0 keeps each painter's own technique.",
        "technique_style_reference_off": "Off",
        "technique_people": "Technique on people",
        "technique_people_tooltip": "People found in the canvas are repainted this lightly and everything else at Strength (for example 0.4). Usually not needed: Keep the faces already keeps the people. 0 repaints people like the rest.",
        "technique_people_off": "Same as the rest",
        "technique_faces": "Keep the faces",
        "technique_faces_tooltip": "Each face found in the canvas guides the repaint around it, so the people keep their faces while the technique paints everything else, bodies included. Higher keeps the faces closer to the photo; 0.6 keeps the people recognisable. 0 is off.",
        "technique_faces_off": "Off",
        "technique_people_model": "Paint the people with a painting model",
        "technique_people_model_tooltip": "The canvas is repainted a second time with Painter's Checkpoint and its people are kept over the first repaint: the people (faces too) look painted and stay recognisable, while the rest keeps the painter's look. Twice the time when the canvas has people.",
        "technique_people_model_missing": "Needs Painter's Checkpoint (PaintersCheckpoint_1.1.safetensors) in ComfyUI's checkpoints folder.",
        "apply_technique": "Apply to canvas",
        "mix_regions_tooltip": "The first technique paints only the active selection (draw it, or use Detect → Make it the selection, then add with Shift or take away with Alt using Krita's selection tools); with one technique the rest of the picture stays as it is, a second one paints outside the selection. Without a selection, the subject found in the Finish tab.",
        "error_no_region_subject": "Per region needs a subject: select it (or use Detect → Make it the selection), or find it in the Finish tab.",
        "expand_prompt": "Description",
        "expand_placeholder": "what continues outside, e.g. more beach and sky",
        "error_empty_canvas": "The canvas is empty: generate an image or open one first.",
        "error_describe_canvas": "Write what the canvas shows, press Describe, or turn on Keep the "
                                 "image (it needs the SDXL union ControlNet).",
        "error_describe_needs_model": "Describe uses the local model: turn it on first.",
        "error_describe_failed": "The local model could not describe the canvas; write the description.",
        "describe_canvas": "Describe",
        "describe_canvas_tooltip": "The local model writes what the canvas shows; read and edit it before applying.",
        "technique_summary": "Techniques",
        "technique_summary_none": "Choose painters or styles above.",
        "technique_share": "{share} % {name}: {phrase}",
        "describing_canvas": "Describing the canvas with the local model...",
        "canvas_described": "Canvas: {text}",
        "tab_detect": "Find",
        "hint_detect": "1. Detect. 2. Click items in the list: what you pick turns magenta on the "
                       "canvas (click again to drop it). 3. Choose what to do with it: Remove, "
                       "Replace, Modify, or make it the selection.",
        "detect_clear": "Clear the choice",
        "detect_request": "Look for",
        "detect_request_placeholder": "optional, e.g. clock: dial, hands; person: face",
        "detect": "Detect",
        "detect_mark_remove": "Mark for Remove",
        "detect_mark_replace": "Mark for Replace",
        "detect_mark_modify": "Mark for Modify",
        "detect_select": "Make it the selection",
        "detect_found": "{count} item(s) found: click the ones you want; they turn magenta on the canvas.",
        "detect_nothing": "Nothing found: describe what to look for and detect again.",
        "detect_marked": "{count} item(s) marked for {operation}: retouch the mark if needed, then run it.",
        "detect_selected": "{count} item(s) selected.",
        "detect_model_failed": "The local model could not list the objects: the typed or standard list was used.",
        "error_detect_none": "Click at least one item of the list first.",
        "prepare.detect": "Preparing: the local model lists the objects and their parts...",
        "tab_details": "Enhance details",
        "tab_faceswap": "Change face",
        "faceswap_reference": "Reference face",
        "faceswap_reference_placeholder": "an image with the face to put",
        "choose_image": "Choose image…",
        "faceswap_all": "Every face",
        "faceswap_chosen": "The faces picked",
        "faceswap_find": "Find faces",
        "faceswap_find_tooltip": "Lists every face in the canvas, left to right; click one to colour it on the canvas and pick it.",
        "faceswap_face": "Face {number}",
        "faceswap_found": "{count} face(s) found: click the ones to change.",
        "error_no_faces_chosen": "Pick the faces to change in the list (press Find faces first).",
        "faceswap_selected": "Only the selection",
        "faceswap_selected_tooltip": "Only the faces inside the active selection change (draw it, or use Detect → Make it the selection).",
        "faceswap_model": "Swap model",
        "faceswap_model_tooltip": "ReActor's model that draws the new face. HyperSwap is sharper "
                                  "(256 px) and keeps the expression; inswapper is the classic "
                                  "one (128 px, needs the restoration).",
        "swapper.hyperswap": "HyperSwap 256 (sharper)",
        "swapper.inswapper": "inswapper 128 (classic)",
        "faceswap_restore": "Restore the face (sharper)",
        "faceswap_restore_tooltip": "CodeFormer sharpens the new face; turn it off to keep the swap as it comes.",
        "faceswap_detail": "Detail pass on the new faces",
        "faceswap_tone": "Take the tone of the original face",
        "faceswap_tone_tooltip": "The original face is laid over the new one in Color mode (\"Original tone\" layer): the new face takes its skin tone and colours. Lower that layer's opacity to soften it.",
        "faceswap_texture": "Take the texture of the original face",
        "faceswap_texture_tooltip": "The fine grain of the original face (brushwork, pores, cracks) is laid over the new one in Overlay mode (\"Original texture\" layer). Lower that layer's opacity to soften it.",
        "faceswap_detail_tooltip": "Each new face is repainted lightly at full resolution, like Enhance details: texture and brushwork that match the image come back. Takes about a minute per face.",
        "swap_faces": "Change face",
        "error_no_face_reference": "Choose a reference image with the face to put.",
        "error_no_selection_faceswap": "Select the faces to change (or choose Every face).",
        "error_faceswap_missing": "Change face needs ReActor in ComfyUI (the ComfyUI-ReActor node and inswapper_128.onnx).",
        "hint_details": "Repaints faces, hands and feet at a higher resolution, each on its own "
                        "layer. Detect them automatically or, when the detection misses one, choose "
                        "Only what I mark, paint over it and say what it is. The original is not changed.",
        "details_auto": "Detect automatically",
        "details_marked": "Only what I mark",
        "details_kind": "The marked areas are",
        "detail_kind.face": "Face",
        "detail_kind.hand": "Hand",
        "detail_kind.foot": "Foot",
        "error_no_mask_details": "Paint the details mark (or select) over what to enhance first.",
        "colour.orange": "orange",
        "colour.purple": "purple",
        "cleanup_title": "Clean up the photo",
        "hint_cleanup": "Tick what dirties the photo and press Find: it is painted in cyan. Add "
                        "what was missed with the brush, take out what must stay with the eraser, "
                        "then Clean up fills it from its surroundings.",
        "clutter.cables": "Cables and power lines",
        "clutter.poles": "Poles",
        "clutter.lamps": "Street lamps",
        "clutter.signs": "Signs",
        "clutter.trash": "Trash",
        "clutter.cones": "Cones and barriers",
        "clutter.antennas": "Antennas and air conditioners",
        "clutter.people": "People",
        "clutter.cars": "Cars",
        "cleanup_find": "Find",
        "cleanup_find_tooltip": "SAM 3.1 looks for every ticked kind and paints what it finds into "
                                "the cyan mark, added to what is painted.",
        "cleanup": "Clean up",
        "cleanup_fill": "Fill with",
        "cleanup_fill_tooltip": "MAT did better on thin cables, LaMa on large holes such as a pole. "
                                "LaMa needs big-lama.pt in ComfyUI's models/inpaint.",
        "fill.mat": "MAT",
        "fill.lama": "LaMa",
        "cleanup_tooltip": "Fills the cyan mark (or the selection) from what surrounds it, with no "
                           "description, on a new Cleaned layer.",
        "cleanup_found": "Marked {count} pieces in cyan: retouch the mark, then Clean up.",
        "cleanup_nothing_found": "Nothing of that was found: paint the mark with the brush.",
        "error_cleanup_no_category": "Tick at least one kind of thing to look for.",
        "error_no_mask_cleanup": "Find, paint the cyan mark or select what to clean up first.",
        "colour.cyan": "cyan",
        "smooth_title": "Smooth artifacts",
        "hint_smooth": "What is left on smooth surfaces after a clean-up (bits of cable in the "
                       "sky, spots, seams). Find paints it in pink, in the selection or the whole "
                       "photo; add what it missed with the brush and erase what must stay. Smooth "
                       "fills it from around, with Krita alone (no AI). Textured areas look "
                       "smeared: use Clean up there.",
        "smooth_find": "Find artifacts",
        "smooth_find_tooltip": "Spots and lines on smooth surfaces such as the sky, inside the "
                               "selection or in the whole photo.",
        "smooth": "Smooth",
        "smooth_tooltip": "Fills the pink mark from its surroundings and puts the photo's grain "
                          "back, on a new Smoothed layer.",
        "smooth_found": "Marked {percent} % of the photo in pink: retouch the mark, then Smooth.",
        "smooth_nothing_found": "No artifacts found on smooth surfaces: paint the mark with the "
                                "brush.",
        "error_no_mask_smooth": "Find artifacts, paint the pink mark or select what to smooth "
                                "first.",
        "colour.pink": "pink",
        "cleanup_not_seen": "The local model did not see: {kinds} (not looked for).",
        "cleanup_none_seen": "The local model sees none of the ticked kinds in the photo: nothing "
                             "was looked for. Paint the mark with the brush if something is there.",
        "cleanup_check_failed": "The local model could not check the photo: every ticked kind was "
                                "looked for.",
        "prepare.cleanup_check": "Preparing: the local model checks what the photo shows...",
        "stage.fill": "Filling",
        "tab_integrate": "Integrate",
        "hint_integrate": "Mark a whole object to make it belong to the picture: its colour is "
                          "matched to its surroundings, then it is repainted with the scene's "
                          "light, contact shadows and quality. For faces and hands, use Details "
                          "afterwards.",
        "integrate": "Integrate",
        "integrate_what": "What it is",
        "integrate_what_placeholder": "Optional, e.g. a red armchair",
        "integrate_colour": "Colour match",
        "integrate_colour_tooltip": "How far the object's colour and contrast move to its "
                                    "surroundings (0 = no colour layer).",
        "integrate_strength_tooltip": "How much the object is repainted: low keeps it, high fixes "
                                      "more but may change it.",
        "error_no_mask_integrate": "Mark the object to integrate with the brush or select it first "
                                   "(no mark and no active selection).",
        "details_face": "Faces",
        "details_hand": "Hands",
        "details_foot": "Feet",
        "details_strength": "Strength",
        "details_strength_tooltip": "Low cleans up and sharpens; high redraws more (fingers, eyes) but may change the expression.",
        "enhance_details": "Enhance",
        "details_done": "Enhanced: {faces} face(s), {hands} hand(s), {feet} foot/feet.",
        "details_none_found": "No face, hand or foot big enough was found.",
        "error_details_none": "Tick faces, hands or feet first.",
        "tab_save": "Save",
        "hint_save": "Saves every layer the plugin painted (hidden alternatives too) and the final "
                     "image as PNG, named after the painters and styles. Nothing is overwritten.",
        "save_folder": "Folder",
        "save_folder_placeholder": "empty: Pictures/Krita Atelier/<date time> · <document>",
        "choose_folder": "Choose...",
        "save_final": "Include the final image (what the canvas shows)",
        "save_all": "Save everything",
        "save_image": "Image",
        "save_image_tooltip": "The images of this document: your own layers, and the ones each change was made from (the name after « · »).",
        "remove_shadow": "Its shadow too",
        "remove_shadow_tooltip": "Also remove the shadow the object casts on the ground: the mark "
                                 "grows by where it falls away from Light from.",
        "flat": "Flatten what is visible",
        "flat_tooltip": "Adds \"Flat image\" with what the screen shows (without the plugin's "
                        "marks, masks and points) as one layer; the layers that went into it are "
                        "hidden, never deleted.",
        "flat_done": "Flattened into \"{layer}\" (the layers that went into it are hidden).",
        "error_flat_nothing": "Nothing is visible to flatten.",
        "flat_all": "Flatten completely",
        "flat_all_tooltip": "The document becomes one layer with every change you see; the other "
                            "layers, the marks and the masks go. It asks first.",
        "flat_all_ask": "Leave one layer with everything the screen shows now? The other layers "
                        "(hidden ones too), the marks and the masks are deleted, and the faces "
                        "and the landscape must be analyzed again. Save first if you may want "
                        "the layers back.",
        "flat_all_done": "Flattened completely: one layer, \"Flat image\", with every change.",
        "consolidate": "Consolidate into a final image",
        "consolidate_tooltip": "Adds \"Final image · <image>\" on top with that image and its own visible changes, without the other images; the layers that went into it are hidden, never deleted.",
        "consolidated": "Consolidated into \"{layer}\" (the layers that went into it are hidden).",
        "error_no_image": "There is no image to consolidate in this document.",
        "sources_mixed": "Several images were visible ({images}): the new layers are tagged with all of them. Leave only the image you work on visible.",
        "saved_files": "{count} file(s) saved in {folder}:",
        "saved_nothing": "Nothing to save: there are no generated layers.",
        "tab_settings": "Settings",
        "hint_settings": "Generation parameters shared by every tab; they are saved and used next time.",
        "settings_checkpoint": "Checkpoint",
        "settings_checkpoint_tooltip": "The diffusion model file in ComfyUI, as listed by Krita AI Diffusion.",
        "settings_steps": "Steps",
        "settings_cfg": "CFG",
        "settings_sampler": "Sampler",
        "settings_scheduler": "Scheduler",
        "settings_auto_model": "Choose the model by style",
        "save_ask_title": "Save",
        "save_ask": "This image has recipes (how each result was made). Save only the images, or "
                    "the images and their recipes?",
        "save_images_only": "Images only",
        "save_with_recipes": "Images and recipes",
        "save_cancelled": "Nothing was saved.",
        "saved_recipes": "And {count} recipes in the recipes folder.",
        "settings_start_llm": "Start the local model with Krita",
        "settings_start_llm_tooltip": "When Krita opens and Ollama is not running, start it, so the "
                                      "prompts are translated from the first job.",
        "settings_save_recipes": "Save recipes",
        "settings_save_recipes_tooltip": "After each job, write how it was made (prompt, model, seed, "
                                         "settings) in Pictures/Krita Atelier/Recipes, one folder "
                                         "per document (never next to the photo). Off: nothing is "
                                         "written.",
        "settings_auto_model_tooltip": "Photos use a photographic model, painters and styles an artistic one and anime or manga an anime one, among the checkpoints ComfyUI lists. The model above is used when none fits.",
        "models_by_style": "Models in use - photo: {photo}; painting: {art}; anime: {anime}",
        "models_unknown": "Models in use: waiting for the server's list of checkpoints.",
        "models_off": "Every job uses {model}.",
        "result_model": "Model: {model}",
        "settings_timeout": "Timeout",
        "settings_url": "ComfyUI URL",
        "settings_url_tooltip": "Loopback (127.0.0.1) lets the plugin start the server itself; a remote URL is used as written.",
        "settings_save": "Save settings",
        "settings_saved": "Settings saved to {path}",
        "settings_save_failed": "Could not save the settings: {detail}",
        "settings_bad_url": "The ComfyUI URL must be an http:// or https:// address, e.g. http://127.0.0.1:8188",
    },
    "es": {
        "title": "Krita Atelier",
        "prompt": "Prompt",
        "prompt_placeholder": "Describa la imagen (funciona mejor en inglés)",
        "enhance": "Mejorar",
        "llm_toggle": "Usar el LLM local (Ollama)",
        "llm_tooltip": "Traduce y reescribe el prompt con el modelo local; si Ollama no está "
                       "corriendo, usa las reglas.",
        "llm_unknown": "Modelo local: comprobando...",
        "llm_ready": "Modelo local listo ({model})",
        "llm_missing": "Falta el modelo local ({model}): bajalo con ollama pull {model}",
        "llm_down": "El modelo local no está corriendo",
        "llm_starting": "Arrancando el modelo local...",
        "llm_start_failed": "El modelo local no arrancó; ejecutá scripts/ollama.sh start",
        "start_llm": "Arrancar modelo local",
        "translation_title": "Revise la traducción",
        "translation_original": "Original: {text}",
        "translation_text": "Traducción: {text}",
        "use_translation": "Usar traducción",
        "edit_translation": "Editar texto",
        "enhancing": "Mejorando con el modelo local...",
        "improve": "Mejorar texto",
        "improving": "Mejorando el texto...",
        "enhanced_with": "Mejorado con el motor {engine}.",
        "notice_llm_fallback": "El modelo local no está disponible: se usó el mejorador por reglas.",
        "positive": "Prompt positivo",
        "negative": "Prompt negativo",
        "notice_not_english": "El prompt no está en inglés: se conserva tal como fue escrito. "
                              "Los prompts funcionan mejor en inglés.",
        "style": "Estilo",
        "photo": "Fotografía",
        "painting": "Pintura",
        "catalog_title": "Pintores y estilos",
        "catalog_search": "Buscar pintor, estilo, período o técnica...",
        "by_style": "Por estilo",
        "by_painter": "Por pintor",
        "catalog_add": "Agregar seleccionado",
        "catalog_selected": "Pintores y estilos elegidos (peso)",
        "references": "Referencias",
        "add_reference": "Agregar referencia...",
        "remove_reference": "Quitar",
        "reference_weight": "Peso",
        "drop_references": "O arrastre archivos de imagen a esta pestaña",
        "model_menu": "Modelo",
        "technique_strength_klein": "Con FLUX.2 Klein: cuánto de su repintado completo se ve sobre "
                                    "el lienzo (la opacidad del grupo \"Klein techniques\", que "
                                    "puede seguir cambiando en Krita). 1 muestra todo el repintado.",
        "remove_what": "Qué quitar",
        "remove_what_placeholder": "p. ej. el zorro, el poste de luz (FLUX.2 Klein)",
        "remove_what_tooltip": "FLUX.2 Klein necesita el nombre de lo que hay que quitar; SDXL "
                               "rellena la marca con su entorno sin él",
        "error_empty_remove_klein": "Con FLUX.2 Klein, escriba qué quitar.",
        "remove_fill": "Rellenar sin nombrar",
        "remove_fill_tooltip": "Sin tener que nombrarlo: lo marcado se rellena con el fondo que lo "
                               "rodea (el relleno MAT o LaMa de Limpiar escena). Para lo que es "
                               "difícil de describir, como un brazo cortado por el borde de la foto.",
        "remove_fill_with": "Rellenar con",
        "remove_fill_with_placeholder": "opcional, p. ej. la pared beige",
        "remove_fill_with_tooltip": "Opcional: lo que debería verse en su lugar, p. ej. \"la pared "
                                    "beige\"; entonces lo pinta Klein. Vacío, se continúa el "
                                    "entorno (déjelo vacío para eso, no lo escriba).",
        "describe_marked": "Describir lo marcado",
        "describe_marked_tooltip": "El modelo de visión local nombra lo que cubre la marca; puede "
                                   "corregirlo antes de ejecutar.",
        "prepare.describe_marked": "Preparando: el modelo local nombra lo marcado...",
        "error_describe_marked_failed": "El modelo local no pudo nombrar lo marcado: escríbalo "
                                        "usted en el campo.",
        "marked_described": "Marcado: {text}",
        "model_sdxl": "SDXL",
        "model_klein": "FLUX.2 Klein",
        "model_tooltip": "SDXL: el proceso clásico con todas sus opciones. FLUX.2 Klein: edita a "
                         "partir de una instrucción en cualquier idioma, guiado por hasta 3 "
                         "referencias.",
        "model_sdxl_only": "Esta pestaña solo funciona con SDXL",
        "model_klein_missing": "FLUX.2 Klein no está instalado: faltan {files}.",
        "references_klein_note": "Con FLUX.2 Klein solo se usan las imágenes (hasta 3); el rol, el "
                                 "peso y el ambiente común son para SDXL.",
        "error_klein_missing": "Faltan en el servidor los archivos de FLUX.2 Klein (el menú de "
                               "modelo los nombra); elija SDXL.",
        "drop_face_reference": "O arrastre aquí un archivo de imagen",
        "reference_role": "Qué aporta esta foto a la imagen",
        "reference_role_general": "Todo",
        "reference_role_style": "Estilo",
        "reference_role_composition": "Composición",
        "reference_role_structure": "Estructura (profundidad)",
        "reference_role_palette": "Paleta de colores",
        "reference_region": "Solo en la selección",
        "reference_region_tooltip": "Guarda la selección actual como la zona que guía esta foto",
        "error_no_reference_region": "Primero seleccione la zona que debe guiar esta foto.",
        "mood": "Ambiente común",
        "describe_mood": "Describir el conjunto",
        "mood_placeholder": "p. ej. golden hour light, warm earthy tones",
        "mood_tooltip": "Se agrega al prompt de Crear y de Pintores y estilos cuando no está vacío",
        "describing_mood": "Describiendo lo que comparten las referencias…",
        "choose_references": "Elegir imágenes de referencia",
        "seed": "Semilla",
        "seed_placeholder": "vacío = aleatoria",
        "generate": "Generar",
        "remove_object": "Quitar objeto",
        "add_object": "Agregar objeto",
        "object_prompt": "Objeto a agregar",
        "light_from": "Luz desde",
        "left": "Izquierda",
        "light.left": "Izquierda",
        "add_scale": "Tamaño según la escena",
        "add_scale_tooltip": "La marca dice dónde va el objeto; su altura sale de las personas, "
                             "autos y puertas que hay en la foto y de su altura real (una persona "
                             "mide 1,7 m). Desmarcado: tan alto como la marca.",
        "size_from_scene": "Tamaño según la escena: {metres} m de alto son {px} px donde está "
                           "parado (la marca medía {mark} px), medido sobre {count} personas, "
                           "autos o puertas de la foto.",
        "size_no_references": "Tamaño según la escena: no se encontraron personas, autos ni "
                              "puertas para medir la foto; se usó la altura de la marca.",
        "size_unknown": "Tamaño según la escena: no se conoce la altura real de eso; se usó la "
                        "altura de la marca.",
        "light.right": "Derecha",
        "light.top": "Arriba (cenital)",
        "light.bottom": "Abajo",
        "light.behind": "Atrás (contraluz)",
        "light_from_tooltip": "De dónde viene la luz, mirando la foto de frente: Izquierda es el "
                              "lado izquierdo de la imagen. Arriba da una sombra corta bajo el "
                              "objeto, Abajo no da sombra en el piso, Atrás oscurece el objeto, le "
                              "da un contorno brillante y proyecta su sombra hacia usted.",
        "right": "Derecha",
        "top": "Arriba",
        "bottom": "Abajo",
        "expand": "Ampliar",
        "upscale_x2": "Escalar ×2",
        "upscale_x4": "Escalar ×4",
        "cancel": "Cancelar",
        "check_server": "Comprobar servidor",
        "start_server": "Arrancar servidor",
        "starting_server": "Arrancando ComfyUI...",
        "server_start_failed": "ComfyUI no arrancó; abra Krita AI Diffusion y arranque su servidor.",
        "server_unknown": "Servidor: comprobando...",
        "server_ok": "Servidor: ComfyUI disponible en {url}",
        "server_down": "Servidor: ComfyUI no disponible en {url}",
        "job_idle": "Trabajo: ninguno",
        "job_running": "Trabajo: {job} en curso...",
        "job_done": "Trabajo: {job} terminado",
        "job_failed": "Trabajo: {job} falló",
        "job_cancelled": "Trabajo: {job} cancelado",
        "result_none": "Último resultado: ninguno",
        "result_layer": "Capa creada: {layer}",
        "result_recipe": "Receta guardada: {path}",
        "warning_document_not_saved": "El documento no está guardado, por lo que no se escribió "
                                      "la receta. Guarde el documento para conservar las recetas.",
        "error_comfy": "Error de ComfyUI: {detail}",
        "error_gpu_memory": "La tarjeta de video se quedó sin memoria, incluso después de liberarla y reintentar. Cierre otros programas que la usen (por ejemplo Krita AI Diffusion o un juego) y vuelva a intentarlo.",
        "error_comfy_unreachable": "ComfyUI no está funcionando. Pulse Arrancar servidor (junto a Comprobar servidor, abajo en el panel).",
        "error_comfy_interrupted": "El trabajo se canceló en ComfyUI, probablemente por otro programa que lo usa (por ejemplo Krita AI Diffusion). Vuelva a intentarlo.",
        "error_comfy_missing_model": "ComfyUI no tiene un modelo que este trabajo necesita. Revise los modelos en Ajustes o active la elección del modelo según el estilo.",
        "error_comfy_timeout": "ComfyUI tardó más que el tiempo límite. Pruebe con una imagen más chica o aumente el tiempo límite en Ajustes.",
        "error_value": "Datos no válidos: {detail}",
        "error_other": "Error inesperado ({kind}): {detail}",
        "error_no_document": "Abra un documento primero.",
        "error_empty_prompt": "Escriba un prompt primero.",
        "error_empty_object": "Describa primero el objeto a agregar.",
        "error_no_selection_remove": "Marque con el pincel o seleccione primero el objeto a quitar "
                                     "(no hay marca ni selección activa).",
        "error_no_mask_replace": "Marque con el pincel o seleccione primero el objeto a reemplazar "
                                 "(no hay marca ni selección activa).",
        "error_no_mask_modify": "Marque con el pincel o seleccione primero la zona a modificar "
                                "(no hay marca ni selección activa).",
        "error_empty_replace": "Describa primero el objeto nuevo.",
        "error_empty_modify": "Describa primero el cambio.",
        "error_no_selection_add": "Marque dónde debe ubicarse el objeto (sus pies en la parte "
                                  "inferior de la marca) o seleccione esa zona primero.",
        "error_invalid_seed": "La semilla debe ser un número entero de 0 a 2147483647, o quedar vacía.",
        "cancelled": "Cancelado.",
        "interview": "Entrevista creativa",
        "analyze_references": "Analizar referencias",
        "analyzing": "Analizando las referencias con el modelo local...",
        "interview_analyzed": "Analizadas {count} referencia(s).",
        "apply_answers": "Aplicar respuestas",
        "interview_take_from": "De la foto {photo} usar:",
        "interview_color": "Color",
        "interview_finishing": "Acabado",
        "interview_none": "Primero analice las referencias.",
        "interview_ready": "Respuestas aplicadas: {take}",
        "error_no_references": "Agregue al menos una imagen de referencia para analizar.",
        "aspect_subjects": "Sujetos",
        "aspect_faces": "Caras / identidad",
        "aspect_pose": "Pose",
        "aspect_composition": "Composición",
        "aspect_palette": "Paleta de color",
        "aspect_lighting": "Iluminación",
        "aspect_clothing": "Vestimenta",
        "aspect_objects": "Objetos",
        "aspect_background": "Fondo",
        "aspect_style": "Estilo artístico",
        "finish": "Color y acabado",
        "subject": "Sujeto a buscar",
        "subject_placeholder": "sujeto para segmentar (por defecto: el prompt)",
        "find_subject": "Buscar sujeto",
        "find_subjects": "Buscar sujetos",
        "find_subjects_tooltip": "Lista todas las personas y objetos de la imagen con sus partes "
                                 "(el campo de arriba, si tiene texto, dice qué buscar); haga clic "
                                 "en uno o varios: juntos son el sujeto de Foco y Profundidad de "
                                 "campo.",
        "subjects_picked": "Sujeto: {names}",
        "subject_none": "Sujeto: no encontrado",
        "subject_found": "Sujeto: {name} ({count} coincidencia(s))",
        "colour": "Color",
        "colour_full": "Color completo",
        "colour_bw": "Blanco y negro",
        "colour_sepia": "Sepia",
        "colour_per_object": "Por objeto (mantener el sujeto en color)",
        "apply_colour": "Aplicar color",
        "colour_done": "Capas de color: {count}",
        "finish_tone": "Tono",
        "finish_focus": "Foco",
        "finish_depth_of_field": "Profundidad de campo",
        "finish_vignette": "Viñeta",
        "finish_grain": "Grano",
        "finish_strength_tooltip": "Qué tan fuerte es este efecto: 100 % es el efecto habitual; "
                                   "más hace más fuerte el filtro mismo (más nitidez, más "
                                   "desenfoque, sombras más claras), no solo más opaca su capa.",
        "apply_finishing": "Aplicar acabado",
        "finishing_done": "Capas de acabado: {count}",
        "finishing_depth": "La profundidad de campo siguió la profundidad de la foto "
                           "(Depth Anything 3).",
        "mix": "Mezclar técnicas",
        "mix_regions": "Por región: la primera técnica solo en la selección (una segunda, fuera de ella)",
        "show_examples": "Ver ejemplos de técnicas",
        "rendering_examples": "Renderizando ejemplos de técnicas...",
        "examples_done": "Ejemplos de técnicas listos: {count}",
        "mix_done": "Capas de técnicas: {layers}",
        "summary_style": "Estilo: {style}",
        "summary_techniques": "Técnicas: {techniques}",
        "summary_references": "Referencias: {count}",
        "summary_colour": "Color: {colour}",
        "summary_finishing": "Acabado: {finishing}",
        "estimate": "Estimación: unos {seconds} s para {images} imagen(es) a {steps} pasos.",
        "error_no_subject": "Primero busque el sujeto (Buscar sujeto).",
        "error_no_techniques": "Elija al menos una técnica para mezclar.",
        "error_empty_subject": "Escriba primero el sujeto a buscar.",
        "error_no_finishing": "Marque al menos un efecto de acabado.",
        "mark_brush": "Marcar con pincel",
        "clear_mark": "Borrar marca",
        "selection_to_mark": "Selección a marca",
        "selection_to_mark_tooltip": "Pinta la selección activa (por ejemplo, la de Detectar) en "
                                     "la marca de esta pestaña, para agregar partes con el pincel "
                                     "o quitarlas con la goma de borrar (E).",
        "selection_marked": "La selección ahora es la marca: pinte para agregar partes y use la "
                            "goma de borrar (E) sobre la marca para quitarlas.",
        "error_no_selection_to_mark": "No hay nada seleccionado: seleccione un área (o use "
                                      "Detectar → Convertir en selección) primero.",
        "mark_tooltip": "Pinta en la capa de marca propia de esta operación, con su propio color.",
        "mark_add_tooltip": "Pinte dónde va el objeto: sus pies en la parte inferior de la marca "
                            "y su altura igual a la altura pintada.",
        "mark_ready": "Pinte sobre el objeto en la capa de marca {colour} propia de esta operación.",
        "mark_ready_brush": "Pinte sobre el objeto en la capa de marca propia de esta operación: "
                            "pincel listo, {colour}, {size} px.",
        "colour.red": "roja",
        "colour.blue": "azul",
        "colour.green": "verde",
        "colour.yellow": "amarilla",
        "prepare.translate": "Preparando: el modelo local traduce y mejora el texto...",
        "prepare.describe": "Preparando: el modelo local describe el lienzo...",
        "prepare.confirm": "Esperando su confirmación: revise la traducción bajo las pestañas y confírmela.",
        "job_preparing": "Trabajo: {job} en preparación...",
        "mark_ready_place": "Pinte dónde debe ubicarse el objeto en la capa de marca {colour} "
                            "(pies en la parte inferior de la marca).",
        "mark_ready_add": "Pinte dónde debe ubicarse el objeto en la capa de marca amarilla "
                          "(pies en la parte inferior de la marca): pincel listo, {size} px.",
        "mark_cleared": "Marca eliminada.",
        "area.mark": "Usa: la marca pintada.",
        "area.mark_over_selection": "Usa: la marca pintada (tiene prioridad sobre la selección "
                                    "activa; borre la marca para usar la selección).",
        "area.selection": "Usa: la selección activa.",
        "area.none": "Todavía no hay nada marcado ni seleccionado.",
        "area.canvas": "Nada marcado ni seleccionado: cambia toda la imagen.",
        "mark_none": "No hay ninguna marca para borrar.",
        "replace": "Reemplazar",
        "replace_prompt": "Objeto nuevo",
        "modify": "Modificar",
        "modify_prompt": "Cambio a realizar",
        "modify_strength": "Intensidad",
        "stage.upload": "Subiendo",
        "stage.generate": "Generando",
        "stage.refine": "Refinando",
        "stage.upscale": "Escalando",
        "stage.segment": "Segmentando",
        "stage.cut": "Recortando",
        "stage.masks": "Creando máscaras",
        "stage.layers": "Agregando capas",
        "stage.tone": "Tono",
        "stage.focus": "Foco",
        "stage.depth_of_field": "Profundidad de campo",
        "stage.vignette": "Viñeta",
        "stage.grain": "Grano",
        "stage_steps": "{stage} {value}/{maximum}",
        "stage_line": "{stage} (paso {index} de {count})",
        "tech.oil_impasto": "Óleo empastado",
        "tech.chiaroscuro": "Claroscuro",
        "tech.sfumato": "Sfumato",
        "tech.watercolor": "Acuarela",
        "tech.pointillism": "Puntillismo",
        "tech.ukiyo_e": "Ukiyo-e",
        "tech.alla_prima": "Alla prima",
        "tech.glazing": "Veladuras",
        "tab_create": "Crear",
        "tab_references": "Referencias",
        "tab_techniques": "Pintores y estilos",
        "tab_remove": "Quitar",
        "tab_replace": "Reemplazar",
        "tab_modify": "Cambiar",
        "group_create": "Crear",
        "group_photo": "Foto",
        "group_people": "Personas",
        "group_landscape": "Paisaje",
        "tab_scene_cleanup": "Limpiar escena",
        "hint_scene_cleanup": "Cables, postes, luminarias, carteles y lo que dejó una limpieza: "
                              "se encuentran, se marcan y se rellenan con lo que los rodea.",
        "group_objects": "Objetos",
        "group_output": "Salida",
        "tab_add": "Agregar objeto",
        "tab_expand": "Ampliar lienzo",
        "tab_upscale": "Escalar",
        "tab_denoise": "Reducir ruido",
        "denoise_method": "Método",
        "denoise_method_tooltip": "Reductor wavelet de Krita: al instante, sin IA. IA: un modelo "
                                  "chico que limpia el ruido conservando más detalle (1xDeNoise, "
                                  "por ComfyUI, unos segundos).",
        "denoise.wavelet": "Krita (sin IA)",
        "denoise.ai": "IA (1xDeNoise)",
        "denoise_strength": "Fuerza",
        "denoise_strength_tooltip": "Cuánto ruido se va; demasiado lava el detalle. Al moverlo la "
                                    "foto cambia al instante.",
        "denoise": "Reducir ruido",
        "denoise_remove": "Quitar",
        "denoise_done": "Ruido reducido: {layer}. Mueva Fuerza para ajustarlo.",
        "denoise_removed": "Reducción de ruido quitada.",
        "denoise_none": "No había reducción de ruido para quitar.",
        "error_denoise_model_missing": "El modelo de IA 1xDeNoise_realplksr_otf.safetensors no está "
                                       "en la carpeta upscale_models de ComfyUI.",
        "tab_sharpen": "Enfoque",
        "sharpen_method": "Método",
        "sharpen_method_tooltip": "Paso alto: separación de frecuencias, natural y fino. Máscara de "
                                  "enfoque: el clásico. Solo bordes: contornos más nítidos, cielos "
                                  "y piel quedan suaves.",
        "sharpen.high_pass": "Paso alto (separación de frecuencias)",
        "sharpen.unsharp": "Máscara de enfoque",
        "sharpen.edges": "Solo bordes",
        "sharpen_amount": "Cantidad",
        "sharpen_amount_tooltip": "Qué tan fuerte: la opacidad de la capa de paso alto o la "
                                  "cantidad de la máscara de enfoque.",
        "sharpen_radius": "Radio",
        "sharpen_radius_tooltip": "Qué tan fino es el detalle que se enfoca: chico para texturas, "
                                  "más grande para contornos.",
        "sharpen_threshold": "Umbral",
        "sharpen_threshold_tooltip": "No enfoca las diferencias chicas (ruido, grano).",
        "sharpen": "Enfocar",
        "sharpen_remove": "Quitar",
        "sharpen_done": "Enfocado: {layer}. Mueva los controles para ajustarlo.",
        "sharpen_removed": "Enfoque quitado.",
        "sharpen_none": "No había enfoque para quitar.",
        "separate_frequencies": "Separar frecuencias (para retocar)",
        "separate_frequencies_tooltip": "Agrega Low frequency (la imagen difuminada al Radio) y "
                                        "High frequency (su textura): pinte sobre la baja para "
                                        "emparejar tonos y manchas, la textura se mantiene.",
        "separate_done": "Se agregó \"{group}\": pinte sobre Low frequency para emparejar tonos.",
        "tab_straighten": "Enderezar",
        "straighten_intro": "Nivela un horizonte torcido y vuelve paralelas las verticales que "
                            "convergen (edificios fotografiados hacia arriba). GeoCalib mide la "
                            "cámara; el resultado es una capa nueva, con las esquinas vacías "
                            "pintadas por la IA o recortadas al ampliar.",
        "straighten_level": "Nivelar el horizonte",
        "straighten_level_tooltip": "Deshace la inclinación de la cámara (roll).",
        "straighten_verticals": "Enderezar las verticales",
        "straighten_verticals_tooltip": "Deshace la cámara mirando hacia arriba o abajo (pitch): "
                                        "paredes y postes quedan paralelos.",
        "straighten": "Enderezar",
        "straighten_fill": "Rellenar las esquinas con IA (sin recortar)",
        "straighten_fill_tooltip": "Conserva toda la foto a su tamaño y deja que SDXL pinte las "
                                   "esquinas que el giro deja vacías, en una capa propia. Sin "
                                   "marcar se amplía: sin IA, pero se recortan los bordes.",
        "straighten_done_filled": "Inclinación {roll}°, mirando arriba o abajo {pitch}°: corregido, "
                                  "las esquinas vacías pintadas por la IA.",
        "straighten_done": "Inclinación {roll}°, mirando arriba o abajo {pitch}°: corregido, "
                           "ampliado {zoom} %.",
        "error_straighten_nothing": "Marque el horizonte, las verticales o ambos.",
        "error_geocalib_missing": "ComfyUI no tiene el nodo de calibración de cámara (GeoCalib): "
                                  "enlace comfyui_nodes/atelier_geocalib en ComfyUI/custom_nodes, "
                                  "instale GeoCalib ahí y reinicie ComfyUI.",
        "upscale_clean": "Limpiar artefactos JPEG antes",
        "upscale_clean_tooltip": "Quita los bloques y halos de la compresión JPEG antes de "
                                 "escalar (1xDeJPG; unos 10 s más en una foto de 2,6 MP).",
        "tab_finish": "Acabado",
        "tab_photoreal": "Volver a foto",
        "photoreal_intro": "Repinta la imagen, o la parte seleccionada, como una sola fotografía "
                           "real: lo agregado, dibujado o cambiado toma la luz, las sombras, el "
                           "color, el grano y el foco de la foto, y deja de verse pintado o "
                           "pegado. El resultado es una capa nueva \"Back to photo\".",
        "photoreal_description": "Qué muestra",
        "photoreal_description_placeholder": "Opcional, p. ej. una mujer en una playa al atardecer",
        "photoreal_strength": "Fuerza",
        "photoreal_strength_tooltip": "Baja solo empareja lo agregado; alta vuelve todo una "
                                      "fotografía pero cambia más detalles (también las caras). "
                                      "Con Klein es la opacidad de la capa del resultado.",
        "photoreal_zone": "Solo en la selección",
        "photoreal_zone_tooltip": "Solo la parte seleccionada pasa a ser foto, el resto queda "
                                  "como está. Selecciónela primero: Detectar → Convertir en "
                                  "selección, o las herramientas de selección de Krita (Mayús "
                                  "agrega, Alt quita).",
        "photoreal_passes": "Pasadas",
        "photoreal_passes_tooltip": "Cuántas veces se corre, cada pasada sobre el resultado "
                                    "anterior: un dibujo se acerca más a una foto cada vez. Cada "
                                    "pasada deja su propia capa. Con Alternar, cada pasada corre "
                                    "los dos modelos (5 son 5 pasadas de SDXL y 5 de Klein).",
        "photoreal_alternate": "Alternar SDXL y Klein",
        "photoreal_alternate_tooltip": "Cada pasada corre los dos modelos, primero el elegido arriba "
                                       "(SDXL, Klein, SDXL, Klein…): en las pruebas fue lo que más "
                                       "rápido llegó a una foto.",
        "back_to_photo": "Volver a foto",
        "tab_portrait": "Retrato",
        "tab_landscape": "Paisaje",
        "hint_landscape": "El cielo, la vegetación y el agua de la foto: su color y un cielo "
                          "nuevo. Primero analice; cada cambio es una vista previa hasta "
                          "Aplicar.",
        "landscape_analyze": "Analizar el paisaje",
        "landscape_analyze_tooltip": "Busca el cielo, la vegetación y el agua (antes el modelo "
                                     "local dice cuáles hay) y los muestra como máscaras.",
        "landscape_masks_tooltip": "Las zonas encontradas, un color cada una. Al ocultarlas se "
                                   "lee lo que pintó o borró en ellas y la vista previa las "
                                   "sigue.",
        "prepare.landscape_check": "Preparando: el modelo local revisa qué muestra la foto...",
        "landscape_none_seen": "El modelo local no ve cielo, vegetación ni agua en la foto: no se "
                               "buscó nada.",
        "landscape_found": "Encontrado: {areas}. Mueva los controles: la foto los sigue.",
        "landscape_nothing": "No se encontró nada: pinte las máscaras con Editar máscara.",
        "landscape_done": "Paisaje: {count} capas de retoque (una vista previa: la foto no "
                          "cambia hasta Aplicar).",
        "landscape_apply": "Aplicar a la foto",
        "landscape_apply_tooltip": "Vuelca todos los cambios en una capa Retouched landscape y "
                                   "quita las máscaras y la vista previa.",
        "landscape_applied": "Paisaje retocado: una capa Retouched landscape.",
        "landscape_nothing_to_apply": "Paisaje: todavía no hay nada para aplicar.",
        "landscape_discarded": "El paisaje quedó como estaba.",
        "area.sky": "Cielo",
        "area.vegetation": "Vegetación",
        "area.water": "Agua",
        "scene_control.hue": "Matiz",
        "scene_control.saturation": "Saturación",
        "scene_control.brightness": "Brillo",
        "scene_control.contrast": "Contraste",
        "new_sky": "Cielo nuevo",
        "sky_look.clear": "Despejado",
        "sky_look.clear_light": "Despejado pálido",
        "sky_look.clouds": "Cúmulos",
        "sky_look.scattered": "Nubes dispersas",
        "sky_look.cirrus": "Cirros",
        "sky_look.towering": "Nubes de tormenta altas",
        "sky_look.morning": "Mañana",
        "sky_look.midday": "Mediodía",
        "sky_look.afternoon": "Tarde",
        "sky_look.fair_weather": "Buen tiempo",
        "sky_look.mackerel": "Cielo aborregado",
        "sky_look.broken_clouds": "Nubes dispersas grandes",
        "sky_look.lenticular": "Nubes lenticulares",
        "sky_look.sun": "Sol radiante",
        "sky_look.hazy_summer": "Verano brumoso",
        "sky_look.tropical_day": "Tropical",
        "sky_look.mountain": "Azul de montaña",
        "sky_look.bright_overcast": "Nublado luminoso",
        "sky_look.overcast": "Nublado",
        "sky_look.golden_hour": "Hora dorada",
        "sky_look.sunrise": "Amanecer",
        "sky_look.pastel": "Pastel",
        "sky_look.sunset": "Atardecer",
        "sky_look.fiery": "Atardecer encendido",
        "sky_look.purple_sunset": "Atardecer violeta",
        "sky_look.sunset_clear": "Atardecer despejado",
        "sky_look.blue_hour": "Hora azul",
        "sky_look.dusk": "Anochecer",
        "sky_look.moon": "Luna llena",
        "sky_look.stars": "Noche estrellada",
        "sky_look.milky_way": "Vía Láctea",
        "sky_look.storm": "Tormenta",
        "sky_look.lightning": "Relámpago",
        "sky_look.rain": "Lluvia",
        "sky_look.fog": "Niebla",
        "sky_look.snow": "Nieve",
        "sky_look.rainbow": "Arcoíris",
        "sky_look.aurora": "Aurora boreal",
        "sky_look.dramatic": "Rayos de sol",
        "water_look.calm_turquoise": "Calmo turquesa",
        "water_look.calm_deep": "Calmo azul profundo",
        "water_look.glassy": "Espejo",
        "water_look.tropical": "Tropical",
        "water_look.waves": "Oleaje",
        "water_look.surf": "Rompiente",
        "water_look.teal_waves": "Olas verdiazules",
        "water_look.whitecaps": "Picado con espuma",
        "water_look.stormy": "Tormentoso con espuma",
        "water_look.dark_storm": "Mar de tormenta oscuro",
        "new_water": "Agua nueva",
        "own_photo": "Su propia foto…",
        "error_own_photo": "Ese archivo no se pudo leer como imagen.",
        "sky_replace": "Usar este cielo",
        "sky_replace_tooltip": "FLUX.2 Klein pinta el cielo elegido (unos 25 s, una vez por "
                               "cielo), o se usa su propia foto tal cual; solo la máscara del "
                               "cielo lo toma.",
        "water_replace": "Usar esta agua",
        "water_replace_tooltip": "FLUX.2 Klein pinta el agua elegida (unos 25 s, una vez por "
                                 "aspecto), o se usa su propia foto; solo la máscara del agua la "
                                 "toma.",
        "sky_strength_tooltip": "Cuánto se ve del cielo nuevo.",
        "water_strength_tooltip": "Cuánto se ve del agua nueva.",
        "sky_job": "Pintando el cielo nuevo con FLUX.2 Klein",
        "water_job": "Pintando el agua nueva con FLUX.2 Klein",
        "error_no_water": "No hay máscara de agua: analice, o pinte la máscara del agua con "
                          "Editar máscara.",
        "sky_match": "Ajustar la luz",
        "sky_match_tooltip": "El resto de la foto toma la luz del cielo nuevo (más cálida al "
                             "atardecer, más fría al anochecer).",
        "error_no_sky": "No hay máscara de cielo: analice, o pinte la máscara del cielo con "
                        "Editar máscara.",
        "hint_portrait": "Retoque un rostro parte por parte, en vivo: ojos, cejas, nariz, labios y "
                         "piel. Primero analice los rostros: solo los suficientemente grandes se "
                         "pueden retocar así (para los chicos, use Detalles).",
        "portrait_analyze": "Analizar rostros",
        "portrait_analyze_tooltip": "Busca los rostros de la foto y dice cuáles son "
                                    "suficientemente grandes para retocarlos parte por parte.",
        "portrait_parts": "Buscando las partes del rostro",
        "portrait_face": "Rostro {number} · {width}×{height} px",
        "portrait_too_small": "Rostro {number} · {width}×{height} px — muy chico (necesita {min} "
                              "px)",
        "portrait_found": "Rostros: {count}, {eligible} suficientemente grandes. Elija uno para "
                          "buscar sus partes.",
        "portrait_none": "No se encontraron rostros en la foto.",
        "portrait_none_eligible": "Ningún rostro es suficientemente grande para retocarlo parte "
                                  "por parte (necesita {min} px). Use Detalles para repintar "
                                  "rostros chicos.",
        "portrait_parts_found": "Rostro {number}: {parts}. Mueva los controles: el rostro los "
                                "sigue.",
        "portrait_parts_none": "Rostro {number}: no se encontró ninguna parte; no se puede "
                               "retocar aquí.",
        "portrait_done": "Rostro {number}: {count} capas de retoque (una vista previa: la foto "
                         "no cambia hasta Aplicar al rostro).",
        "portrait_parts_missing": "No encontrado: {parts}. Si las quiere, pinte su máscara con "
                                  "Agregar.",
        "portrait_masks_show": "Mostrar máscaras",
        "portrait_masks_hide": "Ocultar máscaras · ver el resultado",
        "portrait_masks_tooltip": "Las partes encontradas, un color cada una. Al ocultarlas se "
                                  "lee lo que pintó o borró en ellas y la vista previa las sigue.",
        "portrait_masks_shown": "Las máscaras muestran qué cambia cada control. Píntelas o "
                                "bórrelas con Editar máscara y luego ocúltelas para ver el "
                                "resultado.",
        "portrait_compare": "Mantener para comparar",
        "portrait_compare_tooltip": "Mientras lo mantiene apretado, la foto sin el retoque.",
        "portrait_edit_mask": "Agregar",
        "portrait_edit_mask_tooltip": "El pincel en el color de la máscara: lo que pinte se "
                                      "agrega a la máscara. Oculte las máscaras para ver el "
                                      "resultado.",
        "portrait_editing": "Agregando a la máscara de {part}: pinte en {colour} sobre lo que "
                            "debe cambiar. Borrar quita partes, Suavizar borde difumina el "
                            "contorno. Oculte las máscaras para ver el resultado.",
        "masks_title": "Máscaras",
        "pieces_title": "Encontrado en esta máscara",
        "pieces_tooltip": "Lo que encontró la búsqueda, pieza por pieza: destilde una para "
                          "quitarla de la máscara, tíldela para devolverla. Lo que pintó o borró "
                          "se mantiene.",
        "pieces_pick": "Tocar para quitar",
        "pieces_pick_tooltip": "La goma sobre esta máscara: toque cada pieza que no quiera; al "
                               "ocultar las máscaras, cada pieza tocada se quita entera.",
        "pieces_picking": "Tocar para quitar en la máscara de {part}: toque con la goma cada "
                          "pieza que no quiera y luego oculte las máscaras.",
        "pieces_removed": "Quitado entero: {pieces}.",
        "add_integrate": "Integrarlo →",
        "add_integrate_tooltip": "El paso siguiente: el objeto recién agregado pasa a ser la marca "
                                 "de Integrar, con su nombre y su luz.",
        "integrate_step_ready": "El objeto agregado quedó marcado en violeta: ajústelo y luego "
                                "Integrar.",
        "integrate_layer": "Marcar la capa activa",
        "integrate_layer_tooltip": "Para un objeto pegado: lo pintado en la capa activa (o lo que "
                                   "muestra su máscara de transparencia) pasa a ser la marca.",
        "integrate_layer_ready": "Marcado en violeta: lo que contiene la capa {layer}. Luego "
                                 "Integrar.",
        "error_integrate_no_layer": "Elija primero la capa con el objeto (una capa de pintura) en "
                                    "el panel de Capas de Krita.",
        "error_integrate_layer_empty": "Esa capa no tiene nada pintado para integrar.",
        "error_integrate_no_added": "La capa del objeto agregado ya no está: marque el objeto o "
                                    "use Marcar la capa activa.",
        "points_title": "Puntos",
        "points_tooltip": "Pinte puntos sobre la foto: uno verde sobre lo que entra en esta "
                          "máscara, uno rojo sobre lo que queda fuera; Buscar desde puntos agrega "
                          "lo que tocan.",
        "points_add": "+ Punto",
        "points_add_tooltip": "El pincel en verde sobre una capa de puntos: un punto sobre lo que "
                              "entra.",
        "points_subtract": "− Punto",
        "points_subtract_tooltip": "El pincel en rojo sobre una capa de puntos: un punto sobre lo "
                                   "que queda fuera.",
        "points_find": "Buscar desde puntos",
        "points_find_tooltip": "SAM mira lo que tocan los puntos y lo agrega a esta máscara como "
                               "una pieza más.",
        "points_placing_add": "Pinte un punto verde sobre cada cosa que entra en la máscara de "
                              "{part}, luego Buscar desde puntos.",
        "points_placing_subtract": "Pinte un punto rojo sobre lo que queda fuera de la máscara de "
                                   "{part}, luego Buscar desde puntos.",
        "points_none": "Pinte al menos un punto verde (+ Punto) sobre lo que entra.",
        "points_nothing": "SAM no encontró nada en esos puntos: muévalos y pruebe otra vez.",
        "points_outside": "Lo que tocan los puntos está fuera del área de la máscara de {part}.",
        "points_added": "Agregado a la máscara de {part}: lo que tocan los puntos.",
        "concept.picked": "elegido con puntos",
        "clutter.picked": "Elegido con puntos",
        "clutter.lines": "Cables encontrados como líneas",
        "integrate_shadow": "Sombra de contacto",
        "integrate_shadow_tooltip": "Agrega una capa \"Contact shadow\": la sombra del objeto en "
                                    "el piso, opuesta a Luz desde, y un contacto oscuro bajo su "
                                    "base. Baje la opacidad de la capa para suavizarla.",
        "pieces_picking_mark": "Tocar para quitar en la marca de {part}: toque con la goma cada "
                               "pieza que no quiera; sale entera al ejecutarla.",
        "piece_out": "{piece} quedó fuera de la máscara de {part}.",
        "piece_in": "{piece} volvió a la máscara de {part}.",
        "concept.sky": "cielo",
        "concept.tree": "árbol",
        "concept.forest": "bosque",
        "concept.grass": "pasto",
        "concept.water": "agua",
        "concept.sea": "mar",
        "refine_title": "Refinar borde",
        "refine_tooltip": "Difumine, endurezca o mueva el borde de toda la máscara. Los "
                          "deslizadores parten siempre de la máscara como estaba; Mantener fija "
                          "el resultado.",
        "refine_mask": "Máscara",
        "refine_feather": "Difuminado",
        "refine_feather_tooltip": "Un borde más suave en todo el contorno: el cambio se "
                                  "desvanece.",
        "refine_hardness": "Dureza",
        "refine_hardness_tooltip": "Un borde más duro: la parte suave del contorno entra o sale.",
        "refine_shift": "Desplazar borde",
        "refine_shift_tooltip": "Agrandar (derecha) o achicar (izquierda) la máscara.",
        "refine_keep": "Mantener este borde",
        "refine_keep_tooltip": "Fija la máscara refinada; los deslizadores vuelven a partir de "
                               "ella.",
        "refine_done": "Máscara de {part} refinada. Oculte las máscaras para ver el resultado.",
        "refine_follow": "Seguir la foto",
        "refine_follow_tooltip": "BiRefNet (en ComfyUI) traza el borde del objeto en la foto, "
                                 "pelo incluido, y el borde de la máscara lo toma. Sirve para la "
                                 "máscara de un objeto o de lo que lo rodea.",
        "refine_followed": "La máscara de {part} sigue el borde de la foto. Oculte las máscaras "
                           "para ver el resultado.",
        "mask_line": "Línea",
        "mask_line_tooltip": "Líneas rectas en esta máscara (un cable, un alambre, un borde): "
                             "clic donde empieza, clic en cada quiebre, doble clic donde termina. "
                             "Del ancho del pincel.",
        "mask_lining": "Líneas en la máscara de {part}: clic en el inicio, en cada quiebre y "
                       "doble clic en el final. Oculte las máscaras para ver el resultado.",
        "mask_polygon": "Polígono",
        "mask_polygon_tooltip": "Un contorno exacto en esta máscara: clic en cada esquina y doble "
                                "clic para cerrar; el polígono se pinta en la máscara. Dibuje "
                                "todos los que necesite.",
        "mask_polygoning": "Polígonos en la máscara de {part}: clic en cada esquina y doble clic "
                           "para cerrar; cada uno se pinta en la máscara.",
        "mask_polygon_minus": "Polígono −",
        "mask_polygon_minus_tooltip": "Quita un contorno exacto de esta máscara: clic en cada "
                                      "esquina y doble clic para cerrar; el polígono se quita. "
                                      "Dibuje todos los que necesite.",
        "mask_polygon_erasing": "Quitando polígonos de la máscara de {part}: clic en cada "
                                "esquina y doble clic para cerrar.",
        "mask_soften": "Suavizar borde",
        "mask_soften_tooltip": "Un pincel que difumina esta máscara: páselo por el borde y la "
                               "máscara se desvanece ahí en vez de cortar en seco.",
        "mask_softening": "Suavizando la máscara de {part}: pase el pincel por su borde. Oculte "
                          "las máscaras para ver el resultado.",
        "mask_erase": "Borrar",
        "mask_erase_tooltip": "La goma sobre esta máscara: lo que pinte encima se quita de ella.",
        "mask_erasing": "Borrando de la máscara de {part}: pinte sobre lo que no debe cambiar. "
                        "Agregar vuelve a pintar. Oculte las máscaras para ver el "
                        "resultado.",
        "portrait_apply": "Aplicar al rostro",
        "portrait_apply_tooltip": "Vuelca todos los cambios en una capa Retouched face y quita "
                                  "las máscaras y la vista previa.",
        "portrait_applied": "Rostro {number} retocado: una capa Retouched face.",
        "portrait_nothing_to_apply": "Rostro {number}: todavía no hay nada para aplicar.",
        "portrait_discard": "Descartar",
        "portrait_discard_tooltip": "Quita la vista previa y las máscaras: la foto como estaba.",
        "portrait_discarded": "El rostro {number} quedó como estaba.",
        "lip_colour": "Color",
        "lip.nude": "Nude",
        "lip.pink": "Rosa",
        "lip.coral": "Coral",
        "lip.red": "Rojo",
        "lip.berry": "Frambuesa",
        "lip.brown": "Marrón",
        "lip_strength_tooltip": "Cuánto del color se ve sobre los labios.",
        "eye_colour": "Color",
        "eye.brown": "Marrón",
        "eye.hazel": "Avellana",
        "eye.green": "Verde",
        "eye.blue": "Azul",
        "eye.grey": "Gris",
        "eye.amber": "Ámbar",
        "eye_strength_tooltip": "Cuánto del color se ve sobre el iris (el blanco del ojo conserva "
                                "el suyo).",
        "part.teeth": "Dientes",
        "face_control.whiteness": "Blancura",
        "part.heal": "Manchas y lunares",
        "part.under_eyes": "Ojeras",
        "face_control.reduce": "Reducir",
        "portrait_final_touch": "Toque final",
        "portrait_final_touch_tooltip": "Ojos un poco más brillantes y enfocados, labios y cejas "
                                        "enfocados. Los deslizadores muestran los valores: "
                                        "ajústelos.",
        "portrait_final_touch_done": "Toque final en: {parts}. Ajuste los deslizadores si lo desea.",
        "portrait_final_touch_none": "No se encontraron ojos, labios ni cejas: pinte sus máscaras "
                                     "primero.",
        "portrait_heal_paint": "Pintar manchas",
        "portrait_heal_tooltip": "Pinte sobre lunares, manchas e imperfecciones con el pincel; "
                                 "la goma (E) quita un trazo.",
        "portrait_heal_hint": "Pinte sobre cada mancha y luego oculte las máscaras: las manchas "
                              "se rellenan con la piel que las rodea.",
        "colour.white": "blanca",
        "part.eyes": "Ojos",
        "part.eyebrows": "Cejas",
        "part.nose": "Nariz",
        "part.lips": "Labios",
        "part.skin": "Piel",
        "face_control.brightness": "Brillo",
        "face_control.sharpness": "Nitidez",
        "face_control.saturation": "Saturación",
        "face_control.darkness": "Oscuridad",
        "face_control.colour": "Color",
        "face_control.warmth": "Calidez",
        "face_control.smoothing": "Suavizado",
        "tone": "Tono",
        "tone_none": "Ninguno",
        "tone_swatch": "Tono de piel Monk {number} de 10 (1 el más claro, 10 el más oscuro)",
        "tone_tooltip": "Tono de piel de la escala Monk: cambia el color del rostro, el cuello y "
                        "el pecho y se conserva su textura. Los pasos chicos se ven naturales; "
                        "un salto de muchos tonos se ve pintado (baje la intensidad).",
        "undertone": "Subtono",
        "undertone.warm": "Cálido",
        "undertone.neutral": "Neutro",
        "undertone.cool": "Frío",
        "tone_strength": "Intensidad",
        "tone_strength_tooltip": "Cuánto del tono se ve sobre la piel.",
        "tone_realistic": "Realista (FLUX.2 Klein, unos 25 s por tono)",
        "tone_realistic_tooltip": "FLUX.2 Klein pinta el tono con el sombreado de una piel real; "
                                  "solo se toman sus colores, así que el rostro, sus rasgos y su "
                                  "textura siguen siendo los de la foto. Cada tono se pinta una "
                                  "vez; luego la intensidad es en vivo.",
        "tone_realistic_job": "Pintando el tono de piel con FLUX.2 Klein",
        "tab_develop": "Revelar",
        "hint_develop": "Primer tratamiento de una foto: luz, contraste y color como capas de "
                        "filtro de Krita en el grupo \"Atelier develop\", editables y a la "
                        "profundidad de la foto. Sin IA.",
        "develop_auto": "Automático",
        "develop_auto_tooltip": "Lee la luz de la imagen, ajusta cada control y los aplica. "
                                "Después mueva los controles: la foto los sigue.",
        "develop_brightness": "Brillo",
        "develop_brightness_tooltip": "Tonos medios más claros u oscuros (gamma de Niveles).",
        "develop_contrast": "Contraste",
        "develop_contrast_tooltip": "Negros más profundos y blancos más claros, o más suave "
                                    "por debajo de cero.",
        "develop_shadows": "Sombras",
        "develop_shadows_tooltip": "Aclara solo las zonas oscuras (mucha sombra), no el resto.",
        "develop_highlights": "Luces",
        "develop_highlights_tooltip": "Baja solo las zonas claras (sol, luz artificial).",
        "develop_local_contrast": "Contraste local",
        "develop_local_contrast_tooltip": "Detalle y profundidad en cada zona: el aspecto HDR.",
        "develop_detail": "Detalle",
        "develop_detail_tooltip": "Resalta las texturas finas (contraste local a pequeña escala): "
                                  "el HDR más marcado.",
        "develop_hdr": "Estilo HDR",
        "develop_hdr_tooltip": "Un punto de partida: Automático para esta foto con un estilo HDR "
                               "encima (sombras abiertas, luces contenidas, contraste local, "
                               "detalle y color). Desde ahí se puede mover cada control.",
        "develop_hdr_choose": "Elegir un estilo...",
        "develop_hdr_done": "HDR {look}: ajuste los controles desde aquí.",
        "hdr.natural": "Natural",
        "hdr.soft": "Suave",
        "hdr.vivid": "Vívido",
        "hdr.dramatic": "Dramático",
        "hdr.detail": "Detalle marcado",
        "develop_vibrance": "Viveza",
        "develop_vibrance_tooltip": "Más o menos saturación del color.",
        "develop_zone": "Solo en la selección",
        "develop_zone_tooltip": "Revela solo la parte seleccionada de la foto. Selecciónela "
                                "primero: Detectar → elija el objeto → Convertir en selección, o "
                                "dibújela; las herramientas de selección de Krita agregan "
                                "(Mayús) o quitan (Alt) partes.",
        "develop_zone_update": "Volver a tomar la selección",
        "develop_zone_update_tooltip": "Redibuja ahora con la selección actual (mover un "
                                       "deslizador también sigue una selección nueva o editada).",
        "develop_zone_done": "Revelado limitado a la selección.",
        "error_no_selection_zone": "Primero seleccione una parte de la foto (Detectar → "
                                   "Convertir en selección, o las herramientas de selección de "
                                   "Krita).",
        "develop_reset": "Restablecer",
        "develop_reset_tooltip": "Todos los controles a cero y las capas de revelado quitadas. "
                                 "Úselo después de retocar la foto: el próximo cambio vuelve a "
                                 "leer sus zonas oscuras y claras.",
        "develop_done": "Capas de revelado: {count}",
        "develop_removed": "Revelado quitado: la foto quedó como estaba.",
        "hint_create": "Describa la imagen, mejore el prompt si quiere editarlo y genérela como "
                       "una capa nueva.",
        "hint_references": "Las fotos de referencia guían la generación y las técnicas. "
                           "Analícelas para responder la entrevista creativa.",
        "hint_techniques": "Elija pintores y estilos y aplíquelos a lo que muestra el lienzo. "
                           "Cada técnica queda en su propia capa, mezclada según su peso.",
        "hint_remove": "Pinte sobre el objeto con el pincel (o selecciónelo) y quítelo.",
        "hint_replace": "Pinte sobre el objeto, describa qué va en su lugar y reemplácelo.",
        "hint_modify": "Pinte sobre la zona, describa el cambio y elija su intensidad.",
        "hint_add": "Describa el objeto y pinte dónde va: la marca da su posición y su altura.",
        "hint_expand": "Elija cuántos píxeles agregar en cada lado. La descripción es opcional.",
        "hint_upscale": "Agranda todo el documento con el escalador de IA.",
        "hint_finish": "Busque el sujeto y aplique color y efectos de acabado como capas.",
        "create_photo": "Fotorrealismo",
        "create_photo_tooltip": "Una fotografía: el modelo fotográfico y términos de foto.",
        "create_painting": "Dibujo o cuadro",
        "create_painting_tooltip": "Un dibujo o una pintura: el modelo artístico y términos de pintura.",
        "use_techniques": "Usar los pintores y estilos elegidos",
        "use_techniques_tooltip": "Genera con los pintores y estilos elegidos en su pestaña.",
        "technique_description": "Descripción (opcional)",
        "technique_description_placeholder": "qué muestra el lienzo, p. ej. una mujer en un café",
        "technique_strength": "Intensidad",
        "technique_strength_tooltip": "Cuánto repinta la técnica el lienzo. Con \"Conservar la "
                                      "imagen\" activado, una intensidad alta cambia la pintura, "
                                      "no el dibujo.",
        "technique_fidelity": "Conservar la imagen",
        "technique_fidelity_tooltip": "Qué tan fielmente se conservan los contornos del lienzo (ControlNet unión SDXL). Así puede subir la intensidad para que la técnica se note más sin cambiar lo que está dibujado. 0 lo desactiva.",
        "technique_fidelity_off": "Desactivado",
        "technique_style_reference": "Imagen de estilo",
        "technique_style_reference_tooltip": "Agrega la imagen de ejemplo de la técnica como guía de estilo: más plano y gráfico (útil para pop art), pero los pintores se parecen más entre sí. 0 conserva la técnica propia de cada pintor.",
        "technique_style_reference_off": "Desactivada",
        "technique_people": "Técnica en las personas",
        "technique_people_tooltip": "Las personas que haya en el lienzo se repintan con esta intensidad suave y todo lo demás con la Intensidad (por ejemplo 0,4). Normalmente no hace falta: Conservar las caras ya conserva a las personas. Con 0 las personas se repintan igual que el resto.",
        "technique_people_off": "Igual que el resto",
        "technique_faces": "Conservar las caras",
        "technique_faces_tooltip": "Cada cara que haya en el lienzo guía el repintado a su alrededor, así las personas conservan su cara mientras la técnica pinta todo lo demás, cuerpos incluidos. Más alto acerca las caras a la foto; 0,6 mantiene a las personas reconocibles. 0 la desactiva.",
        "technique_faces_off": "Desactivado",
        "technique_people_model": "Pintar a las personas con un modelo de pintura",
        "technique_people_model_tooltip": "El lienzo se repinta una segunda vez con Painter's Checkpoint y se toman de ahí las personas: quedan pintadas (caras incluidas) y reconocibles, mientras el resto conserva el estilo del pintor. Tarda el doble cuando hay personas.",
        "technique_people_model_missing": "Requiere Painter's Checkpoint (PaintersCheckpoint_1.1.safetensors) en la carpeta de checkpoints de ComfyUI.",
        "apply_technique": "Aplicar al lienzo",
        "mix_regions_tooltip": "La primera técnica pinta solo la selección activa (dibújela, o use Detectar → Convertir en selección, y luego agregue con Mayús o quite con Alt con las herramientas de selección de Krita); con una sola técnica el resto de la imagen queda como está, una segunda pinta fuera de la selección. Sin selección, el sujeto encontrado en la pestaña Acabado.",
        "error_no_region_subject": "Por región necesita un sujeto: selecciónelo (o use Detectar → Convertir en selección), o búsquelo en la pestaña Acabado.",
        "expand_prompt": "Descripción",
        "expand_placeholder": "qué continúa afuera, p. ej. más playa y cielo",
        "error_empty_canvas": "El lienzo está vacío: genere una imagen o abra una primero.",
        "error_describe_canvas": "Escriba qué muestra el lienzo, pulse Describir o active Conservar "
                                 "la imagen (necesita el ControlNet unión SDXL).",
        "error_describe_needs_model": "Describir usa el modelo local: actívelo primero.",
        "error_describe_failed": "El modelo local no pudo describir el lienzo; escriba la descripción.",
        "describe_canvas": "Describir",
        "describe_canvas_tooltip": "El modelo local escribe qué muestra el lienzo; léalo y corríjalo antes de aplicar.",
        "technique_summary": "Técnicas",
        "technique_summary_none": "Elija pintores o estilos arriba.",
        "technique_share": "{share} % {name}: {phrase}",
        "describing_canvas": "Describiendo el lienzo con el modelo local...",
        "canvas_described": "Lienzo: {text}",
        "tab_detect": "Buscar",
        "hint_detect": "1. Detecte. 2. Haga clic en los elementos de la lista: lo elegido se pinta de "
                       "magenta en el lienzo (otro clic lo quita). 3. Elija qué hacer: Quitar, "
                       "Reemplazar, Modificar o convertirlo en selección.",
        "detect_clear": "Limpiar la elección",
        "detect_request": "Buscar",
        "detect_request_placeholder": "opcional, p. ej. reloj: esfera, agujas; persona: cara",
        "detect": "Detectar",
        "detect_mark_remove": "Marcar para Quitar",
        "detect_mark_replace": "Marcar para Reemplazar",
        "detect_mark_modify": "Marcar para Modificar",
        "detect_select": "Convertir en selección",
        "detect_found": "{count} elemento(s) encontrado(s): haga clic en los que quiera; se pintan de magenta en el lienzo.",
        "detect_nothing": "No se encontró nada: describa qué buscar y vuelva a detectar.",
        "detect_marked": "{count} elemento(s) marcado(s) para {operation}: retoque la marca si hace falta y ejecútela.",
        "detect_selected": "{count} elemento(s) seleccionado(s).",
        "detect_model_failed": "El modelo local no pudo listar los objetos: se usó la lista escrita o la estándar.",
        "error_detect_none": "Haga clic primero en al menos un elemento de la lista.",
        "prepare.detect": "Preparando: el modelo local lista los objetos y sus partes...",
        "tab_details": "Mejorar detalles",
        "tab_faceswap": "Cambiar cara",
        "faceswap_reference": "Cara de referencia",
        "faceswap_reference_placeholder": "una imagen con la cara a poner",
        "choose_image": "Elegir imagen…",
        "faceswap_all": "Todas las caras",
        "faceswap_chosen": "Las caras elegidas",
        "faceswap_find": "Buscar caras",
        "faceswap_find_tooltip": "Lista todas las caras del lienzo, de izquierda a derecha; haga clic en una para colorearla en el lienzo y elegirla.",
        "faceswap_face": "Cara {number}",
        "faceswap_found": "Se encontraron {count} cara(s): haga clic en las que quiere cambiar.",
        "error_no_faces_chosen": "Elija en la lista las caras a cambiar (primero pulse Buscar caras).",
        "faceswap_selected": "Solo la selección",
        "faceswap_selected_tooltip": "Solo cambian las caras dentro de la selección activa (dibújela, o use Detectar → Convertir en selección).",
        "faceswap_model": "Modelo de intercambio",
        "faceswap_model_tooltip": "El modelo de ReActor que dibuja la cara nueva. HyperSwap es "
                                  "más nítido (256 px) y conserva la expresión; inswapper es el "
                                  "clásico (128 px, necesita la restauración).",
        "swapper.hyperswap": "HyperSwap 256 (más nítido)",
        "swapper.inswapper": "inswapper 128 (clásico)",
        "faceswap_restore": "Restaurar la cara (más nítida)",
        "faceswap_restore_tooltip": "CodeFormer da nitidez a la cara nueva; desactívelo para dejar el cambio tal como sale.",
        "faceswap_detail": "Repasar las caras nuevas con detalle",
        "faceswap_tone": "Tomar el tono de la cara original",
        "faceswap_tone_tooltip": "La cara original se superpone a la nueva en modo Color (capa \"Original tone\"): la cara nueva toma su tono de piel y sus colores. Baje la opacidad de esa capa para suavizarlo.",
        "faceswap_texture": "Tomar la textura de la cara original",
        "faceswap_texture_tooltip": "El grano fino de la cara original (pincelada, poros, grietas) se superpone a la nueva en modo Superponer (capa \"Original texture\"). Baje la opacidad de esa capa para suavizarla.",
        "faceswap_detail_tooltip": "Cada cara nueva se repinta suavemente a resolución completa, como en Mejorar detalles: vuelven la textura y la pincelada acordes a la imagen. Tarda alrededor de un minuto por cara.",
        "swap_faces": "Cambiar cara",
        "error_no_face_reference": "Elija una imagen de referencia con la cara a poner.",
        "error_no_selection_faceswap": "Seleccione las caras a cambiar (o elija Todas las caras).",
        "error_faceswap_missing": "Cambiar cara necesita ReActor en ComfyUI (el nodo ComfyUI-ReActor e inswapper_128.onnx).",
        "hint_details": "Repinta caras, manos y pies a mayor resolución, cada uno en su propia capa. "
                        "Detéctelos automáticamente o, si la detección falla, elija Solo lo que marque, "
                        "pinte encima y diga qué es. El original no se modifica.",
        "details_auto": "Detectar automáticamente",
        "details_marked": "Solo lo que marque",
        "details_kind": "Lo marcado es",
        "detail_kind.face": "Cara",
        "detail_kind.hand": "Mano",
        "detail_kind.foot": "Pie",
        "error_no_mask_details": "Primero pinte la marca de detalles (o seleccione) sobre lo que quiere mejorar.",
        "colour.orange": "naranja",
        "colour.purple": "violeta",
        "cleanup_title": "Limpiar la foto",
        "hint_cleanup": "Marque lo que ensucia la foto y pulse Buscar: se pinta en cian. Agregue "
                        "lo que falte con el pincel, quite con la goma lo que deba quedar y luego "
                        "Limpiar lo rellena con lo que lo rodea.",
        "clutter.cables": "Cables y tendido eléctrico",
        "clutter.poles": "Postes",
        "clutter.lamps": "Luminarias",
        "clutter.signs": "Carteles",
        "clutter.trash": "Basura",
        "clutter.cones": "Conos y vallas",
        "clutter.antennas": "Antenas y aires acondicionados",
        "clutter.people": "Personas",
        "clutter.cars": "Autos",
        "cleanup_find": "Buscar",
        "cleanup_find_tooltip": "SAM 3.1 busca cada tipo marcado y pinta lo que encuentra en la "
                                "marca cian, sumado a lo ya pintado.",
        "cleanup": "Limpiar",
        "cleanup_fill": "Rellenar con",
        "cleanup_fill_tooltip": "MAT rindió mejor con cables finos y LaMa con huecos grandes, como "
                                "un poste. LaMa necesita big-lama.pt en models/inpaint de ComfyUI.",
        "fill.mat": "MAT",
        "fill.lama": "LaMa",
        "cleanup_tooltip": "Rellena la marca cian (o la selección) con lo que la rodea, sin "
                           "descripción, en una capa nueva Cleaned.",
        "cleanup_found": "Se marcaron {count} elementos en cian: retoque la marca y luego Limpiar.",
        "cleanup_nothing_found": "No se encontró nada de eso: pinte la marca con el pincel.",
        "error_cleanup_no_category": "Marque al menos un tipo de cosa para buscar.",
        "error_no_mask_cleanup": "Primero Buscar, pinte la marca cian o seleccione lo que hay que "
                                 "limpiar.",
        "colour.cyan": "cian",
        "smooth_title": "Suavizar artefactos",
        "hint_smooth": "Lo que queda en superficies lisas después de una limpieza (restos de "
                       "cables en el cielo, manchas, costuras). Buscar lo pinta en rosa, en la "
                       "selección o en toda la foto; agregue con el pincel lo que falte y borre lo "
                       "que deba quedar. Suavizar lo rellena con lo que lo rodea, solo con Krita "
                       "(sin IA). En zonas con textura se nota: ahí use Limpiar.",
        "smooth_find": "Buscar artefactos",
        "smooth_find_tooltip": "Manchas y líneas sobre superficies lisas como el cielo, dentro de "
                               "la selección o en toda la foto.",
        "smooth": "Suavizar",
        "smooth_tooltip": "Rellena la marca rosa con lo que la rodea y devuelve el grano de la "
                          "foto, en una capa nueva Smoothed.",
        "smooth_found": "Se marcó en rosa el {percent} % de la foto: retoque la marca y luego "
                        "Suavizar.",
        "smooth_nothing_found": "No se encontraron artefactos en superficies lisas: pinte la marca "
                                "con el pincel.",
        "error_no_mask_smooth": "Primero Buscar artefactos, pinte la marca rosa o seleccione lo que "
                                "hay que suavizar.",
        "colour.pink": "rosa",
        "cleanup_not_seen": "El modelo local no vio: {kinds} (no se buscó).",
        "cleanup_none_seen": "El modelo local no ve en la foto ninguno de los tipos marcados: no se "
                             "buscó nada. Si hay algo, pinte la marca con el pincel.",
        "cleanup_check_failed": "El modelo local no pudo revisar la foto: se buscaron todos los "
                                "tipos marcados.",
        "prepare.cleanup_check": "Preparando: el modelo local revisa qué muestra la foto...",
        "stage.fill": "Rellenando",
        "tab_integrate": "Integrar",
        "hint_integrate": "Marque un objeto completo para que pertenezca a la imagen: su color se "
                          "ajusta a lo que lo rodea y luego se repinta con la luz de la escena, "
                          "sombras de contacto y mejor calidad. Para caras y manos, use Detalles "
                          "después.",
        "integrate": "Integrar",
        "integrate_what": "Qué es",
        "integrate_what_placeholder": "Opcional, p. ej. un sillón rojo",
        "integrate_colour": "Ajuste de color",
        "integrate_colour_tooltip": "Cuánto se acercan el color y el contraste del objeto a lo que "
                                    "lo rodea (0 = sin capa de color).",
        "integrate_strength_tooltip": "Cuánto se repinta el objeto: bajo lo conserva, alto corrige "
                                      "más pero puede cambiarlo.",
        "error_no_mask_integrate": "Marque con el pincel o seleccione primero el objeto a integrar "
                                   "(sin marca y sin selección activa).",
        "details_face": "Caras",
        "details_hand": "Manos",
        "details_foot": "Pies",
        "details_strength": "Intensidad",
        "details_strength_tooltip": "Baja limpia y define; alta redibuja más (dedos, ojos) pero puede cambiar la expresión.",
        "enhance_details": "Mejorar",
        "details_done": "Mejorados: {faces} cara(s), {hands} mano(s), {feet} pie(s).",
        "details_none_found": "No se encontró ninguna cara, mano ni pie con tamaño suficiente.",
        "error_details_none": "Marque primero caras, manos o pies.",
        "tab_save": "Guardar",
        "hint_save": "Guarda cada capa que pintó el plugin (también las alternativas ocultas) y la "
                     "imagen final en PNG, con nombres según los pintores y estilos. No sobrescribe nada.",
        "save_folder": "Carpeta",
        "save_folder_placeholder": "vacío: Imágenes/Krita Atelier/<fecha hora> · <documento>",
        "choose_folder": "Elegir...",
        "save_final": "Incluir la imagen final (lo que muestra el lienzo)",
        "save_all": "Guardar todo",
        "save_image": "Imagen",
        "save_image_tooltip": "Las imágenes de este documento: sus propias capas, y de cuál salió cada cambio (el nombre después de « · »).",
        "remove_shadow": "También su sombra",
        "remove_shadow_tooltip": "Quita también la sombra que el objeto proyecta en el piso: la "
                                 "marca crece hacia donde cae, opuesta a Luz desde.",
        "flat": "Aplanar lo visible",
        "flat_tooltip": "Agrega \"Flat image\" con lo que se ve en pantalla (sin las marcas, "
                        "máscaras ni puntos del plugin) como una sola capa; las capas que la "
                        "forman quedan ocultas, nunca se borran.",
        "flat_done": "Aplanado en \"{layer}\" (las capas que lo forman quedaron ocultas).",
        "error_flat_nothing": "No hay nada visible para aplanar.",
        "flat_all": "Aplanar completamente",
        "flat_all_tooltip": "El documento queda en una sola capa con todos los cambios que se ven; "
                            "las demás capas, las marcas y las máscaras se van. Pregunta antes.",
        "flat_all_ask": "¿Dejar una sola capa con todo lo que se ve ahora? Las demás capas "
                        "(también las ocultas), las marcas y las máscaras se borran, y habrá que "
                        "analizar de nuevo las caras y el paisaje. Guarde antes si quiere poder "
                        "recuperar las capas.",
        "flat_all_done": "Aplanado completo: una sola capa, \"Flat image\", con todos los "
                         "cambios.",
        "consolidate": "Consolidar en imagen final",
        "consolidate_tooltip": "Agrega arriba \"Final image · <imagen>\" con esa imagen y sus propios cambios visibles, sin las demás imágenes; las capas que la forman se ocultan, nunca se borran.",
        "consolidated": "Consolidado en \"{layer}\" (las capas que la forman quedaron ocultas).",
        "error_no_image": "No hay ninguna imagen para consolidar en este documento.",
        "sources_mixed": "Había varias imágenes visibles ({images}): las capas nuevas quedaron etiquetadas con todas. Deje visible solo la imagen en la que trabaja.",
        "saved_files": "{count} archivo(s) guardado(s) en {folder}:",
        "saved_nothing": "No hay nada que guardar: no hay capas generadas.",
        "tab_settings": "Ajustes",
        "hint_settings": "Parámetros de generación compartidos por todas las pestañas; se guardan y se usan la próxima vez.",
        "settings_checkpoint": "Modelo (checkpoint)",
        "settings_checkpoint_tooltip": "El archivo del modelo de difusión en ComfyUI, como lo lista Krita AI Diffusion.",
        "settings_steps": "Pasos",
        "settings_cfg": "CFG",
        "settings_sampler": "Muestreador",
        "settings_scheduler": "Planificador",
        "settings_auto_model": "Elegir el modelo según el estilo",
        "save_ask_title": "Guardar",
        "save_ask": "Esta imagen tiene recetas (cómo se hizo cada resultado). ¿Guardar solo las "
                    "imágenes, o las imágenes y sus recetas?",
        "save_images_only": "Solo imágenes",
        "save_with_recipes": "Imágenes y recetas",
        "save_cancelled": "No se guardó nada.",
        "saved_recipes": "Y {count} recetas en la carpeta recipes.",
        "settings_start_llm": "Iniciar el modelo local con Krita",
        "settings_start_llm_tooltip": "Si al abrir Krita Ollama no está corriendo, lo inicia, para "
                                      "que los prompts se traduzcan desde el primer trabajo.",
        "settings_save_recipes": "Guardar recetas",
        "settings_save_recipes_tooltip": "Después de cada trabajo, guarda cómo se hizo (prompt, "
                                         "modelo, semilla, ajustes) en Imágenes/Krita Atelier/Recipes, "
                                         "una carpeta por documento (nunca junto a la foto). "
                                         "Desactivado: no se escribe nada.",
        "settings_auto_model_tooltip": "Las fotos usan un modelo fotográfico, los pintores y estilos uno artístico y el anime o manga uno de anime, entre los checkpoints que lista ComfyUI. Si ninguno corresponde, se usa el modelo de arriba.",
        "models_by_style": "Modelos en uso - foto: {photo}; pintura: {art}; anime: {anime}",
        "models_unknown": "Modelos en uso: esperando la lista de checkpoints del servidor.",
        "models_off": "Todos los trabajos usan {model}.",
        "result_model": "Modelo: {model}",
        "settings_timeout": "Tiempo máximo",
        "settings_url": "URL de ComfyUI",
        "settings_url_tooltip": "Loopback (127.0.0.1) permite que el plugin arranque el servidor; una URL remota se usa tal cual.",
        "settings_save": "Guardar ajustes",
        "settings_saved": "Ajustes guardados en {path}",
        "settings_save_failed": "No se pudieron guardar los ajustes: {detail}",
        "settings_bad_url": "La URL de ComfyUI debe ser http:// o https://, p. ej. http://127.0.0.1:8188",
    },
}

DEFAULT_LANGUAGE = "en"


def pick_language(locale_name):
    """'es' for any Spanish locale name ('es', 'es_AR', 'es-ES'), otherwise 'en'."""
    code = (locale_name or "").replace("-", "_").split("_")[0].lower()
    return code if code in STRINGS else DEFAULT_LANGUAGE


def tr(key, language, **values):
    text = STRINGS.get(language, {}).get(key) or STRINGS[DEFAULT_LANGUAGE].get(key, key)
    return text.format(**values) if values else text
