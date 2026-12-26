import base64
import os
import sqlite3
import tempfile
import unittest
from contextlib import chdir, closing
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException
from PIL import Image
from pydantic import ValidationError

import editor


def photo():
    buf = BytesIO()
    Image.new("RGB", (128, 64), "red").save(buf, "JPEG")
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


class EditorTest(unittest.TestCase):
    def setUp(self):
        root = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(chdir(root))
        self.path = Path(root) / "data" / "collection.db"
        self.path.parent.mkdir()
        self.backups = Path(root) / "backups"
        self.backups.mkdir()
        self.enterContext(patch.dict(os.environ, EDIT_DB=str(self.path), BACKUP_DIR=str(self.backups)))
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript("""
                CREATE TABLE settings(title TEXT, value TEXT);
                INSERT INTO settings VALUES ('Version', '10');
                CREATE TABLE coins(
                  id INTEGER PRIMARY KEY, title TEXT, status TEXT, country TEXT, year INTEGER,
                  value NUMERIC, unit TEXT, period TEXT, mint TEXT, mintmark TEXT, series TEXT,
                  type TEXT, subjectshort TEXT, material TEXT, grade TEXT, catalognum1 TEXT,
                  catalognum2 TEXT, quantity INTEGER, storage TEXT, note TEXT, weight NUMERIC,
                  diameter NUMERIC, payprice NUMERIC, paydate TEXT, totalpayprice NUMERIC,
                  createdat TEXT, updatedat TEXT, sort_id INTEGER, image INTEGER, obverseimg INTEGER,
                  reverseimg INTEGER, extra TEXT
                );
                CREATE TABLE images(id INTEGER PRIMARY KEY, image BLOB);
                CREATE TABLE photos(id INTEGER PRIMARY KEY, image BLOB);
                INSERT INTO coins(id,title,sort_id,value,extra) VALUES(3,'Demo',10,'1/2','keep');
            """)

    def test_create_and_restore(self):
        created = editor.create_coin(editor.Changes(title="New", country="A", year=2020))
        self.assertEqual((created["id"], created["quantity"], created["status"]), (4, 1, "owned"))
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT sort_id FROM coins WHERE id=4").fetchone(), (11,))
        with closing(sqlite3.connect(next(self.backups.glob("*.db")))) as saved:
            with closing(sqlite3.connect("restored.db")) as restored:
                saved.backup(restored)
                self.assertEqual(restored.execute("PRAGMA integrity_check").fetchone(), ("ok",))
                self.assertEqual(restored.execute("SELECT title FROM coins").fetchall(), [("Demo",)])

    def test_update_preserves_unedited_fields_and_detects_conflict(self):
        token = editor.get_coin(3)["revision"]
        body = editor.Update(revision=token, title="Changed", paydate="2020-06-10")
        edited = editor.update_coin(3, body)
        self.assertEqual((edited["value"], edited["paydate"]), ("1/2", "2020-06-10"))
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT extra FROM coins").fetchone(), ("keep",))
        with self.assertRaises(HTTPException) as exc:
            editor.update_coin(3, body)
        self.assertEqual(exc.exception.status_code, 409)
        self.assertEqual(len(list(self.backups.glob("*.db"))), 1)

    def test_photo_replacement_keeps_originals(self):
        item = editor.create_coin(editor.Changes(title="Test", obverse_photo=photo()))
        editor.update_coin(item["id"], editor.Update(revision=item["revision"], obverse_photo=photo()))
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM photos").fetchone(), (2,))
            preview = db.execute("SELECT image FROM images ORDER BY id DESC").fetchone()[0]
            self.assertEqual(Image.open(BytesIO(preview)).size, (256, 128))

    def test_invalid_inputs(self):
        for fields in ({"title": " "}, {"image": 42}, {"quantity": -1}, {"paydate": "invalid"}):
            with self.assertRaises(ValidationError):
                editor.Changes(**fields)
        with self.assertRaises(HTTPException):
            editor.create_coin(editor.Changes(title="Bad", obverse_photo="not a photo"))
        self.assertFalse(list(self.backups.iterdir()))

    def test_missing_backup_directory_aborts_write(self):
        with patch.dict(os.environ, BACKUP_DIR="not-mounted"):
            with self.assertRaises(HTTPException) as exc:
                editor.create_coin(editor.Changes(title="New"))
        self.assertEqual(exc.exception.status_code, 503)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM coins").fetchone(), (1,))

    def test_retention_ignores_other_backups(self):
        other = self.backups / "other.db"
        other.touch()
        for i in range(7):
            editor.create_coin(editor.Changes(title=f"Test {i}"))
        self.assertTrue(other.exists())
        self.assertEqual(len(list(self.backups.glob("monedes-*.db"))), 5)

    def test_failed_writes_do_not_rotate_or_accumulate_backups(self):
        for i in range(5):
            editor.create_coin(editor.Changes(title=f"Saved {i}"))
        originals = set(self.backups.iterdir())
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("""
                CREATE TRIGGER reject_insert BEFORE INSERT ON coins
                BEGIN SELECT RAISE(ABORT, 'cannot insert'); END
            """)
        for _ in range(6):
            with self.assertRaises(HTTPException):
                editor.create_coin(editor.Changes(title="Rejected"))
        self.assertEqual(set(self.backups.iterdir()), originals)

    def test_commit_failure_discards_only_pending_snapshot(self):
        editor.create_coin(editor.Changes(title="First"))
        originals = set(self.backups.iterdir())

        class FailedCommit(sqlite3.Connection):
            def __exit__(self, *args):
                if self.in_transaction:
                    self.rollback()
                    raise sqlite3.OperationalError("commit failed")
                return super().__exit__(*args)

        connect = sqlite3.connect
        with patch.object(sqlite3, "connect", side_effect=lambda *a, **kw: connect(*a, **kw, factory=FailedCommit)):
            with self.assertRaises(HTTPException):
                editor.create_coin(editor.Changes(title="Not committed"))
        self.assertEqual(set(self.backups.iterdir()), originals)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM coins").fetchone(), (2,))

    def test_failed_rotation_does_not_report_committed_write_as_failed(self):
        for i in range(5):
            editor.create_coin(editor.Changes(title=f"Saved {i}"))
        with self.assertLogs(level="ERROR"), patch.object(Path, "unlink", side_effect=PermissionError):
            created = editor.create_coin(editor.Changes(title="Committed"))
        self.assertEqual(editor.get_coin(created["id"])["title"], "Committed")
        self.assertEqual(len(list(self.backups.glob("monedes-*.db"))), 6)

    def test_explicit_opt_in_and_supported_version(self):
        with patch.dict(os.environ, EDIT_DB=""):
            with self.assertRaises(HTTPException) as exc:
                editor.get_coin(3)
            self.assertEqual(exc.exception.status_code, 503)
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("UPDATE settings SET value='11'")
            db.commit()
        with self.assertRaises(HTTPException) as exc:
            editor.create_coin(editor.Changes(title="New"))
        self.assertEqual(exc.exception.status_code, 409)
