#!/usr/bin/env bash
# Minimal preflight for .venv on Unix
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
VENV="$ROOT/.venv"

if [ ! -d "$VENV" ]; then
  echo "Virtualenv not found at $VENV"
  exit 1
fi

PY="$VENV/bin/python"
if [ ! -x "$PY" ]; then
  echo "Python executable not found in venv: $PY"
  exit 2
fi

echo "Using venv python: $PY"
"$PY" --version
exit 0
