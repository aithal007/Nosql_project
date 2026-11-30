# logetl/: the tool (Python controller)

The part that is the **same for every pipeline**: it reads the raw files, cuts batches, hands them to the
selected engine, validates and stores the results, and reports them. It never parses or aggregates log
records itself; that happens in [`../pipelines/`](../pipelines). Start it with `./logetl.sh` (see
`./logetl.sh --help`).

| file | role |
|---|---|
| `spec.py` | **the single specification**: the two regular expressions, derived-field rules, the three query definitions, the pipeline names |
| `cli.py` | command line: `run`, `menu`, `report`, `runs`, `verify`, `status`, `experiment`, `selftest` |
| `controller.py` | one complete run: start the timer (t0), batches, queries, validation, commit (t1), run metadata |
| `batcher.py` | reads the two official `.gz` files in a fixed order and cuts batches of N raw lines, IDs 1..k |
| `results.py` | typed query outputs and the validation every engine's rows pass before loading |
| `db.py` | PostgreSQL access: run, batch and query metadata, result loading, report queries |
| `report.py` | reporting module: results + execution metadata of a run, as text or HTML |
| `verify.py` | cross-pipeline equivalence check, optionally against the test oracle |
| `config.py` | loads `config/logetl.toml` plus environment overrides |
| `hdfs.py` | small WebHDFS (REST) client used by the Hadoop adapters |
| `shell.py` | run logging and external command execution |
| `engines/base.py` | **the adapter interface**: `check_ready`, `prepare`, `process_batch`, `run_query`, `finalize` |
| `engines/__init__.py` | registry: pipeline name → adapter class |
| `engines/pig.py`, `mapreduce.py`, `hive.py`, `mongodb.py` | one adapter per technology |
| `engines/hadoop_common.py` | shared HDFS staging and job plumbing for Pig, MapReduce and Hive |

Switching the pipeline only switches the adapter. The batcher, loader, schema and reports do not change.
