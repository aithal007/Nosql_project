# LogETL

**Multi-pipeline ETL and reporting for web server logs**
DAS 839 NoSQL Systems · End-semester project · Groups 4 and 29

![Pig](https://img.shields.io/badge/Pig-0.17-B03A7A)
![MapReduce](https://img.shields.io/badge/MapReduce-Hadoop%203.3.6-2B6CB0)
![Hive](https://img.shields.io/badge/Hive-3.1.3-B4741A)
![MongoDB](https://img.shields.io/badge/MongoDB-8.0-2F7D4F)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-14-6A4C93)
![Python](https://img.shields.io/badge/Python-3.10-3D5A80)

LogETL is one tool that runs the same ETL and the same three queries on the NASA web server logs of July and
August 1995 (3,461,613 lines) with any of four engines: **Pig, MapReduce, Hive or MongoDB**. You pick one engine
and a batch size per run. The tool cuts the raw log into batches and hands each batch to that engine, which does
all the parsing, cleaning and aggregation. The results and the run's metadata are stored in **PostgreSQL**, and a
report (command line or web UI) reads them back.

[Final report](docs/report/LogETL_Report.pdf) · [Quick start](#quick-start) · [Submission archive guide](README_SUBMISSION.md) ·
[Google Drive folder](https://drive.google.com/drive/folders/1kFOIUJUfrCM5rXtzt4jeIzMD_OBmlEtT?usp=drive_link)

| | name | engine | also built |
|---|---|---|---|
| BT2024249 | Parikshith Aithal K V | Pig | set-up scripts, engine interface, run controller, CLI, reporting, web UI |
| BT2024044 | Lakshya Jain | MapReduce | record grammar, batcher, HDFS and Hadoop helpers |
| BT2024248 | Lohith Pasumarthi | Hive | PostgreSQL schema and loader, test oracle, selftest and verification |
| BT2024222 | Abbareddy Sahasra | MongoDB | experiments, measurements, charts, results summary |

## The problem in one minute

Every time somebody opened a page on NASA's web server in 1995, the server wrote one line to a log file:

```
199.72.81.55 - - [01/Jul/1995:00:00:01 -0400] "GET /history/apollo/ HTTP/1.0" 200 6245
```

Who asked (`199.72.81.55`), when, for what (`/history/apollo/`), how it ended (status `200`, success) and how many
bytes were sent (`6245`). There are 3,461,613 such lines, and we want three answers from them:

| | question | a piece of the answer |
|---|---|---|
| **Q1** | How busy was each day? | the busiest day was 13 July 1995, with 134,203 requests |
| **Q2** | What was requested most, and by how many distinct hosts? | `/images/NASA-logosmall.gif`: 208,798 requests from 81,518 hosts |
| **Q3** | In which hours did requests fail? | 0.61 % of all requests failed; the worst hour of the day is 02:00 |

LogETL reads raw lines (**extract**), parses fields and runs the queries (**transform**), then stores the results in
PostgreSQL (**load**). Pig uses a dataflow script, MapReduce uses Java jobs, Hive uses SQL, and MongoDB aggregates
documents. All four receive the same batches and use the same query definitions, so we can compare their results
and runtimes.

**What we found:** all four give identical answers in all 74 full runs. MongoDB takes about 4 minutes whatever the
batch size. The three Hadoop engines start a new cluster job for every batch, so cutting the same input into 35
batches instead of 4 makes them take 3.5 to 3.9 times as long.

| word | meaning |
|---|---|
| engine, pipeline | one of Pig, MapReduce, Hive, MongoDB, together with our code for it |
| batch size N, batch ID | the input is processed N lines at a time; the batches are numbered 1, 2, 3, … |
| run | one execution of the whole ETL with one engine and one batch size |
| malformed | a line that does not have the log format: counted and kept, but not used in the queries |
| test oracle | a separate, simple Python program that computes the right answers, used only to check the engines |

## Start here

| to … | open |
|---|---|
| read the final report | [`docs/report/LogETL_Report.pdf`](docs/report/LogETL_Report.pdf) |
| see every measured number | [`results/RESULTS.md`](results/RESULTS.md) |
| watch how it is presented | [`docs/presentation/`](docs/presentation): slide deck and speaker script |
| read a pipeline | [`pipelines/`](pipelines): Pig, MapReduce, Hive, MongoDB |
| read the tool | [`logetl/`](logetl) and [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) |
| check every requirement | [The project statement, point by point](#the-project-statement-point-by-point) and [`SUBMISSION.md`](SUBMISSION.md) |
| install and run it | [Quick start](#quick-start) |

The main folders have a `README.md` that explains their files.

## The project statement, point by point

| the statement asks for | how LogETL does it |
|---|---|
| only the two official `.gz` files, no preprocessing | the batcher streams the decompressed bytes unchanged into the engine ([`data/raw/`](data/raw), checksums verified) |
| the nine fields; bytes `-` counted as 0 | two regular expressions, applied inside each engine ([One grammar](#one-grammar-for-four-engines)) |
| malformed records counted, never dropped | counted per batch, the raw line stored in `malformed_record` |
| the user selects exactly one of the four pipelines | `./logetl.sh run -p <pipeline>`, the interactive menu, or the Run page of the web UI |
| core processing inside the chosen technology | Pig scripts, Java MapReduce jobs, HiveQL, MongoDB aggregation pipelines; Python only moves bytes |
| equivalent semantics in every pipeline | one grammar, one batcher, one set of rules; every run checked against a test oracle ([Is it correct?](#is-it-correct)) |
| results in MySQL or PostgreSQL with pipeline, run ID, batch ID and time | three PostgreSQL result tables; every row carries all four ([Results in PostgreSQL](#results-in-postgresql)) |
| a report with pipeline, query, runtime, batch ID, batch size, average batch size | text, HTML and web report, read back from PostgreSQL ([Reporting](#reporting)) |
| batches of N records, IDs from 1, a smaller last batch still counts | one batcher for all engines ([Batching](#batching)) |
| runtime from the first input read to the final commit | the clock in the controller ([One run](#one-run)); same N for every engine in an experiment |
| a comparison on correctness, runtime, difficulty and suitability | 48 timed runs ([Experiments](#experiments)) and [the comparison](#the-four-pipelines-compared) |
| report, schema and load scripts, sample outputs | [`docs/report/LogETL_Report.pdf`](docs/report/LogETL_Report.pdf), [`sql/schema.sql`](sql/schema.sql), [`logetl/db.py`](logetl/db.py), [`logetl/results.py`](logetl/results.py), [`results/sample_outputs/`](results/sample_outputs) |

---

## Architecture

![Architecture](docs/presentation/excalidraw/D01_architecture.png)

Python only moves data: the **batcher** reads the two official `.gz` files byte for byte and cuts them into
batches of N lines, the **adapter** hands each batch to the selected engine, and the **loader** writes the result
rows to PostgreSQL in one transaction. Everything in between (parsing, filtering, grouping, ranking, counting)
runs inside the engine. All four adapters implement the same four methods
([`logetl/engines/base.py`](logetl/engines/base.py)), so switching engines changes one box and nothing else.

## One run

![One run, start to finish](docs/presentation/excalidraw/D02_one_run.png)

The clock starts at **t0**, the first read of the input, and stops at **t1**, the final PostgreSQL commit.
Starting services, building the jar and rendering the report stay outside it.

## Batching

![Batching](docs/presentation/excalidraw/D04_batching.png)

| rule | detail |
|---|---|
| batch IDs | 1 to k, in input order; a batch can cross from the July file into the August file |
| last batch | the only one that can be smaller than N |
| useful sizes | we measured N = 100,000 to 1,000,000. Below about N = 1,300 (more than 2,700 batches) the list of batch folders no longer fits on one Pig or MapReduce command line |
| average batch size | total records / batches, stored in `etl_run.avg_batch_size` |
| result `batch_id` | a result with `batch_id = b` covers batches 1 to b. Top-20 lists and distinct hosts cannot be added up across batches, so every query runs over all batches seen so far; the final results have `batch_id = k` |

Every engine receives identical batches, so runs are comparable across engines.

## One grammar for four engines

![Parsing](docs/presentation/excalidraw/D03_parsing.png)

Two regular expressions in [`logetl/spec.py`](logetl/spec.py) define a valid line and its request. The Pig,
MapReduce, Hive and MongoDB code embed exactly these two, and
[`tests/test_spec_consistency.py`](tests/test_spec_consistency.py) fails if any copy differs. Each engine extracts the nine fields the statement names: host, timestamp, log date, log hour, HTTP method,
resource path, protocol version, status code and bytes (`-` counts as 0). Of the 3,461,613
lines, exactly one is malformed: the last line of July, cut off after `alyssa.p`. It is counted, stored and left
out of the queries. The 18 lines with bytes that are not valid UTF-8 are read as text by the same rule in every
engine (U+FFFD for each bad sequence): Hadoop does this itself, for MongoDB the driver does it, because MongoDB
stores text only as UTF-8.

## The four pipelines

| | Pig | MapReduce | Hive | MongoDB |
|---|---|---|---|---|
| **batch goes to** | a file in HDFS | a file in HDFS | a partition of the external table `raw_logs` | a staging collection (`insert_many`) |
| **ETL** | `etl_batch.pig`: `REGEX_EXTRACT_ALL`, `SPLIT` valid / malformed | `ParseBatchJob`, map-only | `etl_batch.hql`: one multi-insert into ORC tables | `etl_parse_batch.json`: `$regexFind`, `$cond`, `$toInt` |
| **queries** | `GROUP`, nested `DISTINCT`, `ORDER`, `LIMIT` | three Java jobs, secondary sort for the top 20 | `GROUP BY`, `COUNT(DISTINCT host)`, `ORDER BY … LIMIT 20` | three aggregation pipelines |
| **lines of engine code** | 74 | 597 | 126 | 96 |
| **source** | [`pipelines/pig/`](pipelines/pig) | [`pipelines/mapreduce/`](pipelines/mapreduce) | [`pipelines/hive/`](pipelines/hive) | [`pipelines/mongodb/`](pipelines/mongodb) |

Each engine in more depth, with EXPLAIN plans and job graphs: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## The three queries

| | query | one row per | columns |
|---|---|---|---|
| **Q1** | daily traffic | day × status code | requests, total bytes |
| **Q2** | top requested resources | rank 1 to 20 | path, requests, total bytes, distinct hosts (ties broken by path) |
| **Q3** | hourly errors | day × hour | requests with status 400 to 599, all requests, error rate, distinct hosts with an error |

## Results in PostgreSQL

![Schema](docs/presentation/excalidraw/D09_schema.png)

Every result row carries `run_id`, `pipeline`, `batch_id` and `executed_at`. `etl_run`, `etl_batch` and
`query_execution` hold the runtime, the batch statistics and each query's time. Two `CHECK` constraints make the
database refuse a run in which an engine lost a line. Schema and reporting views: [`sql/schema.sql`](sql/schema.sql).

## Reporting

![The Results page of the web UI](docs/report/figures/ui_app_results.png)

The report reads everything back from PostgreSQL: the selected pipeline, the run ID, the runtime, the batch size,
the number of batches and the average batch size, each query's name and time, and the Q1, Q2 and Q3 rows with
their batch ID and execution time. The same report exists as text and HTML (`./logetl.sh report`) and in the web
UI, which also starts runs, explains each engine and compares them side by side.

## Is it correct?

![Correctness](docs/presentation/excalidraw/D10_correctness.png)

`./logetl.sh selftest` sends 39 tricky lines (missing bytes, HTTP/0.9 requests, quotes inside a request, a cut-off
line, an empty line) through all four engines. `./logetl.sh verify --oracle` compares stored full-data runs with an
independent plain-Python implementation ([`tests/reference_oracle.py`](tests/reference_oracle.py)), which only
the tests import. **All 74 full-data runs match it.** Evidence:
[`results/selftest.txt`](results/selftest.txt),
[`results/sample_outputs/verify_all_runs.txt`](results/sample_outputs/verify_all_runs.txt).

## Experiments

4 engines × 4 batch sizes × 3 repetitions = 48 timed runs on the full data, one at a time on an otherwise idle
laptop, on AC power, with the page cache dropped before each run.

![Runtime against batch size](docs/presentation/excalidraw/C19_runtime_chart.png)

Mean runtime in seconds (3 runs each):

| batch size | batches | MapReduce | Pig | Hive | MongoDB |
|---:|---:|---:|---:|---:|---:|
| 1,000,000 | 4 | 206.0 | 306.1 | 443.9 | 232.5 |
| 500,000 | 7 | 247.4 | 374.0 | 513.4 | 226.0 |
| 250,000 | 14 | 378.4 | 560.5 | 749.7 | **236.3** |
| 100,000 | 35 | 803.6 | 1,064.9 | 1,618.0 | **257.6** |

- **On Hadoop every batch is a new YARN job.** Each extra batch adds 19.5 s on MapReduce, 24.5 s on Pig and
  38.6 s on Hive. On MongoDB it adds 0.9 s, because the server is already running.
- **MongoDB is clearly fastest at 14 and 35 batches.** At 4 and 7 batches its range overlaps with MapReduce's, so
  we do not rank them there.
- **Among the Hadoop engines, MapReduce is fastest and Hive slowest** at every batch size; Pig needs the least code.

Ranges, time split per stage, query times and what the queries found: [`results/RESULTS.md`](results/RESULTS.md).
Every number and chart is regenerated from the stored runs by the scripts in [`scripts/`](scripts).

## The four pipelines compared

| | Pig | MapReduce | Hive | MongoDB |
|---|---|---|---|---|
| **correctness** | identical Q1, Q2, Q3 rows | identical | identical | identical |
| **runtime at N = 1,000,000** | 306.1 s | **206.0 s** | 443.9 s | 232.5 s |
| **runtime at N = 100,000** | 1,064.9 s | 803.6 s | 1,618.0 s | **257.6 s** |
| **cost of one more batch** | +24.5 s | +19.5 s | +38.6 s | **+0.9 s** |
| **difficulty** | low: 74 lines, one regex match, nested `DISTINCT` | highest: 597 lines of Java, custom partitioner and secondary sort | low to read (SQL), but the regex appears 13 times | medium: 96 lines of JSON stages, each easy to test |
| **best suited for** | ETL dataflows over large files | full control when a step does not fit a query language | SQL analytics over large partitioned data | frequent small batches and interactive queries on one server |

For this workload on one machine, MongoDB fits best: its runtime does not depend on the batch size and log records
map naturally to documents. On a multi-node cluster with much more data, the Hadoop engines' fixed start-up per
batch would matter less and their ability to spread the work would matter more.

---

## Quick start

All measurements were made on Windows 11 with WSL2 Ubuntu 22.04 (10 GB RAM for WSL); a clean install on Ubuntu 26.04 passes the selftest on all four
engines and a full MongoDB run. Free
disk space needed: about 10 GB. On Windows, `wsl --install -d Ubuntu-22.04` gives you Ubuntu. Then, in the Ubuntu
terminal:

```bash
# once
git clone https://github.com/aithal007/Nosql_project.git
cd Nosql_project
sudo bash setup/install_system_packages.sh   # Java 8, PostgreSQL, Python venv
bash setup/install_bigdata_stack.sh          # Hadoop, Hive, Pig, MongoDB (about 1.3 GB, checksums verified)
sudo bash setup/setup_postgres.sh            # database 'logetl' and the schema

# every session
bash setup/start_services.sh all             # HDFS, YARN, MongoDB
source setup/env.sh
./logetl.sh status                           # all four engines READY
```

```bash
./logetl.sh menu                                  # pick an engine and a batch size, run, see the report
./logetl.sh run -p hive -b 1000000 --report       # the same from the command line
./logetl.sh runs                                  # every run stored in PostgreSQL
./logetl.sh report --latest --pipeline hive       # text and HTML report of a stored run
bash ui/run_ui.sh                                 # web UI on http://localhost:8501
```

A new database has no runs, so the Results and Compare pages are empty until you run something. To look at our 48
timed runs on your machine, load them once (the script stops if your database already has runs; `--replace` backs those up first):

```bash
bash setup/load_stored_runs.sh
```

The web UI has six pages: Overview, Run, Results, Engines, Compare and System. On Windows, `START_UI.cmd` starts
it from the desktop and prefers Ubuntu 22.04 when several supported WSL distributions are installed. More in
[`setup/README.md`](setup/README.md) and [`ui/README.md`](ui/README.md).

### Checks

| scope | command |
|---|---|
| no services needed | `python -m unittest tests.test_batcher_and_oracle tests.test_spec_consistency tests.test_config tests.test_hdfs_lines` |
| web UI (PostgreSQL up) | `python -m unittest tests.test_ui_smoke tests.test_ui_full_smoke` |
| all four engines | `./logetl.sh selftest` |
| full data | `./logetl.sh verify --oracle` |

### Troubleshooting

| symptom | fix |
|---|---|
| `NOT READY` in `status` | `bash setup/start_services.sh all` (services stop when WSL shuts down) |
| MongoDB crashes on a native Linux with kernel 6.19 to 7.0.13 | a known MongoDB problem with those kernels; use WSL2 or Ubuntu 22.04 |
| PostgreSQL down | `sudo service postgresql start` |
| database `logetl` or user `logetl` does not exist | `sudo bash setup/setup_postgres.sh` |
| `install_bigdata_stack.sh` is slow or stops while downloading | run the script again: it keeps finished downloads and continues the rest |
| `START_UI.cmd` says there is no such distribution | `set LOGETL_DISTRO=<name shown by wsl -l>` first, or start the UI from the Ubuntu terminal |
| HDFS in safe mode | `hdfs dfsadmin -safemode leave` |
| out of memory | set `memory=10GB` under `[wsl2]` in `.wslconfig`, close the browser during long runs |

## Repository layout

```
data/raw/            the two official NASA log files (.gz, unchanged) and their checksums
config/              logetl.toml: input files, default batch size, connections
logetl/              the tool: controller, batcher, engine adapters, loader, reporting, CLI
  spec.py            the shared grammar and query definitions
  engines/           base.py (the adapter interface), pig.py, mapreduce.py, hive.py, mongodb.py
pipelines/           the engine code: pig/, mapreduce/ (Java), hive/, mongodb/
sql/                 PostgreSQL schema, reporting views and queries
ui/                  Streamlit web UI
setup/               install, configure, start and stop the stack
tests/               unit tests, grammar consistency test, edge-case fixture, test oracle
scripts/             dataset profile, experiment runner, charts, results summary
results/             RESULTS.md, measured runs, charts, sample outputs
docs/
  report/            final report (PDF and LaTeX source)
  presentation/      slide deck, speaker script, hand-drawn diagrams
  diagrams/          detailed diagrams (Mermaid, PNG, SVG)
  ARCHITECTURE.md    each engine in depth
README_SUBMISSION.md guide for readers opening the submission ZIP
SUBMISSION.md        requirements checklist and reproduction commands
```

## Software

| component | version |
|---|---|
| Ubuntu (WSL2) | 22.04.5 LTS |
| Java | OpenJDK 1.8.0 |
| Hadoop (HDFS + YARN, single node) | 3.3.6 |
| Hive (MapReduce engine, Derby metastore) | 3.1.3 |
| Pig (MapReduce mode) | 0.17.0 |
| MongoDB | 8.0.16 |
| PostgreSQL | 14 |
| Python (psycopg 3, pymongo, pandas, Streamlit) | 3.10 |

<sub>Dataset: NASA Kennedy Space Center WWW server logs, July and August 1995, from the
[Internet Traffic Archive](https://ita.ee.lbl.gov/html/contrib/NASA-HTTP.html). The two files in `data/raw/` are
byte for byte as published (SHA-256 in [`data/raw/README.md`](data/raw/README.md)).</sub>
