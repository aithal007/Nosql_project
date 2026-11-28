"""The four pipelines must embed EXACTLY the canonical regular expressions of
logetl/spec.py.  This test extracts the regex literals from the Pig, Hive, Java
and MongoDB sources, undoes each language's string escaping, and compares.

Run:  python -m unittest discover -s tests -v
"""
import json
import re
import unittest
from pathlib import Path

from logetl import spec

ROOT = Path(__file__).resolve().parent.parent
PIPES = ROOT / "pipelines"
CANON = {spec.LINE_REGEX, spec.REQUEST_REGEX}


def sql_like_literals(text: str) -> list[str]:
    """Single-quoted literals of Pig Latin / HiveQL that look like our regexes."""
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)                         # block comments
    text = "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith("--"))
    out = []
    for m in re.finditer(r"'((?:[^'\\]|\\.)*)'", text):
        lit = m.group(1)
        if lit.startswith("(?s)^"):
            out.append(re.sub(r"\\(.)", r"\1", lit))      # \\ -> \  (Pig/Hive unescape)
    return out


class SpecConsistency(unittest.TestCase):
    def test_pig(self):
        lits = sql_like_literals((PIPES / "pig" / "etl_batch.pig").read_text(encoding="utf-8"))
        self.assertEqual(set(lits), CANON)

    def test_hive(self):
        lits = sql_like_literals((PIPES / "hive" / "etl_batch.hql").read_text(encoding="utf-8"))
        self.assertEqual(set(lits), CANON)
        self.assertEqual(len(lits), 13)          # 1 RLIKE + 9 line groups + 3 request groups

    def test_java(self):
        src = (PIPES / "mapreduce" / "src" / "main" / "java" / "edu" / "das839" / "logetl" / "mr"
               / "LogRecordParser.java").read_text(encoding="utf-8")
        found = {}
        for name in ("LINE_REGEX", "REQUEST_REGEX"):
            m = re.search(name + r'\s*=\s*"((?:[^"\\]|\\.)*)"', src)
            self.assertIsNotNone(m, name)
            found[name] = re.sub(r"\\(.)", r"\1", m.group(1))   # Java unescape (\\ and \")
        self.assertEqual(found["LINE_REGEX"], spec.LINE_REGEX)
        self.assertEqual(found["REQUEST_REGEX"], spec.REQUEST_REGEX)

    def test_mongodb(self):
        doc = json.loads((PIPES / "mongodb" / "etl_parse_batch.json").read_text(encoding="utf-8"))
        regexes = set()

        def walk(n):
            if isinstance(n, dict):
                for k, v in n.items():
                    if k == "regex":
                        regexes.add(v)
                    walk(v)
            elif isinstance(n, list):
                for v in n:
                    walk(v)
        walk(doc["pipeline"])
        self.assertEqual(regexes, CANON)


if __name__ == "__main__":
    unittest.main()
