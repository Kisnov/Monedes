import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import app


class CollectionTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.enterContext(patch.object(app, "DATA_PATH", str(root)))
        (root / "backup").mkdir()
        (root / "backup" / "old.db").touch()
        with closing(sqlite3.connect(root / "demo.db")) as db:
            db.executescript("""
                CREATE TABLE coins(status, country, year, series, type, period, mint);
                INSERT INTO coins VALUES ('owned', 'A', 2000, NULL, NULL, NULL, NULL),
                                         ('wish', 'B', 2001, NULL, NULL, NULL, NULL);
            """)

    def test_collection_list_excludes_backups(self):
        self.assertEqual(app.filelist(), ["demo.db"])

    def test_filter_by_country(self):
        filters = app.filters("demo.db", country="A")
        self.assertEqual(filters["year"], [2000])
        self.assertEqual(filters["country"], ["A", "B"])

    def test_collection_is_read_only(self):
        with closing(app.sqlite_connect("demo.db")) as db:
            with self.assertRaisesRegex(sqlite3.OperationalError, "readonly"):
                db.execute("INSERT INTO coins(status) VALUES ('owned')")
