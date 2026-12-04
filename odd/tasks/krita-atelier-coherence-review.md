# Coherence review

Objective: review the whole plugin so every concept sits well in each tab and menu, free text is prepared the same way everywhere, and sub-options never contradict their base option. Branch `feat/coherence-review` (from `feat/stage3-humanize`). Delivery: ask-on-risk. Runners: `python3 -m unittest discover -s tests -t .`; Krita ITs with `ATELIER_KRITA_IT=1`.

## Specs

- S1 User: "creo que es hora de hacer una revisión completa del plugin, para que todos los conceptos estén bien insertos en cada funcionalidad o pestaña o menu". Every concept has one name, said the same way in the menu, the tab, its hint and tooltips, the README, in English and in Spanish ("usted").
- S2 User: "cosas como textos a poner a pesar de no ser necesario traducirlos, cuando lo traduce no solo hace eso sino que mejora el texto creo que eso debiera ser siempre traducir y mejorar o solo mejorar nose, velo tu." Decision (proposed in chat, accepted with "Sí, dale"): free text is always prepared the same way, whatever its language: translated when needed and improved; the user sees the result and can keep their own text as is.
- S3 User: "si existe un sub menu o una sub opción estos deben ser coherentes con la opción base y la sub opción no puede tener opciones que vayan a trasmano de la opción principal, por ejemplo para las expresiones si eliges trist, no puedes ponerle algo como una sonriza amplia a no ser que efectivamente el modelo permita hacer esa mezcla que quizás sea super exótica e interesante si se hace bien." Contradictory combinations are not offered; a mix stays only when a real Klein run shows it works, and then it is named as a mix.
- S4 Local and free; README and CHANGELOG follow every change.

## Tasks

| ID | Specs | Route | Status | Commit |
| --- | --- | --- | --- | --- |
| T1 | S1, S2, S3 | delegated explore (Mapping trigger: panel, i18n, catalogue and prompting are over 10k lines) | done (L3) | - |
| T2 | S3 | inline | done: Expression = emotion + Eyes and mouth, clashes not offered, strength on the emotion only, neutral hint, 4 Klein-checked mixes (L4); test_looks RED then GREEN, UI IT GREEN | this commit |
| T3 | S3 | inline | done: wardrobe_choices per garment (GARMENT_LOOKS), photo first and the outfit list off with a photo; test_looks and UI IT RED then GREEN | this commit |
| T4 | S3 | inline | done: hair_colours by cut length, preview tooltip says it shows the cut only; test_looks and UI IT RED then GREEN | this commit |
| T5 | S3 | inline | done: lt.mood_fits/fitted_mood (500 K, 15°, gel), gel turns Kelvin off, words and depth by engine; test_light and UI IT RED then GREEN | this commit |
| T6 | S3 | inline | done: catalog/style_clashes.py (colour, medium, rendering), picker refuses with a message, run guard when Per region is off; Klein check L5; test_style_clashes and UI IT RED then GREEN | this commit |
| T7 | S2 | inline | pending: one preparation for all free text: Klein and SAM 3 fields translated (and Klein text improved in Klein's style), the Improve button follows the engine, the check shows whenever the text changed, docs match | - |
| T8 | S1 | inline | pending: one name per concept, en and es, README tab list as the panel's groups | - |
| T9 | S1 | inline | done: empty node folder and stale caches deleted (untracked, nothing to commit) | - |

## Log

- L1 (2026-12-04) User: "creo que es hora de hacer una revisión completa del plugin, para que todos los conceptos estén bien insertos en cada funcionalidad o pestaña o menu y cosas como textos a poner a pesar de no ser necesario traducirlos, cuando lo traduce no solo hace eso sino que mejora el texto creo que eso debiera ser siempre traducir y mejorar o solo mejorar nose, velo tu. También que si existe un sub menu o una sub opción estos deben ser coherentes con la opción base y la sub opción no puede tener opciones que vayan a trasmano de la opción principal, por ejemplo para las expresiones si eliges trist, no puedes ponerle algo como una sonriza amplia a no ser que efectivamente el modelo permita hacer esa mezcla que quizás sea super exótica e interesante si se hace bien."
- L2 (2026-12-04) User asked "que recomiendas ?"; recommendation: commit first, always prepare (translate when needed and improve) with the user's text kept on request, a compatibility table for sub-options with real Klein checks for mixes, a tab-by-tab review. User: "Sí, dale". Commits 81b43ad (who mark) and b81ee08 (Move the camera removed) made first.
- L3 (2026-12-04) Inventory (explorer, spot-checked: `_klein_run` panel.py:1949 skips translation; EXPRESSIONS looks.py:83 mixes emotions with eye and mouth actions; intensity words apply to every key, klein_text.py:196). Findings: Expression "sad" + the details hint "a shy smile" is the user's example; Wardrobe garment "hat" + outfit "business suit"; short cuts + ombre/balayage; Light preset mood kept after the controls change; no style conflict check; Klein jobs and SAM 3 fields never translated, SDXL fields always rewritten, the check box only for non-English by a stop-word guess; names differ (Change/Modify, Find/Detect, Enhance/Improve, Strength/Intensity, README's 14 flat tabs vs 6 groups). Tasks T2-T9.
- L4 (2026-12-04) Real Klein check (golden.png, seed 7): bittersweet, nervous smile, tears of joy and menacing smile all read clearly; "a sad expression, with the eyes looking to the left" did both. Kept as mixes. The UI IT was written before the panel code but not run RED first.
- L5 (2026-12-04) Real Klein check (golden.png, seed 7, words only): oil impasto + watercolour came out as impasto, grisaille + fauvism as grey grisaille, pixel art + fresco as pixel art, charcoal + stained glass as charcoal, photorealism + cubism as a photoreal portrait in an invented street. Each pair keeps one style, so these sides clash; Per region allows them (two places). Painters excluded: painter + style is the feature.
