"""SYN-06/69/83 plants run before a generator; invented values only."""

import pytest
from custodian.tests.worldgen.sealed_world_helpers import canonical, digest

from eii_custodian.worldgen.calibration.manifest import (
    ManifestError,
    PublicAnchor,
    validate_manifest,
)

GOOD = b""""test.rate":
  status: ASSUMED
  value: "0.5"
  range: ["0", "1"]
  sweep: ["0", "0.5", "1"]
"""


def registry_body(entry):
    """A complete invented document accepted by the real registry loader."""
    from dataclasses import asdict

    from eii_custodian.publicdata.fetch.registry import REQUIRED

    fields = asdict(entry)
    row = {
        name: fields[name]
        for name in REQUIRED | {"licence_basis", "terms_words", "terms_read_on"}
    }
    row["refetch"].pop("family")
    row["columns"] = [{"name": name, "type": kind} for name, kind in entry.columns]
    row["licence_url"] = entry.licence_url
    if entry.layer is not None:
        row["layer"] = entry.layer
    return canonical({"sources": [row]})


def anchor(source_id="test_public", file_key=None):
    body = b"invented public payload"
    fields = dict(
        source_id=source_id,
        file_key=file_key or source_id + "/first",
        publisher="Invented publisher",
        dataset="Invented dataset",
        url="https://example.invalid/test",
        licence="Invented test licence",
        retrieved_on="2026-11-19",
        sha256=digest(body),
    )
    return PublicAnchor(**fields, payload=body, receipt=canonical(fields))


def test_valid_manifest_and_missing_key():
    manifest = validate_manifest(GOOD, ())
    assert manifest.parameter("test.rate").value == "0.5"
    assert manifest.sha256 == digest(GOOD)
    with pytest.raises(ManifestError, match=r"^MANIFEST_MISSING_KEY$"):
        manifest.parameter("unknown.key")


@pytest.mark.parametrize(
    "body",
    [
        GOOD + GOOD,
        GOOD.replace(b'value: "0.5"', b'value: ["0.5"]'),
        GOOD.replace(b"  status: ASSUMED\n", b""),
        GOOD.replace(b'  value: "0.5"\n', b""),
        GOOD.replace(b'  sweep: ["0", "0.5", "1"]\n', b""),
        GOOD.replace(b'["0", "0.5", "1"]', b'["0", "0.5"]'),
        GOOD + b"  invented: true\n",
        GOOD.replace(b"ASSUMED", b"CALIBRATED"),
        GOOD.replace(b'"0.5"', b'"2"'),
        GOOD + b'"not_dotted": {status: ASSUMED, value: 1}\n',
    ],
)
def test_manifest_plants_prevent_generator(body):
    called = []
    reason = "MANIFEST_DUPLICATE" if body == GOOD + GOOD else "MANIFEST_SHAPE"
    with pytest.raises(ManifestError, match=f"^{reason}$"):
        validate_manifest(body, ())
        called.append("generator")
    assert called == []


def test_anchor_receipt_and_assumed_dependency():
    source = anchor()
    body = b'"test.anchor": {status: ANCHORED, value: public_value, source_keys: [test_public], source_ids: [test_public]}\n'
    assert (
        validate_manifest(body, (source,)).parameter("test.anchor").status == "ANCHORED"
    )
    from dataclasses import replace

    for bad in (
        replace(source, receipt=b"{}"),
        replace(source, payload=b"changed"),
        replace(source, publisher=""),
    ):
        with pytest.raises(ManifestError, match=r"^MANIFEST_SOURCE_CHAIN$"):
            validate_manifest(body, (bad,))
    with pytest.raises(ManifestError, match=r"^MANIFEST_ASSUMED_DEPENDENCY$"):
        validate_manifest(GOOD + body.replace(b"public_value", b"test.rate"), (source,))
    with pytest.raises(ManifestError, match=r"^MANIFEST_ASSUMED_DEPENDENCY$"):
        validate_manifest(
            body.replace(b"}", b", rule: use test.rate}") + GOOD, (source,)
        )
    with pytest.raises(ManifestError, match=r"^MANIFEST_SOURCE_CHAIN$"):
        validate_manifest(body.replace(b", source_ids: [test_public]", b""), (source,))
    with pytest.raises(ManifestError, match=r"^MANIFEST_SOURCE_CHAIN$"):
        validate_manifest(body, ())


def test_pinned_contract_exception_and_derived_reconciliation():
    body = b'"sched.block_evening_start": {status: ASSUMED, value: "19:00", pinned_to: weekday_evening}'
    assert (
        validate_manifest(body, ()).parameter("sched.block_evening_start").value
        == "19:00"
    )
    with pytest.raises(ManifestError, match=r"^MANIFEST_CONTRACT_PIN$"):
        validate_manifest(body.replace(b"19:00", b"18:00"), ())
    with pytest.raises(ManifestError, match=r"^MANIFEST_DERIVED_DECLARATION_REQUIRED$"):
        validate_manifest(
            b'"mob.visitor_month_shape": {status: ANCHORED, source_ids: [test_public], rule: computed}',
            (anchor(),),
        )
    with pytest.raises(
        ManifestError, match=r"^MANIFEST_METADATA_DECLARATION_REQUIRED$"
    ):
        validate_manifest(
            b"s4_t04: {mob.split_nationality_from_simulated: description}", ()
        )


@pytest.mark.parametrize("value", [b".nan", b".inf", b"-.inf", b"[0, 1]", b"null"])
def test_nonfinite_or_vector_default_refuses(value):
    with pytest.raises(ManifestError, match=r"^MANIFEST_SHAPE$"):
        validate_manifest(GOOD.replace(b'"0.5"', value), ())


def test_decimal_yaml_scalar_and_one_choice_enumeration():
    from decimal import Decimal

    body = b'"test.decimal": {status: ASSUMED, value: 0.5, range: [0, 1], sweep: [0, 0.5, 1]}'
    assert validate_manifest(body, ()).parameter("test.decimal").value == Decimal("0.5")
    single = b'"test.choice": {status: ASSUMED, value: excluded, range: [excluded], sweep: [excluded]}'
    assert validate_manifest(single, ()).parameter("test.choice").sweep == ("excluded",)


def test_clock_ranges_are_intervals_and_contract_pin_cannot_be_reanchored():
    body = b'"sched.block_morning_start": {status: ASSUMED, value: "07:00", range: "06:30 to 08:00", sweep: ["06:30", "07:00", "08:00"]}'
    assert (
        validate_manifest(body, ()).parameter("sched.block_morning_start").value
        == "07:00"
    )
    outside = body.replace(b'"07:00"', b'"09:00"')
    with pytest.raises(ManifestError, match=r"^MANIFEST_SHAPE$"):
        validate_manifest(outside, ())
    with pytest.raises(ManifestError, match=r"^MANIFEST_CONTRACT_PIN$"):
        validate_manifest(
            b'"sched.block_evening_start": {status: ANCHORED, value: "18:00", source_ids: [test_public]}',
            (anchor(),),
        )


def test_real_receipt_shape_adapts_only_from_verified_cache_bytes():
    from dataclasses import replace
    from types import SimpleNamespace

    from custodian.tests.test_fetch_kinds_survivors import entry as fixture_entry

    from eii_custodian.mobility.hourly import public_cache_identity
    from eii_custodian.mobility.models import CacheEntry, VerifiedPublicCache
    from eii_custodian.publicdata.fetch.receipts import sidecar_for
    from eii_custodian.worldgen.calibration.manifest import anchor_from_cache

    entry = replace(fixture_entry(), key="invented/first")
    payload = b"invented payload"
    side = sidecar_for(
        entry,
        digest=digest(payload),
        nbytes=len(payload),
        fetch_url="https://example.invalid/test",
        fetch_host="example.invalid",
        retrieved_utc="2026-11-19T00:00:00Z",
        publisher=entry.publisher,
        source_modified="",
        row_count=None,
        terms_sha256="",
    )

    def admitted(sidecar):
        bodies = (
            ("cache/payload", payload),
            ("cache/receipt", canonical(sidecar)),
            ("repo/registry", registry_body(entry)),
        )
        entries = tuple(CacheEntry(name, digest(body)) for name, body in bodies)
        return VerifiedPublicCache(
            entries[:2], entries[2:], public_cache_identity(entries), bodies
        ), entries

    cache, entries = admitted(side)
    held = anchor_from_cache(cache, entry, *entries)
    assert (held.sha256, held.file_key) == (digest(payload), "invented/first")
    # A whole receipt, admitted by its own sum, that differs in the key alone.
    other, held_entries = admitted({**side, "key": "invented/second"})
    with pytest.raises(ManifestError, match=r"^MANIFEST_SOURCE_CHAIN$"):
        anchor_from_cache(other, entry, *held_entries)
    with pytest.raises(ManifestError, match=r"^MANIFEST_SOURCE_CHAIN$"):
        anchor_from_cache(cache, replace(entry, publisher="changed"), *entries)
    with pytest.raises(ManifestError, match=r"^MANIFEST_SOURCE_CHAIN$"):
        anchor_from_cache(SimpleNamespace(**vars(cache)), entry, *entries)
    for index in (0, 1):
        misplaced = replace(
            cache,
            members=(entries[1 - index],),
            dependencies=(entries[index], entries[2]),
        )
        with pytest.raises(ManifestError, match=r"^MANIFEST_SOURCE_CHAIN$"):
            anchor_from_cache(misplaced, entry, *entries)
    extra = CacheEntry("repo/other", digest(b"extra"))
    wrong_role = VerifiedPublicCache(
        entries,
        (extra,),
        public_cache_identity((*entries, extra)),
        (*cache.contents, (extra.name, b"extra")),
    )
    with pytest.raises(ManifestError, match=r"^MANIFEST_SOURCE_CHAIN$"):
        anchor_from_cache(wrong_role, entry, *entries)
    # Change only the admitted bytes. Extra whitespace leaves both documents valid.
    for index in range(3):
        changed = replace(cache)
        contents = list(cache.contents)
        name, raw = contents[index]
        contents[index] = (name, raw + b" " if index else raw[:-1] + b"x")
        object.__setattr__(changed, "contents", tuple(contents))
        with pytest.raises(ManifestError, match=r"^MANIFEST_SOURCE_CHAIN$"):
            anchor_from_cache(changed, entry, *entries)
    for invalid in ([], {**side, "retrieved_utc": "invalid-date"}):
        malformed, members = admitted(invalid)
        with pytest.raises(ManifestError, match=r"^MANIFEST_SOURCE_CHAIN$") as error:
            anchor_from_cache(malformed, entry, *members)
        assert error.value.__cause__ is error.value.__context__ is None
    bad = {**side, "publisher": "Wrong invented publisher"}
    cache, entries = admitted(bad)
    with pytest.raises(ManifestError, match=r"^MANIFEST_SOURCE_CHAIN$"):
        anchor_from_cache(cache, entry, *entries)
    with pytest.raises(ManifestError, match=r"^MANIFEST_SOURCE_CHAIN$"):
        anchor_from_cache(cache, replace(entry, publisher="changed"), *entries)
