#!/usr/bin/env bash
set -euo pipefail
for tool in cat chmod cp dirname env ln ls mkdir mktemp mv readlink rm touch uname unlink; do
    command -v "$tool" >/dev/null || { printf 'Missing test command %s\n' "$tool" >&2; exit 1; }
done
root=$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
tmp=$(mktemp -d "$root/.install-test-XXXXXXXX")
trap 'rm -rf -- "$tmp"' EXIT
export HOME="$tmp/test home"
mkdir -p "$HOME"
unset CODEX_HOME
cd "$tmp"
target="$HOME/.codex/AGENTS.md"
expect_failure() {
    local expected="$1" output
    shift
    if output=$("$@" 2>&1) || [[ "$output" != *"$expected"* ]]; then
        printf 'Expected failure containing "%s" for %s, got %s\n' "$expected" "$*" "$output" >&2
        exit 1
    fi
}

install_help=$("$root/install.sh" --help)
remove_help=$("$root/uninstall.sh" -h)
[[ "$install_help" == *--repair-link* && "$install_help" == *--interactive* && "$install_help" == *--upgrade* ]]
[[ "$install_help" == *'--workflows'*'Works without --security'* ]]
[[ "$remove_help" == *--dry-run* && "$remove_help" == *--security* ]]
expect_failure 'Unknown option' "$root/install.sh" --bad-option
expect_failure 'Unknown option' "$root/uninstall.sh" --upgrade
expect_failure 'separately' "$root/install.sh" --interactive --security
expect_failure 'separately' "$root/install.sh" --upgrade --workflows
expect_failure 'separately' "$root/install.sh" --repair-link "$tmp" --sessions
expect_failure 'absolute' "$root/install.sh" --repair-link
expect_failure 'absolute' "$root/install.sh" --repair-link relative
touch "$tmp/file"
expect_failure 'directory' env CODEX_HOME="$tmp/file" "$root/install.sh" --dry-run

mkdir "$tmp/bin"
printf '#!/bin/sh\nprintf "Darwin\\n"\n' > "$tmp/bin/uname"
chmod 700 "$tmp/bin/uname"
expect_failure 'require Linux' env PATH="$tmp/bin:$PATH" "$root/install.sh" --security
expect_failure 'require Linux' env PATH="$tmp/bin:$PATH" "$root/uninstall.sh" --workflows

if [[ $(uname -s) == Linux && -x /usr/bin/python3 ]]; then
    cancelled=$("$root/install.sh" --interactive </dev/null 2>&1)
    [[ "$cancelled" == *'Cancelled'* ]]
    cancelled=$(printf '\n\n\n\n' | "$root/install.sh" --interactive 2>&1)
    [[ "$cancelled" == *'Cancelled'* ]]
    cancelled=$(printf 'y\ny\nn\nn\n\n' | "$root/install.sh" --interactive 2>&1)
    [[ "$cancelled" == *'disables sandbox network access'* && "$cancelled" == *'permissions'* ]]
    [[ "$cancelled" == *'--security --sessions'* && "$cancelled" == *'Cancelled'* ]]
    cancelled=$(printf 'n\nn\ny\nn\nn\n' | "$root/install.sh" --interactive 2>&1)
    [[ "$cancelled" == *'Only sessions and Python hooks require security.'* ]]
    [[ "$cancelled" == *'Selected Linux extras --workflows'*'Cancelled'* ]]
    [[ ! -e "$HOME/.agents" ]]
fi

"$root/install.sh" --dry-run
[[ ! -e "$HOME/.codex" ]]
"$root/install.sh"
"$root/install.sh"
[[ -L "$target" && "$target" -ef "$root/global/AGENTS.md" ]]
"$root/uninstall.sh" --dry-run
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
expect_failure 'instructions.py install --dry-run' "$root/install.sh" --dry-run
if [[ $(uname -s) == Linux ]]; then
    expect_failure './install.sh --dry-run --workflows' "$root/install.sh"
fi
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

# Moving a checkout leaves a dangling absolute link. Repair requires its exact old path.
old="$tmp/old checkout"
new="$tmp/new checkout"
mkdir -p "$old/global"
cp "$root/install.sh" "$root/uninstall.sh" "$old/"
cp "$root/global/AGENTS.md" "$old/global/"
"$old/install.sh"
ln -s "$CODEX_HOME" "$tmp/redirected"
expect_failure 'redirected' env CODEX_HOME="$tmp/redirected" "$old/uninstall.sh" --dry-run
expect_failure 'dangling link' "$root/install.sh" --repair-link "$old"
mv "$old" "$new"
expect_failure 'redirected' env CODEX_HOME="$tmp/redirected" "$new/install.sh" --dry-run --repair-link "$old"
reject_install
expect_failure 'dangling link' "$new/install.sh" --repair-link "$tmp/foreign"
[[ $(readlink "$target") == "$old/global/AGENTS.md" ]]
ln -s missing "$CODEX_HOME/AGENTS.override.md"
expect_failure 'AGENTS.override.md' "$new/install.sh" --repair-link "$old"
unlink "$CODEX_HOME/AGENTS.override.md"
preview=$("$new/install.sh" --repair-link "$old" --dry-run)
[[ "$preview" == *"$old/global/AGENTS.md"* && "$preview" == *"$new/global/AGENTS.md"* ]]
[[ $(readlink "$target") == "$old/global/AGENTS.md" ]]
[[ $(ls -A "$CODEX_HOME") == AGENTS.md ]]

# Fail the replacement once, leaving the original link restored and its backup intact.
cat > "$tmp/bin/ln" <<'EOF'
#!/usr/bin/env bash
if [[ $2 == "$FAIL_LINK" ]]; then exit 1; fi
exec "$REAL_LN" "$@"
EOF
chmod 700 "$tmp/bin/ln"
expect_failure 'Backup retained' env REAL_LN="$(command -v ln)" FAIL_LINK="$new/global/AGENTS.md" \
    PATH="$tmp/bin:$PATH" "$new/install.sh" --repair-link "$old"
[[ $(readlink "$target") == "$old/global/AGENTS.md" ]]
"$new/install.sh" --repair-link "$old"
"$new/install.sh"
[[ -L "$target" && "$target" -ef "$new/global/AGENTS.md" ]]
backups=("$CODEX_HOME"/AGENTS.md.backup.????????/AGENTS.md)
[[ ${#backups[@]} == 2 ]]
for backup in "${backups[@]}"; do
    [[ -L "$backup" && $(readlink "$backup") == "$old/global/AGENTS.md" ]]
done
"$root/uninstall.sh"
[[ "$target" -ef "$new/global/AGENTS.md" ]]
"$new/uninstall.sh"

# Command substitution must not make a foreign target look like our own.
ln -s "$root/global/AGENTS.md"$'\n' "$target"
reject_install
expect_failure 'dangling link' "$root/install.sh" --repair-link "$root"
[[ -L "$target" ]]
unlink "$target"

printf 'model_reasoning_effort = "medium"\n' > "$CODEX_HOME/config.toml"
"$root/install.sh"
[[ "$target" -ef "$root/global/AGENTS.md" ]]
[[ ! -e "$CODEX_HOME/plans" && ! -e "$CODEX_HOME/status" ]]
if command -v codex >/dev/null && command -v jq >/dev/null; then
    codex debug prompt-input > prompt.json
    jq -e --rawfile doc "$target" \
        '[.. | strings | select(contains($doc | rtrimstr("\n")))] | length == 1' prompt.json
    printf 'Verified full Codex instruction discovery\n'
    if command -v python3 >/dev/null && python3 -I -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then
        (
            umask 077
            export HOME="$tmp/personal home" CODEX_HOME="$tmp/personal codex"
            mkdir -p "$HOME" "$CODEX_HOME"
            printf 'My personal instruction sentinel' > "$CODEX_HOME/AGENTS.md"
            check_personal_prompt() {
                codex debug prompt-input > personal.json
                jq -e --rawfile doc "$root/global/AGENTS.md" --argjson copies "$1" '
                    [.. | strings] | join("\n") |
                    (split("My personal instruction sentinel") | length == 2) and
                    (split($doc | rtrimstr("\n")) | length == 1 + $copies)
                ' personal.json >/dev/null
            }
            check_personal_prompt 0
            python3 -I "$root/security/instructions.py" install
            check_personal_prompt 1
            python3 -I "$root/security/instructions.py" remove
            check_personal_prompt 0
            printf 'Verified personal instruction discovery before, during and after installation\n'
        )
    else
        printf 'Skipping personal instruction discovery (requires Python 3.11+)\n'
    fi
    if [[ $(uname -s) == Linux && -x /usr/bin/python3 ]]; then
        (
            umask 077
            export HOME="$tmp/skills only" CODEX_HOME="$tmp/workflows"
            mkdir -p "$HOME" "$CODEX_HOME"
            printf 'sandbox_mode = "workspace-write"\n' > "$CODEX_HOME/config.toml"
            "$root/install.sh" --workflows
            codex debug prompt-input > skills.json
            # The CLI may abbreviate a skill path using a shared root alias.
            jq -e --arg dir "$HOME/.agents/skills" \
                'any(.. | strings; contains($dir))' skills.json >/dev/null
            for name in critical-review code-review security-audit implement-batch save; do
                jq -e --arg file "/$name/SKILL.md" \
                    'any(.. | strings; contains($file))' skills.json >/dev/null
            done
            [[ -f "$HOME/.agents/skills/save/session.py" ]]
            [[ $(cat "$CODEX_HOME/config.toml") == 'sandbox_mode = "workspace-write"' ]]
            printf 'Verified standalone workflow discovery\n'
        )
    fi
else
    printf 'Skipping prompt verification (requires codex and jq)\n'
fi
"$root/uninstall.sh"
[[ $(cat "$CODEX_HOME/config.toml") == 'model_reasoning_effort = "medium"' ]]
printf 'Installer tests passed\n'
