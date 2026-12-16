"""Exercise actual isolated Codex registration and interrupted activation; no turns."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent


@unittest.skipUnless(shutil.which("codex"), "Requires the Codex CLI, without a model call")
class Installation(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="Token Mods install café ")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.home = self.base / "codex"
        self.home.mkdir()
        self.dest = self.base / "marketplace"
        self.source = self.base / "source"
        shutil.copytree(ROOT, self.source, ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc"))
        self.env = {**os.environ, "CODEX_HOME": str(self.home), "PYTHONDONTWRITEBYTECODE": "1",
                    "TOKEN_MODS_DIR": str(self.base / "records"), "PYTHONUTF8": "1"}
        self.env.pop("TOKEN_MODS_PLUGIN_DIR", None)

    def run_cli(self, *args, code=None, ok=True):
        command = [sys.executable, "-B", "-c", code] if code else [sys.executable, "-B", *args]
        result = subprocess.run(command, cwd=self.source, env=self.env, capture_output=True,
                                encoding="utf-8", timeout=120)
        if ok and result.returncode:
            self.fail(result.stdout + result.stderr)
        return result

    def install(self):
        return self.run_cli("setup_port.py", "--stdlib-only", "--destination", str(self.dest))

    def selected(self):
        manifest = json.loads((self.dest / ".agents/plugins/marketplace.json").read_text(encoding="utf-8"))
        return self.dest / manifest["plugins"][0]["source"]["path"]

    def upgrade_source(self):
        with (self.source / "plugins/token-mods/store.py").open("a", encoding="utf-8") as stream:
            stream.write("\n# Isolated upgrade fixture.\n")

    def test_upgrade_repeat_and_launcher_preserve_prior_version_and_settings(self):
        self.install()
        old = self.selected()
        old_bytes = (old / "store.py").read_bytes()
        self.run_cli("easy-start/install.py", "--destination", str(self.base / "easy-start"), "--no-path")
        self.run_cli(code="from install_state import guarded_plugin; guarded_plugin({'enabled':True},{'enabled':False})")
        with (self.home / "config.toml").open("a", encoding="utf-8") as stream:
            stream.write('\n[unrelated]\nkeep = "owner setting"\n')
        self.upgrade_source()
        self.install()
        new = self.selected()
        self.assertNotEqual(old, new)
        self.assertEqual((old / "store.py").read_bytes(), old_bytes)
        self.install()
        self.assertEqual(self.selected(), new)
        config = (self.home / "config.toml").read_text(encoding="utf-8")
        self.assertIn('keep = "owner setting"', config)
        self.assertIn("enabled = false", config)
        script = self.base / "easy-start/tokenmods.py"
        self.env["TOKEN_MODS_MARKETPLACE_DIR"] = str(self.dest)
        result = self.run_cli(str(script), "status", "--everywhere", "--json")
        self.assertFalse(json.loads(result.stdout)["automatic_notes"])
        launcher = self.base / "bin" / ("tokenmods.cmd" if os.name == "nt" else "tokenmods")
        launched = subprocess.run([str(launcher), "status", "--everywhere", "--json"], shell=os.name == "nt",
                                 env=self.env, capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(launched.returncode, 0, launched.stderr)
        self.assertIn("TOKEN_MODS_MARKETPLACE_DIR", launcher.read_text(encoding="utf-8"))

    def test_failure_after_plugin_activation_restores_previous_selection(self):
        self.install()
        old = self.selected()
        self.upgrade_source()
        code = ("import setup_port; original=setup_port.cli\n"
                "def fail(*args):\n"
                "    result=original(*args)\n"
                "    if args[:2]==('plugin','add') and not getattr(fail,'done',False):\n"
                "        fail.done=True; raise RuntimeError('Injected failure after host activation')\n"
                "    return result\n"
                "setup_port.cli=fail\n"
                f"from deployment import install; install(setup_port.ROOT,__import__('pathlib').Path({str(self.dest)!r}),True)\n")
        result = self.run_cli(code=code, ok=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.selected(), old)
        journal = json.loads((self.dest / "installation-journal.json").read_text(encoding="utf-8"))
        self.assertEqual(journal["phase"], "rolled-back")

    def test_first_install_failure_removes_only_owned_registration(self):
        (self.home / "config.toml").write_text('[unrelated]\nkeep="yes"\n', encoding="utf-8")
        code = ("import setup_port; original=setup_port.cli\n"
                "def fail(*args):\n"
                "    if args[:2]==('plugin','add'): raise RuntimeError('Injected failure before plugin add')\n"
                "    return original(*args)\n"
                "setup_port.cli=fail\n"
                f"from deployment import install; install(setup_port.ROOT,__import__('pathlib').Path({str(self.dest)!r}),True)\n")
        result = self.run_cli(code=code, ok=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.dest / ".agents/plugins/marketplace.json").exists())
        self.assertIn('keep="yes"', (self.home / "config.toml").read_text(encoding="utf-8"))
        self.assertTrue(list((self.dest / "versions").iterdir()))

    def test_recover_crash_between_manifest_write_and_next_journal(self):
        self.install()
        old = self.selected()
        self.upgrade_source()
        code = ("import deployment,setup_port; original=deployment.atomic_write\n"
                "def crash(path,value):\n"
                "    original(path,value)\n"
                "    if path.name=='marketplace.json': raise SystemExit('Injected crash after selection')\n"
                "deployment.atomic_write=crash\n"
                f"deployment.install(setup_port.ROOT,__import__('pathlib').Path({str(self.dest)!r}),True)\n")
        self.assertNotEqual(self.run_cli(code=code, ok=False).returncode, 0)
        self.assertNotEqual(self.selected(), old)
        self.run_cli("setup_port.py", "--recover", "--destination", str(self.dest))
        self.assertEqual(self.selected(), old)

    def test_concurrent_owner_change_stops_compensation(self):
        self.install()
        self.upgrade_source()
        code = ("import setup_port; original=setup_port.cli\n"
                "def fail(*args):\n"
                "    result=original(*args)\n"
                "    if args[:2]==('plugin','add'):\n"
                "        from install_state import guarded_plugin\n"
                "        guarded_plugin({'enabled':True},{'enabled':False})\n"
                "        raise RuntimeError('Injected concurrent owner choice')\n"
                "    return result\n"
                "setup_port.cli=fail\n"
                f"from deployment import install; install(setup_port.ROOT,__import__('pathlib').Path({str(self.dest)!r}),True)\n")
        result = self.run_cli(code=code, ok=False)
        self.assertNotEqual(result.returncode, 0)
        journal = json.loads((self.dest / "installation-journal.json").read_text(encoding="utf-8"))
        self.assertEqual(journal["phase"], "recovery-required")
        self.assertIn("enabled = false", (self.home / "config.toml").read_text(encoding="utf-8"))

    def test_custom_relative_destination_and_unregister_keep_records(self):
        # Install outside the source tree using a relative path from its parent.
        self.dest = self.base / 'isolated install' / 'custom-market'
        self.run_cli('install.py', '--stdlib-only', '--no-path', '--destination', '../isolated install/custom-market')
        source = self.selected()
        launcher = self.dest.parent/'bin'/('tokenmods.cmd' if os.name == 'nt' else 'tokenmods')
        launched = subprocess.run([str(launcher), 'status', '--everywhere', '--json'], shell=os.name == 'nt',
                                 env=self.env, capture_output=True, encoding='utf-8', timeout=30)
        self.assertEqual(launched.returncode, 0, launched.stderr)
        marker = self.base/'records'/'keep.txt'
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text('Captured work stays available.', encoding='utf-8')
        self.run_cli('install.py', '--uninstall', '--no-path', '--destination', str(self.dest))
        self.assertTrue((source/'tools_api.py').exists())
        self.assertEqual(marker.read_text(encoding='utf-8'), 'Captured work stays available.')

    def test_preparation_owner_change_does_not_enable_plugin(self):
        self.install()
        self.upgrade_source()
        code = ("import deployment,setup_port; original=deployment.stage\n"
                "def changed(*args):\n"
                "    result=original(*args)\n"
                "    from install_state import guarded_plugin\n"
                "    guarded_plugin({'enabled':True},{'enabled':False})\n"
                "    return result\n"
                "deployment.stage=changed\n"
                f"deployment.install(setup_port.ROOT,__import__('pathlib').Path({str(self.dest)!r}),True)\n")
        before = self.selected()
        self.assertNotEqual(self.run_cli(code=code, ok=False).returncode, 0)
        self.assertEqual(self.selected(), before)
        self.assertIn('enabled = false', (self.home/'config.toml').read_text(encoding='utf-8'))

    def test_repeat_repairs_missing_registration(self):
        self.install()
        self.run_cli('setup_port.py', '--uninstall', '--destination', str(self.dest))
        self.install()
        result = self.run_cli(code="from setup_port import cli; print(cli('plugin','list','--json'))")
        self.assertIn('"installed": true', result.stdout)

    def test_preparation_failure_is_journaled_and_retryable(self):
        code = ("import deployment,setup_port\n"
                "def fail(*args): raise OSError('Injected preparation failure')\n"
                "deployment.stage=fail\n"
                f"deployment.install(setup_port.ROOT,__import__('pathlib').Path({str(self.dest)!r}),True)\n")
        self.assertNotEqual(self.run_cli(code=code, ok=False).returncode, 0)
        record = json.loads((self.dest/'installation-journal.json').read_text(encoding='utf-8'))
        self.assertEqual(record['phase'], 'preparation-failed')
        self.assertFalse((self.dest/'.agents/plugins/marketplace.json').exists())
        self.install()

    def test_retry_keeps_incomplete_stage_and_marks_selected_version(self):
        key = self.run_cli(code='from deployment import identity; from setup_port import ROOT; print(identity(ROOT,True))').stdout.strip()
        incomplete = self.dest/'versions'/key
        incomplete.mkdir(parents=True)
        retained = incomplete/'retain.txt'
        retained.write_text('Keep failed preparation evidence.', encoding='utf-8')
        self.install()
        selected = self.selected().parents[1]
        self.assertNotEqual(selected, incomplete)
        self.assertTrue((selected/'complete.json').is_file())
        self.assertFalse((incomplete/'complete.json').exists())
        self.assertEqual(retained.read_text(encoding='utf-8'), 'Keep failed preparation evidence.')
        self.install()
        self.assertEqual(self.selected().parents[1], selected)


if __name__ == "__main__":
    unittest.main(verbosity=2)
