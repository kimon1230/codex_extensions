import json
import os
import shutil
import subprocess
import tempfile
import tomllib
import unittest
from pathlib import Path

from security.python_hooks import git_root

ROOT = Path(__file__).resolve().parents[1]


class Extensions(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=ROOT, prefix=".hooks-test-")
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name) / "home with spaces"
        self.cwd = Path(tmp.name) / "repo"
        self.cwd.mkdir()
        self.config = self.home / ".codex/config.toml"
        self.config.parent.mkdir(mode=0o700, parents=True)
        self.config.touch()
        for d in ("plans", "status"):
            (self.config.parent / d).mkdir()
        self.env = dict(
            {k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
            HOME=str(self.home),
            XDG_CONFIG_HOME=str(self.home / ".config"),
            CODEX_HOME=str(self.config.parent),
            GIT_CEILING_DIRECTORIES=tmp.name,
            GIT_CONFIG_NOSYSTEM="1",
        )
        self.execute(["git", "init", "-q"])
        self.install("security")
        self.before = self.config.read_bytes()
        self.install("python-hooks")
        self.allow = self.config.parent / "python-hooks/python-projects.txt"
        self.allow.write_text(str(self.cwd) + "\n")
        self.bin = self.cwd / ".venv/bin"
        self.bin.mkdir(parents=True)
        self.log = self.cwd / "tools.log"
        for name in ("ruff", "black", "pytest"):
            p = self.bin / name
            p.write_text(f'#!/bin/sh\nprintf "%s\\n" "{name} $*" >> tools.log\n')
            p.chmod(0o700)

    def execute(self, args, data=None, ok=True):
        result = subprocess.run(
            args,
            cwd=self.cwd,
            env=self.env,
            input=json.dumps(data),
            text=True,
            capture_output=True,
        )
        self.assertEqual(result.returncode == 0, ok, result.stderr)
        return result.stdout

    def install(self, package, remove=False, ok=True):
        self.execute(
            [ROOT / ("uninstall.sh" if remove else "install.sh"), "--" + package], ok=ok
        )

    def hook(self, patch=None, **overrides):
        kind = "Stop" if patch is None else "PostToolUse"
        command = tomllib.loads(self.config.read_text())["hooks"][kind][0]["hooks"][0][
            "command"
        ]
        event = dict(
            hook_event_name=kind,
            cwd=str(self.cwd),
            tool_name="apply_patch",
            tool_input={"command": patch},
            tool_response="Success. Updated files",
        )
        event.update(overrides)
        return json.loads(self.execute(["/bin/sh", "-c", command], event))

    def test_multiple_and_rename(self):
        for name in ("new file.py", "added.py", "old.py", "delete.py"):
            (self.cwd / name).touch()
        patch = "*** Update File: old.py\n*** Move to: new file.py\n*** Add File: added.py\n*** Delete File: delete.py"
        self.assertEqual(self.hook(patch), {})
        lines = self.log.read_text().splitlines()
        self.assertEqual([s.split()[0] for s in lines], ["ruff", "black"] * 2)
        self.assertTrue(lines[0].endswith("new file.py"))
        self.assertTrue(lines[2].endswith("added.py"))

    def test_formatter_repository_boundary(self):
        for name in ("nested", "package"):
            folder = self.cwd / name
            shutil.copytree(self.bin, folder / ".venv/bin")
            (folder / "main.py").touch()
        nested = self.cwd / "nested"
        self.execute(["git", "init", "-q", str(nested)])
        self.hook("*** Update File: nested/main.py\n*** Update File: package/main.py")
        self.assertFalse((nested / "tools.log").exists())
        lines = (self.cwd / "package/tools.log").read_text().splitlines()
        self.assertEqual([s.split()[0] for s in lines], ["ruff", "black"])
        self.env["GIT_DIR"] = str(self.cwd / ".git")
        self.env["GIT_WORK_TREE"] = str(self.cwd)
        self.hook("*** Update File: nested/main.py")
        self.assertFalse((nested / "tools.log").exists())

    def test_allowlist_only_splits_at_lf(self):
        (self.cwd / "main.py").touch()
        for separator in ("\r", "\u2028"):
            self.allow.write_text(f"{self.cwd}{separator}other\n")
            self.hook("*** Update File: main.py")
            self.assertFalse(self.log.exists())

    def test_rejects_multiline_git_root(self):
        root = self.cwd / "nested\n"
        self.execute(["git", "init", "-q", str(root)])
        self.assertIsNone(git_root(root))

    def test_skips(self):
        (self.cwd / "main.py").touch()
        (self.cwd / "link.py").symlink_to(self.cwd / "main.py")
        self.hook("*** Add File: link.py\n*** Update File: ../external.py")
        patch = "*** Update File: main.py"
        self.hook(patch, tool_response={"success": False})
        self.hook(patch, tool_name="Bash")
        self.hook(patch, agent_id="worker")
        self.hook()
        self.allow.unlink()
        self.hook(patch)
        self.assertFalse(self.log.exists())

    def test_stop_failure_advisory(self):
        (self.cwd / "tests").mkdir()
        (self.cwd / "pyproject.toml").touch()
        (self.bin / "pytest").write_text("#!/bin/sh\nprintf private-output\nexit 1\n")
        self.assertEqual(self.hook(stop_hook_active=True), {})
        feedback = self.hook()
        self.assertEqual(list(feedback), ["systemMessage"])
        self.assertIn("pytest exited 1", feedback["systemMessage"])
        self.assertNotIn("private-output", feedback["systemMessage"])

    def test_project_tools(self):
        for name in ("ruff", "black", "pytest"):
            shutil.copy2(ROOT / ".venv/bin" / name, self.bin / name)
        path = self.cwd / "example.py"
        path.write_text("import os\nx=  5\n")
        (self.cwd / "pyproject.toml").touch()
        self.assertEqual(self.hook("*** Update File: example.py"), {})
        self.assertEqual(path.read_text().strip(), "x = 5")
        tests = self.cwd / "tests"
        tests.mkdir()
        case = tests / "test_example.py"
        case.write_text(
            "from pathlib import Path\ndef test_example():\n"
            "    Path('pytest-ran').write_text('ok')\n"
        )
        self.assertEqual(self.hook(), {})
        self.assertEqual((self.cwd / "pytest-ran").read_text(), "ok")
        case.write_text("def test_example():\n    assert False\n")
        self.assertIn("pytest exited 1", self.hook()["systemMessage"])

    def test_lifecycle(self):
        self.install("python-hooks")
        self.install("security", remove=True, ok=False)
        self.install("python-hooks", remove=True)
        self.assertEqual(self.config.read_bytes(), self.before)
        self.assertTrue(self.allow.exists())
        self.install("python-hooks")
        self.execute(["codex", "features", "list"])

    def test_workflows_and_trust(self):
        self.install("sessions")
        self.install("workflows")
        installed = self.config.read_bytes()
        self.install("workflows")
        self.assertEqual(self.config.read_bytes(), installed)
        self.execute(["codex", "features", "list"])
        skills = self.home / ".agents/skills"
        for name in (
            "critical-review",
            "security-audit",
            "code-review",
            "implement-batch",
        ):
            path = skills / name / "SKILL.md"
            self.assertEqual(
                path.read_bytes(), (ROOT / "skills" / name / "SKILL.md").read_bytes()
            )
            doc = path.read_text()
            self.assertIn(f"name: {name}\n", doc)
            self.assertNotIn("~/.claude", doc)
            if name == "implement-batch":
                for status in (
                    "DONE",
                    "DONE_WITH_CONCERNS",
                    "NEEDS_CONTEXT",
                    "BLOCKED",
                ):
                    self.assertIn(f"STATUS: {status} ", doc)
            else:
                self.assertIn("contract.md", doc)
                path = skills / name / "contract.md"
                self.assertEqual(
                    path.read_bytes(),
                    (ROOT / "skills/review-output-contract.md").read_bytes(),
                )
                contract = path.read_text()
                for fragment in (
                    "scope-and-context",
                    "findings-format",
                    "closing-instruction",
                ):
                    self.assertEqual(contract.count("### " + fragment), 1)

        def record(event):
            key = json.dumps(f"{self.config}:{event}:0:0")
            return f'[hooks.state.{key}]\ntrusted_hash = "fixture"\n'

        marker = "# END codex_extensions security"
        events = (
            "pre_tool_use",
            "session_start",
            "session_end",
            "post_tool_use",
            "stop",
        )
        state = "\n[hooks.state]\n" + "".join(record(e) for e in events)
        self.config.write_text(self.config.read_text().replace(marker, state + marker))
        self.install("security")
        self.install("workflows", remove=True)
        self.install("python-hooks", remove=True)
        self.assertEqual(
            len(tomllib.loads(self.config.read_text())["hooks"]["state"]), 3
        )
        self.install("sessions", remove=True)
        self.install("security", remove=True)
        self.assertEqual(self.config.read_bytes(), b"")

    def test_workflow_references(self) -> None:
        before = self.config.read_bytes()
        self.install("workflows")
        installed = self.config.read_bytes()
        skills = self.home / ".agents/skills"

        def snapshot() -> dict[Path, bytes]:
            return {p: p.read_bytes() for p in skills.rglob("*") if p.is_file()}

        for relative in (
            "code-review/languages.md",
            "security-audit/web.md",
            "security-audit/infrastructure.md",
        ):
            with self.subTest(reference=relative):
                path = skills / relative
                source = (ROOT / "skills" / relative).read_bytes()
                self.assertEqual(path.read_bytes(), source)
                path.write_text("user")
                edited = snapshot()
                for remove in (False, True):
                    self.install("workflows", remove=remove, ok=False)
                    self.assertEqual(self.config.read_bytes(), installed)
                    self.assertEqual(snapshot(), edited)
                path.write_bytes(source)
        self.install("workflows", remove=True)
        self.install("workflows", remove=True)
        self.assertEqual(self.config.read_bytes(), before)
        self.assertFalse(any(skills.iterdir()))

    def test_conflicting_skill(self):
        path = self.home / ".agents/skills/code-review"
        path.mkdir(parents=True)
        (path / "SKILL.md").write_text("user")
        before = self.config.read_bytes()
        self.install("workflows", ok=False)
        self.assertEqual(self.config.read_bytes(), before)
        self.assertEqual((path / "SKILL.md").read_text(), "user")
