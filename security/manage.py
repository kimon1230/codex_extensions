"""Install snapshots of security code and an explicit, reversible TOML profile."""

import json
import os
import shlex
import shutil
import stat
import sys
import tempfile
import tomllib
from pathlib import Path

SOURCE = Path(__file__).resolve().parent
HOME = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").resolve()
CONFIG = HOME / "config.toml"
GUARD = HOME / "codex-extensions-guard.py"
RULE = HOME / "rules" / "codex-extensions.rules"
HEADER = b'default_permissions = "personal-dev" # codex_extensions\n'


def check_directories(*directories: Path) -> None:
    """Check existing installation directories without changing user permissions."""
    for directory in (HOME, *directories):
        try:
            info = directory.lstat()
        except FileNotFoundError:
            continue
        if (
            not stat.S_ISDIR(info.st_mode)
            or info.st_uid != os.geteuid()
            or info.st_mode & 0o022
        ):
            raise SystemExit(f"Unsafe directory: {directory}. Review manually.")


def runtime_access(legacy: bool) -> str:
    """Bubblewrap re-execs the resolved CLI inside the restricted filesystem."""
    cli = shutil.which("codex")
    if not cli:
        raise SystemExit("Codex must be on PATH to locate the sandbox runtime.")
    binary = Path(cli).resolve(strict=True)
    # Keep the grant stable across standalone upgrades. Never grant HOME or
    # CODEX_HOME based on a launcher found on PATH.
    directory = binary
    if binary.parent.name == "bin" and len(binary.parents) >= 5:
        releases = binary.parents[2]
        if releases.parts[-3:] == ("packages", "standalone", "releases"):
            directory = releases
            if not legacy:
                daemon = releases.parents[1] / "app-server-daemon" / "releases"
                if daemon.resolve() != daemon:
                    raise SystemExit("Refusing redirected daemon releases directory.")
                return "\n".join(
                    f'{json.dumps(str(path), ensure_ascii=False)} = "read"'
                    for path in (releases, daemon)
                )
    return f'{json.dumps(str(directory), ensure_ascii=False)} = "read"'


def block(legacy: bool = False) -> bytes:
    template = (SOURCE / "profile.toml").read_text()
    template = template.replace("@RUNTIME@", runtime_access(legacy))
    command = shlex.join(["/usr/bin/python3", "-I", str(GUARD)])
    for key, value in {
        "PLANS": HOME / "plans",
        "STATUS": HOME / "status",
        "GUARD": command,
    }.items():
        template = template.replace(
            f"@{key}@", json.dumps(str(value), ensure_ascii=False)
        )
    return b"\n" + template.encode()


def trust_table(key: str, record: object) -> bytes:
    """Return the recognized Codex table only for a complete trust record."""
    if isinstance(record, dict) and set(record) == {"trusted_hash"}:
        value = record["trusted_hash"]
        if isinstance(value, str) and value:
            name = json.dumps(key, ensure_ascii=False)
            digest = json.dumps(value, ensure_ascii=False)
            return f"[hooks.state.{name}]\ntrusted_hash = {digest}\n".encode()
    raise SystemExit("Hook trust record changed. Review manually.")


def managed_section(before: bytes) -> tuple[bytes, bytes] | None:
    """Accept only known templates plus Codex's own trust table for this hook."""
    end = b"# END codex_extensions security\n"
    if not before.startswith(HEADER) or before.count(end) != 1:
        return None
    body = before.split(end, 1)[0]
    current = block().removesuffix(end)
    for prefix in (current, block(legacy=True).removesuffix(end)):
        if body.count(prefix) != 1:
            continue
        extra = body.split(prefix, 1)[1]
        if extra:
            if not extra.lstrip().startswith(b"[hooks.state]"):
                return None
            state = tomllib.loads(extra.decode())
            records = state["hooks"]["state"]
            allowed = {f"{CONFIG}:pre_tool_use:0:0"}
            if b"# BEGIN codex_extensions python-hooks" in before:
                allowed.update(
                    f"{CONFIG}:{event}:0:0" for event in ("post_tool_use", "stop")
                )
            if b"# BEGIN codex_extensions sessions" in before:
                allowed.update(
                    f"{CONFIG}:{event}:0:0"
                    for event in ("session_start", "session_end")
                )
            if state != {"hooks": {"state": records}} or not records.keys() <= allowed:
                return None
            remaining = extra.lstrip().removeprefix(b"[hooks.state]\n")
            for key, record in records.items():
                table = trust_table(key, record)
                remaining = remaining.lstrip()
                if not remaining.startswith(table):
                    return None
                remaining = remaining[len(table) :]
            if remaining.strip():
                return None
        return prefix + extra + end, current + extra + end
    return None


def replace_config(before: bytes, after: bytes) -> None:
    tomllib.loads(after.decode())
    with tempfile.NamedTemporaryFile(dir=HOME, delete=False) as tmp:
        tmp.write(after)
    try:
        if CONFIG.read_bytes() != before:
            raise SystemExit("Config changed during installation. Retry.")
        os.replace(tmp.name, CONFIG)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def main(action: str) -> None:
    check_directories(RULE.parent)
    for path in (CONFIG, GUARD, RULE, RULE.parent, HOME / "plans", HOME / "status"):
        if path.is_symlink():
            raise SystemExit(f"Refusing symlink: {path}")
    before = CONFIG.read_bytes()
    if action == "remove" and any(
        b"# BEGIN codex_extensions " + name in before
        for name in (b"sessions", b"workflows", b"python-hooks")
    ):
        raise SystemExit(
            "Remove --workflows, --python-hooks and --sessions before --security."
        )
    settings = tomllib.loads(before.decode())
    managed = managed_section(before)
    assets = {
        GUARD: (SOURCE / "guard.py").read_bytes(),
        RULE: (SOURCE / "git.rules").read_bytes(),
    }
    if managed:
        section, updated = managed
        if any(
            not path.is_file() or path.read_bytes() != data
            for path, data in assets.items()
        ):
            raise SystemExit("Security assets differ. Review manually.")
        if action == "install":
            if section != updated:
                replace_config(before, before.replace(section, updated, 1))
                print("Added read-only daemon runtime access. Restart Codex.")
                return
            print("Already installed. Check /hooks in Codex.")
            return
        after = before[len(HEADER) :].replace(section, b"", 1)
        replace_config(before, after)
        for path in assets:
            path.unlink()
        print("Security profile and guard removed.")
        return
    if action == "remove":
        if HEADER in before or b"BEGIN codex_extensions security" in before:
            raise SystemExit("Managed configuration changed. Review manually.")
        print("No managed security configuration found.")
        return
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
    if any(
        path.exists() or path.is_symlink() for path in (*assets, HOME / "hooks.json")
    ):
        raise SystemExit("Existing hook or managed asset. Review manually.")
    if not all((HOME / name).is_dir() for name in ("plans", "status")):
        raise SystemExit("Create plans and status directories first.")
    RULE.parent.mkdir(exist_ok=True)
    created = []
    try:
        for path, data in assets.items():
            with path.open("xb") as stream:
                created.append(path)
                stream.write(data)
        replace_config(before, HEADER + before + block())
    except BaseException:
        for path in created:
            path.unlink()
        raise
    print("Installed. Restart Codex and review the guard with /hooks.")


if __name__ == "__main__":
    if sys.argv[1:] not in (["install"], ["remove"]):
        raise SystemExit("Usage: manage.py install|remove")
    main(sys.argv[1])
