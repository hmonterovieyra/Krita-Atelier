import json
import shutil
import tempfile
import unittest
from pathlib import Path

from krita_atelier.recipes.recipe import Recipe


def sample():
    return Recipe(
        operation="generate",
        user_prompt="un gato",
        positive="un gato, photorealistic",
        negative="blurry",
        checkpoint="RealVisXL_V5.0_fp16.safetensors",
        seed=42,
        params={"width": 1216, "height": 832},
        references=[{"path": "/tmp/ref.png", "weight": 0.6}],
    )


class RecipeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_round_trip_through_json(self):
        recipe = sample()
        self.assertEqual(Recipe.from_json(recipe.to_json()), recipe)

    def test_saved_next_to_document_in_recipes_folder(self):
        doc = self.tmp / "scene.kra"
        path = sample().save_next_to(doc, stamp="20261108-170000")
        self.assertEqual(path, self.tmp / "scene.atelier" / "20261108-170000-generate.json")
        data = json.loads(path.read_text())
        self.assertEqual(data["operation"], "generate")
        self.assertEqual(data["seed"], 42)
        self.assertEqual(data["references"][0]["weight"], 0.6)
        self.assertEqual(data["version"], 1)

    def test_same_stamp_does_not_overwrite(self):
        doc = self.tmp / "scene.kra"
        first = sample().save_next_to(doc, stamp="s")
        second = sample().save_next_to(doc, stamp="s")
        self.assertNotEqual(first, second)
        self.assertTrue(first.exists() and second.exists())


if __name__ == "__main__":
    unittest.main()
