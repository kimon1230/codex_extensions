"""Exercise the installed session workflow using disposable homes and local repos."""

import concurrent.futures
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / "skills/save/session.py"
SAVE = {
    "task": "Persistence",
    "next": "Verify resume",
    "entries": [
        {
            "type": "decision",
            "title": "Journal",
            "why": "Keep  both histories together.",
        },
        {"type": "observation", "title": "Test", "what": "Synthetic fixture"},
    ],
}


class Sessions(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=ROOT, prefix=".sessions-")
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.cwd = self.base / "project"
        self.cwd.mkdir()
        self.home = self.base / "user home" / ".codex"
        self.home.mkdir(mode=0o700, parents=True)
        for d in ("plans", "status"):
            (self.home / d).mkdir()
        self.env = dict(
            {k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
            HOME=str(self.home.parent),
            XDG_CONFIG_HOME=str(self.home.parent / ".config"),
            CODEX_HOME=str(self.home),
            GIT_CEILING_DIRECTORIES=str(self.base),
            GIT_CONFIG_NOSYSTEM="1",
        )
        self.store = self.home / "status/project"
        self.progress = self.store / "session-progress.md"
        self.history = self.store / "project-status.md"

    def execute(self, args, payload=None, ok=True):
        p = subprocess.run(
            args,
            env=self.env,
            cwd=self.cwd,
            text=True,
            input=json.dumps(payload),
            capture_output=True,
        )
        self.assertEqual(p.returncode == 0, ok, p.stderr)
        return p.stdout

    def call(self, mode="save", data=SAVE, ok=True):
        return self.execute([sys.executable, "-I", HELPER, mode], data, ok)

    def start(self, source, **extra):
        s = self.call(
            "hook",
            dict(
                hook_event_name="SessionStart",
                source=source,
                cwd=str(self.cwd),
                **extra,
            ),
        )
        return json.loads(s)["hookSpecificOutput"]["additionalContext"] if s else ""

    def end(self):
        self.call("hook", {"hook_event_name": "SessionEnd", "cwd": str(self.cwd)})

    def test_save_resume_compact(self):
        self.assertFalse(self.start("startup", agent_id="worker"))
        self.assertFalse(self.store.exists())
        self.assertFalse(self.start("startup"))
        self.call()
        original = self.progress.read_bytes()
        self.assertIn(b"Why: Keep  both", original)
        self.assertIn(b"No test results", original)
        self.call(data=dict(SAVE, tests="3 tests passed"))
        self.assertTrue(self.progress.read_bytes().startswith(original))
        self.assertEqual(self.history.read_text().count("Phase progress:"), 2)
        self.assertIn("3 tests passed", self.start("resume"))
        self.assertIn("Verify resume", self.start("compact"))
        self.assertEqual(
            json.loads((self.store / "ref-cache.json").read_text())["sessions"], 2
        )
        self.end()
        self.assertNotIn("Auto-captured", self.progress.read_text())

    def test_parallel_and_replay(self):
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            list(
                pool.map(
                    lambda i: self.call(data=dict(SAVE, task=f"job-{i}")), range(6)
                )
            )
        for file in (self.progress, self.history):
            self.assertEqual(file.read_text().count("job-"), 6)
        journal = self.pending()
        self.history.unlink()
        self.start("resume")
        self.assertFalse(journal.exists())
        self.assertEqual(self.history.read_text().count("job-"), 6)

    def pending(self):
        journal = self.store / ".pending.json"
        files = (self.progress, self.history, self.store / "ref-cache.json")
        values = {p.name: p.read_text() for p in files}
        values["before"] = {p.name: None for p in files}
        journal.write_text(json.dumps(values))
        return journal

    def test_history_without_owner_is_not_adopted(self):
        self.call()
        cache = self.store / "ref-cache.json"
        cache.unlink()
        self.cwd = self.base / "other/project"
        self.cwd.mkdir(parents=True)
        start = dict(
            hook_event_name="SessionStart", source="startup", cwd=str(self.cwd)
        )
        for missing in ("cache", "root"):
            if missing == "root":
                cache.write_text("{}")
                self.progress.unlink()
            before = {p: p.read_bytes() for p in self.store.iterdir()}
            for mode, data in (("paths", {}), ("hook", start), ("save", SAVE)):
                with self.subTest(missing=missing, mode=mode):
                    self.assertEqual(self.call(mode, data, ok=False), "")
                    self.assertEqual(
                        before, {p: p.read_bytes() for p in self.store.iterdir()}
                    )

    def test_trailing_newline_root_cannot_access_sibling_history(self):
        self.execute(["git", "init", "-q"])
        self.call()
        before = {p: p.read_bytes() for p in self.store.iterdir()}
        self.cwd = self.base / "project\n"
        self.cwd.mkdir()
        self.execute(["git", "init", "-q"])
        self.assertEqual(self.call("paths", ok=False), "")
        self.call(ok=False)
        self.assertEqual(before, {p: p.read_bytes() for p in self.store.iterdir()})

    def test_paths_recovers_first_save(self):
        self.call()
        journal = self.pending()
        self.history.unlink()
        (self.store / "ref-cache.json").unlink()
        original = self.cwd
        self.cwd = self.base / "other/project"
        self.cwd.mkdir(parents=True)
        self.call("paths", ok=False)
        self.assertTrue(journal.exists())
        self.cwd = original
        self.call("paths")
        self.assertFalse(journal.exists())
        self.assertEqual(self.history.read_text().count("Phase progress:"), 1)

    def test_late_recovery_conflict_preserves_every_file(self):
        self.call()
        prior = self.history.read_bytes()
        self.call(data=dict(SAVE, task="Repeat save"))
        journal = self.pending()
        transaction = json.loads(journal.read_text())
        transaction["before"][self.history.name] = hashlib.sha256(prior).hexdigest()
        journal.write_text(json.dumps(transaction))
        self.progress.unlink()
        self.history.write_bytes(prior + b"new notes")
        before = {p: p.read_bytes() for p in self.store.iterdir()}
        self.call(
            "hook",
            dict(hook_event_name="SessionStart", source="resume", cwd=str(self.cwd)),
            ok=False,
        )
        self.assertEqual(before, {p: p.read_bytes() for p in self.store.iterdir()})
        self.history.unlink()
        self.history.symlink_to(journal)
        self.call("paths", ok=False)
        self.assertFalse(self.progress.exists())
        self.assertTrue(self.history.is_symlink())

    def test_marker_and_reviewed_tail(self):
        self.execute(["git", "init", "-q"])
        self.call(
            data=dict(
                SAVE,
                entries=[
                    dict(type="observation", title="example", what="## Auto-captured")
                ],
            )
        )
        self.call()
        manual = self.progress.read_bytes()
        (self.cwd / "file").touch()
        self.end()
        token = self.progress.read_text().rsplit("id:", 1)[1][:16]
        reviewed = dict(SAVE, reviewed=[token])
        captured = self.progress.read_bytes()
        self.progress.write_bytes(captured + b"manual notes\n")
        self.call(data=reviewed, ok=False)
        self.assertEqual(self.progress.read_bytes(), captured + b"manual notes\n")
        self.progress.write_bytes(captured)
        self.call(data=reviewed)
        self.assertTrue(self.progress.read_bytes().startswith(manual))

    def test_nested_untracked(self):
        self.execute(["git", "init", "-q"])
        sub = self.cwd / "src"
        sub.mkdir()
        (sub / "file").touch()
        self.call()
        (sub / "file").write_text("updated")
        self.end()
        self.assertIn("1 untracked", self.progress.read_text())
        (sub / "second").touch()
        self.end()
        self.assertIn("2 untracked", self.progress.read_text())

    def test_directory_replaced_by_file(self):
        self.execute(["git", "init", "-q"])
        sub = self.cwd / "src"
        sub.mkdir()
        (sub / "file").touch()
        self.execute(["git", "add", "src/file"])
        (sub / "file").unlink()
        sub.rmdir()
        sub.touch()
        self.end()
        self.assertIn("1 staged, 1 unstaged, 1 untracked", self.progress.read_text())

    def test_resume_groups(self):
        self.call()
        self.call(
            data=dict(
                SAVE,
                task="second",
                entries=[dict(type="decision", title="Choice", why="Because")],
            )
        )
        lines = self.start("resume").splitlines()
        choice = next(i for i, line in enumerate(lines) if "[decision] Choice" in line)
        self.assertIn("second", lines[choice - 1])
        self.assertEqual(lines[choice + 1], "Why: Because")
        self.assertLess(
            choice, next(i for i, line in enumerate(lines) if "Journal" in line)
        )

    def test_invalid_inputs(self):
        self.call(
            data=dict(
                SAVE, entries=[{"type": "decision", "title": "Missing rationale"}]
            ),
            ok=False,
        )
        self.assertFalse(self.progress.exists())
        other = self.base / "untouched"
        other.write_text("prior")
        self.progress.symlink_to(other)
        self.call(ok=False)
        self.assertEqual(other.read_text(), "prior")
        self.progress.unlink()
        self.store.rmdir()
        self.store.symlink_to(self.base)
        self.call(ok=False)

    def test_git_capture_and_review(self):
        self.execute(["git", "init", "-q"])
        self.end()
        self.assertFalse(self.progress.exists())
        path = self.cwd / "work.txt"
        path.write_text("never include content")
        self.end()
        captured = self.progress.read_text()
        self.assertIn("1 untracked", captured)
        self.assertNotIn("never include", captured)
        self.end()
        self.assertEqual(self.progress.read_text(), captured)
        self.call(ok=False)
        token = captured.split("id:")[1][:16]
        self.call(data=dict(SAVE, reviewed=[token]))
        before = self.progress.read_text()
        self.assertNotIn("Auto-captured", before)
        self.end()
        self.assertEqual(self.progress.read_text(), before)
        self.execute(["git", "add", "work.txt"])
        path.write_text("changed")
        self.end()
        self.assertIn("1 staged, 1 unstaged", self.progress.read_text())

    def test_remote_and_collision(self):
        for name in ("one", "two"):
            self.cwd = self.base / name
            self.cwd.mkdir()
            self.execute(["git", "init", "-q"])
            self.execute(
                ["git", "remote", "add", "origin", "git@example.invalid:org/sample.git"]
            )
            if name == "one":
                self.assertEqual(Path(self.call("paths").strip()).name, "sample")
            else:
                self.call("paths", ok=False)
            self.call(ok=name == "one")

    def test_install_lifecycle(self):
        cfg = self.home / "config.toml"
        cfg.touch()
        install = ROOT / "install.sh"
        remove = ROOT / "uninstall.sh"
        self.execute([install, "--security"])
        before = cfg.read_bytes()
        self.execute([install, "--sessions"])
        installed = cfg.read_bytes()
        self.execute([install, "--sessions"])
        self.assertEqual(cfg.read_bytes(), installed)
        self.execute([remove, "--security"], ok=False)
        skill = self.home.parent / ".agents/skills/save"
        config = tomllib.loads(installed.decode())
        self.assertEqual(
            config["permissions"]["personal-dev"]["filesystem"][str(skill)]["."], "read"
        )
        self.assertTrue((skill / "SKILL.md").is_file())
        self.execute(["codex", "features", "list"])
        self.call()
        for event in ("SessionStart", "SessionEnd"):
            hook = config["hooks"][event][0]["hooks"][0]["command"]
            output = self.execute(
                ["/bin/sh", "-c", hook],
                dict(hook_event_name=event, cwd=str(self.cwd), source="startup"),
            )
            if event == "SessionStart":
                self.assertIn("Verify resume", output)
        self.execute([remove, "--sessions"])
        self.assertEqual(cfg.read_bytes(), before)
        self.assertFalse(skill.exists())
        self.assertTrue(self.history.exists())
        self.execute([remove, "--security"])
        self.assertEqual(cfg.read_bytes(), b"")

    def test_hook_trust_and_conflicts(self):
        cfg = self.home / "config.toml"
        cfg.touch()
        install = ROOT / "install.sh"
        remove = ROOT / "uninstall.sh"
        self.execute([install, "--security"])
        marker = "# END codex_extensions security"

        def record(event):
            key = json.dumps(f"{cfg}:{event}:0:0")
            return f'[hooks.state.{key}]\ntrusted_hash = "fixture"\n'

        cfg.write_text(
            cfg.read_text().replace(
                marker, "\n[hooks.state]\n" + record("pre_tool_use") + marker
            )
        )
        self.execute([install, "--sessions"])
        cfg.write_text(
            cfg.read_text().replace(
                marker, record("session_start") + record("session_end") + marker
            )
        )
        self.execute([install, "--security"])
        self.execute([remove, "--sessions"])
        self.assertEqual(len(tomllib.loads(cfg.read_text())["hooks"]["state"]), 1)
        self.execute([remove, "--security"])
        self.assertEqual(cfg.read_bytes(), b"")

    def test_bound_context(self):
        self.call(data=dict(SAVE, context="x" * 4096))
        context = self.start("compact")
        self.assertLessEqual(len(context), 4096)
        self.assertIn("Verify resume", context)


if __name__ == "__main__":
    unittest.main()
