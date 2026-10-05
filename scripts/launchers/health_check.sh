#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
VENV="$ROOT/.venv"

if [ ! -d "$VENV" ]; then
  echo "No venv found: $VENV"
  exit 1
fi

source "$VENV/bin/activate"

PY="$VENV/bin/python"

check() {
  url="$1"
  status=$($PY - <<PYCODE
import sys, urllib.request, json
try:
  req=urllib.request.Request('$url')
  with urllib.request.urlopen(req, timeout=5) as r:
    print(r.read().decode('utf-8'))
except Exception as e:
  sys.exit(2)
PYCODE
)
}

echo "Checking backend API..."
if ! $PY - <<PYCODE
import sys, urllib.request
try:
  urllib.request.urlopen('http://localhost:5000/api/health', timeout=5)
except Exception as e:
  sys.exit(2)
PYCODE
then
  echo "Backend health check failed"
  exit 2
fi

echo "Backend is healthy"
exit 0
