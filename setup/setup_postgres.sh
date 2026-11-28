#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Step 2 (run as root once): create the PostgreSQL role + database that store
# the aggregated results and execution metadata, then apply sql/schema.sql.
#   wsl -u root -- bash setup/setup_postgres.sh
# ---------------------------------------------------------------------------
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PG_USER="${PG_USER:-logetl}"
PG_PASS="${PG_PASS:-logetl}"
PG_DB="${PG_DB:-logetl}"

systemctl start postgresql >/dev/null 2>&1 || service postgresql start

run_psql() { su postgres -c "psql -v ON_ERROR_STOP=1 -qAt $*"; }

if [[ "$(run_psql "-c \"SELECT 1 FROM pg_roles WHERE rolname='$PG_USER'\"")" != "1" ]]; then
  run_psql "-c \"CREATE ROLE $PG_USER LOGIN PASSWORD '$PG_PASS'\""
fi
if [[ "$(run_psql "-c \"SELECT 1 FROM pg_database WHERE datname='$PG_DB'\"")" != "1" ]]; then
  run_psql "-c \"CREATE DATABASE $PG_DB OWNER $PG_USER\""
fi

PGPASSWORD="$PG_PASS" psql -v ON_ERROR_STOP=1 -q -h 127.0.0.1 -U "$PG_USER" -d "$PG_DB" -f "$HERE/../sql/schema.sql"
echo "[ok] PostgreSQL database '$PG_DB' ready (user '$PG_USER')"
