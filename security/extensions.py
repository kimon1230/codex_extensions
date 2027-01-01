"""Install optional Python hooks and coordinator skills as independent snapshots."""

import json
import shlex
import sys
import tomllib
from pathlib import Path

from manage import CONFIG, HOME, SOURCE, check_directories, replace_config
from sessions import remove_trust


def package(kind: str) -> tuple[dict[Path, bytes], bytes]:
    files = {}
    lines = ["", f"# BEGIN codex_extensions {kind}"]
    if kind == "python-hooks":
        directory = HOME / "python-hooks"
        helper = directory / "python_hooks.py"
        files[helper] = (SOURCE / helper.name).read_bytes()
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
                files[dest / name] = (source / skill / name).read_bytes()
            if skill != "implement-batch":
                files[dest / "contract.md"] = (
                    source / "review-output-contract.md"
                ).read_bytes()
    for directory in sorted({p.parent for p in files}):
        lines.extend(
            [
                f"[permissions.personal-dev.filesystem.{json.dumps(str(directory), ensure_ascii=False)}]",
                '"." = "read"',
            ]
        )
    lines.append(f"# END codex_extensions {kind}\n")
    return files, "\n".join(lines).encode()


def main(action: str, kind: str) -> None:
    files, block = package(kind)
    directories = sorted({p.parent for p in files})
    if kind == "workflows":
        check_directories(Path.home() / ".agents", Path.home() / ".agents/skills")
    check_directories(*directories)
    if CONFIG.is_symlink() or any(d.resolve() != d for d in directories):
        raise SystemExit("Refusing redirected destination.")
    before = CONFIG.read_bytes()
    settings = tomllib.loads(before.decode())
    if before.count(block) == 1:
        if any(
            p.is_symlink() or not p.is_file() or p.read_bytes() != content
            for p, content in files.items()
        ):
            raise SystemExit("Installed files changed. Review manually.")
        if action == "install":
            print(kind, "already installed.")
            return
        after = before.replace(block, b"", 1)
        if kind == "python-hooks":
            after = remove_trust(after, ("post_tool_use", "stop"))
        replace_config(before, after)
        for p in files:
            p.unlink()
        for d in directories:
            if not any(d.iterdir()):
                d.rmdir()
        print(kind, "removed. Local project choices retained.")
        return
    if f"# BEGIN codex_extensions {kind}".encode() in before:
        raise SystemExit("Managed settings changed. Review manually.")
    if action == "remove":
        return
    if "personal-dev" not in settings.get("permissions", {}):
        raise SystemExit("Install security first.")
    if kind == "python-hooks" and (
        any(e in settings.get("hooks", {}) for e in ("Stop", "PostToolUse"))
        or (HOME / "hooks.json").exists()
    ):
        raise SystemExit("Existing hook settings. Review manually.")
    for d in directories:
        if d.exists() and (
            not d.is_dir()
            or kind != "python-hooks"
            or any(p.name != "python-projects.txt" for p in d.iterdir())
        ):
            raise SystemExit(f"Existing destination: {d}")
    created = []
    try:
        for d in directories:
            d.mkdir(mode=0o700, parents=True, exist_ok=True)
        for p, data in files.items():
            with p.open("xb") as stream:
                created.append(p)
                stream.write(data)
        replace_config(before, before + block)
    except BaseException:
        for p in created:
            p.unlink()
        for d in directories:
            if d.is_dir() and not any(d.iterdir()):
                d.rmdir()
        raise
    print("Installed", kind, "— restart Codex.")


if __name__ == "__main__":
    if (
        len(sys.argv) != 3
        or sys.argv[1] not in ("install", "remove")
        or sys.argv[2] not in ("python-hooks", "workflows")
    ):
        raise SystemExit("Expected install|remove python-hooks|workflows")
    main(*sys.argv[1:])
