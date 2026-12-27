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

    def test_catalog_column_positions_with_optional_fields_missing(self):
        with closing(sqlite3.connect(Path(app.DATA_PATH) / "demo.db")) as db:
            for column in ("id", "title", "subjectshort", "value", "unit", "mintmark", "catalognum1",
                           "catalognum2", "image", "weight", "diameter", "material", "sort_id",
                           "payplace", "storage", "paydate", "reverseimg"):
                db.execute(f"ALTER TABLE coins ADD COLUMN {column}")
            db.executescript("UPDATE coins SET payplace='A', storage='Box', paydate='2020-05-01', reverseimg=7")
        route = next(r for r in app.app.routes if getattr(r, "path", "") == "/api/coins")
        with patch.dict("os.environ", EDIT_DB="demo"):
            row = route.endpoint("demo.db")[0]
        self.assertEqual(row[19:], ["A", None, "Box", None, None, "2020-05-01", None, None, None, 7])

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
