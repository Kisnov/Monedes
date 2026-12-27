import asyncio
import os
import sqlite3
import tempfile
import unittest
from contextlib import chdir, closing
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException, Request

import library


class LibraryTest(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(chdir(folder))
        self.enterContext(patch.object(library, "uploads", {}))
        self.main = Path("data/collection.db").absolute()
        self.main.parent.mkdir()
        self.main.write_bytes(b"untouched")
        self.enterContext(patch.dict(os.environ, EDIT_DB=str(self.main)))
        self.source = Path("sample.db")
        with closing(sqlite3.connect(self.source)) as db:
            for table, names in library.REQUIRED.items():
                fields = ["id INTEGER PRIMARY KEY" if key == "id" else key for key in names.split()]
                db.execute(f"CREATE TABLE {table} ({','.join(fields)})")
            db.executescript("""
                INSERT INTO settings VALUES ('Version', '10'), ('Type','OpenNumismat'),
                                            ('Password','d41d8cd98f00b204e9800998ecf8427e');
                INSERT INTO coins(id,title) VALUES (12,'Prueba');
            """)

    def send(self, token, offset, data):
        async def receive():
            return {"type": "http.request", "body": data}
        request = Request({"type": "http", "headers": [(b"content-type", b"application/octet-stream")]}, receive)
        return asyncio.run(library.chunk(request, token, offset))

    def test_import(self):
        data = self.source.read_bytes()
        name = "Àsia 2026.db"
        body = library.Start(name=name, size=len(data))
        token = library.start(body)["upload"]
        self.assertEqual(self.send(token, 0, data[:512]), {"received": 512})
        self.assertFalse(Path("data", name).exists())
        with self.assertRaises(HTTPException):
            self.send(token, 0, data)
        with self.assertRaises(HTTPException):
            library.finish(library.Finish(upload=token))
        self.send(token, 512, data[512:])
        self.assertEqual(library.finish(library.Finish(upload=token)), {"name": name, "count": 1})
        self.assertEqual(library.managed_path(name).read_bytes(), data)
        self.assertEqual(self.main.read_bytes(), b"untouched")
        with self.assertRaises(HTTPException):
            library.start(body)

    def test_invalid_files_are_not_published(self):
        for sql in ["", "UPDATE settings SET value='11' WHERE title='Version'", "UPDATE settings SET value='10' WHERE title='Version'; DROP TABLE photos",
                    "UPDATE settings SET value='10' WHERE title='Version'; INSERT INTO settings VALUES ('Password','protected')"]:
            if sql:
                with closing(sqlite3.connect(self.source)) as db:
                    db.executescript(sql)
                data = self.source.read_bytes()
            else:
                data = b"bad"
            token = library.start(library.Start(name="Test.db", size=len(data)))["upload"]
            self.send(token, 0, data)
            with self.assertRaises(HTTPException) as exc:
                library.finish(library.Finish(upload=token))
            self.assertEqual(exc.exception.status_code, 422)
            self.assertEqual(list(self.main.parent.iterdir()), [self.main])

    def test_invalid_names_and_symlinks(self):
        Path("data/link.db").symlink_to(self.main)
        for name in ("../sample.db", "folder/sample.db", "link.db", "COLLECTION.db"):
            with self.assertRaises(HTTPException):
                library.start(library.Start(name=name, size=1))
        with self.assertRaises(HTTPException):
            library.managed_path("link.db")

    def test_no_overwrite_on_race(self):
        data = self.source.read_bytes()
        token = library.start(library.Start(name="Test.db", size=len(data)))["upload"]
        self.send(token, 0, data)
        path = Path("data/Test.db")
        path.write_bytes(b"other")
        with self.assertRaises(HTTPException) as exc:
            library.finish(library.Finish(upload=token))
        self.assertEqual(exc.exception.status_code, 409)
        self.assertEqual(path.read_bytes(), b"other")
