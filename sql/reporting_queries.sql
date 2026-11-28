-- ===========================================================================
-- LogETL - handy reporting queries (psql) used in the demo
--   psql "host=127.0.0.1 dbname=logetl user=logetl password=logetl" -f sql/reporting_queries.sql
-- ===========================================================================

-- 1. all runs with their execution metadata
SELECT run_id, pipeline, status, label, batch_size, num_batches, avg_batch_size,
       total_records, malformed_records, runtime_seconds, started_at
FROM v_run_overview ORDER BY run_id DESC LIMIT 20;

-- 2. batches of the latest successful run (batch IDs, sizes, valid/malformed, duration)
SELECT b.*
FROM etl_batch b
WHERE b.run_id = (SELECT max(run_id) FROM etl_run WHERE status = 'SUCCESS' AND label <> 'selftest')
ORDER BY b.batch_id;

-- 3. query executions (runtime of each query inside the engine)
SELECT q.run_id, q.pipeline, q.query_id, q.query_name, q.batch_id, round(q.duration_seconds::numeric, 2) AS seconds,
       q.result_rows, r.batch_size, r.avg_batch_size, round(r.runtime_seconds::numeric, 2) AS run_runtime
FROM query_execution q JOIN etl_run r USING (run_id)
WHERE q.run_id = (SELECT max(run_id) FROM etl_run WHERE status = 'SUCCESS' AND label <> 'selftest')
ORDER BY q.query_id;

-- 4. final results of the latest run of every pipeline (every row: pipeline, run_id, batch_id, executed_at)
SELECT pipeline, run_id, batch_id, executed_at, rank, resource_path, request_count, total_bytes, distinct_host_count
FROM v_final_q2
WHERE run_id IN (SELECT max(run_id) FROM etl_run WHERE status = 'SUCCESS' AND label <> 'selftest' GROUP BY pipeline)
ORDER BY pipeline, rank;

-- 5. daily traffic of one day across pipelines (must be identical)
SELECT pipeline, run_id, log_date, status_code, request_count, total_bytes
FROM v_final_q1
WHERE log_date = DATE '1995-07-13'
  AND run_id IN (SELECT max(run_id) FROM etl_run WHERE status = 'SUCCESS' AND label <> 'selftest' GROUP BY pipeline)
ORDER BY status_code, pipeline;

-- 6. hours with the highest error rate (Q3)
SELECT log_date, log_hour, error_request_count, total_request_count, round((100 * error_rate)::numeric, 2) AS error_pct,
       distinct_error_hosts
FROM v_final_q3
WHERE run_id = (SELECT max(run_id) FROM etl_run WHERE status = 'SUCCESS' AND label <> 'selftest')
ORDER BY error_rate DESC LIMIT 10;

-- 7. runtime comparison (successful runs, grouped by pipeline and batch size)
SELECT * FROM v_runtime_comparison ORDER BY batch_size DESC, avg_runtime_s;

-- 8. malformed records kept by the latest run
SELECT run_id, pipeline, batch_id, raw_line FROM malformed_record
WHERE run_id = (SELECT max(run_id) FROM etl_run WHERE status = 'SUCCESS' AND label <> 'selftest');
