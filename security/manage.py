"""Install snapshots of security code and an explicit, reversible TOML profile."""

import json
import os
import shlex
import shutil
import stat
import tomllib
from pathlib import Path

SOURCE = Path(__file__).resolve().parent
HOME = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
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


def managed_section(config: bytes, kind: str) -> bytes:
    """Locate one complete block, including only the separator we inserted."""
    begin = f"# BEGIN codex_extensions {kind}".encode()
    end = f"# END codex_extensions {kind}".encode()
    if begin not in config and end not in config:
        if kind != "security" or HEADER not in config:
            return b""
    prefix = (b"\n\n" if kind == "security" else b"\n") + begin + b"\n"
    start = config.find(prefix)
    finish = config.find(end + b"\n")
    if (
        config.count(begin) != 1
        or config.count(end) != 1
        or start < 0
        or finish <= start
        or (kind == "security" and not config.startswith(HEADER))
    ):
        raise SystemExit(f"Ambiguous {kind} settings. Review manually.")
    return config[start : finish + len(end) + 1]


SECURITY_END = b"# END codex_extensions security\n"


def split_trust(section: bytes, installed: set[str]) -> tuple[bytes, bytes]:
    """Codex may insert its own trust tables just before the security end marker."""
    if b"[hooks.state]\n" not in section:
        return section, b""
    body, marker, tables = section.removesuffix(SECURITY_END).partition(
        b"[hooks.state]\n"
    )
    base = body.rstrip(b"\n") + b"\n"
    extra = body[len(base) :] + marker + tables
    allowed = {f"{CONFIG}:pre_tool_use:0:0"}
    if "python-hooks" in installed:
        allowed.update(f"{CONFIG}:{e}:0:0" for e in ("post_tool_use", "stop"))
    if "sessions" in installed:
        allowed.update(f"{CONFIG}:{e}:0:0" for e in ("session_start", "session_end"))
    state = tomllib.loads(extra.decode())
    records = state["hooks"]["state"]
    if state != {"hooks": {"state": records}} or not records.keys() <= allowed:
        raise SystemExit("Unexpected hook trust entries. Review manually.")
    remaining = tables
    for key, record in records.items():
        table = trust_table(key, record)
        remaining = remaining.lstrip()
        if not remaining.startswith(table):
            raise SystemExit("Hook trust layout changed. Review manually.")
        remaining = remaining[len(table) :]
    if remaining.strip():
        raise SystemExit("Hook trust layout changed. Review manually.")
    return base + SECURITY_END, extra
