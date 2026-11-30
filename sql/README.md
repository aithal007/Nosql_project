# sql/: PostgreSQL reporting schema and queries

| file | what it is |
|---|---|
| `schema.sql` | the reporting schema: `etl_run`, `etl_batch`, `query_execution`, the result tables `q1_daily_traffic`, `q2_top_resources`, `q3_hourly_errors`, `malformed_record`, `CHECK` constraints and reporting views. Applied by `setup/setup_postgres.sh` |
| `reporting_queries.sql` | ready-made queries for the demo and for browsing runs in `psql` |
| `check_snapshot_equivalence.sql` | compares one result snapshot (`batch_id = :wm`) across several runs; every query must have one fingerprint |

The **load scripts** are in Python: `logetl/results.py` validates each engine's rows and `logetl/db.py`
writes them, with the run metadata, in one transaction. Diagram of the schema: top-level README, "Results in PostgreSQL".

```bash
psql "host=127.0.0.1 dbname=logetl user=logetl password=logetl" -f sql/reporting_queries.sql
```

A dump of the database with all experiment runs: `results/sample_outputs/logetl_postgres_dump.sql.gz`.
