import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from daily_legislative_export import build_statement
from daily_legislative_export import TABLES
from publish_daily_legislative import statements


class UpsertTests(unittest.TestCase):
    def test_senate_and_house_docket_events_are_distinct(self):
        db = sqlite3.connect(":memory:")
        db.execute("CREATE TABLE d1_docket (sessionyear INTEGER, legislationid INTEGER, statusorder INTEGER, legislativebody TEXT, description TEXT, PRIMARY KEY(sessionyear, legislationid, statusorder, legislativebody))")
        keys = TABLES["d1_docket"]["keys"]
        columns = keys + ["description"]
        for chamber in ("H", "S"):
            db.execute(build_statement("d1_docket", columns, keys, (2025, 140, 27446000, chamber, chamber)))
        self.assertEqual(db.execute("SELECT COUNT(*) FROM d1_docket").fetchone()[0], 2)

    def test_null_lsr_does_not_prevent_sponsor_identity(self):
        db = sqlite3.connect(":memory:")
        db.execute("CREATE TABLE d1_sponsors (sessionyear INTEGER, legislationid INTEGER, personid INTEGER, lsr INTEGER, PRIMARY KEY(sessionyear, legislationid, personid))")
        keys = TABLES["d1_sponsors"]["keys"]
        db.execute(build_statement("d1_sponsors", keys + ["lsr"], keys, (2026, 2487, 579, None)))
        self.assertEqual(db.execute("SELECT lsr FROM d1_sponsors").fetchone(), (None,))

    def test_multiline_values_remain_one_statement(self):
        sql = build_statement("d1_bills", ["sessionyear", "legislationid", "description"], ["sessionyear", "legislationid"], (2025, 1, "first;\nsecond"))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "batch.sql"
            path.write_text(sql + sql)
            self.assertEqual(len(list(statements(path))), 2)

    def test_updates_source_fields_preserving_editorial_fields(self):
        db = sqlite3.connect(":memory:")
        db.execute("CREATE TABLE d1_legislators (personid INTEGER PRIMARY KEY, firstname TEXT, active INTEGER, slug TEXT, is_free_stater INTEGER)")
        db.execute("INSERT INTO d1_legislators VALUES (1, 'Old', 1, 'keep', 1)")
        db.execute(build_statement("d1_legislators", ["personid", "firstname", "active"], ["personid"], (1, "O'Neil", False)))
        self.assertEqual(db.execute("SELECT firstname, active, slug, is_free_stater FROM d1_legislators").fetchone(), ("O'Neil", 0, "keep", 1))

    def test_bill_counts_and_other_sessions_are_preserved(self):
        db = sqlite3.connect(":memory:")
        db.execute("CREATE TABLE d1_bills (sessionyear INTEGER, legislationid INTEGER, description TEXT, testimony_count INTEGER, PRIMARY KEY(sessionyear, legislationid))")
        db.executemany("INSERT INTO d1_bills VALUES (?, ?, ?, ?)", [(2025, 1, "old", 12), (2026, 1, "other", 4)])
        db.execute(build_statement("d1_bills", ["sessionyear", "legislationid", "description"], ["sessionyear", "legislationid"], (2025, 1, "new")))
        self.assertEqual(db.execute("SELECT description, testimony_count FROM d1_bills ORDER BY sessionyear").fetchall(), [("new", 12), ("other", 4)])


if __name__ == "__main__":
    unittest.main()
