#!/usr/bin/env bash
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
tmp=$(mktemp -d "$root/.install-test-XXXXXXXX")
trap 'rm -rf -- "$tmp"' EXIT
export HOME="$tmp/test home"
mkdir -p "$HOME"
unset CODEX_HOME
cd "$tmp"
target="$HOME/.codex/AGENTS.md"
"$root/install.sh"
"$root/install.sh"
[[ -L "$target" && "$target" -ef "$root/global/AGENTS.md" ]]
"$root/uninstall.sh"
"$root/uninstall.sh"
[[ ! -L "$target" && ! -e "$target" ]]
export CODEX_HOME="$tmp/custom home"
mkdir -p "$CODEX_HOME"
target="$CODEX_HOME/AGENTS.md"
reject_install() {
    if "$root/install.sh"; then
        printf 'Expected a conflict\n' >&2
        exit 1
    fi
    "$root/uninstall.sh"
}
printf 'personal' > "$target"
reject_install
[[ $(cat "$target") == personal ]]
unlink "$target"
ln -s missing "$target"
reject_install
[[ $(readlink "$target") == missing ]]
unlink "$target"
touch "$CODEX_HOME/AGENTS.override.md"
reject_install
[[ ! -L "$target" && ! -e "$target" ]]
unlink "$CODEX_HOME/AGENTS.override.md"
printf 'model_reasoning_effort = "medium"\n' > "$CODEX_HOME/config.toml"
"$root/install.sh"
[[ "$target" -ef "$root/global/AGENTS.md" ]]
[[ ! -e "$CODEX_HOME/plans" && ! -e "$CODEX_HOME/status" ]]
if command -v codex >/dev/null && command -v jq >/dev/null; then
    codex debug prompt-input > prompt.json
    jq -e --rawfile doc "$target" \
        '[.. | strings | select(contains($doc | rtrimstr("\n")))] | length == 1' prompt.json
    printf 'Verified full Codex instruction discovery\n'
else
    printf 'Skipping prompt verification (requires codex and jq)\n'
fi
"$root/uninstall.sh"
[[ $(cat "$CODEX_HOME/config.toml") == 'model_reasoning_effort = "medium"' ]]
printf 'Installer tests passed\n'
