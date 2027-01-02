"""Bounded S4-T05 entry points. No build command or direct-read fallback.

Preparation uses handed public inputs and already decrypted scenario bytes.
The world launcher still lacks proved mounts and joined producers. No fixture
or source-swap adapter is accepted as a production substitute.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, fields, replace
from fractions import Fraction
from pathlib import Path
from typing import Any, Literal, NoReturn

from shapely.geometry.base import BaseGeometry

import h3
from eii_custodian.mobility.cache_admission import BusynessCacheSpec
from eii_custodian.mobility.hourly import public_cache_identity
from eii_custodian.mobility.models import CacheEntry, VerifiedPublicCache
from eii_custodian.publicdata.fetch.bounded import file_hash
from eii_custodian.publicdata.fetch.registry import Entry
from eii_custodian.publicdata.frame.geometry import Boundary
from eii_custodian.publicdata.name_inventory import Contribution, check_inventory
from eii_custodian.worldgen.calibration.fit import ROSTER_DIGEST, CalibrationFitError
from eii_custodian.worldgen.calibration.manifest import (
    Manifest,
    ManifestError,
    anchor_from_cache,
    validate_manifest,
)
from eii_custodian.worldgen.calibration.values import _hidden
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.fidelity import FrozenFidelity, prepare_fidelity
from eii_custodian.worldgen.handed_sources import read_handed_sources
from eii_custodian.worldgen.input_record import (
    ABSENT,
    CALIBRATION_ROLES,
    FileDigest,
    UnsignedInputRecord,
    build_identity,
    scale_text,
)
from eii_custodian.worldgen.isic import IsicReference
from eii_custodian.worldgen.label_sources import REQUIRED_NAME_SOURCES, world_names
from eii_custodian.worldgen.open_ground import excluded_cells
from eii_custodian.worldgen.register.labels import check_world_labels
from eii_custodian.worldgen.reproduce import require_empty_destinations
from eii_custodian.worldgen.scenario import (
    COMMITMENT_PATH,
    AdmittedScenario,
    admit_committed_scenario,
)
from eii_custodian.worldgen.sealed import (
    SealedWorldError,
    canonical,
    json_object,
    refuse,
    sha256,
)
from eii_custodian.worldgen.start_conditions import (
    CONDITIONS,
    SourceCopy,
    StartInputs,
    held_source,
    require_start,
)


@dataclass(frozen=True, slots=True, repr=False)
class Places:
    """Fixed logical sandbox places, never host paths."""

    public: str
    manifest: str
    scenario: str
    commitment: str
    roots: frozenset[str]


@dataclass(frozen=True, slots=True, repr=False)
class WorldInputs:
    """Already-admitted inputs. No environment or private-path discovery."""

    start: StartInputs
    decision_files: tuple[Path, ...]
    source_files: tuple[tuple[Path, Path, Path], ...]
    destinations: tuple[Path, Path]
    repository: Path
    run_commit: str
    public_cache: VerifiedPublicCache
    public_cache_manifest: bytes
    calibration_manifest: bytes
    anchors: tuple[tuple[Entry, CacheEntry, CacheEntry, CacheEntry], ...]
    scenario_body: bytes
    commitment_body: bytes
    world: str
    grid: tuple[Mapping[str, Any], ...]
    districts: tuple[Boundary, ...]
    landmarks: tuple[Mapping[str, Any], ...]
    buildings: tuple[Mapping[str, Any], ...]
    inventories: tuple[Contribution, ...]
    places: Places
    command: tuple[str, ...]
    busyness: BusynessCacheSpec | Literal["off"]
    scale: Fraction = Fraction(1)


@dataclass(frozen=True, slots=True, repr=False)
class PreparedWorld:
    manifest: Manifest
    fidelity: FrozenFidelity
    scenario: AdmittedScenario
    identity: UnsignedInputRecord

    def __repr__(self) -> str:
        return _hidden("PreparedWorld")


def unfinished_world_producers() -> tuple[str, ...]:
    """The jobs and the pay of each month are made; these three parts are not."""
    return (
        "WORLD_RESIDENCE_PRODUCER_UNFINISHED",
        "WORLD_TRAFFIC_CONVERSION_UNFINISHED",
        "WORLD_RUN_UNJOINED",
    )


REFUSALS = frozenset(
    {
        "WORLD_MOUNT_ROLES_OI185",
        "WORLD_NAME_COLLISION",
        "WORLD_REDUCED_UNAVAILABLE",
        "WORLD_SOURCE_DECLARATION",
        "WORLD_CACHE_FC_REGISTER_MISSING",
        "WORLD_CACHE_EVENTS_MISSING",
        "WORLD_CACHE_WEATHER_MISSING",
        "WORLD_CACHE_BUSYNESS_MISSING",
        "WORLD_CACHE_SOURCE_MISSING",
        *unfinished_world_producers(),
    }
)


class WorldBuildError(WorldRefusal):
    """Only this join's own words. Do not extend the sealed vocabulary."""

    def __init__(self, code: object) -> None:
        super().__init__(
            code if type(code) is str and code in REFUSALS else "WORLD_INPUT"
        )


def require_world_mounts() -> None:
    """Current profile has no such roles. A Python grant cannot supply them."""
    raise WorldBuildError("WORLD_MOUNT_ROLES_OI185")


def require_world_producers() -> NoReturn:
    raise WorldBuildError(unfinished_world_producers()[0])


def build_sealed_world(inputs: WorldInputs | None = None) -> NoReturn:
    """Refuse before opening any input, allocating output or starting a child."""
    if type(inputs) is WorldInputs:
        if type(inputs.scale) is not Fraction:
            refuse("RECORD_SCALE")
        scale_text(inputs.scale)
        if inputs.scale < 1:
            raise WorldBuildError("WORLD_REDUCED_UNAVAILABLE")
    require_world_mounts()
    require_world_producers()


_LABELS = "custodian/worldgen/employment/labels.json"
_MANIFEST = "custodian/worldgen/calibration_manifest.yaml"
_ROSTER = "custodian/worldgen/calibration_fit_roster.yaml"
# The registry keys that slice two handed over to the world build (decision 0098 items
# 4 and 5): the pages of the financial centre's register (S4-T05), the first event
# calendar (S4-T08) and the hours of the weather (S4-T09).
HANDED_OVER = frozenset(
    {
        "fc_register",
        "events_visit_qatar",
        "weather_openmeteo/2024-2025/point",
    }
)

# Sources of their own whose registry key stands beneath a handed-over one.
KEYS_BENEATH = frozenset({"fc_register/file"})


def _plain_sources(inputs: WorldInputs) -> bool:
    """The parts that say which sources are handed over have their exact types.

    They are read more than once. A list that is read once, a set that drops a
    key or a key that equals every key would leave a later check with nothing.
    """
    start, files = inputs.start, inputs.source_files
    return (
        type(start.required_sources) is frozenset
        and type(start.sources) is tuple
        and all(
            type(copy) is SourceCopy
            and type(copy.key) is str
            and type(copy.identity) is str
            for copy in start.sources
        )
        and type(files) is tuple
        and all(type(paths) is tuple for paths in files)
        and isinstance(start.handed_sources, Path)
    )


def _start_files(inputs: WorldInputs) -> list[FileDigest]:
    """Bind only the handed files identified by the successful start check."""
    start = inputs.start
    # One reading of the confirmed sizes gives both their hash and their rows.
    confirmed = start.handed_sources.read_bytes()
    bounds = read_handed_sources(confirmed)
    files = [
        ("start/activity_map", file_hash(start.activity_map)),
        ("start/activity_sections", file_hash(start.activity_sections)),
        ("start/words", file_hash(start.words)),
        ("start/isic", _digest(start.isic)),
        ("start/handed_sources", sha256(confirmed)),
    ]
    # Only the busyness of venues can be off, by its own field; no handed-over source.
    if inputs.busyness == "off":
        files.append(("start/off/busy_besttime", sha256(canonical("off"))))
    decisions = (
        key.removeprefix("decision_")
        for key in CONDITIONS
        if key.startswith("decision_")
    )
    for number, path in zip(decisions, inputs.decision_files, strict=True):
        if path.parent != start.decisions or not path.match(number + "-*.md"):
            refuse("RECORD_BINDING")
        files.append(("start/" + path.name, file_hash(path)))
    # The start check read each copy and closed it again. A name may lead somewhere
    # else since then, so the hashes come from the files that are held open while
    # the copy is checked, never from a second opening by name.
    for source, paths in zip(start.sources, inputs.source_files, strict=True):
        index, receipt, body = paths
        if index != source.folder / "index" / (source.identity + ".json"):
            refuse("RECORD_BINDING")
        held = held_source(source, bounds)
        if (
            held is None
            or receipt != source.folder / held.receipt
            or body != source.folder / held.body
        ):
            refuse("RECORD_BINDING")
        prefix = "start/" + source.key + "/"
        files.extend(
            (
                (prefix + "index", held.index_sha256),
                (prefix + "receipt", held.receipt_sha256),
                (prefix + "body", held.body_sha256),
            )
        )
    return files


def _project(value: object) -> object:
    """Canonical handoff for in-memory rows, including full outlines and lineage."""
    if isinstance(value, BaseGeometry):
        return value.wkb.hex()
    if isinstance(value, (Boundary, Contribution, IsicReference)):
        return {f.name: _project(getattr(value, f.name)) for f in fields(value)}
    if isinstance(value, Mapping):
        return {key: _project(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_project(item) for item in value]
    return value


def _digest(value: object) -> str:
    return sha256(canonical(_project(value)))


def _cache_files(inputs: WorldInputs) -> list[FileDigest]:
    """Include even non-anchor cache members. Derive the identity from the bytes."""
    cache = inputs.public_cache
    if any(not e.name.startswith("cache/") for e in cache.members) or any(
        not e.name.startswith("repo/") for e in cache.dependencies
    ):
        raise ManifestError("MANIFEST_SOURCE_CHAIN")
    observed = tuple(CacheEntry(name, sha256(body)) for name, body in cache.contents)
    if sorted(observed, key=lambda e: e.name) != sorted(
        (*cache.members, *cache.dependencies), key=lambda e: e.name
    ):
        refuse("RECORD_DIGEST")
    actual = public_cache_identity(observed)
    if actual != cache.public_cache_identity:
        refuse("RECORD_DIGEST")
    if (
        type(inputs.public_cache_manifest) is not bytes
        or sha256(inputs.public_cache_manifest) != actual
    ):
        refuse("RECORD_DIGEST")
    return [("cache_manifest", actual), *((e.name, e.sha256) for e in observed)]


def _require_same_copies(inputs: WorldInputs, started: list[FileDigest]) -> None:
    """The cache holds the very copy of every source that the start names.

    Otherwise the record would name one copy and a reader of the cache use another.
    """
    known = dict(started)
    for source, paths in zip(inputs.start.sources, inputs.source_files, strict=True):
        prefix = "cache/" + source.key + "/"
        others = tuple(
            "cache/" + key + "/" for key in KEYS_BENEATH if key != source.key
        )
        held = {
            entry.name: entry.sha256
            for entry in inputs.public_cache.members
            if entry.name.startswith(prefix) and not entry.name.startswith(others)
        }
        named = {
            prefix + path.relative_to(source.folder).as_posix(): known[
                "start/" + source.key + "/" + part
            ]
            for part, path in zip(("index", "receipt", "body"), paths, strict=True)
        }
        if not held:
            code = {
                "fc_register": "WORLD_CACHE_FC_REGISTER_MISSING",
                "events_visit_qatar": "WORLD_CACHE_EVENTS_MISSING",
                "weather_openmeteo/2024-2025/point": "WORLD_CACHE_WEATHER_MISSING",
            }.get(source.key, "WORLD_CACHE_SOURCE_MISSING")
            raise WorldBuildError(code)
        if held and held != named:
            refuse("RECORD_BINDING")
    if inputs.busyness != "off":
        declared = {
            e.name: e.sha256
            for e in (*inputs.public_cache.members, *inputs.public_cache.dependencies)
        }
        for field in fields(inputs.busyness):
            entry = getattr(inputs.busyness, field.name)
            if entry.name not in declared:
                raise WorldBuildError("WORLD_CACHE_BUSYNESS_MISSING")
            if declared[entry.name] != entry.sha256:
                refuse("RECORD_BINDING")


class _Admission:
    """One run's intermediate values. Only the finished immutable result escapes."""

    def __init__(self, inputs: WorldInputs) -> None:
        self.inputs = inputs

    def start(self) -> None:
        inputs = self.inputs
        if (
            type(inputs.start) is not StartInputs
            or type(inputs.decision_files) is not tuple
            or not _plain_sources(inputs)
        ):
            refuse()
        if inputs.busyness != "off" and type(inputs.busyness) is not BusynessCacheSpec:
            raise WorldBuildError("WORLD_SOURCE_DECLARATION")
        # These are required even if the caller drops one from both lists.
        require_start(
            replace(
                inputs.start,
                required_sources=inputs.start.required_sources | HANDED_OVER,
            )
        )
        self.files = _start_files(inputs)

    def destinations(self) -> None:
        if type(self.inputs.destinations) is not tuple:
            refuse()
        require_empty_destinations(*self.inputs.destinations)

    def manifest(self) -> None:
        inputs = self.inputs
        if (
            type(inputs.public_cache) is not VerifiedPublicCache
            or type(inputs.anchors) is not tuple
            or any(
                type(anchor) is not tuple
                or len(anchor) != len(("entry", "payload", "receipt", "registry"))
                for anchor in inputs.anchors
            )
        ):
            raise ManifestError("MANIFEST_SOURCE_CHAIN")
        anchors = tuple(
            anchor_from_cache(inputs.public_cache, entry, payload, receipt, registry)
            for entry, payload, receipt, registry in inputs.anchors
        )
        self.checked = validate_manifest(inputs.calibration_manifest, anchors)
        cached = _cache_files(inputs)
        self.public_cache_sha256 = dict(cached)["cache_manifest"]
        _require_same_copies(inputs, self.files)
        self.files.extend(cached)
        self.files.append(
            (
                "public_anchors",
                sha256(canonical(sorted((a.file_key, a.sha256) for a in anchors))),
            )
        )

    def freeze(self) -> None:
        inputs = self.inputs
        self.fidelity = prepare_fidelity(
            inputs.repository, inputs.run_commit, (COMMITMENT_PATH, _LABELS)
        )
        specifications = {
            entry.name: entry.sha256 for entry in self.fidelity.specifications.files
        }
        if specifications[_MANIFEST] != self.checked.sha256:
            refuse("SPEC_CHANGED")
        if specifications[_ROSTER] != ROSTER_DIGEST:
            refuse("SPEC_CHANGED")
        self.files.extend(
            (name, digest)
            for name, digest in specifications.items()
            if name not in {_MANIFEST, COMMITMENT_PATH}
        )

    def names(self) -> None:
        inputs = self.inputs
        if type(inputs.inventories) is not tuple:
            refuse("WORLD_NAME_INVENTORY")
        self.inventory = world_names(inputs.inventories)
        check_world_labels(
            inputs.repository / _LABELS,
            inputs.repository / _MANIFEST,
            self.inventory,
            REQUIRED_NAME_SOURCES,
        )
        self.files.append(("name_inventory", _digest(self.inventory)))

    def ground(self) -> None:
        inputs = self.inputs
        if any(
            type(rows) is not tuple
            for rows in (
                inputs.grid,
                inputs.districts,
                inputs.landmarks,
                inputs.buildings,
            )
        ):
            refuse()
        self.excluded = excluded_cells(
            inputs.grid, inputs.districts, inputs.landmarks, inputs.buildings
        )
        self.frame = frozenset(h3.int_to_str(row["cell"]) for row in inputs.grid)
        for name in ("grid", "districts", "landmarks", "buildings"):
            self.files.append((name, _digest(getattr(inputs, name))))

    def scenario(self) -> None:
        inputs = self.inputs
        if (
            type(inputs.scenario_body) is not bytes
            or type(inputs.commitment_body) is not bytes
        ):
            refuse("SCENARIO_SHAPE")
        self.admitted = admit_committed_scenario(
            inputs.repository,
            self.fidelity.specifications,
            body=inputs.scenario_body,
            commitment_body=inputs.commitment_body,
            world=inputs.world,
            frame_cells=self.frame,
            excluded_cells=self.excluded,
            public_cache_sha256=self.public_cache_sha256,
        )

    def canaries(self) -> None:
        canary_names = tuple(
            plant[key].removeprefix(prefix).replace("_", " ").replace("-", " ")
            for plant in json_object(self.admitted.body, "SCENARIO_SHAPE")["plants"]
            if plant["kind"] == "canary"
            for key, prefix in (("label", "SYN-CANARY-"), ("marker", "CANARY-"))
        )
        parameter = self.checked.parameter("name.min_edit_distance")
        distance = parameter.value
        if parameter.status != "ASSUMED" or type(distance) is not int or distance < 1:
            raise WorldRefusal("invalid_calibration")
        if not check_inventory(canary_names, self.inventory, distance).ok:
            raise WorldBuildError("WORLD_NAME_COLLISION")

    def record(self) -> None:
        inputs = self.inputs
        places = inputs.places
        if type(places) is not Places:
            refuse("RECORD_SHAPE")
        # No private member, group confirmation or list was opened by this pass.
        self.identity = build_identity(
            command=inputs.command,
            computed_entries=ABSENT,
            public_files=tuple(
                (places.public + "/" + name, digest) for name, digest in self.files
            ),
            calibration_manifest=(places.manifest, self.checked.sha256),
            scenario=self.admitted,
            scenario_places=(places.scenario, places.commitment),
            code_commit=inputs.run_commit,
            seed=self.admitted.seed,
            calibration_set=tuple((role, ABSENT) for role in sorted(CALIBRATION_ROLES)),
            groups=ABSENT,
            group_list=ABSENT,
            scale=inputs.scale,
            roots=places.roots,
        )


_ORDER = (
    _Admission.start,
    _Admission.destinations,
    _Admission.manifest,
    _Admission.freeze,
    _Admission.names,
    _Admission.ground,
    _Admission.scenario,
    _Admission.canaries,
    _Admission.record,
)


# The two doors returning plain WorldRefusal have no screening constructor.
_PLAIN_CODES = frozenset(
    {
        *("start_" + name for name in CONDITIONS),
        "name_collision",
        "name_source_unknown",
        "name_source_missing",
        "label_file_invalid",
        "missing_calibration",
        "invalid_calibration",
    }
)


def prepare_world(inputs: WorldInputs) -> PreparedWorld:
    """Joined admission only. This returns no generated records or gate pass."""
    failure: ValueError
    try:
        if type(inputs) is not WorldInputs:
            refuse()
        run = _Admission(inputs)
        for check in _ORDER:
            check(run)
        return PreparedWorld(run.checked, run.fidelity, run.admitted, run.identity)
    except (
        SealedWorldError,
        ManifestError,
        WorldBuildError,
        CalibrationFitError,
    ) as error:
        # Rebuild the closed exception without its traceback, cause or context.
        failure = type(error)(error.args[0] if len(error.args) == 1 else "WORLD_INPUT")
    except WorldRefusal as error:
        word = error.args[0] if error.args else None
        if type(word) is str and word in _PLAIN_CODES:
            failure = WorldRefusal(word)
        else:
            failure = SealedWorldError()
    except Exception:
        failure = SealedWorldError()
    raise failure
