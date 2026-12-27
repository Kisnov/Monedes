"""Opt-in editing for server-owned copies of an OpenNumismat v10 database."""
import base64
import hashlib
import json
import logging
import library
import os
import sqlite3
from contextlib import ExitStack, closing, contextmanager, suppress
from datetime import UTC, date, datetime
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Path as PathParam
from PIL import Image, ImageOps
from pydantic import BaseModel, ConfigDict, Field

router = APIRouter(prefix="/api/editor")
CoinId = Annotated[int, PathParam(gt=0, le=2**63 - 1)]
Photo = Annotated[str, Field(max_length=7_000_000)]
Amount = Annotated[float, Field(ge=0, le=1e15)]


class Changes(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, str_strip_whitespace=True)

    title: str = Field(default="", min_length=1, max_length=512)
    status: Literal["demo", "pass", "owned", "ordered", "sold", "sale", "wish",
                    "missing", "bidding", "duplicate", "replacement"] = "owned"
    country: str | None = None
    year: int | None = Field(default=None, ge=-9999, le=9999)
    value: Amount | str | None = None  # Fractions can be stored as text.
    unit: str | None = None
    period: str | None = None
    mint: str | None = None
    mintmark: str | None = None
    series: str | None = None
    type: str | None = None
    subjectshort: str | None = None
    material: str | None = None
    grade: str | None = None
    catalognum1: str | None = None
    catalognum2: str | None = None
    quantity: int | None = Field(default=1, ge=1, le=1_000_000)
    storage: str | None = None
    note: str | None = None
    weight: Amount | None = None
    diameter: Amount | None = None
    payprice: Amount | None = None
    paydate: date | None = None
    obverse_photo: Photo | None = None
    reverse_photo: Photo | None = None


class Update(Changes):
    revision: str = Field(pattern=r"^[0-9a-f]{64}$")


@contextmanager
def collection(write=False):
    path = library.managed_path(library.current_file.get())
    try:
        mode = "rw" if write else "ro"
        with closing(sqlite3.connect(f"{path.as_uri()}?mode={mode}", uri=True)) as db:
            db.execute("PRAGMA trusted_schema=OFF")
            db.row_factory = sqlite3.Row
            with db:
                if write:
                    db.execute("BEGIN IMMEDIATE")
                version = db.execute("SELECT value FROM settings WHERE title='Version'").fetchone()
                if not version or str(version[0]) != "10":
                    raise HTTPException(409, "unsupported_version")
                yield db
    except (OSError, sqlite3.Error) as exc:
        raise HTTPException(503, "collection_unavailable") from exc


@contextmanager
def backup():
    # The writer holds BEGIN IMMEDIATE. Use an independent reader to snapshot
    # the last committed state without waiting for our own write transaction.
    root = Path(os.environ.get("BACKUP_DIR") or "/app/backups").resolve()
    if root.is_relative_to(Path("data").resolve()) or not root.is_dir():
        raise HTTPException(503, "backup_unavailable")
    if library.current_file.get() != "collection.db":
        folder = root / hashlib.sha256(library.current_file.get().encode()).hexdigest()
        if folder.is_symlink():
            raise HTTPException(503, "backup_unavailable")
        folder.mkdir(exist_ok=True)
        root = folder
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    with NamedTemporaryFile(dir=root, suffix=".part", delete_on_close=False) as tmp:
        tmp.close()
        with collection() as source, closing(sqlite3.connect(tmp.name)) as target:
            source.backup(target)
            if target.execute("PRAGMA quick_check").fetchone() != ("ok",):
                raise HTTPException(503, "backup_failed")
        pending = Path(tmp.name).replace(root / f"monedes-{stamp}.pending")
    try:
        yield
    except BaseException:
        with suppress(OSError):
            pending.unlink()
        raise

    # A committed edit must not be retried if the filesystem rejects cleanup.
    try:
        pending.rename(pending.with_suffix(".db"))
        for old in sorted(root.glob("monedes-????????T????????????Z.db"))[:-5]:
            old.unlink(missing_ok=True)
    except OSError:
        logging.exception("Could not finalize or rotate collection backups")


def record(db, coin_id):
    row = db.execute("SELECT * FROM coins WHERE id=?", (coin_id,)).fetchone()
    if not row:
        raise HTTPException(404, "coin_not_found")
    revision = hashlib.sha256(json.dumps(dict(row), sort_keys=True).encode()).hexdigest()
    fields = {k: row[k] for k in Changes.model_fields if not k.endswith("_photo")}
    return {"id": coin_id, "revision": revision, **fields}


def encode(image):
    output = BytesIO()
    image.save(output, "WEBP", quality=92)
    return output.getvalue()


def decode_photo(value):
    header, _, data = value.partition(",")
    if header not in {"data:image/jpeg;base64", "data:image/png;base64", "data:image/webp;base64"}:
        raise HTTPException(422, "invalid_photo")
    try:
        raw = base64.b64decode(data, validate=True)
        if len(raw) > 5 * 1024**2:
            raise HTTPException(413, "photo_too_large")
        with Image.open(BytesIO(raw), formats=["JPEG", "PNG", "WEBP"]) as image:
            if image.width * image.height > 24_000_000 or getattr(image, "is_animated", False):
                raise HTTPException(422, "invalid_photo")
            image.thumbnail((3000, 3000))
            return encode(ImageOps.exif_transpose(image).convert("RGB"))
    except (ValueError, OSError, Image.DecompressionBombError) as exc:
        raise HTTPException(422, "invalid_photo") from exc


def save_photos(db, coin_id, photos):
    # Existing photo rows may be shared by other coins.
    for field, data in photos.items():
        photo_id = db.execute("INSERT INTO photos(image) VALUES (?)", (data,)).lastrowid
        db.execute(f"UPDATE coins SET {field}=? WHERE id=?", (photo_id, coin_id))
    row = db.execute("""
        SELECT a.image, b.image FROM coins c
        LEFT JOIN photos a ON a.id=c.obverseimg
        LEFT JOIN photos b ON b.id=c.reverseimg
        WHERE c.id=?
    """, (coin_id,)).fetchone()
    preview = Image.new("RGBA", (256, 128))
    for i, data in enumerate(row):
        if data:
            with Image.open(BytesIO(data)) as image:
                image.thumbnail((128, 128))
                preview.paste(image, (128*i + (128-image.width)//2, (128-image.height)//2))
    image_id = db.execute("INSERT INTO images(image) VALUES (?)", (encode(preview),)).lastrowid
    db.execute("UPDATE coins SET image=? WHERE id=?", (image_id, coin_id))


def save(body, coin_id=None):
    fields = body.model_dump(mode="json", exclude_unset=True, exclude={"revision"})
    photos = {}
    for side in ("obverse", "reverse"):
        data = fields.pop(side + "_photo", None)
        if data is not None:
            photos[side + "img"] = decode_photo(data)
    if not fields and not photos:
        raise HTTPException(422, "empty_update")
    if any(isinstance(v, str) and len(v) > (32000 if k == "note" else 512)
           for k, v in fields.items()):
        raise HTTPException(422, "field_too_long")
    # The transaction must exit before the snapshot is finalized.
    with ExitStack() as snapshots, collection(write=True) as db:
        if coin_id is None:
            if not fields.get("title"):
                raise HTTPException(422, "title_required")
            fields.setdefault("status", "owned")
            fields.setdefault("quantity", 1)
            fields["sort_id"] = db.execute("SELECT coalesce(max(sort_id),0)+1 FROM coins").fetchone()[0]
            fields["totalpayprice"] = fields.get("payprice")
        else:
            current = record(db, coin_id)
            if current["revision"] != body.revision:
                raise HTTPException(409, "coin_changed")
            if "payprice" in fields:
                total = db.execute("SELECT totalpayprice FROM coins WHERE id=?", (coin_id,)).fetchone()[0]
                if total in (None, "", current["payprice"]):
                    fields["totalpayprice"] = fields["payprice"]

        snapshots.enter_context(backup())
        fields["updatedat"] = datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")
        if coin_id is None:
            fields["createdat"] = fields["updatedat"]
            columns = ", ".join(fields)
            placeholders = ", ".join("?" for _ in fields)
            coin_id = db.execute(f"INSERT INTO coins ({columns}) VALUES ({placeholders})",
                                 tuple(fields.values())).lastrowid
        else:
            assignments = ", ".join(f"{key}=?" for key in fields)
            db.execute(f"UPDATE coins SET {assignments} WHERE id=?", (*fields.values(), coin_id))
        if photos:
            save_photos(db, coin_id, photos)
        return record(db, coin_id)


@router.get("/{coin_id}")
def get_coin(coin_id: CoinId):
    with collection() as db:
        return record(db, coin_id)


@router.post("", status_code=201)
def create_coin(body: Changes):
    return save(body)


@router.patch("/{coin_id}")
def update_coin(coin_id: CoinId, body: Update):
    return save(body, coin_id)
