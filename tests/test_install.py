import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "scripts" / "install.sh"


class InstallScriptTest(unittest.TestCase):
    def run_install(self, rc_content=None):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        pykrita, kritarc = tmp / "pykrita", tmp / "kritarc"
        if rc_content is not None:
            kritarc.write_text(rc_content)
        env = dict(os.environ, KRITA_PYKRITA_DIR=str(pykrita), KRITA_RC=str(kritarc))
        result = subprocess.run(["bash", str(SCRIPT)], env=env, capture_output=True, text=True)
        return result, pykrita, kritarc

    def test_links_plugin_and_desktop_file(self):
        result, pykrita, _ = self.run_install()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((pykrita / "krita_atelier").resolve(), REPO / "krita_atelier")
        self.assertEqual((pykrita / "krita_atelier.desktop").resolve(), REPO / "krita_atelier.desktop")
        self.assertIn("Restart Krita", result.stdout)

    def test_enables_plugin_in_new_kritarc(self):
        _, _, kritarc = self.run_install()
        self.assertIn("[python]\nenable_krita_atelier=true", kritarc.read_text())

    def test_keeps_existing_python_section_and_other_plugins(self):
        _, _, kritarc = self.run_install("[python]\nenable_ai_diffusion=true\n")
        text = kritarc.read_text()
        self.assertIn("enable_ai_diffusion=true", text)
        self.assertEqual(text.count("[python]"), 1)
        self.assertIn("enable_krita_atelier=true", text)

    def test_is_idempotent(self):
        _, _, kritarc = self.run_install("[python]\nenable_krita_atelier=false\n")
        text = kritarc.read_text()
        self.assertEqual(text.count("enable_krita_atelier="), 1)
        self.assertIn("enable_krita_atelier=true", text)


if __name__ == "__main__":
    unittest.main()
