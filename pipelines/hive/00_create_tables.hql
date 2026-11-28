-- ============================================================================
-- LogETL - Apache Hive pipeline - schema (run once before each Hive run)
-- Variables: RAW_ROOT  HDFS directory under which raw batches are staged
-- ============================================================================
CREATE DATABASE IF NOT EXISTS logetl;
USE logetl;

-- Raw batches, one partition per (run, batch).  RegexSerDe '(?s)(.*)' maps the
-- WHOLE line to one column: the default LazySimpleSerDe would cut lines at the
-- \001 byte, which occurs in 7 records of the official dataset.
DROP TABLE IF EXISTS raw_logs;
CREATE EXTERNAL TABLE raw_logs (line STRING)
PARTITIONED BY (run_tag STRING, batch_id INT)
ROW FORMAT SERDE 'org.apache.hadoop.hive.serde2.RegexSerDe'
WITH SERDEPROPERTIES ('input.regex' = '(?s)(.*)')
STORED AS TEXTFILE
LOCATION '${hivevar:RAW_ROOT}';

-- Structured records (columnar ORC, partitioned per run and batch)
DROP TABLE IF EXISTS parsed_logs;
CREATE TABLE parsed_logs (
    host              STRING,
    ts                STRING,
    log_date          STRING,
    log_hour          INT,
    http_method       STRING,
    resource_path     STRING,
    protocol_version  STRING,
    status_code       INT,
    bytes_transferred BIGINT
)
PARTITIONED BY (run_tag STRING, batch_id INT)
STORED AS ORC;

-- Malformed records are kept, never silently dropped
DROP TABLE IF EXISTS malformed_logs;
CREATE TABLE malformed_logs (line STRING)
PARTITIONED BY (run_tag STRING, batch_id INT)
STORED AS ORC;

-- Per-batch record accounting computed by Hive itself
DROP TABLE IF EXISTS batch_stats;
CREATE TABLE batch_stats (total_records BIGINT, valid_records BIGINT, malformed_records BIGINT)
PARTITIONED BY (run_tag STRING, batch_id INT)
STORED AS ORC;
