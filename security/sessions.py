"""Manage the user save skill and its two inline lifecycle events."""

import json
import shlex
import tomllib
from pathlib import Path

from manage import CONFIG, SOURCE, trust_table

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
