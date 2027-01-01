"""Manage the user save skill and its two inline lifecycle events."""

import json
import shlex
import sys
import tomllib
from pathlib import Path

from manage import CONFIG, HOME, SOURCE, check_directories, replace_config, trust_table

DEST = Path.home() / ".agents/skills/save"
SRC = SOURCE.parent / "skills/save"
FILES = ("session.py", "SKILL.md")
BEGIN = "# BEGIN codex_extensions sessions"


def section() -> bytes:
    command = shlex.join(["/usr/bin/python3", "-I", str(DEST / "session.py"), "hook"])
    handler = f'type = "command"\ncommand = {json.dumps(command, ensure_ascii=False)}\ntimeout = 10'
    return f"""
{BEGIN}
[permissions.personal-dev.filesystem.{json.dumps(str(DEST), ensure_ascii=False)}]
"." = "read"

[[hooks.SessionStart]]
matcher = "^(startup|resume|compact)$"
[[hooks.SessionStart.hooks]]
{handler}

[[hooks.SessionEnd]]
[[hooks.SessionEnd.hooks]]
{handler}
# END codex_extensions sessions
""".encode()


def remove_trust(
    text: bytes, events: tuple[str, ...] = ("session_start", "session_end")
) -> bytes:
    expected = tomllib.loads(text.decode())
    records = expected.get("hooks", {}).get("state", {})
    if not isinstance(records, dict):
        raise SystemExit("Hook trust state changed. Review manually.")
    for event in events:
        key = f"{CONFIG}:{event}:0:0"
        if key not in records:
            continue
        table = trust_table(key, records.pop(key))
        if text.count(b"\n" + table) != 1:
            raise SystemExit("Hook trust layout changed. Review manually.")
        text = text.replace(b"\n" + table, b"\n", 1)
    if tomllib.loads(text.decode()) != expected:
        raise SystemExit("Hook trust removal changed other settings. Review manually.")
    return text


def main(action: str) -> None:
    check_directories(DEST.parent.parent, DEST.parent, DEST)
    if CONFIG.is_symlink() or DEST.resolve() != DEST:
        raise SystemExit("Refusing redirected install paths.")
    before = CONFIG.read_bytes()
    config = tomllib.loads(before.decode())
    block = section()
    assets = {DEST / name: (SRC / name).read_bytes() for name in FILES}
    if before.count(block) == 1:
        if any(
            p.is_symlink() or not p.is_file() or p.read_bytes() != b
            for p, b in assets.items()
        ):
            raise SystemExit("Installed session files changed. Review manually.")
        if action == "install":
            print("Sessions already installed.")
            return
        after = remove_trust(before.replace(block, b"", 1))
        replace_config(before, after)
        for p in assets:
            p.unlink()
        if not any(DEST.iterdir()):
            DEST.rmdir()
        print("Sessions removed. History retained.")
        return
    if BEGIN.encode() in before:
        raise SystemExit("Session configuration changed. Review manually.")
    if action == "remove":
        return
    if "personal-dev" not in config.get("permissions", {}):
        raise SystemExit("Install --security first.")
    if (
        any(k in config.get("hooks", {}) for k in ("SessionStart", "SessionEnd"))
        or (HOME / "hooks.json").exists()
    ):
        raise SystemExit("Existing lifecycle hooks. Review manually.")
    if DEST.exists() or DEST.is_symlink():
        raise SystemExit("Existing save skill. Review manually.")
    DEST.mkdir(parents=True, mode=0o700)
    created = []
    try:
        for p, b in assets.items():
            with p.open("xb") as f:
                created.append(p)
                f.write(b)
        replace_config(before, before + block)
    except BaseException:
        for p in created:
            p.unlink()
        DEST.rmdir()
        raise
    print(
        "Installed $save. Review SessionStart and SessionEnd in /hooks after restarting."
    )


if __name__ == "__main__":
    if sys.argv[1:] not in (["install"], ["remove"]):
        raise SystemExit("Expected install or remove")
    main(sys.argv[1])
