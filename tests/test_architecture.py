"""Architectural guard rails: shared Krita layer helpers live once, UI strings exist in both languages.

These run without Krita: they read the source instead of importing it.
"""
import re
import unittest
from pathlib import Path

from krita_atelier.ui import i18n

REPO = Path(__file__).resolve().parent.parent
PACKAGE = REPO / "krita_atelier"
UI = PACKAGE / "ui"

# `tr("key")`, `tr("key", ...)` and `self._t("key")`, `self._t("key", ...)`; a key built at
# runtime (`self._t("tab_" + key)`) is not static and is skipped.
STATIC_KEY = re.compile(r'(?:self\._t|\btr)\(\s*"([a-z0-9_]+)"\s*[,)]')
HELPERS = ("top_level", "mask_image", "solid", "gray_image")


class SharedHelpersTest(unittest.TestCase):
    def test_krita_layer_helpers_are_defined_once(self):
        definitions = {}
        for path in PACKAGE.rglob("*.py"):
            text = path.read_text(encoding="utf-8")
            for name in HELPERS:
                if re.search(r"(?m)^def %s\(" % name, text):
                    definitions.setdefault(name, []).append(path.relative_to(PACKAGE).as_posix())
        for name in HELPERS:
            self.assertEqual(definitions.get(name), ["workbench/nodes.py"], name)


class UiStringsTest(unittest.TestCase):
    def test_every_statically_referenced_key_exists_in_both_languages(self):
        missing = []
        for path in UI.rglob("*.py"):
            if path.name == "i18n.py":
                continue
            for key in STATIC_KEY.findall(path.read_text(encoding="utf-8")):
                for language in ("en", "es"):
                    if key not in i18n.STRINGS[language]:
                        missing.append(f"{path.name}: {key} ({language})")
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()
