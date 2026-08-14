#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SKILLS=(paper-analyze paper-search obsidian-paper-archiver)
TARGET="all"

if [[ "${1:-}" == "--target" ]]; then
  TARGET="${2:?missing target}"
elif (($#)); then
  echo "Usage: scripts/check_sync.sh [--target codex|claude|all]" >&2
  exit 2
fi

case "$TARGET" in codex|claude|all) ;; *) echo "Invalid target: $TARGET" >&2; exit 2 ;; esac

failed=0

check_root() {
  local label=$1 target_root=$2
  for skill in "${SKILLS[@]}"; do
    local source="$REPO_ROOT/$skill" destination="$target_root/$skill"
    if [[ -L "$destination" ]]; then
      if [[ "$(readlink -f "$destination")" == "$source" ]]; then
        echo "OK   $label/$skill -> source link"
      else
        echo "FAIL $label/$skill -> unexpected link: $(readlink -f "$destination")"
        failed=1
      fi
    elif [[ ! -d "$destination" ]]; then
      echo "FAIL $label/$skill is not installed"
      failed=1
    elif diff -qr --exclude='__pycache__' --exclude='*.pyc' --exclude='.pytest_cache' "$source" "$destination" >/dev/null; then
      echo "OK   $label/$skill matches source"
    else
      echo "FAIL $label/$skill differs from source"
      diff -qr --exclude='__pycache__' --exclude='*.pyc' --exclude='.pytest_cache' "$source" "$destination" | head -20 || true
      failed=1
    fi
  done
}

if [[ "$TARGET" == codex || "$TARGET" == all ]]; then
  check_root "Codex" "${CODEX_HOME:-$HOME/.codex}/skills"
fi
if [[ "$TARGET" == claude || "$TARGET" == all ]]; then
  check_root "Claude Code" "${CLAUDE_HOME:-$HOME/.claude}/skills"
fi

exit "$failed"
