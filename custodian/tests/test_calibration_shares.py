"""Exact activity shares and a build-bound list, on invented handed values only."""

from __future__ import annotations

import hashlib
import json
import traceback
from collections.abc import Callable
from dataclasses import FrozenInstanceError, replace
from fractions import Fraction

import pytest
from custodian.tests.test_calibration_groups import refusal as group_refusal
from hypothesis import given, seed
from hypothesis import strategies as st

from eii_custodian.worldgen.calibration.further import FurtherTable
from eii_custodian.worldgen.calibration.groups import ConfirmedGroups
from eii_custodian.worldgen.calibration.sandbox import SandboxGrant
from eii_custodian.worldgen.calibration.selection import SourceChain
from eii_custodian.worldgen.calibration.shares import (
    PublicShare,
    WorkerGroupList,
    activity_shares,
    list_bytes,
    read_list,
)
from eii_custodian.worldgen.calibration.values import (
    CalibrationError,
    ColumnDecl,
    check_worker_groups,
)

PERIOD = "2018"
POPULATION = "fictional_workers"
BUILD = "fictional_build"
CODES = ("sentinel_alpha", "sentinel_beta", "sentinel_delta", "sentinel_gamma")
QATARI = CODES[0]
MOUNTS = frozenset({"fictional_mount"})
ROLE = "fictional_reader"
GRANT = SandboxGrant(MOUNTS, ROLE)
DIGEST = hashlib.sha256(b"fictional declaration").hexdigest()
WORDS = hashlib.sha256(b"fictional word list").hexdigest()
ROWS = (
    ("A", QATARI, 50),
    ("A", CODES[1], 30),
    ("A", CODES[2], 10),
    ("A", CODES[3], 60),
)


def case(rows=ROWS):
    digest = hashlib.sha256(json.dumps(sorted(rows)).encode()).hexdigest()
    mix = FurtherTable(
        "nationality_mix",
        "fictional_mix.csv",
        digest,
        (
            ColumnDecl("act", "activity"),
            ColumnDecl("grp", "category"),
            ColumnDecl("n", "whole"),
        ),
        tuple({"act": a, "grp": g, "n": str(n)} for a, g, n in rows),
        PERIOD,
        POPULATION,
    )
    confirmed = ConfirmedGroups(
        CODES, QATARI, tuple(sorted({a for a, _, _ in rows})), DIGEST, digest, WORDS
    )
    return confirmed, mix


def offer(activity="A", share=Fraction(1, 5), **changes):
    values = dict(
        activity=activity,
        qatari_share=share,
        population=POPULATION,
        period=PERIOD,
        measure="employees",
        chain=SourceChain(
            "fictional_source",
            "fictional_publisher",
            "fictional_dataset",
            "fictional_licence",
            "2018-06-01",
            DIGEST,
            PERIOD,
            "fictional_method",
            "v1",
        ),
    )
    values.update(changes)
    return PublicShare(**values)


def calculate(rows=ROWS, public=None, **changes):
    confirmed, mix = case(rows)
    values = dict(
        confirmed=confirmed,
        mix=mix,
        public=(offer(),) if public is None else public,
        needed_activities=("A",),
        grant=GRANT,
        period=PERIOD,
        population=POPULATION,
        needed_mounts=MOUNTS,
        needed_role=ROLE,
    )
    values.update(changes)
    return activity_shares(**values)


def group_list(confirmed=None, **changes):
    if confirmed is None:
        confirmed, _ = case()
    values = dict(
        codes=confirmed.codes,
        qatari_code=confirmed.qatari_code,
        build=BUILD,
        declaration_sha256=confirmed.declaration_sha256,
        mix_sha256=confirmed.mix_sha256,
        words_sha256=confirmed.words_sha256,
    )
    values.update(changes)
    return WorkerGroupList(**values)


def refusal(call: Callable[[], object], code: str):
    error = group_refusal(call, code)
    for text in (str(error), repr(error), "".join(traceback.format_exception(error))):
        for private in (
            *CODES,
            POPULATION,
            BUILD,
            DIGEST,
            WORDS,
            "fictional_mix.csv",
            "9876543",
            "1/5",
            "'A'",
            "'B'",
        ):
            assert private not in text


def test_public_share_leads_and_the_rest_follows_the_mix():
    result = calculate()
    assert len(result) == 1
    assert result[0].activity == "A"
    assert result[0].groups.keys == CODES
    # Hand-worked: one fifth leads; four fifths times 30:10:60.
    assert result[0].groups.weights == (
        Fraction(1, 5),
        Fraction(6, 25),
        Fraction(2, 25),
        Fraction(12, 25),
    )
    assert result[0].public == offer()
    assert result[0].mix_share == Fraction(1, 3)
    check_worker_groups(result[0].groups)


def test_T2_activities_and_absent_row():
    rows = (*ROWS, ("B", QATARI, 20), ("B", CODES[1], 40), ("B", CODES[3], 60))
    result = calculate(
        rows, (offer("B", Fraction(1, 2)), offer()), needed_activities=("B", "A")
    )
    assert tuple(item.activity for item in result) == ("A", "B")
    assert result[0].groups.weights == (
        Fraction(1, 5),
        Fraction(6, 25),
        Fraction(2, 25),
        Fraction(12, 25),
    )
    assert result[1].groups.keys == CODES
    assert result[1].groups.weights == (
        Fraction(1, 2),
        Fraction(1, 5),
        Fraction(0),
        Fraction(3, 10),
    )
    for item in result:
        check_worker_groups(item.groups)


@pytest.mark.parametrize("share", (Fraction(0), Fraction(1)))
def test_T3_endpoints(share):
    weights = calculate(public=(offer(share=share),))[0].groups.weights
    assert weights[0] == share
    assert sum(weights, Fraction(0)) == 1
    assert weights[1:] == tuple(
        (1 - share) * part
        for part in (Fraction(3, 10), Fraction(1, 10), Fraction(3, 5))
    )


def test_T3_one_without_detail():
    result = calculate((("A", QATARI, 7),), (offer(share=Fraction(1)),))
    assert result[0].groups.weights == (
        Fraction(1),
        Fraction(0),
        Fraction(0),
        Fraction(0),
    )
    assert result[0].mix_share == 1


@pytest.mark.parametrize(
    "rows", ((("A", QATARI, 7),), (("A", QATARI, 7), ("A", CODES[1], 0)))
)
def test_T3_missing_detail_stops(rows):
    refusal(lambda: calculate(rows), "missing_calibration")


@pytest.mark.parametrize(
    "fault",
    (
        "absent",
        "population",
        "period",
        "measure",
        "duplicate",
        "national",
        "different_activity",
    ),
)
def test_T4_missing_or_incompatible_public(fault):
    valid = offer()
    offers = {
        "absent": (),
        "population": (replace(valid, population="fictional_other"),),
        "period": (
            replace(valid, period="2017", chain=replace(valid.chain, period="2017")),
        ),
        "measure": (replace(valid, measure="pay"),),
        "duplicate": (valid, valid),
        "national": (replace(valid, activity="*"),),
        "different_activity": (replace(valid, activity="B"),),
    }[fault]
    refusal(lambda: calculate(public=offers), "missing_calibration")


@pytest.mark.parametrize(
    "value", (Fraction(-1, 5), Fraction(6, 5), 0.2, True, False, 1, "1/5", None)
)
def test_T5_invalid_public_fraction(value):
    refusal(lambda: offer(share=value), "missing_calibration")


@pytest.mark.parametrize("fault", ("chain", "chain_period", "chain_type"))
def test_T5_invalid_public_chain(fault):
    valid = offer()
    chain = {
        "chain": replace(valid.chain, licence=""),
        "chain_period": replace(valid.chain, period="2017"),
        "chain_type": None,
    }[fault]
    refusal(lambda: offer(chain=chain), "missing_calibration")


@pytest.mark.parametrize(
    "field,value,reason",
    (
        ("sha256", WORDS, "digest"),
        ("period", "2017", "mismatched_period"),
        ("population", "fictional_other", "mismatched_population"),
        ("period", None, "missing_metadata"),
        ("population", None, "missing_metadata"),
    ),
)
def test_T5_mix_binding(field, value, reason):
    _, mix = case()
    refusal(lambda: calculate(mix=replace(mix, **{field: value})), reason)


def test_T5_unmapped_category():
    rows = (*ROWS, ("A", "sentinel_unknown", 9))
    confirmed, mix = case(rows)
    refusal(lambda: calculate(confirmed=confirmed, mix=mix), "unmapped_category")


def test_T6_cross_check_only_changes_with_private_qatari_count():
    first = calculate()[0]
    second = calculate((("A", QATARI, 9876543), *ROWS[1:]))[0]
    assert first.groups.weights == second.groups.weights
    assert first.mix_share == Fraction(50, 150)
    assert second.mix_share == Fraction(9876543, 9876643)
    assert first.public == second.public


def test_T7_roundtrip_and_canonical_bytes():
    value = group_list()
    data = list_bytes(value)
    assert data.endswith(b"\n") and data.count(b"\n") == 1
    assert (
        data
        == (
            json.dumps(json.loads(data), sort_keys=True, separators=(",", ":")) + "\n"
        ).encode()
    )
    assert read_list(data, hashlib.sha256(data).hexdigest(), BUILD) == value
    assert list_bytes(read_list(data, hashlib.sha256(data).hexdigest(), BUILD)) == data
    with pytest.raises(FrozenInstanceError):
        value.codes = ()


LIST_FAULTS = (
    "digest",
    "build",
    "unknown",
    "missing",
    "duplicate_field",
    "order",
    "duplicate_code",
    "other",
    "visitors",
    "invented",
    "bad_code",
    "qatari",
    "empty",
    "json",
    "type",
    "codes_type",
    "bad_digest",
    "empty_build",
    "changed_sign",
)


@pytest.mark.parametrize("fault", LIST_FAULTS)
def test_T7_invalid_list(fault):
    data = list_bytes(group_list())
    raw = json.loads(data)
    build = BUILD
    if fault == "build":
        build = "fictional_other_build"
    elif fault == "unknown":
        raw["extra"] = "fictional"
    elif fault == "missing":
        del raw["words_sha256"]
    elif fault == "order":
        raw["codes"].reverse()
    elif fault == "duplicate_code":
        raw["codes"][1] = raw["codes"][0]
    elif fault in {"other", "visitors", "invented", "bad_code"}:
        raw["codes"][1] = {
            "other": "other",
            "visitors": "international_visitors",
            "invented": "invented_alpha",
            "bad_code": "Sentinel_beta",
        }[fault]
        raw["codes"].sort()
    elif fault == "qatari":
        raw["qatari_code"] = "sentinel_missing"
    elif fault == "codes_type":
        raw["codes"] = CODES[0]
    elif fault == "bad_digest":
        raw["mix_sha256"] = "fictional_bad_digest"
    elif fault == "empty_build":
        raw["build"] = ""
    data = (json.dumps(raw, sort_keys=True, separators=(",", ":")) + "\n").encode()
    if fault == "duplicate_field":
        data = b'{"build":"fictional_wrong",' + data[1:]
    elif fault == "empty":
        data = b""
    elif fault == "json":
        data = b"{9876543 sentinel_alpha"
    elif fault == "type":
        data = b"[]"
    expected = hashlib.sha256(data).hexdigest()
    if fault == "digest":
        expected = WORDS
    elif fault == "changed_sign":
        data = data.replace(b"sentinel_beta", b"sentinel_zeta")
    refusal(lambda: read_list(data, expected, build), "NATIONALITY_LIST_INVALID")


def test_T7_absent_list():
    refusal(lambda: read_list(None, WORDS, BUILD), "NATIONALITY_LIST_ABSENT")


def test_T8_hidden_types_and_no_output(capsys):
    public = offer()
    item = calculate()[0]
    value = group_list()
    for obj, name in (
        (public, "PublicShare"),
        (item, "ActivityShare"),
        (value, "WorkerGroupList"),
    ):
        assert str(obj) == repr(obj) == f"{name}()"
    with pytest.raises(FrozenInstanceError):
        public.qatari_share = Fraction(0)
    assert capsys.readouterr() == ("", "")


def test_T8_nested_error_has_no_context():
    data = b'{"codes":9876543,"sentinel_alpha":'
    refusal(
        lambda: read_list(data, hashlib.sha256(data).hexdigest(), BUILD),
        "NATIONALITY_LIST_INVALID",
    )


def test_T9_grant_before_inputs():
    class Untouchable:
        def __getattribute__(self, name):
            pytest.fail("input inspected before grant")

    bad = Untouchable()
    refusal(
        lambda: activity_shares(
            bad,
            bad,
            bad,
            bad,
            None,
            period=PERIOD,
            population=POPULATION,
            needed_mounts=MOUNTS,
            needed_role=ROLE,
        ),
        "sandbox_refused",
    )


@seed(3301)
@given(
    a=st.integers(1, 10**9),
    b=st.integers(1, 10**9),
    q=st.integers(0, 10**9),
    numerator=st.integers(0, 997),
    order=st.permutations((0, 1, 2, 3, 4)),
)
def test_T10_exact_properties_and_permutations(a, b, q, numerator, order):
    rows = (
        ("A", QATARI, q),
        ("A", CODES[1], a),
        ("A", CODES[2], b),
        ("B", QATARI, 7),
        ("B", CODES[1], 5),
    )
    public = (offer("A", Fraction(numerator, 997)), offer("B", Fraction(1, 3)))
    got = calculate(rows, public, needed_activities=("A", "B"))
    for item in got:
        check_worker_groups(item.groups)
        assert sum(item.groups.weights, Fraction(0)) == 1
        assert all(type(w) is Fraction for w in item.groups.weights)
    if numerator < 997:
        assert got[0].groups.weights[1] / got[0].groups.weights[2] == Fraction(a, b)
    permuted = tuple(rows[i] for i in order)
    assert calculate(permuted, public[::-1], needed_activities=("B", "A")) == got
    assert list_bytes(group_list(case(rows)[0])) == list_bytes(
        group_list(case(permuted)[0])
    )


@pytest.mark.parametrize(
    "field",
    (
        "source_id",
        "publisher",
        "dataset",
        "licence",
        "retrieved",
        "sha256",
        "period",
        "method",
        "method_version",
    ),
)
def test_T5_each_chain_link_is_required(field):
    chain = offer().chain
    refusal(lambda: offer(chain=replace(chain, **{field: ""})), "missing_calibration")


@pytest.mark.parametrize("field", ("activity", "population", "period", "measure"))
@pytest.mark.parametrize("value", ("", None, True))
def test_T5_public_metadata_shape(field, value):
    refusal(lambda: offer(**{field: value}), "missing_calibration")


def test_T5_chain_field_type():
    chain = replace(offer().chain, publisher=9876543)
    refusal(lambda: offer(chain=chain), "missing_calibration")


def test_T5_confirmed_codes_are_checked():
    confirmed, _ = case()
    refusal(
        lambda: calculate(confirmed=replace(confirmed, codes=CODES[::-1])),
        "unmapped_category",
    )


def test_T5_duplicate_mix_cell():
    rows = (*ROWS, ROWS[1])
    confirmed, mix = case(rows)
    refusal(lambda: calculate(confirmed=confirmed, mix=mix), "one_row_per_cell")


def test_T5_invalid_whole_count():
    confirmed, mix = case()
    row = dict(mix.rows[1], n="-1")
    mix = replace(mix, rows=(mix.rows[0], row, *mix.rows[2:]))
    refusal(lambda: calculate(confirmed=confirmed, mix=mix), "whole_numbers")


def test_T4_handed_offer_is_rechecked():
    public = offer()
    object.__setattr__(public, "chain", replace(public.chain, licence=""))
    refusal(lambda: calculate(public=(public,)), "missing_calibration")


def test_T4_national_target_is_not_an_activity():
    refusal(
        lambda: calculate(public=(offer("*", Fraction(1)),), needed_activities=("*",)),
        "missing_calibration",
    )


def test_T8_activity_refusal_discards_nested_context(monkeypatch):
    from eii_custodian.worldgen.calibration import shares

    def nested(*args, **kwargs):
        try:
            raise ValueError("9876543 sentinel_alpha")
        except ValueError:
            raise CalibrationError("digest") from None

    monkeypatch.setattr(shares, "_counts", nested)
    refusal(lambda: calculate(), "digest")


@pytest.mark.parametrize("rows", ((), (("A", QATARI, 0),)))
def test_T3_undefined_cross_check_is_absent(rows):
    item = calculate(rows, (offer(share=Fraction(1)),))[0]
    assert item.groups.weights == (Fraction(1), Fraction(0), Fraction(0), Fraction(0))
    assert item.mix_share is None


@pytest.mark.parametrize(
    "field,value",
    (
        ("codes", ()),
        ("codes", CODES[::-1]),
        ("codes", [*CODES]),
        ("qatari_code", "sentinel_missing"),
        ("build", ""),
        ("declaration_sha256", ""),
        ("mix_sha256", ""),
        ("words_sha256", ""),
    ),
)
def test_T7_writer_refuses_invalid_list(field, value):
    refusal(
        lambda: list_bytes(group_list(**{field: value})), "NATIONALITY_LIST_INVALID"
    )


@pytest.mark.parametrize(
    "field,value",
    (
        ("codes", []),
        ("codes", [9876543]),
        ("qatari_code", True),
        ("build", False),
        ("declaration_sha256", None),
        ("mix_sha256", 9876543),
        ("words_sha256", []),
    ),
)
def test_T7_decoded_field_types(field, value):
    raw = json.loads(list_bytes(group_list()))
    raw[field] = value
    data = json.dumps(raw).encode()
    refusal(
        lambda: read_list(data, hashlib.sha256(data).hexdigest(), BUILD),
        "NATIONALITY_LIST_INVALID",
    )


@pytest.mark.parametrize("data", ("fictional_text", b"\xff", b"[" * 2000, b"9" * 5000))
def test_T7_malformed_bytes(data):
    digest = hashlib.sha256(data).hexdigest() if isinstance(data, bytes) else WORDS
    refusal(lambda: read_list(data, digest, BUILD), "NATIONALITY_LIST_INVALID")


def test_T10_large_exact_fraction_has_no_decimal_conversion_limit():
    share = Fraction(1, 10**5000)
    error = None
    result = None
    try:
        result = calculate(public=(offer(share=share),))
    except ValueError as caught:
        error = caught
    assert error is None
    assert result is not None
    assert result[0].groups.weights[0] == share
    assert sum(result[0].groups.weights, Fraction(0)) == 1
    check_worker_groups(result[0].groups)


@pytest.mark.parametrize("field", ("activity", "publisher"))
def test_T5_unencodable_public_text_is_closed(field):
    if field == "activity":
        changes = {"activity": "fictional_\ud800"}
    else:
        chain = replace(offer().chain, publisher="fictional_\ud800")
        changes = {"chain": chain}
    refusal(lambda: offer(**changes), "missing_calibration")


def test_T7_unencodable_build_writer_is_closed():
    value = group_list(build="fictional_\ud800")
    refusal(lambda: list_bytes(value), "NATIONALITY_LIST_INVALID")


def test_T7_unencodable_build_reader_is_closed():
    value = group_list(build="fictional_\ud800")
    data = json.dumps(
        {name: getattr(value, name) for name in value.__dataclass_fields__}
    ).encode()
    refusal(
        lambda: read_list(data, hashlib.sha256(data).hexdigest(), value.build),
        "NATIONALITY_LIST_INVALID",
    )


def test_T7_valid_unicode_is_preserved():
    value = group_list(build="fictional_é")
    data = list_bytes(value)
    assert read_list(data, hashlib.sha256(data).hexdigest(), value.build) == value
    public = offer(chain=replace(offer().chain, publisher="fictional_é"))
    assert calculate(public=(public,))[0].public == public
