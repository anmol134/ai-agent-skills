"""Compatibility and real query-plan checks for the additive receipt index."""
from contextlib import closing
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from evidence import PASSAGE_RECEIPT_KEY, PASSAGE_RECEIPT_LOOKUP, passages
from store import Store

INDEX = "aroce_passage_receipt_v2"
QUERY = PASSAGE_RECEIPT_LOOKUP


class PassageReceiptIndex(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        self.root = d / "project"
        self.root.mkdir()
        self.source = self.root / "guide.txt"
        self.source.write_text("amber archive", encoding="utf-8")
        self.s = Store(str(self.root), d / "state")
        self.addCleanup(self.s.db.close)

    def has_index(self):
        return self.s.db.execute("SELECT 1 FROM sqlite_master WHERE type='index' AND name=?", (INDEX,)).fetchone() is not None

    def search(self, **options):
        return passages(self.s, ["guide.txt"], "amber", 100, **options)

    def test_empty_scopes_do_not_migrate(self):
        for options in ({}, {"auto": True}, {"fallback": True}):
            self.assertEqual(passages(self.s, ["guide.txt"], "missing", 100, **options)["passages"], [])
            self.assertFalse(self.has_index())
        self.source.unlink()
        self.assertEqual(self.search(auto=True)["missing"], ["guide.txt"])
        self.assertFalse(self.has_index())

    def test_populated_event_history_is_preserved_and_lookup_uses_index(self):
        db = self.s.db
        history = [("read", "existing read"), ("passage", json.dumps(["other", "a" * 64, 1, 8]))]
        with db:
            db.executemany("INSERT INTO events(kind,body) VALUES (?,?)", history + history)
        before = [tuple(row) for row in db.execute("SELECT * FROM events ORDER BY id")]
        self.assertFalse(self.has_index())
        first = self.search(auto=True)["passages"][0]
        self.assertEqual(first["text"], "amber archive")
        self.assertTrue(self.has_index())
        self.assertIn(INDEX, " ".join(str(row[3]) for row in db.execute("EXPLAIN QUERY PLAN " + QUERY, ("lookup",))))
        self.assertEqual([tuple(row) for row in db.execute("SELECT * FROM events ORDER BY id LIMIT 4")], before)
        self.assertTrue(self.search()["passages"][0]["duplicate"])
        self.assertEqual(self.search(full=True, fallback=True)["passages"][0], first)
        self.assertEqual(db.execute("SELECT count(*) FROM events").fetchone()[0], 6)
        self.assertEqual(db.execute("PRAGMA quick_check").fetchone()[0], "ok")

    def test_transactional_index_creation_on_failed_search(self):
        db = self.s.db
        def fail_write(operation, table, column, schema, trigger):
            import sqlite3
            if operation == sqlite3.SQLITE_INSERT and table == "events":
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK
        db.set_authorizer(fail_write)
        try:
            import sqlite3
            with self.assertRaises(sqlite3.DatabaseError):
                self.search(auto=True)
        finally:
            db.set_authorizer(None)
        self.assertFalse(self.has_index())
        self.assertEqual(db.execute("SELECT count(*) FROM events").fetchone()[0], 0)
        self.assertIn("text", self.search(auto=True)["passages"][0])
        self.assertTrue(self.has_index())


    def test_index_key_collision_does_not_mark_new_receipt_duplicate(self):
        db = self.s.db
        import hashlib
        sha = hashlib.sha256(self.source.read_bytes()).hexdigest()
        near = sha[:26] + ("b" if sha[26] != "b" else "c") + sha[27:]
        body = lambda h: json.dumps(["guide.txt", h, 1, len(self.source.read_bytes())])
        self.assertNotEqual(body(near), body(sha))
        expr = PASSAGE_RECEIPT_KEY.replace("body", "?1")
        self.assertEqual(db.execute("SELECT " + expr, (body(near),)).fetchone()[0],
                         db.execute("SELECT " + expr, (body(sha),)).fetchone()[0])
        with db:
            db.execute("INSERT INTO events(kind,body) VALUES('passage',?)", (body(near),))
        self.assertEqual(self.search()["passages"][0]["text"], "amber archive")
        self.assertTrue(self.search()["passages"][0]["duplicate"])

    def test_private_index_migration_atomic_and_backward_writable(self):
        db = self.s.db
        with db:
            db.execute("CREATE INDEX aroce_passage_receipt_v1 ON events(body) WHERE kind='passage'")
        def deny_receipt(op, table, *_):
            import sqlite3
            return sqlite3.SQLITE_DENY if op == sqlite3.SQLITE_INSERT and table == "events" else sqlite3.SQLITE_OK
        import sqlite3
        db.set_authorizer(deny_receipt)
        try:
            with self.assertRaises(sqlite3.DatabaseError):
                self.search()
        finally:
            db.set_authorizer(None)
        def old_exists():
            return db.execute("SELECT 1 FROM sqlite_master WHERE name='aroce_passage_receipt_v1'").fetchone()
        self.assertTrue(old_exists())
        self.assertFalse(self.has_index())
        self.assertIn("text", self.search()["passages"][0])
        self.assertFalse(old_exists())
        self.assertTrue(self.has_index())
        other = json.dumps(['legacy / नमूना "quoted".txt', "f" * 64, 1, 77])
        # sqlite3's connection context manages the transaction, not the handle.
        # Windows cannot remove the temp database while this handle stays open.
        with closing(sqlite3.connect(db.execute("PRAGMA database_list").fetchone()[2])) as legacy, legacy:
            legacy.execute("INSERT INTO events(kind,body) VALUES('passage',?)", (other,))
            self.assertEqual(legacy.execute("SELECT count(*) FROM events WHERE body=?", (other,)).fetchone()[0], 1)
        self.assertTrue(db.execute(QUERY, (other,)).fetchone())
        self.assertEqual(db.execute("PRAGMA quick_check").fetchone()[0], "ok")
