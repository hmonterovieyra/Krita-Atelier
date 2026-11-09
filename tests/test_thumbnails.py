"""Technique thumbnails rendered locally for the user's own subject, cached on disk.

Pure Python (no Krita): the caller uploads any references and passes their names, the module builds
the SDXL graph, runs it and keeps the PNG in `~/.cache/krita-atelier/thumbnails/` (outside the
document), keyed by everything that changes the image.
"""
import hashlib
import unittest
from pathlib import Path
from tempfile import mkdtemp
from shutil import rmtree

from krita_atelier import thumbnails

PNG = b"\x89PNG\r\n\x1a\n" + b"thumbnail"


class FakeEngine:
    def __init__(self, fail=False):
        self.graphs, self.ran, self.fail = [], 0, fail

    def upload(self, path, name=None):
        return name

    def run(self, graph, timeout=600, progress=None):
        if self.fail:
            raise RuntimeError("engine failed")
        self.graphs.append(graph)
        self.ran += 1
        return [{"filename": f"thumb-{self.ran}.png"}]

    def download(self, image):
        return PNG + image["filename"].encode()


class CacheKeyTest(unittest.TestCase):
    def test_same_inputs_same_key_and_every_input_changes_it(self):
        base = thumbnails.cache_key("a woman", "oil_impasto", "ck.safetensors", 12, 384)
        self.assertEqual(base, thumbnails.cache_key("a woman", "oil_impasto", "ck.safetensors", 12, 384))
        for changed in (
            thumbnails.cache_key("a man", "oil_impasto", "ck.safetensors", 12, 384),
            thumbnails.cache_key("a woman", "sfumato", "ck.safetensors", 12, 384),
            thumbnails.cache_key("a woman", "oil_impasto", "other.safetensors", 12, 384),
            thumbnails.cache_key("a woman", "oil_impasto", "ck.safetensors", 13, 384),
            thumbnails.cache_key("a woman", "oil_impasto", "ck.safetensors", 12, 512),
            thumbnails.cache_key("a woman", "oil_impasto", "ck.safetensors", 12, 384,
                                 references=[("ref.png", 0.6)]),
        ):
            self.assertNotEqual(base, changed)


class ThumbnailTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(mkdtemp())
        self.addCleanup(rmtree, self.dir, True)
        self.engine = FakeEngine()

    def thumb(self, technique="oil_impasto", **kwargs):
        kwargs.setdefault("size", 384)
        kwargs.setdefault("steps", 12)
        return thumbnails.thumbnail("a woman in a red dress", technique, self.engine,
                                    cache_dir=self.dir, **kwargs)

    def test_renders_once_then_serves_the_cache(self):
        path = self.thumb()
        self.assertTrue(path.exists())
        self.assertEqual(path.parent, self.dir)
        self.assertEqual(self.engine.ran, 1)
        self.assertEqual(self.thumb(), path)
        self.assertEqual(self.engine.ran, 1)  # cache hit: no engine call

    def test_the_graph_carries_the_subject_technique_size_and_seed(self):
        self.thumb()
        graph = self.engine.graphs[0]
        inputs = {node["class_type"]: node["inputs"] for node in graph.values()}
        texts = [node["inputs"]["text"] for node in graph.values()
                 if node["class_type"] == "CLIPTextEncode"]
        self.assertTrue(any("thick oil paint impasto" in text for text in texts), texts)
        self.assertTrue(any("a woman in a red dress" in text for text in texts), texts)
        self.assertEqual((inputs["EmptyLatentImage"]["width"], inputs["EmptyLatentImage"]["height"]),
                         (384, 384))
        self.assertEqual(inputs["KSampler"]["steps"], 12)
        self.assertEqual(inputs["KSampler"]["seed"], thumbnails.SEED)

    def test_references_are_used_and_change_the_cache_entry(self):
        first = self.thumb(references=[("atelier_ref.png", 0.6)])
        graph = self.engine.graphs[0]
        self.assertIn("IPAdapterAdvanced", {node["class_type"] for node in graph.values()})
        second = self.thumb(references=[("atelier_ref.png", 0.9)])
        self.assertNotEqual(first, second)
        self.assertEqual(self.engine.ran, 2)

    def test_techniques_returns_every_thumbnail_with_progress(self):
        seen = []
        out = thumbnails.techniques("a harbour", ["oil_impasto", "sfumato"], self.engine,
                                    cache_dir=self.dir, steps=8, size=320,
                                    on_progress=lambda done, total: seen.append((done, total)))
        self.assertEqual(sorted(out), ["oil_impasto", "sfumato"])
        self.assertTrue(all(path.exists() for path in out.values()))
        self.assertEqual(seen, [(1, 2), (2, 2)])
        self.assertEqual(self.engine.ran, 2)
        thumbnails.techniques("a harbour", ["oil_impasto", "sfumato"], self.engine,
                              cache_dir=self.dir, steps=8, size=320,
                              on_progress=lambda done, total: seen.append((done, total)))
        self.assertEqual(self.engine.ran, 2)  # both cached
        self.assertEqual(seen, [(1, 2), (2, 2), (1, 2), (2, 2)])

    def test_unknown_technique_fails_before_any_engine_call(self):
        with self.assertRaises(KeyError):
            self.thumb(technique="not_a_technique")
        self.assertEqual(self.engine.ran, 0)

    def test_engine_failure_leaves_no_file(self):
        engine = FakeEngine(fail=True)
        with self.assertRaises(RuntimeError):
            thumbnails.thumbnail("a woman", "oil_impasto", engine, cache_dir=self.dir, steps=8)
        self.assertEqual(list(self.dir.glob("*.png")), [])


if __name__ == "__main__":
    unittest.main()
