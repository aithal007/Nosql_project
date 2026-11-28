"""Headless smoke test of the Phase 1 web UI (Streamlit AppTest): both pages render
without exceptions against the live PostgreSQL database.

Run (services up):  python -m unittest tests.test_ui_smoke -v
"""
import unittest
from pathlib import Path

APP = str(Path(__file__).resolve().parent.parent / "ui" / "app.py")


class UISmoke(unittest.TestCase):
    def _page(self, page: str, **params):
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(APP, default_timeout=120)
        at.query_params["page"] = page
        for k, v in params.items():
            at.query_params[k] = str(v)
        at.run()
        self.assertFalse(at.exception, f"{page}: {[e.value for e in at.exception]}")
        return at

    def test_run_page(self):
        at = self._page("Run")
        radio = next(r for r in at.radio if r.label.startswith("1. Choose the pipeline"))
        self.assertEqual(list(radio.options), ["MongoDB", "Apache Hive"])   # exactly-one selector
        self.assertEqual(at.button[0].label, "Run ETL")

    def test_results_page(self):
        at = self._page("Past results")
        self.assertTrue(any(h.value.startswith("Run ") for h in at.subheader) or at.info,
                        "results or info expected")
        if at.subheader:
            self.assertEqual(len(at.metric), 4)       # runtime, batch size, batches, average batch size
            self.assertEqual(len(at.tabs), 3)         # Q1, Q2, Q3


if __name__ == "__main__":
    unittest.main()
