#!/usr/bin/env bash
# Exercise the installed Codex CLI in a disposable home with synthetic data.
set -euo pipefail
for tool in codex mktemp mkdir ln rm realpath; do
    command -v "$tool" >/dev/null
done
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
cli=$(realpath "$(command -v codex)")
daemon=
if [[ $cli == */packages/standalone/releases/*/bin/codex ]]; then
    daemon=$(realpath -e "${cli%/standalone/releases/*}/app-server-daemon/current/bin/codex")
fi
tmp=$(mktemp -d "$root/.sandbox-test-XXXXXXXX")
trap 'rm -rf -- "$tmp"' EXIT
export HOME="$tmp/home" CODEX_HOME="$tmp/home/.codex"
umask 077
mkdir -p "$CODEX_HOME/plans" "$CODEX_HOME/status" "$tmp/project/sub"
printf '[tui]\n' > "$CODEX_HOME/config.toml"
printf 'Testing a disposable profile. Your real config is unchanged.\n'
"$root/install.sh" --security >/dev/null
cd "$tmp/project"
for file in .env sub/credentials.json sub/server.pem .env.example ../external; do
    printf 'fixture\n' > "$file"
done
ln -s .env linked
codex sandbox -- /bin/bash -eu -c '
    if [[ -n $2 ]]; then
        "$2" --version
    fi
    printf "ok\n" > local-output
    printf "ok\n" > "$1/plans/check"
    printf "ok\n" > "$1/status/check"
    read -r value < .env.example
    [[ $value == fixture ]]
    for file in .env sub/credentials.json sub/server.pem linked ../external; do
        if { read -r value < "$file"; } 2>/dev/null; then
            printf "Unexpected read access to %s\n" "$file" >&2
            exit 1
        fi
    done
    if (printf "test\n" > ../outside-output) 2>/dev/null; then
        printf "Unexpected external write access\n" >&2
        exit 1
    fi
' bash "$CODEX_HOME" "$daemon"
[[ -s local-output && -s "$CODEX_HOME/plans/check" && -s "$CODEX_HOME/status/check" ]]
printf 'Filesystem checks passed\n'
