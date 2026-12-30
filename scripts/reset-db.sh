#!/usr/bin/env bash
# DELETE all data in the local database and create the demo data again.
set -euo pipefail
cd "$(dirname "$0")/../backend"
read -r -p "This deletes ALL data in the local ShopSherpa database. Type yes to continue: " answer
[ "$answer" = "yes" ] || { echo "Nothing was changed."; exit 1; }
.venv/bin/python -m alembic upgrade head
.venv/bin/python -m scripts.seed --reset
echo "Done. Everybody must sign in again."
