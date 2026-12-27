import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "update_banner_local.py"


def load_module():
    spec = importlib.util.spec_from_file_location("update_banner_local", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class LocalUpdateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.remote = root / "remote.git"
        self.source = root / "source"
        subprocess.run(["git", "init", "--bare", "--initial-branch=main", str(self.remote)], check=True, capture_output=True)
        subprocess.run(["git", "init", "--initial-branch=main", str(self.source)], check=True, capture_output=True)
        (self.source / "scripts").mkdir()
        (self.source / "assets").mkdir()
        (self.source / "assets" / "banner.svg").write_text("old", encoding="utf-8")
        (self.source / "scripts" / "generate_banner.py").write_text(
            'import os, subprocess\nfrom pathlib import Path\ndef main():\n'
            '    Path("assets/banner.svg").write_text(os.environ["TEST_BANNER"])\n'
            '    if os.environ.get("TEST_STAGE_EXTRA"):\n'
            '        Path("extra.txt").write_text("not banner")\n'
            '        subprocess.run(["git", "add", "extra.txt"], check=True)\n',
            encoding="utf-8",
        )
        self.git("add", ".")
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-m", "initial")
        self.git("remote", "add", "origin", str(self.remote))
        self.git("push", "-u", "origin", "main")
        self.env = dict(os.environ, SPOTIFY_CLIENT_ID="id", SPOTIFY_CLIENT_SECRET="secret", SPOTIFY_REFRESH_TOKEN="refresh", TEST_BANNER="new")

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.source, check=True, capture_output=True, text=True).stdout.strip()

    def test_updates_remote_banner_without_touching_local_checkout(self):
        module = load_module()
        self.assertTrue(module.update_banner(str(self.remote), self.env, self.source / "scripts" / "generate_banner.py"))
        result = subprocess.run(["git", "--git-dir", str(self.remote), "show", "main:assets/banner.svg"], check=True, capture_output=True, text=True)
        self.assertEqual(result.stdout, "new")
        self.assertEqual((self.source / "assets" / "banner.svg").read_text(), "old")

    def test_no_change_does_not_create_commit(self):
        module = load_module()
        self.env["TEST_BANNER"] = "old"
        before = subprocess.check_output(["git", "--git-dir", str(self.remote), "rev-parse", "main"], text=True)
        self.assertFalse(module.update_banner(str(self.remote), self.env, self.source / "scripts" / "generate_banner.py"))
        after = subprocess.check_output(["git", "--git-dir", str(self.remote), "rev-parse", "main"], text=True)
        self.assertEqual(before, after)

    def test_missing_credentials_stops_before_touching_remote(self):
        module = load_module()
        del self.env["SPOTIFY_REFRESH_TOKEN"]
        with self.assertRaisesRegex(ValueError, "SPOTIFY_REFRESH_TOKEN"):
            module.update_banner(str(self.remote), self.env)

    def test_other_staged_files_do_not_enter_the_banner_commit(self):
        module = load_module()
        self.env["TEST_STAGE_EXTRA"] = "1"
        module.update_banner(str(self.remote), self.env, self.source / "scripts" / "generate_banner.py")
        files = subprocess.check_output(["git", "--git-dir", str(self.remote), "diff-tree", "--no-commit-id", "--name-only", "-r", "main"], text=True).splitlines()
        self.assertEqual(files, ["assets/banner.svg"])

    def test_git_environment_cannot_redirect_the_checkout(self):
        module = load_module()
        self.env["GIT_DIR"] = "/nonexistent/hostile-git-dir"
        self.assertTrue(module.update_banner(str(self.remote), self.env, self.source / "scripts" / "generate_banner.py"))

    def test_checkout_modules_cannot_shadow_renderer_imports(self):
        module = load_module()
        (self.source / "fractions.py").write_text('raise RuntimeError("untrusted import")\n')
        generator = self.source / "scripts" / "generate_banner.py"
        generator.write_text('import fractions\n' + generator.read_text())
        self.git("add", "fractions.py", "scripts/generate_banner.py")
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-m", "untrusted module")
        self.git("push", "origin", "main")
        self.assertTrue(module.update_banner(str(self.remote), self.env, generator))

    def test_symlinked_banner_output_is_rejected(self):
        module = load_module()
        outside = Path(self.tmp.name) / "outside.txt"
        outside.write_text("safe")
        banner = self.source / "assets" / "banner.svg"
        banner.unlink()
        banner.symlink_to(outside)
        self.git("add", "assets/banner.svg")
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-m", "symlink")
        self.git("push", "origin", "main")
        with self.assertRaises(ValueError):
            module.update_banner(str(self.remote), self.env, self.source / "scripts" / "generate_banner.py")
        self.assertEqual(outside.read_text(), "safe")


if __name__ == "__main__":
    unittest.main()
