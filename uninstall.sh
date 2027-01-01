#!/usr/bin/env bash
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
if [[ $# == 1 && $1 == --security ]]; then
    exec /usr/bin/python3 -I "$root/security/manage.py" remove
fi
if [[ $# == 1 && $1 == --sessions ]]; then
    exec /usr/bin/python3 -B -E -s "$root/security/sessions.py" remove
fi
if [[ $# == 1 && ( $1 == --python-hooks || $1 == --workflows ) ]]; then
    exec /usr/bin/python3 -B -E -s "$root/security/extensions.py" remove "${1#--}"
fi
[[ $# == 0 ]] || { printf 'Usage: uninstall.sh [--security|--sessions|--python-hooks|--workflows]\n' >&2; exit 2; }
target="${CODEX_HOME:-$HOME/.codex}/AGENTS.md"
if [[ -L "$target" && $(readlink "$target") == "$root/global/AGENTS.md" ]]; then
    unlink -- "$target"
    printf 'Removed %s\n' "$target"
else
    printf 'No matching installation at %s. Nothing removed.\n' "$target"
fi
