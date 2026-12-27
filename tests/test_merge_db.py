import sqlite3
import unittest
from contextlib import closing

from fastapi import HTTPException

import merge_db
import test_editor


class MergeTest(unittest.TestCase):
    def setUp(self):
        test_editor.EditorTest.setUp(self)
        self.source = self.path.with_name("example.db")
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript("""
                ALTER TABLE coins ADD COLUMN photo6 INTEGER;
                CREATE TABLE tags(id INTEGER PRIMARY KEY, tag TEXT, parent_id INTEGER);
                CREATE TABLE coins_tags(coin_id INTEGER, tag_id INTEGER);
                CREATE TABLE prices(id INTEGER PRIMARY KEY, coin_id INTEGER, price NUMERIC);
                INSERT INTO photos VALUES(1,x'01');
                INSERT INTO images VALUES(1,x'02');
                INSERT INTO tags VALUES(1,'Existing',NULL);
                UPDATE coins SET catalognum1='N# 555';
            """)
            with closing(sqlite3.connect(self.source)) as src:
                db.backup(src)
                src.executescript("""
                    UPDATE photos SET image=x'03';
                    UPDATE images SET image=x'04';
                    UPDATE coins SET title='Other', catalognum1=NULL, catalognum2='n#555',
                                     image=1, obverseimg=1,photo6=1;
                    INSERT INTO coins(id,title) VALUES(5,'Unselected');
                    UPDATE tags SET tag='Parent';
                    INSERT INTO tags VALUES(2,'Child',1);
                    INSERT INTO coins_tags VALUES(3,2);
                    INSERT INTO prices VALUES(1,3,200);
                """)
        self.request = merge_db.Source(source=self.source.name)

    def selection(self, ids):
        preview = merge_db.preview(self.request)
        return merge_db.Selection(source=self.source.name, revision=preview["revision"], ids=ids)

    def test_merge_selected_with_metadata_and_backup(self):
        rows = merge_db.preview(self.request)["rows"]
        self.assertEqual(rows[0]["duplicates"], [{"id": 3, "title": "Demo"}])
        self.assertFalse(rows[1]["duplicates"])
        selection = self.selection([3])
        self.assertEqual(merge_db.confirm(selection), {"added": 1})
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT id,title,extra FROM coins ORDER BY id").fetchall(),
                             [(3, "Demo", "keep"), (4, "Other", "keep")])
            self.assertEqual(db.execute("SELECT image,obverseimg,photo6,sort_id FROM coins WHERE id=4").fetchone(),
                             (2, 2, 2, 11))
            self.assertEqual(db.execute("SELECT image FROM photos WHERE id=2").fetchone()[0], bytes([3]))
            self.assertEqual(db.execute("SELECT image FROM images WHERE id=2").fetchone()[0], bytes([4]))
            self.assertEqual(db.execute("SELECT coin_id,price FROM prices").fetchall(), [(4, 200)])
            self.assertEqual(db.execute("SELECT coin_id,tag_id FROM coins_tags").fetchall(), [(4, 3)])
            self.assertEqual(db.execute("SELECT tag,parent_id FROM tags WHERE id=3").fetchone(), ("Child", 2))
        with closing(sqlite3.connect(next(self.backups.glob("*.db")))) as saved:
            self.assertEqual(saved.execute("SELECT title FROM coins").fetchall(), [("Demo",)])
        with self.assertRaises(HTTPException):
            merge_db.confirm(selection)

    def test_reuse_tag_tree_and_check_source_photos(self):
        selection = self.selection([3])
        with closing(sqlite3.connect(self.source)) as db:
            db.executescript("UPDATE photos SET image=x'05';")
        with self.assertRaises(HTTPException) as exc:
            merge_db.confirm(selection)
        self.assertEqual(exc.exception.detail, "merge_changed")
        for _ in range(2):
            merge_db.confirm(self.selection([3]))
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM tags").fetchone(), (3,))
            self.assertEqual(db.execute("SELECT count(DISTINCT tag_id) FROM coins_tags").fetchone(), (1,))

    def test_rollback_after_first_row(self):
        with self.assertRaises(HTTPException):
            merge_db.confirm(self.selection([3, 999]))
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT title FROM coins").fetchall(), [("Demo",)])
            self.assertEqual(db.execute("SELECT count(*) FROM photos").fetchone()[0], 1)
        self.assertEqual(list(self.backups.iterdir()), [])

    def test_source_change_and_schema_mismatch(self):
        selection = self.selection([3])
        with closing(sqlite3.connect(self.source)) as db:
            db.executescript("UPDATE coins SET title='Edited';")
            with self.assertRaises(HTTPException) as exc:
                merge_db.confirm(selection)
            self.assertEqual(exc.exception.detail, "merge_changed")
            db.executescript("ALTER TABLE coins ADD COLUMN unsupported TEXT;")
            with self.assertRaises(HTTPException) as exc:
                merge_db.preview(self.request)
            self.assertEqual(exc.exception.detail, "incompatible_schema")

    def test_same_file_and_repeated_ids(self):
        with self.assertRaises(HTTPException):
            merge_db.preview(merge_db.Source(source=self.path.name))
        with self.assertRaises(HTTPException):
            merge_db.confirm(self.selection([3, 3]))
