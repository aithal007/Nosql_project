"""Headless smoke test of the full web UI (ui/app_full.py, Streamlit AppTest): every page renders
without exceptions against the live PostgreSQL database.

Run (PostgreSQL up):  python -m unittest tests.test_ui_full_smoke -v
"""
import json
import unittest
from pathlib import Path
from unittest import mock

APP = str(Path(__file__).resolve().parent.parent / "ui" / "app_full.py")


class FullUISmoke(unittest.TestCase):
    def _page(self, page: str, **params):
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(APP, default_timeout=180)
        at.query_params["page"] = page
        for k, v in params.items():
            at.query_params[k] = str(v)
        at.run()
        self.assertFalse(at.exception, f"{page}: {[e.value for e in at.exception]}")
        return at

    def test_overview(self):
        at = self._page("Overview")
        self.assertEqual(len(at.metric), 5)

    def test_run_page_offers_all_four(self):
        at = self._page("Run")
        radio = next(r for r in at.radio if r.label.startswith("1 · Choose exactly one"))
        self.assertEqual(list(radio.options), ["Pig", "MapReduce", "Hive", "MongoDB"])
        self.assertTrue(at.button[0].label.startswith("Run "))

    def test_results(self):
        at = self._page("Results")
        if not at.info:
            self.assertEqual(len(at.tabs), 5)          # Q1, Q2, Q3, Batches, Run metadata

    def test_engines(self):
        for engine in ("pig", "mapreduce", "hive", "mongodb"):
            with self.subTest(engine=engine):
                at = self._page("Engines", engine=engine)
                self.assertEqual(len(at.code), 2)       # ETL and Q2 source

    def test_compare(self):
        at = self._page("Compare")
        self.assertFalse(at.error, [e.value for e in at.error])

    def test_live_run_screen(self):
        """Replay the progress events of a stored run through the Run page (no engine is started)."""
        import sys
        sys.path.insert(0, str(Path(APP).parent.parent))
        from logetl.config import load_config
        from logetl.db import Store
        s = Store(load_config().pg_dsn)
        try:
            rid = s.latest_run_id("mongodb")
            if rid is None:
                self.skipTest("no stored MongoDB run")
            run, batches = s.get_run(rid), s.get_batches(rid)
            execs = [e for e in s.get_query_execs(rid) if e["batch_id"] == run["num_batches"]]
        finally:
            s.close()
        ev = lambda **k: "@@PROGRESS " + json.dumps(k)
        lines = [ev(event="run_started", run_id=rid, pipeline="mongodb", batch_size=run["batch_size"]),
                 "t0: reading input files"]
        done = 0
        for b in batches:
            done += b["batch_size"]
            lines.append(ev(event="batch_done", batch_id=b["batch_id"], size=b["batch_size"], valid=b["valid_records"],
                            malformed=b["malformed_records"], seconds=float(b["duration_seconds"]), records_so_far=done))
        for e in execs:
            lines.append(ev(event="query_done", query_id=e["query_id"], watermark=e["batch_id"], rows=e["result_rows"],
                            seconds=float(e["duration_seconds"])))
        lines.append(ev(event="run_finished", run_id=rid, status="SUCCESS", runtime=float(run["runtime_seconds"]),
                        num_batches=run["num_batches"], total=run["total_records"], malformed=run["malformed_records"]))

        class FakeProc:
            def __init__(self, *a, **k):
                self.stdout, self.returncode = iter([x + chr(10) for x in lines]), 0
            def wait(self, timeout=None):
                return 0
            def poll(self):
                return 0

        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(APP, default_timeout=180)
        at.query_params["page"] = "Run"
        at.query_params["engine"] = "mongodb"
        at.run()
        sizes = next(w for w in at.get("button_group") if "Batch size" in w.label) if at.get("button_group") else None
        if sizes is not None:
            sizes.set_value(run["batch_size"])
            at.run()
        with mock.patch("subprocess.Popen", FakeProc):
            at.button[0].click().run()
        self.assertFalse(at.exception, [e.value for e in at.exception])
        self.assertTrue(any(f"Run {rid} finished" in x.value for x in at.success),
                        ([x.value for x in at.error], [c.value for c in at.code][-2:], [b.label for b in at.button]))
        self.assertEqual(len(at.tabs), 5)

    def test_system(self):
        self._page("System")


if __name__ == "__main__":
    unittest.main()
