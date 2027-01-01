"""Install optional Python hooks and coordinator skills as independent snapshots."""

import json
import shlex
from pathlib import Path

from manage import HOME, SOURCE

# Retain historical destinations here when a reference leaves the active
# package. A receipt can prove ownership but cannot authorize additional paths.
KNOWN_REFERENCES = (
    "code-review/languages.md",
    "security-audit/web.md",
    "security-audit/infrastructure.md",
)


def package(kind: str) -> tuple[dict[Path, Path], bytes]:
    files: dict[Path, Path] = {}
    lines = ["", f"# BEGIN codex_extensions {kind}"]
    if kind == "python-hooks":
        directory = HOME / "python-hooks"
        helper = directory / "python_hooks.py"
        files[helper] = SOURCE / helper.name
        command = shlex.join(["/usr/bin/python3", "-I", str(helper)])
        for event, timeout in (("PostToolUse", 30), ("Stop", 125)):
            lines.append(f"[[hooks.{event}]]")
            if event == "PostToolUse":
                lines.append('matcher = "^apply_patch$"')
            lines.extend(
                [
                    f"[[hooks.{event}.hooks]]",
                    'type = "command"',
                    "command = " + json.dumps(command, ensure_ascii=False),
                    f"timeout = {timeout}",
                ]
            )
    else:
        source = SOURCE.parent / "skills"
        workflows = {
            "critical-review": ("SKILL.md",),
            "code-review": ("SKILL.md", "languages.md"),
            "security-audit": ("SKILL.md", "web.md", "infrastructure.md"),
            "implement-batch": ("SKILL.md",),
        }
        for skill, names in workflows.items():
            dest = Path.home() / ".agents/skills" / skill
            for name in names:
                files[dest / name] = source / skill / name
            if skill != "implement-batch":
                files[dest / "contract.md"] = source / "review-output-contract.md"
    for directory in sorted({p.parent for p in files}):
        lines.extend(
            [
                f"[permissions.personal-dev.filesystem.{json.dumps(str(directory), ensure_ascii=False)}]",
                '"." = "read"',
            ]
        )
    lines.append(f"# END codex_extensions {kind}\n")
    return files, "\n".join(lines).encode()
