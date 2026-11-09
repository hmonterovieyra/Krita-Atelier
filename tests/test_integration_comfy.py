"""Integration tests against the real Krita AI Diffusion ComfyUI server.

Skipped unless ATELIER_COMFY_IT=1. They use few steps and small sizes to stay fast.
"""
import os
import shutil
import struct
import tempfile
import unittest
import zlib
from pathlib import Path

from krita_atelier.comfyui import workflows as wf
from krita_atelier.comfyui.client import ComfyClient

ENABLED = os.environ.get("ATELIER_COMFY_IT") == "1"
CKPT = os.environ.get("ATELIER_CHECKPOINT", "RealVisXL_V5.0_fp16.safetensors")


def png_size(data):
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    return struct.unpack(">II", data[16:24])


def write_png(path, width, height, pixel):
    raw = b"".join(b"\x00" + bytes(pixel) * width for _ in range(height))
    def chunk(tag, body):
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body))
    data = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
    Path(path).write_bytes(data)


@unittest.skipUnless(ENABLED, "set ATELIER_COMFY_IT=1 to run against the real ComfyUI")
class RealComfyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = ComfyClient()
        cls.tmp = Path(tempfile.mkdtemp())
        cls.sampler = wf.Sampler(CKPT, seed=1, steps=4)
        img, mask = cls.tmp / "it_img.png", cls.tmp / "it_mask.png"
        write_png(img, 512, 512, (120, 90, 60))
        write_png(mask, 512, 512, (255, 255, 255))
        cls.image = cls.client.upload(img, "atelier_it_img.png")
        cls.mask = cls.client.upload(mask, "atelier_it_mask.png")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, True)

    def fetch(self, graph):
        images = self.client.run(graph, timeout=300)
        self.assertEqual(len(images), 1)
        return png_size(self.client.download(images[0]))

    def test_text_to_image(self):
        self.assertEqual(self.fetch(wf.text_to_image(self.sampler, "a red apple", "blurry", 512, 512)), (512, 512))

    def test_text_to_image_with_reference(self):
        graph = wf.text_to_image(self.sampler, "an apple", "blurry", 512, 512,
                                 references=[wf.Reference(self.image, 0.5)])
        self.assertEqual(self.fetch(graph), (512, 512))

    def test_inpaint(self):
        self.assertEqual(self.fetch(wf.inpaint(self.sampler, self.image, self.mask, "grass", "blurry")), (512, 512))

    def test_outpaint(self):
        graph = wf.outpaint(self.sampler, self.image, "a wall", "blurry", right=128)
        self.assertEqual(self.fetch(graph), (640, 512))

    def test_upscale(self):
        self.assertEqual(self.fetch(wf.upscale(self.image, 2)), (1024, 1024))


SMOKE = os.environ.get("ATELIER_TEST_IMAGE",
                       os.path.expanduser("~/Imágenes/IA/gato_perro_cartas.png"))


@unittest.skipUnless(ENABLED and os.path.exists(SMOKE), "needs ATELIER_COMFY_IT and a test image")
class RealSam3Test(unittest.TestCase):
    def test_segments_the_cat_of_the_smoke_scene(self):
        client = ComfyClient()
        name = client.upload(SMOKE, "atelier_it_smoke.png")
        masks = client.run(wf.sam3_detect(name, text="cat"), timeout=300)
        self.assertTrue(masks)
        data = client.download(masks[0])
        self.assertEqual(png_size(data), (1216, 832))
        self.assertGreater(len(data), 500)


@unittest.skipUnless(ENABLED, "set ATELIER_COMFY_IT=1 to run against the real ComfyUI")
class RealThumbnailTest(unittest.TestCase):
    def test_renders_a_thumbnail_once_and_reuses_the_cache(self):
        from krita_atelier import thumbnails
        from krita_atelier.operations.jobs import OperationSettings

        cache = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, cache, True)
        engine = ComfyClient()
        settings = OperationSettings(steps=6, timeout=300)

        def render():
            return thumbnails.thumbnail("a red apple on a table", "oil_impasto", engine,
                                        settings=settings, size=320, steps=6, cache_dir=cache)
        path = render()
        self.assertTrue(path.exists())
        self.assertEqual(png_size(path.read_bytes()), (320, 320))
        self.assertEqual(render(), path)
        self.assertEqual(len(list(cache.glob("*.png"))), 1)


@unittest.skipUnless(ENABLED, "set ATELIER_COMFY_IT=1 to run against the real ComfyUI")
class RealFaceReferenceTest(unittest.TestCase):
    def test_a_portrait_guides_the_plus_face_adapter(self):
        client = ComfyClient()
        sampler = wf.Sampler(CKPT, seed=3, steps=6)
        images = client.run(wf.text_to_image(sampler, "portrait of a woman", "blurry", 512, 512),
                            timeout=300)
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, True)
        path = folder / "face.png"
        path.write_bytes(client.download(images[0]))
        name = client.upload(path, "atelier_it_face.png")
        graph = wf.text_to_image(sampler, "the same woman in a garden", "blurry", 512, 512,
                                 references=[wf.Reference(name, 0.8, face=True)])
        out = client.run(graph, timeout=300)
        self.assertEqual(png_size(client.download(out[0])), (512, 512))


if __name__ == "__main__":
    unittest.main()
