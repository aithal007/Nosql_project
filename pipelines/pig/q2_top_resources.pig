/*
 * LogETL - Apache Pig pipeline - Query 2: Top Requested Resources
 * Top 20 resource paths by request count (ties: resource_path ascending), with
 * total bytes and the number of distinct hosts.  Records without a path are not ranked.
 * Parameters: PARSED, OUTPUT
 */
SET job.name 'logetl-pig-q2-top-resources';

parsed = LOAD '$PARSED' USING PigStorage('\t') AS (batch_id:int, host:chararray, ts:chararray,
         log_date:chararray, log_hour:int, http_method:chararray, resource_path:chararray,
         protocol_version:chararray, status_code:int, bytes_transferred:long);

with_path = FILTER parsed BY resource_path IS NOT NULL;
by_path   = GROUP with_path BY resource_path;

per_path = FOREACH by_path {
    hosts = DISTINCT with_path.host;
    GENERATE group                          AS resource_path,
             COUNT_STAR(with_path)          AS request_count,
             SUM(with_path.bytes_transferred) AS total_bytes,
             COUNT_STAR(hosts)              AS distinct_host_count;
};

ranked = ORDER per_path BY request_count DESC, resource_path ASC;
top20  = LIMIT ranked 20;

STORE top20 INTO '$OUTPUT' USING PigStorage('\t');
