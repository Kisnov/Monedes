"""Compare both faces locally. No photos or descriptors leave this server."""
from io import BytesIO
from pathlib import Path
from threading import Lock, Thread
from time import monotonic
import logging

import cv2
import numpy as np
from fastapi import HTTPException
from PIL import Image, ImageOps
from pydantic import BaseModel, ConfigDict

import editor
import library

cv2.setNumThreads(1)
lock = Lock()
index = {}
indexed_file = None
orb = cv2.ORB_create(nfeatures=180, edgeThreshold=12, fastThreshold=10)
matcher = cv2.BFMatcher(cv2.NORM_HAMMING)


class Pair(BaseModel):
    model_config = ConfigDict(extra="forbid")
    obverse_photo: editor.Photo
    reverse_photo: editor.Photo


def features(raw):
    with Image.open(BytesIO(raw)) as im:
        if im.width * im.height > 24_000_000:
            return None
        gray = ImageOps.exif_transpose(im).convert("L")
        gray = ImageOps.fit(gray, (288, 288))
    pixels = cv2.equalizeHist(np.asarray(gray))
    points, codes = orb.detectAndCompute(pixels, None)
    if codes is None or len(points) < 8:
        return None
    return np.float32([p.pt for p in points]), codes


def similarity(query, candidate):
    if candidate is None:
        return 0
    pairs = matcher.knnMatch(query[1], candidate[1], k=2)
    # Repeated features (stars, lettering, rims) can all vote for one point.
    # A match must cover distinct landmarks across both images.
    unique = {}
    for a, b in pairs:
        if a.distance < 0.79 * b.distance and a.distance <= 60:
            if a.trainIdx not in unique or unique[a.trainIdx].distance > a.distance:
                unique[a.trainIdx] = a
    good = list(unique.values())
    if len(good) < 10:
        return 0
    src = query[0][[m.queryIdx for m in good]]
    dst = candidate[0][[m.trainIdx for m in good]]
    transform, mask = cv2.estimateAffinePartial2D(src, dst, ransacReprojThreshold=4)
    if transform is None or not 0.55 <= np.linalg.norm(transform[:, 0]) <= 1.8:
        return 0
    keep = mask.ravel().astype(bool)
    count = int(keep.sum())
    if count < max(10, len(good) * 0.5):
        return 0
    for points in (src[keep], dst[keep]):
        if cv2.contourArea(cv2.convexHull(points)) < 0.04 * 288**2:
            return 0
    return count


def prepare(db, check=None):
    global indexed_file
    # Keep one index under the comparison lock, within the NAS memory budget.
    if indexed_file != library.current_file.get():
        index.clear()
        indexed_file = library.current_file.get()
    rows = db.execute("SELECT id, obverseimg, reverseimg FROM coins "
                      "WHERE obverseimg IS NOT NULL AND reverseimg IS NOT NULL").fetchall()
    # OpenNumismat photos are immutable in the editor. Replacements get new IDs.
    required = {photo for _, a, b in rows for photo in (a, b) if photo}
    for stale in index.keys() - required:
        del index[stale]
    for photo in required - index.keys():
        if check:
            check()
        row = db.execute("SELECT image FROM photos WHERE id=?", (photo,)).fetchone()
        try:
            index[photo] = features(row[0]) if row and row[0] else None
        except (OSError, ValueError, Image.DecompressionBombError, cv2.error):
            index[photo] = None
    return rows


def warmup():
    def build():
        try:
            with lock, editor.collection() as db:
                prepare(db)
        except Exception:
            logging.exception("Could not prepare photo comparison")

    Thread(target=build, daemon=True, name="photo-index").start()


def ready():
    return {"ready": not lock.locked()}


def lookup(db, first, second, check):
    rows = prepare(db, check)
    ranked = []
    compared = 0
    for coin_id, a, b in rows:
        check()
        front, back = index.get(a), index.get(b)
        if front is None or back is None:
            continue
        compared += 1
        # A shared portrait alone cannot establish that two pieces are alike.
        scores = []
        for left, right in ((front, back), (back, front)):
            x = similarity(first, left)
            if x:
                y = similarity(second, right)
                if y:
                    scores.append(2 * min(x, y) + max(x, y))
        if scores:
            ranked.append((max(scores), coin_id))
    check()
    ranked.sort(reverse=True)
    return {"compared": compared, "count": len(ranked),
            "ids": [coin_id for _, coin_id in ranked[:5]]}


def denomination_hint(result, first, second):
    # Optional ECB common-side reference stored locally, never fetched at runtime.
    reference = Path("data/references/1-euro.jpg")
    if not reference.is_file():
        return result
    try:
        common = features(reference.read_bytes())
    except (OSError, ValueError, Image.DecompressionBombError, cv2.error):
        return result
    if max(similarity(first, common), similarity(second, common)) >= 15:
        result["denomination"] = "1 Euro"
    return result


def identify(pair: Pair, disconnected=None):
    # Leave headroom for the upload and response within the 95 s client timeout.
    deadline = monotonic() + 75

    def check():
        if monotonic() >= deadline:
            raise HTTPException(504, "comparison_timeout")
        if disconnected and disconnected():
            raise HTTPException(499, "comparison_cancelled")

    if not lock.acquire(blocking=False):
        raise HTTPException(503, "comparison_busy")
    try:
        with editor.collection() as db:
            check()
            first = features(editor.decode_photo(pair.obverse_photo))
            check()
            second = features(editor.decode_photo(pair.reverse_photo))
            if first is None or second is None:
                raise HTTPException(422, "insufficient_detail")
            result = lookup(db, first, second, check)
            check()
            return denomination_hint(result, first, second)
    finally:
        lock.release()
