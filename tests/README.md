# tests/: unit tests, edge cases and the test oracle

| file | what it checks | needs |
|---|---|---|
| `test_batcher_and_oracle.py` | record framing, batching rules (IDs from 1, partial last batch, average), the canonical grammar | nothing |
| `test_spec_consistency.py` | the regexes embedded in the Pig, HiveQL, Java and MongoDB code are **exactly** those in `logetl/spec.py` | nothing |
| `test_config.py` | configuration loading on Python 3.10 and later | nothing |
| `test_hdfs_lines.py` | reading Hadoop job output from HDFS (WebHDFS stubbed) | nothing |
| `test_ui_smoke.py` | the Phase 1 web UI (`ui/app.py`) pages render (Streamlit AppTest) | PostgreSQL |
| `test_ui_full_smoke.py` | the web UI (`ui/app_full.py`): every page renders, all four pipelines are offered, and a stored run's progress events replay through the live Run screen | PostgreSQL |
| `reference_oracle.py` | **independent plain-Python implementation of the ETL and queries**, used only by tests and `./logetl.sh verify --oracle`; no pipeline imports it | – |
| `fixtures/edge_cases.log` | 39 real edge-case lines from the dataset (missing bytes, HTTP/0.9, inner quotes, truncated and empty lines) | – |
| `make_fixture.py` | rebuilds the fixture from the official files | dataset |

```bash
python -m unittest tests.test_batcher_and_oracle tests.test_spec_consistency tests.test_config tests.test_hdfs_lines
./logetl.sh selftest              # the 39-line fixture through all four pipelines, compared with the oracle
./logetl.sh verify --oracle       # full-data results of every pipeline vs. each other and the oracle
```
