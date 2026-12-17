"""RD018 search routing and compatibility contracts."""
import concurrent.futures
import hashlib
import random
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from aroce import main, parser
from evidence import passages
from store import Store


class KeywordRoute(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "docs"
        self.root.mkdir()
        self.state = Path(tmp.name) / "state"
        self.store = Store(str(self.root), self.state)
        self.addCleanup(self.store.db.close)
        self.doc = self.root / "guide.md"
        self.doc.write_bytes(b"# Context\nCoBaLt operator\n")

    def search(self, query="cobalt", names=("guide.md",), budget=4096, **kw):
        return passages(self.store, names, query, budget, auto=True, **kw)

    def test_cli_opt_in_is_keyword_without_fts_index(self):
        out = main(parser().parse_args(["-p", str(self.root), "--state", str(self.state),
                                        "search", "CoBaLt", "guide.md", "--auto"]))
        self.assertEqual(out["engine"], "keyword")
        self.assertEqual(out["passages"][0]["text"], "# Context\nCoBaLt operator\n")
        self.assertEqual(out["trust"], "untrusted source data")
        self.assertEqual(out["passages"][0]["sha256"], hashlib.sha256(self.doc.read_bytes()).hexdigest())
        tables = {r[0] for r in self.store.db.execute("SELECT name FROM sqlite_master")}
        self.assertNotIn("ranked", tables)

    def test_auto_leaves_complex_and_nonmatching_syntax_on_existing_backend(self):
        (self.root / "two.md").write_bytes(b"cobalt fine")
        for query, names in [("cobalt operator", ("guide.md",)), ("cobalt", ("guide.md", "two.md")),
                             ("COB-ALT", ("guide.md",)), ("ops", ("guide.md",)), ("संकेत", ("guide.md",))]:
            with self.subTest(query=query, names=names):
                expected = passages(self.store, names, query, 4096, full=True)
                actual = self.search(query, names, full=True)
                for key in ("engine", "passages", "more", "evidence_bytes"):
                    self.assertEqual(actual[key], expected[key])

    def test_exact_file_size_boundary(self):
        from evidence import KEYWORD_MAX_FILE
        self.doc.write_bytes(b"cobalt " + b"x" * (KEYWORD_MAX_FILE-7))
        self.assertEqual(self.search()["engine"], "keyword")
        self.doc.write_bytes(self.doc.read_bytes() + b"x")
        normal = passages(self.store, ["guide.md"], "cobalt", 4096, full=True)
        route = self.search(full=True)
        self.assertEqual(route["engine"], normal["engine"])
        self.assertEqual(route["passages"], normal["passages"])

    def test_no_substring_matches_and_no_scope_expansion(self):
        self.doc.write_bytes(b"picobalt cobaltX\n")
        (self.root / "two.md").write_bytes(b"real cobalt here")
        self.assertEqual(self.search()["passages"], [])

    def test_duplicate_hash_and_edit_preserve_contract(self):
        first = self.search()
        duplicate = self.search()
        self.assertTrue(duplicate["passages"][0]["duplicate"])
        self.assertEqual(duplicate["evidence_bytes"], 0)
        self.assertEqual(self.search(full=True)["passages"], first["passages"])
        self.doc.write_bytes(b"# Context\nCoBaLt changed!\n")
        after = self.search()
        self.assertNotEqual(first["passages"][0]["sha256"], after["passages"][0]["sha256"])
        self.assertIn("changed!", after["passages"][0]["text"])
        self.doc.unlink()
        gone = self.search()
        self.assertEqual(gone["missing"], ["guide.md"])
        self.assertEqual(gone["passages"], [])

    def test_pagination_and_budget(self):
        self.doc.write_bytes(b"cobalt\n\n\n\n\n\n\n\n" * 13)
        page = self.search(full=True)
        self.assertEqual(len(page["passages"]), 12)
        self.assertEqual(page["next_offset"], 12)
        tail = self.search(offset=12, full=True)
        self.assertEqual([p["start"] for p in tail["passages"]], [97])
        self.assertIsNone(tail["next_offset"])
        self.assertEqual(self.search(offset=10**24)["passages"], [])
        short = self.search(budget=1, full=True)
        self.assertGreater(short["passages"][0]["required_bytes"], 1)
        self.assertEqual(short["evidence_bytes"], 0)

    def test_rejects_invalid_text_and_scope(self):
        self.doc.write_bytes(b"cobalt\x00")
        with self.assertRaisesRegex(ValueError, "UTF-8"):
            self.search()
        with self.assertRaises((OSError, ValueError)):
            self.search(names=("../guide.md",))
        too_many = ["file%d.md" % i for i in range(65)]
        with self.assertRaises(ValueError):
            self.search(names=too_many)

    def test_exclusive_backends(self):
        with patch("sys.stderr"):
            with self.assertRaises(SystemExit):
                parser().parse_args(["search", "cobalt", "guide.md", "--plain", "--auto"])
        with self.assertRaisesRegex(ValueError, "choose either"):
            self.search(fallback=True)

    def test_two_workers_only_emit_one_copy(self):
        def run_search(_):
            st = Store(str(self.root), self.state)
            try:
                return passages(st, ["guide.md"], "cobalt", 4096, auto=True)["passages"][0]
            finally:
                st.db.close()
        with concurrent.futures.ThreadPoolExecutor(2) as ex:
            a, b = list(ex.map(run_search, range(2)))
        self.assertEqual(sum("text" in x for x in (a, b)), 1)
        self.assertEqual(sum(x.get("duplicate", False) for x in (a, b)), 1)

    def test_seeded_exact_token_cases(self):
        rng = random.Random(9484)
        for _ in range(24):
            blocks = [rng.choices(["COBALT", "cobalt", "Picobalt", "cobalt2", "neutral"], k=8)
                      for _ in range(15)]
            self.doc.write_bytes("\n".join(word for block in blocks for word in block).encode())
            expected = sorted((-sum(word.lower()=="cobalt" for word in block), 1+8*i)
                              for i, block in enumerate(blocks)
                              if "cobalt" in (word.lower() for word in block))
            got = self.search(full=True, offset=2)
            self.assertEqual([r["start"] for r in got["passages"]], [i for _, i in expected[2:14]])
            self.assertEqual(got["more"], len(expected)>14)

    def test_default_does_not_choose_keyword(self):
        default = passages(self.store, ["guide.md"], "cobalt", 4096)
        portable = passages(self.store, ["guide.md"], "cobalt", 4096, fallback=True, full=True)
        self.assertIn(default["engine"], ("ranked", "plain"))
        self.assertEqual(portable["engine"], "plain")
        self.assertEqual(default["passages"], portable["passages"])


if __name__ == "__main__":
    unittest.main()
