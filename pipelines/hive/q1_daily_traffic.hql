-- ============================================================================
-- LogETL - Apache Hive pipeline - Query 1: Daily Traffic Summary
-- Variables: RUN_TAG, MAX_BATCH (results cover batches 1..MAX_BATCH), OUT_DIR
-- ============================================================================
USE logetl;
SET hive.query.name=logetl-hive-q1-daily-traffic;

INSERT OVERWRITE DIRECTORY '${hivevar:OUT_DIR}'
ROW FORMAT DELIMITED FIELDS TERMINATED BY '\t'
SELECT log_date,
       status_code,
       COUNT(*)               AS request_count,
       SUM(bytes_transferred) AS total_bytes
FROM parsed_logs
WHERE run_tag = '${hivevar:RUN_TAG}' AND batch_id <= ${hivevar:MAX_BATCH}
GROUP BY log_date, status_code;
