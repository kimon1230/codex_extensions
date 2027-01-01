"""Exercise hook trust changes in a disposable Codex home."""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
END = "# END codex_extensions security"


class Trust(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(dir=ROOT, prefix=".trust-")
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        home = base / ".codex"
        home.mkdir(mode=0o700)
        for name in ("plans", "status"):
            (home / name).mkdir(parents=True)
        (base / "codex").touch(mode=0o755)
        self.env = dict(
            os.environ,
            PATH=str(base) + os.pathsep + os.environ["PATH"],
            HOME=str(base),
            CODEX_HOME=str(home),
        )
        self.cfg = home / "config.toml"
        self.cfg.touch()
        self.manage("security")

    def manage(self, kind: str, remove: bool = False, ok: bool = True) -> None:
        script = ROOT / ("uninstall.sh" if remove else "install.sh")
        result = subprocess.run(
            [script, "--" + kind], env=self.env, capture_output=True
        )
        self.assertEqual(result.returncode == 0, ok, result.stderr)
        if not ok:
            self.assertIn(b"Review manually", result.stderr)

    def test_unsafe_install_destinations(self) -> None:
        before = self.cfg.read_bytes()
        hooks = self.cfg.parent / "python-hooks"
        hooks.mkdir()
        hooks.chmod(0o777)
        self.manage("python-hooks", ok=False)
        self.assertEqual(list(hooks.iterdir()), [])
        skills = self.cfg.parent.parent / ".agents/skills"
        skills.mkdir(parents=True)
        skills.parent.chmod(0o700)
        skills.chmod(0o775)
        for kind in ("sessions", "workflows"):
            self.manage(kind, ok=False)
        self.assertEqual(list(skills.iterdir()), [])
        self.assertEqual(self.cfg.read_bytes(), before)

    def record(self, event: str) -> str:
        key = json.dumps(f"{self.cfg}:{event}:0:0", ensure_ascii=False)
        return f'[hooks.state.{key}]\ntrusted_hash = "fixture"\n'

    def state(self, records: str) -> None:
        self.cfg.write_text(
            self.cfg.read_text().replace(END, "\n[hooks.state]\n" + records + END)
        )

    def test_optional_only_then_empty(self) -> None:
        self.manage("python-hooks")
        self.manage("sessions")
        self.state(self.record("session_end") + self.record("stop"))
        self.manage("security")
        self.manage("sessions", remove=True)
        self.assertIn(self.record("stop"), self.cfg.read_text())
        self.assertNotIn(self.record("session_end"), self.cfg.read_text())
        self.manage("python-hooks", remove=True)
        self.assertIn("[hooks.state]\n" + END, self.cfg.read_text())
        self.manage("security")
        self.manage("security", remove=True)
        self.assertEqual(self.cfg.read_bytes(), b"")

    def snapshot(self) -> dict[Path, bytes]:
        return {
            p: p.read_bytes() for p in self.cfg.parent.parent.rglob("*") if p.is_file()
        }

    def test_unknown_field(self) -> None:
        self.manage("sessions")
        self.state(
            self.record("session_start") + self.record("session_end") + "extra = 1\n"
        )
        before = self.snapshot()
        self.manage("sessions", remove=True, ok=False)
        self.assertEqual(self.snapshot(), before)

    def test_unrecognized_layout(self) -> None:
        self.manage("python-hooks")
        self.state(self.record("post_tool_use").replace(" = ", "="))
        before = self.snapshot()
        self.manage("python-hooks", remove=True, ok=False)
        self.assertEqual(self.snapshot(), before)

    def test_unrecognized_security_record(self) -> None:
        self.state(self.record("pre_tool_use").replace('"fixture"', "true"))
        before = self.snapshot()
        self.manage("security", remove=True, ok=False)
        self.assertEqual(self.snapshot(), before)
