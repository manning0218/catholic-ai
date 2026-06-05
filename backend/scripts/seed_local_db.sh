#!/usr/bin/env bash
set -euo pipefail

docker compose exec -T postgres psql -U postgres -d catholic_ai < db/001_init.sql
uv run python scripts/import_douay_rheims.py
uv run python scripts/import_catechism.py --download-missing
uv run python scripts/import_church_fathers.py --download-missing
uv run python scripts/import_canon_law.py
uv run python scripts/import_councils.py
