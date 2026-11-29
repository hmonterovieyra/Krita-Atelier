# Krita Atelier: painters from a real painting (FLUX.2 Klein multi-reference)

Objective: with FLUX.2 Klein, Painters and styles repaints the photo "in the style of image 2", image 2 being a real public-domain painting by that painter shipped with the plugin, instead of only describing the painter in words.
Branch: feat/painter-references (from main at 17461e0). Delivery: ask-on-risk. Test runner: stdlib unittest; Krita IT with ATELIER_KRITA_IT=1; real ComfyUI with ATELIER_COMFY_IT=1.

## Specs

- S1. User, 2026-11-29: asked "ahora quiero ir un paso mas alla con las herramientas"; of the proposals chose "la 1": "Pintores de verdad (Klein multi-referencia)" — the research's item 11 ("Restyle de pintores con Klein multi-referencia y descripción del LLM").
- S2. Source of the paintings, user's choice: "Incluidas en el plugin" (the works travel inside the plugin, work offline). Only public-domain works: painters who died before 1956 (163 of the 320 in the catalog); a painter without a shipped work keeps today's text-only instruction.
- S3. Each shipped work records its source (Wikimedia Commons file page), its licence as Commons states it, the painter and the title, in a manifest that `CREDITS.md` summarizes.
- S4. Assumption, to be measured first (T1): a real painting as image 2 gives a repaint closer to the painter than the words alone. If it does not, the feature stops at T1.
- S5. Every other tab and the SDXL path behave as before.

## Tasks

| ID | Specs | Route | Status | Commit |
| --- | --- | --- | --- | --- |
| T1 | S4 | inline | done (spike, L3-L4): the whole painting leaks its content and the painter's face; a texture-only detail of it does not | - |
| T2 | S2, S3 | inline | in progress: module and manifest with the 4 spike works done (test_paintings written first, RED then GREEN); the other 159 pending (T5) | feat(painters): first slice |
| T3 | S2, S5 | inline | done (klein_text test RED then GREEN; Krita ops IT written before the code, run after it) | feat(painters): first slice |
| T4 | S2, S5 | inline | done (UI IT written before the panel code, run after it; CREDITS, CHANGELOG) | feat(painters): first slice |
| T5 | S2, S3 | inline | pending: choose a work and a paint-only box for the other 159 painters, reviewed, shipped | - |

## Log

- L1 (2026-11-29) Explored: `klein_edit.mix` already sends the canvas plus up to three reference images (`MAX_REFERENCES = 3`); `klein_text.style_instruction` describes the painter in words only. The catalog's `years` gives 163 painters who died before 1956.
- L2 (2026-11-29) User chose "Incluidas en el plugin" for the source of the paintings. Spike set fetched through the Commons API, each file's LicenseShortName read: Van Gogh "Starry Night", Monet "Impression, Sunrise", Klimt "Gustav Klimt 016", Rembrandt "Self-Portrait" (Google Art Project) — all "Public domain". The spike script (scratchpad) repaints one photo per painter with today's text-only instruction and with the painting as image 2, same seed 7. Waiting for ComfyUI (not running).
- L3 (2026-11-29) T1 round 1, prueba_102 (a woman, front), Klein seed 7, ~1 MP, text-only 22-28 s vs painting 32-40 s. The whole painting as image 2 brings the painter's palette closer (Starry Night's blues, Klimt's gold) but leaks its content and identity despite "take nothing else from image 2": the cypress and the village of Starry Night, the figures of The Kiss, Monet's signature, and in Rembrandt the woman took his beret, grey hair and nose. S4 not met as is.
- L4 (2026-11-29) T1 round 2: image 2 = a texture-only detail of each painting (Starry Night's sky, Impression Sunrise's water without the boat, the robe pattern of The Kiss without faces, Rembrandt's background), instruction "Image 2 is a detail of a painting. Repaint image 1 with the brushwork, colour palette, texture and paint handling of image 2 (...)". 35-45 s. No leak: no cypress, no village, no signature, the woman's face kept in all four. Van Gogh's palette and strokes are Starry Night's, Monet's are his water's pastel strokes, Klimt's ornament is his spirals and circles (text-only drew Art Nouveau panels); Rembrandt about the same as text-only (a plain dark background patch). Klimt still adds a figure at each side, as text-only also did. Consequence for T2: each shipped work needs a curated texture box (no figures, faces or signatures), not only the file. Shown to the user for the decision.
- L5 (2026-11-29) User: "Sí, con recortes". Built: catalog/paintings.py (Painting records, for_technique for a painter or a facet, death_year, problems() refusing a painter who died in 1956 or later, a non-public-domain licence, a box outside the painting, a missing detail or a source outside Commons), paintings.json with the 4 spike works (boxes of L4, details at most 768 px), klein_text.painting_instruction, klein_edit.mix(use_paintings=True) uploading the detail as image 2 (a user's third reference gives way, with the references_limited warning), the recipe's "painting" per technique, the panel's "Paint from a real painting" / "Pintar desde una obra real" (Klein only, on by default) and a result line per painter. Checks: unit suite OK (303 skipped); Krita ops IT 26 OK; UI IT 95 OK (the test canvas needed two colours: one flat colour counts as empty).
