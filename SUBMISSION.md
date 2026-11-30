# Phase 2 submission

| # | Required by the project statement | Where it is |
|---|---|---|
| 1 | Source code and scripts for all implemented pipelines | `pipelines/pig`, `pipelines/mapreduce` (Java), `pipelines/hive`, `pipelines/mongodb`; the tool in `logetl/`, the web UI in `ui/` |
| 2 | Git repository link | <https://github.com/aithal007/Nosql_project> |
| 3 | Compact report in PDF form | `docs/report/LogETL_Report.pdf` |
| 4 | Video presentation | handed in separately; slides, speaker script and demo script in `docs/presentation/` |
| 5 | Relational schema and load scripts | schema: `sql/schema.sql`; database set-up: `setup/setup_postgres.sh`; loader: `logetl/db.py` and `logetl/results.py` |
| 6 | Sample outputs | `results/sample_outputs/`, runtimes and charts in `results/experiments/` (guide: `results/README.md`) |

## Build the zip

```bash
git archive --format=zip --prefix=LogETL/ -o LogETL_Submission.zip HEAD
```

```
LogETL/
  README.md                        start here: the problem, the design, the results, how to run it
  SUBMISSION.md                    this page: where each required item is
  docs/report/LogETL_Report.pdf    the compact report (LaTeX source next to it)
  docs/presentation/               slides, speaker script, demo steps, diagrams
  docs/ARCHITECTURE.md             each engine in depth; docs/diagrams/ has the diagrams
  pipelines/pig/                   Pig scripts
  pipelines/mapreduce/             Java MapReduce jobs
  pipelines/hive/                  HiveQL scripts
  pipelines/mongodb/               MongoDB aggregation pipelines
  logetl/  logetl.sh  ui/          the tool: controller, batcher, adapters, loader, report, CLI, web UI
  sql/                             PostgreSQL schema and reporting queries
  setup/  config/  START_UI.cmd    install, start and configure
  data/raw/                        the two official NASA .gz files, unchanged
  tests/  scripts/                 tests and test oracle; experiment and result scripts
  results/                         RESULTS.md, measured runs, charts, sample outputs, database dump
```

It holds every committed file and nothing else, including the two official dataset files in `data/raw/`
(about 37 MB). For a smaller zip without them, add `':!data/raw/*.gz'` at the end of the command; then
`setup/download_dataset.sh` downloads and checks them.

## Reproduce everything

Inside Ubuntu (WSL), in the project folder. The experiment files in `results/` are our measurements; to measure
again on another machine, first delete `results/experiments/conditions.csv`, so that it holds only the new runs.

```bash
sudo bash setup/install_system_packages.sh
bash setup/install_bigdata_stack.sh
sudo bash setup/setup_postgres.sh
bash setup/download_dataset.sh                 # only if data/raw/*.gz is missing
bash setup/start_services.sh && source setup/env.sh

python -m unittest discover -s tests -t .      # unit and UI tests
./logetl.sh selftest                           # 39 edge-case lines, four pipelines vs. the oracle
WARMUP=1 bash scripts/run_experiments.sh       # 48 timed full-data runs, several hours, resumable
./logetl.sh verify --label phase2 --oracle     # full-data equivalence at every batch size
python scripts/plot_experiments.py             # results/experiments/
python scripts/export_sample_outputs.py        # results/sample_outputs/
python scripts/make_results_summary.py         # results/RESULTS.md + results/insights/
python docs/report/make_report_numbers.py      # numbers used in the report
python docs/diagrams/export_diagrams.py        # diagram images from docs/diagrams/*.mmd (needs Node.js + Chrome)
python docs/presentation/build_final_deck.py   # slide deck and speaker script (needs python-pptx, pillow)
```

Then build the report in `docs/report/` with `pdflatex -jobname=LogETL_Report report.tex` (twice); see
`docs/report/README.md`.
