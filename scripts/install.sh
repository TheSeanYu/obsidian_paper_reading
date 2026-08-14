#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SKILLS=(paper-analyze paper-search obsidian-paper-archiver)
TARGET="all"
MODE="copy"
BIN_DIR="${HOME}/.local/bin"
BACKUP=true

usage() {
  cat <<'EOF'
Install Obsidian paper-reading skills for Codex, Claude Code, or both.

Usage:
  scripts/install.sh [options]

Options:
  --target codex|claude|all   Installation target (default: all)
  --mode copy|link            Copy skills or create symlinks (default: copy)
  --bin-dir PATH              CLI launcher directory (default: ~/.local/bin)
  --no-backup                 Replace existing skills without keeping backups
  -h, --help                  Show this help

Environment overrides:
  CODEX_HOME                  Defaults to ~/.codex
  CLAUDE_HOME                 Defaults to ~/.claude

Personal skill locations:
  Codex:       ${CODEX_HOME:-~/.codex}/skills/<skill-name>
  Claude Code: ${CLAUDE_HOME:-~/.claude}/skills/<skill-name>
EOF
}

while (($#)); do
  case "$1" in
    --target)
      TARGET="${2:?missing value for --target}"
      shift 2
      ;;
    --mode)
      MODE="${2:?missing value for --mode}"
      shift 2
      ;;
    --bin-dir)
      BIN_DIR="${2:?missing value for --bin-dir}"
      shift 2
      ;;
    --no-backup)
      BACKUP=false
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

case "$TARGET" in
  codex|claude|all) ;;
  *) echo "Invalid --target: $TARGET" >&2; exit 2 ;;
esac

case "$MODE" in
  copy|link) ;;
  *) echo "Invalid --mode: $MODE" >&2; exit 2 ;;
esac

timestamp="$(date +%Y%m%d-%H%M%S)"

same_tree() {
  local source=$1 destination=$2
  [[ -d "$destination" && ! -L "$destination" ]] || return 1
  diff -qr \
    --exclude='__pycache__' \
    --exclude='*.pyc' \
    --exclude='.pytest_cache' \
    "$source" "$destination" >/dev/null 2>&1
}

backup_existing() {
  local destination=$1 target_root=$2 skill=$3
  [[ -e "$destination" || -L "$destination" ]] || return 0

  if [[ "$BACKUP" == true ]]; then
    local backup_root="$target_root/.obsidian-paper-reading-backups/$timestamp"
    mkdir -p "$backup_root"
    mv "$destination" "$backup_root/$skill"
    echo "Backed up $destination -> $backup_root/$skill"
  else
    rm -rf "$destination"
  fi
}

install_skill_root() {
  local label=$1 target_root=$2
  mkdir -p "$target_root"

  for skill in "${SKILLS[@]}"; do
    local source="$REPO_ROOT/$skill"
    local destination="$target_root/$skill"

    if [[ "$MODE" == link && -L "$destination" && "$(readlink -f "$destination")" == "$source" ]]; then
      echo "$label: $skill already linked"
      continue
    fi
    if [[ "$MODE" == copy ]] && same_tree "$source" "$destination"; then
      echo "$label: $skill already current"
      continue
    fi

    backup_existing "$destination" "$target_root" "$skill"

    if [[ "$MODE" == link ]]; then
      ln -s "$source" "$destination"
    else
      local temporary="$target_root/.${skill}.install-$timestamp"
      rm -rf "$temporary"
      cp -a "$source" "$temporary"
      find "$temporary" -type d -name '__pycache__' -prune -exec rm -rf {} +
      find "$temporary" -type f -name '*.pyc' -delete
      mv "$temporary" "$destination"
    fi
    echo "$label: installed $skill ($MODE)"
  done
}

install_launchers() {
  mkdir -p "$BIN_DIR"
  for source in "$REPO_ROOT"/bin/*; do
    local name destination
    name="$(basename "$source")"
    destination="$BIN_DIR/$name"

    if [[ -L "$destination" && "$(readlink -f "$destination")" == "$source" ]]; then
      continue
    fi
    if [[ -e "$destination" || -L "$destination" ]]; then
      if [[ "$BACKUP" == true ]]; then
        mv "$destination" "$destination.backup-$timestamp"
      else
        rm -f "$destination"
      fi
    fi
    ln -s "$source" "$destination"
    echo "CLI: installed $destination"
  done
}

if [[ "$TARGET" == codex || "$TARGET" == all ]]; then
  install_skill_root "Codex" "${CODEX_HOME:-$HOME/.codex}/skills"
fi

if [[ "$TARGET" == claude || "$TARGET" == all ]]; then
  install_skill_root "Claude Code" "${CLAUDE_HOME:-$HOME/.claude}/skills"
fi

install_launchers

case ":$PATH:" in
  *":$BIN_DIR:"*) ;;
  *) echo "Warning: add $BIN_DIR to PATH to use the paper-* commands." >&2 ;;
esac

echo "Installation complete. Run scripts/check_sync.sh to verify deployed copies."
