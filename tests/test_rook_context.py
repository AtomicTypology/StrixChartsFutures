"""Startup guard regression tests; no market data or trading tests."""
import contextlib
import importlib.util
import io
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("rook_context", Path(__file__).resolve().parents[1] / "tools/rook_context.py")
ctx = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ctx)
HEAD = "a" * 40


class ContextTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.repo = Path(self.temp.name).resolve()
        self.values = {
            ("rev-parse", "--show-toplevel"): str(self.repo),
            ("remote", "get-url", "origin"): "git@github.com:promptcreative/atomicautomatic-shell.git",
            ("rev-parse", "--abbrev-ref", "HEAD"): "main",
            ("status", "--porcelain", "--untracked-files=no"): "",
            ("rev-parse", "HEAD"): HEAD,
            ("ls-remote", "--heads", "origin", "refs/heads/main"): HEAD + "\trefs/heads/main",
        }

    def verify(self):
        with patch.object(ctx, "git", side_effect=lambda repo, *args: self.values[args]):
            return ctx.verify_checkout(self.repo)

    def test_verified_checkout(self):
        self.assertEqual(self.verify(), HEAD)

    def test_stale_checkout(self):
        self.values[("ls-remote", "--heads", "origin", "refs/heads/main")] = "b"*40 + "\trefs/heads/main"
        with self.assertRaises(ctx.ContextError):
            self.verify()

    def test_wrong_origin(self):
        self.values[("remote", "get-url", "origin")] = "https://github.com/other/atomicautomatic-shell.git"
        with self.assertRaises(ctx.ContextError):
            self.verify()

    def test_dirty_checkout(self):
        self.values[("status", "--porcelain", "--untracked-files=no")] = " M ROOK_MASTER_STATUS.md"
        with self.assertRaises(ctx.ContextError):
            self.verify()

    def test_wrong_branch(self):
        self.values[("rev-parse", "--abbrev-ref", "HEAD")] = "old"
        with self.assertRaises(ctx.ContextError):
            self.verify()

    def test_missing_script(self):
        with self.assertRaises(ctx.ContextError):
            ctx.read_brief(self.repo)

    def brief(self, output, code=0):
        (self.repo / "scripts").mkdir()
        (self.repo / "scripts/session_brief.py").touch()
        with patch.object(ctx.subprocess, "run", return_value=subprocess.CompletedProcess([], code, output, "")):
            return ctx.read_brief(self.repo)

    def test_verified_brief(self):
        self.assertEqual(self.brief(ctx.SUCCESS + "\nGrid\n"), ctx.SUCCESS + "\nGrid")

    def test_stop_even_when_upstream_returns_zero(self):
        with self.assertRaisesRegex(ctx.ContextError, "changed source"):
            self.brief(ctx.STOP + " · Missing or changed source: grid.md\n")

    def test_missing_success_marker(self):
        with self.assertRaises(ctx.ContextError):
            self.brief("historical fallback")

    def test_main_failed_check_is_nonzero(self):
        out = io.StringIO()
        with patch.object(ctx, "locate_shell", side_effect=ctx.ContextError("missing")), contextlib.redirect_stdout(out):
            self.assertEqual(ctx.main(), 1)
        self.assertIn(ctx.STOP, out.getvalue())


if __name__ == "__main__":
    unittest.main()
