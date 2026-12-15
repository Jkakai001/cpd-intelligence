#!/usr/bin/env bash
# One time setup: virtual environment, dependencies, .env, database and donor dashboard.
set -euo pipefail
cd "$(dirname "$0")/.."
# Pick the first Python >= 3.10 on PATH (macOS /usr/bin/python3 is 3.9).
PY=""
for c in python3.13 python3.12 python3.11 python3.10 python3 python; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
    PY="$c"; break
  fi
done
[ -n "$PY" ] || { echo "Python 3.10+ is required; install it (e.g. brew install python@3.12)." >&2; exit 1; }
# Rebuild a venv left over from an older Python.
if [ -x .venv/bin/python ] && ! .venv/bin/python -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
  rm -rf .venv
fi
"$PY" -m venv .venv
# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -e ".[dashboard,dev]"
[ -f .env ] || cp .env.example .env
cpd registry
cpd import-manual
cpd viz
echo "Done. Add ANTHROPIC_API_KEY to .env, then run: cpd run"
