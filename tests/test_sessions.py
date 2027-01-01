"""Exercise the installed session workflow using disposable homes and local repos."""

import concurrent.futures
import errno
import hashlib
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path, PureWindowsPath
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from skills.save import session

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

    def test_explicit_paths_and_utf8_save(self) -> None:
        helper = [sys.executable, "-I", "-X", "utf8", HELPER]
        self.home = self.base / "München" / ".codex"
        self.env["CODEX_HOME"] = str(self.home)
        store = self.home / "status" / "project"
        task = "café — 紙"
        payload = json.dumps(dict(SAVE, task=task), ensure_ascii=False)
        for mode in ("paths", "save"):
            result = subprocess.run(
                [*helper, mode],
                cwd=self.cwd,
                env=self.env,
                input=(payload + "\r\n").encode("utf-8"),
                capture_output=True,
                check=True,
            )
            paths = [Path(p) for p in result.stdout.decode("utf-8").splitlines()]
            if mode == "paths":
                self.assertEqual(paths, [store])
                self.assertFalse(store.exists())
            else:
                self.assertEqual(
                    paths, [store / self.progress.name, store / self.history.name]
                )
                for path in paths:
                    self.assertIn(task, path.read_text(encoding="utf-8"))

    def test_hooks_require_linux(self) -> None:
        for platform in ("darwin", "win32"):
            with (
                patch.object(sys, "platform", platform),
                patch.object(sys, "argv", [str(HELPER), "hook"]),
                patch.object(os, "umask"),
                self.assertRaisesRegex(ValueError, "require Linux"),
            ):
                session.main()

    def test_windows_status_names(self) -> None:
        base = PureWindowsPath(r"C:\Users\me\.codex\status")
        self.assertTrue(session.windows_path(base / "my-project"))
        for name in (
            "NUL",
            "con.txt",
            "LPT1",
            "project.",
            "project ",
            "file:stream",
            "..",
        ):
            self.assertFalse(session.windows_path(base / name), name)
        for path in (r"\\server\share\home", r"\\?\C:\device", r"C:relative"):
            self.assertFalse(session.windows_path(PureWindowsPath(path)), path)

    def test_windows_git_uses_trusted_path_and_handles_local_origin(self) -> None:
        self.assertEqual(str(session.WINDOWS_GIT), r"C:\Program Files\Git\cmd\git.exe")
        (self.cwd / "git.exe").touch()
        trusted = self.base / "Git" / "cmd" / "git.exe"
        trusted.parent.mkdir(parents=True)
        with (
            patch.object(sys, "platform", "win32"),
            patch.object(session, "WINDOWS_GIT", trusted),
            patch.object(session, "windows_path", return_value=True),
            patch.object(subprocess, "run") as spawn,
        ):
            with self.assertRaisesRegex(ValueError, "Git for Windows"):
                session.identity(self.cwd)
            spawn.assert_not_called()
            trusted.touch()
            spawn.side_effect = [
                SimpleNamespace(stdout=os.fsencode(self.cwd) + b"\r\n"),
                SimpleNamespace(stdout=b"D:\\projects\\sample.git\r\n"),
            ]
            self.assertEqual(session.identity(self.cwd), (self.cwd, "sample", True))
            for invocation in spawn.call_args_list:
                self.assertEqual(invocation.args[0][0], str(trusted))
                self.assertIn("core.fsmonitor=false", invocation.args[0])

    def test_windows_reparse_point_in_home_blocks_writes(self) -> None:
        original = Path.lstat

        def redirected(path: Path) -> os.stat_result | SimpleNamespace:
            if path == self.home:
                return SimpleNamespace(
                    st_mode=stat.S_IFDIR,
                    st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT,
                )
            return original(path)

        with (
            patch.object(sys, "platform", "win32"),
            patch.object(session, "HOME", self.home),
            patch.object(session, "windows_path", return_value=True),
            patch.object(
                session, "identity", return_value=(self.cwd, "project", False)
            ),
            patch.object(Path, "lstat", redirected),
            self.assertRaisesRegex(ValueError, "reparse point"),
        ):
            session.run("save", SAVE.copy(), self.cwd)
        self.assertFalse(self.store.exists())

    def test_windows_lock_releases_on_error_and_rejects_hardlinks(self) -> None:
        self.store.mkdir()
        lock = self.store / ".lock"
        crt = SimpleNamespace(locking=Mock(), LK_LOCK=1, LK_UNLCK=0)
        with (
            patch.object(sys, "platform", "win32"),
            patch.dict(sys.modules, {"msvcrt": crt}),
        ):
            with (
                self.assertRaisesRegex(ValueError, "injected"),
                session.locked(self.store),
            ):
                fd = crt.locking.call_args.args[0]
                self.assertTrue(os.path.samestat(lock.stat(), os.fstat(fd)))
                raise ValueError("injected")
            self.assertEqual(
                crt.locking.call_args_list, [call(fd, 1, 1), call(fd, 0, 1)]
            )
            with self.assertRaises(OSError):
                os.fstat(fd)
            (self.base / "unrelated").hardlink_to(lock)
            with (
                self.assertRaisesRegex(ValueError, "status file"),
                session.locked(self.store),
            ):
                self.fail("accepted aliased lock file")

    def test_paths_refuses_aliased_history_before_manual_review(self) -> None:
        self.call()
        self.history.unlink()
        self.history.hardlink_to(self.progress)
        self.assertEqual(self.call("paths", ok=False), "")
        self.assertTrue(self.history.samefile(self.progress))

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

    def test_checkpoint_closes_synced_files_before_replacement(self) -> None:
        descriptor = None
        replaced = []
        sync = os.fsync
        replace = os.replace

        def observe_sync(fd: int) -> None:
            nonlocal descriptor
            sync(fd)
            descriptor = fd

        def observe_replace(source: Path, target: Path) -> None:
            nonlocal descriptor
            self.assertIsNotNone(descriptor)
            with self.assertRaises(OSError) as closed:
                os.fstat(descriptor)
            self.assertEqual(closed.exception.errno, errno.EBADF)
            descriptor = None
            replace(source, target)
            replaced.append(target.name)

        with (
            patch.dict(os.environ, self.env, clear=True),
            patch.object(session, "HOME", self.home),
            patch.object(sys, "stdout", io.StringIO()),
            patch.object(os, "fsync", observe_sync),
            patch.object(os, "replace", observe_replace),
        ):
            session.run("save", SAVE.copy(), self.cwd)
        self.assertEqual(
            replaced,
            [".pending.json", self.progress.name, self.history.name, "ref-cache.json"],
        )
        self.assertIn("Why: Keep  both", self.progress.read_text(encoding="utf-8"))
        self.assertIn(
            "Phase progress: Journal", self.history.read_text(encoding="utf-8")
        )

    def test_failed_replace_preserves_destination_and_closes_before_cleanup(
        self,
    ) -> None:
        self.store.mkdir()
        self.progress.write_bytes(b"prior checkpoint")
        stream = tempfile.NamedTemporaryFile(dir=self.store, delete=False)
        self.addCleanup(stream.close)
        unlink = Path.unlink

        def observe_cleanup(path: Path, missing_ok: bool = False) -> None:
            self.assertTrue(stream.closed)
            unlink(path, missing_ok=missing_ok)

        with (
            patch.object(tempfile, "NamedTemporaryFile", return_value=stream),
            patch.object(os, "replace", side_effect=PermissionError("injected")),
            patch.object(Path, "unlink", observe_cleanup),
            self.assertRaisesRegex(PermissionError, "injected"),
        ):
            session.write(self.progress, "replacement")
        self.assertEqual(self.progress.read_bytes(), b"prior checkpoint")
        self.assertEqual(list(self.store.iterdir()), [self.progress])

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
        saved = json.loads((self.store / "ref-cache.json").read_text())["snapshot"]
        (sub / "file").write_text("updated")
        self.end()
        captured = self.progress.read_bytes()
        pending = captured.decode().split("\n## Auto-captured\n", 1)[1]
        self.assertEqual(pending.count("<!-- id:"), 1)
        self.assertNotEqual(pending.split("id:")[1][:16], saved)
        self.assertIn("1 untracked", pending)
        self.end()
        self.assertEqual(self.progress.read_bytes(), captured)
        (sub / "second").touch()
        self.end()
        self.assertIn("2 untracked", self.progress.read_text())

    def test_replacement_preserves_legacy_digest(self) -> None:
        # Git reports two rows when a staged deletion has an untracked replacement.
        raw = b"D  README.md\0?? README.md\0"
        path = self.cwd / "README.md"
        path.write_text("replacement")
        info = path.lstat()
        metadata = f"{info.st_mtime_ns}/{info.st_size}".encode()
        legacy = hashlib.sha256(raw + metadata + metadata).hexdigest()[:16]
        with patch.object(session, "git", return_value=raw):
            snapshot = session.snapshot(self.cwd)
        self.assertEqual(snapshot["id"], legacy)
        self.assertIn(
            "1 staged, 0 unstaged, 1 untracked, 0 unmerged, 1 deleted",
            snapshot["summary"],
        )
        self.assertIn(
            "tests 0, docs 1, config 0, source 0, other 0", snapshot["summary"]
        )

    def test_legacy_and_new_observations_are_reviewed_in_order(self) -> None:
        self.execute(["git", "init", "-q"])
        self.start("startup")
        file = self.cwd / "file"
        file.touch()
        metadata = f"{file.stat().st_mtime_ns}/0".encode()
        token = hashlib.sha256(b"?? file\0" + metadata).hexdigest()[:16]
        old = "Git paths — 0 staged, 0 unstaged, 1 untracked. Verify with git status."
        legacy = (
            "\n## Auto-captured\n\n"
            f"### [observation] 2026-01-01 00:00 UTC <!-- id:{token} -->\n{old}\n"
        )
        self.progress.write_text(legacy)
        self.end()
        self.assertEqual(self.progress.read_text(), legacy)
        self.assertIn(old, self.start("resume"))
        (self.cwd / "test_case.py").touch()
        self.end()
        mixed = self.progress.read_text()
        self.assertTrue(mixed.startswith(legacy))
        latest = mixed.rsplit("id:", 1)[1][:16]
        self.assertNotEqual(token, latest)
        context = self.start("compact")
        self.assertIn("By name — tests 1", context)
        self.assertNotIn(old, context)
        self.call(data=dict(SAVE, reviewed=[latest, token]), ok=False)
        self.assertEqual(self.progress.read_text(), mixed)
        unexpected = mixed.replace("tests 1", "tests 1 with notes")
        self.progress.write_text(unexpected)
        reviewed = dict(SAVE, reviewed=[token, latest])
        self.call(data=reviewed, ok=False)
        self.assertEqual(self.progress.read_text(), unexpected)
        self.progress.write_text(mixed)
        self.call(data=reviewed)
        self.assertNotIn("Auto-captured", self.progress.read_text())

    def test_git_summary_at_handoff(self) -> None:
        self.execute(["git", "init", "-q"])
        (self.cwd / "tool.py").touch()
        (self.cwd / "README.md").touch()
        self.execute(["git", "add", "tool.py", "README.md"])
        (self.cwd / "tool.py").write_text("changed")
        (self.cwd / "README.md").unlink()
        (self.cwd / "pyproject.toml").touch()
        (self.cwd / "tests").mkdir()
        (self.cwd / "tests" / "fixture.json").touch()
        # Exercise every unmerged XY code using index stages, without a commit.
        blob = self.execute(["git", "hash-object", "-w", "--stdin"]).strip()
        stages = {
            "DD": "1",
            "AU": "2",
            "UD": "12",
            "UA": "3",
            "DU": "13",
            "AA": "23",
            "UU": "123",
        }
        index = "".join(
            f"100644 {blob} {stage}\t{code}.bin\n"
            for code, numbers in stages.items()
            for stage in numbers
        )
        subprocess.run(
            ["git", "update-index", "--index-info"],
            cwd=self.cwd,
            env=self.env,
            input=index,
            text=True,
            check=True,
        )
        self.end()
        summary = (
            "Git paths — 2 staged, 2 unstaged, 2 untracked, 7 unmerged, 1 deleted. "
            "By name — tests 1, docs 1, config 1, source 1, other 7. Verify with git status."
        )
        captured = self.progress.read_text()
        self.assertIn(summary, captured)
        self.assertIn(summary, self.start("startup"))
        token = captured.split("id:")[1][:16]
        self.call(data=dict(SAVE, reviewed=[token], context="x" * 4096))
        self.end()
        self.assertNotIn("Auto-captured", self.progress.read_text())
        self.assertIn(summary, self.history.read_text())
        for source in ("resume", "compact"):
            context = self.start(source)
            self.assertEqual(context.count(summary), 1)
            self.assertIn("Why: Keep  both histories together.", context)
            self.assertLessEqual(len(context), 4096)

    def test_private_names_and_latest_checkpoint(self) -> None:
        self.execute(["git", "init", "-q"])
        names = (
            "path-sentinel\n## Auto-captured\nwidget.TEST.tsx",
            os.fsdecode(b"path-sentinel-\xff.ps1"),
            "path-sentinel.sh",
            "path-sentinel.ts",
            "docs/path-sentinel.py",
            "path-sentinel.RST",
            "path-sentinel.YML",
            "path-sentinel.bin",
        )
        for name in names:
            path = self.cwd / name
            path.parent.mkdir(exist_ok=True)
            path.write_text("content sentinel")
        self.end()
        auto = self.progress.read_text()
        self.assertIn("tests 1, docs 2, config 1, source 3, other 1", auto)
        pending = self.start("resume")
        self.call(data=dict(SAVE, reviewed=[auto.split("id:")[1][:16]]))
        saved = self.start("compact")
        for text in (
            auto,
            pending,
            saved,
            *(p.read_text() for p in self.store.iterdir()),
        ):
            self.assertNotIn("path-sentinel", text)
            self.assertNotIn("content sentinel", text)
        self.call(data=dict(SAVE, git="Manual status"))
        self.assertIn("Git: Manual status", self.history.read_text())
        self.assertNotIn("Git paths — ", self.start("resume"))
        self.call()
        self.assertIn("Git paths — ", self.start("resume"))
        for name in names:
            (self.cwd / name).unlink()
        self.call()
        self.assertNotIn("Git paths — ", self.start("resume"))
        self.assertIn("Git: Clean working tree", self.history.read_text())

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
        self.execute(["git", "init", "-q"])
        self.call()
        (self.cwd / "test_example.py").touch()
        for event in ("SessionEnd", "SessionStart"):
            hook = config["hooks"][event][0]["hooks"][0]["command"]
            output = self.execute(
                ["/bin/sh", "-c", hook],
                dict(hook_event_name=event, cwd=str(self.cwd), source="startup"),
            )
            if event == "SessionEnd":
                self.assertIn("By name — tests 1", self.progress.read_text())
            else:
                context = json.loads(output)["hookSpecificOutput"]["additionalContext"]
                self.assertIn("Verify resume", context)
                self.assertIn("By name — tests 1", context)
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
