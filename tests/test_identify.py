import asyncio
import base64
import json
import time
import io
import sqlite3
import unittest
from contextlib import closing, nullcontext
from unittest.mock import patch

import numpy as np
from fastapi import HTTPException
from PIL import Image, ImageDraw

import app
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

    def test_repeated_or_localized_points_are_not_a_coin_match(self):
        rng = np.random.default_rng(42)
        codes = rng.integers(0, 256, (32, 32), dtype=np.uint8)
        points = rng.uniform(40, 240, (32, 2)).astype(np.float32)
        self.assertEqual(identify.similarity((points, codes), (points, codes)), 32)
        local = points / 10 + 140
        self.assertEqual(identify.similarity((local, codes), (local, codes)), 0)
        repeated = np.repeat(codes[:9], 3, axis=0)
        nearby = np.repeat(points[:9], 3, axis=0) + rng.uniform(-1, 1, (27, 2))
        self.assertEqual(identify.similarity((nearby, repeated), (points, codes)), 0)

    def test_reference_suggests_only_denomination(self):
        with patch.object(identify.Path, "is_file", return_value=True), patch.object(
                identify.Path, "read_bytes", return_value=face(2)):
            result = identify.denomination_hint({"ids": []}, identify.features(face(3)),
                                                 identify.features(face(2, 20)))
            self.assertEqual(result, {"ids": [], "denomination": "1 Euro"})

    def test_timeout_during_indexing_releases_lock(self):
        with patch.object(identify, "monotonic", side_effect=[0, 0, 0, 1, 76]):
            with self.assertRaises(HTTPException) as error:
                identify.identify(self.pair)
        self.assertEqual(error.exception.status_code, 504)
        self.assertTrue(identify.ready()["ready"])
        self.assertEqual(identify.identify(self.pair)["ids"], [7])

    def test_disconnect_during_scan_does_not_return_partial_matches(self):
        identify.prepare(self.db)
        events = iter([False, False, False, True])
        with self.assertRaises(HTTPException) as error:
            identify.identify(self.pair, lambda: next(events))
        self.assertEqual(error.exception.status_code, 499)
        self.assertTrue(identify.ready()["ready"])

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


class DisconnectTest(unittest.IsolatedAsyncioTestCase):
    async def test_disconnect_reaches_worker_through_middleware(self):
        started = asyncio.Event()
        stopped = asyncio.Event()
        loop = asyncio.get_running_loop()
        body = json.dumps(dict(obverse_photo="front", reverse_photo="back")).encode()
        scope = dict(type="http", method="POST", path="/api/identify", query_string=b"",
                     headers=[(b"content-type", b"application/json"), (b"access_token", b"test")])

        async def receive():
            nonlocal body
            if body:
                data, body = body, None
                return dict(type="http.request", body=data, more_body=False)
            await started.wait()
            return dict(type="http.disconnect")

        async def send(message):
            pass

        def compare(pair, disconnected):
            loop.call_soon_threadsafe(started.set)
            deadline = time.monotonic() + 2
            while not disconnected() and time.monotonic() < deadline:
                time.sleep(0.01)
            if disconnected():
                loop.call_soon_threadsafe(stopped.set)
            return {}

        with patch.multiple(app, API_KEY="test", issuer="", audience="", owners=set()), \
                patch.object(identify, "identify", side_effect=compare):
            await asyncio.wait_for(app.app(scope, receive, send), timeout=4)
        self.assertTrue(stopped.is_set())
