-- ============================================================================
-- LogETL - Apache Hive pipeline - Query 2: Top Requested Resources
-- Top 20 resource paths by request count (ties: resource_path ascending).
-- Variables: RUN_TAG, MAX_BATCH, OUT_DIR
-- ============================================================================
USE logetl;
SET hive.query.name=logetl-hive-q2-top-resources;

INSERT OVERWRITE DIRECTORY '${hivevar:OUT_DIR}'
ROW FORMAT DELIMITED FIELDS TERMINATED BY '\t'
SELECT resource_path,
       COUNT(*)               AS request_count,
       SUM(bytes_transferred) AS total_bytes,
       COUNT(DISTINCT host)   AS distinct_host_count
FROM parsed_logs
WHERE run_tag = '${hivevar:RUN_TAG}' AND batch_id <= ${hivevar:MAX_BATCH}
  AND resource_path IS NOT NULL
GROUP BY resource_path
ORDER BY request_count DESC, resource_path ASC
LIMIT 20;
