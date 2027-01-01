"""Run guard fixtures, installation checks and Git exclusion checks."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class Security(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=ROOT, prefix=".security-test-")
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.home = self.work / "home with ' spaces"
        self.home.mkdir(mode=0o700)
        for folder in ("plans", "status"):
            (self.home / folder).mkdir()
        self.config = self.home / "config.toml"
        self.original = b'model_reasoning_effort = "medium"\n[tui]\nscreen_reader_detection_done = true'
        self.config.write_bytes(self.original)
        self.env = dict(os.environ, CODEX_HOME=str(self.home), HOME=str(self.home))

    def manage(self, command="install", ok=True):
        result = subprocess.run(
            [ROOT / (command + ".sh"), "--security"], env=self.env, capture_output=True
        )
        self.assertEqual(result.returncode == 0, ok, result.stderr)

    def test_unsafe_directories(self):
        rules = self.home / "rules"
        rules.mkdir(mode=0o700)
        for directory in (self.home, rules):
            directory.chmod(0o775)
            self.manage(ok=False)
            self.assertEqual(self.config.read_bytes(), self.original)
            self.assertEqual(list(rules.iterdir()), [])
            self.assertEqual(directory.stat().st_mode & 0o777, 0o775)
            directory.chmod(0o700)
        self.manage()

    def test_git_exclusions(self):
        self.manage()
        profile = tomllib.loads(self.config.read_text())["permissions"]["personal-dev"]
        rules = profile["filesystem"][":workspace_roots"]
        names = [
            key.removeprefix("**/").replace("*", "sample")
            for key, value in rules.items()
            if value == "deny"
        ]
        names.extend([".ssh/config", ".aws/config", ".gnupg/config"])
        paths = ["fixture/" + name for name in names]
        result = subprocess.run(
            [
                "git",
                "-c",
                "core.excludesFile=/dev/null",
                "check-ignore",
                "--no-index",
                "--stdin",
                "-v",
            ],
            cwd=ROOT,
            input="\n".join(paths),
            text=True,
            capture_output=True,
            check=True,
        )
        matches = {
            line.split("\t")[1]
            for line in result.stdout.splitlines()
            if line.startswith(".gitignore:")
        }
        self.assertEqual(set(paths), matches)

    def test_lifecycle(self):
        self.manage()
        installed = self.config.read_bytes()
        self.manage()
        self.assertEqual(self.config.read_bytes(), installed)
        config = tomllib.loads(installed.decode())
        profile = config["permissions"][config["default_permissions"]]
        fs = profile["filesystem"]
        self.assertEqual(fs[":minimal"], "read")
        self.assertNotIn(":root", fs)
        binary = Path(shutil.which("codex")).resolve(strict=True)
        runtime = binary
        if "/packages/standalone/releases/" in str(binary):
            runtime = binary.parents[2]
        self.assertEqual(fs[str(runtime)], "read")
        self.assertNotIn(str(self.home), fs)
        self.assertNotIn(str(self.home.parent), fs)
        for name in ("plans", "status"):
            self.assertEqual(fs[str(self.home / name)], "write")
        self.assertEqual(fs[":workspace_roots"]["**/.env"], "deny")
        self.assertFalse(profile["network"]["enabled"])
        hook = config["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        event = json.dumps(
            {
                "cwd": str(self.work),
                "tool_name": "Bash",
                "tool_input": {"command": "cat .env"},
            }
        )
        result = subprocess.run(
            ["/bin/sh", "-c", hook],
            input=event,
            text=True,
            capture_output=True,
            check=True,
        )
        self.assertEqual(
            json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"],
            "deny",
        )
        self.config.write_bytes(installed + b"\n[other]\nx=1\n")
        self.manage("uninstall")
        self.manage("uninstall")
        self.assertEqual(self.config.read_bytes(), self.original + b"\n[other]\nx=1\n")
        self.assertFalse((self.home / "codex-extensions-guard.py").exists())
        self.assertFalse((self.home / "rules/codex-extensions.rules").exists())

    def test_daemon_upgrade_with_trust(self):
        packages = self.work / "packages"
        cli = packages / "standalone/releases/v1/bin/codex"
        cli.parent.mkdir(parents=True)
        cli.touch(mode=0o755)
        self.env["PATH"] = str(cli.parent) + os.pathsep + self.env["PATH"]
        self.manage()
        daemon = packages / "app-server-daemon/releases"
        grant = f'"{daemon}" = "read"\n'.encode()
        end = b"# END codex_extensions security\n"
        state = f'\n[hooks.state]\n[hooks.state."{self.config}:pre_tool_use:0:0"]\ntrusted_hash = "fixture"\n'.encode()
        installed = self.config.read_bytes()
        self.assertEqual(installed.count(grant), 1)
        expected = installed.replace(end, state + end, 1)
        old = expected.replace(grant, b"", 1)
        self.config.write_bytes(old)
        # A recorded install proves that the user removed a permission.
        # Refuse the edit, including on a preview and on removal.
        record = self.home / "codex-extensions/security.json"
        original = record.read_bytes()
        for script, args in (
            ("install.sh", ["--upgrade", "--dry-run"]),
            ("install.sh", ["--upgrade"]),
            ("uninstall.sh", ["--security"]),
        ):
            attempt = subprocess.run(
                [ROOT / script, *args], env=self.env, capture_output=True
            )
            self.assertNotEqual(attempt.returncode, 0)
            self.assertEqual(self.config.read_bytes(), old)
            self.assertEqual(record.read_bytes(), original)
        # The actual legacy installer had no receipt.
        record.unlink()
        self.manage()
        self.assertEqual(self.config.read_bytes(), expected)
        self.manage()
        self.assertEqual(self.config.read_bytes(), expected)
        changed = expected.replace(end, b"[unrelated]\nx=1\n" + end)
        self.config.write_bytes(changed)
        self.manage("uninstall", False)
        self.assertEqual(self.config.read_bytes(), changed)
        self.config.write_bytes(expected)
        self.manage("uninstall")
        self.assertEqual(self.config.read_bytes(), self.original)

    def test_conflicts(self):
        for data in (
            b'sandbox_mode="read-only"',
            b"[permissions]",
            b"[hooks]",
            b"broken=",
        ):
            self.config.write_bytes(data)
            self.manage(ok=False)
            self.assertEqual(self.config.read_bytes(), data)
        self.config.write_bytes(self.original)
        path = self.home / "hooks.json"
        path.symlink_to("missing")
        self.manage(ok=False)
        path.unlink()
        self.manage()
        guard = self.home / "codex-extensions-guard.py"
        guard.write_text("changed")
        self.manage("uninstall", False)
        self.assertEqual(guard.read_text(), "changed")

    def test_codex_policy(self):
        self.manage()
        subprocess.run(
            ["codex", "features", "list"],
            env=self.env,
            cwd=self.work,
            check=True,
            stdout=subprocess.DEVNULL,
        )
        for verb in ("commit", "push", "status", "log"):
            result = subprocess.run(
                [
                    "codex",
                    "execpolicy",
                    "check",
                    "-r",
                    self.home / "rules/codex-extensions.rules",
                    "--",
                    "git",
                    verb,
                ],
                env=self.env,
                cwd=self.work,
                check=True,
                stdout=subprocess.PIPE,
            )
            self.assertEqual(
                json.loads(result.stdout).get("decision") == "forbidden",
                verb in ("commit", "push"),
            )

    def assert_guard(self, command, deny=True, tool="Bash"):
        event = {
            "tool_name": tool,
            "tool_input": {"command": command},
            "cwd": str(self.work),
        }
        result = subprocess.run(
            [sys.executable, "-I", ROOT / "security/guard.py"],
            input=json.dumps(event),
            text=True,
            capture_output=True,
            check=True,
        )
        self.assertEqual(result.stderr, "")
        if deny:
            self.assertTrue(result.stdout, command)
            decision = json.loads(result.stdout)["hookSpecificOutput"]
            self.assertEqual(decision["permissionDecision"], "deny")
            self.assertEqual(decision["hookEventName"], "PreToolUse")
            self.assertNotIn("dummy-marker", result.stdout)
        else:
            self.assertEqual(result.stdout, "", command)

    def test_git(self):
        for text in (
            "git commit -m dummy-marker",
            "git push",
            "git status&&git push",
            "env X=y /usr/bin/git -C 'my repo' -c x=y commit",
            "bash -lc 'git push'",
            "git --git-dir=x push",
            "git status\ngit commit",
        ):
            self.assert_guard(text)
        for text in (
            "git log commit",
            "git stash push",
            "git status",
            "git diff --stat",
            "printf '%s' 'git push'",
        ):
            self.assert_guard(text, False)

    def test_sensitive(self):
        (self.work / "alias").symlink_to(".env")
        for text in (
            "cat alias",
            "cat .env.local",
            "cat <.env",
            "cat .aws/config",
            "cat ~/.ssh/config",
            "cat dummy-marker.pem",
            "cat .netrc",
            "cat secrets.json",
            "rg --glob=*.key x",
            "cat .codex/auth.json",
            "cat .env.private",
            "cat '.env",
        ):
            self.assert_guard(text)
        for text in (
            "cat .env.sample .env.example .env.schema",
            "cat secrets_manager.py",
            "rg hello src",
        ):
            self.assert_guard(text, False)

    def test_patch(self):
        for change in (
            "Add File: .env",
            "Update File: .npmrc",
            "Delete File: id_rsa",
            "Update File: a\n*** Move to: .ssh/config",
        ):
            self.assert_guard(
                "*** Begin Patch\n*** " + change + "\n*** End Patch",
                True,
                "apply_patch",
            )
        self.assert_guard(
            "*** Begin Patch\n*** Add File: README.md\n+git push .env\n*** End Patch",
            False,
            "apply_patch",
        )
        self.assert_guard("unrecognized", True, "apply_patch")


if __name__ == "__main__":
    unittest.main()
