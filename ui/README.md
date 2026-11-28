# ui/: web interface (Streamlit)

| file | what it is |
|---|---|
| **`app_full.py`** | **the web UI (default).** Six pages, one per part of the demo: **Overview** (task, dataset, architecture, the one grammar, the three queries, the four engines), **Run** (choose exactly one of the four pipelines and a batch size, run it live with batch-by-batch progress, see the rows it stored in PostgreSQL, then its report), **Results** (report of any stored run: runtime, batch statistics, Q1/Q2/Q3 with charts, findings and metadata), **Engines** (how one engine processes a batch, its real code and its measured numbers), **Compare** (runtime vs batch size, two engines head to head with the reasons, where the time goes, the check that all engines return identical rows), **System** (which services are up) |
| `app.py` | the smaller Phase 1 UI (MongoDB and Hive only, Run and Past results) |
| `run_ui.sh` | starts the UI on <http://localhost:8501>; `APP=ui/app.py bash ui/run_ui.sh` starts the Phase 1 one |
| `../.streamlit/config.toml` | the accent colour of the UI |

From Windows, double-click `START_UI.cmd` in the project root: it starts the services and the UI inside
WSL. Both UIs read and write the same PostgreSQL database as the command line.

Every number the UI shows is read from PostgreSQL (the stored runs) or from files the scripts in
`scripts/` generated; the code panels read the files in `pipelines/` directly. Deep links work, for example
`http://localhost:8501/?page=Engines&engine=hive` or `?page=Results&run=76`.

A run started on the Run page stops if that browser tab is closed or reloaded (the run is marked FAILED
and releases its lock). To show other pages during a long run, open them in a second tab.

Tests: `python -m unittest tests.test_ui_full_smoke tests.test_ui_smoke` (PostgreSQL up). The full-UI
test renders every page and replays the progress events of a stored run through the live Run screen.
