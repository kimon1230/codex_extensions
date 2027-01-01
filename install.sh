#!/usr/bin/env bash
set -euo pipefail
umask 077
for tool in cat dirname uname mkdir ln readlink; do
    command -v "$tool" >/dev/null || { printf 'Missing required command %s\n' "$tool" >&2; exit 1; }
done
root=$(CDPATH= cd -- "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)

usage() {
    cat <<'EOF'
Usage: ./install.sh [--dry-run] [--repair-link OLD_CHECKOUT]
       ./install.sh [--dry-run] COMPONENT...
       ./install.sh [--dry-run] --upgrade
       ./install.sh [--dry-run] --interactive

With no arguments, link global instructions on Linux or macOS.
To keep a personal AGENTS.md, preview a managed copy with Python 3.11+.
  python3 -I security/instructions.py install --dry-run
  --repair-link OLD_CHECKOUT  Repair a dangling link from this absolute path.
  --dry-run                   Preview changes without writing files.
  -h, --help                  Show this help.

Linux extras are separate from the instructions link. Choose one or more.
  --security       Set personal-dev permissions and disable sandbox network access.
  --sessions       Add automatic session hooks and save. Requires security.
  --workflows      Add four workflows and required save. Works without --security.
  --python-hooks   Add Python formatting and test hooks. Requires security.
  --upgrade        Update all installed extras.
  --interactive    Choose extras and confirm before installing.
EOF
}

usage_error() {
    printf '%s Run ./install.sh --help for usage.\n' "$1" >&2
    exit 2
}

cancel_install() {
    printf 'Cancelled. No changes made.\n'
    exit 0
}

confirm() {
    local reply
    while true; do
        printf '%s [y/N/q] ' "$1" >&2
        IFS= read -r reply || cancel_install
        case "$reply" in
            y|Y|yes|Yes|YES) return 0 ;;
            ''|n|N|no|No|NO) return 1 ;;
            q|Q) cancel_install ;;
            *) printf 'Enter y for yes, n for no or q to cancel.\n' >&2 ;;
        esac
    done
}

choose_extras() {
    printf '%s\n' \
        'Choose Linux extras. Press Enter to skip or q to cancel.' \
        'Security makes personal-dev the default permissions profile.' \
        'It restricts file access, allows writes to plans and status for every' \
        'project, and disables sandbox network access.' \
        'Only sessions and Python hooks require security.' \
        'To add security to standalone workflows, select both together.'
    if confirm 'Install security, Git rules and the command guard?'; then extras+=(--security); fi
    if confirm 'Install automatic session hooks and the save skill?'; then extras+=(--sessions); fi
    if confirm 'Install four workflows and the required save skill?'; then extras+=(--workflows); fi
    if confirm 'Install Python formatting and test hooks?'; then extras+=(--python-hooks); fi
    (( ${#extras[@]} )) || cancel_install
    printf 'Selected Linux extras %s\n' "${extras[*]}"
    if (( ! dry_run )); then
        confirm 'Install these extras?' || cancel_install
    fi
}

dry_run=0
interactive=0
upgrade=0
old_file=
extras=()
while (( $# )); do
    case "$1" in
        -h|--help) usage; exit 0 ;;
        --dry-run) dry_run=1 ;;
        --interactive) interactive=1 ;;
        --upgrade) upgrade=1 ;;
        --security|--sessions|--workflows|--python-hooks) extras+=("$1") ;;
        --repair-link)
            [[ -z "$old_file" && ${2:-} == /* ]] ||
                usage_error 'Supply one absolute old checkout path after --repair-link.'
            old_file="${2%/}/global/AGENTS.md"
            shift
            ;;
        *) usage_error "Unknown option $1." ;;
    esac
    shift
done

if (( ${#extras[@]} || upgrade || interactive )); then
    [[ -z "$old_file" ]] || usage_error 'Run --repair-link separately from Linux extras.'
    (( (${#extras[@]} > 0) + upgrade + interactive == 1 )) ||
        usage_error 'Choose component flags, --upgrade or --interactive separately.'
    [[ $(uname -s) == Linux ]] || usage_error 'Optional extras require Linux.'
    command -v /usr/bin/python3 >/dev/null ||
        { printf 'Linux extras require /usr/bin/python3 (3.11+).\n' >&2; exit 1; }
    if (( interactive )); then choose_extras; fi
    if (( upgrade )); then extras+=(--upgrade); fi
    if (( dry_run )); then extras+=(--dry-run); fi
    exec /usr/bin/python3 -B -E -s "$root/security/installer.py" install "${extras[@]}"
fi

source_file="$root/global/AGENTS.md"
home="${CODEX_HOME:-$HOME/.codex}"
[[ "$home" == /* ]] || home="$PWD/$home"
target="$home/AGENTS.md"

link_matches() {
    # A sentinel keeps command substitution from stripping newlines in the link.
    [[ -L "$1" && $(readlink -n "$1" && printf '.') == "$2." ]]
}

check_instructions() {
    local parent="$home"
    while [[ -n "$parent" ]]; do
        if [[ -L "$parent" ]]; then
            printf 'Refusing redirected Codex home. Use the physical path for %s.\n' "$parent" >&2
            exit 1
        fi
        parent=${parent%/*}
    done
    [[ -f "$source_file" && -s "$source_file" ]] || { printf 'Missing %s\n' "$source_file" >&2; exit 1; }
    if [[ ( -e "$home" || -L "$home" ) && ! -d "$home" ]]; then
        printf 'Codex home must be a directory. Review %s.\n' "$home" >&2
        exit 1
    fi
    if [[ -e "$home/AGENTS.override.md" || -L "$home/AGENTS.override.md" ]]; then
        printf 'Review %s/AGENTS.override.md first. It can shadow global instructions.\n' "$home" >&2
        exit 1
    fi
}

check_repair() {
    check_instructions
    if [[ -e "$target" ]] || ! link_matches "$target" "$old_file"; then
        printf 'Refusing repair. %s must be a dangling link to %s.\n' "$target" "$old_file" >&2
        exit 1
    fi
}

if [[ -n "$old_file" ]]; then
    check_repair
    for tool in mktemp mv; do
        command -v "$tool" >/dev/null || { printf 'Missing required command %s\n' "$tool" >&2; exit 1; }
    done
    printf 'Repair %s\n  From %s\n  To   %s\n' "$target" "$old_file" "$source_file"
    if (( dry_run )); then
        printf 'Would back up the old link and install the new one.\n'
        exit 0
    fi
    backup_dir=$(mktemp -d "$home/AGENTS.md.backup.XXXXXXXX")
    check_repair
    mv "$target" "$backup_dir/"
    backup="$backup_dir/AGENTS.md"
    printf 'Original link saved at %s\n' "$backup"
    if [[ -e "$backup" ]] || ! link_matches "$backup" "$old_file"; then
        printf 'The link changed during repair. Review the backup before continuing.\n' >&2
        exit 1
    fi
    if ! ln -s "$source_file" "$home/"; then
        printf 'Repair failed. Backup retained at %s\n' "$backup" >&2
        if [[ ! -e "$target" && ! -L "$target" ]]; then
            ln -s "$old_file" "$home/"
        fi
        exit 1
    fi
    printf 'Repaired %s. Start a fresh Codex session.\n' "$target"
    exit 0
fi

check_instructions
if link_matches "$target" "$source_file"; then
    printf 'Already installed at %s\n' "$target"
    exit 0
fi
if [[ -e "$target" || -L "$target" ]]; then
    printf 'Refusing to replace %s. Back it up and reconcile instructions first.\n' "$target" >&2
    if [[ -L "$target" && ! -e "$target" ]]; then
        printf 'If this checkout moved, preview ./install.sh --dry-run --repair-link OLD_CHECKOUT.\n' >&2
    elif [[ ! -L "$target" && -f "$target" ]]; then
        printf 'For personal UTF-8 instructions, preview a managed section with Python 3.11+ from the checkout.\n  python3 -I security/instructions.py install --dry-run\n' >&2
        if [[ $(uname -s) == Linux ]]; then
            printf 'To install just the skills, preview ./install.sh --dry-run --workflows.\n' >&2
        else
            printf 'For skills alone, see the macOS instructions in README.md.\n' >&2
        fi
    fi
    exit 1
fi
if (( dry_run )); then
    printf 'Would link %s to %s\n' "$target" "$source_file"
    exit 0
fi
mkdir -p "$home"
# Both BSD and GNU ln use the source basename for a directory destination.
ln -s "$source_file" "$home/"
printf 'Installed %s. Start a fresh Codex session.\n' "$target"
