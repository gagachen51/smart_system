#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

SELECTED=""
SELECTED_LABEL=""

is_python311() {
  local command="$1"
  "$command" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' >/dev/null 2>&1
}

try_candidate() {
  local label="$1"
  local command="$2"
  if [[ "$command" == */* ]]; then
    [[ -x "$command" ]] || return 1
  else
    command -v "$command" >/dev/null 2>&1 || return 1
  fi
  if is_python311 "$command"; then
    SELECTED="$command"
    SELECTED_LABEL="$label"
    return 0
  fi
  return 1
}

if [[ -n "${PYTHON:-}" ]]; then
  if ! try_candidate "PYTHON=$PYTHON" "$PYTHON"; then
    echo "Warning: PYTHON is not a usable Python >= 3.11 interpreter: $PYTHON" >&2
  fi
fi
if [[ -z "$SELECTED" ]]; then
  try_candidate ".venv" ".venv/bin/python" || true
fi
if [[ -z "$SELECTED" && -n "${VIRTUAL_ENV:-}" ]]; then
  try_candidate "VIRTUAL_ENV" "$VIRTUAL_ENV/bin/python" || true
fi
if [[ -z "$SELECTED" ]]; then
  try_candidate "python3" "python3" || true
fi
if [[ -z "$SELECTED" ]]; then
  try_candidate "python" "python" || true
fi

if [[ -z "$SELECTED" ]]; then
  echo "ERROR: no usable Python >= 3.11 found. Checked: PYTHON, .venv/bin/python, VIRTUAL_ENV, python3, python." >&2
  exit 1
fi

echo "Using Python (${SELECTED_LABEL}): ${SELECTED}"
if [[ $# -gt 0 ]]; then
  exec "$SELECTED" "$PROJECT_ROOT/run.py" serve "$@"
else
  exec "$SELECTED" "$PROJECT_ROOT/run.py" serve --port "${PORT:-8010}"
fi
