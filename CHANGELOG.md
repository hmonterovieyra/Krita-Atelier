# Changelog

All notable changes to Krita Atelier are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Modern graphic styles in the catalog: manga, horror manga, anime, American superhero comics,
  noir graphic novel, Franco-Belgian comics (ligne claire), science-fiction concept art,
  cyberpunk and the modern graphic poster, with 25 of their artists.
- Graphic techniques: pixel art, cel shading, flat vector illustration and halftone print.
- Reference roles in the References tab: each photo can lend everything (as before), its style,
  its composition, its depth structure or its colour palette, and can be limited to the
  selection. "Describe the set" writes the mood the references share, added to the prompt.
- Drag and drop of image files onto the References tab and the Change face tab.
- Settings: Save recipes (on by default) turns off the `<document>.atelier` recipe folders.
- Save: without a folder, one dated folder per save in Pictures/Krita Atelier; asks whether
  to save the recipes too.

### Fixed

- Prompts were not translated after a restart: Ollama does not start with the system, and the
  plugin only offered a Start button. It now starts the local model when Krita opens
  (Settings: Start the local model with Krita, on by default).
- A Model menu (SDXL or FLUX.2 Klein 4B) in Create, Painters and styles, Remove, Replace,
  Modify, Add object and Change face; Expand and Enhance details stay on SDXL. With Klein the
  text goes as written in any language and up to three reference images guide it. SDXL stays the
  default and works as before.

## [0.3.0] - 2026-11-14

### Added

- One tab per operation (create, references, painters and styles, remove, replace, modify,
  add object, expand, upscale, finish), each with its own inputs, its own mark where it uses
  one, and its own run button.
- Painters and styles tab that applies every chosen technique to what the canvas shows, with
  a description of the canvas so the subjects are kept.
- "Start server" button that starts the managed ComfyUI server of Krita AI Diffusion when it
  is not running.
- Packaging metadata (`pyproject.toml`), a changelog and a CI workflow that runs the unit
  suite on every push and pull request.

### Fixed

- The expand prompt is translated before the outpaint instead of being sent in Spanish.
- Every noun keeps its exact meaning when the local model translates the prompt.
- An automatic translation is shown and confirmed before the job runs.
- All techniques in a mix use the same seed, so the layers line up without ghosting.
- The local-model switch respects the user's choice and no longer respawns a live server.

## [0.2.0] - 2026-11-01

### Added

- Local LLM adapter (Ollama) with a rule-based fallback, vision analysis of the references and
  the creative interview.
- Recipe v2 with per-operation marks, SAM 3.1 subject segmentation, selective colour and
  finishing effects.
- Technique mixing, thumbnail examples, the verification loop and face references.
- Spanish and English UI, chosen from Krita's locale.

## [0.1.0] - 2026-10-01

### Added

- First MVP: prompt enhancement, generate, remove, replace, modify, add object, expand and
  upscale as new Krita layers, with recipes saved next to the document.
