#!/usr/bin/env bash
# Regenerate results/phase1/ from the runs stored in PostgreSQL (never edit those files by hand).
#   bash scripts/phase1_results.sh            (inside Ubuntu, services up)
# Phase 1 measured runs: label 'experiment', batch size 1,000,000. Phase 1 demonstrates MongoDB and Hive;
# the MapReduce runs measured under the same conditions are included too.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$HERE"
OUT=results/phase1
BS=1000000
mkdir -p "$OUT"
export PGPASSWORD="${PG_PASS:-logetl}"
sql() { psql -h 127.0.0.1 -U "${PG_USER:-logetl}" -d "${PG_DB:-logetl}" -P footer=off "$@"; }

sql -c "SELECT pipeline, count(*) AS runs, round(avg(runtime_seconds)::numeric, 1) AS mean_s,
               round(min(runtime_seconds)::numeric, 1) AS min_s, round(max(runtime_seconds)::numeric, 1) AS max_s,
               max(num_batches) AS batches, max(avg_batch_size) AS avg_batch_size,
               max(total_records) AS records, max(malformed_records) AS malformed
        FROM etl_run WHERE status = 'SUCCESS' AND label = 'experiment' AND batch_size = $BS
        GROUP BY pipeline ORDER BY pipeline" > "$OUT/summary.txt"

sql -c "SELECT run_id, pipeline, round(runtime_seconds::numeric, 2) AS runtime_s, started_at
        FROM etl_run WHERE status = 'SUCCESS' AND label = 'experiment' AND batch_size = $BS
        ORDER BY run_id" > "$OUT/runs.txt"

sql -c "SELECT r.pipeline, q.run_id, q.query_id, q.query_name, round(q.duration_seconds::numeric, 1) AS seconds, q.result_rows
        FROM query_execution q JOIN etl_run r USING (run_id)
        WHERE r.status = 'SUCCESS' AND r.label = 'experiment' AND r.batch_size = $BS
        ORDER BY q.run_id, q.query_id" > "$OUT/query_times.txt"

IDS=$(sql -At -c "SELECT run_id FROM etl_run WHERE status = 'SUCCESS' AND label = 'experiment'
                  AND batch_size = $BS ORDER BY run_id" | tr '\n' ' ')
./logetl.sh verify --runs $IDS --oracle > "$OUT/verify.txt"
for p in mongodb hive mapreduce; do
  last=$(sql -At -c "SELECT max(run_id) FROM etl_run WHERE status = 'SUCCESS' AND label = 'experiment'
                     AND batch_size = $BS AND pipeline = '$p'")
  if [ -n "$last" ]; then ./logetl.sh report --run-id "$last" > "$OUT/report_$p.txt"; fi
done

# The plans Hive compiles the ETL and Q1-Q3 into: EXPLAIN of each statement of pipelines/hive/*.hql
# (only compiles, reads no data; the tables exist after any Hive run).
plan=$(mktemp)
for f in etl_batch q1_daily_traffic q2_top_resources q3_hourly_errors; do
  { echo "USE logetl;"
    sed -n '/^FROM (\|^INSERT OVERWRITE DIRECTORY/,/;$/p' "pipelines/hive/$f.hql" | sed '1s/^/EXPLAIN /'; } > "$plan"
  echo "==== EXPLAIN pipelines/hive/$f.hql (RUN_TAG=explain, BATCH_ID=1, MAX_BATCH=4)"
  (cd "${STACK_DATA:-$HOME/bigdata/data}/hive" && hive -S --hiveconf hive.root.logger=WARN,console \
     --hivevar RUN_TAG=explain --hivevar BATCH_ID=1 --hivevar MAX_BATCH=4 --hivevar OUT_DIR=/tmp/logetl_explain \
     -f "$plan")
  echo
done > "$OUT/hive_explain.txt"
rm -f "$plan"
echo "[ok] $OUT regenerated from runs: $IDS"
