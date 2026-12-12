"""Application-owned offline structured address lookup; no transport or writer.

The keyed provider's existing BE-136 route is separate. This national-centre
reader accepts exactly the published zone, street and building strings.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import date
from decimal import Decimal
from typing import Literal, Protocol

from fastapi import APIRouter, HTTPException

_NUMBER = re.compile(r"[0-9]{1,7}")
_HASH = re.compile(r"[a-f0-9]{64}")
METHOD = "structured-address-v1"
SOURCE_URL = (
    "https://services.gisqatar.org.qa/server/rest/services/Vector/QARS/MapServer"
)


class AddressRefusal(ValueError):
    """Fixed reason; never echo a typed address or a result."""


def _validate_terms_read_on(value: object) -> None:
    if not isinstance(value, str):
        raise AddressRefusal("release_lineage_refused")
    if value == "pending":
        return
    if re.fullmatch(r"\A\d{4}-\d{2}-\d{2}\Z", value) is None:
        raise AddressRefusal("release_lineage_refused")
    try:
        date.fromisoformat(value)
    except ValueError:
        raise AddressRefusal("release_lineage_refused") from None


@dataclass(frozen=True)
class AddressQuery:
    zone: str
    street: str
    building: str

    def __post_init__(self) -> None:
        for value in (self.zone, self.street, self.building):
            if not isinstance(value, str) or _NUMBER.fullmatch(value) is None:
                raise AddressRefusal("field_value_refused")

    @classmethod
    def parse(cls, body: object) -> AddressQuery:
        if not isinstance(body, dict):
            raise AddressRefusal("fields_refused")
        if "text" in body:
            raise AddressRefusal("free_text_refused")
        if set(body) != {"zone", "street", "building"}:
            raise AddressRefusal("fields_refused")
        return cls(body["zone"], body["street"], body["building"])


@dataclass(frozen=True)
class AddressRow:
    feature_key: str
    zone_number: str
    street_number: str
    building_number: str
    building_subtype: str | None
    lon: Decimal
    lat: Decimal
    source_id: str
    source_sha256: str
    retrieved_on: str
    licence_basis: str
    decision_record: str
    publisher: str
    terms_words: str
    source_url: str = SOURCE_URL
    licence_id: str = ""
    terms_read_on: str = "pending"

    def __post_init__(self) -> None:
        AddressQuery(self.zone_number, self.street_number, self.building_number)
        try:
            date.fromisoformat(self.retrieved_on)
        except (ValueError, TypeError):
            raise AddressRefusal("release_lineage_refused") from None
        _validate_terms_read_on(self.terms_read_on)
        if any(
            not isinstance(value, str)
            for value in (
                self.feature_key,
                self.source_id,
                self.source_sha256,
                self.licence_basis,
                self.decision_record,
                self.publisher,
                self.terms_words,
                self.source_url,
                self.licence_id,
            )
        ):
            raise AddressRefusal("release_lineage_refused")
        if self.source_url != SOURCE_URL:
            raise AddressRefusal("release_lineage_refused")
        if self.building_subtype is not None and (
            not isinstance(self.building_subtype, str)
            or _NUMBER.fullmatch(self.building_subtype) is None
        ):
            raise AddressRefusal("release_row_refused")
        if (
            not self.feature_key.startswith("fea-")
            or self.source_id != "gis_address"
            or _HASH.fullmatch(self.source_sha256) is None
            or self.licence_basis != "owner_decision"
            or self.decision_record != "0026"
            or not self.publisher
            or not self.terms_words
        ):
            raise AddressRefusal("release_lineage_refused")
        if (
            not isinstance(self.lon, Decimal)
            or not isinstance(self.lat, Decimal)
            or not self.lon.is_finite()
            or not self.lat.is_finite()
            or not -180 <= self.lon <= 180
            or not -90 <= self.lat <= 90
        ):
            raise AddressRefusal("release_point_refused")


@dataclass(frozen=True)
class AddressResult:
    status: Literal["found", "ambiguous", "not-found", "missing-source"]
    candidates: tuple[AddressRow, ...] = ()
    truncated: bool = False
    method_version: str = METHOD
    release_table: str = "pub_address_point"


class Search(Protocol):
    def search(self, query: AddressQuery) -> AddressResult: ...


def _result(rows: Sequence[AddressRow]) -> AddressResult:
    ordered = sorted(rows, key=lambda row: row.feature_key)
    if len({row.feature_key for row in ordered}) != len(ordered):
        raise AddressRefusal("duplicate_feature_key")
    status: Literal["found", "ambiguous", "not-found"] = (
        "not-found" if not ordered else "found" if len(ordered) == 1 else "ambiguous"
    )
    return AddressResult(status, tuple(ordered[:5]), len(ordered) > 5)


class AddressIndex:
    """Index only released Public rows; queries/results are never retained."""

    def __init__(self, rows: Sequence[AddressRow] | None) -> None:
        self.missing = rows is None
        groups: dict[tuple[str, str, str], list[AddressRow]] = {}
        seen: set[str] = set()
        for row in rows or ():
            if row.feature_key in seen:
                raise AddressRefusal("duplicate_feature_key")
            seen.add(row.feature_key)
            groups.setdefault(
                (row.zone_number, row.street_number, row.building_number), []
            ).append(row)
        self._rows = {
            key: tuple(sorted(group, key=lambda row: row.feature_key))
            for key, group in groups.items()
        }

    def search(self, query: AddressQuery) -> AddressResult:
        if self.missing:
            return AddressResult("missing-source")
        return _result(self._rows.get((query.zone, query.street, query.building), ()))


_COLUMNS = "feature_key, zone_number, street_number, building_number, building_subtype, lon, lat"
_POSTGRES = f"SELECT {_COLUMNS} FROM app.pub_address_point WHERE zone_number = %s AND street_number = %s AND building_number = %s ORDER BY feature_key LIMIT 6"
_EMBEDDED = f"SELECT {_COLUMNS} FROM app.pub_address_point WHERE zone_number = ? AND street_number = ? AND building_number = ? ORDER BY feature_key LIMIT 6"
INDEX_DDL = "CREATE INDEX pub_address_point_structured ON app.pub_address_point (zone_number, street_number, building_number, feature_key)"


def prepare_read(engine: str, query: AddressQuery) -> tuple[str, tuple[str, str, str]]:
    if engine not in {"postgres", "embedded"}:
        raise AddressRefusal("engine_refused")
    return (_POSTGRES if engine == "postgres" else _EMBEDDED), (
        query.zone,
        query.street,
        query.building,
    )


class Reader(Protocol):
    def __call__(
        self, sql: str, values: tuple[str, str, str]
    ) -> Sequence[Sequence[object]]: ...


@dataclass(frozen=True)
class StoredAddressSearch:
    """Same fixed bounded read in both stores, with selected release lineage."""

    engine: str
    read: Reader
    lineage: Mapping[str, str] | None

    def search(self, query: AddressQuery) -> AddressResult:
        if self.lineage is None:
            return AddressResult("missing-source")
        expected = {
            "source_id",
            "source_sha256",
            "retrieved_on",
            "licence_basis",
            "decision_record",
            "publisher",
            "terms_words",
        }
        if set(self.lineage) not in (expected, expected | {"terms_read_on"}):
            raise AddressRefusal("release_lineage_refused")
        terms_read_on = self.lineage.get("terms_read_on", "pending")
        _validate_terms_read_on(terms_read_on)
        sql, bound = prepare_read(self.engine, query)
        values = self.read(sql, bound)
        if len(values) > 6:
            raise AddressRefusal("store_bound_refused")
        rows = []
        for value in values:
            if (
                len(value) != 7
                or any(not isinstance(v, str) for v in value[:4])
                or (value[4] is not None and not isinstance(value[4], str))
            ):
                raise AddressRefusal("release_row_refused")
            # Closed positional conversion; no source attributes outside the release schema.
            row = AddressRow(
                str(value[0]),
                str(value[1]),
                str(value[2]),
                str(value[3]),
                str(value[4]) if value[4] is not None else None,
                Decimal(str(value[5])),
                Decimal(str(value[6])),
                **self.lineage,
            )
            if (row.zone_number, row.street_number, row.building_number) != bound:
                raise AddressRefusal("store_result_refused")
            rows.append(row)
        return _result(rows)


def address_router(search: Search) -> APIRouter:
    router = APIRouter()

    @router.post("/api/address-search/structured")
    def structured(body: dict[str, object]) -> dict[str, object]:
        try:
            result = search.search(AddressQuery.parse(body))
        except AddressRefusal as error:
            raise HTTPException(status_code=422, detail=str(error)) from None
        return asdict(result)

    return router
