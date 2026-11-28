-- ============================================================================
-- LogETL - Apache Hive pipeline - ETL for ONE batch
-- Variables: RUN_TAG, BATCH_ID, RAW_DIR (HDFS dir holding this batch's raw lines)
-- One multi-insert scans the batch once and writes
--   parsed_logs     structured records          (valid)
--   malformed_logs  raw malformed records       (kept, never dropped)
--   batch_stats     total / valid / malformed counts
-- ============================================================================
USE logetl;
SET hive.query.name=logetl-hive-etl-batch-${hivevar:BATCH_ID};

ALTER TABLE raw_logs ADD IF NOT EXISTS
  PARTITION (run_tag='${hivevar:RUN_TAG}', batch_id=${hivevar:BATCH_ID}) LOCATION '${hivevar:RAW_DIR}';

FROM (
  SELECT g.line, g.ok, g.host, g.dd, g.yyyy, g.hh, g.mmss, g.status, g.nbytes,
         CASE g.mon WHEN 'Jan' THEN '01' WHEN 'Feb' THEN '02' WHEN 'Mar' THEN '03' WHEN 'Apr' THEN '04'
                    WHEN 'May' THEN '05' WHEN 'Jun' THEN '06' WHEN 'Jul' THEN '07' WHEN 'Aug' THEN '08'
                    WHEN 'Sep' THEN '09' WHEN 'Oct' THEN '10' WHEN 'Nov' THEN '11' WHEN 'Dec' THEN '12' END AS mm,
         -- request = method, resource path, protocol "wherever present" (pattern always matches)
         regexp_extract(g.request, '(?s)^\\s*(?:(\\S+)(?:\\s+(\\S+))?(?:.*?\\s(HTTP/\\d+\\.\\d+))?)?.*\\z', 1) AS http_method,
         regexp_extract(g.request, '(?s)^\\s*(?:(\\S+)(?:\\s+(\\S+))?(?:.*?\\s(HTTP/\\d+\\.\\d+))?)?.*\\z', 2) AS resource_path,
         regexp_extract(g.request, '(?s)^\\s*(?:(\\S+)(?:\\s+(\\S+))?(?:.*?\\s(HTTP/\\d+\\.\\d+))?)?.*\\z', 3) AS protocol_version
  FROM (
    SELECT r.line, r.ok,
           regexp_extract(r.line, '(?s)^(\\S+) \\S+ \\S+ \\[(\\d{2})/(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)/(\\d{4}):(\\d{2}):(\\d{2}:\\d{2}) [+-]\\d{4}\\] "(.*)" (\\d{3})(?: (\\d+|-))?\\z', 1) AS host,
           regexp_extract(r.line, '(?s)^(\\S+) \\S+ \\S+ \\[(\\d{2})/(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)/(\\d{4}):(\\d{2}):(\\d{2}:\\d{2}) [+-]\\d{4}\\] "(.*)" (\\d{3})(?: (\\d+|-))?\\z', 2) AS dd,
           regexp_extract(r.line, '(?s)^(\\S+) \\S+ \\S+ \\[(\\d{2})/(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)/(\\d{4}):(\\d{2}):(\\d{2}:\\d{2}) [+-]\\d{4}\\] "(.*)" (\\d{3})(?: (\\d+|-))?\\z', 3) AS mon,
           regexp_extract(r.line, '(?s)^(\\S+) \\S+ \\S+ \\[(\\d{2})/(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)/(\\d{4}):(\\d{2}):(\\d{2}:\\d{2}) [+-]\\d{4}\\] "(.*)" (\\d{3})(?: (\\d+|-))?\\z', 4) AS yyyy,
           regexp_extract(r.line, '(?s)^(\\S+) \\S+ \\S+ \\[(\\d{2})/(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)/(\\d{4}):(\\d{2}):(\\d{2}:\\d{2}) [+-]\\d{4}\\] "(.*)" (\\d{3})(?: (\\d+|-))?\\z', 5) AS hh,
           regexp_extract(r.line, '(?s)^(\\S+) \\S+ \\S+ \\[(\\d{2})/(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)/(\\d{4}):(\\d{2}):(\\d{2}:\\d{2}) [+-]\\d{4}\\] "(.*)" (\\d{3})(?: (\\d+|-))?\\z', 6) AS mmss,
           regexp_extract(r.line, '(?s)^(\\S+) \\S+ \\S+ \\[(\\d{2})/(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)/(\\d{4}):(\\d{2}):(\\d{2}:\\d{2}) [+-]\\d{4}\\] "(.*)" (\\d{3})(?: (\\d+|-))?\\z', 7) AS request,
           regexp_extract(r.line, '(?s)^(\\S+) \\S+ \\S+ \\[(\\d{2})/(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)/(\\d{4}):(\\d{2}):(\\d{2}:\\d{2}) [+-]\\d{4}\\] "(.*)" (\\d{3})(?: (\\d+|-))?\\z', 8) AS status,
           regexp_extract(r.line, '(?s)^(\\S+) \\S+ \\S+ \\[(\\d{2})/(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)/(\\d{4}):(\\d{2}):(\\d{2}:\\d{2}) [+-]\\d{4}\\] "(.*)" (\\d{3})(?: (\\d+|-))?\\z', 9) AS nbytes
    FROM (
      -- whole-line grammar: a record is VALID iff it matches, otherwise MALFORMED
      SELECT line,
             line RLIKE '(?s)^(\\S+) \\S+ \\S+ \\[(\\d{2})/(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)/(\\d{4}):(\\d{2}):(\\d{2}:\\d{2}) [+-]\\d{4}\\] "(.*)" (\\d{3})(?: (\\d+|-))?\\z' AS ok
      FROM raw_logs
      WHERE run_tag = '${hivevar:RUN_TAG}' AND batch_id = ${hivevar:BATCH_ID}
    ) r
  ) g
) src
INSERT OVERWRITE TABLE parsed_logs PARTITION (run_tag='${hivevar:RUN_TAG}', batch_id=${hivevar:BATCH_ID})
  SELECT host,
         concat(yyyy, '-', mm, '-', dd, ' ', hh, ':', mmss)                 AS ts,
         concat(yyyy, '-', mm, '-', dd)                                     AS log_date,
         CAST(hh AS INT)                                                      AS log_hour,
         CASE WHEN http_method      = '' THEN NULL ELSE http_method END       AS http_method,
         CASE WHEN resource_path    = '' THEN NULL ELSE resource_path END     AS resource_path,
         CASE WHEN protocol_version = '' THEN NULL ELSE protocol_version END  AS protocol_version,
         CAST(status AS INT)                                                  AS status_code,
         CASE WHEN nbytes IS NULL OR nbytes = '' OR nbytes = '-' THEN CAST(0 AS BIGINT)
              ELSE CAST(nbytes AS BIGINT) END                                 AS bytes_transferred
  WHERE ok
INSERT OVERWRITE TABLE malformed_logs PARTITION (run_tag='${hivevar:RUN_TAG}', batch_id=${hivevar:BATCH_ID})
  SELECT line
  WHERE NOT ok
INSERT OVERWRITE TABLE batch_stats PARTITION (run_tag='${hivevar:RUN_TAG}', batch_id=${hivevar:BATCH_ID})
  SELECT COUNT(*),
         SUM(CASE WHEN ok THEN 1 ELSE 0 END),
         SUM(CASE WHEN ok THEN 0 ELSE 1 END);

-- report the accounting + malformed records back to the controller
SELECT concat_ws('\t', 'LOGETL_STATS', CAST(total_records AS STRING), CAST(valid_records AS STRING),
                 CAST(malformed_records AS STRING))
FROM batch_stats WHERE run_tag = '${hivevar:RUN_TAG}' AND batch_id = ${hivevar:BATCH_ID};

SELECT concat('LOGETL_MALFORMED\t', line)
FROM malformed_logs WHERE run_tag = '${hivevar:RUN_TAG}' AND batch_id = ${hivevar:BATCH_ID}
LIMIT ${hivevar:MALFORMED_LIMIT};
