"""Manage the user save skill and its two inline lifecycle events."""

import json
import os
import shlex
import tomllib
from pathlib import Path

from manage import CONFIG, SOURCE, trust_table

DEST = Path.home() / ".agents/skills/save"
SRC = SOURCE.parent / "skills/save"
FILES = ("session.py", "SKILL.md")
BEGIN = "# BEGIN codex_extensions sessions"


def section(*, automatic: bool = True) -> bytes:
    access = f"""
{BEGIN}
[permissions.personal-dev.filesystem.{json.dumps(str(DEST), ensure_ascii=False)}]
"." = "read"
"""
    if not automatic:
        return (access + "# END codex_extensions sessions\n").encode()
    command = shlex.join(["/usr/bin/python3", "-I", str(DEST / "session.py"), "hook"])
    handler = f'type = "command"\ncommand = {json.dumps(command, ensure_ascii=False)}\ntimeout = 10'
    return f"""{access}
[[hooks.SessionStart]]
matcher = "^(startup|resume|compact)$"
[[hooks.SessionStart.hooks]]
{handler}

[[hooks.SessionEnd]]
[[hooks.SessionEnd.hooks]]
{handler}
# END codex_extensions sessions
""".encode()


def check_personal_hooks(settings: object, source: Path) -> None:
    """Detect direct references without executing or expanding personal commands."""
    hooks = settings.get("hooks", {}) if isinstance(settings, dict) else None
    invalid = f"Cannot verify session hooks in {source}. Review manually."
    if not isinstance(hooks, dict):
        raise SystemExit(invalid)
    helper = DEST / "session.py"
    relative = helper.relative_to(Path.home())
    paths = {str(helper), *(f"{home}/{relative}" for home in ("~", "$HOME", "${HOME}"))}
    for event in ("SessionStart", "SessionEnd"):
        groups = hooks.get(event, [])
        if not isinstance(groups, list):
            raise SystemExit(invalid)
        for group in groups:
            if not isinstance(group, dict) or not isinstance(group.get("hooks"), list):
                raise SystemExit(invalid)
            for handler in group["hooks"]:
                if not isinstance(handler, dict):
                    raise SystemExit(invalid)
                command = handler.get("command", "")
                if not isinstance(command, str):
                    raise SystemExit(invalid)
                if "session.py" not in command:
                    continue
                try:
                    arguments = shlex.split(command)
                except ValueError:
                    raise SystemExit(invalid) from None
                # POSIX normpath preserves exactly two leading slashes. Linux
                # treats them as one. Compare without following any user path.
                if any(
                    os.path.normpath(arg).replace("//", "/") in paths
                    for arg in arguments
                ):
                    raise SystemExit(
                        f"Personal {event} hook in {source} uses the save helper. "
                        "Reconcile that hook and its approval before retrying."
                    )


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
