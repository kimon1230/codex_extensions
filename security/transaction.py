"""Apply a preflighted set of changes to private installer-managed paths."""

import os
import stat
import sys
import tempfile
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path

from manage import CONFIG, HOME, check_directories

STATE = HOME / "codex-extensions"
BACKUPS = STATE / "backups"
SKILLS = Path.home() / ".agents/skills"


def read(path: Path) -> bytes | None:
    if path.parent.resolve() != path.parent:
        raise SystemExit(f"Refusing redirected destination: {path}. Review manually.")
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid():
        raise SystemExit(
            f"Expected a regular file owned by you: {path}. Review manually."
        )
    return path.read_bytes()


@dataclass(frozen=True)
class Change:
    before: bytes | None
    after: bytes | None


def write(path: Path, expected: bytes | None, data: bytes | None) -> None:
    """Use exclusive creation for new destinations and atomic replacement otherwise."""
    if read(path) != expected:
        raise SystemExit(f"File changed during installation: {path}. Retry.")
    if data is None:
        path.unlink()
        return
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(data)
            stream.close()
            if expected is None:
                os.link(temporary, path)
            else:
                if read(path) != expected:
                    raise SystemExit(
                        f"File changed during installation: {path}. Retry."
                    )
                os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


def backup(changes: dict[Path, Change]) -> None:
    check_directories(STATE, BACKUPS)
    BACKUPS.mkdir(mode=0o700, parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(dir=BACKUPS, prefix="before-"))
    print(f"Backup: {folder}", flush=True)
    # A custom Codex home can itself be part of a dotfiles repository.
    (folder / ".gitignore").write_text("*\n", encoding="ascii")
    for path, change in changes.items():
        if change.before is None:
            continue
        if path.is_relative_to(SKILLS):
            copy = folder / "skills" / path.relative_to(SKILLS)
        else:
            copy = folder / "codex" / path.relative_to(HOME)
        copy.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with copy.open("xb") as stream:
            stream.write(change.before)


def apply(plan: dict[Path, Change], preview: bool, *, workflows_only: bool) -> None:
    changes = {p: c for p, c in plan.items() if c.before != c.after}
    if not changes:
        print("Already up to date. No changes needed.")
        return
    for path, change in changes.items():
        action = "Remove" if change.after is None else "Update"
        if change.before is None:
            action = "Create"
        print(f"{action} {path}")
    if any(c.before is not None for c in changes.values()):
        check_directories(STATE, BACKUPS)
    if preview:
        print("Preview only. No files changed.")
        return
    for path, change in plan.items():
        if read(path) != change.before:
            raise SystemExit(f"File changed during installation: {path}. Retry.")
    if any(c.before is not None for c in changes.values()):
        backup(changes)

    # Revoke changed hooks' trust first. Roll back in reverse order, restoring
    # trust only when every asset and record is back in its original state.
    written: list[Path] = []
    missing = {p.parent for p in changes if not p.parent.exists()}
    try:
        for path in sorted(changes, key=lambda p: p != CONFIG):
            change = changes[path]
            write(path, change.before, change.after)
            written.append(path)
    except BaseException:
        for path in reversed(written):
            change = changes[path]
            try:
                if path == CONFIG and any(
                    read(p) != c.before for p, c in plan.items() if p != CONFIG
                ):
                    raise SystemExit("Could not verify the original assets.")
                write(path, change.after, change.before)
            except (OSError, SystemExit) as error:
                print(f"Restore {path} manually from backup. {error}", file=sys.stderr)
        # Avoid leaving an empty skill directory that would block a retry.
        for directory in missing:
            with suppress(FileNotFoundError):
                if directory.is_dir() and not any(directory.iterdir()):
                    directory.rmdir()
        raise
    if workflows_only:
        print("Done. Start a fresh Codex session.")
    else:
        print("Done. Restart Codex and review affected commands in /hooks.")
