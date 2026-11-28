/*
 * LogETL - Apache Pig pipeline - Query 1: Daily Traffic Summary
 * For each log_date and status_code: request_count, total_bytes.
 * Parameters: PARSED (parsed batch dirs, glob or comma list), OUTPUT
 */
SET job.name 'logetl-pig-q1-daily-traffic';

parsed = LOAD '$PARSED' USING PigStorage('\t') AS (batch_id:int, host:chararray, ts:chararray,
         log_date:chararray, log_hour:int, http_method:chararray, resource_path:chararray,
         protocol_version:chararray, status_code:int, bytes_transferred:long);

by_day_status = GROUP parsed BY (log_date, status_code);

q1 = FOREACH by_day_status GENERATE
        FLATTEN(group)                     AS (log_date, status_code),
        COUNT_STAR(parsed)                 AS request_count,
        SUM(parsed.bytes_transferred)      AS total_bytes;

STORE q1 INTO '$OUTPUT' USING PigStorage('\t');
