"""The settings file: defaults, validation, atomic save and the mapping to operation settings."""
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from krita_atelier import config
from krita_atelier.operations import jobs


class ConfigTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.path = self.dir / "settings.json"

    def write(self, data):
        self.path.write_text(json.dumps(data), encoding="utf-8")

    def test_a_missing_file_means_the_defaults(self):
        loaded = config.load(self.path)
        self.assertEqual(loaded, config.Settings())
        self.assertEqual(loaded.steps, 30)
        self.assertEqual(loaded.checkpoint, jobs.DEFAULT_CHECKPOINT)

    def test_the_defaults_match_the_operation_settings(self):
        defaults, operations = config.Settings(), jobs.OperationSettings()
        self.assertEqual(defaults.checkpoint, operations.checkpoint)
        self.assertEqual(defaults.steps, operations.steps)
        self.assertEqual(defaults.cfg, operations.cfg)
        self.assertEqual(defaults.sampler_name, operations.sampler_name)
        self.assertEqual(defaults.scheduler, operations.scheduler)
        self.assertEqual(defaults.timeout, operations.timeout)

    def test_the_model_is_chosen_by_style_unless_turned_off(self):
        self.assertTrue(config.load(self.path).auto_model)
        self.write({"auto_model": False})
        self.assertFalse(config.load(self.path).auto_model)
        self.write({"auto_model": "no"})
        self.assertTrue(config.load(self.path).auto_model)

    def test_recipes_are_saved_unless_turned_off(self):
        self.assertTrue(config.load(self.path).save_recipes)
        self.assertTrue(config.load(self.path).operation_settings().save_recipes)
        self.write({"save_recipes": False})
        self.assertFalse(config.load(self.path).save_recipes)
        self.assertFalse(config.load(self.path).operation_settings().save_recipes)
        self.write({"save_recipes": "no"})
        self.assertTrue(config.load(self.path).save_recipes)

    def test_the_local_model_starts_with_krita_unless_turned_off(self):
        self.assertTrue(config.load(self.path).start_llm)
        self.write({"start_llm": False})
        self.assertFalse(config.load(self.path).start_llm)
        self.write({"start_llm": 1})
        self.assertTrue(config.load(self.path).start_llm)

    def test_save_and_load_round_trip(self):
        wanted = config.Settings(checkpoint="model.safetensors", auto_model=False, steps=12, cfg=6.5,
                                 sampler_name="euler", scheduler="normal", timeout=900,
                                 server_url="http://127.0.0.1:8190")
        written = config.save(wanted, self.path)
        self.assertEqual(written, self.path)
        self.assertEqual(config.load(self.path), wanted)
        self.assertFalse(self.path.with_name("settings.json.tmp").exists())

    def test_save_creates_the_parent_directory(self):
        target = self.dir / "nested" / "deeper" / "settings.json"
        config.save(config.Settings(steps=5), target)
        self.assertEqual(config.load(target).steps, 5)

    def test_unknown_keys_are_ignored(self):
        self.write({"steps": 9, "invented": True, "server_url": "http://127.0.0.1:8188"})
        self.assertEqual(config.load(self.path).steps, 9)

    def test_a_malformed_file_means_the_defaults(self):
        self.path.write_text("{not json", encoding="utf-8")
        self.assertEqual(config.load(self.path), config.Settings())
        self.path.write_text("[1, 2, 3]", encoding="utf-8")
        self.assertEqual(config.load(self.path), config.Settings())

    def test_out_of_range_numbers_fall_back_to_the_defaults(self):
        self.write({"steps": 5000, "cfg": -3, "timeout": 1})
        loaded = config.load(self.path)
        self.assertEqual((loaded.steps, loaded.cfg, loaded.timeout),
                         (config.Settings().steps, config.Settings().cfg,
                          config.Settings().timeout))

    def test_wrong_types_fall_back_to_the_defaults(self):
        self.write({"steps": "many", "cfg": True, "timeout": None, "checkpoint": 7})
        loaded = config.load(self.path)
        self.assertEqual(loaded.steps, config.Settings().steps)
        self.assertEqual(loaded.cfg, config.Settings().cfg)
        self.assertEqual(loaded.timeout, config.Settings().timeout)
        self.assertEqual(loaded.checkpoint, config.Settings().checkpoint)

    def test_an_unknown_sampler_or_scheduler_keeps_the_default(self):
        self.write({"sampler_name": "made_up", "scheduler": "also_made_up"})
        loaded = config.load(self.path)
        self.assertEqual(loaded.sampler_name, config.Settings().sampler_name)
        self.assertEqual(loaded.scheduler, config.Settings().scheduler)

    def test_a_bad_url_keeps_the_default(self):
        for url in ("ftp://127.0.0.1:8188", "127.0.0.1:8188", "http://127.0.0.1:abc", "", 12):
            self.write({"server_url": url})
            self.assertEqual(config.load(self.path).server_url, config.Settings().server_url, url)

    def test_a_remote_http_url_is_accepted(self):
        self.write({"server_url": "https://gpu.example.com:8188"})
        self.assertEqual(config.load(self.path).server_url, "https://gpu.example.com:8188")

    def test_valid_url(self):
        self.assertTrue(config.valid_url("http://127.0.0.1:8188"))
        self.assertTrue(config.valid_url("https://example.com"))
        for bad in ("", "   ", "example.com", "http://", "http://host:99999", None):
            self.assertFalse(config.valid_url(bad), bad)

    def test_operation_settings_are_built_from_the_file(self):
        settings = config.Settings(steps=7, cfg=4.5, sampler_name="euler", scheduler="simple",
                                   timeout=120, checkpoint="other.safetensors")
        operations = settings.operation_settings()
        self.assertIsInstance(operations, jobs.OperationSettings)
        self.assertEqual((operations.steps, operations.cfg, operations.checkpoint),
                         (7, 4.5, "other.safetensors"))
        sampler = operations.sampler(seed=3)
        self.assertEqual((sampler.sampler_name, sampler.scheduler), ("euler", "simple"))

    def test_the_default_path_follows_xdg_config_home(self):
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.dir)}):
            self.assertEqual(config.path(), self.dir / "krita-atelier" / "settings.json")
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(config.path(),
                             Path.home() / ".config" / "krita-atelier" / "settings.json")


if __name__ == "__main__":
    unittest.main()
