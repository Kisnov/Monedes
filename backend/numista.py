"""Read-only, user-initiated Numista catalogue lookups."""
import os
from contextlib import closing
from http.client import HTTPException as HTTPError, HTTPSConnection
from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Path, Query
from pydantic import BaseModel, Field, PositiveInt, TypeAdapter, ValidationError

router = APIRouter(prefix="/api/numista")
TypeId = Annotated[int, Path(gt=0, le=2_147_483_647)]
MAX_BYTES = 2 * 1024 * 1024
LIMIT = 12


class Issuer(BaseModel):
    name: str | None = None


class Summary(BaseModel):
    id: PositiveInt
    title: str = Field(min_length=1)
    issuer: Issuer | None = None
    min_year: int | None = None
    max_year: int | None = None

    @property
    def country(self):
        return self.issuer.name if self.issuer else None


class Results(BaseModel):
    count: int = Field(ge=0)
    types: list[Summary]


class Composition(BaseModel):
    text: str | None = None


class Denomination(BaseModel):
    text: str | None = None
    numeric_value: float | None = Field(None, ge=0, allow_inf_nan=False)


class Detail(Summary):
    value: Denomination | None = None
    references: list[dict] | None = None
    composition: Composition | None = None
    series: str | None = None
    commemorated_topic: str | None = None
    weight: float | None = Field(None, gt=0, allow_inf_nan=False)
    size: float | None = Field(None, gt=0, allow_inf_nan=False)
    shape: str | None = None


class Issue(BaseModel):
    id: PositiveInt
    year: int | None = Field(None, validation_alias="gregorian_year")
    mintmark: str | None = Field(None, validation_alias="mint_letter")
    comment: str | None = None


def fetch(path, schema, **params):
    key = os.getenv("NUMISTA_API_KEY", "").strip()
    if not key:
        raise HTTPException(503, "numista_not_configured")
    query = urlencode({"lang": "es", **params})
    try:
        with closing(HTTPSConnection("api.numista.com", timeout=8)) as conn:
            conn.request("GET", f"/v3/types{path}?{query}", headers={"Numista-API-Key": key})
            with conn.getresponse() as response:
                if response.status in (401, 403):
                    raise HTTPException(503, "numista_key_rejected")
                if response.status == 429:
                    raise HTTPException(429, "numista_quota")
                if response.status == 404:
                    raise HTTPException(404, "numista_not_found")
                if response.status == 400:
                    raise HTTPException(422, "numista_invalid_query")
                if response.status != 200:
                    raise HTTPException(502, "numista_unavailable")
                raw = response.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise HTTPException(502, "numista_response_too_large")
        return TypeAdapter(schema).validate_json(raw)
    except TimeoutError:
        raise HTTPException(504, "numista_timeout") from None
    except (OSError, HTTPError, ValidationError, ValueError):
        raise HTTPException(502, "numista_unavailable") from None


@router.get("/search")
def search(q: Annotated[str, Query(min_length=1, max_length=120)]):
    if not q.strip():
        raise HTTPException(422, "numista_invalid_query")
    results = fetch("", Results, q=q.strip(), object_type=147, count=LIMIT)
    return {"count": results.count, "types": [
        {**item.model_dump(exclude={"issuer"}), "country": item.country}
        for item in results.types[:LIMIT]
    ]}


@router.get("/types/{type_id}")
def detail(type_id: TypeId):
    item = fetch(f"/{type_id}", Detail)
    if item.id != type_id:
        raise HTTPException(502, "numista_unavailable")
    fields = {
        "title": item.title,
        "country": item.country,
        "weight": item.weight,
        "diameter": item.size if (item.shape or "").lower() in ("redonda", "redondo", "round", "circular") else None,
        "material": item.composition.text if item.composition else None,
        "series": item.series,
        "subjectshort": item.commemorated_topic,
        "catalognum1": f"N# {item.id}",
    }
    if item.value and item.value.text and item.value.numeric_value:
        amount, _, unit = item.value.text.strip().partition(" ")
        if amount.replace(",", ".") == f"{item.value.numeric_value:g}" and unit.strip():
            fields.update(value=item.value.numeric_value, unit=unit.strip())
    for ref in item.references or []:
        catalogue = ref.get("catalogue")
        if isinstance(catalogue, dict) and catalogue.get("code") == "KM" and ref.get("number"):
            fields["catalognum2"] = f"KM# {ref['number']}"
            break
    return {"id": item.id, "fields": {k: v for k, v in fields.items() if v}}


@router.get("/types/{type_id}/issues")
def issues(type_id: TypeId):
    rows = fetch(f"/{type_id}/issues", list[Issue])
    return {"issues": [row.model_dump() for row in rows]}
