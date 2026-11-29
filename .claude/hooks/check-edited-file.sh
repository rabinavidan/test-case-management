#!/usr/bin/env bash
# PostToolUse hook (Write|Edit): lint just the file the agent edited, and if
# it fails, hand the errors back to the agent (exit 2 => stderr is fed to the
# model) so it fixes them now instead of CI finding them later.
#   *.py              -> ruff check
#   tests/e2e/**.ts   -> eslint (the layering rules in tests/e2e/eslint.config.mjs)
# Anything else, or a checker that isn't installed, is skipped silently.
set -u
repo="$(cd "$(dirname "$0")/../.." && pwd)"
file="$(python3 -c 'import json,sys
d=json.load(sys.stdin)
print((d.get("tool_input") or {}).get("file_path") or (d.get("tool_response") or {}).get("filePath") or "")' 2>/dev/null)"
[ -n "$file" ] && [ -f "$file" ] || exit 0
case "$file" in /*) ;; *) file="$repo/$file" ;; esac
rel="${file#"$repo"/}"

out=""
case "$rel" in
  *.py)
    if command -v ruff >/dev/null 2>&1; then out="$(cd "$repo" && ruff check --quiet "$rel" 2>&1)" || status=$?
    elif python3 -m ruff --version >/dev/null 2>&1; then out="$(cd "$repo" && python3 -m ruff check --quiet "$rel" 2>&1)" || status=$?
    fi ;;
  tests/e2e/*.ts|tests/e2e/*.mjs)
    eslint="$repo/tests/e2e/node_modules/.bin/eslint"
    [ -x "$eslint" ] && { out="$(cd "$repo/tests/e2e" && "$eslint" "${rel#tests/e2e/}" 2>&1)" || status=$?; } ;;
esac

if [ "${status:-0}" -ne 0 ]; then
  echo "Lint failed for $rel — fix before moving on:" >&2
  echo "$out" >&2
  exit 2
fi
exit 0
