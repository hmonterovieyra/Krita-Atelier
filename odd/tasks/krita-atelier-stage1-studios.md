# Krita Atelier: stage 1 studios (background, object transfer, wardrobe, hair, expression, light)

Objective: stage 1 of `PROMPT_studio_evolution.md`: five region tools and a Light Lab, built on the existing segmentation, BiRefNet matting, DA3 depth, `integrate` and Klein edits.
Branch: feat/stage1-studios (stacked on feat/painter-references at 2843406). Delivery: ask-on-risk. Test runner: stdlib unittest (`python3 -m unittest discover -s tests -t .`); Krita IT with ATELIER_KRITA_IT=1; real ComfyUI with ATELIER_COMFY_IT=1.

## Specs

- S1. Background Studio, user (2026-12-03): "agregaría borrar fondo y cambiar fondo". Scope as written in `PROMPT_studio_evolution.md` section 7, Stage 1: remove background (subject on a new layer with a transparency mask, original untouched, BiRefNet edge, PNG with transparency); change background from a colour or gradient, a user image, or a generated one (SDXL or Klein); the subject takes the new background's light and colour and a contact shadow, each on its own layer; blur the background through the existing depth of field.
- S2. Object Transfer, user (2026-12-03): "quedó la incorporación de objetos de una foto o grafica de referencia ?". Scope as written in the prompt: open the reference, choose the object (click, name or box), correct and refine its mask, cut it onto its own layer in the working picture, transform with Krita's tools, integrate light, colour and contact shadow; only the object and a margin change; the cut-out stays as a layer.
- S3. Wardrobe Studio, user (2026-12-03): "que pasa con el cambio de ropa". Scope as written in the prompt, including: never removes or reduces clothing.
- S4. Hair Studio, from the user's brief ("HAIR STUDIO"), scope as written in the prompt.
- S5. Expression Studio, from the user's brief ("EXPRESSION STUDIO"), scope as written in the prompt.
- S7. Light Lab, user (2026-12-03): "Agrega un laboratorio de luz, es decir, una foto o grafica que pueda cambiar su iluminación con un menu extenso de posibilidades". Scope as written in the prompt (Stage 1, Light Lab): light layers without AI and AI relight with Klein plus frequency separation; the menu of presets by family and the controls.
- S8. Wide docker, user (2026-12-03): "Quizás este plugin por lo extenso podría trabajar en moto pantalla extendida y no modo dockers, dime que te parece"; chose "Wide docker (Recommended)": the panel stays a Krita docker; floated or on a second monitor and widened, it switches to a wide layout (groups on the left, two columns); the canvas stays visible.
- S6. Every existing tab, operation and the SDXL and Klein paths behave as before; every new operation only adds named layers (the original is never changed) and saves its recipe.

## Tasks

| ID | Specs | Route | Status | Commit |
| --- | --- | --- | --- | --- |
| T1 | S1, S6 | inline | done (test_backdrop RED then GREEN; Krita ops IT written before the operation, RED then GREEN; UI IT; real ComfyUI check) | feat(background): remove or change the background behind the subject |
| T2 | S2, S6 | inline | pending | - |
| T3 | S3, S6 | inline | pending | - |
| T4 | S4, S6 | inline | pending | - |
| T5 | S5, S6 | inline | pending | - |
| T6 | S7, S6 | inline | pending | - |
| T7 | S8, S6 | inline | pending | - |

Route: inline (no Writer trigger: the tools share the panel and the segmentation helpers, so they are not disjoint units). The code map for T1 comes from one read-only explorer (the UI alone is 7.8k lines, beyond the inline evidence budget).

## Log

- L1 (2026-12-03) User: "empecemos con la etapa 1quedó mla incorporación de objetos de una foto o grafica de referencia ?". Checked: no operation takes an object from a reference image (add_object and replace_object generate from text; integrate blends an object pasted by hand; the reference roles are general, style, composition, structure, palette). The prompt's table claimed it existed; corrected, and Object Transfer added to stage 1. Order chosen: Background first (most reuse), then Object Transfer (same pieces), then Wardrobe, Hair, Expression (the same Klein region edit).
- L2 (2026-12-03) User asked for a Light Lab (S7). Checked: no relighting tool exists (light only as `light_from` for added and integrated objects, and the sky's warmth in Landscape). `research_notes/` says IC-Light V1 is the only local IC-Light, needs SD1.5 (not installed) and blurs faces; V2 weights unpublished. Designed on what is installed: light layers with blend modes shaped by DA3 depth and the subject mask, and a Klein relight with frequency separation. Added as T6, after the region tools.
- L3 (2026-12-03) User: "pero podriamos tener un buen modelo basado en SD1.5". IC-Light V1 added to the Light Lab as an optional third engine: download only with the user's approval, licences checked first, measured against the Klein relight before it ships, frequency separation for faces; its FBC variant can also serve Background Studio's light match.
- L4 (2026-12-03) User: "pronto me voy a ir acostar así es que necesito que trabajes sin necesitar mi presencia asi es que si necesitas algún permiso solicitalo ahora ya". Answers: push feat/stage1-studios "Yes, push the branch" (never merge, no PR); IC-Light downloads "Yes, if licences are free" (check each licence first, record in CREDITS.md); layout "Wide docker (Recommended)" (S8, T7). T1 blur: the existing Finishing > depth of field already blurs everything but the subject; the Background tab points there instead of a second copy.
- L5 (2026-12-04) T1 built: workbench/backdrop.py (sources, gradient, cover box, light tables; pure), prompting.klein_text.background_instruction, operations/background.py (remove; change from colour, gradient, user photo, Klein or SDXL; BiRefNet refine on mask bytes; "Subject light" and optional "Contact shadow" each on its own layer; a failure removes what it added), the Objects > Background tab (subject from the selection or Find subject; source fields enabled by source; en/es strings). Checks: test_backdrop 14 OK; Krita background IT 9 OK; UI IT 96 OK (4 expectations updated for the new tab: groups, model menus, run buttons; one real fault fixed: the source fields were in action_buttons, re-enabled after every job); full suite with Krita IT 1080 run, one error (KritaWorkerQuitTest timed out), reproduced on the base commit too, caused by Krita instances left hanging by a concurrent real run; after stopping them it passes alone. Real ComfyUI on prueba_102 ("woman" found by SAM3 in 5.8 s, BiRefNet installed): remove 6.7 s, clean cut-out; gradient 5.7 s; Klein beach 31.7 s, good; SDXL beach 41.8 s drew hair around the beanie outside the subject: positive now starts "empty scenery … no people" and the negative names hair, head, body, shoulders: no hair on the rerun (28.5 s). The contact shadow under a portrait cut by the frame is a smear: off by default (UI and operation), kept for subjects on a ground. Known: a thin light fringe can remain where SAM's mask holds some of the old background (BiRefNet reduces it). Blur stays in Finish > Depth of field (the tab's hint says so).
