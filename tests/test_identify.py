import base64
import io
import sqlite3
import unittest
from contextlib import closing, nullcontext
from unittest.mock import patch

import numpy as np
from fastapi import HTTPException
from PIL import Image, ImageDraw

import identify


def face(seed, angle=0):
    rng = np.random.default_rng(seed)
    image = Image.new("L", (300, 300), 245)
    draw = ImageDraw.Draw(image)
    draw.ellipse((6, 6, 294, 294), fill=178, outline=50, width=5)
    for x, y, radius in rng.integers([60, 60, 1], [240, 240, 10], (80, 3)).tolist():
        draw.ellipse((x-radius, y-radius, x+radius, y+radius), fill=50)
    out = io.BytesIO()
    image.rotate(angle, resample=Image.Resampling.BICUBIC).save(out, "JPEG")
    return out.getvalue()


def jpeg(raw):
    return "data:image/jpeg;base64," + base64.b64encode(raw).decode()


class IdentifyTest(unittest.TestCase):
    def setUp(self):
        db = self.enterContext(closing(sqlite3.connect(":memory:")))
        self.db = db
        db.executescript("""
            CREATE TABLE coins(id INTEGER, obverseimg INTEGER, reverseimg INTEGER);
            CREATE TABLE photos(id INTEGER PRIMARY KEY, image BLOB);
            INSERT INTO coins VALUES (7,1,2), (8,1,3), (9,3,4), (10,1,NULL);
        """)
        db.executemany("INSERT INTO photos VALUES (?,?)",
                       [(1, face(1)), (2, face(2)), (3, face(3)), (4, b"broken")])
        self.enterContext(patch.object(identify.editor, "collection", return_value=nullcontext(db)))
        self.enterContext(patch.object(identify, "index", {}))
        self.pair = identify.Pair(obverse_photo=jpeg(face(2, 20)), reverse_photo=jpeg(face(1, -8)))

    def test_requires_two_matching_faces_in_either_order(self):
        self.assertEqual(identify.identify(self.pair), {"compared": 2, "count": 1, "ids": [7]})
        self.db.execute("UPDATE coins SET reverseimg=3 WHERE id=7")
        self.assertEqual(identify.identify(self.pair)["ids"], [])
        self.assertNotIn(2, identify.index)

    def test_busy(self):
        with identify.lock, self.assertRaises(HTTPException) as error:
            identify.identify(self.pair)
        self.assertEqual(error.exception.status_code, 503)

    def test_invalid_images_release_lock(self):
        self.pair.obverse_photo = "invalid"
        with self.assertRaises(HTTPException) as error:
            identify.identify(self.pair)
        self.assertEqual(error.exception.status_code, 422)
        self.assertTrue(identify.ready()["ready"])
