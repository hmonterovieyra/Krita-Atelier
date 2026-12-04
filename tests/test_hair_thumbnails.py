"""The hairstyles' thumbnails (krita_atelier/assets/hairstyles), rendered once by
scripts/render_hairstyles.py with FLUX.2 Klein."""
import importlib.util
import unittest
from pathlib import Path

from krita_atelier.catalog import looks

REPO = Path(__file__).resolve().parents[1]
FOLDER = REPO / "krita_atelier" / "assets" / "hairstyles"


def load_script():
    spec = importlib.util.spec_from_file_location(
        "render_hairstyles_under_test", REPO / "scripts" / "render_hairstyles.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class HairThumbnailsTest(unittest.TestCase):
    def test_every_hairstyle_has_a_thumbnail(self):
        missing = [key for key in looks.HAIRSTYLES if not (FOLDER / f"{key}.jpg").is_file()]
        self.assertEqual(missing, [])
        extra = sorted(p.stem for p in FOLDER.glob("*.jpg") if p.stem not in looks.HAIRSTYLES)
        self.assertEqual(extra, [])

    def test_the_prompt_shows_the_hairstyle_on_the_same_neutral_head(self):
        script = load_script()
        adult = script.prompt("bob")
        self.assertIn("a chin-length bob", adult)
        self.assertIn("adult", adult)
        self.assertIn("plain light grey background", adult)
        child = script.prompt("kids_pigtails")
        self.assertIn("children's pigtails", child)
        self.assertIn("child", child)
        self.assertNotIn("adult", child)
        self.assertIn("an adult man with a classic short crew cut", script.prompt("crew_cut"))
        with self.assertRaises(KeyError):
            script.prompt("no_such_hairstyle")


if __name__ == "__main__":
    unittest.main()
