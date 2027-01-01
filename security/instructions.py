"""Opt in to a checked copy of global guidance above personal instructions."""

import argparse
import hashlib
import os
import re
import stat
import sys
import tempfile
from codecs import BOM_UTF8
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / "global/AGENTS.md"
TOKEN = b"codex_extensions instructions"
BEGIN = b"<!-- BEGIN " + TOKEN + b" v1 sha256="
END = b"<!-- END " + TOKEN + b" -->"
POWERSHELL = b"Installed by codex_extensions/install.ps1"
AMBIGUOUS = (
    "Cannot verify the instructions block. Preserve edits and review the backup."
)


def text(data: bytes) -> bytes:
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        raise SystemExit("Expected a UTF-8 AGENTS.md. Review its encoding.") from None
    if b"\0" in data:
        raise SystemExit("Unexpected NUL in AGENTS.md. Review its encoding.")
    return data.removeprefix(BOM_UTF8)


def block(source: bytes, newline: bytes) -> bytes:
    body = source.replace(b"\r\n", b"\n").replace(b"\n", newline)
    # Include both separators so removal never strips personal whitespace.
    payload = newline + body + newline + END + newline * 2
    return BEGIN + hashlib.sha256(payload).hexdigest().encode() + b" -->" + payload


def marked(data: bytes) -> bool:
    return TOKEN in data or bool(re.search(rb"<!-- (BEGIN|END) codex_extensions", data))


def update(original: bytes, action: str) -> bytes:
    personal = text(original)
    bom = BOM_UTF8 if original.startswith(BOM_UTF8) else b""
    if POWERSHELL in personal:
        raise SystemExit("PowerShell manages these instructions. Use install.ps1.")

    installed = b""
    first = re.search(rb"\r?\n", personal)
    newline = first[0] if first else os.linesep.encode()
    if marked(personal):
        header, _, body = personal.partition(b"\n")
        source, end, tail = body.partition(newline + END + newline * 2)
        if (
            not header.startswith(BEGIN)
            or not end
            or not source.strip()
            or marked(source)
            or marked(tail)
        ):
            raise SystemExit(AMBIGUOUS)
        installed = block(source, newline)
        if installed + tail != personal:
            raise SystemExit(AMBIGUOUS)
        personal = tail

    if action == "remove":
        return bom + personal
    if action == "refresh" and not installed:
        raise SystemExit("No installed instructions block. Preview install first.")

    if redirected(SOURCE.parent) or redirected(SOURCE) or not SOURCE.is_file():
        raise SystemExit("Review global/AGENTS.md in the checkout.")
    source = text(SOURCE.read_bytes())
    if (
        not source.strip()
        or marked(source)
        or POWERSHELL in source
        or b"\r" in source.replace(b"\r\n", b"")
    ):
        raise SystemExit("Empty or ambiguous global/AGENTS.md. Review the checkout.")
    if source.replace(b"\r\n", b"\n").strip() in personal.replace(b"\r\n", b"\n"):
        raise SystemExit(
            "Personal file already contains this guidance. Review manually."
        )

    desired = block(source, newline)
    if installed and installed != desired and action == "install":
        raise SystemExit("Already installed. Preview refresh --dry-run to update.")
    return bom + desired + personal


def redirected(path: Path) -> bool:
    if os.name == "nt":
        # lstat follows some types of Windows reparse points.
        import ctypes

        attributes = ctypes.windll.kernel32.GetFileAttributesW(str(path))
        if attributes == -1:
            raise ctypes.WinError()
        return bool(attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)
    return stat.S_ISLNK(path.lstat().st_mode)


def check_home(home: Path) -> None:
    if not home.is_absolute() or ".." in home.parts:
        raise SystemExit("Use an absolute, physical CODEX_HOME.")
    if os.name == "nt":
        import ctypes

        flags = ctypes.c_ulong()
        if (
            len(home.drive) != 2
            or not ctypes.windll.kernel32.GetVolumeInformationW(
                home.anchor, None, 0, None, None, ctypes.byref(flags), None, 0
            )
            or not flags.value & 8
        ):  # FILE_PERSISTENT_ACLS
            raise SystemExit("Choose a local Codex home with Windows access controls.")
    for directory in (*reversed(home.parents), home):
        if redirected(directory) or not directory.is_dir():
            raise SystemExit("Refusing a redirected or invalid Codex home.")
    if os.name == "posix":
        parent = home.parent.stat()
        if parent.st_uid not in (0, os.geteuid()) or (
            parent.st_mode & 0o022 and not parent.st_mode & stat.S_ISVTX
        ):
            raise SystemExit("Choose a Codex home with a safe parent directory.")
        info = home.stat()
        if info.st_uid != os.geteuid() or info.st_mode & 0o022:
            raise SystemExit("Choose a Codex home only you can write to.")
    try:
        (home / "AGENTS.override.md").lstat()
    except FileNotFoundError:
        pass
    else:
        raise SystemExit("Review AGENTS.override.md first. It can shadow instructions.")
    records = home / "codex_extensions"
    try:
        if redirected(records):
            raise SystemExit("Refusing redirected PowerShell installation records.")
        (records / "instructions.json").lstat()
    except FileNotFoundError:
        return
    raise SystemExit("PowerShell manages these instructions. Use install.ps1.")


@dataclass(frozen=True)
class Snapshot:
    device: int
    inode: int
    modified: int
    changed: int
    group: int
    mode: int
    data: bytes


def read(target: Path) -> Snapshot:
    check_home(target.parent)
    if redirected(target):
        raise SystemExit("Expected a personal AGENTS.md without redirects.")
    info = target.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise SystemExit("Expected a regular personal AGENTS.md without links.")
    if os.name == "posix" and (info.st_uid != os.geteuid() or info.st_mode & 0o022):
        raise SystemExit("Use an AGENTS.md owned and writable only by you.")
    if not info.st_mode & stat.S_IWUSR:
        raise SystemExit("AGENTS.md is read-only. Review its permissions.")
    with target.open("rb") as stream:
        if os.name == "posix" and not os.path.samestat(info, os.fstat(stream.fileno())):
            raise SystemExit("AGENTS.md changed. Review and retry.")
        return Snapshot(
            info.st_dev,
            info.st_ino,
            info.st_mtime_ns,
            info.st_ctime_ns,
            info.st_gid,
            info.st_mode,
            stream.read(),
        )


def private_windows(path: Path) -> None:
    """Protect a new, still empty file or directory from inherited access."""
    import ctypes

    advapi = ctypes.windll.advapi32
    descriptor = ctypes.c_void_p()
    # Protected DACL granting full control to the owner only.
    if not advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW(
        "D:P(A;OICI;FA;;;OW)", 1, ctypes.byref(descriptor), None
    ):
        raise ctypes.WinError()
    try:
        if not advapi.SetFileSecurityW(str(path), 0x80000004, descriptor):
            raise ctypes.WinError()
    finally:
        ctypes.windll.kernel32.LocalFree(descriptor)


def write_private(path: Path, data: bytes, descriptor: int) -> None:
    with os.fdopen(descriptor, "wb") as stream:
        if os.name == "nt":
            private_windows(path)
        else:
            os.fchmod(stream.fileno(), 0o600)
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    if path.read_bytes() != data:
        raise SystemExit(f"Could not verify {path}. Review manually.")


def preserve_permissions(target: Path, temporary: Path, before: Snapshot) -> None:
    # The same mode can grant different users access when groups or ACLs
    # differ. Keep the replacement private in those cases.
    if os.name != "posix" or temporary.stat().st_gid != before.group:
        return
    if hasattr(os, "listxattr") and any(
        "system.posix_acl_access" in os.listxattr(path, follow_symlinks=False)
        for path in (target, temporary)
    ):
        return
    temporary.chmod(before.mode & 0o644)


@contextmanager
def exclusive(home: Path) -> Iterator[None]:
    try:
        if os.name == "nt":
            lock = os.open(
                home / ".codex_extensions-instructions.lock",
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_TEMPORARY,
            )
        else:
            lock = os.open(home, os.O_DIRECTORY | os.O_NOFOLLOW)
    except FileExistsError:
        raise SystemExit("Instructions update in progress. Retry later.") from None
    try:
        if os.name == "posix":
            import fcntl

            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise SystemExit(
                    "Instructions update in progress. Retry later."
                ) from None
        yield
    finally:
        os.close(lock)


def apply(target: Path, before: Snapshot, after: bytes) -> None:
    home = target.parent
    with exclusive(home):
        if read(target) != before:
            raise SystemExit("AGENTS.md changed. Review and retry.")
        folder = Path(tempfile.mkdtemp(prefix="AGENTS.md.backup.", dir=home))
        if os.name == "nt":
            private_windows(folder)
        backup = folder / target.name
        for path, data in ((folder / ".gitignore", b"*\n"), (backup, before.data)):
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            write_private(path, data, fd)
        print(f"Backup: {backup}", flush=True)

        fd, name = tempfile.mkstemp(dir=home, prefix=".AGENTS.md.")
        temporary = Path(name)
        try:
            write_private(temporary, after, fd)
            preserve_permissions(target, temporary, before)
            if read(target) != before:
                raise SystemExit("AGENTS.md changed. Review and retry.")
            os.replace(temporary, target)
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Manage a verified copy of global guidance in an existing personal AGENTS.md.",
        allow_abbrev=False,
    )
    parser.add_argument("action", choices=("install", "refresh", "remove"))
    parser.add_argument(
        "--dry-run", action="store_true", help="Preview without writing files."
    )
    args = parser.parse_args()
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    target = home / "AGENTS.md"
    before = read(target)
    after = update(before.data, args.action)
    print(f"{args.action.capitalize()} instructions block in {target}")
    if before.data == after:
        print("No changes needed.")
    elif args.dry_run:
        print("Preview only. Would back up AGENTS.md before changing it.")
    else:
        apply(target, before, after)
        print("Done. Start a fresh Codex session.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError) as error:
        sys.exit(f"Instructions update stopped. {error}. Review manually.")
