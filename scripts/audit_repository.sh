#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

fail=0
secret_pattern='sk-[A-Za-z0-9_-]{16,}|AIza[0-9A-Za-z_-]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----'
local_path_pattern='/(home|Users)/[^/[:space:]]+/'

scan_ref() {
  local ref="$1"
  local output
  output="$(git grep -n -I -E "$secret_pattern|$local_path_pattern" "$ref" -- . \
    ':(exclude)scripts/audit_repository.sh' 2>/dev/null || true)"
  if [[ -n "$output" ]]; then
    printf 'Sensitive value or machine-specific absolute path found in %s:\n%s\n' "$ref" "$output" >&2
    fail=1
  fi
}

scan_ref HEAD
while IFS= read -r commit; do
  [[ "$commit" == "$(git rev-parse HEAD)" ]] && continue
  scan_ref "$commit"
done < <(git rev-list --all)

mapfile -t templates < <(git ls-files '*config*.example.yaml' '*config*.example.yml')
if [[ ${#templates[@]} -ne 1 || "${templates[0]:-}" != "paper-analyze.config.example.yaml" ]]; then
  printf 'Expected exactly one tracked configuration template; found: %s\n' "${templates[*]:-(none)}" >&2
  fail=1
fi

while IFS= read -r tracked; do
  case "${tracked##*/}" in
    config.yaml|config.yml|paper-analyze.yaml|paper-analyze.yml|config.env|.env|secrets.yaml|secrets.yml|credentials.yaml|credentials.yml)
      printf 'Local configuration or credential file is tracked: %s\n' "$tracked" >&2
      fail=1
      ;;
  esac
done < <(git ls-files)

if (( fail )); then
  exit 1
fi

printf 'Repository audit passed: one sanitized template, no detected credentials, and no machine-specific absolute paths.\n'
