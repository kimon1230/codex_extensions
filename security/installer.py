"""Preflight Linux components against the last installed versions before writing."""

import fcntl
import hashlib
import json
import os
import sys
import tomllib
from pathlib import Path
from typing import Literal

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

COMPONENTS = ("security", "workflows", "sessions", "python-hooks")
SaveAction = Literal["manual", "automatic", "disable", "verify", "remove"]
WORKFLOW_CONVERSION = "./install.sh --dry-run --security --workflows"
WORKFLOW_RECOVERY = (
    "Check the original Codex home (CODEX_HOME). "
    "Review manually. See Backups and recovery in README.md."
)
EVENTS = {
    "security": {"PreToolUse": "pre_tool_use"},
    "sessions": {"SessionStart": "session_start", "SessionEnd": "session_end"},
    "save": {},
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
            recorded_config = saved.get("config")
            if (
                kind == "workflows"
                and isinstance(recorded_config, str)
                and recorded_config != str(CONFIG)
            ):
                raise SystemExit(
                    "The workflow record points to a different config.toml path. "
                    f"{WORKFLOW_RECOVERY}"
                )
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
    if kind not in ("workflows", "save") and (hooks.exists() or hooks.is_symlink()):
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
    if EVENTS[kind]:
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
    save_action: SaveAction | None = None,
) -> bytes:
    current = manage.managed_section(config, kind)
    record_path = STATE / f"{kind}.json"
    record = read(record_path)
    manual = save_action in ("manual", "disable")
    standalone = kind in ("sessions", "workflows") and "security" not in installed
    if not current and record is not None and not standalone:
        raise SystemExit(f"Missing {kind} configuration. Review manually.")
    if remove and not current and record is None and kind != "workflows":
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
    if (
        kind == "sessions"
        and current
        and "sessions" not in installed
        and record is None
    ):
        raise SystemExit("Missing save installation record. Review manually.")
    if kind == "workflows":
        if not current and record is None:
            if previous:
                raise SystemExit(f"Unverified workflow files. {WORKFLOW_RECOVERY}")
            if remove:
                return config
    # Standalone records bind the same fixed files to an empty section.
    # Security is processed first, including on explicit conversion.
    if manual:
        desired = sessions.section(automatic=False)
    if (
        not current
        and (kind == "workflows" or manual)
        and not manage.managed_section(config, "security")
    ):
        desired = b""
    old, trust = (
        manage.split_trust(current, installed)
        if kind == "security" and current
        else (current, b"")
    )
    if current or record is not None:
        if kind == "workflows" and record != receipt(previous, old):
            for relative in extensions.KNOWN_REFERENCES:
                path = SKILLS / relative
                if path not in sources and (data := read(path)) is not None:
                    sources[path] = SOURCE.parent / "skills" / relative
                    previous[path] = data
        verify_section = sessions.section() if save_action == "disable" else desired
        verify(kind, sources, previous, wanted, old, verify_section, record)
        if save_action == "verify":
            # A workflow-only operation must verify and retain an active hook.
            for path, data in previous.items():
                plan[path] = Change(data, data)
            plan[record_path] = Change(record, record)
            return config
        if save_action == "disable":
            wanted = previous
        if save_action == "automatic" and "sessions" not in installed:
            check_new("sessions", set(), config)
        # A second handler for the same event could change the index of a
        # trust record. Never remove another command's approval by position.
        hooks = tomllib.loads(config.decode()).get("hooks", {})
        own = tomllib.loads(old.decode()).get("hooks", {})
        if kind in installed and any(
            hooks.get(event) != own.get(event) for event in EVENTS[kind]
        ):
            raise SystemExit(f"Conflicting {kind} hook registrations. Review manually.")
    else:
        check_new("save" if manual else kind, folders, config)
        if previous:
            raise SystemExit(f"Existing file: {next(iter(previous))}. Review manually.")

    code_changed = any(
        path.suffix == ".py" and previous.get(path) != data
        for path, data in wanted.items()
    )
    if kind == "sessions" and (remove or code_changed):
        # Managed events have their own conflict and revocation checks. Personal
        # registrations must never silently pick up a different executable.
        if "sessions" not in installed:
            sessions.check_personal_hooks(tomllib.loads(config.decode()), CONFIG)
        hooks_file = HOME / "hooks.json"
        external = read(hooks_file)
        if external is not None:
            try:
                settings = json.loads(external)
            except ValueError:
                raise SystemExit(
                    f"Cannot parse {hooks_file}. Review manually."
                ) from None
            sessions.check_personal_hooks(settings, hooks_file)
        plan[hooks_file] = Change(external, external)

    replacement = desired
    if trust:
        replacement = desired.removesuffix(SECURITY_END) + trust + SECURITY_END
    if remove and current:
        left, _, right = config.partition(current)
        # An adjacent table must not become part of a preceding line comment.
        if left and right and not left.endswith(b"\n") and not right.startswith(b"\n"):
            left += b"\n"
        config = left + right
        if kind == "security":
            config = config.removeprefix(HEADER)
    elif current:
        config = config.replace(current, replacement, 1)
    elif not remove:
        config = (HEADER if kind == "security" else b"") + config + replacement

    if current and kind in installed and EVENTS[kind]:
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


def select_components(
    config: bytes, options: set[str], remove: bool
) -> tuple[set[str], set[str]]:
    """Select installed extras without mistaking a lost grant for standalone use."""
    upgrade = options == {"--upgrade"}
    installed = {k for k in COMPONENTS if manage.managed_section(config, k)}
    check_save = upgrade or bool(options & {"--security", "--workflows", "--sessions"})
    if check_save and "security" in installed:
        # Verify both grants before deciding which consumer still needs save.
        for kind in ("workflows", "sessions"):
            if kind not in installed and read(STATE / f"{kind}.json") is not None:
                raise SystemExit(f"Missing {kind} configuration. Review manually.")
    if manage.managed_section(config, "sessions") == sessions.section(automatic=False):
        # The read grant for manual checkpoints does not authorize lifecycle events.
        installed.remove("sessions")
        if "workflows" not in installed:
            raise SystemExit("Missing workflows configuration. Review manually.")
    requires_security = {"sessions", "python-hooks"}
    if "workflows" in installed:
        requires_security.add("workflows")
        if "security" not in installed:
            raise SystemExit(
                "Missing security configuration for workflows. Review manually."
            )
    elif check_save and "security" not in installed:
        # Standalone selection is provisional until component verifies the receipt.
        if read(STATE / "workflows.json") is not None:
            installed.add("workflows")
    selected = installed if upgrade else {s.removeprefix("--") for s in options}
    if upgrade:
        for kind in set(COMPONENTS) - installed:
            if kind == "sessions" and "workflows" in installed:
                continue  # Checked with the workflow dependency below.
            if read(STATE / f"{kind}.json") is not None:
                raise SystemExit(f"Missing {kind} configuration. Review manually.")
    elif "security" not in installed and "workflows" in selected:
        if read(STATE / "security.json") is not None:
            raise SystemExit("Missing security configuration. Review manually.")
    if (
        not remove
        and "security" in selected - installed
        and "workflows" in installed - selected
    ):
        raise SystemExit(
            "To add security to standalone workflows, select both together. "
            f"Preview with {WORKFLOW_CONVERSION}."
        )
    remaining = installed - selected if remove else installed | selected
    if "security" not in remaining and remaining & requires_security:
        if remove:
            raise SystemExit("Remove dependent components before --security.")
        raise SystemExit(
            "Sessions and Python hooks require --security. "
            f"If you already use standalone workflows, preview with {WORKFLOW_CONVERSION}."
        )
    return installed, selected


def save_operation(
    installed: set[str], selected: set[str], remove: bool
) -> SaveAction | None:
    """One owner for the save files, even when both consumers need them."""
    if "sessions" in selected:
        if not remove:
            return "automatic"
        if "sessions" in installed:
            return "disable" if "workflows" in installed - selected else "remove"
    if "workflows" in selected:
        if "sessions" in installed:
            return "verify" if not remove or "workflows" in installed else None
        if not remove:
            return "manual"
        if "workflows" in installed:
            return "remove"
    return None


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
    after = before or b""
    tomllib.loads(after.decode())
    installed, selected = select_components(after, options, remove)
    if not selected:
        print("No managed extras found in this Codex home. No changes needed.")
        return
    if before is None and selected - {"workflows"}:
        raise SystemExit(f"Create {CONFIG} first. See README.md under Linux extras.")
    plan: dict[Path, Change] = {}
    for kind in COMPONENTS:
        if kind == "sessions":
            operation = save_operation(installed, selected, remove)
            if operation:
                print("Checking save" if operation == "manual" else "Checking sessions")
                after = component(
                    kind, after, installed, operation == "remove", plan, operation
                )
        elif kind in selected:
            print(f"Checking {kind}")
            after = component(kind, after, installed, remove, plan)
    tomllib.loads(after.decode())
    plan[CONFIG] = Change(before, after if before is not None else None)
    apply(plan, preview, workflows_only=selected == {"workflows"})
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
    if not HOME.is_dir():
        raise SystemExit(f"Create a private Codex home at {HOME} first. See README.md.")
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
