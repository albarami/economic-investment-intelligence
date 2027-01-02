"""AC7: continuous integration uses hand-made fixtures and never the fetched values."""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest
from custodian.tests.cache_admission_fixtures import busyness_cache, dump, put, stale

from eii_custodian.mobility.models import MobilityRefusal


def test_hourly_maker_requires_a_verified_cache(tmp_path, monkeypatch):
    from eii_custodian.mobility.cache_admission import bind_hourly_calibration

    spec = busyness_cache(tmp_path)

    def forbidden(*args, **kwargs):
        raise AssertionError("maker attempted an unverified read")

    monkeypatch.setattr(Path, "read_bytes", forbidden)
    with pytest.raises(MobilityRefusal, match=r"^cache_identity_mismatch$"):
        bind_hourly_calibration(None, spec, "off", minimum_venues=3)


@pytest.mark.parametrize("field", ["bytes", "receipt_sha256", "source_modified"])
def test_preverified_weather_keeps_snapshot_checks(tmp_path, field):
    import json

    from custodian.tests.cache_admission_fixtures import weather_cache

    from eii_custodian.mobility.cache_admission import (
        _admitted,
        read_weather_calibration,
    )

    spec = weather_cache(tmp_path)
    index = json.loads((tmp_path / spec.index.name).read_bytes())
    index[field] = 1 if field == "bytes" else "invented-mismatch"
    spec = replace(spec, index=put(tmp_path, spec.index.name, dump(index)))
    cache = _admitted(tmp_path / "cache", tmp_path / "repo", spec, None)
    with pytest.raises(MobilityRefusal, match=r"^cache_schema$"):
        read_weather_calibration(
            tmp_path / "cache", tmp_path / "repo", spec, verified=cache
        )


def test_verified_path_refuses_write_modes(tmp_path):
    from pathlib import PurePosixPath

    from eii_custodian.mobility.cache_admission import _admitted, _VerifiedPath

    spec = busyness_cache(tmp_path)
    cache = _admitted(tmp_path / "cache", tmp_path / "repo", spec, None)
    view = _VerifiedPath(cache, PurePosixPath(spec.projection.name))
    with pytest.raises(MobilityRefusal, match=r"^cache_identity_mismatch$"):
        view.open("wb")


def test_hourly_maker_replays_only_verified_bytes(tmp_path, monkeypatch):
    from dataclasses import fields

    from custodian.tests.cache_admission_fixtures import weather_cache

    from eii_custodian.mobility.cache_admission import (
        admit_public_cache,
        bind_hourly_calibration,
        read_hourly_calibration,
        read_weather_calibration,
    )
    from eii_custodian.mobility.hourly import pooled_shape_weights

    spec = busyness_cache(tmp_path)
    weather_spec = weather_cache(tmp_path)
    entries = {getattr(s, f.name) for s in (spec, weather_spec) for f in fields(s)}
    members = tuple(e for e in entries if e.name.startswith("cache/"))
    dependencies = tuple(e for e in entries if e.name.startswith("repo/"))
    cache = admit_public_cache(
        tmp_path / "cache",
        tmp_path / "repo",
        members,
        dependencies,
        required_members=tuple(e.name for e in members),
        required_dependencies=tuple(e.name for e in dependencies),
    )
    expected = pooled_shape_weights(
        read_hourly_calibration(
            tmp_path / "cache",
            tmp_path / "repo",
            spec,
            verified=cache,
            minimum_venues=3,
        )
    )
    source = read_weather_calibration(
        tmp_path / "cache", tmp_path / "repo", weather_spec, verified=cache
    ).source

    def forbidden(*args, **kwargs):
        raise AssertionError("verified replay reopened a folder")

    with monkeypatch.context() as patch:
        patch.setattr(Path, "open", forbidden)
        patch.setattr(Path, "read_bytes", forbidden)
        patch.setattr(Path, "exists", forbidden)
        bound = bind_hourly_calibration(cache, spec, weather_spec, minimum_venues=3)
        assert tuple(bound) == expected
        assert bound.public_cache_identity == cache.public_cache_identity
        assert bound.projection == spec.projection
        assert bound.weather_source == source
        assert bound.weather_status == "used"
        off = bind_hourly_calibration(cache, spec, "off", minimum_venues=3)
        assert off.weather_spec == "off"
        assert off.weather_status == "off"
        assert off.weather_source is None
        assert tuple(off) == expected


def test_cached_busyness_is_pooled_before_request(tmp_path: Path):
    from eii_custodian.mobility.cache_admission import read_hourly_calibration

    spec = busyness_cache(tmp_path)
    result = read_hourly_calibration(
        tmp_path / "cache", tmp_path / "repo", spec, minimum_venues=3
    )
    day = result.day("retail", "weekday")
    assert day.pooled and day.kept_venues == 3
    assert day.shares[:3] == (Fraction(1, 40), Fraction(3, 80), Fraction(1, 16))
    assert result.minimum == 3
    # A raw average of unequal venue levels is not the equal-venue shape.
    assert Fraction(32, 1280) != day.shares[1]
    assert result.input_entry == spec.projection


@pytest.mark.parametrize(
    ("plant", "reason"),
    [
        ("stale", "cache_identity_mismatch"),
        ("unmatched", "unmapped_category"),
        ("manifest", "cache_identity_mismatch"),
        ("source", "cache_identity_mismatch"),
    ],
)
def test_busyness_admission_plants(tmp_path: Path, plant, reason):
    from eii_custodian.mobility.cache_admission import read_hourly_calibration

    spec = busyness_cache(tmp_path, unmatched=plant == "unmatched")
    if plant == "stale":
        spec = stale(spec)
    if plant == "manifest":
        spec = replace(
            spec,
            manifest=put(
                tmp_path,
                spec.manifest.name,
                dump(dict(table="pub_venue_busyness", table_sha256="0" * 64)),
            ),
        )
    if plant == "source":
        source = __import__("json").loads((tmp_path / spec.receipt.name).read_bytes())
        source["source_id"] = "unreviewed"
        spec = replace(spec, receipt=put(tmp_path, spec.receipt.name, dump(source)))
    with pytest.raises(MobilityRefusal, match=f"^{reason}$"):
        read_hourly_calibration(
            tmp_path / "cache", tmp_path / "repo", spec, minimum_venues=3
        )


def test_single_venue_is_flat_unanchored_fallback(tmp_path: Path):
    from eii_custodian.mobility.cache_admission import read_hourly_calibration
    from eii_custodian.mobility.hourly import pooled_shape_weights

    spec = busyness_cache(tmp_path, venues=1)
    result = read_hourly_calibration(
        tmp_path / "cache", tmp_path / "repo", spec, minimum_venues=3
    )
    assert all(not day.pooled for day in result.days)
    assert all(
        row.weight == 1 and row.pooled is False for row in pooled_shape_weights(result)
    )
    forged = replace(result, days=(replace(result.days[0], pooled=True),))
    with pytest.raises(MobilityRefusal, match="missing_calibration"):
        pooled_shape_weights(forged)


def test_cached_weather_uses_validator_then_seasonal_profiles(tmp_path: Path):
    from custodian.tests.cache_admission_fixtures import weather_cache

    from eii_custodian.mobility.cache_admission import read_weather_calibration
    from eii_custodian.mobility.inputs import admit_weather_input

    spec = weather_cache(tmp_path)
    result = read_weather_calibration(tmp_path / "cache", tmp_path / "repo", spec)
    assert result.weather.profiles.regular == tuple(Decimal(h) for h in range(24))
    assert result.weather.profiles.summer == tuple(Decimal(30 + h) for h in range(24))
    assert result.source.source_id == "weather_openmeteo"
    assert result.source.sha256 == spec.snapshot.sha256
    assert result.source.licence == "CC-BY-4.0"
    with pytest.raises(MobilityRefusal, match="weather_datetime"):
        admit_weather_input("2024-01-01")


@pytest.mark.parametrize(
    ("plant", "reason"),
    [
        ("absent", "cache_schema"),
        ("units", "cache_schema"),
        ("shift", "cache_schema"),
        ("receipt", "cache_identity_mismatch"),
        ("outside", "cache_identity_mismatch"),
    ],
)
def test_weather_admission_plants(tmp_path: Path, plant, reason):
    from custodian.tests.cache_admission_fixtures import weather_cache

    from eii_custodian.mobility.cache_admission import read_weather_calibration

    spec = weather_cache(tmp_path, plant=plant)
    if plant == "receipt":
        (tmp_path / spec.receipt.name).write_bytes(b"altered")
    if plant == "outside":
        spec = replace(spec, snapshot=replace(spec.snapshot, name="cache/../outside"))
    with pytest.raises(MobilityRefusal, match=f"^{reason}$"):
        read_weather_calibration(tmp_path / "cache", tmp_path / "repo", spec)


def test_weather_reader_has_no_network_or_writer(tmp_path: Path, monkeypatch):
    import socket

    from custodian.tests.cache_admission_fixtures import weather_cache

    from eii_custodian.mobility.cache_admission import read_weather_calibration
    from eii_custodian.publicdata.grids import build

    spec = weather_cache(tmp_path)

    def forbidden(*args, **kwargs):
        raise AssertionError("network or cache write attempted")

    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(build, "build_grids", forbidden)
    monkeypatch.setattr(Path, "write_bytes", forbidden)
    monkeypatch.setattr(Path, "write_text", forbidden)
    assert read_weather_calibration(tmp_path / "cache", tmp_path / "repo", spec).weather


def test_verified_cache_identity_contract(tmp_path: Path):
    from eii_custodian.mobility.cache_admission import (
        admit_public_cache,
        read_hourly_calibration,
    )
    from eii_custodian.mobility.hourly import public_cache_identity
    from eii_custodian.mobility.models import VerifiedPublicCache

    spec = busyness_cache(tmp_path)
    members = (spec.projection, spec.receipt, spec.manifest)
    dependencies = (spec.venues, spec.crosswalk, spec.registry)

    def admit(ms=members, ds=dependencies):
        return admit_public_cache(
            tmp_path / "cache",
            tmp_path / "repo",
            ms,
            ds,
            required_members=tuple(e.name for e in members),
            required_dependencies=tuple(e.name for e in dependencies),
        )

    value = admit()
    assert type(value) is VerifiedPublicCache
    assert value.members == tuple(sorted(members, key=lambda e: e.name))
    assert value.public_cache_identity == public_cache_identity(
        (*members, *dependencies)
    )
    assert (
        admit(tuple(reversed(members))).public_cache_identity
        == value.public_cache_identity
    )
    assert read_hourly_calibration(
        tmp_path / "cache", tmp_path / "repo", spec, verified=value, minimum_venues=3
    ) == read_hourly_calibration(
        tmp_path / "cache", tmp_path / "repo", spec, verified=value, minimum_venues=3
    )
    original = value.read(spec.projection.name)
    (tmp_path / spec.projection.name).write_bytes(b"replaced after admission")
    assert value.read(spec.projection.name) == original
    with pytest.raises(MobilityRefusal, match="cache_identity_mismatch"):
        admit()
    with pytest.raises(MobilityRefusal, match="cache_identity_mismatch"):
        admit(ds=dependencies[:-1])
    for ms in (
        (*members, members[0]),
        (replace(members[0], name="cache/../escape"), *members[1:]),
    ):
        with pytest.raises(MobilityRefusal, match="cache_identity_mismatch"):
            admit(ms)
    changed = busyness_cache(tmp_path, changed=True)
    second = admit_public_cache(
        tmp_path / "cache",
        tmp_path / "repo",
        (changed.projection, changed.receipt, changed.manifest),
        dependencies,
        required_members=tuple(e.name for e in members),
        required_dependencies=tuple(e.name for e in dependencies),
    )
    assert second.public_cache_identity != value.public_cache_identity


def test_missing_dependency_refuses_without_fallback(monkeypatch):
    from eii_custodian.mobility import cache_admission

    def missing(name):
        raise ImportError("invented missing S2 module")

    monkeypatch.setattr(cache_admission, "import_module", missing)
    with pytest.raises(MobilityRefusal, match="missing_dependency"):
        cache_admission._dependency("eii_custodian.publicdata.busyness.review")


@pytest.mark.sandbox
def test_cached_weather_uses_allowed_read_only_sandbox(tmp_path: Path):
    from custodian.tests.cache_admission_fixtures import (
        run_weather_sandbox,
        weather_cache,
    )

    spec = weather_cache(tmp_path)
    result = run_weather_sandbox(tmp_path, spec)
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert result.stdout.splitlines() == [
        "weather profiles admitted",
        "cache read-only",
        "outside refused",
        "network refused",
    ]


def test_conflicting_dependency_union_refuses(tmp_path: Path):
    from custodian.tests.cache_admission_fixtures import weather_cache

    from eii_custodian.mobility.cache_admission import (
        _cache_union,
        declare_hourly_shape_weather,
    )
    from eii_custodian.mobility.models import CacheEntry

    first = CacheEntry("repo/review/sources.yaml", "a" * 64)
    second = replace(first, sha256="b" * 64)
    assert _cache_union((first, first)) == (first,)
    with pytest.raises(MobilityRefusal, match="cache_identity_mismatch"):
        _cache_union((first, second))
    hourly = busyness_cache(tmp_path)
    weather = weather_cache(tmp_path)
    declaration = declare_hourly_shape_weather(
        tmp_path / "cache",
        tmp_path / "repo",
        hourly,
        weather_spec=weather,
        minimum_venues=3,
    )
    assert declaration.weather_source.sha256 == weather.snapshot.sha256


@pytest.mark.parametrize("route", ["calibration", "declaration"])
def test_weather_provenance_has_no_dated_hours(tmp_path: Path, route: str):
    from dataclasses import asdict

    from custodian.tests.cache_admission_fixtures import weather_cache

    from eii_custodian.mobility.cache_admission import (
        declare_hourly_shape_weather,
        read_weather_calibration,
    )

    spec = weather_cache(tmp_path)
    roots = tmp_path / "cache", tmp_path / "repo"
    if route == "calibration":
        result = read_weather_calibration(*roots, spec)
        source = result.source
    else:
        result = declare_hourly_shape_weather(
            *roots, busyness_cache(tmp_path), weather_spec=spec, minimum_venues=3
        )
        source = result.weather_source
    assert set(vars(source)) == {
        "publisher",
        "dataset",
        "licence",
        "basis",
        "retrieval_date",
        "source_id",
        "sha256",
    }
    assert asdict(source) == {
        "publisher": "Fixture Publisher",
        "dataset": "Invented hourly temperatures",
        "licence": "CC-BY-4.0",
        "basis": "provider_terms",
        "retrieval_date": "2026-01-15T00:00:00Z",
        "source_id": "weather_openmeteo",
        "sha256": spec.snapshot.sha256,
    }

    # The only timestamp allowed anywhere in either result is retrieval.
    def check(value):
        if isinstance(value, dict):
            for key, item in value.items():
                check(key)
                check(item)
        elif isinstance(value, tuple):
            for item in value:
                check(item)
        elif isinstance(value, str):
            assert "2024-" not in value and "2025-" not in value
        else:
            assert type(value) in (Decimal, bool)

    check(asdict(result))


def test_unmatched_venue_is_absent_from_refusal(tmp_path: Path):
    from eii_custodian.mobility.cache_admission import read_hourly_calibration

    spec = busyness_cache(tmp_path, unmatched=True)
    with pytest.raises(MobilityRefusal) as caught:
        read_hourly_calibration(
            tmp_path / "cache", tmp_path / "repo", spec, minimum_venues=3
        )
    assert caught.value.reason == "unmapped_category"
    assert str(caught.value) == "unmapped_category"
    assert "fixture-venue-0" not in repr(caught.value)


def test_closed_dependencies_and_spec_types(tmp_path: Path):
    from eii_custodian.mobility import cache_admission as admission

    with pytest.raises(MobilityRefusal, match=r"^missing_dependency$"):
        admission._dependency("unlisted")
    for reader, options in (
        (admission.read_hourly_calibration, {"minimum_venues": 3}),
        (admission.read_weather_calibration, {}),
    ):
        with pytest.raises(MobilityRefusal, match=r"^missing_dependency$"):
            reader(tmp_path, tmp_path, object(), **options)


@pytest.mark.parametrize(
    ("member", "body", "code"),
    [
        ("receipt", b"{", "input_unparsable"),
        ("receipt", b"[]", "input_unparsable"),
        ("registry", b"sources: [", "missing_provenance"),
        ("registry", b"sources: []", "missing_provenance"),
        ("venues", b"wrong-header", "cache_schema"),
    ],
)
def test_unusable_member_refusals(tmp_path: Path, member, body, code):
    from eii_custodian.mobility.cache_admission import read_hourly_calibration

    spec = busyness_cache(tmp_path)
    entry = put(tmp_path, getattr(spec, member).name, body)
    with pytest.raises(MobilityRefusal, match=f"^{code}$"):
        read_hourly_calibration(
            tmp_path / "cache",
            tmp_path / "repo",
            replace(spec, **{member: entry}),
            minimum_venues=3,
        )


def test_verified_membership_cannot_be_substituted(tmp_path: Path):
    from eii_custodian.mobility.cache_admission import (
        admit_public_cache,
        read_hourly_calibration,
    )

    spec = busyness_cache(tmp_path)
    roots = tmp_path / "cache", tmp_path / "repo"
    members = (spec.projection, spec.receipt, spec.manifest)
    dependencies = (spec.venues, spec.crosswalk, spec.registry)
    names = tuple(e.name for e in members)
    reviews = tuple(e.name for e in dependencies)
    with pytest.raises(MobilityRefusal, match=r"^cache_identity_mismatch$"):
        admit_public_cache(
            *roots,
            members,
            dependencies,
            required_members=(),
            required_dependencies=reviews,
        )
    verified = admit_public_cache(
        *roots,
        members,
        dependencies,
        required_members=names,
        required_dependencies=reviews,
    )
    with pytest.raises(MobilityRefusal, match=r"^cache_identity_mismatch$"):
        read_hourly_calibration(*roots, spec, verified=object(), minimum_venues=3)
    with pytest.raises(MobilityRefusal, match=r"^cache_identity_mismatch$"):
        read_hourly_calibration(
            *roots, stale(spec), verified=verified, minimum_venues=3
        )
    with pytest.raises(MobilityRefusal, match=r"^cache_identity_mismatch$"):
        replace(verified, public_cache_identity="0" * 64)
    with pytest.raises(MobilityRefusal, match=r"^cache_identity_mismatch$"):
        replace(verified, contents=(*verified.contents, verified.contents[0]))
    with pytest.raises(MobilityRefusal, match=r"^cache_identity_mismatch$"):
        replace(verified, contents=(verified.contents[1], *verified.contents[1:]))
    key, body = verified.contents[0]
    with pytest.raises(MobilityRefusal, match=r"^cache_identity_mismatch$"):
        replace(verified, contents=((key, body + b"!"), *verified.contents[1:]))
    with pytest.raises(MobilityRefusal, match=r"^cache_identity_mismatch$"):
        verified.read("cache/absent")


@pytest.mark.parametrize(
    ("field", "code"),
    [
        ("summer", "missing_calibration"),
        ("key", "missing_calibration"),
        ("index", "cache_identity_mismatch"),
        ("snapshot", "cache_identity_mismatch"),
    ],
)
def test_weather_binding_refusals(tmp_path: Path, field, code, monkeypatch):
    import json

    from custodian.tests.cache_admission_fixtures import weather_cache

    from eii_custodian.mobility.cache_admission import read_weather_calibration
    from eii_custodian.publicdata.grids import build

    spec = weather_cache(tmp_path)
    if field == "summer":
        name = spec.configuration.name
        body = (tmp_path / name).read_bytes().replace(b"1 June", b"32 June")
        spec = replace(spec, configuration=put(tmp_path, name, body))
    if field == "key":
        name = spec.registry.name
        registry = json.loads((tmp_path / name).read_bytes())
        registry["sources"][0]["key"] = "weather_openmeteo/2024-2025/other"
        spec = replace(spec, registry=put(tmp_path, name, dump(registry)))
    if field == "index":
        spec = replace(spec, index=put(tmp_path, spec.index.name, dump({})))
    if field == "snapshot":
        original = build.cached_bytes

        def changed(cache, entry):
            body, receipt = original(cache, entry)
            return body + b" ", receipt

        monkeypatch.setattr(build, "cached_bytes", changed)
    with pytest.raises(MobilityRefusal, match=f"^{code}$"):
        read_weather_calibration(tmp_path / "cache", tmp_path / "repo", spec)


def test_cache_member_path_must_be_canonical(tmp_path: Path):
    from eii_custodian.mobility.cache_admission import _read

    member = put(tmp_path, "cache/example", b"invented")
    roots = tmp_path / "cache", tmp_path / "repo"
    assert _read(*roots, member) == b"invented"
    with pytest.raises(MobilityRefusal, match=r"^cache_identity_mismatch$"):
        _read(*roots, replace(member, name="cache//example"))


def test_cache_membership_rejects_one_altered_byte(tmp_path: Path):
    from eii_custodian.mobility.cache_admission import admit_public_cache

    member = put(tmp_path, "cache/example", b"0")
    dependency = put(tmp_path, "repo/example", b"1")
    (tmp_path / member.name).write_bytes(b"1")
    with pytest.raises(MobilityRefusal, match=r"^cache_identity_mismatch$"):
        admit_public_cache(
            tmp_path / "cache",
            tmp_path / "repo",
            (member,),
            (dependency,),
            required_members=(member.name,),
            required_dependencies=(dependency.name,),
        )


def test_busyness_method_must_match_even_with_a_valid_digest(tmp_path: Path):
    import json

    from eii_custodian.mobility.cache_admission import read_hourly_calibration

    spec = busyness_cache(tmp_path)
    name = spec.manifest.name
    document = json.loads((tmp_path / name).read_bytes())
    document["method"] = "unreviewed"
    changed = replace(spec, manifest=put(tmp_path, name, dump(document)))
    with pytest.raises(MobilityRefusal, match=r"^cache_identity_mismatch$"):
        read_hourly_calibration(
            tmp_path / "cache", tmp_path / "repo", changed, minimum_venues=3
        )


def test_verified_cache_rejects_a_repeated_body_key(tmp_path: Path):
    from eii_custodian.mobility.hourly import public_cache_identity
    from eii_custodian.mobility.models import VerifiedPublicCache

    one = put(tmp_path, "cache/member", b"a")
    two = put(tmp_path, "repo/member", b"b")
    identity = public_cache_identity((one, two))
    cache = VerifiedPublicCache(
        (one,), (two,), identity, ((one.name, b"a"), (two.name, b"b"))
    )
    with pytest.raises(MobilityRefusal, match=r"^cache_identity_mismatch$"):
        replace(cache, contents=((one.name, b"a"), (one.name, b"b")))


def test_preverified_crosswalk_must_have_the_requested_digest(tmp_path: Path):
    from eii_custodian.mobility.cache_admission import (
        _admitted,
        read_hourly_calibration,
    )

    roots = tmp_path / "cache", tmp_path / "repo"
    spec = busyness_cache(tmp_path)
    verified = _admitted(*roots, spec, None)
    changed = replace(spec, crosswalk=replace(spec.crosswalk, sha256="0" * 64))
    with pytest.raises(MobilityRefusal, match=r"^cache_identity_mismatch$"):
        read_hourly_calibration(*roots, changed, verified=verified, minimum_venues=3)
