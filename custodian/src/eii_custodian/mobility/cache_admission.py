"""Read-only Public-cache admission. Only pooled shapes and seasonal profiles escape."""

from __future__ import annotations

import io
import json
from dataclasses import dataclass
from decimal import Decimal
from importlib import import_module
from operator import attrgetter
from pathlib import Path, PurePosixPath
from types import SimpleNamespace
from typing import Any, Literal, cast

import yaml

from eii_custodian.mobility.door import read_yaml
from eii_custodian.mobility.hourly import (
    pool_hourly_shape,
    pooled_shape_weights,
    typical_weather_profiles,
)
from eii_custodian.mobility.inputs import _weather_constants, read_cache_member
from eii_custodian.mobility.models import (
    BoundShapes,
    BusynessRow,
    CacheEntry,
    MobilityRefusal,
    PooledShapes,
    PresenceRequest,
    ValidatedWeather,
    VenueGroupLink,
    VerifiedPublicCache,
    WeatherConstants,
    WeatherHistoryRule,
    WeatherHourly,
    WeatherInput,
    WeatherUnits,
)


@dataclass(frozen=True)
class BusynessCacheSpec:
    """Explicit consumed cache members and reviewed repository dependencies."""

    projection: CacheEntry
    receipt: CacheEntry
    manifest: CacheEntry
    venues: CacheEntry
    crosswalk: CacheEntry
    registry: CacheEntry


class _BytesFile:
    """A reader over admitted bytes, avoiding path races in S2's file loaders."""

    def __init__(self, body: bytes) -> None:
        self.body = body

    def is_file(self) -> bool:
        return True

    def read_text(self, encoding: str = "utf-8") -> str:
        return self.body.decode(encoding)

    def open(self, *, encoding: str = "utf-8", newline: str = "") -> io.StringIO:
        return io.StringIO(self.body.decode(encoding), newline=newline)


@dataclass(frozen=True)
class _VerifiedPath:
    """Read-only path view for the existing snapshot and receipt validators."""

    cache: VerifiedPublicCache
    name: PurePosixPath

    def __truediv__(self, name: str) -> _VerifiedPath:
        return _VerifiedPath(self.cache, self.name / name)

    def exists(self) -> bool:
        return any(key == str(self.name) for key, _ in self.cache.contents)

    def resolve(self) -> PurePosixPath:
        return self.name

    def read_bytes(self) -> bytes:
        return self.cache.read(str(self.name))

    def open(self, mode: str) -> io.BytesIO:
        if mode != "rb":
            raise MobilityRefusal("cache_identity_mismatch")
        return io.BytesIO(self.read_bytes())

    def stat(self) -> SimpleNamespace:
        return SimpleNamespace(st_size=len(self.read_bytes()))


def _dependency(module: str) -> Any:
    """Missing S2 modules refuse; no replacement validator or network fallback."""
    try:
        if module == "eii_custodian.publicdata.busyness.review":
            return import_module("eii_custodian.publicdata.busyness.review")
        if module == "eii_custodian.publicdata.fetch.registry":
            return import_module("eii_custodian.publicdata.fetch.registry")
        if module == "eii_custodian.publicdata.grids.build":
            return import_module("eii_custodian.publicdata.grids.build")
        if module == "eii_custodian.publicdata.grids.weather":
            return import_module("eii_custodian.publicdata.grids.weather")
    except ImportError:
        raise MobilityRefusal("missing_dependency") from None
    raise MobilityRefusal("missing_dependency")


def _read(cache_root: Path, repo_root: Path, entry: CacheEntry) -> bytes:
    path = PurePosixPath(entry.name)
    if (
        type(entry) is not CacheEntry
        or path.is_absolute()
        or len(path.parts) < 2
        or any(part in {".", ".."} for part in path.parts)
        or path.as_posix() != entry.name
        or path.parts[0] not in {"cache", "repo"}
        or ":" in entry.name
        or "\\" in entry.name
    ):
        raise MobilityRefusal("cache_identity_mismatch")
    root = cache_root if path.parts[0] == "cache" else repo_root
    return read_cache_member(root, CacheEntry("/".join(path.parts[1:]), entry.sha256))


def _object(body: bytes) -> dict[str, Any]:
    try:
        value = json.loads(body)
    except (ValueError, UnicodeError):
        raise MobilityRefusal("input_unparsable") from None
    if not isinstance(value, dict):
        raise MobilityRefusal("input_unparsable")
    return value


def _source(body: bytes, source_id: str) -> dict[str, Any]:
    try:
        document = yaml.safe_load(body)
        rows = document["sources"]
        matching = [row for row in rows if row.get("source_id") == source_id]
    except (ValueError, TypeError, KeyError, AttributeError, yaml.YAMLError):
        raise MobilityRefusal("missing_provenance") from None
    if len(matching) != 1:
        raise MobilityRefusal("missing_provenance")
    return cast("dict[str, Any]", matching[0])


def read_hourly_calibration(
    cache_root: Path,
    repo_root: Path,
    spec: BusynessCacheSpec,
    *,
    minimum_venues: int,
    verified: VerifiedPublicCache | None = None,
) -> PooledShapes:
    """Verify projection/receipt/reviews before pooling; C26 already shifted its clock."""
    if type(spec) is not BusynessCacheSpec:
        raise MobilityRefusal("missing_dependency")
    admitted = _admitted(cache_root, repo_root, spec, verified)
    payload = admitted.read(spec.projection.name)
    receipt = _object(admitted.read(spec.receipt.name))
    manifest = _object(admitted.read(spec.manifest.name))
    venue_bytes = admitted.read(spec.venues.name)
    crosswalk_bytes = admitted.read(spec.crosswalk.name)
    source = _source(admitted.read(spec.registry.name), "busy_besttime")
    if (
        manifest.get("table") != "pub_venue_busyness"
        or manifest.get("table_sha256") != spec.projection.sha256
        or manifest.get("method") != "besttime_projection_v1"
        or manifest.get("source") != receipt
        or receipt.get("sha256") != spec.projection.sha256
        or receipt.get("bytes") != len(payload)
        or receipt.get("source_id") != "busy_besttime"
        or receipt.get("switched_off") is not False
        or not receipt.get("retrieved_utc")
        or any(
            not source.get(key) or source[key] != receipt.get(key)
            for key in ("publisher", "title_en", "licence_id", "licence_basis")
        )
    ):
        raise MobilityRefusal("cache_identity_mismatch")
    review = _dependency("eii_custodian.publicdata.busyness.review")
    try:
        venues = review.load_venues(cast("Path", _BytesFile(venue_bytes)))
        crosswalk = review.load_crosswalk(cast("Path", _BytesFile(crosswalk_bytes)))
        links = {row["place_id"]: row["category_group"] for row in venues}
        matched = {row["place_id"] for row in crosswalk if row["match"] == "matched"}
        records = [_object(line) for line in payload.splitlines() if line]
        if any(
            row.get("place_id") not in matched
            or row.get("place_id") not in links
            or row.get("source_id") != "busy_besttime"
            for row in records
        ):
            raise MobilityRefusal("unmapped_category")
        rows = tuple(BusynessRow(**row) for row in records)
    except (ValueError, TypeError, KeyError, UnicodeError):
        raise MobilityRefusal("cache_schema") from None
    return pool_hourly_shape(
        rows,
        tuple(VenueGroupLink(key, value) for key, value in sorted(links.items())),
        minimum_venues,
        entry=spec.projection,
    )


@dataclass(frozen=True)
class WeatherCacheSpec:
    """Reviewed raw snapshot, its receipt/index/selection and configuration."""

    snapshot: CacheEntry
    receipt: CacheEntry
    index: CacheEntry
    selection: CacheEntry
    registry: CacheEntry
    configuration: CacheEntry


@dataclass(frozen=True)
class WeatherSource:
    """Lineage of the verified snapshot without its dated observations."""

    publisher: str
    dataset: str
    licence: str
    retrieval_date: str
    sha256: str
    basis: str
    source_id: str


@dataclass(frozen=True)
class WeatherCalibration:
    """No dated day is exposed to the cube; the source chain stays with admission."""

    weather: WeatherInput
    source: WeatherSource
    attribution: str
    constants: WeatherConstants
    method: str = "weather.v1"
    version: str = "SYN-87"


def _summer_window(document: dict[str, Any]) -> tuple[tuple[int, int], tuple[int, int]]:
    from datetime import datetime

    try:
        first = datetime.strptime(
            document["sched.summer_start"]["value"] + " 2000", "%d %B %Y"
        )
        last = datetime.strptime(
            document["sched.summer_end"]["value"] + " 2000", "%d %B %Y"
        )
        return (first.month, first.day), (last.month, last.day)
    except (KeyError, TypeError, ValueError):
        raise MobilityRefusal("missing_calibration") from None


def read_weather_calibration(
    cache_root: Path,
    repo_root: Path,
    spec: WeatherCacheSpec,
    *,
    verified: VerifiedPublicCache | None = None,
) -> WeatherCalibration:
    """Use S2-T14's selected raw bytes and validator without running its writer."""
    if type(spec) is not WeatherCacheSpec:
        raise MobilityRefusal("missing_dependency")
    admitted = _admitted(cache_root, repo_root, spec, verified)
    body = admitted.read(spec.snapshot.name)
    side = _object(admitted.read(spec.receipt.name))
    index = _object(admitted.read(spec.index.name))
    selection = _object(admitted.read(spec.selection.name))
    registry_bytes = admitted.read(spec.registry.name)
    config_bytes = admitted.read(spec.configuration.name)
    registry = _dependency("eii_custodian.publicdata.fetch.registry")
    grids = _dependency("eii_custodian.publicdata.grids.build")
    validator = _dependency("eii_custodian.publicdata.grids.weather")
    key = "weather_openmeteo/2024-2025/point"
    try:
        entries = registry.load_registry(cast("Path", _BytesFile(registry_bytes)))
        matching = [entry for entry in entries if entry.key == key]
        if len(matching) != 1:
            raise MobilityRefusal("missing_calibration")
        entry = matching[0]
        identity = selection.get(key)
        if (
            entry.source_id != "weather_openmeteo"
            or entry.point is None
            or entry.variables != ("temperature_2m",)
            or entry.cache_role != "generator_input"
            or entry.period_first != "2024-01-01T00:00"
            or entry.period_last != "2025-12-31T23:00"
            or spec.selection.name != "cache/snapshot_pins.json"
            or spec.index.name != f"cache/{key}/index/{identity}.json"
            or spec.snapshot.name != f"cache/{key}/{index.get('path')}"
            or spec.receipt.name != f"cache/{key}/{index.get('receipt')}"
        ):
            raise MobilityRefusal("cache_identity_mismatch")
        # This reader verifies the reviewed selection and immutable snapshot receipt.
        checked_body, checked_side = grids.cached_bytes(
            cast("Path", _VerifiedPath(admitted, PurePosixPath("cache"))), entry
        )
        if checked_body != body or checked_side != side:
            raise MobilityRefusal("cache_identity_mismatch")
        validated = validator.validate_weather(
            _object(body), entry.point, entry.period_first, entry.period_last
        )
        weather = ValidatedWeather(
            source_id=validated["source_id"],
            requested_coordinates=tuple(validated["requested_coordinates"]),
            provider_coordinates=tuple(validated["provider_coordinates"]),
            hourly=WeatherHourly(
                tuple(validated["hourly"]["time"]),
                tuple(validated["hourly"]["temperature_2m"]),
            ),
            hourly_units=WeatherUnits(**validated["hourly_units"]),
            timezone=validated["timezone"],
            utc_offset_seconds=validated["utc_offset_seconds"],
            attribution=validated["attribution"],
            licence_basis=validated["licence_basis"],
            release_tables=tuple(validated["release_tables"]),
        )
        config = cast("dict[str, Any]", read_yaml(config_bytes.decode("utf-8")))
        constants = _weather_constants(config)
        profiles = typical_weather_profiles(
            weather,
            WeatherHistoryRule(
                (2024, 2025),
                (Decimal(str(entry.point[0])), Decimal(str(entry.point[1]))),
            ),
            _summer_window(config),
        )
        return WeatherCalibration(
            WeatherInput(profiles, constants.heat_threshold, constants.heat_reduction),
            WeatherSource(
                entry.publisher,
                entry.title_en,
                entry.licence_id,
                str(side["retrieved_utc"]),
                spec.snapshot.sha256,
                entry.licence_basis,
                entry.source_id,
            ),
            validated["attribution"],
            constants,
        )
    except (ValueError, KeyError, TypeError, AttributeError, yaml.YAMLError):
        raise MobilityRefusal("cache_schema") from None


def admit_public_cache(
    cache_root: Path,
    repo_root: Path,
    members: tuple[CacheEntry, ...],
    dependencies: tuple[CacheEntry, ...],
    *,
    required_members: tuple[str, ...],
    required_dependencies: tuple[str, ...],
) -> VerifiedPublicCache:
    """Verify explicit membership only. The caller declares every consumed dependency."""
    from eii_custodian.mobility.hourly import public_cache_identity
    from eii_custodian.mobility.inputs import require_cache_membership

    require_cache_membership(members, required_members)
    require_cache_membership(dependencies, required_dependencies)
    if (
        not required_members
        or not required_dependencies
        or any(not e.name.startswith("cache/") for e in members)
        or any(not e.name.startswith("repo/") for e in dependencies)
    ):
        raise MobilityRefusal("cache_identity_mismatch")
    identity = public_cache_identity((*members, *dependencies))
    contents = tuple(
        (e.name, _read(cache_root, repo_root, e))
        for e in sorted((*members, *dependencies), key=lambda e: e.name)
    )
    return VerifiedPublicCache(
        tuple(sorted(members, key=lambda e: e.name)),
        tuple(sorted(dependencies, key=lambda e: e.name)),
        identity,
        contents,
    )


def _admitted(
    cache_root: Path,
    repo_root: Path,
    spec: BusynessCacheSpec | WeatherCacheSpec,
    verified: VerifiedPublicCache | None,
) -> VerifiedPublicCache:
    from dataclasses import fields

    entries = tuple(getattr(spec, field.name) for field in fields(spec))
    members = tuple(entry for entry in entries if entry.name.startswith("cache/"))
    dependencies = tuple(entry for entry in entries if entry.name.startswith("repo/"))
    result = (
        verified
        if verified is not None
        else admit_public_cache(
            cache_root,
            repo_root,
            members,
            dependencies,
            required_members=tuple(entry.name for entry in members),
            required_dependencies=tuple(entry.name for entry in dependencies),
        )
    )
    if type(result) is not VerifiedPublicCache:
        raise MobilityRefusal("cache_identity_mismatch")
    declared = {
        entry.name: entry.sha256 for entry in (*result.members, *result.dependencies)
    }
    if any(declared.get(entry.name) != entry.sha256 for entry in entries):
        raise MobilityRefusal("cache_identity_mismatch")
    return result


@dataclass(frozen=True)
class HourlyShapeWeatherDeclaration:
    """S4-T12 handoff; production F21 tolerance is deliberately still a gap."""

    source_id: str
    publisher: str
    dataset: str
    licence: str
    retrieval_date: str
    sha256: str
    public_cache_identity: str
    eligibility: tuple[tuple[str, str, bool], ...]
    weather_source: WeatherSource | None
    name: str = "inputs.hourly_shape_weather"
    method: str = "C26"
    version: str = "SYN-86"
    production_tolerance_gap: str = "MISSING_TOLERANCE"
    comparison_treatment: str = "post_rules_weather_off"
    numerator: str = "simulated discretionary visits of the hour"
    denominator: str = "category_day_type_daily_visits_weather_off"
    population: str = (
        "simulated discretionary visits by category group and day type, "
        "each group with a pooled shape"
    )


def declare_hourly_shape_weather(
    cache_root: Path,
    repo_root: Path,
    spec: BusynessCacheSpec,
    *,
    minimum_venues: int,
    weather_spec: WeatherCacheSpec | None = None,
) -> HourlyShapeWeatherDeclaration:
    """Bind source, method and eligibility before S4-T12 reads fit numerators."""
    verified = _admitted(cache_root, repo_root, spec, None)
    pooled = read_hourly_calibration(
        cache_root, repo_root, spec, minimum_venues=minimum_venues, verified=verified
    )
    side = _object(verified.read(spec.receipt.name))
    weather_source = None
    if weather_spec is not None:
        other = _admitted(cache_root, repo_root, weather_spec, None)
        weather_source = read_weather_calibration(
            cache_root, repo_root, weather_spec, verified=other
        ).source
        members = _cache_union((*verified.members, *other.members))
        dependencies = _cache_union((*verified.dependencies, *other.dependencies))
        verified = admit_public_cache(
            cache_root,
            repo_root,
            members,
            dependencies,
            required_members=tuple(e.name for e in members),
            required_dependencies=tuple(e.name for e in dependencies),
        )
    return HourlyShapeWeatherDeclaration(
        "busy_besttime",
        side["publisher"],
        side["title_en"],
        side["licence_id"],
        side["retrieved_utc"],
        spec.projection.sha256,
        verified.public_cache_identity,
        tuple((day.category, day.day_type, day.pooled) for day in pooled.days),
        weather_source,
    )


def _cache_union(entries: tuple[CacheEntry, ...]) -> tuple[CacheEntry, ...]:
    """Shared dependencies may repeat only with exactly the same verified digest."""
    found: dict[str, CacheEntry] = {}
    for entry in entries:
        previous = found.get(entry.name)
        if previous is not None and previous != entry:
            raise MobilityRefusal("cache_identity_mismatch")
        found[entry.name] = entry
    return tuple(found[name] for name in sorted(found))


def bind_hourly_calibration(
    verified: VerifiedPublicCache,
    spec: BusynessCacheSpec,
    weather_spec: WeatherCacheSpec | Literal["off"],
    *,
    minimum_venues: int,
) -> BoundShapes:
    """The generator's one hourly-weight maker, using only already verified bytes."""
    if type(verified) is not VerifiedPublicCache:
        raise MobilityRefusal("cache_identity_mismatch")
    pooled = read_hourly_calibration(
        Path("."), Path("."), spec, minimum_venues=minimum_venues, verified=verified
    )
    weather = None
    if weather_spec != "off":
        weather = read_weather_calibration(
            Path("."), Path("."), weather_spec, verified=verified
        )
    return BoundShapes(
        pooled_shape_weights(pooled),
        verified,
        spec,
        weather_spec,
        weather.source if weather is not None else None,
        weather.weather if weather is not None else None,
        weather.constants if weather is not None else None,
    )


def require_hourly_binding(request: PresenceRequest) -> BoundShapes:
    """Replay after value checks; input row order has no semantic meaning."""
    from eii_custodian.mobility.presence_settings import read_min_venues

    binding = request.calibration.shape_binding
    if type(binding) is not BoundShapes:
        raise MobilityRefusal("hourly_binding_missing")
    cache = request.public_cache
    if (
        type(cache) is not VerifiedPublicCache
        or binding.public_cache_identity != cache.public_cache_identity
    ):
        raise MobilityRefusal("hourly_binding_cache")
    if binding.projection != binding.busyness_spec.projection:
        raise MobilityRefusal("hourly_binding_projection")
    expected = bind_hourly_calibration(
        cache,
        binding.busyness_spec,
        binding.weather_spec,
        minimum_venues=read_min_venues(request.manifest_path),
    )
    if (
        binding.weather_source != expected.weather_source
        or binding.weather_status != expected.weather_status
        or binding.weather != expected.weather
        or binding.weather_constants != expected.weather_constants
    ):
        raise MobilityRefusal("hourly_binding_weather")
    key = attrgetter("category", "day_type", "hour")
    if sorted(request.calibration.shapes, key=key) != sorted(expected, key=key):
        raise MobilityRefusal("hourly_binding_weights")
    return expected
