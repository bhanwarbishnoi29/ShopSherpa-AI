#!/usr/bin/env bash
# Start everything: database, migrations, demo data, backend and frontend. Stop with Ctrl+C.
set -euo pipefail
cd "$(dirname "$0")/.."
# Install when something is missing or when the package lists changed since the last setup.
cat backend/requirements.txt frontend/package-lock.json | cmp -s - backend/.venv/installed.txt \
  && [ -d frontend/node_modules ] || ./scripts/setup.sh

# Set SKIP_DOCKER=1 if you run PostgreSQL yourself.
if [ -z "${SKIP_DOCKER:-}" ]; then
  docker compose up -d --wait db
fi

cd backend
.venv/bin/python -m alembic upgrade head
.venv/bin/python -m scripts.seed
# Imports, expiry and refunds run in their own process, so that a large import never slows down the website.
export RUN_JOBS_IN_WEB=false
.venv/bin/python -m uvicorn app.main:app --reload --port 8000 &
BACKEND=$!
.venv/bin/python -m app.jobs.housekeeping &
JOBS=$!
trap 'kill "$BACKEND" "$JOBS" 2>/dev/null || true' EXIT

echo "Frontend http://localhost:5173   API docs http://localhost:8000/docs"
cd ../frontend
npm run dev
