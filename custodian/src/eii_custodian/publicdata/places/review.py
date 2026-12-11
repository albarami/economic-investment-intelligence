"""Loaders for the committed review files and their uncommitted cache copies."""

from __future__ import annotations

import csv
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

import yaml

from eii_custodian.publicdata.places import PlacesError

VERIFIED_COLUMNS = (
    "place_id",
    "check_date",
    "reviewer_role",
    "verification_link",
    "status",
    "verification_source",
)
ATTRIBUTION_COLUMNS = ("dataset_token", "licence")
CATEGORY_COLUMNS = ("basic_category", "category_class")
GAZETTEER_KEYS = (
    "place_key",
    "kind",
    "name_en",
    "name_ar",
    "aliases",
    "source_id",
    "record_ref",
    "arabic_review",
)
AREA_KEYS = ("place_key", "mode", "cutoff_minutes", "source_id", "record_ref")
STATUSES = frozenset({"verified_open", "closed_or_moved", "not_found", "duplicate"})
ACCEPTED_SOURCES = frozenset(
    {"tenant_directory", "official_website", "public_authority"}
)
REFUSED_SOURCES = frozenset(
    {"review_site", "delivery_platform", "booking_platform", "map_search"}
)
CATEGORY_CLASSES = frozenset(
    {"restaurant", "italian_restaurant", "food_service", "other"}
)
DISTRICT_SOURCE = "bnd_hdx.district"
_CHECK_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@dataclass(frozen=True)
class Verification:
    """One pub_place_verification row."""

    place_id: str
    check_date: str
    reviewer_role: str
    verification_link: str
    status: str
    source_id: str


def load_verified_places(
    committed: Path,
    cache: Path | None,
    known_place_ids: frozenset[str],
    build_date: date,
) -> tuple[str, tuple[Verification, ...]]:
    """Load verification rows. An orphan, a repeated date or a bad status refuses."""
    path, origin = _choose(committed, cache)
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None or tuple(reader.fieldnames) != VERIFIED_COLUMNS:
            raise PlacesError("verified_header")
        raw = [
            item
            for item in reader
            if any((value or "").strip() for value in item.values())
        ]
    rows = tuple(_verification(item, known_place_ids, build_date) for item in raw)
    _refuse_same_date(rows)
    return origin, rows


def load_attribution(
    committed: Path, cache: Path | None
) -> tuple[str, tuple[tuple[str, str], ...]]:
    """Load the dataset-token attribution table."""
    path, origin = _choose(committed, cache)
    rows = _csv(path, ATTRIBUTION_COLUMNS, "attribution_header")
    found: list[tuple[str, str]] = []
    seen: set[str] = set()
    for item in rows:
        token = item["dataset_token"].strip()
        licence = item["licence"].strip()
        if token == "" or licence == "":
            raise PlacesError("attribution_row")
        if token in seen:
            raise PlacesError("duplicate_token")
        seen.add(token)
        found.append((token, licence))
    return origin, tuple(found)


def load_categories(
    committed: Path, cache: Path | None
) -> tuple[str, tuple[tuple[str, str], ...]]:
    """Load the category class table. An unknown class refuses the file."""
    path, origin = _choose(committed, cache)
    rows = _csv(path, CATEGORY_COLUMNS, "category_header")
    found: list[tuple[str, str]] = []
    seen: set[str] = set()
    for item in rows:
        label = item["basic_category"].strip()
        kind = item["category_class"].strip()
        if label == "":
            raise PlacesError("category_row")
        if kind not in CATEGORY_CLASSES:
            raise PlacesError("unknown_category_class")
        if label in seen:
            raise PlacesError("duplicate_category")
        seen.add(label)
        found.append((label, kind))
    return origin, tuple(found)


def load_showcase_areas(
    committed: Path,
    cache: Path | None,
    *,
    gazetteer: Sequence[Mapping[str, object]] | None = None,
) -> tuple[str, tuple[Mapping[str, object], ...]]:
    """Load showcase area definitions. An empty list is the committed header."""
    path, origin = _choose(committed, cache)
    rows = _yaml_list(path)
    checked = tuple(_area(item) for item in rows)
    seen: set[str] = set()
    for row in checked:
        key = str(row["place_key"])
        if key in seen:
            raise PlacesError("showcase_area_duplicate")
        seen.add(key)
        if gazetteer is not None and not any(
            all(
                row[name] == pin.get(name)
                for name in ("place_key", "source_id", "record_key")
            )
            for pin in gazetteer
        ):
            raise PlacesError("showcase_area_gazetteer_mismatch")
    return origin, checked


def load_showcase_gazetteer(
    committed: Path, cache: Path | None
) -> tuple[str, tuple[Mapping[str, object], ...]]:
    """Load showcase gazetteer keys. Null source keys stay null."""
    path, origin = _choose(committed, cache)
    return origin, tuple(_keys(item, GAZETTEER_KEYS) for item in _yaml_list(path))


def load_flagship_candidates(
    committed: Path, cache: Path | None
) -> tuple[str, tuple[Mapping[str, object], ...]]:
    """Load flagship candidate keys. A use value must carry its source."""
    path, origin = _choose(committed, cache)
    found: list[Mapping[str, object]] = []
    for item in _yaml_list(path):
        spec = _without_use(dict(_keys(item, GAZETTEER_KEYS)))
        spec = _checked_use(spec, item)
        found.append(spec)
    return origin, tuple(found)


def accept_verification(
    row: Verification, known_place_ids: frozenset[str], build_date: date
) -> Verification:
    """Apply the loader's per-row checks to one in-memory verification."""
    return _checked(
        _normalised_field(row.place_id),
        _normalised_field(row.check_date),
        _normalised_field(row.reviewer_role),
        _normalised_field(row.verification_link),
        _normalised_field(row.status),
        _normalised_field(row.source_id),
        known_place_ids,
        build_date,
    )


def refuse_same_date(rows: Sequence[Verification]) -> None:
    """Refuse two checks of one place on the same parsed date."""
    _refuse_same_date(rows)


def latest_status(rows: Sequence[Verification]) -> dict[str, Verification]:
    """Keep the latest parsed check date for each place."""
    found: dict[str, Verification] = {}
    for row in rows:
        current = found.get(row.place_id)
        if current is None or _parsed_date(row.check_date) > _parsed_date(
            current.check_date
        ):
            found[row.place_id] = row
    return found


def _choose(committed: Path, cache: Path | None) -> tuple[Path, str]:
    if cache is not None and cache.is_file():
        return cache, "cache"
    return committed, "committed"


def _verification(
    item: Mapping[str, str | None], known: frozenset[str], build_date: date
) -> Verification:
    return _checked(
        _text(item, "place_id"),
        _text(item, "check_date"),
        _text(item, "reviewer_role"),
        _text(item, "verification_link"),
        _text(item, "status"),
        _text(item, "verification_source"),
        known,
        build_date,
    )


def _checked(
    place_id: str,
    check_date: str,
    role: str,
    link: str,
    status: str,
    source: str,
    known: frozenset[str],
    build_date: date,
) -> Verification:
    if place_id not in known:
        raise PlacesError("orphan_place_id")
    parsed = _parsed_date(check_date)
    if parsed > build_date:
        raise PlacesError("bad_check_date")
    if role == "":
        raise PlacesError("missing_role")
    if link == "":
        raise PlacesError("missing_link")
    _require_link(link)
    if status not in STATUSES:
        raise PlacesError("unknown_status")
    if source in REFUSED_SOURCES:
        raise PlacesError("verification_source_refused")
    if source not in ACCEPTED_SOURCES:
        raise PlacesError("verification_source_unknown")
    return Verification(place_id, parsed.isoformat(), role, link, status, source)


def _parsed_date(value: str) -> date:
    if _CHECK_DATE.fullmatch(value) is None:
        raise PlacesError("bad_check_date")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise PlacesError("bad_check_date") from exc


def _require_link(link: str) -> None:
    parts = urlsplit(link)
    if parts.scheme != "https" or not parts.hostname:
        raise PlacesError("link_form")


def _refuse_same_date(rows: Sequence[Verification]) -> None:
    seen: set[tuple[str, str]] = set()
    for row in rows:
        key = (row.place_id, _parsed_date(row.check_date).isoformat())
        if key in seen:
            raise PlacesError("duplicate_place_date")
        seen.add(key)


def _text(item: Mapping[str, str | None], name: str) -> str:
    value = item.get(name)
    if value is None:
        return ""
    return _normalised_field(value)


def _normalised_field(value: str) -> str:
    return value.strip()


def _csv(
    path: Path, columns: tuple[str, ...], reason: str
) -> tuple[dict[str, str], ...]:
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None or tuple(reader.fieldnames) != columns:
            raise PlacesError(reason)
        return tuple(
            {key: value or "" for key, value in item.items()}
            for item in reader
            if any((value or "").strip() for value in item.values())
        )


def _yaml_list(path: Path) -> list[object]:
    loaded: object = yaml.safe_load(path.read_text(encoding="utf-8"))
    if loaded is None:
        return []
    if not isinstance(loaded, list):
        raise PlacesError("review_list")
    return loaded


_USE_PROVENANCE = (
    "use_link",
    "use_check_date",
    "use_reviewer_role",
    "use_source_id",
)


def _without_use(spec: dict[str, object]) -> dict[str, object]:
    """Drop use keys so only the sourced-use check can put them back."""
    return {
        key: value
        for key, value in spec.items()
        if key != "use" and not key.startswith("use_")
    }


def _checked_use(spec: dict[str, object], item: object) -> dict[str, object]:
    """Attach a sourced use, or leave the row unchanged when use is absent."""
    if not isinstance(item, dict):
        return spec
    extra = {
        key: value
        for key, value in item.items()
        if isinstance(key, str) and key.startswith("use_")
    }
    if "use" not in item and extra:
        raise PlacesError("use_without_value")
    if "use" not in item:
        return spec
    use = item.get("use")
    provenance: dict[str, str] = {}
    unsourced = not isinstance(use, str) or use.strip() == "" or use != use.lower()
    for key in _USE_PROVENANCE:
        value = item.get(key)
        if not isinstance(value, str) or value.strip() == "":
            unsourced = True
            continue
        provenance[key] = value.strip()
    if unsourced:
        raise PlacesError("use_unsourced")
    _use_link(provenance["use_link"])
    _use_date(provenance["use_check_date"])
    source = provenance["use_source_id"]
    if source in REFUSED_SOURCES:
        raise PlacesError("use_source_refused")
    if source not in ACCEPTED_SOURCES:
        raise PlacesError("use_source_unknown")
    spec["use"] = use
    spec.update(provenance)
    return spec


def _use_link(link: str) -> None:
    """Refuse a use link that fails the loader's own link check."""
    try:
        _require_link(link)
    except PlacesError as exc:
        if exc.reason == "link_form":
            raise PlacesError("use_link_form") from exc
        raise


def _use_date(value: str) -> None:
    """Refuse a use date that fails the loader's own date check."""
    try:
        _parsed_date(value)
    except PlacesError as exc:
        if exc.reason == "bad_check_date":
            raise PlacesError("use_check_date") from exc
        raise


def _keys(item: object, required: tuple[str, ...]) -> Mapping[str, object]:
    if not isinstance(item, dict):
        raise PlacesError("review_row")
    missing = [key for key in required if key not in item]
    if missing:
        raise PlacesError("missing_key")
    return review_file_spec(item)


def review_file_spec(row: Mapping[str, object]) -> dict[str, object]:
    """Translate a file row without changing the other fields' treatment."""
    if "record_key" in row:
        raise PlacesError("missing_key")
    spec = {
        ("record_key" if name == "record_ref" else name): value
        for name, value in row.items()
    }
    _district_members(spec)
    return spec


def _district_members(spec: dict[str, object]) -> None:
    """Validate the reviewed district-members route and derive its key.

    A ``bnd_hdx.district`` row is the only one allowed ``members`` and
    ``member_reason``; it must be a landmark, hold a null ``record_ref`` and
    name a non-empty list of distinct district keys, from which the canonical
    record key is derived. Every refusal is closed.
    """
    if "kind" not in spec:
        return
    source, kind = spec.get("source_id"), spec.get("kind")
    if source != DISTRICT_SOURCE:
        if spec.get("members") is not None or spec.get("member_reason") is not None:
            raise PlacesError("landmark_source_refused")
        if kind == "landmark" and source not in (None, "places_ovt"):
            raise PlacesError("landmark_source_refused")
        return
    if kind != "landmark":
        raise PlacesError("landmark_source_refused")
    if spec.get("record_key") is not None:
        raise PlacesError("landmark_record_ref")
    members = spec.get("members")
    if (
        not isinstance(members, list)
        or not members
        or any(not isinstance(member, str) or member == "" for member in members)
    ):
        raise PlacesError("landmark_members_empty")
    if len(set(members)) != len(members):
        raise PlacesError("landmark_member_duplicate")
    reason = spec.get("member_reason")
    if not isinstance(reason, str) or not reason.strip():
        raise PlacesError("landmark_reason_missing")
    spec["record_key"] = "|".join(sorted(members))


def review_file_row(row: Mapping[str, object]) -> dict[str, object]:
    """Translate an internal review row to its on-disk field names, in order."""
    if "record_key" not in row:
        raise KeyError("record_key")
    return {
        ("record_ref" if name == "record_key" else name): (
            None
            if name == "record_key" and row.get("source_id") == DISTRICT_SOURCE
            else value
        )
        for name, value in row.items()
    }


def _area(item: object) -> Mapping[str, object]:
    row = _keys(item, AREA_KEYS)
    if row.get("mode") != "walk" or row.get("cutoff_minutes") != 10:
        raise PlacesError("showcase_area")
    if not isinstance(row.get("place_key"), str) or row.get("place_key") == "":
        raise PlacesError("showcase_area")
    if row.get("source_id") != "places_ovt":
        raise PlacesError("showcase_area_source")
    return row
