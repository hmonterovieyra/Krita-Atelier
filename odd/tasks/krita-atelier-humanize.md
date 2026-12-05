# Stage 3: Humanize

Objective: Humanize an animal or an object of a photo with FLUX.2 Klein, from a 0-100 % control and options for which aspects change and which animal traits stay. Branch `feat/stage3-humanize` (from `feat/stage2-camera-quality`). Delivery: ask-on-risk. Runners: `python3 -m unittest discover -s tests -t .`; Krita ITs with `ATELIER_KRITA_IT=1`.

## Specs

- S1 User: "No encuentro la funcionalidad de humanización", then "Sí, empezala". Plan (PROMPT_studio_evolution.md, Stage 3): "Humanize: a 0-100 % control for animals and objects, mapped to how much the picture may change when regenerated (denoise) plus the instruction text; options for face, eyes, expression, limbs, posture, proportions, texture, clothing and which animal traits to keep. Identity is kept as far as the model allows; the result says so when it is not."
- S2 Assumption from the spike (L2): FLUX.2 Klein's distilled model cannot regenerate part way, so the percentage adds concrete changes in order (eyes, expression, face, limbs, posture, proportions, skin, clothing) instead of a denoise; each aspect can be switched off.
- S4 User: "el tema de humanizar debe detectar el tipo de grafica en la que se está trabajando, si es un dibujo entonces debe quedar la humanización como un dibujo, pero si la foto es foto realista entonces la humanizac8i'ón debe quedar fotoresolista"
- S5 User: "Los check box debieran decir que grado de aracterísticas se le dará a la humanización y despues la barra, sobre esas características dadas por os check bos, debiera darle con que tanta ffuerza se aplicarán". Replaces the ladder of S2.
- S6 User: "si un animal como gato o perro genera brazos y manos en la humanización entonces no debieran aparecer sus extremidades superiores ya que pasan a ser brazos y manos", and "y si salehn piernas deben salir las piernas y patas traseras obviamente".
- S3 Local and free; UI strings in English and Spanish ("usted"); README and CHANGELOG.
- S7 User: "al usar un npunto para buscar un objeto, una vez encontrado y caracterizado el sujeto, esa parte debe como a desde cero, o sea puedes volver a usar otro 0punto y debe el modelo volver a buscar no quedarse con lo que verifićo con el punto anterior"

## Tasks

| ID | Specs | Route | Status | Commit |
| --- | --- | --- | --- | --- |
| T1 | S1, S2 | inline | done: workbench/humanize.py (test_humanize RED then GREEN), looks.humanize on looks.change (Krita looks IT RED then GREEN) | - |
| T2 | S1, S3 | inline | done: Objects > Humanize tab (UI IT RED then GREEN), README, CHANGELOG | - |
| T3 | S1 | inline | done (L3) | - |
| T4 | S4-S6 | inline | done: humanize levels per trait, Medium + medium_sentence, vision.analyze.picture_medium, legs trait and replace sentences (test_humanize, test_vision_analyze RED then GREEN); panel traits + strength + style detection (UI IT); README, CHANGELOG | this commit |
| T5 | S7 | inline | done: the model-written word and the who strokes are cleared after the run (UI IT RED then GREEN) | this commit |

## Log

- L1 (2026-12-04) User: "No encuentro la funcionalidad de humanización" (it did not exist: Stage 3 of the plan), then "Sí, empezala".
- L2 (2026-12-04) Spike with real Klein (scratchpad hspike, a cat and a teapot, seed 7). "Half human" words changed nothing on the cat between 25 and 75 %; the animal words (fur, ears, tail) turned the teapot into a cat; "keep its cat body / still sits like a cat" stopped every change. Direct replacements worked step by step on a crop of the cat: human eyes with eyebrows and a smile, then human arms and hands, then standing upright on its hind legs (seeds 7 and 3); the full version with clothes worked in the first round. The teapot went face, arms, legs, porcelain character with object words. So the percentage is a ladder of concrete changes, with separate words for animals and objects.
- L3 (2026-12-04) Real check in Krita (SAM 3 finds the word, Klein seed 7). Teapot (object) 50 and 100 %: face and arms, then a porcelain character, good. Cat: with the usual crop context (half the long side) and room 0.3 Klein saw the whole photo and the cat hardly changed below 100 %; a context of 0.08 and room 0.1 (crop 607 x 768) gave human eyes and smile at 25 %, a more human face at 50 %, sitting up with raised paws at 75 %; 100 % a clothed cat character. The middle animal levels are milder than on the spike's hand-made crop (hands with fingers at 50 %). Checks: unit suite OK (skipped 390), Krita looks IT 10 OK, UI IT OK.
- L4 (2026-12-04) Coherence review point 3: on the real cat (room 0.1, seeds 7 and 3) the separate sentences changed little at 50 and 75 %; one sentence naming the result ("Turn the cat into a half-human cat character: ...", then "an anthropomorphic cat character standing upright on its hind legs like a person, its body vertical: ...") raised human hands at 50 % and stood it up at 75 %; 100 % gave a clothed cat standing with a human hand. Below the arms (25 %) and objects keep their sentences.
- L5 (2026-12-04) User: S4, S5, S6 (verbatim above). Spike (scratchpad medium): degree words gave the same cat at 50/75/100 %, per-trait words at four levels grew step by step; without a style sentence a pencil drawing became a coloured cartoon at 100 %, a generic "keep the art style" made the photo a drawing, naming the detected medium kept each one. gemma3:4b named pencil sketch, watercolor painting, digital photo. Real check in headless Krita (seed 7, styles detected by gemma): pencil dog, watercolour cat and photo cat kept their style at 50 and 100 %; at 100 % with arms and legs each had two arms and two legs. At 50 % the first wording ("front paws turned into hands, raised") added raised hands while the front legs stayed on the ground; "its two front legs lifted off the ground and turned into human arms" left no extra limbs (photo cat raised two arms; the pencil dog changed its face but drew no arms). Standing upright with legs ticked now stands on the human legs, not the hind legs. Checks: unit suite OK, all Krita ITs OK.

- L6 (2026-12-04) User: S7. Cause: once the vision model wrote the word in the field, the next run saw a non-empty field and never looked at the new stroke. Fix: that word and the strokes it read are used once and cleared after the run; a typed word is the user's and stays.
