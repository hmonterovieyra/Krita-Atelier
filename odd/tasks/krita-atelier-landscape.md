# Krita Atelier: Landscape tab (sky, vegetation, water)

Objective: a tab that finds the sky, the vegetation and the water of a photo as editable masks, gives each live colour controls, replaces the sky, and applies or discards everything, like Portrait.
Branch: feat/model-choice (committed in 7c7f92e; the panel grouping in e815dd7). Delivery: ask-on-risk. Test runner: stdlib unittest; Krita IT with ATELIER_KRITA_IT=1.

## Specs

- S1. "otro cambio importante que está en casi todos las aplicaciones de este estilo, es el cambio de cielo, y aumentar y cambiar levemente el color de la foresta, en el caso de que se vea algo de ella, lo mismo con agua de rios o mar, cambiar levemente el color y poder ganar color para destacarlo sobre el resto del escenario"
- S2. Accepted proposal ("Sí, armala"): a Landscape tab. Analyze finds sky, vegetation and water with SAM 3.1, each a coloured, editable mask (shown or hidden, read back when hidden), like Portrait.
- S3. Vegetation and water: live hue, saturation and brightness; sky: colour and contrast too. A preview that leaves the photo as it is; Hold to compare; Apply bakes one layer; Discard.
- S4. Sky replacement: presets (clear, clouds, sunset, storm) painted by FLUX.2 Klein inside the sky's mask only; optionally the rest of the photo's light leans toward the new sky. The sky's edge with trees and cables checked on real photos first.
- S5. Every other tab behaves as before.
- S6. "para el caso de los cielos busca un catálogo grande de cielos para la sustitución y la posibilidad de entrar un cielo por el usuario." / "Agregas un catálogo importante de tipos de cielos de tal manera que a través de un menú desplegable se pueda escoger viendo una miniatura del tipo de cielo."
- S8. "en el paisaje al pedir editar máscara en cualquiera de los casos, mar, agua o foresta debuiera aparecer la posibilidad de agregar máscara o barrar parte de ella y esos pinceles no los encontré"
- S9. "para las máscaras debiera haber una herramienta que al pasarla por los bordes suavice la máscara"
- S10. "en limpieza de ewscena hay un problema los borrados de objetos, cuando se coloca un nuevo cielo, aparacen como zonas más oscuras o marcas en el cielo, o sea a pesar de que no se ven al poner el nuevo cielo se ve la marca de donde estaban esos objetos como luminarias y cables entre otros" (screenshot: the ghost of a lamp in a new cloud)
- S7. "el mar debería agregar mar turbulento, con cantidad de espuma y oleaje, color entre el azul profundo y el turqueza, mar tranquilo, etc, diferentes dinámicas tipicas del mar"

## Tasks

| ID | Specs | Route | Status | Commit |
| --- | --- | --- | --- | --- |
| T1 | S2, S3 | inline | done (test_landscape RED then GREEN) | 7c7f92e |
| T2 | S2, S3 | inline | done (Krita IT written after the module; real coast and street) | 7c7f92e |
| T3 | S4, S6, S7 | inline | done (catalogs with thumbnails, own photo, new water) | 7c7f92e |
| T5 | S8 | inline | done (Krita mark IT and UI IT extended, written with the code; eraser action not checked in the GUI: headless has no window) | 7c7f92e |
| T6 | S9 | inline | done (mark IT, UI IT and a landscape IT for a graded mask, written with the code; the blur brush not tried in the GUI) | 7c7f92e |
| T7 | S10 | inline | done (test_landscape RED then GREEN; Krita IT written with the code; real flow on the street photo) | 7c7f92e |
| T4 | S2-S7 | inline | done (UI IT; tab rendered and checked) | 7c7f92e |

## Log

- L1 (2026-11-22) S1 verbatim; proposal accepted.
- Route: inline for all tasks.
- L2 (2026-11-22) Probes: SAM on a Klein coast and the street: sky, trees, grass and water found; on the street "water" and "river" marked the road (the local model is asked first). The sky's mask held thin cables and left gaps by the poles: refined by colour (inside, much darker than the sky leaves; in a band of long side/80, sky-coloured joins; the white rule took lamp heads and was dropped). Timing: 9 concepts at 40 took 126 s, one mask a concept was slower (154 s); tree+forest+grass at 12 covered more (19 % vs 14 %) in 37 s. Real flow: sunset sky with cables kept and warm light, forest saturated, water shifted.
- L3 (2026-11-22) S6, S7: 27 skies and 10 sea states, thumbnails rendered with SDXL by scripts/render_skies.py into krita_atelier/assets (package data), shown in the menus; own photo covers the area's box; new water painted by Klein like the sky. Krita IT, UI IT, rendered tab and menu checked. Full suite: 894 OK (17 skipped).
- L4 (2026-11-22) S8 verbatim. Edit mask took only the brush (erasing needed the E key, never shown). Each mask now has "Add to mask (colour)" and "Erase" (the brush in Krita's eraser mode), in Landscape and Portrait alike.
- L5 (2026-11-22) S9 verbatim. A third button per mask, Soften edge: the brush tool with Krita's "x) Filter Blur" preset ("k) Blender Blur" if missing), eraser mode off; the masks are read back graded (alpha) and nothing thresholds them on the way to the preview (checked with a ramp mask in Krita). mark.activate_colour takes a mode: add, erase, soften.
- L6 (2026-11-22) S10 verbatim. Reproduced on the street photo with the real clean up (SAM + MAT, 105 pieces): analyzed before the clean up, the sky's mask had left the poles, lamps and cables out (on purpose: they stay in front of a new sky) and the cleaned pixels showed as blue ghosts through the new sky; analyzed after, fine. Fixed: landscape.follow_canvas (0.2 s) joins to the sky what changed since the analysis, lies near the sky and now has the sky's colour (workbench.landscape.join_cleaned), the mask layer too; the panel runs it when the layers changed (canvas_signature) before a new sky and on every live update. The user's screenshot also showed a light jagged line at the skyline: the old sky in the soft edge; the New sky layer now trades only the old-sky part of each edge pixel for the new sky (workbench.landscape.sky_fringe with face_parts.edge_matte, 1.5 s once per mask version); a colour mean over little coverage gave white blots (trusted from 25 % coverage; otherwise a plain blend). Real: no ghosts, no blue fringe on cables and tree tops; deep gaps inside the crowns stay light. Full suite: 936 OK (17 skipped).
- L7 (2026-11-28, docs sync) Commit column filled from git: this document and its tasks landed in 7c7f92e; the panel grouping that holds the tab is e815dd7.
