"""Exercise the POSIX Python handler without installing a Codex profile."""

import fcntl
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from security import python_hooks


class Hook:
    def __init__(self, base: Path) -> None:
        home = base / "private home"
        home.mkdir(mode=0o700)
        self.handler = home / "python_hooks.py"
        shutil.copyfile(python_hooks.__file__, self.handler)
        self.allow = home / "python-projects.txt"
        self.log = home / "calls"
        self.root = base / "work tree"
        self.env = {
            "HOME": str(home),
            "GIT_CEILING_DIRECTORIES": str(base),
            "GIT_CONFIG_NOSYSTEM": "1",
            "PATH": str(self.root / ".venv/bin") + os.pathsep + os.defpath,
            "LOG": str(self.log),
        }
        self.project(self.root)
        self.allow.write_text(f"{self.root}\n")

    def project(self, folder: Path, *, repository: bool = True) -> None:
        folder.mkdir()
        if repository:
            subprocess.run(
                ["/usr/bin/git", "init", "-q"],
                cwd=folder,
                env=self.env,
                timeout=10,
                check=True,
            )
        (folder / "pyproject.toml").touch()
        (folder / "tests").mkdir()
        tools = folder / ".venv/bin"
        tools.mkdir(parents=True)
        for name in ("ruff", "black", "pytest"):
            tool = tools / name
            tool.write_text('#!/bin/sh\nprintf "%s\\n" "$PWD" "$0" "$@" >> "$LOG"\n')
            tool.chmod(0o700)

    def run(self, cwd: Path, **event: object) -> dict[str, str]:
        result = subprocess.run(
            [sys.executable, "-I", self.handler],
            cwd=cwd,
            env=self.env,
            input=json.dumps({"cwd": str(cwd), **event}),
            capture_output=True,
            text=True,
            timeout=15,
            check=True,
        )
        assert not result.stderr
        return json.loads(result.stdout)


@pytest.fixture
def scratch() -> Iterator[Path]:
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(dir=root, prefix=".python-hook-") as folder:
        yield Path(folder)


@pytest.fixture
def hook(scratch: Path) -> Hook:
    return Hook(scratch)


def test_stop_limits_changes_to_the_selected_python_project(hook: Hook) -> None:
    service = hook.root / "service"
    hook.project(service, repository=False)
    with (hook.root / ".git/info/exclude").open("a") as exclusions:
        exclusions.write("\n.venv/\npyproject.toml\n")
    assert not subprocess.check_output(
        ["/usr/bin/git", "status", "--porcelain"], cwd=hook.root, env=hook.env
    )
    assert hook.run(service, hook_event_name="Stop") == {}
    assert not hook.log.exists()

    readme = hook.root / "README.md"
    readme.touch()
    assert hook.run(service, hook_event_name="Stop") == {}
    assert not hook.log.exists()
    readme.unlink()

    (service / "changed.py").touch()
    for folder in (service, hook.root):
        assert hook.run(folder, hook_event_name="Stop") == {}
        assert hook.log.read_text().splitlines() == [
            str(folder),
            str(folder / ".venv/bin/pytest"),
            "--tb=short",
            "-q",
            "--no-header",
            "-x",
            ".",
        ]
        hook.log.unlink()


def test_stop_does_not_cross_a_repository_without_a_manifest(hook: Hook) -> None:
    nested = hook.root / "nested"
    hook.project(nested)
    (nested / "pyproject.toml").unlink()
    hook.allow.write_text(f"{hook.root}\n{nested}\n")
    assert hook.run(nested, hook_event_name="Stop") == {}
    assert not hook.log.exists()
    assert hook.run(hook.root, hook_event_name="Stop") == {}
    assert hook.log.read_text().splitlines()[1] == str(hook.root / ".venv/bin/pytest")


def test_stop_requires_exact_nested_root_and_its_own_pytest(hook: Hook) -> None:
    nested = hook.root / "child project"
    hook.project(nested)
    src = nested / "src"
    src.mkdir()
    assert hook.run(src, hook_event_name="Stop") == {}
    assert not hook.log.exists()

    hook.allow.write_text(f"{hook.root}\n{nested}\n")
    tool = nested / ".venv/bin/pytest"
    assert hook.run(src, hook_event_name="Stop") == {}
    assert hook.log.read_text().splitlines() == [
        str(nested),
        str(tool),
        "--tb=short",
        "-q",
        "--no-header",
        "-x",
        ".",
    ]
    # The parent tool is also on PATH. Neither fallback may run.
    hook.log.unlink()
    tool.unlink()
    assert hook.run(src, hook_event_name="Stop") == {}
    assert not hook.log.exists()


def test_stop_skips_unapproved_worktrees_and_recursive_events(hook: Hook) -> None:
    hook.allow.write_text("")
    assert hook.run(hook.root, hook_event_name="Stop") == {}
    hook.allow.write_text(f"{hook.root}\n")
    assert hook.run(hook.root, hook_event_name="Stop", agent_id="worker") == {}
    assert hook.run(hook.root, hook_event_name="Stop", stop_hook_active=True) == {}
    for key, path in (("GIT_DIR", hook.root / ".git"), ("GIT_WORK_TREE", hook.root)):
        hook.env[key] = str(path)
        assert hook.run(hook.root, hook_event_name="Stop") == {}
        del hook.env[key]
    assert not hook.log.exists()

    tool = hook.root / ".venv/bin/pytest"
    tool.write_text("#!/bin/sh\necho private-output\necho private-error >&2\nexit 7\n")
    assert hook.run(hook.root, hook_event_name="Stop") == {
        "systemMessage": "pytest exited 7. Run it manually for details."
    }


def test_patch_ignores_protected_paths_and_redirected_tools(hook: Hook) -> None:
    target = hook.root / "example.py"
    target.touch()
    protected = hook.root / ".codex"
    protected.mkdir()
    (protected / "example.py").touch()
    files = [".codex/example.py", "example.py"]
    # On case-insensitive volumes also exercise the same protected directory
    # under a second spelling. A different directory is a different test.
    alias = hook.root / ".CoDeX"
    if alias.exists() and alias.samefile(protected):
        files.insert(0, ".CoDeX/example.py")
    patch = "\n".join(f"*** Update File: {file}" for file in files)
    event = {
        "hook_event_name": "PostToolUse",
        "tool_input": {"command": patch},
    }
    success = "Success. Updated the following files:"
    assert hook.run(hook.root, **event, tool_name="Bash", tool_response=success) == {}
    assert (
        hook.run(hook.root, **event, tool_name="apply_patch", tool_response="Failed")
        == {}
    )
    assert not hook.log.exists()

    tools = hook.root / ".venv/bin"
    ruff = tools / "ruff"
    moved = ruff.rename(hook.root.parent / "other-ruff")
    ruff.symlink_to(moved)
    assert (
        hook.run(hook.root, **event, tool_name="apply_patch", tool_response=success)
        == {}
    )
    assert hook.log.read_text().splitlines() == [
        str(hook.root),
        str(tools / "black"),
        "--quiet",
        str(target),
    ]


def test_format_only_successful_edits_to_unshared_files(hook: Hook) -> None:
    normal = hook.root / "local file.py"
    normal.touch()
    outside = hook.root.parent / "outside.py"
    outside.touch()
    (hook.root / "shared.py").hardlink_to(outside)
    patch = "*** Update File: shared.py\n*** Update File: local file.py"
    event = {
        "hook_event_name": "PostToolUse",
        "tool_name": "apply_patch",
        "tool_input": {"command": patch},
    }
    response = {"output": "Success. Updated the following files:", "exit_code": 1}
    assert hook.run(hook.root, **event, tool_response=response) == {}
    assert not hook.log.exists()
    response["exit_code"] = 0
    assert hook.run(hook.root, **event, tool_response=response) == {}
    tools = hook.root / ".venv/bin"
    assert hook.log.read_text().splitlines() == [
        str(hook.root),
        str(tools / "ruff"),
        "check",
        "--fix",
        "--quiet",
        str(normal),
        str(hook.root),
        str(tools / "black"),
        "--quiet",
        str(normal),
    ]


def test_timeout_stops_the_tool_and_its_child(scratch: Path) -> None:
    root = scratch
    tool = root / ".venv/bin/pytest"
    tool.parent.mkdir(parents=True)
    # The shell waits for a child holding a lock. Killing only the shell
    # leaves that lock held, even if the orphan is reparented immediately.
    tool.write_text("""#!/bin/sh
"$1" -I -c '
import fcntl, time
from pathlib import Path
with Path("lock").open("w") as lock:
    fcntl.flock(lock, fcntl.LOCK_EX)
    Path("ready").touch()
    end = time.monotonic() + 10
    while time.monotonic() < end and not Path("stop").exists():
        time.sleep(0.05)
' &
wait
""")
    tool.chmod(0o700)
    end = time.monotonic() + 1.5
    try:
        result = python_hooks.invoke(root, "pytest", [sys.executable], end)
        assert result == "pytest timed out."
        assert (root / "ready").exists()
        with (root / "lock").open("r+") as lock:
            while time.monotonic() < end + 2:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    return
                except BlockingIOError:
                    time.sleep(0.02)
            pytest.fail("Descendant did not release its lock after timeout")
    finally:
        (root / "stop").touch()
