#!/usr/bin/env bash
# Minimal secret scanner for the demo. Fails (exit 1) if likely secrets are
# found in tracked files. Not a replacement for gitleaks/trufflehog in prod.
set -euo pipefail

cd "$(dirname "$0")/.."

# Files git would track (respects .gitignore); fall back to find if not a repo.
if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  FILES=$(git ls-files)
else
  FILES=$(find . -type f -not -path './.git/*' -not -path '*/node_modules/*' \
    -not -path '*/.venv/*' -not -name '*.db')
fi

PATTERNS=(
  'sk-ant-[A-Za-z0-9_-]{20,}'            # Anthropic key
  'AKIA[0-9A-Z]{16}'                     # AWS access key id
  '-----BEGIN [A-Z ]*PRIVATE KEY-----'   # private keys
  'VAULT_KEY[[:space:]]*=[[:space:]]*[0-9a-fA-F]{32,}'  # a filled vault key
)

found=0
for f in $FILES; do
  # Never scan the example file's empty placeholders / this script itself.
  case "$f" in
    .env.example|scripts/secret_scan.sh) continue ;;
  esac
  [ -f "$f" ] || continue
  for p in "${PATTERNS[@]}"; do
    if grep -nEI "$p" "$f" >/dev/null 2>&1; then
      echo "POSSIBLE SECRET in $f matching /$p/"
      grep -nEI "$p" "$f" || true
      found=1
    fi
  done
done

if [ "$found" -ne 0 ]; then
  echo "Secret scan FAILED."
  exit 1
fi
echo "Secret scan clean."
