"""Resolve places and activities. Six named queries, then matching in Python.

The index is loaded once for a store and kept on the context. Matching uses
``eii_core.text``. No score is computed. A company, owner or person is never
a candidate.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Protocol, cast

from eii_core.reasons import reason
from eii_core.shapes import (
    GeometryTextError,
    Point,
    PreparedPolygon,
    decode_geometry,
    exact_point,
)
from eii_core.text import normalise
from eii_product.store.protocol import NormalValue, QueryResult
from eii_product.store.registry import Inventory
from eii_product.tools.withdrawn_places import SEARCH_REPLACEMENTS, WITHDRAWN_PLACES

GAZETTEER_QUERY = "resolve_gazetteer"
DISTRICT_QUERY = "resolve_district"
ZONE_QUERY = "resolve_zone"
MUNICIPALITY_QUERY = "resolve_municipality"
GRAPH_NODE_QUERY = "resolve_graph_node"
GRAPH_EDGE_QUERY = "resolve_graph_edge"
QUERY_NAMES = (
    GAZETTEER_QUERY,
    DISTRICT_QUERY,
    ZONE_QUERY,
    MUNICIPALITY_QUERY,
    GRAPH_NODE_QUERY,
    GRAPH_EDGE_QUERY,
)
TOOL_KEY = "resolve"
INVALID_ARGUMENT = "INVALID_ARGUMENT"
UNMAPPABLE = "UNMAPPABLE"
_TEXT_LIMIT = 200
_CANDIDATE_CAP = 5
_REQUEST_KEYS = frozenset({"text", "lang", "kind"})
_LANGS = frozenset({"en", "ar"})
_KINDS = frozenset({"place", "activity", "both"})
_CANDIDATE_KINDS = frozenset({"place", "activity"})
_SOURCES = frozenset({"gazetteer", "activity_spine"})
_MATCHES = frozenset({"exact", "normalised"})
_ADMINISTRATIVE = frozenset({"municipality", "zone", "district"})
_PLACE_KINDS = _ADMINISTRATIVE | {"landmark", "building", "station", "place", "gateway"}
_EN_MUNICIPALITY_WORD = normalise("Municipality")
_AR_MUNICIPALITY_WORD = normalise("بلدية")
_WITHIN_FIELDS = frozenset({"label_en", "label_ar", "source_id"})
_COMMON_FIELDS = frozenset(
    {"kind", "key", "label_en", "label_ar", "source", "match", "source_id"}
)
_PLACE_FIELDS = _COMMON_FIELDS | {"place_kind", "within"}
_ACTIVITY_FIELDS = _COMMON_FIELDS | frozenset(
    {"commerce_code", "isic_class", "place_category", "not_mappable"}
)
_REGISTER_PREFIX = "register:"
_BARE_DIGITS = re.compile(r"[0-9]{8}\Z|[0-9]{11}\Z")
_NUMERAL_CATEGORIES = frozenset({"Nd", "Nl", "No"})
_IDENTIFIER_FIELDS = {
    "place": frozenset({"key", "source_id"}),
    "activity": frozenset(
        {"key", "commerce_code", "isic_class", "place_category", "source_id"}
    ),
}


class ArgumentError(ValueError):
    """The closed request was refused. The message is INVALID_ARGUMENT."""


class PayloadError(ValueError):
    """The payload is outside the closed model."""


class DataRefusal(PayloadError):
    """A malformed released row withholds an outcome; it is not a user fault."""


class _Fetcher(Protocol):
    """The store method this tool calls."""

    release_id: str

    def fetch(self, query: object, params: Mapping[str, object]) -> QueryResult:
        """Run one inventory query."""


@dataclass(frozen=True)
class _Place:
    key: str
    kind: str
    name_en: str
    name_ar: str
    aliases: tuple[str, ...]
    longitude: Decimal | int | None
    latitude: Decimal | int | None
    cell: int | None
    source_id: str


@dataclass(frozen=True)
class _Activity:
    key: str
    code: str
    label_en: str
    label_ar: str
    isic_class: str
    place_category: str
    not_mappable: bool
    source_id: str


@dataclass(frozen=True)
class _Border:
    key: str
    name_en: str
    name_ar: str
    source_id: str
    polygon: PreparedPolygon


@dataclass(frozen=True)
class ResolveIndex:
    """Rows, prepared outlines and on-land points for one store."""

    places: tuple[_Place, ...]
    activities: tuple[_Activity, ...]
    districts: tuple[_Border, ...]
    zones: tuple[tuple[str, str, str], ...]
    municipalities: tuple[_Border, ...]
    points: Mapping[str, Point]


@dataclass(frozen=True)
class _Parsed:
    text: str
    lang: str
    kind: str


@dataclass(frozen=True)
class ResolveResult:
    """The tool result. It follows the base's tool result and holds no fact."""

    tool: str
    status: str
    reason: str | None
    release_id: str
    payload: Mapping[str, object] | None


class ResolveContext:
    """The inventory, and one index per store object."""

    def __init__(self, inventory: Inventory) -> None:
        """Keep the inventory. Indexes are filled on the first read of a store."""
        from threading import Lock

        self._lock = Lock()
        self.inventory = inventory
        self._indexes: dict[int, ResolveIndex] = {}

    def index_for(self, store: object) -> ResolveIndex:
        """Return the index already read for this store, or read it once."""
        with self._lock:
            key = id(store)
            found = self._indexes.get(key)
            if found is None:
                found = load_index(store, self.inventory)
                self._indexes[key] = found
            return found


def load_index(store: object, inventory: Inventory) -> ResolveIndex:
    """Read the six tables through named queries. Matching does not read again."""
    places = _replace_withdrawn(_places(_fetch(store, inventory, GAZETTEER_QUERY)))
    districts = _borders(_fetch(store, inventory, DISTRICT_QUERY), "district_key")
    zones = _names(_fetch(store, inventory, ZONE_QUERY))
    municipalities = _borders(
        _fetch(store, inventory, MUNICIPALITY_QUERY), "municipality_code"
    )
    nodes = _records(_fetch(store, inventory, GRAPH_NODE_QUERY))
    edges = _records(_fetch(store, inventory, GRAPH_EDGE_QUERY))
    return ResolveIndex(
        places,
        _activities(nodes, edges),
        districts,
        zones,
        municipalities,
        _land_points(places, municipalities),
    )


def resolve(
    store: object, request: Mapping[str, object], context: ResolveContext
) -> ResolveResult:
    """Match one closed request. A bad request reads nothing."""
    release_id = cast(_Fetcher, store).release_id
    try:
        parsed = parse_request(request)
    except ArgumentError:
        return _status(release_id, INVALID_ARGUMENT, None)
    try:
        index = context.index_for(store)
    except PayloadError as error:
        return ResolveResult(TOOL_KEY, "NO_DATA", reason(error), release_id, None)
    try:
        return _matched(release_id, parsed, index)
    except DataRefusal as error:
        return ResolveResult(TOOL_KEY, "NO_DATA", reason(error), release_id, None)
    except PayloadError as error:
        return ResolveResult(
            TOOL_KEY, INVALID_ARGUMENT, reason(error), release_id, None
        )


def parse_request(request: Mapping[str, object]) -> _Parsed:
    """Accept exactly text, lang and kind. Nothing else is read."""
    if set(request) != _REQUEST_KEYS:
        raise ArgumentError(INVALID_ARGUMENT)
    text = request["text"]
    lang = request["lang"]
    kind = request["kind"]
    if type(text) is not str or not 1 <= len(text) <= _TEXT_LIMIT:
        raise ArgumentError(INVALID_ARGUMENT)
    if type(lang) is not str or lang not in _LANGS:
        raise ArgumentError(INVALID_ARGUMENT)
    if type(kind) is not str or kind not in _KINDS:
        raise ArgumentError(INVALID_ARGUMENT)
    return _Parsed(text, lang, kind)


def _has_label_digit(label_en: str, label_ar: str) -> bool:
    return any(ch.isdigit() for label in (label_en, label_ar) for ch in label)


def require_candidate(candidate: Mapping[str, object]) -> None:
    """Refuse a numeral outside an identifier, an unknown or non-string field,
    a foreign source or a register key."""
    kind = candidate.get("kind")
    if kind == "place":
        allowed = _PLACE_FIELDS
    elif kind == "activity":
        allowed = _ACTIVITY_FIELDS
    else:
        raise PayloadError(INVALID_ARGUMENT)
    if set(candidate) != allowed:
        raise PayloadError(INVALID_ARGUMENT)
    _string(candidate, "kind", _CANDIDATE_KINDS)
    _string(candidate, "source", _SOURCES)
    _string(candidate, "match", _MATCHES)
    _string(candidate, "source_id", None)
    key = _string(candidate, "key", None)
    if key.startswith(_REGISTER_PREFIX) or _BARE_DIGITS.fullmatch(key) is not None:
        raise PayloadError(INVALID_ARGUMENT)
    label_en = _string(candidate, "label_en", None)
    label_ar = _string(candidate, "label_ar", None)
    if _has_label_digit(label_en, label_ar):
        raise PayloadError(INVALID_ARGUMENT)
    if kind == "place":
        _string(candidate, "place_kind", _PLACE_KINDS)
        if candidate["within"] is not None:
            _require_within(candidate["within"])
    else:
        _string(candidate, "commerce_code", None)
        _string(candidate, "isic_class", None)
        _string(candidate, "place_category", None)
        if type(candidate["not_mappable"]) is not bool:
            raise PayloadError(INVALID_ARGUMENT)
    identifiers = _IDENTIFIER_FIELDS[kind]
    for name, value in candidate.items():
        if name not in identifiers and type(value) is str and _has_numeral(value):
            raise PayloadError("candidate_numeral")


def _require_within(value: object) -> None:
    if not isinstance(value, Mapping) or set(value) != _WITHIN_FIELDS:
        raise PayloadError(INVALID_ARGUMENT)
    en = _string(value, "label_en", None)
    ar = _string(value, "label_ar", None)
    if not _string(value, "source_id", None).strip() or not _usable_name(en, ar):
        raise PayloadError(INVALID_ARGUMENT)


def _usable_name(en: str, ar: str) -> bool:
    return bool(en.strip() or ar.strip()) and not (_has_numeral(en) or _has_numeral(ar))


def _has_numeral(value: str) -> bool:
    return any(unicodedata.category(char) in _NUMERAL_CATEGORIES for char in value)


def require_payload(payload: Mapping[str, object]) -> None:
    """The payload is candidates only. Facts are not a field of this result."""
    if set(payload) != {"candidates"}:
        raise PayloadError(INVALID_ARGUMENT)
    candidates = payload["candidates"]
    if type(candidates) is not list:
        raise PayloadError(INVALID_ARGUMENT)
    if len(candidates) > _CANDIDATE_CAP:
        raise PayloadError(INVALID_ARGUMENT)
    for candidate in candidates:
        if not isinstance(candidate, Mapping):
            raise PayloadError(INVALID_ARGUMENT)
        require_candidate(candidate)


def _matched(release_id: str, parsed: _Parsed, index: ResolveIndex) -> ResolveResult:
    found = _collect(parsed, index)
    if not found:
        return _status(release_id, "NO_DATA", None)
    inside: list[dict[str, object]] = []
    outside = False
    for candidate, located in found:
        if located is False:
            outside = True
            continue
        if located is None:
            continue
        inside.append(candidate)
    if not inside:
        status = "OUT_OF_SCOPE" if outside else "NO_DATA"
        return ResolveResult(
            TOOL_KEY,
            status,
            "outside_land" if outside else "coordinate_missing",
            release_id,
            None,
        )
    inside = _prefer_named_places(inside, parsed.text, index)
    distinct = _distinct_places(inside, index)
    rows = _rows_by_shown_names(index.places)
    offered = sorted(
        distinct, key=lambda candidate: _rank(candidate, parsed.text, rows)
    )[:_CANDIDATE_CAP]
    _locate_namesakes(offered, index)
    payload: dict[str, object] = {"candidates": offered}
    require_payload(payload)
    return _status(release_id, "OK", payload)


def _names_of(candidate: Mapping[str, object]) -> tuple[str, str]:
    return normalise(cast(str, candidate["label_en"]).strip()), normalise(
        cast(str, candidate["label_ar"]).strip()
    )


def _same_name(left: tuple[str, str], right: tuple[str, str]) -> bool:
    return any(
        a.strip() == b.strip() and a.strip() for a, b in zip(left, right, strict=True)
    )


def _distinct_places(
    candidates: list[dict[str, object]], index: ResolveIndex
) -> list[dict[str, object]]:
    first: dict[tuple[str, str, str, Point], dict[str, object]] = {}
    activities = []
    for candidate in candidates:
        if candidate["kind"] == "activity":
            activities.append(candidate)
            continue
        key = cast(str, candidate["key"])
        identity = (
            *_names_of(candidate),
            cast(str, candidate["place_kind"]),
            index.points[key],
        )
        previous = first.get(identity)
        if previous is None or key < cast(str, previous["key"]):
            first[identity] = candidate
    return [*first.values(), *activities]


def _locate_namesakes(offered: list[dict[str, object]], index: ResolveIndex) -> None:
    places = [(c, _names_of(c)) for c in offered if c["kind"] == "place"]
    for candidate, names in places:
        if candidate["place_kind"] in _ADMINISTRATIVE:
            continue
        if not any(
            other is not candidate and _same_name(names, pair) for other, pair in places
        ):
            continue
        point = index.points[cast(str, candidate["key"])]
        candidate["within"] = _within(point, names, index)


def _within(
    point: Point, names: tuple[str, str], index: ResolveIndex
) -> dict[str, str] | None:
    # Both queries are in key order. If the first holding district has no
    # useful name, try the municipality, never a different district.
    for borders in (index.districts, index.municipalities):
        area = next((b for b in borders if b.polygon.holds(point)), None)
        if area is None or not _usable_name(area.name_en, area.name_ar):
            continue
        if _same_name(names, (normalise(area.name_en), normalise(area.name_ar))):
            continue
        return {
            "label_en": area.name_en,
            "label_ar": area.name_ar,
            "source_id": area.source_id,
        }
    return None


def _prefer_named_places(
    candidates: list[dict[str, object]], text: str, index: ResolveIndex
) -> list[dict[str, object]]:
    # Decision 0256: only offerable name matches take precedence, before the cap.
    keys = {
        candidate["key"] for candidate in candidates if candidate["kind"] == "place"
    }
    named = {
        place.key: place
        for place in index.places
        if place.key in keys
        and place.source_id != "gis_landmarks"
        and place.key.startswith(("landmark:", "building:", "district:"))
        and _best(text, (place.name_en, place.name_ar)) is not None
    }
    if not named:
        return candidates
    reviewed_points = {
        (place.longitude, place.latitude)
        for key, place in named.items()
        if key.startswith(("landmark:", "building:"))
    }
    return [
        candidate
        for candidate in candidates
        if candidate["kind"] != "place"
        or (
            candidate["source_id"] != "gis_landmarks"
            and not (
                (place := named.get(cast(str, candidate["key"]))) is not None
                and place.key.startswith("district:")
                and (place.longitude, place.latitude) in reviewed_points
            )
        )
    ]


def _collect(
    parsed: _Parsed, index: ResolveIndex
) -> list[tuple[dict[str, object], bool | None]]:
    found: list[tuple[dict[str, object], bool | None]] = []
    if parsed.kind in {"place", "both"}:
        for place in index.places:
            match = _best(parsed.text, (place.name_en, place.name_ar, *place.aliases))
            if match is None and _municipality_short_met(parsed.text, place):
                match = "normalised"
            if match is None or _has_label_digit(place.name_en, place.name_ar):
                continue
            if not (place.name_en.strip() or place.name_ar.strip()):
                continue
            located = (
                None
                if place.latitude is None or place.longitude is None
                else place.key in index.points
            )
            found.append((_place_candidate(place, match), located))
    if parsed.kind in {"activity", "both"}:
        for activity in index.activities:
            match = _best(parsed.text, (activity.label_en, activity.label_ar))
            if match is None or _has_label_digit(activity.label_en, activity.label_ar):
                continue
            found.append((_activity_candidate(activity, match), True))
    return found


def _place_candidate(place: _Place, match: str) -> dict[str, object]:
    return {
        "kind": "place",
        "key": place.key,
        "place_kind": place.kind,
        "within": None,
        "label_en": place.name_en,
        "label_ar": place.name_ar,
        "source": "gazetteer",
        "match": match,
        "source_id": place.source_id,
    }


def _activity_candidate(activity: _Activity, match: str) -> dict[str, object]:
    return {
        "kind": "activity",
        "key": activity.key,
        "label_en": activity.label_en,
        "label_ar": activity.label_ar,
        "source": "activity_spine",
        "match": match,
        "commerce_code": activity.code,
        "isic_class": activity.isic_class,
        "place_category": activity.place_category,
        "not_mappable": activity.not_mappable,
        "source_id": activity.source_id,
    }


def _best(text: str, labels: tuple[str, ...]) -> str | None:
    text = text.strip()
    if not text:
        return None
    found: str | None = None
    exact = unicodedata.normalize("NFC", text)
    folded = normalise(text)
    for label in labels:
        label = label.strip()
        if label == "":
            continue
        if unicodedata.normalize("NFC", label) == exact:
            return "exact"
        if found is None and normalise(label) == folded:
            found = "normalised"
    return found


def _folded_words(text: str) -> tuple[str, ...]:
    return tuple(normalise(text).split())


def _short_remainder(
    words: tuple[str, ...], kind_word: str, *, last: bool
) -> tuple[str, ...] | None:
    if len(words) < 2:
        return None
    if last:
        if words[-1] != kind_word:
            return None
        rest = words[:-1]
    else:
        if words[0] != kind_word:
            return None
        rest = words[1:]
    return rest or None


def _municipality_short_met(text: str, place: _Place) -> bool:
    if place.kind != "municipality":
        return False
    query = _folded_words(text)
    if not query:
        return False
    english = _short_remainder(
        _folded_words(place.name_en), _EN_MUNICIPALITY_WORD, last=True
    )
    arabic = _short_remainder(
        _folded_words(place.name_ar), _AR_MUNICIPALITY_WORD, last=False
    )
    return query == english or query == arabic


def _rows_by_shown_names(
    places: tuple[_Place, ...],
) -> dict[tuple[str, str, str], _Place]:
    """Index each place by the key and names of that very row."""
    return {(place.key, place.name_en, place.name_ar): place for place in places}


def _whole_name_met(
    text: str,
    candidate: Mapping[str, object],
    rows: Mapping[tuple[str, str, str], _Place],
) -> bool:
    label_en = cast(str, candidate["label_en"])
    label_ar = cast(str, candidate["label_ar"])
    if candidate["kind"] == "place":
        key = candidate["key"]
        if type(key) is not str:
            raise PayloadError(INVALID_ARGUMENT)
        place = rows.get((key, label_en, label_ar))
        labels: tuple[str, ...] = (
            (label_en, label_ar)
            if place is None
            else (place.name_en, place.name_ar, *place.aliases)
        )
    else:
        labels = (label_en, label_ar)
    return _best(text, labels) is not None


def _rank(
    candidate: Mapping[str, object],
    text: str,
    rows: Mapping[tuple[str, str, str], _Place],
) -> tuple[int, int, int, str]:
    match = 0 if candidate["match"] == "exact" else 1
    whole = 0 if _whole_name_met(text, candidate, rows) else 1
    kind = 0 if candidate["kind"] == "place" else 1
    key = candidate["key"]
    if type(key) is not str:
        raise PayloadError(INVALID_ARGUMENT)
    return (match, whole, kind, key)


def _land_points(
    places: tuple[_Place, ...], municipalities: tuple[_Border, ...]
) -> dict[str, Point]:
    # Land membership is independent of the query. Withdrawn aliases have
    # their replacement's key and point.
    points: dict[str, Point] = {}
    for place in places:
        if place.latitude is None or place.longitude is None:
            continue
        try:
            point = exact_point(place.latitude, place.longitude)
        except (TypeError, ValueError) as error:
            raise DataRefusal(reason(error, "coordinate_range")) from None
        if any(area.polygon.holds(point) for area in municipalities):
            points[place.key] = point
    return points


def _places(result: QueryResult) -> tuple[_Place, ...]:
    rows: list[_Place] = []
    for record in _records(result):
        key = _cell_text(record.get("place_key"))
        if key is None:
            raise DataRefusal("candidate_key_missing")
        kind = _cell_text(record.get("kind"))
        if kind is None or kind not in _PLACE_KINDS:
            raise DataRefusal(INVALID_ARGUMENT)
        longitude = _coordinate(record.get("lon"))
        latitude = _coordinate(record.get("lat"))
        cell = record.get("cell")
        rows.append(
            _Place(
                key,
                kind,
                _cell_text(record.get("name_en")) or "",
                _cell_text(record.get("name_ar")) or "",
                _aliases(record.get("aliases")),
                longitude,
                latitude,
                cell if type(cell) is int else None,
                _cell_text(record.get("source_id")) or "",
            )
        )
    return tuple(rows)


def _replace_withdrawn(places: tuple[_Place, ...]) -> tuple[_Place, ...]:
    """Keep withdrawn names on their released replacements, for search only."""
    by_key = {place.key: place for place in places}
    search_aliases = {
        target: (place.name_en, place.name_ar, *place.aliases)
        for place in places
        if (target := SEARCH_REPLACEMENTS.get(place.key)) is not None
    }
    kept: list[_Place] = []
    for place in places:
        if place.key in SEARCH_REPLACEMENTS:
            continue
        if place.key in search_aliases:
            place = replace(place, aliases=(*place.aliases, *search_aliases[place.key]))
        replacement_key = WITHDRAWN_PLACES.get(place.key)
        if replacement_key is None:
            kept.append(place)
        elif (replacement := by_key.get(replacement_key)) is not None:
            kept.append(
                replace(
                    replacement,
                    name_en=place.name_en,
                    name_ar=place.name_ar,
                    aliases=place.aliases,
                )
            )
    return tuple(kept)


def _activities(
    nodes: tuple[dict[str, NormalValue], ...],
    edges: tuple[dict[str, NormalValue], ...],
) -> tuple[_Activity, ...]:
    by_id = {
        text: node
        for node in nodes
        if (text := _cell_text(node.get("node_id"))) is not None
    }
    classified: dict[str, str] = {}
    listed: dict[str, list[str]] = {}
    for edge in edges:
        edge_type = _cell_text(edge.get("edge_type"))
        origin = _cell_text(edge.get("from_node_id"))
        target = _cell_text(edge.get("to_node_id"))
        if origin is None or target is None or edge_type is None:
            continue
        if edge_type == "classified_as":
            classified[origin] = target
        elif edge_type == "listed_as":
            listed.setdefault(origin, []).append(target)
    found: list[_Activity] = []
    for node in nodes:
        if _cell_text(node.get("node_type")) != "activity":
            continue
        key = _cell_text(node.get("node_id"))
        code = _cell_text(node.get("code"))
        if key is None or code is None:
            raise DataRefusal("candidate_code_missing")
        class_node = by_id.get(classified.get(key, ""))
        class_code = (
            "" if class_node is None else (_cell_text(class_node.get("code")) or "")
        )
        not_mappable = class_code == UNMAPPABLE or class_node is None
        category = ""
        if not not_mappable:
            category = _category(listed.get(classified.get(key, ""), ()), by_id)
        found.append(
            _Activity(
                key,
                code,
                _cell_text(node.get("label_en")) or "",
                _cell_text(node.get("label_ar")) or "",
                "" if not_mappable else class_code,
                category,
                not_mappable,
                _cell_text(node.get("source_id")) or "",
            )
        )
    return tuple(found)


def _category(
    targets: tuple[str, ...] | list[str], by_id: Mapping[str, Mapping[str, NormalValue]]
) -> str:
    codes: list[str] = []
    for target in targets:
        node = by_id.get(target)
        if node is None or _cell_text(node.get("node_type")) != "place_category":
            continue
        code = _cell_text(node.get("code"))
        if code is not None:
            codes.append(code)
    if not codes:
        return ""
    return sorted(codes)[0]


def _borders(result: QueryResult, key: str) -> tuple[_Border, ...]:
    borders: list[_Border] = []
    for record in _records(result):
        text = record.get("geometry")
        if type(text) is not str:
            raise DataRefusal("geometry_refused")
        try:
            polygons = decode_geometry(text)
        except GeometryTextError as error:
            raise DataRefusal(reason(error, "geometry_refused")) from None
        for polygon in polygons:
            borders.append(
                _Border(
                    _cell_text(record.get(key)) or "",
                    _cell_text(record.get("name_en")) or "",
                    _cell_text(record.get("name_ar")) or "",
                    _cell_text(record.get("source_id")) or "",
                    PreparedPolygon(polygon),
                )
            )
    return tuple(borders)


def _names(result: QueryResult) -> tuple[tuple[str, str, str], ...]:
    rows: list[tuple[str, str, str]] = []
    for record in _records(result):
        values = tuple(record.values())
        if len(values) < 3:
            continue
        texts = tuple(_cell_text(value) or "" for value in values[:3])
        rows.append((texts[0], texts[1], texts[2]))
    return tuple(rows)


def _aliases(value: NormalValue) -> tuple[str, ...]:
    if type(value) is not str or value == "":
        return ()
    return tuple(part.strip() for part in value.split(";") if part.strip() != "")


def _coordinate(value: NormalValue) -> Decimal | int | None:
    if type(value) is int or type(value) is Decimal:
        return value
    if value is not None:
        raise DataRefusal("coordinate_invalid")
    return None


def _cell_text(value: object) -> str | None:
    if type(value) is str:
        return value
    return None


def _string(
    candidate: Mapping[str, object], name: str, allowed: frozenset[str] | None
) -> str:
    value = candidate[name]
    if type(value) is not str:
        raise PayloadError(INVALID_ARGUMENT)
    if allowed is not None and value not in allowed:
        raise PayloadError(INVALID_ARGUMENT)
    return value


def _records(result: QueryResult) -> tuple[dict[str, NormalValue], ...]:
    return tuple(dict(zip(result.columns, row, strict=True)) for row in result.rows)


def _fetch(store: object, inventory: Inventory, name: str) -> QueryResult:
    return cast(_Fetcher, store).fetch(inventory.lookup(name), {})


def _status(
    release_id: str, status: str, payload: Mapping[str, object] | None
) -> ResolveResult:
    return ResolveResult(TOOL_KEY, status, None, release_id, payload)
