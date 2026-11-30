# pipelines/: the four engine implementations

The same ETL and the same three queries, written four times, once per technology. Everything here runs
**inside the engine**; the Python adapter for each folder (in [`../logetl/engines/`](../logetl/engines))
only uploads raw batches, starts these scripts with parameters, and reads the small result sets back.

All four embed the **same two regular expressions** as [`../logetl/spec.py`](../logetl/spec.py).
[`../tests/test_spec_consistency.py`](../tests/test_spec_consistency.py) extracts every copy and fails if
one differs.

| step | Pig | MapReduce | Hive | MongoDB |
|---|---|---|---|---|
| ETL of one batch | `pig/etl_batch.pig` | `ParseBatchJob.java` | `hive/etl_batch.hql` | `mongodb/etl_parse_batch.json` |
| Q1 Daily Traffic | `pig/q1_daily_traffic.pig` | `DailyTrafficJob.java` | `hive/q1_daily_traffic.hql` | `mongodb/q1_daily_traffic.json` |
| Q2 Top Resources | `pig/q2_top_resources.pig` | `TopResourcesJob.java` | `hive/q2_top_resources.hql` | `mongodb/q2_top_resources.json` |
| Q3 Hourly Errors | `pig/q3_hourly_errors.pig` | `HourlyErrorsJob.java` | `hive/q3_hourly_errors.hql` | `mongodb/q3_hourly_errors.json` |
| one-time set-up | – | `mapreduce/build.sh` (jar) | `hive/00_create_tables.hql` | indexes created by the adapter |
| adapter | `logetl/engines/pig.py` | `logetl/engines/mapreduce.py` | `logetl/engines/hive.py` | `logetl/engines/mongodb.py` |

## pig/: Pig Latin, MapReduce mode on YARN

| file | what it does |
|---|---|
| `etl_batch.pig` | loads one raw batch from HDFS, matches the whole-line regex with `REGEX_EXTRACT_ALL`, splits the request, derives date/hour/bytes, `SPLIT`s valid and malformed records and stores both |
| `q1_daily_traffic.pig` | `GROUP` by (log_date, status_code), `COUNT_STAR` and `SUM(bytes)` over batches 1..b |
| `q2_top_resources.pig` | `GROUP` by path with a nested `DISTINCT` host count, `ORDER BY` count desc, path asc, `LIMIT 20` |
| `q3_hourly_errors.pig` | `GROUP` by (log_date, log_hour), errors = status 400–599, distinct error hosts |

## mapreduce/: hand-written Java jobs on YARN

`build.sh` compiles `src/` into `target/logetl-mr.jar` (not in git). Classes in
`src/main/java/edu/das839/logetl/mr/`:

| class | role |
|---|---|
| `LogEtlDriver` | entry point: `parse`, `q1`, `q2`, `q3` sub-commands called by the adapter |
| `LogRecordParser` | the canonical grammar as a pure Java function (no Hadoop dependency) |
| `ParseBatchJob` | map-only ETL of one batch: valid → `parsed/`, malformed → `malformed/` byte-exact, counters TOTAL/VALID/MALFORMED |
| `DailyTrafficJob` | Q1: key (log_date, status_code) → (count, bytes), with a combiner |
| `TopResourcesJob` | Q2, two chained jobs: (1) composite key (path, host) + secondary sort, so each path's hosts arrive sorted and distinct hosts are counted by detecting host changes; (2) per-mapper top-20 `TreeSet`, one reducer merges |
| `HourlyErrorsJob` | Q3: composite key (date, hour, host) + secondary sort, distinct error hosts in O(1) memory |
| `CompositeKey` | partitioner and grouping comparator for the secondary sorts |
| `LongPairWritable` | two longs (count + bytes, or total + errors), mergeable by addition |

## hive/: HiveQL, Hive 3 on MapReduce/YARN, ORC tables

| file | what it does |
|---|---|
| `00_create_tables.hql` | database `logetl`; external table `raw_logs (line STRING)` partitioned per batch; ORC tables `parsed_logs`, `malformed_logs`, `batch_stats` |
| `etl_batch.hql` | one multi-insert per batch: `RLIKE` + `regexp_extract` into `parsed_logs`, non-matching lines into `malformed_logs`, counts into `batch_stats` |
| `q1/q2/q3_*.hql` | plain SQL over partitions `batch_id <= b`: `GROUP BY`, `COUNT(DISTINCT host)`, `ORDER BY … LIMIT 20`, written to an HDFS directory the adapter reads |

## mongodb/: aggregation pipelines inside mongod

Each `.json` file is one aggregation pipeline (a list of stages) with a `description`. The adapter
replaces the `"__MATCH__"` placeholder with the run and batch filter.

| file | what it does |
|---|---|
| `etl_parse_batch.json` | over the staging collection of raw lines: `$regexFind` with the whole-line regex, `$cond` for valid/malformed, `$arrayElemAt` / `$toInt` / `$toLong` for the fields, `$merge` into the parsed collection |
| `q1_daily_traffic.json` | `$group` by (log_date, status_code) |
| `q2_top_resources.json` | two `$group` stages ((path, host) then path) give an exact distinct-host count without large arrays; `$sort`, `$limit 20` |
| `q3_hourly_errors.json` | `$group` by (date, hour, host), then by (date, hour): errors, totals, rate, distinct error hosts |

## Rules for changing a pipeline

1. The grammar lives in `logetl/spec.py`. A change lands in all four pipelines in one commit, with
   `tests/test_spec_consistency.py` green.
2. After any change here, run the engines check: `./logetl.sh selftest` must print `SELFTEST: PASS`.
3. Query semantics (ties, error range, NULL paths) are defined in `logetl/spec.py` → `QUERIES`.
