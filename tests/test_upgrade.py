"""Exercise the public Linux installer across disposable checkout updates."""

import errno
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import tempfile
import tomllib
from collections.abc import Iterator
from pathlib import Path

import pytest

from security import manage

ROOT = Path(__file__).resolve().parents[1]
ALL = ("--python-hooks", "--workflows", "--sessions", "--security")
ORIGINAL = b"# personal settings\n[tui]\nscreen_reader_detection_done = true"
EXTRA = b"\n# added after installation\n[other]\nanswer = 42\n"


class Installation:
    def __init__(self, base: Path) -> None:
        self.checkout = base / "source tree"
        self.home = base / "user home"
        self.codex = self.home / "custom codex"
        self.config = self.codex / "config.toml"
        self.skills = self.home / ".agents/skills"
        self.hook = self.codex / "python-hooks/python_hooks.py"
        for pattern in (
            "install.sh",
            "uninstall.sh",
            "security/*.py",
            "security/*.toml",
            "security/*.rules",
            "security/legacy.json",
            "skills/review-output-contract.md",
            "skills/*/*.md",
            "skills/save/session.py",
        ):
            for src in ROOT.glob(pattern):
                assert src == src.resolve(strict=True)
                dest = self.checkout / src.relative_to(ROOT)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(src, dest)
        self.home.mkdir(mode=0o700)
        self.codex.mkdir(mode=0o700)
        for name in ("plans", "status"):
            (self.codex / name).mkdir(mode=0o700)
        self.config.write_bytes(ORIGINAL)
        self.config.chmod(0o600)
        (base / "codex").touch(mode=0o700)

    def snapshot(self) -> dict[Path, tuple[int, int, bytes | Path | None]]:
        files = {}
        for path in self.home.rglob("*"):
            info = path.lstat()
            data = None
            if path.is_symlink():
                data = path.readlink()
            elif path.is_file():
                data = path.read_bytes()
            files[path] = info.st_mode, info.st_mtime_ns, data
        return files

    def run(
        self, *flags: str, remove: bool = False, ok: bool = True, answers: str = ""
    ) -> str:
        before = self.snapshot() if "--dry-run" in flags or not ok else None
        script = self.checkout / ("uninstall.sh" if remove else "install.sh")
        result = subprocess.run(
            [script, *flags],
            cwd=self.checkout,
            env={
                "PATH": str(self.home.parent) + os.pathsep + os.defpath,
                "HOME": str(self.home),
                "CODEX_HOME": str(self.codex),
            },
            umask=0o077,
            input=answers,
            text=True,
            capture_output=True,
        )
        output = result.stdout + result.stderr
        assert (result.returncode == 0) == ok, output
        assert "Traceback" not in output, output
        if before is not None:
            assert self.snapshot() == before
        return output

    def update_checkout(self) -> None:
        for name in ("skills/review-output-contract.md", "security/python_hooks.py"):
            with (self.checkout / name).open("ab") as stream:
                stream.write(b"\n# Updated version\n")
        profile = self.checkout / "security/profile.toml"
        old = profile.read_bytes()
        key = b"[permissions.personal-dev.network]"
        assert old.count(key) == 1
        profile.write_bytes(old.replace(key, b'"**/private-data" = "deny"\n\n' + key))


@pytest.fixture
def site() -> Iterator[Installation]:
    with tempfile.TemporaryDirectory(dir=ROOT, prefix=".upgrade-") as tmp:
        yield Installation(Path(tmp))


@pytest.mark.parametrize(
    "revision",
    [
        "187ad1182bb231a21aef874947e3c530d5aa4849bb22400d2bff529ad08aeaad",
        "7db632c293822215f783cfd2765dffc6486fae4cabb80ff213f600bf381059ed",
    ],
)
def test_legacy_catalog_against_local_history(revision: str) -> None:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env["GIT_NO_LAZY_FETCH"] = "1"
    if subprocess.run(
        ["git", "cat-file", "-e", revision], cwd=ROOT, env=env, capture_output=True
    ).returncode:
        pytest.skip("Historical commit unavailable in this checkout")
    sources = [
        "global/AGENTS.md",
        "security/git.rules",
        "security/guard.py",
        "security/python_hooks.py",
        "skills/save/session.py",
        "skills/review-output-contract.md",
        *(
            f"skills/{name}/SKILL.md"
            for name in (
                "save",
                "implement-batch",
                "critical-review",
                "code-review",
                "security-audit",
            )
        ),
    ]
    if revision.startswith("7db632c"):
        sources.extend(
            [
                "skills/code-review/languages.md",
                "skills/security-audit/web.md",
                "skills/security-audit/infrastructure.md",
            ]
        )
    expected = {}
    for source in sources:
        data = subprocess.check_output(
            ["git", "cat-file", "blob", f"{revision}:{source}"], cwd=ROOT, env=env
        )
        expected[source] = hashlib.sha256(data).hexdigest()
    assert (
        json.loads((ROOT / "security/legacy.json").read_text())[revision[:7]]
        == expected
    )


def add_trust(config: Path) -> dict[str, dict[str, str]]:
    """Simulate Codex approving all hooks in the security section."""
    events = ("pre_tool_use", "session_start", "session_end", "post_tool_use", "stop")
    trust = {f"{config}:{event}:0:0": {"trusted_hash": event} for event in events}
    tables = "\n[hooks.state]\n" + "".join(
        f'[hooks.state.{json.dumps(key)}]\ntrusted_hash = "{record["trusted_hash"]}"\n'
        for key, record in trust.items()
    )
    end = b"# END codex_extensions security"
    installed = config.read_bytes()
    assert installed.count(end) == 1
    config.write_bytes(installed.replace(end, tables.encode() + end))
    return trust


def test_upgrade_after_checkout_update(site: Installation) -> None:
    preview = site.run(*ALL, "--dry-run")
    for flag in ALL:
        assert flag[2:] in preview.lower()
    site.run(*ALL)
    assert not (site.codex / "AGENTS.md").exists()
    history = site.codex / "status/project/project-status.md"
    history.parent.mkdir()
    history.write_bytes(b"saved progress")
    projects = site.hook.parent / "python-projects.txt"
    projects.write_bytes(b"/trusted project\n")
    trust = add_trust(site.config)
    before = site.config.read_bytes() + EXTRA
    site.config.write_bytes(before)
    old_hook = site.hook.read_bytes()
    old_contract = (site.skills / "code-review/contract.md").read_bytes()

    site.update_checkout()
    preview = site.run("--dry-run", "--upgrade")
    for name in ("security", "workflows", "python-hooks"):
        assert name in preview.lower()
    report = site.run("--upgrade")
    config = site.config.read_bytes()
    assert ORIGINAL in config and config.endswith(EXTRA)
    settings = tomllib.loads(config.decode())
    filesystem = settings["permissions"]["personal-dev"]["filesystem"]
    assert filesystem[":workspace_roots"]["**/private-data"] == "deny"
    assert settings["hooks"]["state"] == {
        k: v
        for k, v in trust.items()
        if v["trusted_hash"] not in ("post_tool_use", "stop")
    }
    assert (
        site.hook.read_bytes()
        == (site.checkout / "security/python_hooks.py").read_bytes()
    )
    contract = (site.checkout / "skills/review-output-contract.md").read_bytes()
    for skill in ("critical-review", "code-review", "security-audit"):
        assert (site.skills / skill / "contract.md").read_bytes() == contract
    backups = site.codex / "codex-extensions/backups"
    assert str(backups) in report
    copies = set()
    for path in backups.rglob("*"):
        assert path.stat().st_mode & 0o077 == 0
        if path.is_file():
            copies.add(path.read_bytes())
    assert {before, old_hook, old_contract} <= copies
    upgraded = site.snapshot()
    site.run("--upgrade")
    assert site.snapshot() == upgraded

    # Remove from a newer checkout without first upgrading again.
    with (site.checkout / "skills/save/session.py").open("ab") as stream:
        stream.write(b"\n# Next release\n")
    site.run("--dry-run", *ALL, remove=True)
    site.run(*reversed(ALL), remove=True)
    assert site.config.read_bytes() == ORIGINAL + EXTRA
    assert not (site.skills / "save/session.py").exists()
    assert not (site.skills / "code-review/contract.md").exists()
    assert not site.hook.exists()
    assert not (site.codex / "codex-extensions-guard.py").exists()
    assert history.read_bytes() == b"saved progress"
    assert projects.read_bytes() == b"/trusted project\n"


def test_upgrade_only_installed_packages(site: Installation) -> None:
    assert "security" in site.run("--sessions", "--workflows", ok=False).lower()
    # Accept security and workflows only, then confirm.
    site.run("--interactive", answers="y\nn\ny\nn\ny\n")
    site.update_checkout()
    site.run("--upgrade")
    assert (site.skills / "code-review/contract.md").read_bytes() == (
        site.checkout / "skills/review-output-contract.md"
    ).read_bytes()
    assert not site.hook.parent.exists()
    assert not (site.skills / "save").exists()
    assert set(tomllib.loads(site.config.read_text())["hooks"]) == {"PreToolUse"}
    site.run("--security", remove=True, ok=False)


def test_late_local_edit_blocks_entire_operation(site: Installation) -> None:
    site.run(*ALL)
    site.update_checkout()
    (site.skills / "security-audit/infrastructure.md").write_bytes(b"local edits")
    site.run("--upgrade", "--dry-run", ok=False)
    site.run("--upgrade", ok=False)
    site.run(*ALL, remove=True, ok=False)


def test_private_backups_in_versioned_home(site: Installation) -> None:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(HOME=str(site.home), GIT_CONFIG_NOSYSTEM="1")
    subprocess.run(["git", "init", "-q"], cwd=site.codex, env=env, check=True)
    (site.codex / ".gitignore").write_text("/config.toml\n")
    site.run("--security")
    result = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=all"],
        cwd=site.codex,
        env=env,
        text=True,
        capture_output=True,
        check=True,
    )
    assert "codex-extensions/backups/" not in result.stdout


def test_adjacent_tables_keep_their_own_settings(site: Installation) -> None:
    before = b'[projects."one"]\nname = "one" # no trailing newline'
    added = b'[projects."two"]\ntrust_level = "trusted"\n'
    site.config.write_bytes(before)
    site.run("--security", "--sessions")
    site.config.write_bytes(site.config.read_bytes() + added)
    site.run("--security", "--sessions", remove=True)
    assert tomllib.loads(site.config.read_text())["projects"] == {
        "one": {"name": "one"},
        "two": {"trust_level": "trusted"},
    }
    assert site.config.read_bytes() == before + b"\n" + added


def test_command_change_without_code_change_revokes_only_affected_trust(
    site: Installation,
) -> None:
    site.run("--security", "--sessions")
    guard = site.codex / "codex-extensions-guard.py"
    installed = guard.read_bytes()
    keys = [f"{site.config}:{name}:0:0" for name in ("pre_tool_use", "session_end")]
    trust = "\n[hooks.state]\n" + "".join(
        f'[hooks.state.{json.dumps(key)}]\ntrusted_hash = "fixture"\n' for key in keys
    )
    end = "# END codex_extensions security"
    site.config.write_text(site.config.read_text().replace(end, trust + end))
    profile = site.checkout / "security/profile.toml"
    old = profile.read_text()
    assert old.count("command = @GUARD@") == 1
    profile.write_text(old.replace("command = @GUARD@", 'command = "new-command"'))
    site.run("--upgrade")
    assert guard.read_bytes() == installed
    assert tomllib.loads(site.config.read_text())["hooks"]["state"] == {
        keys[1]: {"trusted_hash": "fixture"}
    }


def test_skill_parent_permission_recovery() -> None:
    with tempfile.TemporaryDirectory(dir=ROOT, prefix=".team's $tools-") as tmp:
        site = Installation(Path(tmp))
        site.run("--security", "--workflows")
        site.update_checkout()
        parents = (site.skills.parent, site.skills)
        fixes = [["chmod", "g-w", "--", str(p)] for p in parents]
        for directory in parents:
            directory.chmod(0o775)

        for flags, remove in (
            (("--dry-run", "--workflows"), False),
            (("--workflows",), False),
            (("--upgrade",), False),
            (("--workflows",), True),
        ):
            output = site.run(*flags, remove=remove, ok=False)
            assert output.count("(0775)") == 2
            assert "group members" in output and "replace" in output
            commands = [
                line.strip()
                for line in output.splitlines()
                if line.strip().startswith("chmod ")
            ]
            assert commands == [shlex.join(args) for args in fixes]
            assert "parent first" in output and "Stop on error" in output
            between = output.split(commands[0], 1)[1].split(commands[1], 1)[0]
            assert "--dry-run" in between and "Recheck" in between

        subprocess.run(fixes[0], check=True)
        preview = site.run("--dry-run", "--workflows", ok=False)
        assert shlex.join(fixes[1]) in preview and shlex.join(fixes[0]) not in preview
        subprocess.run(fixes[1], check=True)
        assert all(p.stat().st_mode & 0o777 == 0o755 for p in parents)
        site.run("--workflows")
        assert "Already up to date" in site.run("--dry-run", "--workflows")


def test_parent_repair_rechecks_replaced_child(site: Installation) -> None:
    site.run("--security", "--workflows")
    parent = site.skills.parent
    parent.chmod(0o775)
    site.skills.chmod(0o775)
    assert site.run("--dry-run", "--workflows", ok=False).count("chmod ") == 2

    # The child can change before the owner secures its parent.
    moved = site.skills.rename(site.home / "moved")
    site.skills.symlink_to(moved, target_is_directory=True)
    parent.chmod(0o755)
    preview = site.run("--dry-run", "--workflows", ok=False)
    assert "symbolic link" in preview and "chmod" not in preview
    assert moved.stat().st_mode & 0o777 == 0o775


def test_inspection_denied(site: Installation, monkeypatch: pytest.MonkeyPatch) -> None:
    site.skills.parent.mkdir(mode=0o700)
    monkeypatch.setattr(manage, "HOME", site.codex)
    original = Path.lstat

    def deny_child(path: Path) -> os.stat_result:
        if path == site.skills:
            raise PermissionError(errno.EACCES, "private detail")
        return original(path)

    monkeypatch.setattr(Path, "lstat", deny_child)
    with pytest.raises(SystemExit) as error:
        manage.check_directories(site.skills.parent, site.skills)
    message = str(error.value)
    assert os.strerror(errno.EACCES) in message and str(site.skills) in message
    assert "private detail" not in message and "chmod" not in message


@pytest.mark.parametrize("mode,who", [(0o707, "o"), (0o777, "go")])
def test_other_write_access(site: Installation, mode: int, who: str) -> None:
    site.skills.parent.mkdir(mode=0o700)
    site.skills.mkdir()
    site.skills.chmod(mode)
    output = site.run("--security", "--sessions", ok=False)
    assert "other users" in output
    assert f"chmod {who}-w -- {shlex.quote(str(site.skills))}" in output


def test_non_directory_has_no_permission_fix(site: Installation) -> None:
    site.skills.parent.write_text("personal file")
    output = site.run("--security", "--workflows", ok=False)
    assert "not a directory" in output and "chmod" not in output


def test_wrong_owner_has_no_permission_fix(
    site: Installation, monkeypatch: pytest.MonkeyPatch
) -> None:
    site.codex.chmod(0o775)
    monkeypatch.setattr(manage, "HOME", site.codex)
    other_uid = site.codex.stat().st_uid + 1
    monkeypatch.setattr(os, "geteuid", lambda: other_uid)
    with pytest.raises(SystemExit, match="owner") as error:
        manage.check_directories()
    assert "chmod" not in str(error.value)


def test_unprintable_path_has_no_permission_fix(
    site: Installation, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(manage, "HOME", site.codex)
    directory = site.home / "two\nlines"
    directory.mkdir()
    directory.chmod(0o775)
    with pytest.raises(SystemExit) as error:
        manage.check_directories(directory)
    message = str(error.value)
    assert r"two\nlines" in message and "chmod" not in message


def test_redirected_home_has_no_permission_fix(site: Installation) -> None:
    site.run("--security", "--workflows")
    site.skills.parent.chmod(0o775)
    alias = site.home.parent / "alias"
    alias.symlink_to(site.home, target_is_directory=True)
    site.home = alias  # Keep the original physical CODEX_HOME.
    output = site.run("--workflows", ok=False)
    assert "redirected" in output and "chmod" not in output


@pytest.mark.parametrize(
    "relative", ["custom codex/codex-extensions", ".agents", ".agents/skills"]
)
def test_redirected_directory_blocks_upgrade(site: Installation, relative: str) -> None:
    site.run(*ALL)
    site.update_checkout()
    directory = site.home / relative
    moved = directory.rename(site.home / "elsewhere")
    directory.symlink_to(moved, target_is_directory=True)
    output = site.run("--upgrade", ok=False)
    assert "symbolic link" in output and "chmod" not in output


def test_migrate_legacy_then_retire_reference(site: Installation) -> None:
    site.run("--security", "--workflows")
    record = site.codex / "codex-extensions/workflows.json"
    record.unlink()
    # Model a previous seven-file package. Only fixed, shipped hashes count.
    legacy = site.checkout / "security/legacy.json"
    version = json.loads(legacy.read_text())["187ad11"]
    for path in site.skills.glob("*/*.md"):
        if path.name not in ("SKILL.md", "contract.md"):
            path.unlink()
            continue
        source = (
            "skills/review-output-contract.md"
            if path.name == "contract.md"
            else "skills/" + path.relative_to(site.skills).as_posix()
        )
        data = b"older version of " + source.encode()
        path.write_bytes(data)
        assert source in version
        version[source] = hashlib.sha256(data).hexdigest()
    legacy.write_text(json.dumps({"187ad11": version}))
    skill = site.skills / "implement-batch/SKILL.md"
    original = skill.read_bytes()
    skill.write_bytes(original + b"local edit")
    site.run("--upgrade", ok=False)
    skill.write_bytes(original)
    site.run("--upgrade")
    reference = site.skills / "code-review/languages.md"
    assert (
        reference.read_bytes()
        == (site.checkout / "skills/code-review/languages.md").read_bytes()
    )
    assert record.exists()
    assert len(list(site.skills.glob("*/*.md"))) == 10

    # A future installer drops a reference. It may retire only the unchanged copy.
    package = site.checkout / "security/extensions.py"
    content = package.read_text()
    active = '("SKILL.md", "languages.md")'
    assert content.count(active) == 1
    package.write_text(content.replace(active, '("SKILL.md",)'))
    other = reference.with_name("my-notes.md")
    other.write_bytes(b"keep me")
    saved = reference.read_bytes()
    reference.write_bytes(b"my changes")
    site.run("--upgrade", ok=False)
    reference.write_bytes(saved)
    site.run("--upgrade")
    assert not reference.exists()
    assert other.read_bytes() == b"keep me"
    assert any(
        p.read_bytes() == saved
        for p in (site.codex / "codex-extensions/backups").rglob("languages.md")
    )


@pytest.mark.parametrize("diverge", [False, True])
def test_rollback_respects_hook_trust(site: Installation, diverge: bool) -> None:
    site.run("--security", "--python-hooks")
    event = f"{site.config}:stop:0:0"
    end = "# END codex_extensions security"
    trust = f'\n[hooks.state]\n[hooks.state.{json.dumps(event)}]\ntrusted_hash = "fixture"\n'
    before = site.config.read_text().replace(end, trust + end)
    site.config.write_text(before)
    old = site.hook.read_bytes()
    site.update_checkout()
    # Observe the real transaction after each write. Fail the last record
    # write, optionally simulating another editor changing the installed hook.
    probe = """
import sys, tomllib
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import installer, transaction
hook = installer.HOME / 'python-hooks/python_hooks.py'
original = hook.read_bytes()
write = transaction.write
def checked(path, expected, new):
    if path.name == "python-hooks.json":
        assert hook.read_bytes() != original
        if sys.argv[2] == "True":
            hook.write_bytes(b"concurrent change")
        raise OSError("fixture failure")
    write(path, expected, new)
    state = tomllib.loads(installer.CONFIG.read_text())["hooks"].get("state", {})
    assert hook.read_bytes() == original or not state
transaction.write = checked
try:
    installer.run("install", ["--upgrade"])
except OSError as error:
    assert str(error) == "fixture failure"
else:
    raise AssertionError("record write did not fail")
"""
    subprocess.run(
        [
            "/usr/bin/python3",
            "-I",
            "-B",
            "-c",
            probe,
            str(site.checkout / "security"),
            str(diverge),
        ],
        env={
            "HOME": str(site.home),
            "CODEX_HOME": str(site.codex),
            "PATH": str(site.home.parent),
        },
        umask=0o077,
        check=True,
    )
    if diverge:
        assert site.hook.read_bytes() == b"concurrent change"
        assert event not in tomllib.loads(site.config.read_text())["hooks"]["state"]
    else:
        assert site.hook.read_bytes() == old
        assert site.config.read_text() == before
        site.run("--upgrade")
