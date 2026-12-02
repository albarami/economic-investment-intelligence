"""Invented native ladders, canonical archives and per-date metadata bindings."""

import json
from copy import deepcopy
from dataclasses import replace
from types import SimpleNamespace

import pytest
from custodian.tests.test_gis_snapshot import (
    BOUNDARY_RECEIPT,
    JPEG,
    STAMP,
    Clock,
    all_dates_acquisition,
    metadata,
)
from custodian.tests.test_gis_snapshot import (
    isolated_machine_lock as isolated_machine_lock,
)
from custodian.tests.test_gis_snapshot import (
    no_network as no_network,
)
from hypothesis import given
from hypothesis import strategies as st
from shapely.geometry import box

from eii_custodian.publicdata.fetch.transport import Response
from eii_custodian.publicdata.gis import snapshot_policy as policy
from eii_custodian.publicdata.gis import snapshot_release as release
from eii_custodian.publicdata.gis import snapshot_runner as runner
from eii_custodian.publicdata.gis.snapshot_archive import (
    canonical,
    digest,
    read_checked,
)
from eii_custodian.publicdata.gis.snapshot_scheme import read_scheme

RATIOS = (2000, 1000, 500, 250, 100, 50, 25, 10, 5, 2.5, 1)
DECLARED = {
    "OLD": tuple(range(1, 11)),
    "NEW": tuple(range(11)),
    "GAP": (*range(8), 9, 10),
}


def ladder(kind, cap=0.533):
    document = json.loads(metadata())
    ratios = [RATIOS[n] for n in DECLARED[kind]] + (
        [0.5, 0.25] if kind == "NEW" else [0.5]
    )
    document["tileInfo"]["lods"] = [
        {"level": n, "resolution": cap * ratio} for n, ratio in enumerate(ratios)
    ]
    return canonical(document)


@pytest.mark.parametrize("kind", ["OLD", "NEW", "GAP"])
def test_t1_native_ladder(kind):
    scheme = read_scheme(ladder(kind))
    assert scheme.levels == DECLARED[kind]
    assert len(scheme.resolutions) == 11
    assert scheme.native_levels == tuple(
        DECLARED[kind].index(n) if n in DECLARED[kind] else None for n in range(11)
    )
    assert scheme.resolutions == tuple(
        0.533 * RATIOS[n] if n in DECLARED[kind] else None for n in range(11)
    )


@pytest.mark.parametrize(
    "case,reason",
    [
        ("unknown", "metadata_resolution"),
        ("duplicate_canonical", "metadata_levels"),
        ("no_cap", "metadata_levels"),
        ("duplicate_native", "metadata_levels"),
        ("increasing", "metadata_resolution"),
    ],
)
def test_t2_inner_codes(case, reason):
    document = json.loads(ladder("NEW"))
    lods = document["tileInfo"]["lods"]
    if case == "unknown":
        lods[0]["resolution"] *= 1.1
    elif case == "duplicate_canonical":
        lods[0]["resolution"] = lods[1]["resolution"] * (1 + 0.0000001)
    elif case == "no_cap":
        lods[10]["resolution"] = 0.4
    elif case == "duplicate_native":
        lods[1]["level"] = lods[0]["level"]
    else:
        lods[1]["resolution"] = lods[0]["resolution"] * 2
    with pytest.raises(policy.SnapshotRefusal, match="^" + reason + "$"):
        read_scheme(canonical(document))


@pytest.mark.parametrize("kind,native", [("OLD", 9), ("NEW", 10)])
def test_t3_tile_native_archive_canonical(tmp_path, kind, native):
    urls = []
    body = ladder(kind)
    clock = Clock()

    def transport(url):
        urls.append(url)
        return Response(url, body if url.endswith("?f=json") else JPEG, ())

    manifests = runner.acquire(
        tmp_path,
        "1995-02",
        box(1, 1800, 2, 1801),
        "a" * 64,
        transport,
        policy.Pacer(clock.time, clock.sleep),
        lambda: STAMP,
        lambda: None,
        levels=(10,),
        boundary_receipt=BOUNDARY_RECEIPT,
    )
    assert urls == [
        policy.service_url("1995-02") + "?f=json",
        policy.tile_url("1995-02", native, 0, 0),
    ]
    assert manifests[0][0] == 10
    completion = read_checked(tmp_path / "1995-02/level-10/completion", manifests[0][1])
    assert json.loads(completion.body)["enumeration"]["level"] == 10
    shard = runner.Archive(
        tmp_path / "1995-02/level-10", json.loads(completion.body)["enumeration"]
    ).read_shard(0)
    assert all(member["name"].startswith("10/") for member in shard.sidecar["members"])


@pytest.fixture
def mixed_run(tmp_path, monkeypatch, capsys):
    bodies = {
        policy.service_url(date) + "?f=json": canonical(
            dict(
                json.loads(ladder(("OLD", "GAP", "NEW")[n % 3])),
                description=f"invented date {date}",
            )
        )
        for n, date in enumerate(policy.SERVICES)
    }
    urls = []
    acquired = all_dates_acquisition(
        tmp_path,
        monkeypatch,
        metadata_by_url=bodies,
        requests=urls,
        review=False,
    )
    return acquired, bodies, urls, capsys.readouterr().out


def test_t4_per_date_manifest_and_removed_level(mixed_run):
    (root, _, _, complete, _, _), bodies, _, _ = mixed_run
    for date in policy.SERVICES:
        levels = {
            str(n)
            for n in DECLARED[
                ("OLD", "GAP", "NEW")[list(policy.SERVICES).index(date) % 3]
            ]
        }
        assert set(complete["dates"][date]) == levels
        assert set(complete["coverage"][date]) == levels
        for level, identity in complete["dates"][date].items():
            completion = json.loads(
                read_checked(
                    root / date / f"level-{int(level):02d}" / "completion", identity
                ).body
            )
            assert completion["enumeration"]["date"] == date
            assert completion["enumeration"]["level"] == int(level)
    assert len(release.reviewed_inputs({})[1]) == sum(
        len(read_scheme(b).levels) for b in bodies.values()
    )
    incomplete = deepcopy(complete)
    date = next(iter(policy.SERVICES))
    incomplete["dates"][date].pop("1")
    incomplete["coverage"][date].pop("1")
    body = canonical(incomplete)
    runner.publish_public(
        root / "all-dates",
        body,
        runner.public_chain("all-dates", "all-dates", STAMP),
        digest(body),
    )
    (root / "release-selection.json").write_text(
        json.dumps({"manifest_sha256": digest(body)})
    )
    with pytest.raises(policy.SnapshotRefusal, match=r"^release_selection_incomplete$"):
        release.reviewed_inputs({})


def test_t5_one_metadata_read_and_exact_receipt(mixed_run):
    (root, _, _, complete, _, _), bodies, urls, _output = mixed_run
    for date in policy.SERVICES:
        url = policy.service_url(date) + "?f=json"
        assert urls.count(url) == 1
        for level, identity in complete["dates"][date].items():
            directory = root / date / f"level-{int(level):02d}"
            enumeration = json.loads(
                read_checked(directory / "completion", identity).body
            )["enumeration"]
            metadata_input = read_checked(
                directory / "inputs/metadata", enumeration["metadata_sha256"]
            )
            assert metadata_input.sha256 == digest(bodies[url])
            assert metadata_input.body == bodies[url]
    tiles = [url for url in urls if "/tile/" in url]
    assert len(urls) == 11 + len(tiles)


def test_t6_undeclared_lines_no_directories_or_requests(mixed_run, capsys):
    (root, _, _, complete, _, _), bodies, urls, output = mixed_run
    lines = [line for line in output.splitlines() if " undeclared " in line]
    expected = []
    for date in policy.SERVICES:
        url = policy.service_url(date) + "?f=json"
        levels = read_scheme(bodies[url]).levels
        missing = [n for n in range(11) if n not in levels]
        expected.append(
            f"gis_imagery_history undeclared date={date} levels="
            + (",".join(map(str, missing)) or "none")
            + f" metadata_sha256={digest(bodies[url])}"
        )
        for level in missing:
            assert not (root / date / f"level-{level:02d}").exists()
            assert str(level) not in complete["dates"][date]
            assert str(level) not in complete["coverage"][date]
        native = {read_scheme(bodies[url]).native_levels[n] for n in levels}
        assert all(
            int(u.split("/tile/")[1].split("/")[0]) in native
            for u in urls
            if u.startswith(policy.service_url(date) + "/tile/")
        )
    assert lines == expected


@pytest.mark.parametrize("field", ["date", "url"])
def test_metadata_response_binding_refuses_one_foreign_field(tmp_path, field):
    response = runner.MetadataResponse(
        "1995-02", policy.service_url("1995-02") + "?f=json", ladder("OLD"), STAMP
    )
    response = replace(
        response,
        **{
            field: "2003-05"
            if field == "date"
            else policy.service_url("2003-05") + "?f=json"
        },
    )
    with pytest.raises(policy.SnapshotRefusal, match=r"^metadata_scheme_changed$"):
        runner.acquire(
            tmp_path,
            "1995-02",
            box(1, 1800, 2, 1801),
            "a" * 64,
            lambda url: pytest.fail("transport reached"),
            policy.Pacer(),
            lambda: STAMP,
            lambda: None,
            boundary_receipt=BOUNDARY_RECEIPT,
            metadata_response=response,
        )


def test_metadata_response_retains_retrieval_time_without_request(tmp_path):
    response = runner.MetadataResponse(
        "1995-02", policy.service_url("1995-02") + "?f=json", ladder("OLD"), STAMP
    )
    clock = Clock()
    urls = []

    def transport(url):
        urls.append(url)
        return Response(url, JPEG, ())

    ((level, identity),) = runner.acquire(
        tmp_path,
        "1995-02",
        box(1, 1800, 2, 1801),
        "a" * 64,
        transport,
        policy.Pacer(clock.time, clock.sleep),
        lambda: "2026-11-21T00:00:00Z",
        lambda: None,
        boundary_receipt=BOUNDARY_RECEIPT,
        levels=(10,),
        metadata_response=response,
    )
    directory = tmp_path / "1995-02" / f"level-{level:02d}"
    enumeration = json.loads(read_checked(directory / "completion", identity).body)[
        "enumeration"
    ]
    stored = read_checked(directory / "inputs/metadata", enumeration["metadata_sha256"])
    assert stored.body == response.body
    assert stored.sidecar["retrieved_utc"] == STAMP
    assert urls == [policy.tile_url("1995-02", 9, 0, 0)]


@given(st.floats(min_value=0.521, max_value=0.539), st.sets(st.integers(0, 9)))
def test_generated_canonical_subsets_and_compatibility(cap, subset):
    document = json.loads(ladder("NEW", cap))
    selected = sorted(subset | {10})
    document["tileInfo"]["lods"] = [
        {"level": native, "resolution": cap * RATIOS[level]}
        for native, level in enumerate(selected)
    ]
    scheme = read_scheme(canonical(document))
    assert scheme.levels == tuple(selected)
    assert scheme.compatible(read_scheme(ladder("NEW", cap)))
    assert not scheme.compatible(replace(scheme, x=scheme.x + 1))
    different = list(scheme.resolutions)
    different[10] = cap + 0.0001
    assert not scheme.compatible(replace(scheme, resolutions=tuple(different)))


@pytest.mark.parametrize(
    "case,reason",
    [
        ("two_caps", "metadata_levels"),
        ("two_equal_caps", "metadata_levels"),
        ("negative_native", "metadata_levels"),
        ("boolean_native", "metadata_levels"),
        ("zero", "metadata_resolution"),
        ("empty", "metadata_levels"),
        ("malformed", "metadata_incompatible"),
    ],
)
def test_metadata_shape_and_level_edges(case, reason):
    document = json.loads(ladder("NEW"))
    lods = document["tileInfo"]["lods"]
    if case in {"two_caps", "two_equal_caps"}:
        lods[11]["resolution"] = 0.532 if case == "two_caps" else lods[10]["resolution"]
    elif case == "negative_native":
        lods[0]["level"] = -1
    elif case == "boolean_native":
        lods[0]["level"] = False
    elif case == "zero":
        lods[-1]["resolution"] = 0
    elif case == "empty":
        document["tileInfo"]["lods"] = []
    else:
        document.pop("tileInfo")
    with pytest.raises(policy.SnapshotRefusal, match="^" + reason + "$"):
        read_scheme(canonical(document))


@pytest.mark.parametrize("field", ["date", "level"])
def test_supervisor_refuses_completion_identity(mixed_run, monkeypatch, capsys, field):
    read = runner.read_checked

    def changed(directory, identity):
        snapshot = read(directory, identity)
        if directory.name == "completion":
            body = json.loads(snapshot.body)
            body["enumeration"][field] = "2003-05" if field == "date" else -1
            return SimpleNamespace(body=canonical(body))
        return snapshot

    monkeypatch.setattr(runner, "read_checked", changed)
    assert runner.run({}) == 1
    output = capsys.readouterr().out
    assert "gis_imagery_history release_selection_identity;" in output, output


def test_acquire_refuses_missing_native_mapping(tmp_path, monkeypatch):
    scheme = read_scheme(ladder("NEW"))
    native = (*scheme.native_levels[:10], None)
    monkeypatch.setattr(
        runner, "read_scheme", lambda body: replace(scheme, native_levels=native)
    )
    clock = Clock()
    with pytest.raises(policy.SnapshotRefusal, match=r"^metadata_level_missing$"):
        runner.acquire(
            tmp_path,
            "1995-02",
            box(1, 1800, 2, 1801),
            "a" * 64,
            lambda url: Response(url, ladder("NEW"), ()),
            policy.Pacer(clock.time, clock.sleep),
            lambda: STAMP,
            lambda: None,
            levels=(10,),
            boundary_receipt=BOUNDARY_RECEIPT,
        )


@pytest.mark.parametrize(
    "case,reason",
    [
        ("format", "metadata_tile_format"),
        ("crs", "metadata_crs"),
        ("number", "metadata_number"),
        ("extent", "metadata_extent"),
        ("decode", "metadata_incompatible"),
    ],
)
def test_existing_metadata_refusals_keep_exact_codes(case, reason):
    document = json.loads(ladder("NEW"))
    if case == "format":
        document["tileInfo"]["rows"] = 256
    elif case == "crs":
        document["tileInfo"]["spatialReference"]["wkid"] = 4326
    elif case == "number":
        document["tileInfo"]["origin"]["x"] = "invalid"
    elif case == "extent":
        document["fullExtent"]["xmax"] = 0
    body = b"{" if case == "decode" else canonical(document)
    with pytest.raises(policy.SnapshotRefusal, match="^" + reason + "$"):
        read_scheme(body)
