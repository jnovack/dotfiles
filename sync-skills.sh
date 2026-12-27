#!/bin/bash

set -e

SCRIPT_DIR="$(cd -P "$(dirname "$0")" && pwd)"
# shellcheck disable=SC1091
. "$SCRIPT_DIR/lib/common.sh"

# Keep the existing Codex location; override the destination for other setups.
SKILLS_DIR="${DOTFILES_SKILLS_DIR:-${CODEX_HOME:-$HOME/.codex}/skills}"
# These overrides change link placement only. The Cline files still read each
# other from ~/.cline/skills.
CLINE_SKILLS_DIR="${DOTFILES_CLINE_SKILLS_DIR:-$HOME/.cline/skills}"
CLINE_WORKFLOWS_DIR="${DOTFILES_CLINE_WORKFLOWS_DIR:-$HOME/Documents/Cline/Workflows}"

section "Skills Sync"

# True only when target is a real copy of source, of the same type.
same_copy() {
  local source="$1"
  local target="$2"
  if [ -d "$source" ]; then
    [ -d "$target" ] && diff -qr "$target" "$source"
  else
    [ -f "$target" ] && cmp -s "$target" "$source"
  fi
}

sync_link() {
  local source="$1"
  local dest_dir="$2"
  local name target backup_dir
  name="$(basename "$source")"
  target="$dest_dir/$name"

  step "Syncing $target"

  # Test -L before -e: -e is false for a dangling symlink.
  if [ -L "$target" ]; then
    if [ "$(readlink "$target")" = "$source" ]; then
      ok "$target already points to the canonical copy."
      return 0
    fi
    err "Refusing to replace existing symlink: $target"
    return 1
  fi

  if [ -e "$target" ]; then
    if ! same_copy "$source" "$target"; then
      err "Refusing to replace $target because it differs from the canonical copy."
      warn "Reconcile local edits with $source before retrying."
      return 1
    fi

    # Back up identical copies outside the discovery directory before linking,
    # so local work is preserved without creating duplicate entries.
    backup_dir="$(mktemp -d "$dest_dir/../skill-backup.XXXXXX")" || return 1
    mv "$target" "$backup_dir/$name" || return 1
    ok "Preserved original in $backup_dir/$name"
    if ! ln -s "$source" "$target"; then
      err "Failed to link $target -> $source"
      mv "$backup_dir/$name" "$target"
      return 1
    fi
  else
    if ! ln -s "$source" "$target"; then
      err "Failed to link $target -> $source"
      return 1
    fi
  fi
  ok "Linked $target -> $source"
}

# kind "skill" links directories holding SKILL.md; "file" links *.md files.
# Per-item links leave other local entries in dest_dir alone. dest_dir is only
# created once there is something to put in it.
sync_set() {
  local source_dir="$1"
  local dest_dir="$2"
  local kind="$3"
  local source result=0

  for source in "$source_dir"/*; do
    case "$kind" in
      skill) [ -f "$source/SKILL.md" ] || continue ;;
      file) [[ $source == *.md && -f $source ]] || continue ;;
    esac
    # Callers use `sync_set ... || status=1`, which turns set -e off in here,
    # so check and return every status explicitly.
    if ! ensure_dir "$dest_dir"; then
      err "Cannot create $dest_dir"
      return 1
    fi
    sync_link "$source" "$dest_dir" || result=1
  done
  return "$result"
}

status=0
# The Codex directory is created even with no skills to link.
ensure_dir "$SKILLS_DIR" || status=1
sync_set "$SCRIPT_DIR/.codex/skills" "$SKILLS_DIR" skill || status=1
sync_set "$SCRIPT_DIR/.cline/skills" "$CLINE_SKILLS_DIR" skill || status=1
sync_set "$SCRIPT_DIR/.cline/workflows" "$CLINE_WORKFLOWS_DIR" file || status=1

exit "$status"
