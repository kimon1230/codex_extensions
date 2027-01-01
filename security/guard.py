"""Cooperative PreToolUse guard. Never execute or echo tool input."""

import json
import re
import shlex
import sys
from pathlib import Path

GIT_VALUE = {
    "-C",
    "-c",
    "--git-dir",
    "--work-tree",
    "--namespace",
    "--config-env",
    "--super-prefix",
}
TEMPLATES = {".env.example", ".env.sample", ".env.schema"}
PRIVATE = {
    ".aws",
    ".ssh",
    ".gnupg",
    ".npmrc",
    ".pypirc",
    ".netrc",
    ".git-credentials",
    ".credentials.json",
}
PATCH_PATH = re.compile(
    r"^\*\*\* (?:Add File|Delete File|Update File|Move to): (.+)$", re.M
)
GIT_REASON = "Leave Git commits and pushes to the user."
FILE_REASON = "Protected path. Use sanitized examples instead."
INVALID = "Cannot safely inspect this tool request. Simplify it and retry."


def sensitive(path: Path) -> bool:
    parts = tuple(s.lower() for s in path.parts)
    if not parts:
        return False
    if PRIVATE.intersection(parts):
        return True
    name = parts[-1]
    return (
        (name not in TEMPLATES and (name == ".env" or name.startswith(".env.")))
        or name.startswith(("id_rsa", "id_ed25519", "id_ecdsa", "id_dsa"))
        or name.endswith((".pem", ".p12", ".pfx", ".key"))
        or name.split(".", 1)[0] in {"credentials", "secrets"}
        or parts[-2:] == (".codex", "auth.json")
    )


def protected(value: str, cwd: Path) -> bool:
    if not value or "\n" in value:
        return False
    path = cwd / value
    if sensitive(path):
        return True
    if len(value) > 4096 or any(c in value for c in "*?[]"):
        return False
    return sensitive(path.resolve(strict=False))


def shell(command: str, cwd: Path, depth: int = 0) -> str | None:
    if depth > 4:
        return INVALID
    lex = shlex.shlex(command.replace("\\\n", ""), posix=True, punctuation_chars=True)
    lex.whitespace_split = True
    lex.commenters = ""
    tokens = list(lex)
    for i, token in enumerate(tokens):
        name = Path(token).name
        if name.lower() in {"git", "git.exe"}:
            j = i + 1
            while j < len(tokens) and tokens[j].startswith("-"):
                j += 2 if tokens[j] in GIT_VALUE else 1
            if j < len(tokens) and tokens[j] in {"commit", "push"}:
                return GIT_REASON
        if name in {"bash", "sh", "dash", "zsh"} and i + 2 < len(tokens):
            if re.fullmatch("-[a-z]*c[a-z]*", tokens[i + 1]):
                reason = shell(tokens[i + 2], cwd, depth + 1)
                if reason:
                    return reason
        if protected(token, cwd) or (
            "=" in token and protected(token.partition("=")[2], cwd)
        ):
            return FILE_REASON
    return None


def check(event: dict) -> str | None:
    tool = event["tool_name"]
    command = event["tool_input"]["command"]
    cwd = Path(event["cwd"])
    if not cwd.is_absolute() or not isinstance(command, str) or not command:
        return INVALID
    if tool == "Bash":
        return shell(command, cwd)
    if tool == "apply_patch":
        paths = PATCH_PATH.findall(command)
        if paths:
            return FILE_REASON if any(protected(p, cwd) for p in paths) else None
    return INVALID


if __name__ == "__main__":
    try:
        raw = sys.stdin.buffer.read(2_000_001)
        reason = INVALID if len(raw) > 2_000_000 else check(json.loads(raw))
    except (ValueError, TypeError, KeyError, OSError, RuntimeError):
        reason = INVALID
    if reason:
        print(
            json.dumps(
                {
                    "hookSpecificOutput": {
                        "hookEventName": "PreToolUse",
                        "permissionDecision": "deny",
                        "permissionDecisionReason": reason,
                    }
                }
            )
        )
