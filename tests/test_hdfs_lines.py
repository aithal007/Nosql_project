"""Reading Hadoop job output from HDFS, with WebHDFS stubbed out (no network)."""
import unittest
from types import SimpleNamespace

from logetl.engines.hadoop_common import HadoopEngine
from logetl.hdfs import WebHDFS


class ReadLines(unittest.TestCase):
    def setUp(self):
        self.hdfs = WebHDFS("http://127.0.0.1:9870", "nobody")
        self.hdfs.exists = lambda path: True
        self.hdfs.iter_part_files = lambda d: iter([d + "/part-00000"])
        self.hdfs.read = lambda path: b"a\n\nb\n"
        self.engine = SimpleNamespace(hdfs=self.hdfs)

    def test_malformed_sample_keeps_empty_raw_lines(self):
        self.assertEqual(HadoopEngine.read_malformed(self.engine, "/d", 10), ["a", "", "b"])

    def test_query_output_drops_empty_lines(self):
        self.assertEqual(HadoopEngine.read_output(self.engine, "/d"), ["a", "b"])


if __name__ == "__main__":
    unittest.main()
