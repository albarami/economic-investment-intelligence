"""Joined S4-T05 preflight with invented inputs, no producer substitution."""

import json
from dataclasses import replace
from pathlib import Path

import pytest
from custodian.tests.repository_root import repository_root
from custodian.tests.test_publicdata_behaviour import _entry
from custodian.tests.worldgen import test_start_conditions as starts
from custodian.tests.worldgen.sealed_world_helpers import (
    canonical,
    commitments,
    digest,
    history,
    scenario,
)
from custodian.tests.worldgen.test_calibration_manifest_gate import SOURCE
from custodian.tests.worldgen.test_name_inventory_world import SOURCES, parts
from custodian.tests.worldgen.test_open_ground import fixture as outlines
from custodian.tests.worldgen.test_sealed_world_manifest import anchor, registry_body

import h3
from eii_custodian.mobility.hourly import public_cache_identity
from eii_custodian.mobility.models import CacheEntry, VerifiedPublicCache
from eii_custodian.publicdata.fetch.receipts import sidecar_for
from eii_custodian.worldgen.build import (
    Places,
    WorldBuildError,
    WorldInputs,
    build_sealed_world,
    prepare_world,
)
from eii_custodian.worldgen.calibration.manifest import ManifestError
from eii_custodian.worldgen.input_record import INPUT_PARTS, to_bytes
from eii_custodian.worldgen.scenario import COMMITMENT_PATH
from eii_custodian.worldgen.sealed import SealedWorldError

ROOT = repository_root(Path(__file__))
LABELS = "custodian/worldgen/employment/labels.json"
MANIFEST = "custodian/worldgen/calibration_manifest.yaml"
ROSTER = "custodian/worldgen/calibration_fit_roster.yaml"
SCORECARD = "custodian/mobility/scorecard.yaml"

# What slice two handed over to slice four (decision 0098 items 4 and 5): the register
# of the financial centre, the first event calendar and the hours of the weather.
HANDED_OVER = (
    "fc_register",
    "events_visit_qatar",
    "weather_openmeteo/2024-2025/point",
)


def anchored_cache():
    source = anchor()
    entry = replace(
        _entry(),
        key=source.file_key,
        source_id=source.source_id,
        publisher=source.publisher,
        title_en=source.dataset,
        licence_id=source.licence,
    )
    side = sidecar_for(
        entry,
        digest=source.sha256,
        nbytes=len(source.payload),
        fetch_url=source.url,
        fetch_host="example.invalid",
        retrieved_utc=source.retrieved_on + "T00:00:00Z",
        publisher=entry.publisher,
        source_modified="",
        row_count=None,
        terms_sha256="",
    )
    bodies = (
        ("cache/payload", source.payload),
        ("cache/receipt", canonical(side)),
        ("repo/registry", registry_body(entry)),
    )
    entries = tuple(CacheEntry(name, digest(body)) for name, body in bodies)
    return VerifiedPublicCache(
        entries[:2], entries[2:], public_cache_identity(entries), bodies
    ), ((entry, *entries),)


def cache():
    admitted, _ = anchored_cache()
    bodies = dict(admitted.contents)
    bodies["cache/payload"] = b"invented unrelated payload"
    return updated_cache(admitted, bodies.items())


def cache_manifest(admitted):
    return canonical(
        sorted(
            (vars(e) for e in (*admitted.members, *admitted.dependencies)),
            key=lambda row: row["name"],
        )
    )


def request(
    tmp_path,
    document=None,
    *,
    anchored=True,
    distance=1,
    showcase=False,
    wrong_roster=False,
):
    root = tmp_path / "repo"
    manifest = (
        f"name.min_edit_distance: {{status: ASSUMED, value: {distance}, "
        f"range: [{distance}], sweep: [{distance}]}}\n"
    ).encode()
    if anchored:
        manifest += SOURCE
    public_cache, anchors = anchored_cache()
    copies = tuple(starts._copy(tmp_path / "incoming", key) for key in HANDED_OVER)
    start = replace(
        starts._world(tmp_path, copies=copies), required_sources=frozenset(HANDED_OVER)
    )
    source_files = tuple(
        (starts._index(copy), starts._receipt(copy), starts._body(copy))
        for copy in copies
    )
    bodies = dict(public_cache.contents)
    for copy, paths in zip(copies, source_files, strict=True):
        bodies.update(
            (
                f"cache/{copy.key}/{path.relative_to(copy.folder).as_posix()}",
                path.read_bytes(),
            )
            for path in paths
        )
    members = tuple(
        CacheEntry(name, digest(body))
        for name, body in sorted(bodies.items())
        if name.startswith("cache/")
    )
    public_cache = VerifiedPublicCache(
        members,
        public_cache.dependencies,
        public_cache_identity((*members, *public_cache.dependencies)),
        tuple(bodies.items()),
    )
    grid, districts, landmarks, buildings = outlines()
    document = document or scenario()
    document["public_cache_sha256"] = public_cache.public_cache_identity
    for plant in document["plants"]:
        index = {"syn-cell-a": 5, "syn-cell-c": 6, "syn-cell-d": 7}[plant["cell"]]
        if showcase and plant["kind"] == "canary":
            index = 0
        plant["cell"] = h3.int_to_str(grid[index]["cell"])
    body = canonical(document)
    _, head = history(
        root,
        {
            MANIFEST: manifest,
            LABELS: (ROOT / LABELS).read_bytes(),
            ROSTER: (ROOT / ROSTER).read_bytes() + (b" " if wrong_roster else b""),
            SCORECARD: (ROOT / SCORECARD).read_bytes(),
            COMMITMENT_PATH: commitments(body),
        },
    )
    return WorldInputs(
        start=start,
        decision_files=tuple(sorted(start.decisions.iterdir())),
        source_files=source_files,
        destinations=(tmp_path / "left", tmp_path / "right"),
        repository=root,
        run_commit=head,
        public_cache=public_cache,
        public_cache_manifest=cache_manifest(public_cache),
        calibration_manifest=manifest,
        anchors=anchors,
        scenario_body=body,
        commitment_body=commitments(body),
        world="W0",
        grid=tuple(grid),
        districts=tuple(districts),
        landmarks=tuple(landmarks),
        buildings=tuple(buildings),
        inventories=parts(),
        places=Places(
            "/public",
            "/world/manifest",
            "/scenario/plain",
            "/scenario/commitment",
            frozenset({"public", "world", "scenario"}),
        ),
        command=("bwrap", "--ro-bind", "/world", "/world"),
        busyness="off",
    )


def test_joined_preflight_binds_every_admitted_input(tmp_path):
    inputs = request(tmp_path)
    prepared = prepare_world(inputs)
    assert prepared.manifest.parameter("test.anchor").status == "ANCHORED"
    body = to_bytes(prepared.identity)
    assert prepared.scenario.plaintext_sha256 in body.decode()
    assert prepared.manifest.sha256 in body.decode()
    assert inputs.public_cache.public_cache_identity in body.decode()
    assert set(json.loads(body)) == INPUT_PARTS | {"build_identity_sha256"}
    assert prepared.fidelity.plan.roster
    with pytest.raises(WorldBuildError, match=r"^WORLD_MOUNT_ROLES_OI185$"):
        build_sealed_world(inputs)


def test_uncommitted_manifest_refuses_join_before_candidate_access(tmp_path):
    inputs = request(tmp_path)
    with pytest.raises(SealedWorldError, match=r"^SPEC_CHANGED$"):
        prepare_world(
            replace(inputs, calibration_manifest=inputs.calibration_manifest + b"\n")
        )


def test_hand_built_anchor_outside_cache_is_refused(tmp_path):
    unrelated = cache()
    inputs = replace(
        request(tmp_path, anchored=False),
        public_cache=unrelated,
        public_cache_manifest=cache_manifest(unrelated),
    )
    invented = anchor()
    assert invented.sha256 not in {
        entry.sha256 for entry in inputs.public_cache.members
    }
    with pytest.raises(ManifestError, match=r"^MANIFEST_SOURCE_CHAIN$"):
        prepare_world(replace(inputs, anchors=(invented,)))


def test_anchor_tuple_requires_payload_membership(tmp_path):
    inputs = request(tmp_path)
    with pytest.raises(ManifestError, match=r"^MANIFEST_SOURCE_CHAIN$"):
        unrelated = cache()
        prepare_world(
            replace(
                inputs,
                public_cache=unrelated,
                public_cache_manifest=cache_manifest(unrelated),
            )
        )


def test_public_anchor_digest_is_in_build_identity(tmp_path):
    prepared = prepare_world(request(tmp_path, anchored=False))
    source = anchor()
    # The key is longer than the name of its source: one cannot stand for the other.
    assert (source.source_id, source.file_key) == ("test_public", "test_public/first")
    expected = digest(canonical([["test_public/first", source.sha256]]))
    public = dict(json.loads(to_bytes(prepared.identity))["public_files"])
    assert public["/public/public_anchors"] == expected


def test_anchor_from_t09_admitted_public_cache(tmp_path):
    from eii_custodian.mobility.cache_admission import admit_public_cache
    from eii_custodian.worldgen.calibration.manifest import anchor_from_cache

    fixture, anchors = anchored_cache()
    entry, payload, receipt, registry = anchors[0]
    cache_root = tmp_path / "cache"
    repository_root = tmp_path / "repo"
    cache_root.mkdir()
    repository_root.mkdir()
    for item, root in (
        (payload, cache_root),
        (receipt, cache_root),
        (registry, repository_root),
    ):
        (root / item.name.split("/", 1)[1]).write_bytes(fixture.read(item.name))
    admitted = admit_public_cache(
        cache_root,
        repository_root,
        (payload, receipt),
        (registry,),
        required_members=(payload.name, receipt.name),
        required_dependencies=(registry.name,),
    )
    assert anchor_from_cache(admitted, entry, payload, receipt, registry) == anchor()


@pytest.mark.parametrize("field", ["publisher", "licence_id"])
def test_invented_entry_with_valid_cache_bytes_is_refused(tmp_path, field):
    inputs = request(tmp_path)
    entry, payload, receipt, registry = inputs.anchors[0]
    forged = replace(entry, **{field: "caller_invented_attribution"})
    with pytest.raises(ManifestError, match=r"^MANIFEST_SOURCE_CHAIN$"):
        prepare_world(replace(inputs, anchors=((forged, payload, receipt, registry),)))


def updated_cache(cache, bodies):
    hashes = {name: digest(body) for name, body in bodies}
    members = tuple(replace(e, sha256=hashes[e.name]) for e in cache.members)
    dependencies = tuple(replace(e, sha256=hashes[e.name]) for e in cache.dependencies)
    return replace(
        cache,
        members=members,
        dependencies=dependencies,
        contents=tuple(bodies),
        public_cache_identity=public_cache_identity((*members, *dependencies)),
    )


def resealed_for_cache(inputs):
    """Give an invented changed cache its own prior scenario commitment."""
    document = json.loads(inputs.scenario_body)
    document["public_cache_sha256"] = inputs.public_cache.public_cache_identity
    body = canonical(document)
    root = inputs.repository.with_name(inputs.repository.name + "-resealed")
    _, head = history(
        root,
        {
            name: (inputs.repository / name).read_bytes()
            for name in (MANIFEST, LABELS, ROSTER, SCORECARD)
        }
        | {COMMITMENT_PATH: commitments(body)},
    )
    return replace(
        inputs,
        repository=root,
        run_commit=head,
        scenario_body=body,
        commitment_body=commitments(body),
    )


@pytest.mark.parametrize("field", ["publisher", "licence_id"])
def test_caller_attribution_cannot_replace_admitted_registry(tmp_path, field):
    inputs = request(tmp_path)
    bodies = dict(inputs.public_cache.contents)
    registry = json.loads(bodies["repo/registry"])
    # Entry and receipt agree on invented attribution; the admitted registry
    # contradicts it. Payload and receipt bytes are unchanged and valid.
    registry["sources"][0][field] = "Different invented registry attribution"
    bodies["repo/registry"] = canonical(registry)
    cache = updated_cache(inputs.public_cache, bodies.items())
    entry, payload, receipt, _registry = inputs.anchors[0]
    registry_entry = next(e for e in cache.dependencies if e.name == "repo/registry")
    assert dict(cache.contents)["cache/payload"] == bodies["cache/payload"]
    assert dict(cache.contents)["cache/receipt"] == bodies["cache/receipt"]
    with pytest.raises(ManifestError, match=r"^MANIFEST_SOURCE_CHAIN$"):
        prepare_world(
            replace(
                inputs,
                public_cache=cache,
                public_cache_manifest=cache_manifest(cache),
                anchors=((entry, payload, receipt, registry_entry),),
            )
        )


@pytest.mark.parametrize("field", ["publisher", "licence_id", "key", "source_id"])
def test_forged_entry_and_matching_receipt_cannot_override_registry(tmp_path, field):
    inputs = request(tmp_path)
    entry, payload, receipt, registry = inputs.anchors[0]
    forged = replace(entry, **{field: "caller_invented_attribution"})
    bodies = dict(inputs.public_cache.contents)
    sidecar = json.loads(bodies[receipt.name])
    sidecar[field] = getattr(forged, field)
    bodies[receipt.name] = canonical(sidecar)
    cache = updated_cache(inputs.public_cache, bodies.items())
    admitted_receipt = next(e for e in cache.members if e.name == receipt.name)
    assert cache.read(payload.name) == inputs.public_cache.read(payload.name)
    assert cache.read(registry.name) == inputs.public_cache.read(registry.name)
    with pytest.raises(ManifestError, match=r"^MANIFEST_SOURCE_CHAIN$"):
        prepare_world(
            replace(
                inputs,
                public_cache=cache,
                public_cache_manifest=cache_manifest(cache),
                anchors=((forged, payload, admitted_receipt, registry),),
            )
        )


@pytest.mark.parametrize(
    "plant", ["stub", "unknown", "duplicate", "malformed", "encoding"]
)
def test_anchor_registry_uses_complete_validated_document(tmp_path, plant):
    inputs = request(tmp_path)
    entry, payload, receipt, registry = inputs.anchors[0]
    bodies = dict(inputs.public_cache.contents)
    document = json.loads(bodies[registry.name])
    if plant == "stub":
        document = {"source_id": entry.source_id}
    elif plant == "unknown":
        document["sources"][0]["undeclared"] = "invented"
    elif plant == "duplicate":
        document["sources"].append(document["sources"][0])
    bodies[registry.name] = (
        b"sources: ["
        if plant == "malformed"
        else b"\xff"
        if plant == "encoding"
        else canonical(document)
    )
    cache = updated_cache(inputs.public_cache, bodies.items())
    admitted_registry = next(e for e in cache.dependencies if e.name == registry.name)
    with pytest.raises(ManifestError, match=r"^MANIFEST_SOURCE_CHAIN$"):
        prepare_world(
            replace(
                inputs,
                public_cache=cache,
                public_cache_manifest=cache_manifest(cache),
                anchors=((entry, payload, receipt, admitted_registry),),
            )
        )


@pytest.mark.parametrize("name", ["repo/registry", "cache/receipt", "cache/payload"])
def test_anchor_requires_cache_roles_not_only_union_membership(tmp_path, name):
    inputs = request(tmp_path)
    entries = (*inputs.public_cache.members, *inputs.public_cache.dependencies)
    members = tuple(e for e in inputs.public_cache.members if e.name != name)
    dependencies = tuple(e for e in inputs.public_cache.dependencies if e.name != name)
    selected = next(e for e in entries if e.name == name)
    contents = inputs.public_cache.contents
    if name in {"cache/payload", "cache/receipt"}:
        dependencies = (*dependencies, selected)
        if name == "cache/payload":
            unused = b"invented unrelated member"
            members = (*members, CacheEntry("cache/unused", digest(unused)))
            contents = (*contents, ("cache/unused", unused))
    else:
        members = (*members, selected)
        unused = b"invented unrelated dependency"
        dependencies = (*dependencies, CacheEntry("repo/unused", digest(unused)))
        contents = (*contents, ("repo/unused", unused))
    cache = replace(
        inputs.public_cache,
        members=tuple(sorted(members, key=lambda e: e.name)),
        dependencies=tuple(sorted(dependencies, key=lambda e: e.name)),
        contents=contents,
        public_cache_identity=public_cache_identity((*members, *dependencies)),
    )
    with pytest.raises(ManifestError, match=r"^MANIFEST_SOURCE_CHAIN$"):
        prepare_world(
            replace(
                inputs, public_cache=cache, public_cache_manifest=cache_manifest(cache)
            )
        )


def named(inputs, family, name):
    return tuple(
        replace(item, names=(name,)) if item.source_id == family else item
        for item in inputs.inventories
    )


def test_canary_prefix_is_not_a_real_name_component(tmp_path):
    inputs = request(tmp_path, anchored=False)
    inventories = named(inputs, "pub_place", "Canary")
    assert prepare_world(replace(inputs, anchors=(), inventories=inventories))


@pytest.mark.parametrize(
    "field,prefix,suffix",
    [
        ("label", "SYN-CANARY-", "INVENTED_ZEDQUN"),
        ("marker", "CANARY-", "TESTZEDQXN"),
    ],
)
@pytest.mark.parametrize("family", sorted(SOURCES))
@pytest.mark.parametrize("column", ["name_en", "name_ar"])
def test_canary_names_use_every_inventory_and_both_columns(
    tmp_path, field, prefix, suffix, family, column
):
    document = scenario()
    document["plants"][-1][field] = prefix + suffix
    inputs = replace(request(tmp_path, document, anchored=False), anchors=())
    name = "Invented Zedqun" if field == "label" else "Testzedqxn"
    row = {"name_en": "", "name_ar": "", column: name}
    contribution = next(c for c in inputs.inventories if c.source_id == family)
    inventories = tuple(
        replace(item, names=tuple(row.values())) if item is contribution else item
        for item in inputs.inventories
    )
    with pytest.raises(WorldBuildError, match=r"^WORLD_NAME_COLLISION$"):
        prepare_world(replace(inputs, inventories=inventories))
