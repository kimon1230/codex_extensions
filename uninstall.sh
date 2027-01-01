#!/usr/bin/env bash
set -euo pipefail
umask 077
for tool in cat dirname uname readlink unlink; do
    command -v "$tool" >/dev/null || { printf 'Missing required command %s\n' "$tool" >&2; exit 1; }
done
root=$(CDPATH= cd -- "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)

dry_run=0
extras=()
for option in "$@"; do
    case "$option" in
        -h|--help)
            cat <<'EOF'
Usage: ./uninstall.sh [--dry-run] [COMPONENT...]

With no arguments, remove only this checkout's global instructions link.
  --dry-run    Preview removal without writing files.
  -h, --help   Show this help.

To remove Linux extras separately, choose one or more components.
  --security  --sessions  --workflows  --python-hooks
EOF
            exit 0
            ;;
        --dry-run) dry_run=1 ;;
        --security|--sessions|--workflows|--python-hooks) extras+=("$option") ;;
        *) printf 'Unknown option %s. Run ./uninstall.sh --help for usage.\n' "$option" >&2; exit 2 ;;
    esac
done

if (( ${#extras[@]} )); then
    if [[ $(uname -s) != Linux ]]; then
        printf 'Optional extras require Linux.\n' >&2
        exit 2
    fi
    command -v /usr/bin/python3 >/dev/null ||
        { printf 'Linux extras require /usr/bin/python3 (3.11+).\n' >&2; exit 1; }
    if (( dry_run )); then extras+=(--dry-run); fi
    exec /usr/bin/python3 -B -E -s "$root/security/installer.py" remove "${extras[@]}"
fi

target="${CODEX_HOME:-$HOME/.codex}/AGENTS.md"
[[ "$target" == /* ]] || target="$PWD/$target"
parent=${target%/*}
while [[ -n "$parent" ]]; do
    if [[ -L "$parent" ]]; then
        printf 'Refusing redirected Codex home. Use the physical path for %s.\n' "$parent" >&2
        exit 1
    fi
    parent=${parent%/*}
done
# A sentinel preserves any trailing newlines in the raw link target.
if [[ -L "$target" && $(readlink -n "$target" && printf '.') == "$root/global/AGENTS.md." ]]; then
    if (( dry_run )); then
        printf 'Would remove %s\n' "$target"
        exit 0
    fi
    unlink "$target"
    printf 'Removed %s\n' "$target"
else
    printf 'No matching installation at %s. Nothing removed.\n' "$target"
fi
