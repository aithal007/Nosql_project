# scripts/: experiments, charts and generated results

Every file under [`../results/`](../results) is written by one of these scripts. Nothing there is typed by
hand. Run them inside Ubuntu (WSL) after `source setup/env.sh`, except where "files only" is noted.

| script | what it does | needs |
|---|---|---|
| `profile_dataset.py` | profiles the raw logs (status codes, methods, protocols, edge cases) → `results/dataset_profile.json`; used to design the grammar | dataset |
| `run_experiments.sh` | the Phase 2 matrix: 4 pipelines × 4 batch sizes × 3 runs = 48 timed runs, label `phase2`; resumable (`MAX_SECONDS`), `WARMUP=1` for warm-up runs, stops on battery, drops the page cache before each run, logs memory and swap to `results/experiments/conditions.csv` | all services, hours |
| `plot_experiments.py` | summarises the `phase2` runs from PostgreSQL → `results/experiments/` (summary, runtime table, 4 charts) | PostgreSQL |
| `export_sample_outputs.py` | exports result tables, full reports, verify output and a database dump → `results/sample_outputs/` | PostgreSQL |
| `make_results_summary.py` | writes `results/RESULTS.md` (every number in one page) and `results/insights/*.png` | files only |
| `phase1_results.sh` | regenerates `results/phase1/` (the Phase 1 runs) | PostgreSQL |

Related generators elsewhere: `docs/report/make_report_numbers.py` (numbers in the report),
`docs/diagrams/export_diagrams.py` (diagram images), `docs/presentation/build_final_deck.py` (slides and speaker script).
