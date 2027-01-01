"""Exercise the opt-in instructions command only in disposable homes."""

import os
import shutil
import stat
import subprocess
import sys
import tempfile
from codecs import BOM_UTF8
from collections.abc import Iterator
from pathlib import Path

import pytest

from security import instructions

ROOT = Path(__file__).resolve().parents[1]
GUIDANCE = b"# Shared guidance\n\nFollow the project.\n"
PRIVATE = "Private notes — café".encode()


class Site:
    def __init__(self, base: Path) -> None:
        self.script = base / "source tree/security/instructions.py"
        self.source = base / "source tree/global/AGENTS.md"
        self.script.parent.mkdir(parents=True)
        self.source.parent.mkdir()
        shutil.copyfile(ROOT / "security/instructions.py", self.script)
        self.source.write_bytes(GUIDANCE)
        self.user = base / "home with spaces"
        self.user.mkdir(mode=0o700)
        self.home = self.user / "custom codex"
        self.home.mkdir(mode=0o700)
        self.target = self.home / "AGENTS.md"
        self.target.write_bytes(PRIVATE)
        self.target.chmod(0o600)
        self.env = {
            "HOME": str(self.user),
            "USERPROFILE": str(self.user),
            "CODEX_HOME": str(self.home),
            "PATH": os.defpath,
        }
        if os.name == "nt":
            self.env["SYSTEMROOT"] = os.environ["SYSTEMROOT"]

    def snapshot(self) -> dict[Path, tuple[int, int, bytes | None]]:
        result = {}
        for path in (self.user, *self.user.rglob("*")):
            info = path.lstat()
            # A delete-on-close Windows lock cannot be reopened for reading.
            content = None
            if stat.S_ISREG(info.st_mode) and not path.name.endswith(".lock"):
                content = path.read_bytes()
            result[path] = info.st_mode, info.st_mtime_ns, content
        return result

    def run(self, *args: str, ok: bool = True, unchanged: bool = False) -> str:
        before = self.snapshot() if unchanged or "--dry-run" in args or not ok else None
        result = subprocess.run(
            [sys.executable, "-I", self.script, *args],
            env=self.env,
            cwd=self.user,
            capture_output=True,
            text=True,
            timeout=10,
        )
        output = result.stdout + result.stderr
        assert (result.returncode == 0) == ok, output
        assert "Private notes" not in output and "Traceback" not in output
        if before is not None:
            assert self.snapshot() == before
        return output

    def change(self, action: str) -> Path:
        before = self.target.read_bytes()
        preview = self.run(action, "--dry-run")
        assert "Preview" in preview and str(self.target) in preview
        assert action.capitalize() in preview
        output = self.run(action)
        (backup,) = (
            Path(line.removeprefix("Backup: "))
            for line in output.splitlines()
            if line.startswith("Backup: ")
        )
        assert backup.parent.parent == self.home
        assert backup.read_bytes() == before
        ignore = backup.parent / ".gitignore"
        assert ignore.read_text() == "*\n"
        if os.name == "posix":
            for path in (backup.parent, backup, ignore):
                assert not path.stat().st_mode & 0o077
        return backup


@pytest.fixture
def site() -> Iterator[Site]:
    with tempfile.TemporaryDirectory(dir=ROOT, prefix=".instructions-test-") as temp:
        yield Site(Path(temp))


def test_install_refresh_and_remove_preserve_later_edits(site: Site) -> None:
    original = BOM_UTF8 + PRIVATE + b"\r\n\r\n# Next\nTrailing spaces  "
    site.target.write_bytes(original)
    site.target.chmod(0o640)
    first = site.change("install")
    installed = site.target.read_bytes()
    assert installed.startswith(BOM_UTF8 + b"<!-- BEGIN codex_extensions")
    assert installed.count(GUIDANCE.replace(b"\n", b"\r\n")) == 1
    assert installed.endswith(b"-->\r\n\r\n" + original[len(BOM_UTF8) :])
    if os.name == "posix":
        assert stat.S_IMODE(site.target.stat().st_mode) == 0o640
    for action in ("install", "refresh"):
        assert "No changes" in site.run(action, unchanged=True)
    edited = installed + b"\r\nMy new preference.\r\n"
    site.target.write_bytes(edited)
    site.source.write_bytes(BOM_UTF8 + b"# Revised\r\nNew guidance")
    assert "refresh" in site.run("install", ok=False)
    second = site.change("refresh")
    refreshed = site.target.read_bytes()
    assert refreshed.count(BOM_UTF8) == 1
    assert b"# Revised\r\nNew guidance" in refreshed
    assert b"Shared guidance" not in refreshed
    assert refreshed.endswith(edited[edited.index(PRIVATE) :])
    third = site.change("remove")
    assert len({first, second, third}) == 3
    assert first.read_bytes() == original and second.read_bytes() == edited
    assert site.target.read_bytes() == BOM_UTF8 + edited[edited.index(PRIVATE) :]
    assert "No changes" in site.run("remove", unchanged=True)
    assert "No installed" in site.run("refresh", ok=False)


@pytest.mark.parametrize(
    "content", [b"", BOM_UTF8, PRIVATE, b"\n\n" + PRIVATE + b"\n\n"]
)
def test_round_trip_in_default_home(site: Site, content: bytes) -> None:
    site.home = site.home.rename(site.user / ".codex")
    del site.env["CODEX_HOME"]
    site.target = site.home / "AGENTS.md"
    site.target.write_bytes(content)
    site.run("install")
    assert b"Shared guidance" in site.target.read_bytes()
    site.source.unlink()
    site.run("remove")
    assert site.target.read_bytes() == content


def test_help_and_invalid_invocation(site: Site) -> None:
    help_text = site.run("--help", unchanged=True)
    for flag in ("install", "refresh", "remove", "--dry-run"):
        assert flag in help_text
    site.run("install", "--dry", ok=False)
    site.env["CODEX_HOME"] = "custom codex"
    assert "absolute" in site.run("install", ok=False)


@pytest.mark.parametrize(
    "data",
    [
        b"\xff" + PRIVATE,
        b"P\x00r\x00",
        b"<!-- Installed by codex_extensions/install.ps1 -->\r\n",
        PRIVATE + b"\r\n" + GUIDANCE.replace(b"\n", b"\r\n"),
        b"<!-- END codex_extensions instructions -->",
    ],
)
def test_rejects_ambiguous_or_non_utf8_file(site: Site, data: bytes) -> None:
    site.target.write_bytes(data)
    site.run("install", ok=False)


@pytest.mark.parametrize("source", [b"", b"\xff", b"codex_extensions instructions"])
def test_rejects_invalid_checkout_guidance(site: Site, source: bytes) -> None:
    site.source.write_bytes(source)
    site.run("install", ok=False)


def test_rejects_damaged_or_displaced_block(site: Site) -> None:
    site.target.write_bytes(PRIVATE + b"\n")
    site.run("install")
    data = site.target.read_bytes()
    for damaged in (
        data + data,
        PRIVATE + data,
        data.replace(b"Shared", b"Edited"),
        data.replace(b"sha256=", b"sha256=0"),
        data.replace(b"-->\n\n", b"-->\n"),
        data.replace(b"BEGIN", b"BEG"),
        data.split(b"<!-- END")[0],
        data + b"\n<!-- BEGIN codex_extensions",
    ):
        site.target.write_bytes(damaged)
        for action in ("install", "refresh", "remove"):
            assert "Cannot verify" in site.run(action, ok=False)


def test_rejects_missing_target_directory_override_and_install_record(
    site: Site,
) -> None:
    site.target.unlink()
    site.run("install", ok=False)
    site.target.mkdir()
    site.run("install", ok=False)
    site.target.rmdir()
    site.target.write_bytes(PRIVATE)
    site.target.chmod(0o600)
    override = site.home / "AGENTS.override.md"
    override.touch()
    assert "override" in site.run("install", ok=False)
    override.unlink()
    records = site.home / "codex_extensions"
    records.mkdir()
    (records / "instructions.json").write_text("{}", encoding="utf-8")
    assert "PowerShell" in site.run("install", ok=False)


@pytest.mark.skipif(os.name != "posix", reason="POSIX permissions and file types")
def test_refuses_unsafe_files_and_redirects(site: Site) -> None:
    site.user.chmod(0o770)
    assert "parent" in site.run("install", ok=False)
    site.user.chmod(0o700)
    site.home.chmod(0o770)
    site.run("install", ok=False)
    site.home.chmod(0o700)
    for mode in (0o400, 0o660):
        site.target.chmod(mode)
        site.run("install", ok=False)
    site.target.chmod(0o600)
    override = site.home / "AGENTS.override.md"
    override.symlink_to(site.home / "missing")
    site.run("install", ok=False)
    override.unlink()
    alias = site.user / "alias"
    alias.symlink_to(site.user)
    site.env["CODEX_HOME"] = str(alias / site.home.name)
    site.run("install", ok=False)
    site.env["CODEX_HOME"] = str(site.home)
    outside = site.user / "original"
    outside.hardlink_to(site.target)
    site.run("install", ok=False)
    site.target.unlink()
    site.target.symlink_to(outside)
    site.run("install", ok=False)
    site.target.unlink()
    os.mkfifo(site.target)
    site.run("install", ok=False)


@pytest.mark.skipif(os.name != "posix", reason="POSIX permissions")
def test_rejects_foreign_file_owner(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = Path.lstat

    def foreign_file(path: Path) -> os.stat_result:
        actual = original(path)
        if path == site.target:
            fields = list(actual)
            fields[stat.ST_UID] += 1
            return os.stat_result(fields)
        return actual

    monkeypatch.setattr(Path, "lstat", foreign_file)
    with pytest.raises(SystemExit, match="owned"):
        instructions.read(site.target)


def test_rejects_concurrent_writer(site: Site) -> None:
    with instructions.exclusive(site.home):
        site.run("install", ok=False)
    site.run("install")


@pytest.mark.parametrize(
    "failure", ["edit", "replace", "override", "backup", "publish"]
)
def test_interruption_keeps_personal_work_and_backup(
    site: Site, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    before = instructions.read(site.target)
    after = instructions.update(before.data, "install")
    write = instructions.write_private
    edit = PRIVATE + b"\nConcurrent edit"

    def interrupt(path: Path, data: bytes, descriptor: int) -> None:
        write(path, data, descriptor)
        if path.parent != site.home:
            return
        if failure == "edit":
            site.target.write_bytes(edit)
        elif failure == "replace":
            replacement = site.home / "replacement"
            replacement.write_bytes(PRIVATE)
            replacement.chmod(0o600)
            replacement.replace(site.target)
        elif failure == "override":
            (site.home / "AGENTS.override.md").touch()

    def failed_replace(source: Path, target: Path) -> None:
        assert source.parent == target.parent and source.read_bytes() == after
        raise PermissionError("Simulated replacement failure")

    read_bytes = Path.read_bytes

    def read_damaged_backup(path: Path) -> bytes:
        if path.name == "AGENTS.md" and path.parent != site.home:
            return b"incomplete"
        return read_bytes(path)

    with monkeypatch.context() as patch:
        patch.setattr(instructions, "write_private", interrupt)
        if failure == "backup":
            patch.setattr(Path, "read_bytes", read_damaged_backup)
        if failure == "publish":
            patch.setattr(os, "replace", failed_replace)
        with pytest.raises(PermissionError if failure == "publish" else SystemExit):
            instructions.apply(site.target, before, after)
    assert site.target.read_bytes() == (edit if failure == "edit" else PRIVATE)
    (backup,) = site.home.glob("AGENTS.md.backup.*/AGENTS.md")
    assert backup.read_bytes() == PRIVATE
    assert not list(site.home.glob(".AGENTS.md.*"))
