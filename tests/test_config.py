"""Config loading. Runs on every supported Python, including 3.10 (no tomllib)."""
import unittest

from logetl.config import load_config


class LoadConfig(unittest.TestCase):
    def test_default_config(self):
        cfg = load_config()
        self.assertEqual([p.name for p in cfg.input_files],
                         ["NASA_access_log_Jul95.gz", "NASA_access_log_Aug95.gz"])
        self.assertEqual(cfg.default_batch_size, 500_000)


if __name__ == "__main__":
    unittest.main()
