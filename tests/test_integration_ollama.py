"""Real Ollama integration: translation/enhancement and reference analysis with the local model.

Skipped unless ATELIER_OLLAMA_IT=1 (needs the local Ollama server and the model pulled). The
vision part also needs a reference image: ATELIER_TEST_IMAGE, by default the Phase 1 smoke scene.
"""
import json
import os
import time
import unittest
import urllib.request

from krita_atelier.prompting.llm import DEFAULT_MODEL, OllamaClient, enhance_with_llm
from krita_atelier.prompting.enhancer import detect_language
from krita_atelier.vision.analyze import analyze_image, aspects_present

ENABLED = os.environ.get("ATELIER_OLLAMA_IT") == "1"
IMAGE = os.environ.get("ATELIER_TEST_IMAGE",
                       os.path.expanduser("~/Imágenes/IA/gato_perro_cartas.png"))


def loaded_models():
    with urllib.request.urlopen("http://127.0.0.1:11434/api/ps", timeout=5) as response:
        return [m["name"] for m in json.loads(response.read()).get("models", [])]


@unittest.skipUnless(ENABLED, "set ATELIER_OLLAMA_IT=1 to run against the local Ollama")
class OllamaClientTest(unittest.TestCase):
    def test_model_is_available(self):
        self.assertTrue(OllamaClient(timeout=5).available(),
                        f"{DEFAULT_MODEL} is not pulled; run: ollama pull {DEFAULT_MODEL}")


@unittest.skipUnless(ENABLED, "set ATELIER_OLLAMA_IT=1 to run against the local Ollama")
class EnhanceTest(unittest.TestCase):
    def test_spanish_prompt_becomes_english_prompts(self):
        result = enhance_with_llm("un gato naranja durmiendo sobre una mesa de madera", "photo",
                                  client=OllamaClient(timeout=180))
        self.assertTrue(result.positive.lower().startswith("a") or "cat" in result.positive.lower(),
                        result.positive)
        self.assertIn("cat", result.positive.lower(), result.positive)
        self.assertEqual(detect_language(result.positive), "en", result.positive)
        self.assertTrue(result.negative, result.negative)
        self.assertEqual((result.source, result.warnings), ("llm", []))

    def test_the_model_leaves_the_vram_after_the_reply(self):
        enhance_with_llm("un perro en la playa al atardecer", "photo", client=OllamaClient(timeout=180))
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline and loaded_models():
            time.sleep(0.5)
        self.assertEqual(loaded_models(), [])


@unittest.skipUnless(ENABLED and os.path.exists(IMAGE), "needs ATELIER_TEST_IMAGE and Ollama")
class AnalyzeTest(unittest.TestCase):
    def test_reads_the_smoke_scene(self):
        analysis = analyze_image(IMAGE, OllamaClient(timeout=180))
        data = analysis.data
        self.assertEqual(analysis.path, IMAGE)
        self.assertTrue(data["subjects"], data)
        self.assertIn("subjects", aspects_present(data), data)
        self.assertTrue(all(color.startswith("#") and len(color) == 7 for color in data["palette"]),
                        data["palette"])


@unittest.skipUnless(ENABLED, "set ATELIER_OLLAMA_IT=1 to run against the local Ollama")
class NounFidelityTest(unittest.TestCase):
    def test_huron_becomes_ferret_not_monkey(self):
        result = enhance_with_llm("un hurón blanco sentado sobre la mesa", "photo",
                                  client=OllamaClient(timeout=180))
        positive = result.positive.lower()
        self.assertEqual(result.source, "llm")
        self.assertIn("ferret", positive)
        self.assertNotIn("monkey", positive)


@unittest.skipUnless(ENABLED and os.path.exists(IMAGE), "needs ATELIER_TEST_IMAGE and Ollama")
class RealVerdictTest(unittest.TestCase):
    def test_the_cat_is_there_and_the_blue_elephant_is_not(self):
        from krita_atelier.vision.verify import verify_result

        client = OllamaClient(timeout=180)
        cat = verify_result(IMAGE, "a cat on the table", client=client)
        self.assertTrue(cat.met, cat)
        self.assertGreater(cat.confidence, 0.5, cat)
        elephant = verify_result(IMAGE, "a blue elephant in the room", client=client)
        self.assertFalse(elephant.met, elephant)


if __name__ == "__main__":
    unittest.main()