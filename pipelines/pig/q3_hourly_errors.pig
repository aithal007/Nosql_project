/*
 * LogETL - Apache Pig pipeline - Query 3: Hourly Error Analysis
 * For each log_date and log_hour: requests with status 400-599, all requests,
 * error_rate = errors / total, distinct hosts that produced >= 1 error.
 * Parameters: PARSED, OUTPUT
 */
SET job.name 'logetl-pig-q3-hourly-errors';

parsed = LOAD '$PARSED' USING PigStorage('\t') AS (batch_id:int, host:chararray, ts:chararray,
         log_date:chararray, log_hour:int, http_method:chararray, resource_path:chararray,
         protocol_version:chararray, status_code:int, bytes_transferred:long);

by_hour = GROUP parsed BY (log_date, log_hour);

q3 = FOREACH by_hour {
    errors      = FILTER parsed BY status_code >= 400 AND status_code <= 599;
    error_hosts = DISTINCT errors.host;
    GENERATE FLATTEN(group)                                      AS (log_date, log_hour),
             COUNT_STAR(errors)                                  AS error_request_count,
             COUNT_STAR(parsed)                                  AS total_request_count,
             (double)COUNT_STAR(errors) / (double)COUNT_STAR(parsed) AS error_rate,
             COUNT_STAR(error_hosts)                             AS distinct_error_hosts;
};

STORE q3 INTO '$OUTPUT' USING PigStorage('\t');
