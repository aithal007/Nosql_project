/*
 * LogETL - Apache Pig pipeline - ETL for ONE batch
 * --------------------------------------------------
 * Parses, cleans and transforms the raw records of one batch with the canonical
 * record grammar (see logetl/spec.py):
 *   $OUTPUT/parsed     structured records (TSV: batch_id + 9 fields, NULL = empty)
 *   $OUTPUT/malformed  raw malformed records (kept, never silently dropped)
 *   $OUTPUT/stats      batch_id, total records, valid records
 * Parameters: INPUT (raw batch dir in HDFS), OUTPUT (batch output dir), BATCH_ID
 */
SET job.name 'logetl-pig-etl-batch-$BATCH_ID';

raw = LOAD '$INPUT' USING TextLoader() AS (line:chararray);

-- one whole-line regular-expression match per record: NULL tuple = malformed
matched = FOREACH raw GENERATE line,
    REGEX_EXTRACT_ALL(line, '(?s)^(\\S+) \\S+ \\S+ \\[(\\d{2})/(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)/(\\d{4}):(\\d{2}):(\\d{2}:\\d{2}) [+-]\\d{4}\\] "(.*)" (\\d{3})(?: (\\d+|-))?\\z') AS f;

SPLIT matched INTO valid IF f IS NOT NULL, malformed IF f IS NULL;

fields = FOREACH valid GENERATE FLATTEN(f) AS (host:chararray, dd:chararray, mon:chararray,
         yyyy:chararray, hh:chararray, mmss:chararray, request:chararray, status:chararray, nbytes:chararray);

dated = FOREACH fields GENERATE
    host,
    CONCAT(yyyy, '-', (CASE mon WHEN 'Jan' THEN '01' WHEN 'Feb' THEN '02' WHEN 'Mar' THEN '03'
                                WHEN 'Apr' THEN '04' WHEN 'May' THEN '05' WHEN 'Jun' THEN '06'
                                WHEN 'Jul' THEN '07' WHEN 'Aug' THEN '08' WHEN 'Sep' THEN '09'
                                WHEN 'Oct' THEN '10' WHEN 'Nov' THEN '11' WHEN 'Dec' THEN '12' END), '-', dd) AS log_date,
    hh, mmss, status, nbytes,
    -- request = method, resource path, protocol "wherever present" (pattern always matches)
    FLATTEN(REGEX_EXTRACT_ALL(request, '(?s)^\\s*(?:(\\S+)(?:\\s+(\\S+))?(?:.*?\\s(HTTP/\\d+\\.\\d+))?)?.*\\z'))
        AS (http_method:chararray, resource_path:chararray, protocol_version:chararray);

structured = FOREACH dated GENERATE
    $BATCH_ID                                   AS batch_id:int,
    host,
    CONCAT(log_date, ' ', hh, ':', mmss)        AS ts,
    log_date,
    (int)hh                                     AS log_hour,
    http_method,
    resource_path,
    protocol_version,
    (int)status                                 AS status_code,
    ((nbytes IS NULL OR nbytes == '-') ? 0L : (long)nbytes) AS bytes_transferred;

STORE structured INTO '$OUTPUT/parsed' USING PigStorage('\t');

bad = FOREACH malformed GENERATE line;
STORE bad INTO '$OUTPUT/malformed' USING PigStorage('\t');

-- batch statistics (COUNT_STAR/SUM are algebraic -> computed with a combiner)
flags = FOREACH matched GENERATE (f IS NULL ? 0 : 1) AS ok:int;
stats = FOREACH (GROUP flags ALL) GENERATE $BATCH_ID AS batch_id, COUNT_STAR(flags) AS total, SUM(flags.ok) AS valid;
STORE stats INTO '$OUTPUT/stats' USING PigStorage('\t');
