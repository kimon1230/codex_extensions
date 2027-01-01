"""Nonblocking Linux hooks for explicitly enabled Python repositories."""

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

ALLOW = Path(__file__).with_name("python-projects.txt")


def git(cwd: Path, *args: str) -> bytes:
    return subprocess.run(
        ["/usr/bin/git", "--no-optional-locks", "-c", "core.fsmonitor=false", *args],
        cwd=cwd,
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=4,
    ).stdout


def git_root(cwd: Path) -> Path | None:
    raw = git(cwd, "rev-parse", "--show-toplevel").removesuffix(b"\n")
    if b"\n" in raw or b"\r" in raw:
        return None
    return Path(os.fsdecode(raw))


def targets(command: str) -> list[str]:
    paths = []
    updating = False
    for line in command.split("\n"):
        if line.startswith(("*** Add File: ", "*** Update File: ")):
            paths.append(line.partition(": ")[2])
            updating = line.startswith("*** Update File: ")
        elif updating and line.startswith("*** Move to: "):
            paths[-1] = line.partition(": ")[2]
            updating = False
        else:
            updating = False
    return list(dict.fromkeys(paths))


def safe_file(path: Path, root: Path) -> bool:
    return (
        path.is_relative_to(root)
        and path.is_file()
        and path.resolve() == path
        and path.stat().st_nlink == 1
    )


def project(start: Path, root: Path, tests: bool) -> Path | None:
    for folder in (start, *start.parents):
        if not folder.is_relative_to(root):
            break
        if tests and not any(
            (folder / n).is_file() for n in ("pyproject.toml", "setup.py", "setup.cfg")
        ):
            continue
        if (folder / ".venv").is_dir():
            return folder
        if tests:
            break
    return None


def invoke(folder: Path, tool: str, args: list[str], end: float) -> str | None:
    binary = folder / ".venv/bin" / tool
    if not safe_file(binary, folder) or not os.access(binary, os.X_OK):
        return None
    remaining = end - time.monotonic()
    if remaining <= 0:
        return "Hook time budget exhausted."
    with subprocess.Popen(
        [str(binary), *args],
        cwd=folder,
        start_new_session=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ) as p:
        try:
            code = p.wait(timeout=remaining)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)
            return f"{tool} timed out."
    if code:
        return f"{tool} exited {code}. Run it manually for details."
    return None


def run(event: dict) -> list[str]:
    kind = event.get("hook_event_name")
    if (
        event.get("agent_id")
        or "GIT_DIR" in os.environ
        or "GIT_WORK_TREE" in os.environ
        or kind not in ("PostToolUse", "Stop")
        or event.get("stop_hook_active")
    ):
        return []
    cwd = Path(event["cwd"])
    if not cwd.is_absolute() or not ALLOW.is_file() or ALLOW.is_symlink():
        return []
    cwd = cwd.resolve(strict=True)
    roots = [
        Path(s)
        for s in os.fsdecode(ALLOW.read_bytes()).split("\n")
        if s.startswith("/") and cwd.is_relative_to(s)
    ]
    if not roots:
        return []
    root = git_root(cwd)
    if root is None or root not in roots or root.resolve() != root:
        return []
    errors = []
    if kind == "Stop":
        folder = project(cwd, root, True)
        if not folder or not any(
            (folder / n).is_dir() and not (folder / n).is_symlink()
            for n in ("tests", "test")
        ):
            return []
        if git(
            folder, "status", "--porcelain=v1", "--untracked-files=normal", "--", "."
        ):
            result = invoke(
                folder,
                "pytest",
                ["--tb=short", "-q", "--no-header", "-x", "."],
                time.monotonic() + 110,
            )
            if result:
                errors.append(result)
        return errors
    if event.get("tool_name") != "apply_patch":
        return []
    response = event.get("tool_response")
    if isinstance(response, dict):
        if (
            response.get("success") is False
            or response.get("exit_code", 0) != 0
            or response.get("error")
        ):
            return []
        response = response.get("output", response.get("success"))
    if response is not True and not (
        isinstance(response, str) and response.lstrip().startswith("Success.")
    ):
        return []
    end = time.monotonic() + 23
    for name in targets(event["tool_input"]["command"]):
        path = cwd / name
        if path.suffix != ".py" or not safe_file(path, root):
            continue
        if {".git", ".venv", ".codex", ".agents"}.intersection(
            path.relative_to(root).parts
        ):
            continue
        if path.parent != cwd and git_root(path.parent) != root:
            continue
        folder = project(path.parent, root, False)
        if not folder:
            continue
        for tool, args in (
            ("ruff", ["check", "--fix", "--quiet"]),
            ("black", ["--quiet"]),
        ):
            if safe_file(path, root):
                result = invoke(folder, tool, [*args, str(path)], end)
                if result:
                    errors.append(result)
    return errors


if __name__ == "__main__":
    try:
        warnings = run(json.load(sys.stdin))
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        RuntimeError,
        subprocess.SubprocessError,
    ) as exc:
        warnings = [f"Python hook skipped ({type(exc).__name__})."]
    print(
        json.dumps(
            {"systemMessage": " ".join(dict.fromkeys(warnings))} if warnings else {}
        )
    )
