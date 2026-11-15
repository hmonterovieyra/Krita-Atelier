# Krita Atelier: detector of people, objects and their parts; face, hand and foot enhancer

Objective: two new tabs. Detect finds people and objects and, inside them, their parts, so they can be marked for Remove, Replace or Modify. Enhance details repaints faces, hands and feet at a higher resolution.
Branch: feat/panel-tabs. Delivery: work-unit commits, push and PR decided by the user. Test runner: stdlib unittest; Krita IT with ATELIER_KRITA_IT=1 (hidden Xvfb display).

## Specs

- S1. "Y unndetector de personas y objetos y dentro de los objetos partes y piezas y en los humanos diferentes partes, con la finalidad de poder marcar, para borrado, modificaciones, reemplazo, etc." A Detect tab finds the people and objects of the canvas and, inside each, its parts (face, hair, hands... for people; pieces for objects), shown as a tree with checkboxes.
- S2. With the local vision model on, it lists the objects and their parts of this image; with it off, a standard list of concepts is used; the user can also type what to look for. SAM 3.1 segments each concept; a part hangs from the object that contains it.
- S3. The checked items become the mark of Remove, Replace or Modify (their colour, their layer), editable by hand, and that tab is shown; they can also become the Krita selection.
- S4. "Un mejorador de caras, manos y pies." An Enhance details tab finds every face, hand and foot (chosen with checkboxes) and repaints each at a higher resolution with a prompt for that body part and a chosen strength, on new layers; the original is never changed.
- S5. Assumption: both use SAM 3.1, already installed (no download); Save everything also saves the enhanced layers.

## Tasks

| ID | Specs | Route | Status | Commit |
| --- | --- | --- | --- | --- |
| T1 | S1, S2, S3, S5 | inline | done (RED then GREEN: inventory 12, client, workflows, Krita detect 5, UI; real engine) | feat(detect): find people, objects and their parts to mark |
| T2 | S4, S5 | inline | done (RED then GREEN: pure 4, workflows 2, Krita details 7, export, UI; real engine) | feat(details): enhance faces, hands and feet |

## Log

- L1 (2026-11-14, user, verbatim): "preparemos dos utilidades adicionales. Un mejorador de caras, manos y pies. Y unndetector de personas y objetos y dentro de los objetos partes y piezas y en los humanos diferentes partes, con la finalidad de poder marcar, para borrado, modificaciones, reemplazo, etc."
- L2: No Impact Pack or Ultralytics detectors are installed; SAM 3.1 (already used by Finish > Find subject) segments by text. Real check on the user's canvases, about 2 s per concept: woman canvas person, face, hair, hand, foot, dress, bird, clock, umbrella, flower; dog canvas dog, face, ear, tongue, paw, jacket, belt, lamp, machine, one precise mask each.
- L3: Real run on the woman canvas: gemma3 listed 8 objects with parts (39-74 s, cold model) and SAM 3.1 built a 21-item tree (woman > face, hair, dress, arms, hands; clock > dial; umbrella > canopy). Two problems found and fixed: a concept that matches nothing makes ComfyUI fail ("index 0 is out of bounds for dimension 0 with size 0"), which also affected Finish > Find subject (now an empty result); and one job per concept took 188-207 s inside Krita (the profile showed the time waiting on ComfyUI), so all concepts now run in one graph through `ComfyClient.run_nodes`, relaunching only the concepts after a no-match: 47 s for the same 21 items. Ticking every part of an object must not tick the object (tri-state boxes marked the whole clock when only the dial was wanted): boxes are independent. Full suite with ATELIER_KRITA_IT=1: 552 OK.
- L4: Enhancer, real engine on the woman photo (RealVisXL, strength 0.4): the first version (crop enlarged by plain interpolation to 1024 px, then repainted) came out softer than the original. Variants compared on the same face and hand: plain 0.40 and 0.55 soft; OmniSR x4 enlargement inside the graph at 0.40 kept the sharpness of eyes, lashes and lips; OmniSR at 0.50 started to change the face. Implemented OmniSR enlargement (`wf.inpaint(upscale_to=...)`, `masked.inpaint_selection(sharpen=True)`) at default 0.4; the final real run keeps the original's sharpness with slightly cleaner skin and fingers (about 100 s for one face and one hand). `inpaint_selection(mark_operation=None)` leaves the user's marks untouched. Save everything includes the Enhanced layers. Full suite with ATELIER_KRITA_IT=1: 566 OK.
