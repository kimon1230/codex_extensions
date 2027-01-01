#!/usr/bin/env bash
set -euo pipefail
umask 077
root=$(cd -- "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
if [[ $# == 1 && $1 == --security ]]; then
    exec /usr/bin/python3 -I "$root/security/manage.py" install
fi
if [[ $# == 1 && $1 == --sessions ]]; then
    exec /usr/bin/python3 -B -E -s "$root/security/sessions.py" install
fi
if [[ $# == 1 && ( $1 == --python-hooks || $1 == --workflows ) ]]; then
    exec /usr/bin/python3 -B -E -s "$root/security/extensions.py" install "${1#--}"
fi
[[ $# == 0 ]] || { printf 'Usage: install.sh [--security|--sessions|--python-hooks|--workflows]\n' >&2; exit 2; }
source_file="$root/global/AGENTS.md"
home="${CODEX_HOME:-$HOME/.codex}"
target="$home/AGENTS.md"
[[ -s "$source_file" ]] || { printf 'Missing %s\n' "$source_file" >&2; exit 1; }
if [[ -e "$home/AGENTS.override.md" || -L "$home/AGENTS.override.md" ]]; then
    printf 'Review %s/AGENTS.override.md first. It can shadow global instructions.\n' "$home" >&2
    exit 1
fi
if [[ -L "$target" && $(readlink "$target") == "$source_file" ]]; then
    printf 'Already installed at %s\n' "$target"
    exit 0
fi
if [[ -e "$target" || -L "$target" ]]; then
    printf 'Refusing to replace %s. Back it up and reconcile instructions first.\n' "$target" >&2
    exit 1
fi
mkdir -p "$home"
# Both BSD and GNU ln use the source basename for a directory destination.
ln -s "$source_file" "$home/"
printf 'Installed %s. Start a fresh Codex session.\n' "$target"
