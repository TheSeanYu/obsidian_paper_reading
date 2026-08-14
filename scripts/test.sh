#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

python3 -m compileall -q \
  "$REPO_ROOT/paper-analyze" \
  "$REPO_ROOT/obsidian-paper-archiver"

cd "$REPO_ROOT/paper-analyze"
PYTHONPATH="$REPO_ROOT/paper-analyze/scripts" \
  python3 -m unittest discover -s tests -v
