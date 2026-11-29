import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "scripts" / "install.sh"


class InstallScriptTest(unittest.TestCase):
    @staticmethod
    def run_script_in(env, *args):
        return subprocess.run(["bash", str(SCRIPT), *args], env=env, capture_output=True, text=True)

    def run_script(self, *args, rc_content=None):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        pykrita, kritarc = tmp / "pykrita", tmp / "kritarc"
        if rc_content is not None:
            kritarc.write_text(rc_content)
        env = dict(os.environ, KRITA_PYKRITA_DIR=str(pykrita), KRITA_RC=str(kritarc))
        return self.run_script_in(env, *args), pykrita, kritarc

    def run_install(self, rc_content=None):
        return self.run_script(rc_content=rc_content)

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

    def test_uninstall_removes_the_links_and_disables_the_plugin(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        pykrita, kritarc = tmp / "pykrita", tmp / "kritarc"
        env = dict(os.environ, KRITA_PYKRITA_DIR=str(pykrita), KRITA_RC=str(kritarc))
        self.assertEqual(self.run_script_in(env).returncode, 0)
        self.assertTrue((pykrita / "krita_atelier").is_symlink())
        result = self.run_script_in(env, "--uninstall")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("uninstalled", result.stdout)
        self.assertFalse((pykrita / "krita_atelier").exists())
        self.assertFalse((pykrita / "krita_atelier.desktop").exists())
        self.assertTrue((REPO / "krita_atelier" / "__init__.py").is_file())

    def test_uninstall_disables_only_this_plugin_and_keeps_the_others(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        kritarc = tmp / "kritarc"
        kritarc.write_text("[python]\nenable_ai_diffusion=true\nenable_krita_atelier=true\n")
        env = dict(os.environ, KRITA_PYKRITA_DIR=str(tmp / "pykrita"), KRITA_RC=str(kritarc))
        result = self.run_script_in(env, "--uninstall")
        self.assertEqual(result.returncode, 0, result.stderr)
        text = kritarc.read_text()
        self.assertIn("enable_ai_diffusion=true", text)
        self.assertIn("enable_krita_atelier=false", text)

    def test_uninstall_without_an_install_succeeds(self):
        result, pykrita, _ = self.run_script("--uninstall")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(pykrita.exists())

    def test_an_unknown_option_is_rejected_with_the_usage(self):
        result, _, _ = self.run_script("--wat")
        self.assertEqual(result.returncode, 2)
        self.assertIn("unknown option", result.stderr)
        self.assertIn("Usage:", result.stderr)

    def test_help_documents_the_uninstall_option(self):
        result, _, _ = self.run_script("--help")
        self.assertEqual(result.returncode, 0)
        self.assertIn("--uninstall", result.stdout)


if __name__ == "__main__":
    unittest.main()
