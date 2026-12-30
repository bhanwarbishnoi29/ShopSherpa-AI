#!/usr/bin/env bash
# One-time setup: Python packages, Node packages and .env. Safe to run again.
set -euo pipefail
cd "$(dirname "$0")/.."

PYTHON=""
for candidate in python3.13 python3.12 python3.11 python3; do
  if command -v "$candidate" >/dev/null && "$candidate" -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then
    PYTHON="$candidate"; break
  fi
done
[ -n "$PYTHON" ] || { echo "Python 3.11 or newer is needed. On a Mac: brew install python@3.13"; exit 1; }
command -v node >/dev/null || { echo "Node.js 22 or newer is needed. On a Mac: brew install node"; exit 1; }
node -e 'const [a,b]=process.versions.node.split(".").map(Number); process.exit(a>22||(a===22&&b>=22)?0:1)' \
  || { echo "Node.js 22.22 or newer is needed. You have $(node --version)"; exit 1; }

[ -f .env ] || { cp .env.example .env; echo "Created .env"; }
[ -d backend/.venv ] || "$PYTHON" -m venv backend/.venv
backend/.venv/bin/python -m pip install --quiet --upgrade pip
backend/.venv/bin/python -m pip install --quiet -r backend/requirements.txt
(cd frontend && npm install)
# dev.sh compares this file with the package lists and runs the setup again after an update.
cat backend/requirements.txt frontend/package-lock.json > backend/.venv/installed.txt
echo "Setup finished. Next: ./scripts/dev.sh"
