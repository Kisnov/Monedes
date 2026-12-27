"""Import complete OpenNumismat copies without exposing partial uploads."""
import asyncio
import os
import re
import secrets
import shutil
import sqlite3
import time
import unicodedata
from contextlib import closing, suppress
from contextvars import ContextVar
from pathlib import Path
from threading import Lock

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/library")
current_file = ContextVar("current_file", default="collection.db")
CHUNK = 4 * 1024**2
# The NAS runs one Uvicorn worker. A restart invalidates unfinished uploads.
uploads = {}
lock = Lock()


class Start(BaseModel):
    name: str = Field(max_length=100)
    size: int = Field(gt=0, le=8 * 1024**3)


class Finish(BaseModel):
    upload: str = Field(pattern=r"^[a-f0-9]{32}$")


def enabled():
    folder = Path("data").absolute()
    return os.getenv("EDIT_DB") == str(folder / "collection.db") and not folder.is_symlink()


def root():
    if not enabled():
        raise HTTPException(503, "editor_disabled")
    return Path("data").absolute()


def valid_name(name):
    return re.fullmatch(r"[\w(][\w .()'-]{0,76}\.db", name) is not None


def checked_path(name):
    if not valid_name(name):
        raise HTTPException(422, "invalid_name")
    return root() / name


def managed_path(name):
    path = checked_path(name)
    if path.is_symlink() or not path.is_file():
        raise HTTPException(404, "collection_unavailable")
    return path


def ensure_free(path):
    if any(p.name.casefold() == path.name.casefold() for p in path.parent.iterdir()):
        raise HTTPException(409, "collection_exists")


@router.post("/start")
def start(body: Start):
    path = checked_path(unicodedata.normalize("NFC", body.name))
    try:
        with lock:
            ensure_free(path)
            cutoff = time.time() - 3600
            for part in path.parent.glob(".upload-*.part"):
                if re.fullmatch(r"\.upload-[a-f0-9]{32}\.part", part.name) and part.lstat().st_mtime < cutoff:
                    part.unlink(missing_ok=True)
                    uploads.pop(part.name[8:-5], None)
            if len(uploads) >= 4:
                raise HTTPException(429, "upload_busy")
            if shutil.disk_usage(path.parent).free < body.size + 64 * 1024**2:
                raise HTTPException(507, "storage_unavailable")
            token = secrets.token_hex(16)
            part = path.parent / f".upload-{token}.part"
            part.touch(mode=0o600, exist_ok=False)
            uploads[token] = (part, path, body.size)
            return {"upload": token}
    except OSError as exc:
        raise HTTPException(507, "storage_unavailable") from exc


def pending(token):
    item = uploads.get(token)
    if not item or item[0].is_symlink() or not item[0].is_file():
        raise HTTPException(404, "upload_expired")
    return item


@router.put("/chunk")
async def chunk(request: Request, upload: str, offset: int):
    if request.headers.get("content-type") != "application/octet-stream":
        raise HTTPException(415, "invalid_chunk")
    data = bytearray()
    async for block in request.stream():
        if len(data) + len(block) > CHUNK:
            raise HTTPException(413, "chunk_too_large")
        data.extend(block)
    return await asyncio.to_thread(append_chunk, upload, offset, data)


def append_chunk(upload, offset, data):
    with lock:
        part, _, size = pending(upload)
        if not data or offset != part.stat().st_size or offset + len(data) > size:
            raise HTTPException(409, "invalid_offset")
        try:
            if shutil.disk_usage(part.parent).free < len(data) + 64 * 1024**2:
                raise OSError("insufficient space")
            with part.open("ab") as stream:
                stream.write(data)
        except OSError as exc:
            uploads.pop(upload)
            with suppress(OSError):
                part.unlink(missing_ok=True)
            raise HTTPException(507, "storage_unavailable") from exc
    return {"received": offset + len(data)}


REQUIRED = {
    "coins": """id title status region country period ruler value unit type series subjectshort issuedate
                year mintage material mint mintmark features subject grade paydate payprice storage condition
                quantity note payinfo catalognum1 catalognum2 totalpayprice weight diameter createdat updatedat
                sort_id image obverseimg reverseimg edgeimg photo1 photo2 photo3 photo4""",
    "settings": "title value", "fields": "id title", "photos": "id image", "images": "id image",
}


def inspect_collection(part):
    invalid = HTTPException(422, "invalid_collection")
    with closing(sqlite3.connect(part.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 32 * 1024**2)
        deadline = time.monotonic() + 90
        db.set_progress_handler(lambda: time.monotonic() > deadline, 10000)
        if db.execute("SELECT 1 FROM sqlite_schema WHERE type IN ('trigger','view')").fetchone():
            raise invalid
        if any(row[2] != "table" for row in db.execute("PRAGMA table_list")):
            raise invalid
        version = db.execute("SELECT value FROM settings WHERE title='Version'").fetchone()
        if not version or str(version[0]) != "10":
            raise HTTPException(422, "unsupported_version")
        if not db.execute("SELECT 1 FROM settings WHERE title='Type' AND value='OpenNumismat'").fetchone():
            raise invalid
        # OpenNumismat stores the digest of the empty password for unlocked files.
        passwords = db.execute("SELECT value FROM settings WHERE title='Password'").fetchall()
        if passwords != [("d41d8cd98f00b204e9800998ecf8427e",)]:
            raise HTTPException(422, "password_protected")
        for table, fields in REQUIRED.items():
            columns = {r[1]: r for r in db.execute(f"PRAGMA table_info({table})")}
            if not set(fields.split()) <= columns.keys():
                raise invalid
            if table in ("coins", "images", "photos"):
                if columns["id"][2].upper() != "INTEGER" or columns["id"][5] != 1:
                    raise invalid
        if db.execute("PRAGMA integrity_check(1)").fetchone() != ("ok",):
            raise invalid
        if db.execute("SELECT 1 FROM coins WHERE id NOT BETWEEN 1 AND 9007199254740991").fetchone():
            raise invalid
        return db.execute("SELECT count(*) FROM coins").fetchone()[0]


@router.post("/finish")
def finish(body: Finish):
    with lock:
        part, path, size = pending(body.upload)
        if part.stat().st_size != size:
            raise HTTPException(409, "invalid_offset")
        uploads.pop(body.upload)
    try:
        count = inspect_collection(part)
        with lock:
            ensure_free(path)
            # Same filesystem, atomic publication with no replacement.
            os.link(part, path)
        return {"name": path.name, "count": count}
    except sqlite3.Error as exc:
        raise HTTPException(422, "invalid_collection") from exc
    except FileExistsError as exc:
        raise HTTPException(409, "collection_exists") from exc
    except OSError as exc:
        raise HTTPException(507, "storage_unavailable") from exc
    finally:
        with suppress(OSError):
            part.unlink(missing_ok=True)
