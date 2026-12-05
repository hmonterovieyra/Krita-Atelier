# Stage 3: Humanize

Objective: Humanize an animal or an object of a photo with FLUX.2 Klein, from a 0-100 % control and options for which aspects change and which animal traits stay. Branch `feat/stage3-humanize` (from `feat/stage2-camera-quality`). Delivery: ask-on-risk. Runners: `python3 -m unittest discover -s tests -t .`; Krita ITs with `ATELIER_KRITA_IT=1`.

## Specs

- S1 User: "No encuentro la funcionalidad de humanización", then "Sí, empezala". Plan (PROMPT_studio_evolution.md, Stage 3): "Humanize: a 0-100 % control for animals and objects, mapped to how much the picture may change when regenerated (denoise) plus the instruction text; options for face, eyes, expression, limbs, posture, proportions, texture, clothing and which animal traits to keep. Identity is kept as far as the model allows; the result says so when it is not."
- S2 Assumption from the spike (L2): FLUX.2 Klein's distilled model cannot regenerate part way, so the percentage adds concrete changes in order (eyes, expression, face, limbs, posture, proportions, skin, clothing) instead of a denoise; each aspect can be switched off.
- S3 Local and free; UI strings in English and Spanish ("usted"); README and CHANGELOG.

## Tasks

| ID | Specs | Route | Status | Commit |
| --- | --- | --- | --- | --- |
| T1 | S1, S2 | inline | done: workbench/humanize.py (test_humanize RED then GREEN), looks.humanize on looks.change (Krita looks IT RED then GREEN) | - |
| T2 | S1, S3 | inline | done: Objects > Humanize tab (UI IT RED then GREEN), README, CHANGELOG | - |
| T3 | S1 | inline | done (L3) | - |

## Log

- L1 (2026-12-04) User: "No encuentro la funcionalidad de humanización" (it did not exist: Stage 3 of the plan), then "Sí, empezala".
- L2 (2026-12-04) Spike with real Klein (scratchpad hspike, a cat and a teapot, seed 7). "Half human" words changed nothing on the cat between 25 and 75 %; the animal words (fur, ears, tail) turned the teapot into a cat; "keep its cat body / still sits like a cat" stopped every change. Direct replacements worked step by step on a crop of the cat: human eyes with eyebrows and a smile, then human arms and hands, then standing upright on its hind legs (seeds 7 and 3); the full version with clothes worked in the first round. The teapot went face, arms, legs, porcelain character with object words. So the percentage is a ladder of concrete changes, with separate words for animals and objects.
- L3 (2026-12-04) Real check in Krita (SAM 3 finds the word, Klein seed 7). Teapot (object) 50 and 100 %: face and arms, then a porcelain character, good. Cat: with the usual crop context (half the long side) and room 0.3 Klein saw the whole photo and the cat hardly changed below 100 %; a context of 0.08 and room 0.1 (crop 607 x 768) gave human eyes and smile at 25 %, a more human face at 50 %, sitting up with raised paws at 75 %; 100 % a clothed cat character. The middle animal levels are milder than on the spike's hand-made crop (hands with fingers at 50 %). Checks: unit suite OK (skipped 390), Krita looks IT 10 OK, UI IT OK.
- L4 (2026-12-04) Coherence review point 3: on the real cat (room 0.1, seeds 7 and 3) the separate sentences changed little at 50 and 75 %; one sentence naming the result ("Turn the cat into a half-human cat character: ...", then "an anthropomorphic cat character standing upright on its hind legs like a person, its body vertical: ...") raised human hands at 50 % and stood it up at 75 %; 100 % gave a clothed cat standing with a human hand. Below the arms (25 %) and objects keep their sentences.
