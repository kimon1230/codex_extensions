"""Preflight Linux components against the last installed versions before writing."""

import fcntl
import hashlib
import json
import os
import sys
import tomllib
from pathlib import Path

import extensions
import manage
import sessions
from manage import (
    CONFIG,
    GUARD,
    HEADER,
    HOME,
    RULE,
    SECURITY_END,
    SOURCE,
    check_directories,
)
from transaction import SKILLS, STATE, Change, apply, read

COMPONENTS = ("security", "sessions", "workflows", "python-hooks")
EVENTS = {
    "security": {"PreToolUse": "pre_tool_use"},
    "sessions": {"SessionStart": "session_start", "SessionEnd": "session_end"},
    "workflows": {},
    "python-hooks": {"PostToolUse": "post_tool_use", "Stop": "stop"},
}


def package(kind: str) -> tuple[dict[Path, Path], bytes]:
    if kind == "security":
        return {GUARD: SOURCE / "guard.py", RULE: SOURCE / "git.rules"}, manage.block()
    if kind == "sessions":
        return {
            sessions.DEST / name: sessions.SRC / name for name in sessions.FILES
        }, sessions.section()
    return extensions.package(kind)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def receipt(files: dict[Path, bytes], section: bytes) -> bytes:
    # Compare canonical bytes. Never derive a write or removal path from a receipt.
    record = {
        "version": 1,
        "config": str(CONFIG),
        "section": digest(section),
        "files": {str(p): digest(data) for p, data in files.items()},
    }
    return (json.dumps(record, sort_keys=True, indent=2) + "\n").encode()


def previous_layout(sources: dict[Path, Path], files: dict[Path, bytes]) -> bool:
    versions = json.loads((SOURCE / "legacy.json").read_text(encoding="utf-8"))
    actual = {path: digest(data) for path, data in files.items()}
    for version in versions.values():
        expected = {
            path: version[key]
            for path, source in sources.items()
            if (key := source.relative_to(SOURCE.parent).as_posix()) in version
        }
        if expected and actual == expected:
            return True
    return False


def verify(
    kind: str,
    sources: dict[Path, Path],
    installed: dict[Path, bytes],
    desired: dict[Path, bytes],
    old: bytes,
    new: bytes,
    record: bytes | None,
) -> None:
    if record is not None and record == receipt(installed, old):
        return
    # Once an install is recorded, removing a grant is a local permission edit.
    if record is None and kind == "security" and old == manage.block(legacy=True):
        old = new
    if record is None and old == new:
        if installed == desired or previous_layout(sources, installed):
            return
    if record is not None:
        saved = json.loads(record)
        hashes = saved.get("files") if isinstance(saved, dict) else None
        if isinstance(hashes, dict):
            for path in sources:
                actual = digest(installed[path]) if path in installed else None
                if actual != hashes.get(str(path)):
                    raise SystemExit(
                        f"Missing or modified file: {path}. Review manually. "
                        "Save your edits and restore the installed copy before retrying."
                    )
    raise SystemExit(
        f"Cannot verify {kind} files, settings or installation record. "
        "Review manually. Preserve your edits and restore the last installed version before retrying."
    )


def check_new(kind: str, folders: set[Path], config: bytes) -> None:
    settings = tomllib.loads(config.decode())
    hooks = HOME / "hooks.json"
    if kind != "workflows" and (hooks.exists() or hooks.is_symlink()):
        raise SystemExit("Existing hooks.json. Review manually.")
    if kind == "security":
        if settings.keys() & {
            "sandbox_mode",
            "sandbox_workspace_write",
            "default_permissions",
            "permissions",
            "hooks",
        }:
            raise SystemExit(
                "Existing sandbox, permissions or hooks configuration. Review manually."
            )
        if not all((HOME / name).is_dir() for name in ("plans", "status")):
            raise SystemExit("Create plans and status directories first.")
        return
    entries = settings.get("hooks", {})
    if not isinstance(entries, dict) or set(EVENTS[kind]) & entries.keys():
        raise SystemExit(f"Existing {kind} hooks. Review manually.")
    state = entries.get("state", {})
    if not isinstance(state, dict) or any(
        f"{CONFIG}:{event}:0:0" in state for event in EVENTS[kind].values()
    ):
        raise SystemExit(f"Existing {kind} trust. Review manually.")
    for folder in folders:
        if folder.exists() and (
            kind != "python-hooks"
            or any(p.name != "python-projects.txt" for p in folder.iterdir())
        ):
            raise SystemExit(f"Existing destination: {folder}. Review manually.")


def component(
    kind: str,
    config: bytes,
    installed: set[str],
    remove: bool,
    plan: dict[Path, Change],
) -> bytes:
    current = manage.managed_section(config, kind)
    record_path = STATE / f"{kind}.json"
    record = read(record_path)
    if not current and record is not None:
        raise SystemExit(f"Missing {kind} configuration. Review manually.")
    if remove and not current:
        return config
    sources, desired = package(kind)
    folders = {p.parent for p in sources}
    if kind in ("sessions", "workflows"):
        check_directories(SKILLS.parent, SKILLS)
    check_directories(*folders)
    if kind == "security" and any((HOME / d).is_symlink() for d in ("plans", "status")):
        raise SystemExit("Refusing redirected plans or status directory.")
    wanted = {p: src.read_bytes() for p, src in sources.items()}
    previous = {p: data for p in sources if (data := read(p)) is not None}
    old, trust = (
        manage.split_trust(current, installed)
        if kind == "security" and current
        else (current, b"")
    )
    if current:
        if kind == "workflows" and record != receipt(previous, old):
            for relative in extensions.KNOWN_REFERENCES:
                path = SKILLS / relative
                if path not in sources and (data := read(path)) is not None:
                    sources[path] = SOURCE.parent / "skills" / relative
                    previous[path] = data
        verify(kind, sources, previous, wanted, old, desired, record)
        # A second handler for the same event could change the index of a
        # trust record. Never remove another command's approval by position.
        hooks = tomllib.loads(config.decode()).get("hooks", {})
        own = tomllib.loads(old.decode()).get("hooks", {})
        if any(hooks.get(event) != own.get(event) for event in EVENTS[kind]):
            raise SystemExit(f"Conflicting {kind} hook registrations. Review manually.")
    else:
        check_new(kind, folders, config)
        if previous:
            raise SystemExit(f"Existing file: {next(iter(previous))}. Review manually.")

    replacement = desired
    if trust:
        replacement = desired.removesuffix(SECURITY_END) + trust + SECURITY_END
    if remove:
        left, _, right = config.partition(current)
        # An adjacent table must not become part of a preceding line comment.
        if left and right and not left.endswith(b"\n") and not right.startswith(b"\n"):
            left += b"\n"
        config = left + right
        if kind == "security":
            config = config.removeprefix(HEADER)
    elif current:
        config = config.replace(current, replacement, 1)
    else:
        config = (HEADER if kind == "security" else b"") + config + replacement

    if current and EVENTS[kind]:
        code_changed = any(
            path.suffix == ".py" and previous.get(path) != data
            for path, data in wanted.items()
        )
        if (
            remove
            or code_changed
            or (
                tomllib.loads(old.decode()).get("hooks")
                != tomllib.loads(desired.decode()).get("hooks")
            )
        ):
            config = sessions.remove_trust(config, tuple(EVENTS[kind].values()))
    for path in sources:
        plan[path] = Change(previous.get(path), None if remove else wanted.get(path))
    plan[record_path] = Change(record, None if remove else receipt(wanted, desired))
    return config


def run(action: str, flags: list[str]) -> None:
    remove = action == "remove"
    preview = "--dry-run" in flags
    options = set(flags) - {"--dry-run"}
    upgrade = options == {"--upgrade"} and not remove
    if (
        action not in ("install", "remove")
        or not options
        or (not upgrade and options - {f"--{kind}" for kind in COMPONENTS})
    ):
        raise SystemExit("Invalid options. See ./install.sh --help.")
    before = read(CONFIG)
    if before is None:
        raise SystemExit(f"Create {CONFIG} first. See README.md under Linux extras.")
    tomllib.loads(before.decode())
    installed = {k for k in COMPONENTS if manage.managed_section(before, k)}
    selected = installed if upgrade else {s.removeprefix("--") for s in options}
    if upgrade:
        for kind in set(COMPONENTS) - installed:
            if read(STATE / f"{kind}.json") is not None:
                raise SystemExit(f"Missing {kind} configuration. Review manually.")
    remaining = installed - selected if remove else installed | selected
    if remaining and "security" not in remaining:
        raise SystemExit(
            "Remove dependent components before --security."
            if remove
            else "Include --security or install it first."
        )
    plan: dict[Path, Change] = {}
    after = before
    for kind in COMPONENTS:
        if kind in selected:
            print(f"Checking {kind}")
            after = component(kind, after, installed, remove, plan)
    tomllib.loads(after.decode())
    plan[CONFIG] = Change(before, after)
    apply(plan, preview)
    if remove and not preview:
        for folder in {p.parent for p, c in plan.items() if c.before is not None}:
            if (folder.parent == SKILLS or folder == HOME / "python-hooks") and not any(
                folder.iterdir()
            ):
                folder.rmdir()


def main() -> None:
    if not HOME.is_absolute() or HOME.resolve() != HOME:
        raise SystemExit("Use an absolute, non-redirected CODEX_HOME.")
    check_directories(STATE)
    # A directory lock leaves no lock file behind, even on a failed preview.
    lock = os.open(HOME, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run(sys.argv[1], sys.argv[2:])
    finally:
        os.close(lock)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as error:
        sys.exit(f"Installer stopped: {error}. Review manually.")
