-- ===========================================================================
-- LogETL relational reporting store (PostgreSQL 13+)
-- Holds the aggregated query results of every run together with the run and
-- batch execution metadata required by the project statement.
-- Idempotent: safe to run repeatedly.
-- ===========================================================================

-- ---------------------------------------------------------------- runs ----
CREATE TABLE IF NOT EXISTS etl_run (
    run_id             BIGSERIAL PRIMARY KEY,
    pipeline           TEXT        NOT NULL CHECK (pipeline IN ('pig','mapreduce','mongodb','hive')),
    status             TEXT        NOT NULL DEFAULT 'RUNNING'
                                   CHECK (status IN ('RUNNING','SUCCESS','FAILED')),
    batch_size         INTEGER     NOT NULL CHECK (batch_size > 0),     -- configured batch size
    snapshot_every     INTEGER     NOT NULL DEFAULT 0,
    input_files        TEXT        NOT NULL,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    started_at         TIMESTAMPTZ,      -- tool starts reading the input files (t0)
    finished_at        TIMESTAMPTZ,      -- final aggregated results committed here (t1)
    runtime_seconds    DOUBLE PRECISION, -- t1 - t0, monotonic clock
    total_records      BIGINT,           -- input log records processed
    valid_records      BIGINT,
    malformed_records  BIGINT,
    num_batches        INTEGER,          -- non-empty batches
    avg_batch_size     NUMERIC(14,2),    -- total_records / num_batches
    engine_info        TEXT,
    host_info          TEXT,
    error_message      TEXT,
    label              TEXT        NOT NULL DEFAULT 'manual',   -- manual | experiment (Phase 1) | phase2 | demo | selftest
    CHECK (status <> 'SUCCESS' OR (valid_records + malformed_records = total_records))
);
ALTER TABLE etl_run ADD COLUMN IF NOT EXISTS label TEXT NOT NULL DEFAULT 'manual';

-- ------------------------------------------------------------- batches ----
CREATE TABLE IF NOT EXISTS etl_batch (
    run_id             BIGINT      NOT NULL REFERENCES etl_run(run_id) ON DELETE CASCADE,
    batch_id           INTEGER     NOT NULL CHECK (batch_id >= 1),
    pipeline           TEXT        NOT NULL,
    batch_size         INTEGER     NOT NULL CHECK (batch_size > 0),     -- records in THIS batch
    valid_records      INTEGER     NOT NULL,
    malformed_records  INTEGER     NOT NULL,
    first_line_no      BIGINT      NOT NULL,
    last_line_no       BIGINT      NOT NULL,
    started_at         TIMESTAMPTZ NOT NULL,
    finished_at        TIMESTAMPTZ NOT NULL,
    duration_seconds   DOUBLE PRECISION NOT NULL,
    PRIMARY KEY (run_id, batch_id),
    -- no record may be silently dropped by any engine
    CHECK (valid_records + malformed_records = batch_size)
);

-- ------------------------------------------------- query executions ----
-- batch_id = result watermark: the results cover batches 1..batch_id.
-- The final results of a run have batch_id = etl_run.num_batches.
CREATE TABLE IF NOT EXISTS query_execution (
    run_id             BIGINT      NOT NULL REFERENCES etl_run(run_id) ON DELETE CASCADE,
    query_id           TEXT        NOT NULL CHECK (query_id IN ('Q1','Q2','Q3')),
    batch_id           INTEGER     NOT NULL CHECK (batch_id >= 1),
    pipeline           TEXT        NOT NULL,
    query_name         TEXT        NOT NULL,
    started_at         TIMESTAMPTZ NOT NULL,
    finished_at        TIMESTAMPTZ NOT NULL,
    duration_seconds   DOUBLE PRECISION NOT NULL,   -- execution inside the engine
    result_rows        INTEGER     NOT NULL,
    PRIMARY KEY (run_id, query_id, batch_id)
);

-- ------------------------------------------------------ query results ----
-- Every result row carries: pipeline name, run identifier, batch identifier,
-- time of execution  (required by the project statement).
CREATE TABLE IF NOT EXISTS q1_daily_traffic (
    run_id         BIGINT      NOT NULL REFERENCES etl_run(run_id) ON DELETE CASCADE,
    pipeline       TEXT        NOT NULL,
    batch_id       INTEGER     NOT NULL,
    executed_at    TIMESTAMPTZ NOT NULL,
    log_date       DATE        NOT NULL,
    status_code    INTEGER     NOT NULL,
    request_count  BIGINT      NOT NULL,
    total_bytes    BIGINT      NOT NULL,
    PRIMARY KEY (run_id, batch_id, log_date, status_code)
);

CREATE TABLE IF NOT EXISTS q2_top_resources (
    run_id               BIGINT      NOT NULL REFERENCES etl_run(run_id) ON DELETE CASCADE,
    pipeline             TEXT        NOT NULL,
    batch_id             INTEGER     NOT NULL,
    executed_at          TIMESTAMPTZ NOT NULL,
    rank                 INTEGER     NOT NULL CHECK (rank BETWEEN 1 AND 20),
    resource_path        TEXT        NOT NULL,
    request_count        BIGINT      NOT NULL,
    total_bytes          BIGINT      NOT NULL,
    distinct_host_count  BIGINT      NOT NULL,
    PRIMARY KEY (run_id, batch_id, rank)
);

CREATE TABLE IF NOT EXISTS q3_hourly_errors (
    run_id                BIGINT      NOT NULL REFERENCES etl_run(run_id) ON DELETE CASCADE,
    pipeline              TEXT        NOT NULL,
    batch_id              INTEGER     NOT NULL,
    executed_at           TIMESTAMPTZ NOT NULL,
    log_date              DATE        NOT NULL,
    log_hour              SMALLINT    NOT NULL CHECK (log_hour BETWEEN 0 AND 23),
    error_request_count   BIGINT      NOT NULL,
    total_request_count   BIGINT      NOT NULL,
    error_rate            DOUBLE PRECISION NOT NULL CHECK (error_rate BETWEEN 0 AND 1),
    distinct_error_hosts  BIGINT      NOT NULL,
    PRIMARY KEY (run_id, batch_id, log_date, log_hour),
    CHECK (error_request_count <= total_request_count)
);

-- ---------------------------------------------------- malformed records ----
CREATE TABLE IF NOT EXISTS malformed_record (
    run_id     BIGINT  NOT NULL REFERENCES etl_run(run_id) ON DELETE CASCADE,
    pipeline   TEXT    NOT NULL,
    batch_id   INTEGER NOT NULL,
    raw_line   TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_malformed_run ON malformed_record(run_id);

-- ================================================================ views ====
CREATE OR REPLACE VIEW v_run_overview AS
SELECT r.run_id,
       'r' || lpad(r.run_id::text, 5, '0')          AS run_tag,
       r.pipeline, r.status, r.batch_size, r.num_batches, r.avg_batch_size,
       r.total_records, r.valid_records, r.malformed_records,
       round(r.runtime_seconds::numeric, 2)          AS runtime_seconds,
       r.started_at, r.finished_at, r.snapshot_every, r.label
FROM etl_run r;

-- final results (watermark = last batch) together with the execution metadata
CREATE OR REPLACE VIEW v_final_q1 AS
SELECT q.run_id, q.pipeline, q.batch_id, q.executed_at, q.log_date, q.status_code,
       q.request_count, q.total_bytes,
       r.batch_size, r.avg_batch_size, r.runtime_seconds
FROM q1_daily_traffic q JOIN etl_run r USING (run_id)
WHERE q.batch_id = r.num_batches;

CREATE OR REPLACE VIEW v_final_q2 AS
SELECT q.run_id, q.pipeline, q.batch_id, q.executed_at, q.rank, q.resource_path,
       q.request_count, q.total_bytes, q.distinct_host_count,
       r.batch_size, r.avg_batch_size, r.runtime_seconds
FROM q2_top_resources q JOIN etl_run r USING (run_id)
WHERE q.batch_id = r.num_batches;

CREATE OR REPLACE VIEW v_final_q3 AS
SELECT q.run_id, q.pipeline, q.batch_id, q.executed_at, q.log_date, q.log_hour,
       q.error_request_count, q.total_request_count, q.error_rate, q.distinct_error_hosts,
       r.batch_size, r.avg_batch_size, r.runtime_seconds
FROM q3_hourly_errors q JOIN etl_run r USING (run_id)
WHERE q.batch_id = r.num_batches;

-- runtime comparison across pipelines (successful runs only)
CREATE OR REPLACE VIEW v_runtime_comparison AS
SELECT pipeline, batch_size, count(*) AS runs,
       round(avg(runtime_seconds)::numeric, 2) AS avg_runtime_s,
       round(min(runtime_seconds)::numeric, 2) AS min_runtime_s,
       round(max(runtime_seconds)::numeric, 2) AS max_runtime_s,
       max(num_batches) AS num_batches, max(avg_batch_size) AS avg_batch_size
FROM etl_run WHERE status = 'SUCCESS' AND label <> 'selftest'
GROUP BY pipeline, batch_size;
