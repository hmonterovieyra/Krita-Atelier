# Popular styles

Objective: a "Popular" tab in the Painters and styles picker with animation, comics, video game and hand-drawing styles, each with an example image the plugin renders itself (similar, never a copy) that FLUX.2 Klein reads as a style reference.
Branch `feat/popular-styles` (from `feat/fix-limbs`). Delivery: ask-on-risk. Runners: `python3 -m unittest discover -s tests -t .`; Krita ITs with `ATELIER_KRITA_IT=1`.

## Specs

- S1 User: "agrega a los estilos una pestaña para estilos como pixar, walt diney, comics de autores conocidos conocido, juegos icónicos com GTA, Minecraft, dibujo a lapiz de colores, crayones realizados por niños, etc". The list proposed and not objected to: Animation (Pixar-like 3D, classic Disney 2D, claymation stop-motion, TV cartoon like The Simpsons, Studio Ghibli), Comics (Hergé ligne claire, Marvel/Kirby, Sin City/Miller, Hellboy/Mignola, Moebius, Dragon Ball/Toriyama, Mafalda/Quino, Peanuts/Schulz, Calvin and Hobbes/Watterson), Video games (GTA loading screen, Minecraft, Zelda Breath of the Wild, Fortnite, Borderlands, NES 8-bit, PlayStation 1 low-poly), Hand drawing (coloured pencils, a child's crayons, markers, ballpoint doodle, chalk on a blackboard). The existing manga, anime, American comics, bande dessinée, noir comics, pixel art and cel shading also show in the tab.
- S2 User: "y trata de encontrar ejemplos visuales para que sirvan de referencia similar a los pntores", then "pero genera tu ejemplos similares para acompañar como ejemplos, no me interesa exactamente igual me intersa algo propio muy similar no exactamente igual". The examples are rendered locally by the plugin's own models, never copied from the works.
- S3 Each style also carries concrete words, so it works when the model does not know the name.
- S4 Local and free; UI strings in English and Spanish ("usted"); README, CHANGELOG, CREDITS.
- S5 Decision after T1 (L2-L3): the own examples are shown in the picker to show the style; FLUX.2 Klein paints from the words. User: "Sí, así" to "ejemplos como vista previa y Klein con palabras".

## Tasks

| ID | Specs | Route | Status | Commit |
| --- | --- | --- | --- | --- |
| T1 | S5 | inline | done (L2): whole examples leak their content; words alone already give the style | - |
| T2 | S1, S3 | inline | done: 20 entries (category "popular", group) and 8 grouped existing styles; picker modes are tabs, Popular groups; test_catalog, test_catalog_menu RED then GREEN | feat(styles) |
| T3 | S2, S5 | inline | done: scripts/render_styles.py, 28 examples in assets/styles, shown under the tree (example_of) | feat(styles) |
| T4 | S4 | inline | done (L4) | feat(styles) |

## Log

- L1 (2026-12-05) User: "agrega a los estilos una pestaña para estilos como pixar, walt diney, comics de autores conocidos conocido, juegos icónicos com GTA, Minecraft, dibujo a lapiz de colores, crayones realizados por niños, etc, no se si me entiendes", then "pero antes de que lo hagas dime que estlos agrefgarías"; list shown (S1). Then S2. Explored: the picker (ui/catalog_picker.py, ui/catalog_menu.py) browses "By style" or "By painter"; painters ship a public-domain detail (catalog/paintings.py) that klein_edit.mix uploads as image 2 with klein_text.painting_instruction; scripts/render_skies.py renders shipped thumbnails with SDXL. Checkpoints in ComfyUI: zavychromaxl_v80, RealVisXL_V5.0, novaAnimeXL_ilV125, PaintersCheckpoint_1.1.
- L2 (2026-12-05) T1 spike (scratchpad pop/, prueba_102, Klein seed 7): examples rendered with zavychromaxl (seed 11, "an old fisherman with a dog on a wooden pier by the sea") for Pixar, Minecraft, crayons, GTA. Words alone: Pixar, Minecraft, crayons and GTA each came out clearly in their style, the face kept (GTA wrote a made-up title, "SUE DE GRIS"; crayons drew a stray blue doodle). With the example as image 2 ("take nothing of what image 2 shows"): the pier, the sea, the dog and the people leaked into every one, and Minecraft returned the example itself. As with the painters (painter-references L3), a whole example leaks; crops of these examples hold figures or little style. S5 not met for whole examples. Shown to the user.
- L3 (2026-12-05) User: "Sí, así". Built T2-T3. Examples rendered with zavychromaxl seed 11, one scene ("a girl with a red scarf walking her dog in a park"), 256 px, 640 KB in all; chalkboard, coloured pencils, markers, PS1, the strips, claymation and NES re-rendered at seed 3.
- L4 (2026-12-05) Real check, Klein seed 7 on prueba_102, words only (style_instruction): Pixar, Disney, Ghibli, the Simpsons, Minecraft, GTA, Fortnite, Borderlands, crayons, markers, ballpoint, chalk and Peanuts came out in their style with the face kept. Fixed after the first round: Mafalda and Calvin and Hobbes drew extra people and made-up text (now "a single panel with no other characters, no text and no speech balloons": fixed), claymation added clay dolls ("everything made of plasticine": fixed), coloured pencils too faint (fixed), NES and PS1 now pixel/faceted only lightly. Checks: unit suite 1331 OK (394 skipped); all Krita ITs 368 OK after fixing the IT's own heading assertion.
