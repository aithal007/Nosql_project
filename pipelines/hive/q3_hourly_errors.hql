-- ============================================================================
-- LogETL - Apache Hive pipeline - Query 3: Hourly Error Analysis
-- error = status code 400..599 ; error_rate = errors / total
-- Variables: RUN_TAG, MAX_BATCH, OUT_DIR
-- ============================================================================
USE logetl;
SET hive.query.name=logetl-hive-q3-hourly-errors;

INSERT OVERWRITE DIRECTORY '${hivevar:OUT_DIR}'
ROW FORMAT DELIMITED FIELDS TERMINATED BY '\t'
SELECT log_date,
       log_hour,
       SUM(CASE WHEN status_code BETWEEN 400 AND 599 THEN 1 ELSE 0 END)            AS error_request_count,
       COUNT(*)                                                                   AS total_request_count,
       CAST(SUM(CASE WHEN status_code BETWEEN 400 AND 599 THEN 1 ELSE 0 END) AS DOUBLE)
         / CAST(COUNT(*) AS DOUBLE)                                               AS error_rate,
       COUNT(DISTINCT CASE WHEN status_code BETWEEN 400 AND 599 THEN host END)    AS distinct_error_hosts
FROM parsed_logs
WHERE run_tag = '${hivevar:RUN_TAG}' AND batch_id <= ${hivevar:MAX_BATCH}
GROUP BY log_date, log_hour;
