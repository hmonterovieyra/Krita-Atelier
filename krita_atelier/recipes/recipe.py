"""Reproducible job recipes, saved as JSON next to the Krita document."""
import json
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

RECIPE_VERSION = 1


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

    def to_json(self):
        return json.dumps({"version": RECIPE_VERSION, **asdict(self)}, indent=2, ensure_ascii=False)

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
