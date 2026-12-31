"""Ordered S4-T05 admission on invented handoffs. Never launch a builder."""

from __future__ import annotations

import builtins
import io
import json
import os
import subprocess
import sys
from collections import Counter
from contextlib import contextmanager
from dataclasses import FrozenInstanceError, fields, replace
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import pytest
from custodian.tests.worldgen.sealed_world_helpers import (
    COMMITMENT_PATH,
    SCHEMA_PATH,
    digest,
    scenario,
)
from custodian.tests.worldgen.test_name_inventory_world import built_places
from custodian.tests.worldgen.test_sealed_world_entry import (
    HANDED_OVER,
    LABELS,
    MANIFEST,
    ROOT,
    ROSTER,
    SCORECARD,
    cache_manifest,
    named,
    request,
    resealed_for_cache,
    updated_cache,
)
from hypothesis import given, settings
from hypothesis import strategies as st
from shapely.geometry import box

from eii_custodian.mobility.hourly import public_cache_identity
from eii_custodian.mobility.models import CacheEntry, VerifiedPublicCache
from eii_custodian.publicdata.fetch.registry import load_registry
from eii_custodian.worldgen import build, history
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.input_record import to_bytes
from eii_custodian.worldgen.label_sources import places_names
from eii_custodian.worldgen.sealed import SealedWorldError

# Independent of the module's dispatch. These are the actual library calls.
STEPS = (
    "require_start",
    "require_empty_destinations",
    "validate_manifest",
    "prepare_fidelity",
    "check_world_labels",
    "excluded_cells",
    "admit_committed_scenario",
    "check_inventory",
    "build_identity",
)
# One freeze of six files: nineteen directory lookups and six blobs, plus two
# batches of commit objects. One rev-list per file and one for the ancestors.
GIT = Counter(
    {
        "config": 1,
        "rev-parse": 1,
        "ls-tree": 1,
        "ls-files": 1,
        "rev-list": 7,
        "cat-file": 27,
    }
)
MOUNTS = "WORLD_MOUNT_ROLES_OI185"
PRODUCERS = (
    "WORLD_EMPLOYMENT_MONTHLY_UNFINISHED",
    "WORLD_WAGES_PART_B_UNFINISHED",
    "WORLD_RESIDENCE_PRODUCER_UNFINISHED",
    "WORLD_TRAFFIC_CONVERSION_UNFINISHED",
)
COLLISION = "WORLD_NAME_COLLISION"
SENTINEL = "SYN-unprinted-input"


def test_start_accepts_the_public_cache_named_by_the_scenario(tmp_path):
    inputs = request(tmp_path)
    prepared = build.prepare_world(inputs)
    assert json.loads(prepared.scenario.body).get("public_cache_sha256") == (
        inputs.public_cache.public_cache_identity
    )


def _with_cache_byte(inputs, name):
    cache = inputs.public_cache
    bodies = dict(cache.contents)
    bodies[name] += b" "
    changed = updated_cache(cache, bodies.items())
    entry, *used = inputs.anchors[0]
    declared = {e.name: e for e in (*changed.members, *changed.dependencies)}
    return replace(
        inputs,
        public_cache=changed,
        public_cache_manifest=cache_manifest(changed),
        anchors=((entry, *(declared[e.name] for e in used)),),
    )


def test_start_refuses_an_independently_valid_cache_with_one_changed_byte(tmp_path):
    inputs = request(tmp_path)
    other = _with_cache_byte(inputs, "cache/receipt")
    assert other.public_cache.public_cache_identity != (
        inputs.public_cache.public_cache_identity
    )
    assert len(other.public_cache.read("cache/receipt")) == (
        len(inputs.public_cache.read("cache/receipt")) + 1
    )
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_CACHE$") as caught:
        build.prepare_world(other)
    assert_closed(caught.value, "SCENARIO_CACHE")


def test_start_repeats_the_same_scenario_hash_for_the_same_cache(tmp_path):
    inputs = request(tmp_path)
    first = build.prepare_world(inputs).scenario.plaintext_sha256
    second = build.prepare_world(inputs).scenario.plaintext_sha256
    assert first == second == digest(inputs.scenario_body)


def test_start_accepts_a_resealed_second_cache_with_a_different_scenario_hash(tmp_path):
    inputs = request(tmp_path)
    first = build.prepare_world(inputs).scenario.plaintext_sha256
    other = resealed_for_cache(_with_cache_byte(inputs, "cache/receipt"))
    second = build.prepare_world(other).scenario.plaintext_sha256
    assert second == digest(other.scenario_body)
    assert second != first
    assert json.loads(other.scenario_body)["public_cache_sha256"] == (
        other.public_cache.public_cache_identity
    )


def _snapshot(root):
    return {
        path.relative_to(root): None if path.is_dir() else digest(path.read_bytes())
        for path in root.rglob("*")
    }


@contextmanager
def watch(root, *, sealed=False):
    """Count even attempted starts and writes, including an erased output."""
    before = _snapshot(root)
    children = Counter()
    unexpected = []
    popen = subprocess.Popen
    profile = sys.getprofile()

    def child(argv, *args, **kwargs):
        if (
            sys._getframe(2).f_code is not history._git.__code__
            or Path(argv[0]).name != "git"
            or argv[11] not in GIT
            or sealed
        ):
            unexpected.append("child")
            raise AssertionError("unexpected child")
        children[argv[11]] += 1
        return popen(argv, *args, **kwargs)

    def forbid(*args, **kwargs):
        unexpected.append("side effect")
        raise AssertionError("unexpected side effect")

    def reader(function):
        def read(file, mode="r", *args, **kwargs):
            if sealed or (
                not isinstance(file, int) and any(flag in mode for flag in "xwa+")
            ):
                forbid()
            return function(file, mode, *args, **kwargs)

        return read

    raw_open = os.open

    def descriptor(path, flags, *args, **kwargs):
        if sealed or flags & (os.O_CREAT | os.O_TRUNC | os.O_WRONLY | os.O_RDWR):
            forbid()
        return raw_open(path, flags, *args, **kwargs)

    def trace(frame, event, arg):
        if (
            event == "c_call"
            and type(getattr(arg, "__self__", None)).__module__ == "random"
        ):
            unexpected.append("random draw")
        if event == "call":
            module = frame.f_globals.get("__name__", "")
            name = frame.f_code.co_name
            if module.startswith("eii_custodian.") and (
                name.startswith(("draw_", "generate_", "write_"))
                or name
                in {
                    "stream",
                    "build_december_stock",
                    "derive_spells",
                    "build_reference",
                    "month_records",
                    "build_presence",
                    "build_traffic_flows",
                    "convert_vehicle_trips",
                    "evaluate_fidelity",
                    "require_grant",
                    "require_world_producers" if not sealed else "prepare_world",
                }
            ):
                unexpected.append(name)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(subprocess, "Popen", child)
        patch.setattr(io, "open", reader(io.open))
        patch.setattr(builtins, "open", reader(builtins.open))
        patch.setattr(os, "open", descriptor)
        for action in (
            "mkdir",
            "rename",
            "replace",
            "remove",
            "unlink",
            "rmdir",
            "link",
            "symlink",
            "truncate",
            "system",
            "fork",
            "posix_spawn",
            "posix_spawnp",
        ):
            patch.setattr(os, action, forbid)
        sys.setprofile(trace)
        try:
            yield children
        finally:
            sys.setprofile(profile)
    assert not unexpected
    assert _snapshot(root) == before


@pytest.mark.parametrize("stop", [*STEPS, None])
def test_t2_order_and_first_refusal(tmp_path, monkeypatch, stop):
    inputs = request(tmp_path)
    seen = []
    prerequisites = []

    def spy(name, check):
        def call(*args, **kwargs):
            if name in STEPS:
                seen.append(name)
            else:
                prerequisites.append((name, len(seen)))
            if name == stop:
                raise SealedWorldError("SPEC_HISTORY")
            return check(*args, **kwargs)

        return call

    for name in (*STEPS, "anchor_from_cache", "world_names"):
        monkeypatch.setattr(build, name, spy(name, getattr(build, name)))
    with watch(tmp_path) as children:
        if stop is None:
            build.prepare_world(inputs)
        else:
            with pytest.raises(SealedWorldError, match=r"^SPEC_HISTORY$"):
                build.prepare_world(inputs)
    end = len(STEPS) if stop is None else STEPS.index(stop)
    assert seen == list(STEPS if stop is None else STEPS[: end + 1])
    assert prerequisites == [
        (name, step)
        for name, step in (("anchor_from_cache", 2), ("world_names", 4))
        if end >= step
    ]
    assert children == Counter(
        {key: count * ((end > 3) + (end > 6)) for key, count in GIT.items()}
    )


@pytest.mark.parametrize(
    "step,word",
    [
        ("require_start", "start_source"),
        ("require_empty_destinations", "REPRO_DESTINATION"),
        ("validate_manifest", "MANIFEST_SOURCE_CHAIN"),
        ("prepare_fidelity", "SPEC_HISTORY"),
        ("check_world_labels", "name_collision"),
        ("excluded_cells", "WORLD_INPUT"),
        ("admit_committed_scenario", "SCENARIO_COMMITMENT"),
        ("check_inventory", COLLISION),
        ("build_identity", "RECORD_SCALE"),
    ],
)
def test_t3_no_step_can_be_omitted(tmp_path, monkeypatch, step, word):
    from unittest.mock import Mock

    inputs = request(tmp_path)
    faults = {
        "require_start": dict(start=replace(inputs.start, sources=())),
        "require_empty_destinations": dict(destinations=(tmp_path, tmp_path)),
        "validate_manifest": dict(anchors=()),
        "prepare_fidelity": dict(run_commit="a" * 40),
        "check_world_labels": dict(inventories=named(inputs, "zone", "company_b")),
        "excluded_cells": dict(landmarks=inputs.landmarks[1:]),
        "admit_committed_scenario": dict(world="W1"),
        "check_inventory": dict(inventories=named(inputs, "district", "A")),
        "build_identity": dict(scale=Fraction(2)),
    }
    check = Mock(wraps=getattr(build, step))
    monkeypatch.setattr(build, step, check)
    with pytest.raises(WorldRefusal) as caught:
        build.prepare_world(replace(inputs, **faults[step]))
    check.assert_called_once()
    assert_closed(caught.value, word)


def test_t4_financial_centre_alone(tmp_path):
    inputs = request(tmp_path)
    inventory = named(inputs, "fc_register", "company_a")
    with pytest.raises(WorldRefusal, match=r"^name_collision$"):
        build.prepare_world(replace(inputs, inventories=inventory))


def test_t4_missing_financial_centre(tmp_path):
    inputs = request(tmp_path)
    rest = tuple(c for c in inputs.inventories if c.source_id != "fc_register")
    assert "fc_register_file" in {c.source_id for c in rest}
    with pytest.raises(SealedWorldError, match=r"^WORLD_NAME_INVENTORY$"):
        build.prepare_world(replace(inputs, inventories=rest))


def test_t4_hidden_duplicate_alone(tmp_path):
    inputs = request(tmp_path)
    places = built_places()
    rows = list(places.rows)
    rows[1] = replace(rows[1], name="company_b")
    hidden = places_names(replace(places, rows=tuple(rows)))
    assert hidden.names.count("company_b") == 1
    assert rows[1].fsq_place_id == places.duplicates[0].fsq_place_id
    assert all(place.row.name != "company_b" for place in places.eligible)
    inventory = tuple(
        hidden if c.source_id == hidden.source_id else c for c in inputs.inventories
    )
    with pytest.raises(WorldRefusal, match=r"^name_collision$"):
        build.prepare_world(replace(inputs, inventories=inventory))


@pytest.mark.parametrize("distance", [1, 2])
@pytest.mark.parametrize(
    "field,prefix,text,near",
    [
        ("label", "SYN-CANARY-", "ZEDQUM", "Zedqun"),
        ("marker", "CANARY-", "TESTZEDQXM", "Testzedqxn"),
    ],
)
def test_t4_canary_distance_from_manifest(
    tmp_path, distance, field, prefix, text, near
):
    document = scenario()
    document["plants"][-1][field] = prefix + text
    inputs = request(tmp_path, document, distance=distance)
    inventory = named(inputs, "fc_register", near)
    if distance == 1:
        assert build.prepare_world(replace(inputs, inventories=inventory))
    else:
        with pytest.raises(build.WorldBuildError, match=f"^{COLLISION}$"):
            build.prepare_world(replace(inputs, inventories=inventory))


def test_t4_legal_form_follows_shared_checker(tmp_path):
    document = scenario()
    document["plants"][-1]["label"] = "SYN-CANARY-ZEDQUM"
    inputs = request(tmp_path, document, distance=2)
    # The old checker trimmed legal forms. Today's checker retains every word.
    assert build.prepare_world(
        replace(inputs, inventories=named(inputs, "pub_place", "Zedqun W.L.L."))
    )
    with pytest.raises(build.WorldBuildError, match=f"^{COLLISION}$"):
        build.prepare_world(
            replace(inputs, inventories=named(inputs, "pub_place", "Zedqum W.L.L."))
        )


def test_t5_showcase_overrules_handed_flags(tmp_path):
    inputs = request(tmp_path, showcase=True)
    assert {"excluded_cells", "frame_cells"}.isdisjoint(f.name for f in fields(inputs))
    # Caller flags would leave the canary free and exclude only the footprint.
    grid = tuple(dict(row, excluded=(i == 4)) for i, row in enumerate(inputs.grid))
    with pytest.raises(SealedWorldError, match=r"^SCENARIO_EXCLUDED_CELL$"):
        build.prepare_world(replace(inputs, grid=grid))


def record(inputs):
    return json.loads(to_bytes(build.prepare_world(inputs).identity))


@pytest.mark.parametrize(
    "place,code",
    [
        (0, "WORLD_CACHE_FC_REGISTER_MISSING"),
        (1, "WORLD_CACHE_EVENTS_MISSING"),
        (2, "WORLD_CACHE_WEATHER_MISSING"),
    ],
)
def test_named_source_requires_its_cache_copy(tmp_path, place, code):
    inputs = request(tmp_path)
    for other in range(3):
        if other != place:
            inputs = _with_copy(inputs, other)
    prefix = "cache/" + inputs.start.sources[place].key + "/"
    old = inputs.public_cache
    members = tuple(e for e in old.members if not e.name.startswith(prefix))
    contents = tuple((n, b) for n, b in old.contents if not n.startswith(prefix))
    cache = VerifiedPublicCache(
        members,
        old.dependencies,
        public_cache_identity((*members, *old.dependencies)),
        contents,
    )
    with pytest.raises(build.WorldBuildError, match=f"^{code}$"):
        build.prepare_world(
            resealed_for_cache(
                replace(
                    inputs,
                    public_cache=cache,
                    public_cache_manifest=cache_manifest(cache),
                )
            )
        )


def test_record_contains_exactly_one_cache_identity(tmp_path):
    inputs = request(tmp_path)
    for place in range(3):
        inputs = _with_copy(inputs, place)
    public = record(inputs)["public_files"]
    assert [row for row in public if row[0] == "/public/cache_manifest"] == [
        ["/public/cache_manifest", inputs.public_cache.public_cache_identity]
    ]


@pytest.mark.parametrize(
    "field", ["projection", "receipt", "manifest", "venues", "crosswalk", "registry"]
)
@pytest.mark.parametrize("fault", ["missing", "changed", "present"])
def test_used_busyness_requires_every_entry(tmp_path, field, fault):
    from custodian.tests.cache_admission_fixtures import busyness_cache

    inputs = request(tmp_path)
    spec = busyness_cache(tmp_path / "hourly")
    files = dict(inputs.public_cache.contents)
    for item in fields(spec):
        entry = getattr(spec, item.name)
        files[entry.name] = (tmp_path / "hourly" / entry.name).read_bytes()
    entry = getattr(spec, field)
    if fault == "missing":
        del files[entry.name]
    elif fault == "changed":
        files[entry.name] += b" "
    entries = tuple(CacheEntry(n, digest(b)) for n, b in sorted(files.items()))
    cache = VerifiedPublicCache(
        tuple(e for e in entries if e.name.startswith("cache/")),
        tuple(e for e in entries if e.name.startswith("repo/")),
        public_cache_identity(entries),
        tuple(files.items()),
    )
    inputs = resealed_for_cache(
        replace(
            inputs,
            busyness=spec,
            public_cache=cache,
            public_cache_manifest=cache_manifest(cache),
        )
    )
    if fault == "present":
        assert "/public/start/off/busy_besttime" not in dict(
            record(inputs)["public_files"]
        )
    else:
        reason = (
            "WORLD_CACHE_BUSYNESS_MISSING" if fault == "missing" else "RECORD_BINDING"
        )
        with pytest.raises(WorldRefusal, match=f"^{reason}$"):
            build.prepare_world(inputs)


def test_missing_additional_source_uses_a_closed_code(tmp_path):
    from custodian.tests.worldgen import test_start_conditions as starts

    inputs = request(tmp_path)
    extra = starts._copy(tmp_path / "extra", "invented-source")
    inputs = replace(
        inputs,
        start=replace(
            inputs.start,
            sources=(*inputs.start.sources, extra),
            required_sources=inputs.start.required_sources | {extra.key},
        ),
        source_files=(
            *inputs.source_files,
            (starts._index(extra), starts._receipt(extra), starts._body(extra)),
        ),
    )
    with pytest.raises(WorldRefusal, match=r"^start_source$"):
        build.prepare_world(inputs)


def test_no_field_says_that_a_handed_over_source_is_off():
    """Decision 0098 item 4 knows no exception, so a caller has no way to say one."""
    assert {field.name for field in fields(build.StartInputs)} == {
        "decisions",
        "activity_map",
        "activity_sections",
        "isic",
        "words",
        "sources",
        "required_sources",
        "handed_sources",
    }


def test_only_the_busyness_of_venues_is_recorded_as_off(tmp_path):
    public = dict(record(request(tmp_path))["public_files"])
    assert [name for name in public if name.startswith("/public/start/off/")] == [
        "/public/start/off/busy_besttime"
    ]
    assert public["/public/start/off/busy_besttime"] == digest(b'"off"')


def test_busyness_is_off_or_a_whole_declaration(tmp_path):
    inputs = replace(request(tmp_path), busyness=None)
    with pytest.raises(build.WorldBuildError, match=r"^WORLD_SOURCE_DECLARATION$"):
        build.prepare_world(inputs)


def test_t6_record_uses_admitted_bytes(tmp_path):
    inputs = request(tmp_path)
    prepared = build.prepare_world(inputs)
    assert repr(prepared) == str(prepared) == "PreparedWorld()"
    with pytest.raises(FrozenInstanceError):
        prepared.scenario = None
    document = json.loads(to_bytes(prepared.identity))
    assert document["scenario_plaintext"] == [
        "/scenario/plain",
        digest(inputs.scenario_body),
    ]
    assert document["scenario_commitment"] == [
        "/scenario/commitment",
        digest(inputs.commitment_body),
    ]
    assert document["calibration_manifest"] == [
        "/world/manifest",
        digest(inputs.calibration_manifest),
    ]
    assert set(document["calibration_set"].values()) == {"absent"}
    assert set(document["calibration_set"]) == {
        "declaration",
        "companies",
        "workforce",
        "nationality_mix",
        "gender_mix",
        "salary_spread",
    }
    assert document["groups"] == document["group_list"] == "absent"
    assert document["seed"] == json.loads(inputs.scenario_body)["seed"]
    assert document["code_commit"] == inputs.run_commit
    assert document["scale"] == "1"
    assert document["command"] == list(inputs.command)
    assert record(inputs) == document
    assert not hasattr(prepared, "__dict__")
    specs = {item.name: item for item in prepared.fidelity.specifications.files}
    assert set(specs) == {
        MANIFEST,
        ROSTER,
        LABELS,
        SCORECARD,
        SCHEMA_PATH,
        COMMITMENT_PATH,
    }
    assert all(item.introduced_commit != inputs.run_commit for item in specs.values())
    public = dict(document["public_files"])
    for name, body in inputs.public_cache.contents:
        assert public["/public/" + name] == digest(body)
    for name in (LABELS, ROSTER, SCORECARD, SCHEMA_PATH):
        assert public["/public/" + name] == digest(
            (inputs.repository / name).read_bytes()
        )
    for path in (
        *inputs.decision_files,
        inputs.start.words,
        inputs.start.activity_map,
        inputs.start.activity_sections,
        *(path for paths in inputs.source_files for path in paths),
    ):
        assert digest(path.read_bytes()) in public.values()
    assert str(tmp_path) not in str(document)


@pytest.mark.parametrize(
    "field,word",
    [
        ("calibration_manifest", "SPEC_CHANGED"),
        ("commitment_body", "SCENARIO_COMMITMENT"),
        ("scenario_body", "SCENARIO_COMMITMENT"),
        ("public_cache_manifest", "RECORD_DIGEST"),
    ],
)
def test_t6_one_byte(tmp_path, field, word):
    inputs = request(tmp_path)
    changed = replace(inputs, **{field: getattr(inputs, field) + b" "})
    with pytest.raises(SealedWorldError, match=f"^{word}$"):
        build.prepare_world(changed)


@pytest.mark.parametrize(
    "name", [LABELS, MANIFEST, COMMITMENT_PATH, ROSTER, SCORECARD, SCHEMA_PATH]
)
def test_t6_frozen_file_byte(tmp_path, name):
    inputs = request(tmp_path)
    path = inputs.repository / name
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(SealedWorldError, match=r"^SPEC_CHANGED$"):
        build.prepare_world(inputs)


@pytest.mark.parametrize("name", ["cache/payload", "cache/receipt", "repo/registry"])
def test_t6_cache_byte(tmp_path, name):
    inputs = request(tmp_path)
    other = _with_cache_byte(inputs, name)
    if name == "cache/payload":
        with pytest.raises(WorldRefusal, match=r"^MANIFEST_SOURCE_CHAIN$"):
            build.prepare_world(other)
    else:
        with pytest.raises(SealedWorldError, match=r"^SCENARIO_CACHE$"):
            build.prepare_world(other)
        assert (
            record(resealed_for_cache(other))["build_identity_sha256"]
            != record(inputs)["build_identity_sha256"]
        )


def test_t6_handed_cache_hash_is_compared(tmp_path):
    inputs = request(tmp_path)
    object.__setattr__(inputs.public_cache, "public_cache_identity", "e" * 64)
    with pytest.raises(SealedWorldError, match=r"^RECORD_DIGEST$"):
        build.prepare_world(inputs)


def test_t6_unreferenced_cache_hash_is_compared(tmp_path):
    inputs = request(tmp_path, anchored=False)
    cache = inputs.public_cache
    bad = replace(cache.members[0], sha256="a" * 64)
    object.__setattr__(cache, "members", (bad, *cache.members[1:]))
    with pytest.raises(SealedWorldError, match=r"^RECORD_DIGEST$"):
        build.prepare_world(replace(inputs, anchors=()))


@pytest.mark.parametrize("place", range(3))
@pytest.mark.parametrize("which", ["index", "receipt", "payload"])
def test_t6_start_source_bytes(tmp_path, which, place):
    inputs = request(tmp_path)
    path = inputs.source_files[place][("index", "receipt", "payload").index(which)]
    original = record(inputs)
    path.write_bytes(path.read_bytes() + b" ")
    if which == "index":
        with pytest.raises(SealedWorldError, match=r"^RECORD_BINDING$"):
            record(inputs)
        assert (
            record(_with_copy(inputs, place))["build_identity_sha256"]
            != original["build_identity_sha256"]
        )
    else:
        with pytest.raises(WorldRefusal, match=r"^start_source$"):
            build.prepare_world(inputs)


@pytest.mark.parametrize("index", range(5))
def test_t6_start_files(tmp_path, index):
    inputs = request(tmp_path)
    path = (*inputs.decision_files, inputs.start.activity_map, inputs.start.words)[
        index
    ]
    original = record(inputs)
    old = path.read_bytes()
    path.write_bytes(old + b" " if index != 4 else old.replace(b"Nation", b"Natiom"))
    assert record(inputs)["build_identity_sha256"] != original["build_identity_sha256"]


def test_reviewed_table_is_bound_beside_map_and_one_byte_changes_record(tmp_path):
    inputs = request(tmp_path)
    table = tmp_path / "sections.csv"
    original = record(inputs)
    public = dict(original["public_files"])
    name = "/public/start/activity_sections"
    assert name in public
    assert public[name] == digest(table.read_bytes())
    names = [key for key, _value in build._start_files(inputs)]
    assert names[:4] == [
        "start/activity_map",
        "start/activity_sections",
        "start/words",
        "start/isic",
    ]
    table.write_bytes(table.read_bytes().replace(b"Invented", b"invented", 1))
    changed = record(inputs)
    assert dict(changed["public_files"])[name] == digest(table.read_bytes())
    assert changed["build_identity_sha256"] != original["build_identity_sha256"]


@pytest.mark.parametrize("part", ["decision", "index", "receipt", "body"])
def test_t6_wrong_start_file(tmp_path, part):
    inputs = request(tmp_path)
    if part == "decision":
        changed = replace(inputs, decision_files=inputs.decision_files[::-1])
    else:
        paths = list(inputs.source_files[0])
        paths[("index", "receipt", "body").index(part)] = inputs.start.words
        changed = replace(inputs, source_files=(tuple(paths), *inputs.source_files[1:]))
    with pytest.raises(SealedWorldError, match=r"^RECORD_BINDING$"):
        build.prepare_world(changed)


def test_t6_structured_inputs(tmp_path):
    inputs = request(tmp_path)
    district = replace(inputs.districts[0], name_en="B")
    grid = dict(inputs.grid[0], geometry=box(0, 0, 0.001, 0.002))
    building = dict(inputs.buildings[0], record_key="syn-building-b")
    isic = replace(inputs.start.isic, classes={"SYN": "A"})
    original = record(inputs)["build_identity_sha256"]
    changes = dict(
        start=replace(inputs.start, isic=isic),
        grid=(grid, *inputs.grid[1:]),
        districts=(district, *inputs.districts[1:]),
        landmarks=inputs.landmarks[::-1],
        buildings=(building,),
        inventories=named(inputs, "zone", "SYN Zaqnufey"),
        places=replace(inputs.places, manifest="/world/manifesx"),
        command=(*inputs.command, "x"),
        scale=Fraction(1, 2),
    )
    for field, value in changes.items():
        assert (
            record(replace(inputs, **{field: value}))["build_identity_sha256"]
            != original
        ), field


def test_t6_source_is_required_even_when_caller_omits_it(tmp_path):
    inputs = request(tmp_path)
    start = replace(inputs.start, sources=(), required_sources=frozenset())
    with pytest.raises(WorldRefusal, match=r"^start_source$"):
        build.prepare_world(replace(inputs, start=start))


def _dropped(inputs, place, *, asked):
    """The request without one source; `asked` says whether the caller still names it."""
    key = HANDED_OVER[place]
    assert inputs.start.sources[place].key == key
    left = [n for n in range(len(HANDED_OVER)) if n != place]
    required = inputs.start.required_sources
    return replace(
        inputs,
        start=replace(
            inputs.start,
            sources=tuple(inputs.start.sources[n] for n in left),
            required_sources=required if asked else required - {key},
        ),
        source_files=tuple(inputs.source_files[n] for n in left),
    )


@pytest.mark.parametrize("asked", [True, False])
@pytest.mark.parametrize("place", range(3), ids=HANDED_OVER)
def test_t6_each_handed_over_source_is_required_alone(tmp_path, place, asked):
    """The other two are whole and bound, so the missing one alone refuses."""
    inputs = request(tmp_path)
    build.prepare_world(inputs)
    with pytest.raises(WorldRefusal, match=r"^start_source$"):
        build.prepare_world(_dropped(inputs, place, asked=asked))


@pytest.mark.parametrize("place", range(3), ids=HANDED_OVER)
def test_t6_the_copy_of_another_source_does_not_stand_in(tmp_path, place):
    inputs = request(tmp_path)
    copies = list(inputs.start.sources)
    other = copies[(place + 1) % len(copies)]
    copies[place] = replace(other, key=HANDED_OVER[place])
    with pytest.raises(WorldRefusal, match=r"^start_source$"):
        build.prepare_world(
            replace(inputs, start=replace(inputs.start, sources=tuple(copies)))
        )


def _with_copy(inputs, place, *, change=lambda bodies: bodies):
    """The request whose cache also holds the files of one handed-over source."""
    source = inputs.start.sources[place]
    bodies = {
        f"cache/{source.key}/{path.relative_to(source.folder).as_posix()}": (
            path.read_bytes()
        )
        for path in inputs.source_files[place]
    }
    assert len(bodies) == 3
    old = inputs.public_cache
    prefix = f"cache/{source.key}/"
    files = {
        name: body for name, body in old.contents if not name.startswith(prefix)
    } | change(bodies)
    members = tuple(
        CacheEntry(name, digest(body))
        for name, body in sorted(files.items())
        if name.startswith("cache/")
    )
    changed = VerifiedPublicCache(
        members,
        old.dependencies,
        public_cache_identity((*members, *old.dependencies)),
        tuple(files.items()),
    )
    return resealed_for_cache(
        replace(
            inputs, public_cache=changed, public_cache_manifest=cache_manifest(changed)
        )
    )


@pytest.mark.parametrize("place", range(3), ids=HANDED_OVER)
def test_t6_the_cache_may_hold_the_very_copy_of_the_start(tmp_path, place):
    inputs = request(tmp_path, anchored=False)
    record(_with_copy(inputs, place))


@pytest.mark.parametrize("place", range(3), ids=HANDED_OVER)
@pytest.mark.parametrize("part", range(3), ids=["index", "receipt", "body"])
@pytest.mark.parametrize("fault", ["byte", "name", "missing", "more"])
def test_t6_the_cache_holds_no_other_copy_of_a_handed_over_source(
    tmp_path, place, part, fault
):
    """The start would name one copy and the movement would read another."""

    def change(bodies):
        name = list(bodies)[part]
        body = bodies[name]
        if fault == "byte":
            return bodies | {name: body + b" "}
        if fault == "more":
            return bodies | {name + ".other": body}
        left = {key: value for key, value in bodies.items() if key != name}
        return left if fault == "missing" else left | {name + ".other": body}

    inputs = request(tmp_path, anchored=False)
    with pytest.raises(SealedWorldError, match=r"^RECORD_BINDING$"):
        build.prepare_world(_with_copy(inputs, place, change=change))


@pytest.mark.parametrize("name", ["fc_register_file/index", "fc_register/file/index"])
def test_t6_a_longer_key_is_another_source(tmp_path, name):
    """Neither is a file of the source `fc_register`, though both begin like it."""
    inputs = request(tmp_path, anchored=False)
    record(
        _with_copy(
            inputs, 0, change=lambda bodies: bodies | {"cache/" + name: b"invented"}
        )
    )


def test_t6_the_handed_over_keys_stand_in_the_registry():
    """A key that the registry does not hold could never be handed over."""
    keys = {
        entry.key for entry in load_registry(ROOT / "custodian/publicdata/sources.yaml")
    }
    assert keys.issuperset(HANDED_OVER)
    assert build.HANDED_OVER == frozenset(HANDED_OVER)
    beneath = {
        key for key in keys for above in HANDED_OVER if key.startswith(above + "/")
    }
    assert beneath == build.KEYS_BENEATH


def assert_closed(error, word):
    assert error.args == (word,)
    assert str(error) == word
    assert repr(error) == f"{type(error).__name__}({word!r})"
    assert error.__cause__ is error.__context__ is None
    assert SENTINEL not in repr(vars(error))


WRONG = st.one_of(
    st.none(),
    st.booleans(),
    st.integers(),
    st.floats(),
    st.fractions(),
    st.text().map(lambda word: SENTINEL + word),
    st.binary().map(lambda body: SENTINEL.encode() + body),
    st.lists(st.text()),
    st.dictionaries(st.text(), st.integers()),
    st.tuples(st.text()),
    st.frozensets(st.integers()),
)


@given(value=WRONG)
def test_t7_wrong_request_and_error(value):
    with pytest.raises(SealedWorldError, match=r"^WORLD_INPUT$") as caught:
        build.prepare_world(value)
    assert_closed(caught.value, "WORLD_INPUT")
    assert_closed(build.WorldBuildError(value), "WORLD_INPUT")


FIELD_CODES = {
    "start": "WORLD_INPUT",
    "decision_files": "WORLD_INPUT",
    "source_files": "WORLD_INPUT",
    "destinations": "WORLD_INPUT",
    "repository": "SPEC_HISTORY",
    "run_commit": "SPEC_HISTORY",
    "public_cache": "MANIFEST_SOURCE_CHAIN",
    "public_cache_manifest": "RECORD_DIGEST",
    "calibration_manifest": "MANIFEST_SHAPE",
    "anchors": "MANIFEST_SOURCE_CHAIN",
    "scenario_body": "SCENARIO_SHAPE",
    "commitment_body": "SCENARIO_SHAPE",
    "world": "SCENARIO_COMMITMENT",
    "grid": "WORLD_INPUT",
    "districts": "WORLD_INPUT",
    "landmarks": "WORLD_INPUT",
    "buildings": "WORLD_INPUT",
    "inventories": "WORLD_NAME_INVENTORY",
    "places": "RECORD_SHAPE",
    "command": "RECORD_SHAPE",
    "scale": "RECORD_SCALE",
    "busyness": "WORLD_SOURCE_DECLARATION",
}


@pytest.mark.parametrize("field", FIELD_CODES)
def test_t7_each_field(tmp_path, field):
    inputs = request(tmp_path)
    assert set(FIELD_CODES) == {f.name for f in fields(inputs)}
    with pytest.raises(WorldRefusal, match=f"^{FIELD_CODES[field]}$") as caught:
        build.prepare_world(replace(inputs, **{field: None}))
    assert_closed(caught.value, FIELD_CODES[field])


@settings(deadline=None)
@given(field=st.sampled_from(sorted(FIELD_CODES)), payload=WRONG)
def test_t7_drawn_malformed_inputs(field, payload):
    with TemporaryDirectory() as folder:
        inputs = request(Path(folder))
        # Never replace a field with a valid instance of its own type.
        wrong = (
            {SENTINEL: payload}
            if type(payload) is type(getattr(inputs, field))
            else payload
        )
        with pytest.raises(WorldRefusal, match=f"^{FIELD_CODES[field]}$") as caught:
            build.prepare_world(replace(inputs, **{field: wrong}))
        assert_closed(caught.value, FIELD_CODES[field])


def test_t7_unexpected_exception_is_not_chained(tmp_path, monkeypatch):
    inputs = request(tmp_path)

    def broken(*args):
        raise OSError(SENTINEL)

    monkeypatch.setattr(build, "require_start", broken)
    with pytest.raises(SealedWorldError, match=r"^WORLD_INPUT$") as caught:
        build.prepare_world(inputs)
    assert_closed(caught.value, "WORLD_INPUT")


def test_t7_closed_build_words():
    assert build.unfinished_world_producers() == PRODUCERS
    for word in (*PRODUCERS, MOUNTS, COLLISION):
        assert_closed(build.WorldBuildError(word), word)
    assert_closed(build.WorldBuildError(SENTINEL), "WORLD_INPUT")
    assert build.REFUSALS == {
        *PRODUCERS,
        MOUNTS,
        COLLISION,
        "WORLD_REDUCED_UNAVAILABLE",
        "WORLD_SOURCE_DECLARATION",
        "WORLD_CACHE_FC_REGISTER_MISSING",
        "WORLD_CACHE_EVENTS_MISSING",
        "WORLD_CACHE_WEATHER_MISSING",
        "WORLD_CACHE_BUSYNESS_MISSING",
        "WORLD_CACHE_SOURCE_MISSING",
    }


@pytest.mark.parametrize("grant", [False, True])
def test_t8_build_stays_shut(tmp_path, monkeypatch, grant):
    inputs = request(tmp_path)
    prepared = build.prepare_world(inputs)
    assert prepared.scenario.body == inputs.scenario_body
    if grant:
        monkeypatch.setattr(build, "require_world_mounts", lambda: None)
    word = PRODUCERS[0] if grant else MOUNTS
    with watch(tmp_path, sealed=True) as children:
        for supplied in (inputs, None, SENTINEL):
            with pytest.raises(build.WorldBuildError, match=f"^{word}$") as caught:
                build.build_sealed_world(supplied)
            assert_closed(caught.value, word)
    assert children == Counter()


def test_t6_wrong_frozen_roster(tmp_path):
    inputs = request(tmp_path, wrong_roster=True)
    with pytest.raises(SealedWorldError, match=r"^SPEC_CHANGED$"):
        build.prepare_world(inputs)


def test_t7_bad_anchors(tmp_path):
    inputs = request(tmp_path, anchored=False)
    with pytest.raises(WorldRefusal, match=r"^MANIFEST_SOURCE_CHAIN$"):
        build.prepare_world(replace(inputs, anchors=(inputs.anchors[0][:-1],)))


def test_t7_missing_public_cache_with_no_anchors(tmp_path):
    inputs = request(tmp_path, anchored=False)
    with pytest.raises(WorldRefusal, match=r"^MANIFEST_SOURCE_CHAIN$"):
        build.prepare_world(replace(inputs, anchors=(), public_cache=None))


@pytest.mark.parametrize(
    "field,word",
    [
        ("decision_files", "WORLD_INPUT"),
        ("source_files", "WORLD_INPUT"),
        ("destinations", "WORLD_INPUT"),
        ("inventories", "WORLD_NAME_INVENTORY"),
        ("anchors", "MANIFEST_SOURCE_CHAIN"),
        ("grid", "WORLD_INPUT"),
        ("districts", "WORLD_INPUT"),
        ("landmarks", "WORLD_INPUT"),
        ("buildings", "WORLD_INPUT"),
        ("scenario_body", "SCENARIO_SHAPE"),
        ("commitment_body", "SCENARIO_SHAPE"),
        ("public_cache_manifest", "RECORD_DIGEST"),
    ],
)
def test_t7_mutable_lookalikes(tmp_path, field, word):
    inputs = request(tmp_path)
    value = getattr(inputs, field)
    wrong = bytearray(value) if isinstance(value, bytes) else list(value)
    with pytest.raises(WorldRefusal, match=f"^{word}$") as caught:
        build.prepare_world(replace(inputs, **{field: wrong}))
    assert_closed(caught.value, word)


@pytest.mark.parametrize("field", ["request", "start", "places"])
def test_t7_untyped_lookalikes(tmp_path, field):
    inputs = request(tmp_path)
    value = inputs if field == "request" else getattr(inputs, field)
    wrong = SimpleNamespace(**{f.name: getattr(value, f.name) for f in fields(value)})
    changed = wrong if field == "request" else replace(inputs, **{field: wrong})
    word = "RECORD_SHAPE" if field == "places" else "WORLD_INPUT"
    with pytest.raises(WorldRefusal, match=f"^{word}$") as caught:
        build.prepare_world(changed)
    assert_closed(caught.value, word)


class _ForgetsTheOthers(frozenset):
    """A set of keys that drops what is added to it."""

    def __or__(self, other):
        return frozenset(self)


class _AnyKey(str):
    """A key that equals every other key."""

    __hash__ = str.__hash__

    def __eq__(self, other):
        return True


def _unproved(copy):
    """The key of a real source on a copy that nobody keeps."""
    return replace(copy, identity="0" * 64)


def _start_lookalike(inputs, fault):
    """The start with one part of another type, and copies that do not verify."""
    copies = tuple(_unproved(copy) for copy in inputs.start.sources)
    files = inputs.source_files
    if fault == "once":
        return replace(inputs.start, sources=iter(copies)), ()
    if fault == "list":
        return replace(inputs.start, sources=list(inputs.start.sources)), files
    if fault == "copy":
        first, *others = inputs.start.sources
        named = SimpleNamespace(
            **{f.name: getattr(first, f.name) for f in fields(first)}
        )
        return replace(inputs.start, sources=(named, *others)), files
    if fault == "key":
        first, *others = inputs.start.sources
        named = replace(first, key=_AnyKey(first.key))
        return replace(inputs.start, sources=(named, *others)), files
    if fault == "identity":
        first, *others = inputs.start.sources
        named = replace(first, identity=_AnyKey(first.identity))
        return replace(inputs.start, sources=(named, *others)), files
    if fault == "forgets":
        return (
            replace(inputs.start, sources=(), required_sources=_ForgetsTheOthers()),
            (),
        )
    assert fault == "files"
    return inputs.start, tuple(list(paths) for paths in files)


@pytest.mark.parametrize(
    "fault", ["once", "list", "copy", "key", "identity", "forgets", "files"]
)
def test_t7_no_part_of_the_start_is_a_lookalike(tmp_path, fault):
    """A list that is read once would leave the checks behind it with nothing."""
    inputs = request(tmp_path)
    build.prepare_world(inputs)
    start, files = _start_lookalike(inputs, fault)
    with pytest.raises(WorldRefusal, match=r"^WORLD_INPUT$") as caught:
        build.prepare_world(replace(inputs, start=start, source_files=files))
    assert_closed(caught.value, "WORLD_INPUT")


@pytest.mark.parametrize("word", [SENTINEL, "start_source"])
def test_t7_no_foreign_word_or_cause(tmp_path, monkeypatch, word):
    def broken(*args):
        raise WorldRefusal(word) from ValueError(SENTINEL)

    inputs = request(tmp_path)
    monkeypatch.setattr(build, "require_start", broken)
    expected = "WORLD_INPUT" if word == SENTINEL else word
    with pytest.raises(WorldRefusal, match=f"^{expected}$") as caught:
        build.prepare_world(inputs)
    assert_closed(caught.value, expected)


def test_t7_manifest_source_chain_requires_tuple(tmp_path):
    inputs = request(tmp_path)
    with pytest.raises(WorldRefusal, match=r"^MANIFEST_SOURCE_CHAIN$"):
        build.prepare_world(replace(inputs, anchors=(list(inputs.anchors[0]),)))


def test_t7_bad_cache_role_without_anchors(tmp_path):
    inputs = request(tmp_path, anchored=False)
    cache = inputs.public_cache
    swapped = replace(cache, members=cache.dependencies, dependencies=cache.members)
    with pytest.raises(WorldRefusal, match=r"^MANIFEST_SOURCE_CHAIN$"):
        build.prepare_world(replace(inputs, public_cache=swapped, anchors=()))


def test_t7_damaged_refusal_is_closed(tmp_path, monkeypatch):
    inputs = request(tmp_path)

    def broken(*args):
        error = SealedWorldError()
        error.args = ()
        raise error from ValueError(SENTINEL)

    monkeypatch.setattr(build, "require_start", broken)
    with pytest.raises(SealedWorldError, match=r"^WORLD_INPUT$") as caught:
        build.prepare_world(inputs)
    assert_closed(caught.value, "WORLD_INPUT")


def test_t6_wrong_index_with_identical_contents(tmp_path):
    inputs = request(tmp_path)
    index, receipt, body = inputs.source_files[0]
    other = tmp_path / "other-index.json"
    other.write_bytes(index.read_bytes())
    with pytest.raises(SealedWorldError, match=r"^RECORD_BINDING$"):
        build.prepare_world(
            replace(
                inputs,
                source_files=((other, receipt, body), *inputs.source_files[1:]),
            )
        )


@pytest.mark.parametrize("damaged", [False, True])
def test_t7_only_closed_failures_escape(tmp_path, monkeypatch, damaged):
    inputs = request(tmp_path)

    def broken(*args):
        if damaged:
            error = SealedWorldError()
            error.args = ()
            raise error from OSError(SENTINEL)
        raise OSError(SENTINEL)

    monkeypatch.setattr(build, "require_start", broken)
    with pytest.raises((SealedWorldError, OSError, IndexError)) as caught:
        build.prepare_world(inputs)
    assert type(caught.value) is SealedWorldError
    assert_closed(caught.value, "WORLD_INPUT")
