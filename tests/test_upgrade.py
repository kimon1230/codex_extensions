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
        self.workflows = self.codex / "codex-extensions/workflows.json"
        self.sessions = self.codex / "codex-extensions/sessions.json"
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

    def workflow_files(self) -> dict[Path, bytes]:
        source = self.checkout / "skills"
        reviews = ("critical-review", "code-review", "security-audit")
        files = {
            self.skills / name / path.name: path.read_bytes()
            for name in (*reviews, "implement-batch")
            for path in (source / name).glob("*.md")
        }
        for name in reviews:
            files[self.skills / name / "contract.md"] = (
                source / "review-output-contract.md"
            ).read_bytes()
        assert len(files) == 10
        return files

    def save_files(self) -> dict[Path, bytes]:
        return {
            self.skills
            / "save"
            / name: (self.checkout / "skills/save" / name).read_bytes()
            for name in ("SKILL.md", "session.py")
        }

    def backup_folder(self, report: str) -> Path:
        (folder,) = (
            Path(line.removeprefix("Backup: "))
            for line in report.splitlines()
            if line.startswith("Backup: ")
        )
        assert folder.parent == self.codex / "codex-extensions/backups"
        for path in (folder, *folder.rglob("*")):
            assert path.stat().st_mode & 0o077 == 0
        return folder


@pytest.fixture
def site() -> Iterator[Installation]:
    with tempfile.TemporaryDirectory(dir=ROOT, prefix=".upgrade-") as tmp:
        yield Installation(Path(tmp))


@pytest.mark.parametrize(
    "revision",
    [
        "fe6c3d62d2707f45a47c1574ba7feb78ccbd659e04e88bac6b1773a018200d09",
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
    if not revision.startswith("187ad11"):
        sources.extend(
            [
                "skills/code-review/languages.md",
                "skills/security-audit/web.md",
                "skills/security-audit/infrastructure.md",
            ]
        )
    if revision.startswith("fe6c3d6"):
        sources = [
            s for s in sources if not s.startswith(("security/", "skills/save/"))
        ]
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


def add_trust(
    config: Path,
    events: tuple[str, ...] = (
        "pre_tool_use",
        "session_start",
        "session_end",
        "post_tool_use",
        "stop",
    ),
) -> dict[str, dict[str, str]]:
    """Simulate Codex approving all hooks in the security section."""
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
    backup = site.backup_folder(report)
    assert (backup / "codex/config.toml").read_bytes() == before
    assert (backup / "codex/python-hooks/python_hooks.py").read_bytes() == old_hook
    for skill in ("critical-review", "code-review", "security-audit"):
        assert (site.skills / skill / "contract.md").read_bytes() == contract
        assert (backup / "skills" / skill / "contract.md").read_bytes() == old_contract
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
    for path, data in site.save_files().items():
        assert path.read_bytes() == data
    assert set(tomllib.loads(site.config.read_text())["hooks"]) == {"PreToolUse"}
    site.run("--security", remove=True, ok=False)


@pytest.mark.parametrize("personal", [False, True])
def test_standalone_workflow_lifecycle(site: Installation, personal: bool) -> None:
    for name in ("plans", "status"):
        (site.codex / name).rmdir()
    if personal:
        event = json.dumps(f"{site.config}:stop:0:0")
        site.config.write_text(
            'sandbox_mode = "workspace-write"\n[[hooks.Stop]]\n[[hooks.Stop.hooks]]\n'
            'type = "command"\ncommand = "true"\n'
            f'[hooks.state.{event}]\ntrusted_hash = "mine"\n'
        )
        (site.codex / "hooks.json").write_text('{"hooks": {}}')
        (site.codex / "AGENTS.md").write_text("Personal instructions")
    else:
        site.config.unlink()

    def settings() -> dict[Path, tuple[int, int, bytes | Path | None]]:
        return {
            p: info
            for p, info in site.snapshot().items()
            if p.parent == site.codex and p != site.workflows.parent
        }

    def check_install() -> None:
        assert settings() == original
        files = site.workflow_files()
        assert {
            p: p.read_bytes() for p in site.skills.rglob("*") if p.is_file()
        } == files | site.save_files()
        assert json.loads(site.workflows.read_bytes()) == {
            "version": 1,
            "config": str(site.config),
            "section": hashlib.sha256(b"").hexdigest(),
            "files": {
                str(p): hashlib.sha256(data).hexdigest() for p, data in files.items()
            },
        }
        save = json.loads(site.sessions.read_bytes())
        assert save["section"] == hashlib.sha256(b"").hexdigest()
        assert save["files"] == {
            str(p): hashlib.sha256(data).hexdigest()
            for p, data in site.save_files().items()
        }

    def check_backup(report: str, record: bytes, files: dict[Path, bytes]) -> Path:
        backup = site.backup_folder(report)
        assert (backup / "codex/codex-extensions/workflows.json").read_bytes() == record
        for path, data in files.items():
            copy = backup / "skills" / path.relative_to(site.skills)
            assert copy.read_bytes() == data
        return backup

    original = settings()
    preview = site.run("--dry-run", "--workflows")
    for path in (
        *site.workflow_files(),
        *site.save_files(),
        site.workflows,
        site.sessions,
    ):
        assert str(path) in preview
    assert str(site.config) not in preview
    if personal:
        report = site.run("--interactive", answers="n\nn\ny\nn\ny\n")
    else:
        report = site.run("--workflows")
    assert "fresh Codex session" in report and "/hooks" not in report
    check_install()
    installed = site.snapshot()
    site.run("--workflows")
    assert site.snapshot() == installed

    contract = site.checkout / "skills/review-output-contract.md"
    for flag in ("--workflows", "--upgrade"):
        record = site.workflows.read_bytes()
        contracts = {
            p: data
            for p, data in site.workflow_files().items()
            if p.name == "contract.md"
        }
        contract.write_bytes(contract.read_bytes() + b"\nUpdated contract\n")
        site.run(flag, "--dry-run")
        check_backup(site.run(flag), record, contracts)
        check_install()

    site.run("--workflows", "--dry-run", remove=True)
    record = site.workflows.read_bytes()
    files = site.workflow_files() | site.save_files()
    saved = site.sessions.read_bytes()
    backup = check_backup(site.run("--workflows", remove=True), record, files)
    assert (backup / "codex/codex-extensions/sessions.json").read_bytes() == saved
    site.run("--workflows", remove=True)
    assert settings() == original
    assert not site.sessions.exists() and not site.workflows.exists()
    assert not any(site.skills.iterdir())


def test_installed_checkpoint_survives_workflow_removal(site: Installation) -> None:
    site.config.unlink()
    site.run("--workflows")
    env = {
        "HOME": str(site.home),
        "CODEX_HOME": str(site.codex),
        "PATH": os.defpath,
        "GIT_CONFIG_NOSYSTEM": "1",
    }
    project = site.home / "project"
    subprocess.run(["git", "init", "-q", project], check=True, env=env)
    helper = ["/usr/bin/python3", "-I", site.skills / "save/session.py"]
    path = subprocess.check_output([*helper, "paths"], cwd=project, env=env, text=True)
    history = site.codex / "status/project"
    assert Path(path.strip()) == history
    checkpoint = {
        "task": "Manual workflow checkpoint",
        "entries": [{"type": "observation", "title": "First run", "what": "Verified"}],
        "next": "None",
    }
    subprocess.run(
        [*helper, "save"],
        cwd=project,
        env=env,
        check=True,
        text=True,
        input=json.dumps(checkpoint),
    )
    site.run("--workflows", remove=True)
    for name in ("session-progress.md", "project-status.md"):
        assert checkpoint["task"] in (history / name).read_text()
    assert not site.config.exists() and not site.sessions.exists()


@pytest.mark.parametrize("first", ["--sessions", "--workflows"])
def test_shared_save_lifecycle(site: Installation, first: str) -> None:
    second = "--workflows" if first == "--sessions" else "--sessions"
    site.run("--security", first)
    site.run(second, "--dry-run")
    site.run(second)
    trust = add_trust(site.config, ("pre_tool_use", "session_start", "session_end"))
    original = site.config.read_bytes()
    helper = site.skills / "save/session.py"
    installed = helper.read_bytes()
    source = site.checkout / "skills/save/session.py"
    source.write_bytes(installed + b"\n# New version\n")
    site.update_checkout()
    site.run("--workflows")
    assert site.config.read_bytes() == original
    assert helper.read_bytes() == installed

    site.run(first, remove=True)
    assert helper.read_bytes() == installed
    assert (site.skills / "save/SKILL.md").is_file() and site.sessions.exists()
    settings = tomllib.loads(site.config.read_text())
    grants = settings["permissions"]["personal-dev"]["filesystem"]
    assert grants[str(helper.parent)] == {".": "read"}
    hooks = settings["hooks"]
    if first == "--sessions":
        assert set(hooks) == {"PreToolUse", "state"}
        assert hooks["state"] == {
            k: v for k, v in trust.items() if v["trusted_hash"] == "pre_tool_use"
        }
        assert site.workflows.exists()
    else:
        assert set(hooks) == {"PreToolUse", "state", "SessionStart", "SessionEnd"}
        assert hooks["state"] == trust
        assert not site.workflows.exists()
    snapshot = site.snapshot()
    site.run(first, remove=True)
    assert site.snapshot() == snapshot
    site.run("--upgrade")
    assert helper.read_bytes() == source.read_bytes()
    hooks = tomllib.loads(site.config.read_text())["hooks"]
    assert list(hooks["state"].values()) == [{"trusted_hash": "pre_tool_use"}]
    site.run(second, remove=True)
    assert not helper.parent.exists() and not site.sessions.exists()
    site.run("--security", remove=True)
    assert site.config.read_bytes() == ORIGINAL


@pytest.mark.parametrize("conflict", ["trust", "hook", "hooks.json"])
def test_manual_save_does_not_authorize_session_hooks(
    site: Installation, conflict: str
) -> None:
    site.run("--security", "--workflows")
    if conflict == "trust":
        add_trust(site.config, ("session_start",))
    elif conflict == "hook":
        site.config.write_bytes(site.config.read_bytes() + b"\n[[hooks.SessionEnd]]\n")
    else:
        (site.codex / "hooks.json").write_bytes(b"{}")
    assert "Existing" in site.run("--sessions", ok=False)


@pytest.mark.parametrize("flags", [("--sessions",), ("--sessions", "--security")])
@pytest.mark.parametrize("missing", ["workflows", "sessions"])
def test_session_removal_requires_recorded_grants(
    site: Installation, flags: tuple[str, ...], missing: str
) -> None:
    if missing == "workflows":
        site.run("--security", "--workflows", "--sessions")
        add_trust(site.config, ("pre_tool_use", "session_start", "session_end"))
    else:
        site.run("--security", "--sessions")
    original = site.config.read_bytes()
    grant = manage.managed_section(original, missing)
    assert grant
    site.config.write_bytes(original.replace(grant, b""))
    for preview in (("--dry-run",), ()):
        assert f"Missing {missing} configuration" in site.run(
            *flags, *preview, remove=True, ok=False
        )


def test_workflow_removal_rejects_edited_manual_grant(site: Installation) -> None:
    site.run("--security", "--workflows")
    original = site.config.read_bytes()
    grant = manage.managed_section(original, "sessions")
    assert grant.count(b'"read"') == 1
    site.config.write_bytes(
        original.replace(grant, grant.replace(b'"read"', b' "read"'))
    )
    assert "Cannot verify sessions" in site.run("--workflows", remove=True, ok=False)
    site.config.write_bytes(original)
    site.run("--workflows", remove=True)
    assert not site.sessions.exists() and not (site.skills / "save").exists()


@pytest.mark.parametrize(
    "event, external", [("SessionStart", False), ("SessionEnd", True)]
)
@pytest.mark.parametrize("prefix, separator", [("", "/"), ("", "//./"), ("/", "/")])
def test_personal_session_hook_protects_helper(
    site: Installation, event: str, external: bool, prefix: str, separator: str
) -> None:
    helper = site.skills / "save/session.py"
    hooks_file = site.codex / "hooks.json" if external else site.config
    key = "session_end" if external else "session_start"
    trust = f'[hooks.state.{json.dumps(f"{hooks_file}:{key}:0:0")}]\ntrusted_hash = "personal"\n'

    def register(script: Path) -> None:
        argument = f"{prefix}{script.parent}{separator}{script.name}"
        command = shlex.join(["/usr/bin/python3", "-I", argument, "hook"])
        if external:
            handler = {"type": "command", "command": command}
            hooks_file.write_text(
                json.dumps({"hooks": {event: [{"hooks": [handler]}]}})
            )
            site.config.write_text(trust)
        else:
            site.config.write_text(
                f"[[hooks.{event}]]\n[[hooks.{event}.hooks]]\n"
                f'type = "command"\ncommand = {json.dumps(command)}\n' + trust
            )

    register(helper)
    assert event in site.run("--workflows", ok=False)
    other = site.home / "personal/session.py"
    register(other)
    site.run("--workflows")
    register(helper)
    # An unchanged executable needs no new approval.
    site.update_checkout()
    site.run("--workflows")
    source = site.checkout / "skills/save/session.py"
    source.write_bytes(source.read_bytes() + b"\n# Updated helper\n")
    assert event in site.run("--upgrade", "--dry-run", ok=False)
    assert event in site.run("--workflows", ok=False)
    assert event in site.run("--workflows", remove=True, ok=False)

    register(other)
    settings = {path: path.read_bytes() for path in {site.config, hooks_file}}
    site.run("--upgrade")
    assert helper.read_bytes() == source.read_bytes()
    site.run("--workflows", remove=True)
    assert all(path.read_bytes() == data for path, data in settings.items())


@pytest.mark.parametrize(
    "content",
    [
        b'{"hooks":',
        b'{"hooks":{"SessionStart":[{"hooks":{}}]}}',
        b'{"hooks":{"SessionEnd":[{"hooks":[{"command":"python3 -I $HOME/.agents/skills/save/session.py hook"}]}]}}',
    ],
)
def test_personal_session_hook_refusal_without_config(
    site: Installation, content: bytes
) -> None:
    site.config.unlink()
    external = site.codex / "hooks.json"
    external.write_bytes(content)
    report = site.run("--workflows", ok=False)
    assert str(external) in report
    assert content.decode() not in report


@pytest.mark.parametrize("managed", [False, True])
def test_upgrade_workflows_without_save(site: Installation, managed: bool) -> None:
    if managed:
        site.run("--security", "--workflows")
    else:
        site.run("--workflows")
    # The previous ten-file group had the same receipt and no save dependency.
    for file in site.save_files():
        file.unlink()
    (site.skills / "save").rmdir()
    site.sessions.unlink()
    if managed:
        config = site.config.read_bytes()
        site.config.write_bytes(
            config.replace(manage.managed_section(config, "sessions"), b"")
        )
    site.run("--upgrade", "--dry-run")
    site.run("--upgrade")
    assert site.sessions.exists()
    for path, data in site.save_files().items():
        assert path.read_bytes() == data
    assert b"SessionStart" not in site.config.read_bytes()
    site.run("--workflows", remove=True)
    assert not site.sessions.exists()


@pytest.mark.parametrize(
    "damage", ["unowned", "edited", "missing receipt", "missing grant"]
)
def test_refuse_unverified_save(site: Installation, damage: str) -> None:
    helper = site.skills / "save/session.py"
    if damage == "unowned":
        helper.parent.mkdir(parents=True)
        for directory in (site.skills.parent, site.skills, helper.parent):
            directory.chmod(0o700)
        helper.write_bytes(b"my helper")
        assert "Existing destination" in site.run("--workflows", ok=False)
        return
    site.run("--security", "--workflows")
    if damage == "edited":
        helper.write_bytes(b"my edits")
    elif damage == "missing receipt":
        site.sessions.unlink()
    else:
        config = site.config.read_bytes()
        site.config.write_bytes(
            config.replace(manage.managed_section(config, "sessions"), b"")
        )
    site.run("--upgrade", ok=False)
    site.run("--sessions", ok=False)
    site.run("--workflows", remove=True, ok=False)


def test_workflows_require_safe_home_and_valid_settings(site: Installation) -> None:
    site.config.write_text("[broken")
    site.run("--workflows", ok=False)
    site.config.unlink()
    site.run("--security", "--workflows", ok=False)
    site.codex = site.home / "missing codex"
    assert "Create" in site.run("--workflows", ok=False)


@pytest.mark.parametrize("partial", [False, True])
def test_unrecorded_workflow_recovery(site: Installation, partial: bool) -> None:
    site.skills.parent.mkdir(mode=0o700)
    site.skills.mkdir(mode=0o700)
    files = site.workflow_files()
    if partial:
        reference = site.skills / "security-audit/web.md"
        files = {reference: files[reference]}
    other = site.skills / "personal/SKILL.md"
    for path, data in {**files, other: b"personal skill"}.items():
        path.parent.mkdir(mode=0o700, exist_ok=True)
        path.write_bytes(data)
    before = site.snapshot()
    for remove in (False, True):
        for flags in (("--dry-run", "--workflows"), ("--workflows",)):
            report = site.run(*flags, remove=remove, ok=False)
            assert "original Codex home" in report
    assert "No managed extras" in site.run("--upgrade")
    assert site.snapshot() == before

    # Manually move the unverified copies outside skill discovery.
    saved = site.home / "private copies"
    saved.mkdir(mode=0o700)
    for folder in {path.parent for path in files}:
        folder.rename(saved / folder.name)
    site.run("--workflows", "--dry-run")
    site.run("--workflows")
    notes = site.skills / "code-review/notes.md"
    notes.write_bytes(b"personal notes")
    site.run("--workflows", remove=True)
    removed = site.snapshot()
    site.run("--workflows", remove=True)
    assert site.snapshot() == removed
    assert notes.read_bytes() == b"personal notes"
    assert site.snapshot()[other] == before[other]
    for path, data in files.items():
        assert (saved / path.relative_to(site.skills)).read_bytes() == data
        assert not path.exists()


def test_upgrade_ignores_workflows_managed_by_another_home(site: Installation) -> None:
    site.run("--security")
    security_home = site.codex
    site.codex = site.home / "another codex"
    site.codex.mkdir(mode=0o700)
    site.run("--workflows")
    (site.skills / "code-review").chmod(0o775)
    before = site.snapshot()
    site.codex = security_home
    site.update_checkout()
    site.run("--upgrade")
    assert b"**/private-data" in site.config.read_bytes()
    after = site.snapshot()
    for path in before:
        if not path.is_relative_to(site.codex):
            assert after[path] == before[path]


def test_standalone_workflow_conversion(site: Installation) -> None:
    site.run("--workflows")
    assert "--dry-run --security --workflows" in site.run("--security", ok=False)
    for flag in ("--sessions", "--python-hooks"):
        assert "--dry-run --security --workflows" in site.run(flag, ok=False)
        assert "--security" in site.run("--workflows", flag, ok=False)
    site.config.write_bytes(b'sandbox_mode = "read-only"\n')
    assert "sandbox" in site.run("--security", "--workflows", ok=False)
    site.config.write_bytes(ORIGINAL)
    site.run("--security", "--workflows", "--dry-run")
    assert "/hooks" in site.run("--security", "--workflows")
    config = site.config.read_bytes()
    filesystem = tomllib.loads(config.decode())["permissions"]["personal-dev"][
        "filesystem"
    ]
    for directory in {p.parent for p in site.workflow_files() | site.save_files()}:
        assert filesystem[str(directory)] == {".": "read"}
    site.update_checkout()
    site.run("--workflows")
    assert site.config.read_bytes() == config
    site.run("--security", remove=True, ok=False)
    site.run("--security", "--workflows", remove=True)
    assert site.config.read_bytes() == ORIGINAL


@pytest.mark.parametrize(
    "damage", ["missing", "edited", "record", "wrong home", "unsafe directory"]
)
def test_unverified_standalone_workflows(site: Installation, damage: str) -> None:
    site.run("--workflows")
    asset = site.skills / "security-audit/web.md"
    if damage == "missing":
        asset.unlink()
    elif damage == "edited":
        asset.write_bytes(b"my edits")
    elif damage == "record":
        site.workflows.write_bytes(b"{")
    elif damage == "wrong home":
        site.codex = site.codex.rename(site.home / "moved codex")
    else:
        asset.parent.chmod(0o775)
    site.update_checkout()
    reports = (
        site.run("--workflows", ok=False),
        site.run("--upgrade", ok=False),
        site.run("--workflows", remove=True, ok=False),
        site.run("--security", "--workflows", ok=False),
    )
    for report in reports:
        assert ("original Codex home" in report) == (damage == "wrong home")


@pytest.mark.parametrize(
    "section, linked", [("security", False), ("security", True), ("workflows", True)]
)
def test_missing_managed_section_is_not_standalone(
    site: Installation, section: str, linked: bool
) -> None:
    if linked:
        site.run("--security", "--workflows")
    else:
        site.run("--security")
    config = site.config.read_bytes()
    block = manage.managed_section(config, section)
    assert block
    config = config.replace(block, b"")
    if section == "security":
        config = config.removeprefix(manage.HEADER)
    site.config.write_bytes(config)
    site.run("--workflows", ok=False)
    site.run("--upgrade", ok=False)
    site.run("--workflows", remove=True, ok=False)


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
    for path in site.workflow_files():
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
    assert len(list(site.skills.glob("*/*.md"))) == 11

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


def fail_record_write(site: Installation, flag: str, checks: str, *args: str) -> None:
    probe = f"""
import sys, tomllib
sys.path.insert(0, sys.argv[1])
import installer, transaction
write = transaction.write
{checks}
transaction.write = checked
try:
    installer.run("install", [sys.argv[2]])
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
            flag,
            *args,
        ],
        env={
            "HOME": str(site.home),
            "CODEX_HOME": str(site.codex),
            "PATH": str(site.home.parent),
        },
        umask=0o077,
        check=True,
    )


def test_rollback_standalone_workflow_install(site: Installation) -> None:
    site.config.unlink()
    checks = """
def checked(path, expected, new):
    if path.name == "sessions.json":
        assert len(list(transaction.SKILLS.glob("*/*.md"))) == 11
        raise OSError("fixture failure")
    write(path, expected, new)
"""
    fail_record_write(site, "--workflows", checks)
    assert not site.config.exists() and not site.workflows.exists()
    assert not any(site.skills.iterdir())
    site.run("--workflows")
    assert site.workflows.exists()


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
    checks = """
hook = installer.HOME / 'python-hooks/python_hooks.py'
original = hook.read_bytes()
def checked(path, expected, new):
    if path.name == "python-hooks.json":
        assert hook.read_bytes() != original
        if sys.argv[3] == "True":
            hook.write_bytes(b"concurrent change")
        raise OSError("fixture failure")
    write(path, expected, new)
    state = tomllib.loads(installer.CONFIG.read_text())["hooks"].get("state", {})
    assert hook.read_bytes() == original or not state
"""
    fail_record_write(site, "--upgrade", checks, str(diverge))
    if diverge:
        assert site.hook.read_bytes() == b"concurrent change"
        assert event not in tomllib.loads(site.config.read_text())["hooks"]["state"]
    else:
        assert site.hook.read_bytes() == old
        assert site.config.read_text() == before
        site.run("--upgrade")
