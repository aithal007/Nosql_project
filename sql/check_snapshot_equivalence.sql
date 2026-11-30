-- Compare one result snapshot (batch_id = :wm) across several runs:
-- every query must have exactly one distinct fingerprint and no missing runs.
--   psql ... -v wm=2 -v runs='1,2,3,5' -f sql/check_snapshot_equivalence.sql
WITH requested_runs AS (
  SELECT DISTINCT unnest(string_to_array(:'runs', ',')::bigint[]) AS run_id
), fingerprints AS (
  SELECT 'Q1' AS q, run_id,
         md5(string_agg(concat_ws('|', log_date, status_code, request_count, total_bytes), ';'
                        ORDER BY log_date, status_code)) AS fp
  FROM q1_daily_traffic WHERE batch_id = :wm AND run_id = ANY (string_to_array(:'runs', ',')::bigint[])
  GROUP BY run_id
  UNION ALL
  SELECT 'Q2', run_id,
         md5(string_agg(concat_ws('|', rank, resource_path, request_count, total_bytes, distinct_host_count), ';'
                        ORDER BY rank))
  FROM q2_top_resources WHERE batch_id = :wm AND run_id = ANY (string_to_array(:'runs', ',')::bigint[])
  GROUP BY run_id
  UNION ALL
  SELECT 'Q3', run_id,
         md5(string_agg(concat_ws('|', log_date, log_hour, error_request_count, total_request_count, error_rate,
                                  distinct_error_hosts), ';' ORDER BY log_date, log_hour))
  FROM q3_hourly_errors WHERE batch_id = :wm AND run_id = ANY (string_to_array(:'runs', ',')::bigint[])
  GROUP BY run_id
)
SELECT queries.q, count(DISTINCT fp) AS distinct_fingerprints,
       string_agg(f.run_id::text, ',' ORDER BY f.run_id) AS runs,
       string_agg(r.run_id::text, ',' ORDER BY r.run_id) FILTER (WHERE f.run_id IS NULL) AS missing_runs
FROM (VALUES ('Q1'), ('Q2'), ('Q3')) AS queries(q)
CROSS JOIN requested_runs r
LEFT JOIN fingerprints f ON f.q = queries.q AND f.run_id = r.run_id
GROUP BY queries.q ORDER BY queries.q;
