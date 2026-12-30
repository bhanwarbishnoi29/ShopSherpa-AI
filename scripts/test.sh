#!/usr/bin/env bash
# Backend tests, frontend type check, unit tests and build. Needs the database.
set -euo pipefail
cd "$(dirname "$0")/.."
(cd backend && .venv/bin/python -m pytest)   # also checks that the TypeScript types match the API
(cd frontend && npm run typecheck && npm test && npm run build)
echo "All checks passed. For the browser tests see docs/TESTING.md"
