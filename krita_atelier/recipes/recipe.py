"""Reproducible job recipes, saved as JSON next to the Krita document.

Version 1 is the Phase 1 shape (prompts, model, seed, params, references). Version 2 adds the
Phase 2 blocks (analysis, interview, techniques, color, finishing, verification); they are only
written when present, so a plain operation still produces byte-identical version 1 recipes.
"""
import json
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

RECIPE_VERSION = 1  # shape of a recipe without Phase 2 blocks
PHASE2_BLOCKS = ("analysis", "interview", "techniques", "color", "finishing", "verification")


@dataclass
class Recipe:
    operation: str
    user_prompt: str
    positive: str
    negative: str
    checkpoint: str
    seed: int
    params: dict = field(default_factory=dict)
    references: list = field(default_factory=list)
    analysis: list = field(default_factory=list)  # one dict per analyzed reference
    interview: dict = field(default_factory=dict)  # what the user chose, per reference and overall
    techniques: list = field(default_factory=list)  # [[catalog id, weight], ...]
    color: dict = field(default_factory=dict)
    finishing: list = field(default_factory=list)
    verification: dict = field(default_factory=dict)  # vision verdict and retry reason

    def blocks(self):
        return {name: getattr(self, name) for name in PHASE2_BLOCKS if getattr(self, name)}

    def to_json(self):
        blocks = self.blocks()
        data = {name: value for name, value in asdict(self).items() if name not in PHASE2_BLOCKS}
        data.update(blocks)
        return json.dumps({"version": RECIPE_VERSION + 1 if blocks else RECIPE_VERSION, **data},
                          indent=2, ensure_ascii=False)

    @classmethod
    def from_json(cls, text):
        data = json.loads(text)
        data.pop("version", None)
        return cls(**data)

    def save_next_to(self, document_path, stamp=None):
        """Write to `<doc stem>.atelier/<stamp>-<operation>.json` without overwriting earlier recipes."""
        document_path = Path(document_path)
        folder = document_path.with_name(document_path.stem + ".atelier")
        folder.mkdir(parents=True, exist_ok=True)
        stamp = stamp or datetime.now().strftime("%Y%m%d-%H%M%S")
        path = folder / f"{stamp}-{self.operation}.json"
        counter = 2
        while path.exists():
            path = folder / f"{stamp}-{self.operation}-{counter}.json"
            counter += 1
        path.write_text(self.to_json(), encoding="utf-8")
        return path
