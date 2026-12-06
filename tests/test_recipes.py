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

    def test_saved_in_its_folder_without_overwriting(self):
        folder = self.tmp / "Recipes" / "scene · abc123"
        path = sample().save_in(folder, stamp="20261108-170000")
        self.assertEqual(path, folder / "20261108-170000-generate.json")
        self.assertEqual(sample().save_in(folder, stamp="20261108-170000").name,
                         "20261108-170000-generate-2.json")
        data = json.loads(path.read_text())
        self.assertEqual(data["operation"], "generate")
        self.assertEqual(data["seed"], 42)
        self.assertEqual(data["references"][0]["weight"], 0.6)
        self.assertEqual(data["version"], 1)

    def test_same_stamp_does_not_overwrite(self):
        doc = self.tmp / "scene.kra"
        first = sample().save_in(self.tmp / "Recipes", stamp="s")
        second = sample().save_in(self.tmp / "Recipes", stamp="s")
        self.assertNotEqual(first, second)
        self.assertTrue(first.exists() and second.exists())


class RecipeV2Test(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def phase2(self):
        recipe = sample()
        recipe.analysis = [{"path": "a.png", "kind": "reference", "data": {"subjects": ["woman"]}}]
        recipe.interview = {"references": [{"reference": 1, "take": ["faces"]}], "color": "bw"}
        recipe.techniques = [["oil_impasto", 0.7], ["pablo_picasso:tauromaquia", 0.3]]
        recipe.color = {"mode": "bw"}
        recipe.finishing = ["focus", "grain"]
        recipe.verification = {"met": True, "reason": "the cup is on the table"}
        return recipe

    def test_phase_2_blocks_round_trip_and_raise_the_version(self):
        recipe = self.phase2()
        data = json.loads(recipe.to_json())
        self.assertEqual(data["version"], 2)
        for key in ("analysis", "interview", "techniques", "color", "finishing", "verification"):
            self.assertIn(key, data)
        self.assertEqual(Recipe.from_json(recipe.to_json()), recipe)

    def test_phase_1_shape_is_unchanged(self):
        data = json.loads(sample().to_json())
        self.assertEqual(data["version"], 1)
        for key in ("analysis", "interview", "techniques", "color", "finishing", "verification"):
            self.assertNotIn(key, data)

    def test_version_1_json_still_loads(self):
        legacy = json.dumps({"version": 1, "operation": "generate", "user_prompt": "un gato",
                             "positive": "un gato", "negative": "blurry", "checkpoint": "c",
                             "seed": 1, "params": {}, "references": []})
        recipe = Recipe.from_json(legacy)
        self.assertEqual((recipe.seed, recipe.analysis, recipe.finishing), (1, [], []))

    def test_saved_recipe_carries_the_blocks(self):
        path = self.phase2().save_in(self.tmp / "Recipes", stamp="s")
        data = json.loads(path.read_text())
        self.assertEqual(data["version"], 2)
        self.assertEqual(data["techniques"][1], ["pablo_picasso:tauromaquia", 0.3])
        self.assertEqual(data["verification"]["met"], True)

    def test_unknown_keys_are_rejected(self):
        body = json.loads(sample().to_json())
        body["nope"] = 1
        with self.assertRaises(TypeError):
            Recipe.from_json(json.dumps(body))


if __name__ == "__main__":
    unittest.main()
