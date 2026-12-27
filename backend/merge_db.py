"""Review and append selected OpenNumismat v10 specimens, without replacing existing rows."""
import hashlib
import re
import unicodedata
from collections import defaultdict
from contextlib import ExitStack
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

import editor
from library import current_file, managed_path

router = APIRouter(prefix="/api/merge")
PHOTOS = ("obverseimg", "reverseimg", "edgeimg", "varietyimg", "signatureimg",
          "photo1", "photo2", "photo3", "photo4", "photo5", "photo6")


class Source(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    source: str = Field(min_length=1, max_length=255)


class Selection(Source):
    revision: str = Field(pattern=r"^[0-9a-f]{64}$")
    ids: list[Annotated[int, Field(gt=0, le=2**53 - 1)]] = Field(min_length=1)


def revision(db, source):
    # Both files are managed locally. Include WAL updates, but not transient locks.
    digest = hashlib.sha256()
    for schema, name in (("src", source), ("main", current_file.get())):
        path = managed_path(name)
        digest.update(name.encode())
        for file in (path, Path(str(path) + "-wal")):
            try:
                stat = file.stat()
            except FileNotFoundError:
                continue
            digest.update(str((stat.st_ino, stat.st_size, stat.st_mtime_ns)).encode())
        # Two commits may share a filesystem timestamp. Bind all specimen
        # fields, including photo references, to the reviewed snapshot.
        for row in db.execute(f"SELECT * FROM {schema}.coins ORDER BY id"):
            digest.update(repr(tuple(row)).encode())
    return digest.hexdigest()


def attach(db, name):
    source = managed_path(name)
    if source.samefile(managed_path(current_file.get())):
        raise HTTPException(422, "same_collection")
    db.execute("PRAGMA trusted_schema=OFF")
    db.execute("ATTACH DATABASE ? AS src", (source.as_uri() + "?mode=ro",))
    version = db.execute("SELECT value FROM src.settings WHERE title='Version'").fetchone()
    if not version or str(version[0]) != "10":
        raise HTTPException(409, "unsupported_version")
    def columns(schema, table):
        return {r[1]: (r[2], r[5]) for r in db.execute(f"PRAGMA {schema}.table_info({table})")}

    tables = {}
    for table in ("coins", "images", "photos", "prices", "tags", "coins_tags"):
        fields = columns("src", table)
        if not fields and table in ("prices", "tags", "coins_tags"):
            continue
        if not fields or not fields.items() <= columns("main", table).items():
            raise HTTPException(409, "incompatible_schema")
        if table == "coins_tags" and set(fields) != {"coin_id", "tag_id"}:
            raise HTTPException(409, "incompatible_schema")
        tables[table] = fields
    return tables


def keys(row):
    def norm(field):
        raw = row[field]
        text = unicodedata.normalize("NFKD", str(raw if raw is not None else "").casefold())
        return " ".join("".join(c for c in text if not unicodedata.combining(c)).split())

    title = norm("title")
    if title:
        yield ("title", title)
    details = tuple(map(norm, ("country", "year", "value", "unit")))
    if all(details):
        yield ("details", *details)
    for field in ("catalognum1", "catalognum2"):
        ref = norm(field)
        numista = re.fullmatch(r"n\s*#\s*(\d+)", ref)
        if numista:
            yield ("numista", numista[1])
        km = re.fullmatch(r"(?:wcc:)?km\s*#?\s*([0-9][a-z0-9.]*)", ref)
        if km and details[0]:
            yield ("km", details[0], km[1])


@router.post("/preview")
def preview(body: Source):
    with editor.collection() as db:
        db.execute("BEGIN")
        attach(db, body.source)
        token = revision(db, body.source)
        query = "SELECT id,title,country,year,value,unit,catalognum1,catalognum2 FROM "
        matches = defaultdict(dict)
        for coin in db.execute(query + "main.coins ORDER BY id"):
            for key in keys(coin):
                if len(matches[key]) < 5:
                    matches[key][coin["id"]] = {"id": coin["id"], "title": coin["title"]}
        rows = []
        for coin in db.execute(query + "src.coins ORDER BY id"):
            if not 0 < coin["id"] < 2**53:
                raise HTTPException(409, "incompatible_schema")
            duplicates = {}
            for key in keys(coin):
                duplicates.update(matches.get(key, {}))
            rows.append({**{k: coin[k] for k in ("id", "title", "country", "year")},
                         "duplicates": list(duplicates.values())[:5]})
        return {"revision": token, "rows": rows}


def copy_rows(db, tables, ids):
    # Copy blobs within SQLite, keeping shared assets shared and avoiding Python buffers.
    mapped = {"photos": {}, "images": {}, "tags": {}}

    def copy(table, selector, old_id, overrides):
        if table not in tables or not overrides.keys() <= tables[table].keys():
            raise HTTPException(409, "incompatible_schema")
        fields = [k for k in tables[table] if k != "id"]
        names = ['"' + k.replace('"', '""') + '"' for k in fields]
        values = ["?" if k in overrides else name for k, name in zip(fields, names)]
        args = [overrides[k] for k in fields if k in overrides]
        result = db.execute(f"INSERT INTO main.{table} ({','.join(names)}) "
                            f"SELECT {','.join(values)} FROM src.{table} WHERE {selector}=?",
                            (*args, old_id))
        if selector == "id" and result.rowcount != 1:
            raise HTTPException(409, "missing_reference")
        return result.lastrowid

    def asset(table, old_id):
        if old_id not in mapped[table]:
            mapped[table][old_id] = copy(table, "id", old_id, {})
        return mapped[table][old_id]

    def tag(old_id):
        chain = {}
        while old_id not in mapped["tags"] and old_id:
            if old_id in chain:
                raise HTTPException(409, "cyclic_tags")
            parent = db.execute("SELECT parent_id FROM src.tags WHERE id=?", (old_id,)).fetchone()
            if not parent:
                raise HTTPException(409, "missing_reference")
            chain[old_id] = None
            old_id = parent[0]
        parent_id = mapped["tags"].get(old_id, old_id)
        for item in reversed(chain):
            parent_id = copy("tags", "id", item, {"parent_id": parent_id})
            mapped["tags"][item] = parent_id
        return parent_id

    position = db.execute("SELECT coalesce(max(sort_id),0) FROM main.coins").fetchone()[0]
    for offset, old_id in enumerate(ids, 1):
        row = db.execute("SELECT * FROM src.coins WHERE id=?", (old_id,)).fetchone()
        if not row:
            raise HTTPException(409, "merge_changed")
        changes = {"sort_id": position + offset}
        for field in ("image", *PHOTOS):
            if field in tables["coins"] and row[field]:
                changes[field] = asset("images" if field == "image" else "photos", row[field])
        new_id = copy("coins", "id", old_id, changes)
        if "prices" in tables:
            copy("prices", "coin_id", old_id, {"coin_id": new_id})
        if "coins_tags" in tables:
            for relation in db.execute("SELECT tag_id FROM src.coins_tags WHERE coin_id=?", (old_id,)):
                db.execute("INSERT INTO main.coins_tags(coin_id,tag_id) VALUES(?,?)",
                           (new_id, tag(relation[0])))


@router.post("/confirm")
def confirm(body: Selection):
    if len(set(body.ids)) != len(body.ids):
        raise HTTPException(422, "duplicate_ids")
    with ExitStack() as snapshots, editor.collection(write=True) as db:
        tables = attach(db, body.source)
        if revision(db, body.source) != body.revision:
            raise HTTPException(409, "merge_changed")
        snapshots.enter_context(editor.backup())
        copy_rows(db, tables, body.ids)
        return {"added": len(body.ids)}
