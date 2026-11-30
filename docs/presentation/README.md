# Presentation and video kit

Everything needed to record the Phase 2 video: the deck, the full speaker script and the live demo.

| file | what it is |
|---|---|
| [`LogETL_Final_Deck.pptx`](LogETL_Final_Deck.pptx) | **the deck: 21 slides, 16:9, about 22 minutes**, with the spoken words and the demo clicks in the notes of every slide. The bottom-right corner of every slide is left empty for the webcam. |
| [`SPEAKER_SCRIPT.md`](SPEAKER_SCRIPT.md) | the same script as one document for rehearsal: recording checklist, slide by slide, and each person's slides and time |
| [`build_final_deck.py`](build_final_deck.py) | rebuilds the deck and the script: `python docs/presentation/build_final_deck.py` (needs `pip install python-pptx pillow`) |
| [`excalidraw/`](excalidraw) | the hand-drawn diagrams and charts (`.excalidraw` + PNG); redraw with `python docs/presentation/excalidraw/make_diagrams.py` (needs Node, `puppeteer-core` and Edge or Chrome) |
| [`preview/`](preview) | every slide as a PNG |
| [`logos/`](logos) | the engine logos used on the slides |
| [`../../results/RESULTS.md`](../../results/RESULTS.md) | **every number** of the project in one page, generated from the stored runs |
| [`../report/LogETL_Report.pdf`](../report/LogETL_Report.pdf) | the written report; same story in more depth |

**Rule for slides:** take numbers only from `results/RESULTS.md`. Never type a runtime from memory; the
examiners can check every number against the repository.

---

## 1. What the statement requires from the video

From the project statement, Phase 2 (the PDF is not in the repository):

- [ ] a **live demonstration** of the tool, not only slides or screenshots
- [ ] the interface for **pipeline selection**
- [ ] the **execution of at least one run**
- [ ] **generation of results** and their **storage in PostgreSQL**
- [ ] the **reporting output with runtime and batch statistics**
- [ ] **all members present**, **webcams on**, **names visible**, everyone speaking
- [ ] the work and the contribution of each member clearly visible

## 2. How the video runs

Each person records only their own parts, alone, and the clips are joined in slide order. The common part comes
first (task, architecture, data, batching, grammar, storage, correctness, a tour of the web UI). Then the four
engines in the order we built them, MongoDB and Hive (Phase 1), then MapReduce and Pig (Phase 2): each owner
explains their engine on one slide and then shows it running in the web UI. Sahasra closes with the experiments
and the conclusions. About 22 minutes in total.

| clip | slides | who | content |
|---|---|---|---|
| 1 | 1 to 3 | Parikshith | team, phases and plan; the task and the three queries; architecture |
| 2 | 4 to 6 | Lakshya | the data; batching; one grammar |
| 3 | 7 to 9 | Lohith | results in PostgreSQL; is it correct?; **web UI tour** (screen) |
| 4 | 10, 11 | Sahasra | MongoDB; **MongoDB demo** at batch size 100,000 (screen) |
| 5 | 12, 13 | Lohith | Hive; **Hive demo** at 1,000,000: report, Q1 to Q3, batches, psql (screen) |
| 6 | 14, 15 | Lakshya | MapReduce; **MapReduce demo** at 1,000,000: Java code, MapReduce against Hive (screen) |
| 7 | 16, 17 | Parikshith | Pig; **Pig demo** at 1,000,000: Q2, same answer from every engine (screen) |
| 8 | 18 to 21 | Sahasra | runtime against batch size; why small batches hurt Hadoop; comparison; conclusions and the repository link |

Each owner records their own demo on their own laptop, narrating, with webcam and name label on (the stack must be
installed there once: [`setup/README.md`](../../setup/README.md)). Slides are recorded in PowerPoint with the webcam. Each demo presses Run on camera, the
wait is cut in editing, and the finished run is shown. Every slide shows the speaker's name in its footer.

The exact words and clicks are in `SPEAKER_SCRIPT.md`. If a run fails, record that demo again with a fresh run:
the statement requires a real run on camera.

## 3. The story in one paragraph

The statement asks for one tool, not four scripts. We kept everything identical except the engine: one
batcher, one grammar embedded in all four languages, one schema, one loader, one oracle. That makes the
comparison fair, and it lets us prove correctness: every full-data run of every pipeline returns exactly the
rows of an independent oracle. With correctness settled, the experiment isolates the engine. The finding is
that batching has a price that depends on the engine. On Hadoop every batch starts new YARN jobs, so each
extra batch adds 19.5 to 38.6 s and runtime grows with the number of batches. MongoDB parses a batch inside a
server that is already running, so an extra batch adds only 0.9 s and its runtime stays flat. Pig and Hive need far less code than MapReduce, which
in return is the fastest Hadoop engine.

## 4. Demo checklist

Do one full dry run the day before, with the same pipeline and batch size.

**Before recording (10 minutes ahead), in Ubuntu (WSL), in the project folder:**

```bash
bash setup/start_services.sh        # HDFS, YARN, MongoDB; PostgreSQL runs as a service
source setup/env.sh
./logetl.sh status                  # all four pipelines READY
bash ui/run_ui.sh                   # or double-click START_UI.cmd in Windows
```

The Compare page and the "same answer from every engine" check need stored runs of all four engines. On a laptop
that never ran the experiments, load our stored runs once, **before** recording, then do the live run. The script stops if the database
already has runs; `--replace` backs those up to a file and replaces them:

```bash
bash setup/load_stored_runs.sh
```

Then open <http://localhost:8501/?page=System> and press **Check the four engines**: all four READY.
Close other heavy programs, plug in the charger, zoom the browser to 110–125 % so text is readable.

**Useful deep links** (paste into tab B):

| link | opens |
|---|---|
| `http://localhost:8501/?page=Overview` | the opening page |
| `http://localhost:8501/?page=Engines&engine=hive` | one engine (`pig`, `mapreduce`, `hive`, `mongodb`) |
| `http://localhost:8501/?page=Compare` | the comparison |
| `http://localhost:8501/?page=Results&run=<id>` | the report of one stored run |

**If a demo run fails:** restart the services with `bash setup/start_services.sh all` and record that demo again
with a fresh run at the same batch size.

**Command-line alternative** (also fine for the statement): the steps below show the same thing in a terminal.

**On camera:**

| step | do | say |
|---|---|---|
| 1 | `./logetl.sh status` | "All four engines are up; the tool checks each one before a run." |
| 2 | open <http://localhost:8501> (`bash ui/run_ui.sh`, or `START_UI.cmd` on Windows) | "This is the interface: the user picks exactly one pipeline and a batch size." |
| 3 | choose **mongodb**, batch size **500000**, start | "The batcher reads the two raw .gz files and cuts batches; you can see batch IDs 1, 2, 3 … complete." |
| 4 | wait for the run to finish | while waiting, explain that the engine does the parsing and that the timer runs from the first read to the final commit |
| 5 | show the report in the UI, or `./logetl.sh report --latest --pipeline mongodb` | point at: pipeline, query names, **runtime**, **batch IDs**, **batch size**, **average batch size**, Q1/Q2/Q3 rows |
| 6 | `psql "host=127.0.0.1 dbname=logetl user=logetl password=logetl" -c "SELECT run_id, pipeline, batch_size, num_batches, avg_batch_size, runtime_seconds FROM etl_run ORDER BY run_id DESC LIMIT 3;"` | "The results and the metadata are stored in PostgreSQL." |
| 7 | same with `SELECT rank, resource_path, request_count, distinct_host_count FROM q2_top_resources WHERE run_id = <id> ORDER BY rank LIMIT 5;` | "Every result row carries the pipeline, run id, batch id and execution time." |
| 8 | `./logetl.sh verify --batch-size 500000 --oracle` | "Switching the backend keeps the same outputs: the stored runs of all four pipelines are compared with each other and with the oracle." |

If something fails on camera, keep the terminal visible and run `./logetl.sh status`; restart the
services with `bash setup/start_services.sh`.

## 5. Recording checklist

- [ ] every member's webcam on, with their name shown (meeting display name or a caption)
- [ ] each member records their own clip (table in section 2); nobody presents alone
- [ ] slides at 16:9, readable on a laptop screen; terminal font at least 16 pt
- [ ] every demo is a real run: Run is pressed on camera and the finished run is shown (only the wait is cut)
- [ ] the report and PostgreSQL rows are visible on screen
- [ ] each person says their contribution on slide 1 (same text as the report, section 11)
- [ ] repository link on the last slide: <https://github.com/aithal007/Nosql_project>

## 6. Questions to be ready for

| question | short answer | where |
|---|---|---|
| Why does everyone batch? Why did you? | The statement requires batch processing, batch IDs and the average batch size. We also measured what it costs per engine: the fixed cost per batch is the main finding. | `RESULTS.md` §4, report §4 |
| Doesn't the Python batcher do part of the work? | It only cuts raw lines into groups of N without reading their content. Parsing, cleaning and all aggregation run inside the engine. | report §3, `logetl/batcher.py` |
| Why are results cumulative per batch? | Top 20 lists and distinct host counts cannot be added across batches; the result with batch_id b covers batches 1..b. | README, "Batching" |
| How do you know the four pipelines agree? | One grammar in all engines (tested), a 39-line edge-case selftest, and `verify --oracle` on every full-data run: all equal. | README, "Is it correct?" |
| Why is MongoDB flat? | A batch is one insert plus one aggregation inside a running server; on Hadoop each batch starts YARN jobs. | `RESULTS.md` §4 |
| Why is Hive the slowest? | Each step is a new Hive session that compiles and plans its query and starts YARN jobs. | report §9 |
| What is the one malformed line? | The last line of the July file is truncated (`alyssa.p`). It is counted and stored, not dropped. | `results/dataset_profile.json` |
| How is runtime measured? | From the first read of the input to the commit of the final results in PostgreSQL; setup and report rendering are excluded. | README, "One run" |
| Why `(?s)` and `\z` in the regex? | Java (Pig, Hive, MapReduce) and PCRE (MongoDB) treat `.` and `$` differently around line-break characters; with `(?s)` and `\z` both match every line the same way. | `logetl/spec.py` |
| Why are timestamps in `-0400` and not UTC? | We keep the server's local time as logged, so dates and hours match the log; every record has the same zone. | report §2 |
| Why is `error_rate` identical in every engine? | Every engine divides two counts as an IEEE-754 double, and `verify` compares the stored values exactly. | `q3_hourly_errors.*` |

### Per pipeline (the member who presents it)

| pipeline | question | short answer | where |
|---|---|---|---|
| MongoDB | How do you count distinct hosts? | Two `$group` stages: first by (path, host), then by path; the number of first-stage groups is the number of distinct hosts. No `$addToSet` array per path. | `ARCHITECTURE.md` §1.2 |
| MongoDB | Why a staging collection? | An aggregation normally reads a collection (`$documents` exists but would send every batch inline in the command), so the raw lines are inserted unchanged, parsed once with `$merge` into the run's parsed collection, then the staging collection is dropped. | §1.1 |
| Hive | Why a one-column raw table with `RegexSerDe '(?s)(.*)'`? | Hive's default text format splits on the byte `0x01`, which 7 real lines contain; one column keeps every line whole, as in the other engines. | §2.1 |
| Hive | Why is the regex written 13 times? | HiveQL has no "match once, return all groups" function, so `RLIKE` plus one `regexp_extract` per field each repeat it; the consistency test checks all 13. | §2.4 |
| Hive | What does Hive run on YARN? | `EXPLAIN`: one job per ETL batch, one for Q1, two for Q2 (aggregate, then sort and limit), one for Q3; 8 jobs at 4 batches. | §2.3, `results/phase1/hive_explain.txt` |
| MapReduce | Distinct hosts without running out of memory? | Secondary sort: key `group<TAB>host`, partitioned and grouped by the group only (`CompositeKey`), so a reducer sees the hosts in order and counts changes. | §3.2 |
| MapReduce | How is the top 20 found? | A second job: every mapper keeps a local top 20, one reducer merges them, ties broken by path ascending. | §3.2 |
| Pig | How are malformed lines separated? | `REGEX_EXTRACT_ALL` returns a NULL tuple when the line does not match; `SPLIT` sends those to the malformed output. | §4.1 |
| Pig | Why is Pig faster than Hive here? | Both compile to MapReduce jobs. Hive also opens a metastore session for every step and evaluates the regex 13 times per line; Pig matches it once. The measured cost per extra batch is lower for Pig. | §4.2, `results/RESULTS.md` §4 |
