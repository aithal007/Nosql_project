#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Load our stored runs (results/sample_outputs/logetl_postgres_dump.sql.gz) into
# the local reporting database, so that the Results and Compare pages show them.
#   bash setup/load_stored_runs.sh              only if the database has no runs
#   bash setup/load_stored_runs.sh --replace    back the existing runs up, then replace them
# ---------------------------------------------------------------------------
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/env.sh"
DUMP="$LOGETL_HOME/results/sample_outputs/logetl_postgres_dump.sql.gz"
sql() { psql "$LOGETL_PG_DSN" -v ON_ERROR_STOP=1 -qAt "$@"; }

gzip -t "$DUMP"
echo "server: $(sql -c 'SHOW server_version'), database: $(sql -c 'SELECT current_database()')"
runs=0
[[ -n "$(sql -c "SELECT to_regclass('public.etl_run')")" ]] && runs=$(sql -c "SELECT count(*) FROM etl_run")
if [[ "$runs" != 0 ]]; then
  if [[ "${1:-}" != --replace ]]; then
    echo "[stop] this database already holds $runs runs; nothing was changed."
    echo "       To back them up and replace them:  bash setup/load_stored_runs.sh --replace"
    exit 1
  fi
  backup="$HOME/logetl_backup_$(date +%Y%m%d_%H%M%S).sql.gz"
  pg_dump --no-owner --dbname "$LOGETL_PG_DSN" | gzip > "$backup"
  echo "[ok] the $runs existing runs are saved in $backup"
fi
# one transaction: if anything fails, the database stays as it was
{ echo "DROP OWNED BY CURRENT_USER;"; zcat "$DUMP"; } | sql --single-transaction -f - >/dev/null
echo "[ok] $(sql -c "SELECT count(*) FROM etl_run WHERE status='SUCCESS'") successful runs loaded"
