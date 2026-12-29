"""Published Qatari shares from invented comp_nat_act tables, through receipts."""

from __future__ import annotations

import hashlib
import json
import random
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest
from custodian.tests.test_calibration_selection import (
    GRANT,
    MOUNTS,
    ROLE,
    _canonical,
    _chain,
    _further,
    _request,
    _select,
)

from eii_custodian.publicdata.fetch.registry import Entry
from eii_custodian.publicdata.fetch.snapshots import publish_snapshot
from eii_custodian.worldgen.calibration.further import FurtherTable
from eii_custodian.worldgen.calibration.groups import ConfirmedGroups
from eii_custodian.worldgen.calibration.public_shares import (
    ActivityCodeMap,
    ShareDeclaration,
    share_from_private_anchor,
    shares_from_selection,
    take_comp_nat_act,
)
from eii_custodian.worldgen.calibration.selection import (
    Anchor,
    CategoryMap,
    CoverageGap,
    PublicOffer,
    Selection,
    select_calibration,
)
from eii_custodian.worldgen.calibration.shares import activity_shares
from eii_custodian.worldgen.calibration.table import CalibrationError
from eii_custodian.worldgen.calibration.values import ColumnDecl

PERIOD = "2018"
POPULATION = "invented_workers"
EMP = "invented_employees"
PAY = "invented_compensation"
QAT = "invented_qatari"
NON = "invented_non_qatari"
TOTAL = "invented_total"
KEY_ALL = "comp_nat_act/invented-all"
KEY_ALL_B = "comp_nat_act/invented-all-b"
KEY_UNDER = "comp_nat_act/invented-under"
KEY_TEN = "comp_nat_act/invented-ten"
DIGEST = hashlib.sha256(b"invented share declaration").hexdigest()
_DEFAULT = object()
COLUMNS = (
    ("year", "string"),
    ("activity_code", "string"),
    ("main_economic_activity", "string"),
    ("lnsht_lqtsdy_lry_ysy", "string"),
    ("nationality", "string"),
    ("ljnsy", "string"),
    ("indicator", "string"),
    ("lbyn", "string"),
    ("value", "number"),
)
CODES = ("sentinel_alpha", "sentinel_beta")
QATARI = CODES[0]


def _decl(**changes: object) -> ShareDeclaration:
    values: dict[str, object] = dict(
        confirmed=True,
        population=POPULATION,
        unit="employees",
        source_words="invented source words",
        sha256=DIGEST,
        table_cover={
            KEY_ALL: "all",
            KEY_ALL_B: "all",
            KEY_UNDER: "under_ten",
            KEY_TEN: "ten_plus",
        },
        employees_label=EMP,
        compensation_label=PAY,
        qatari_label=QAT,
        non_qatari_label=NON,
        total_label=TOTAL,
        qatari_category="sentinel_alpha",
    )
    values.update(changes)
    return ShareDeclaration(**values)  # type: ignore[arg-type]


def _amap(**changes: object) -> ActivityCodeMap:
    values: dict[str, object] = dict(
        confirmed=True,
        code_to_activity={"11": "A", "12": "B", "13": "A"},
        parts_of=frozenset(),
    )
    values.update(changes)
    return ActivityCodeMap(**values)  # type: ignore[arg-type]


def _entry(
    key: str,
    extra: tuple[tuple[str, str], ...] = (),
    *,
    public_splits: tuple[str, ...] = ("nationality",),
    columns: tuple[tuple[str, str], ...] | None = None,
) -> Entry:
    slug = key.split("/", 1)[1]
    return Entry(
        key=key,
        source_id="comp_nat_act",
        slug=slug,
        kind="https_file",
        title_en="Invented",
        publisher="Invented Publisher",
        licence_id="invented-licence",
        licence_basis="dataset",
        decision_record="",
        fetch_host="invented.example",
        url="https://invented.example/invented.json",
        terms_url="",
        nightly_live_fetch=False,
        public_splits=public_splits,
        commit_allowed=False,
        release_tables=("pub_compensation_nationality",),
        caveat_keys=(),
        columns=(COLUMNS if columns is None else columns) + extra,
        row_count_min=None,
        row_count_max=None,
        period_first="",
        period_last="",
        period_field="",
        reconciliation="none",
        skip_reason="",
        extension="json",
        landing_url="",
        terms_words="invented terms words for a test",
        terms_read_on="2026-11-14",
    )


def _row(
    code: str,
    nationality: str,
    value: object,
    *,
    year: str = PERIOD,
    indicator: str = EMP,
    extra: dict[str, object] | None = None,
) -> dict[str, object]:
    row: dict[str, object] = {
        "year": year,
        "activity_code": code,
        "main_economic_activity": "invented_name",
        "lnsht_lqtsdy_lry_ysy": "invented_name_ar",
        "nationality": nationality,
        "ljnsy": nationality,
        "indicator": indicator,
        "lbyn": indicator,
        "value": value,
    }
    if extra:
        row.update(extra)
    return row


def _pair(
    code: str, qatari: int, non: int, **kwargs: object
) -> tuple[dict[str, object], ...]:
    return (
        _row(code, QAT, qatari, **kwargs),  # type: ignore[arg-type]
        _row(code, NON, non, **kwargs),  # type: ignore[arg-type]
    )


def _offer(
    rows: tuple[dict[str, object], ...],
    cache: Path,
    *,
    key: str = KEY_ALL,
    population: str = POPULATION,
    period: str = PERIOD,
    measure: str = "nationality_share",
    extra_columns: tuple[tuple[str, str], ...] = (),
    omit_receipt: tuple[str, ...] = (),
    alter: bool = False,
    source_id: str = "comp_nat_act",
    chain_period: str | None = None,
    chain_source: str | None = None,
    public_splits: tuple[str, ...] = ("nationality",),
    columns: tuple[tuple[str, str], ...] | None = None,
    incomplete_chain: bool = False,
) -> PublicOffer:
    body = _canonical(rows)
    digest = hashlib.sha256(body).hexdigest()
    entry = _entry(key, extra_columns, public_splits=public_splits, columns=columns)
    if source_id != "comp_nat_act":
        entry = Entry(**{**entry.__dict__, "source_id": source_id, "key": source_id})
    folder = cache / entry.key
    receipt = {
        "sha256": digest,
        "key": entry.key,
        "source_id": entry.source_id,
        "slug": entry.slug,
        "licence_id": entry.licence_id,
        "licence_basis": entry.licence_basis,
        "release_tables": list(entry.release_tables),
        "switched_off": False,
        "publisher": "Invented Publisher",
        "retrieved_utc": "2018-06-01T00:00:00Z",
        "fetch_url": entry.url,
    }
    for field in omit_receipt:
        receipt.pop(field, None)
    snapshot = publish_snapshot(
        folder, entry.extension, body, receipt, compatibility=True
    )
    if alter:
        snapshot.path.write_bytes(body + b"\n")
    chain_id = chain_source or source_id
    return PublicOffer(
        source_id=source_id,
        population=population,
        period=period,
        measure=measure,
        rows=rows,
        entry=entry,
        chain=_chain(
            chain_id,
            chain_period or period,
            "" if incomplete_chain else digest,
        ),
        cache=cache,
    )


def _take(
    offers: tuple[PublicOffer, ...],
    *,
    declaration: ShareDeclaration | object | None = _DEFAULT,
    activity_map: ActivityCodeMap | object | None = _DEFAULT,
    request=None,
) -> tuple[list[Anchor], list[CoverageGap]]:
    gaps: list[CoverageGap] = []
    anchors: list[Anchor] = []
    take_comp_nat_act(
        offers,
        request or _request("nationality_share", POPULATION),
        _decl() if declaration is _DEFAULT else declaration,  # type: ignore[arg-type]
        _amap() if activity_map is _DEFAULT else activity_map,  # type: ignore[arg-type]
        gaps,
        anchors,
    )
    return anchors, gaps


def _selection(
    anchors: list[Anchor], gaps: list[CoverageGap] | None = None
) -> Selection:
    return Selection(tuple(anchors), tuple(gaps or ()), "not_drawn")


def _mix(period: str = PERIOD) -> tuple[ConfirmedGroups, FurtherTable]:
    rows = (
        ("A", QATARI, "4"),
        ("A", CODES[1], "6"),
        ("B", QATARI, "3"),
        ("B", CODES[1], "3"),
    )
    digest = hashlib.sha256(json.dumps(rows).encode()).hexdigest()
    mix = FurtherTable(
        "nationality_mix",
        "invented_mix.csv",
        digest,
        (
            ColumnDecl("act", "activity"),
            ColumnDecl("grp", "category"),
            ColumnDecl("n", "whole"),
        ),
        tuple({"act": a, "grp": g, "n": n} for a, g, n in rows),
        period,
        POPULATION,
    )
    confirmed = ConfirmedGroups(
        CODES,
        QATARI,
        ("A", "B"),
        DIGEST,
        digest,
        hashlib.sha256(b"invented words").hexdigest(),
    )
    return confirmed, mix


def _weights_sum(share) -> Fraction:
    return sum(share.groups.weights, Fraction(0))


def test_T1_two_activities_exact_fractions_chain_year_and_weights(
    tmp_path: Path,
) -> None:
    rows = _pair("11", 2, 8) + _pair("12", 3, 3)
    offer = _offer(rows, tmp_path / "pub")
    anchors, gaps = _take((offer,))
    public = [item for item in anchors if item.origin == "public"]
    by_act = {item.activity: item for item in public}
    assert set(by_act) == {"A", "B"}
    assert by_act["A"].value == Fraction(2, 10)
    assert by_act["B"].value == Fraction(3, 6)
    assert by_act["A"].period == PERIOD
    assert by_act["A"].chain is offer.chain
    assert by_act["A"].measure == "nationality_share"
    shares = shares_from_selection(
        _selection(anchors, gaps), population=POPULATION, period=PERIOD
    )
    assert {item.activity: item.qatari_share for item in shares} == {
        "A": Fraction(1, 5),
        "B": Fraction(1, 2),
    }
    assert all(item.chain is offer.chain for item in shares)
    assert all(item.period == PERIOD and item.measure == "employees" for item in shares)
    confirmed, mix = _mix()
    result = activity_shares(
        confirmed,
        mix,
        shares,
        ("A", "B"),
        GRANT,
        period=PERIOD,
        population=POPULATION,
        needed_mounts=MOUNTS,
        needed_role=ROLE,
    )
    assert [_weights_sum(item) for item in result] == [Fraction(1), Fraction(1)]
    assert result[0].public.qatari_share == Fraction(1, 5)


def test_T2_published_share_leads_in_every_order(tmp_path: Path) -> None:
    further = _further(
        tmp_path,
        nat_rows=(("A", "sentinel_alpha", "5"), ("A", "sentinel_beta", "5")),
        period=PERIOD,
        population=POPULATION,
    )
    rows = _pair("11", 2, 8)
    offer_a = _offer(rows, tmp_path / "pub_a")
    offer_b = _offer(tuple(reversed(rows)), tmp_path / "pub_b")
    mapping = CategoryMap(
        source_to_group={"sentinel_alpha": "g_q", "sentinel_beta": "g_n"},
        activity_to_activity={"A": "A"},
        period=PERIOD,
        confirmed=True,
    )
    request = _request("nationality_share", POPULATION)
    for offers in ((offer_a, offer_b), (offer_b, offer_a)):
        result = select_calibration(
            further,
            offers,
            request,
            mapping,
            GRANT,
            needed_mounts=MOUNTS,
            needed_role=ROLE,
            share_declaration=_decl(),
            activity_map=_amap(code_to_activity={"11": "A"}),
        )
        public = [
            item
            for item in result.anchors
            if item.origin == "public" and item.activity == "A"
        ]
        assert len(public) == 1
        assert public[0].value == Fraction(1, 5)
        private_q = [
            item
            for item in result.anchors
            if item.origin != "public" and item.group == "g_q" and item.activity == "A"
        ]
        assert private_q == []
        shares = shares_from_selection(result, population=POPULATION, period=PERIOD)
        confirmed, mix = _mix()
        drawn = activity_shares(
            confirmed,
            mix,
            shares,
            ("A",),
            GRANT,
            period=PERIOD,
            population=POPULATION,
            needed_mounts=MOUNTS,
            needed_role=ROLE,
        )
        assert drawn[0].public.qatari_share == Fraction(1, 5)
        assert drawn[0].mix_share == Fraction(4, 10)
    clash = (
        offer_a,
        _offer(_pair("11", 9, 1), tmp_path / "pub_clash"),
    )
    for offers in (clash, tuple(reversed(clash))):
        result = select_calibration(
            further,
            offers,
            request,
            mapping,
            GRANT,
            needed_mounts=MOUNTS,
            needed_role=ROLE,
            share_declaration=_decl(),
            activity_map=_amap(code_to_activity={"11": "A"}),
        )
        public = [
            item
            for item in result.anchors
            if item.origin == "public" and item.activity == "A"
        ]
        assert public == []


@pytest.mark.parametrize(
    "fault,rows",
    [
        ("pay", _pair("11", 2, 8) + _pair("11", 90, 10, indicator=PAY)),
        (
            "total_fits",
            (*_pair("11", 2, 8), _row("11", TOTAL, 10)),
        ),
        (
            "total_miss",
            (*_pair("11", 2, 8), _row("11", TOTAL, 11)),
        ),
        ("negative", (_row("11", QAT, -1), _row("11", NON, 8))),
        ("text", (_row("11", QAT, "two"), _row("11", NON, 8))),
        ("part", (_row("11", QAT, Decimal("1.5")), _row("11", NON, 8))),
        ("zero", _pair("11", 0, 0)),
        ("one_group", (_row("11", QAT, 2),)),
    ],
)
def test_T3_pay_totals_and_bad_counts(
    tmp_path: Path, fault: str, rows: tuple[dict[str, object], ...]
) -> None:
    offer = _offer(rows, tmp_path / "pub")
    anchors, gaps = _take((offer,))
    public = [item for item in anchors if item.origin == "public"]
    if fault in {"pay", "total_fits"}:
        assert len(public) == 1
        assert public[0].value == Fraction(2, 10)
        assert all(item.value != 90 for item in public)
    else:
        assert public == []
        reason = "total_mismatch" if fault == "total_miss" else "unreadable_public"
        assert [gap.reason for gap in gaps] == [reason]


@pytest.mark.parametrize(
    "population,period,measure,chain_period,reason",
    [
        (
            "invented_other",
            PERIOD,
            "nationality_share",
            PERIOD,
            "mismatched_population",
        ),
        (POPULATION, "2017", "nationality_share", "2017", "mismatched_period"),
        (POPULATION, PERIOD, "employees", PERIOD, "mismatched_measure"),
        (POPULATION, PERIOD, "nationality_share", "2017", "mismatched_period"),
    ],
)
def test_T4_incompatible_offer_is_a_gap_and_shares_refuse(
    tmp_path: Path,
    population: str,
    period: str,
    measure: str,
    chain_period: str,
    reason: str,
) -> None:
    offer = _offer(
        _pair("11", 2, 8),
        tmp_path / "pub",
        population=population,
        period=period,
        measure=measure,
        chain_period=chain_period,
    )
    anchors, gaps = _take((offer,))
    assert [item for item in anchors if item.origin == "public"] == []
    assert any(gap.reason == reason for gap in gaps)
    confirmed, mix = _mix()
    with pytest.raises(CalibrationError, match="missing_calibration"):
        activity_shares(
            confirmed,
            mix,
            shares_from_selection(
                _selection(anchors, gaps), population=POPULATION, period=PERIOD
            ),
            ("A",),
            GRANT,
            period=PERIOD,
            population=POPULATION,
            needed_mounts=MOUNTS,
            needed_role=ROLE,
        )


def test_T4_older_year_never_answers(tmp_path: Path) -> None:
    rows = _pair("11", 2, 8, year="2017") + _pair("11", 9, 1, year="2016")
    offer = _offer(rows, tmp_path / "pub")
    anchors, gaps = _take((offer,))
    assert [item for item in anchors if item.origin == "public"] == []
    assert any(gap.reason == "mismatched_period" for gap in gaps)


@pytest.mark.parametrize(
    "declaration",
    [None, _decl(confirmed=False), _decl(population=""), _decl(unit="")],
)
def test_T5_missing_or_unconfirmed_declaration_is_a_gap(
    tmp_path: Path, declaration: ShareDeclaration | None
) -> None:
    offer = _offer(_pair("11", 2, 8), tmp_path / "pub")
    anchors, gaps = _take((offer,), declaration=declaration)
    assert [item for item in anchors if item.origin == "public"] == []
    assert any(gap.reason == "missing_metadata" for gap in gaps)


def test_T6_unmapped_code_is_a_gap(tmp_path: Path) -> None:
    offer = _offer(_pair("99", 2, 8), tmp_path / "pub")
    anchors, gaps = _take((offer,))
    assert [item for item in anchors if item.origin == "public"] == []
    assert any(gap.reason == "unmapped_activity" for gap in gaps)


def test_T6_two_codes_on_one_activity_refuse_unless_parts(tmp_path: Path) -> None:
    rows = _pair("11", 1, 1) + _pair("13", 1, 3)
    offer = _offer(rows, tmp_path / "pub")
    anchors, gaps = _take((offer,), activity_map=_amap(parts_of=frozenset()))
    assert [item for item in anchors if item.origin == "public"] == []
    assert any(gap.reason == "duplicate_activity" for gap in gaps)
    anchors, gaps = _take(
        (offer,),
        activity_map=_amap(parts_of=frozenset({"A"})),
    )
    public = [item for item in anchors if item.origin == "public"]
    assert len(public) == 1
    assert public[0].activity == "A"
    assert public[0].value == Fraction(2, 6)
    assert public[0].value != (Fraction(1, 2) + Fraction(1, 4)) / 2


def test_T7_same_cover_equal_counts_once_unequal_is_a_gap(tmp_path: Path) -> None:
    rows = _pair("11", 2, 8)
    same = (
        _offer(rows, tmp_path / "a", key=KEY_ALL),
        _offer(rows, tmp_path / "b", key=KEY_ALL_B),
    )
    anchors, _gaps = _take(same)
    public = [item for item in anchors if item.origin == "public"]
    assert len(public) == 1
    assert public[0].value == Fraction(1, 5)
    other = _pair("11", 3, 7)
    clash = (
        _offer(rows, tmp_path / "c", key=KEY_ALL),
        _offer(other, tmp_path / "d", key=KEY_ALL_B),
    )
    anchors, gaps = _take(clash)
    assert [item for item in anchors if item.origin == "public"] == []
    assert any(gap.reason == "duplicate_public_group" for gap in gaps)


def test_T7_covers_parts_and_digit_lengths(tmp_path: Path) -> None:
    whole = _offer(_pair("11", 4, 6), tmp_path / "all", key=KEY_ALL)
    under = _offer(_pair("11", 1, 2), tmp_path / "under", key=KEY_UNDER)
    ten = _offer(_pair("11", 3, 4), tmp_path / "ten", key=KEY_TEN)
    anchors, _gaps = _take((whole, under, ten))
    public = [item for item in anchors if item.origin == "public"]
    assert len(public) == 1
    assert public[0].value == Fraction(4, 10)
    anchors, gaps = _take((under, ten))
    public = [item for item in anchors if item.origin == "public"]
    assert len(public) == 1
    assert public[0].value == Fraction(4, 10)
    anchors, gaps = _take((under,))
    assert [item for item in anchors if item.origin == "public"] == []
    assert [gap.reason for gap in gaps] == ["size_part_only"]
    anchors, gaps = _take((ten,))
    assert [item for item in anchors if item.origin == "public"] == []
    assert [gap.reason for gap in gaps] == ["size_part_only"]
    bad_whole = _offer(_pair("11", 9, 1), tmp_path / "bad", key=KEY_ALL)
    anchors, gaps = _take((bad_whole, under, ten))
    assert [item for item in anchors if item.origin == "public"] == []
    assert [gap.reason for gap in gaps] == ["parts_mismatch"]
    mixed = _offer(_pair("11", 2, 8) + _pair("1101", 1, 1), tmp_path / "mix")
    anchors, gaps = _take(
        (mixed,),
        activity_map=_amap(code_to_activity={"11": "A", "1101": "B", "12": "B"}),
    )
    assert [item for item in anchors if item.origin == "public"] == []
    assert [gap.reason for gap in gaps] == ["mixed_digit_codes"]


@pytest.mark.parametrize(
    "column,reason",
    [
        ("gender", "public_sex"),
        ("lnw", "public_sex"),
        ("ljns", "public_sex"),
        # No table of the registry spells the column so: refused as unknown.
        ("sex", "unknown_dimension"),
        ("males", "unknown_dimension"),
    ],
)
def test_T8_sex_column_refuses_and_gender_state_is_unchanged(
    tmp_path: Path, column: str, reason: str
) -> None:
    further = _further(tmp_path, period=PERIOD, population=POPULATION)
    before = further.gender
    held = (before.status, before.table, before.chain)
    extra = ((column, "string"),)
    rows = tuple(dict(row, **{column: "invented_side"}) for row in _pair("11", 2, 8))
    offer = _offer(rows, tmp_path / "pub", extra_columns=extra)
    result = select_calibration(
        further,
        (offer,),
        _request("nationality_share", POPULATION),
        None,
        GRANT,
        needed_mounts=MOUNTS,
        needed_role=ROLE,
        share_declaration=_decl(),
        activity_map=_amap(),
    )
    assert [item for item in result.anchors if item.origin == "public"] == []
    assert any(gap.reason == reason for gap in result.gaps)
    assert further.gender is before
    after = further.gender
    assert (after.status, after.table, after.chain) == held
    assert result.gender_draw == before.status


@pytest.mark.parametrize(
    "kwargs,reason",
    [
        ({"alter": True}, "altered_content"),
        ({"omit_receipt": ("publisher",)}, "incomplete_receipt"),
        ({"chain_source": "wage_occ"}, "mismatched_source"),
    ],
)
def test_T9_receipt_faults_match_the_other_readers(
    tmp_path: Path, kwargs: dict, reason: str
) -> None:
    offer = _offer(_pair("11", 2, 8), tmp_path / "pub", **kwargs)
    anchors, gaps = _take((offer,))
    assert [item for item in anchors if item.origin == "public"] == []
    assert any(gap.reason == reason for gap in gaps)


def test_T10_row_and_offer_order_and_share_bounds(tmp_path: Path) -> None:
    rows = list(_pair("11", 2, 8) + _pair("12", 3, 3))
    seen: set[tuple[tuple[str, Fraction], ...]] = set()
    rng = random.Random(202612291)
    for _ in range(8):
        rng.shuffle(rows)
        offer = _offer(tuple(rows), tmp_path / f"pub{_}")
        anchors, _gaps = _take((offer,))
        public = tuple(
            sorted(
                (item.activity, item.value)
                for item in anchors
                if item.origin == "public"
            )
        )
        seen.add(public)
        for _activity, share in public:
            assert Fraction(0) <= share <= Fraction(1)
    assert len(seen) == 1
    offer_a = _offer(_pair("11", 2, 8), tmp_path / "oa")
    offer_b = _offer(_pair("12", 3, 3), tmp_path / "ob", key=KEY_ALL)
    first, _ = _take((offer_a, offer_b), activity_map=_amap())
    second, _ = _take((offer_b, offer_a), activity_map=_amap())
    assert sorted(
        (i.activity, i.value) for i in first if i.origin == "public"
    ) == sorted((i.activity, i.value) for i in second if i.origin == "public")


def test_T11_no_private_number_in_printed_forms(tmp_path: Path) -> None:
    further = _further(
        tmp_path,
        nat_rows=(("A", "sentinel_alpha", "17"), ("A", "sentinel_beta", "19")),
        period=PERIOD,
        population=POPULATION,
    )
    offer = _offer(_pair("11", 2, 8), tmp_path / "pub")
    mapping = CategoryMap(
        source_to_group={"sentinel_alpha": "g_q", "sentinel_beta": "g_n"},
        activity_to_activity={"A": "A"},
        period=PERIOD,
        confirmed=True,
    )
    result = select_calibration(
        further,
        (offer,),
        _request("nationality_share", POPULATION),
        mapping,
        GRANT,
        needed_mounts=MOUNTS,
        needed_role=ROLE,
        share_declaration=_decl(),
        activity_map=_amap(code_to_activity={"11": "A"}),
    )
    shown = " ".join(
        [
            result.public_status(),
            repr(result),
            str(result),
            *(repr(gap) + str(gap) + gap.reason for gap in result.gaps),
        ]
    )
    for planted in ("17", "19", "sentinel_alpha", "sentinel_beta"):
        assert planted not in shown
    private = next(item for item in result.anchors if item.origin != "public")
    with pytest.raises(CalibrationError, match="missing_calibration"):
        share_from_private_anchor(private, private.chain or offer.chain)


def test_T12_other_tables_stay_gaps_and_old_readers_answer(tmp_path: Path) -> None:
    further = _further(tmp_path, period="2018", population="invented_paid")
    from custodian.tests.test_calibration_selection import (
        PayMap,
        SizeRelation,
        _approved,
        _wage_rows,
    )
    from custodian.tests.test_calibration_selection import (
        _offer as _wage_offer,
    )

    wage = _wage_offer(
        "wage_occ",
        "monthly_average_wage",
        _wage_rows(),
        population="invented_paid",
        cache=tmp_path / "wage",
    )
    pay = _select(
        further,
        (wage,),
        _request("monthly_average_wage", "invented_paid"),
        resolution=_approved(tmp_path),
        pay_map=PayMap(True, {"occ_a": "A"}, frozenset({"A"})),
    )
    public = [item for item in pay.anchors if item.origin == "public"]
    assert len(public) == 1
    assert public[0].value == Decimal("17.5")
    for name in ("est_size_act", "census_2020_workbook", "est_census_2015_muni"):
        assert any(
            gap.table == name and gap.reason == "unsupported_coverage"
            for gap in pay.gaps
        )
    size_row = {
        "year": "2018",
        "activity_code": "act_inv",
        "main_economic_activity": "act_inv",
        "lnsht_lqtsdy_lry_ysy": "act_inv",
        "size_of_establishment": "s01_09",
        "hjm_lmnsh": "s01_09",
        "number_of_employees": 3,
        "number_of_establishments": 4,
    }
    size = _wage_offer(
        "sec_hr_size",
        "establishments",
        (size_row,),
        population="invented_sites",
        release=("pub_sector_accounts",),
        cache=tmp_path / "size",
    )
    sized = _select(
        further,
        (size,),
        _request("establishments", "invented_sites"),
        size_relation=SizeRelation(True, {"s01_09": "invented_band"}),
    )
    chosen = [item for item in sized.anchors if item.source_id == "sec_hr_size"]
    assert len(chosen) == 1
    assert chosen[0].value == Decimal(4)
    census = _wage_offer(
        "est_census",
        "establishments",
        (
            {
                "period": "2018",
                "indicator": "establishments",
                "value": 4,
                "unit": "establishments",
            },
        ),
        population="invented_sites",
        release=("pub_census_national",),
        cache=tmp_path / "census",
    )
    censused = _select(further, (census,), _request("establishments", "invented_sites"))
    assert [
        item.value for item in censused.anchors if item.source_id == "est_census"
    ] == [Decimal(4)]


def test_N11_private_share_does_not_fill_a_public_gap(tmp_path: Path) -> None:
    further = _further(
        tmp_path,
        nat_rows=(("A", "sentinel_alpha", "5"), ("A", "sentinel_beta", "5")),
        period=PERIOD,
        population=POPULATION,
    )
    mapping = CategoryMap(
        source_to_group={"sentinel_alpha": "g_q", "sentinel_beta": "g_n"},
        activity_to_activity={"A": "A"},
        period=PERIOD,
        confirmed=True,
    )
    result = select_calibration(
        further,
        (),
        _request("nationality_share", POPULATION),
        mapping,
        GRANT,
        needed_mounts=MOUNTS,
        needed_role=ROLE,
        share_declaration=_decl(),
        activity_map=_amap(code_to_activity={"11": "A"}),
    )
    assert [item for item in result.anchors if item.origin == "public"] == []
    shares = shares_from_selection(result, population=POPULATION, period=PERIOD)
    assert shares == ()
    confirmed, mix = _mix()
    with pytest.raises(CalibrationError, match="missing_calibration"):
        activity_shares(
            confirmed,
            mix,
            shares,
            ("A",),
            GRANT,
            period=PERIOD,
            population=POPULATION,
            needed_mounts=MOUNTS,
            needed_role=ROLE,
        )


INT_COLUMNS = tuple(
    (name, "integer" if name in {"activity_code", "value"} else kind)
    for name, kind in COLUMNS
)
MAP_QG = CategoryMap(
    source_to_group={"sentinel_alpha": "g_q", "sentinel_beta": "g_n"},
    activity_to_activity={"A": "A"},
    period=PERIOD,
    confirmed=True,
)


def _share_select(
    further,
    offers,
    tmp_path: Path,
    *,
    declaration=_DEFAULT,
    mapping=None,
    activity_map=_DEFAULT,
):
    del tmp_path
    return select_calibration(
        further,
        offers,
        _request("nationality_share", POPULATION),
        MAP_QG if mapping is None else mapping,
        GRANT,
        needed_mounts=MOUNTS,
        needed_role=ROLE,
        share_declaration=_decl() if declaration is _DEFAULT else declaration,
        activity_map=_amap(code_to_activity={"11": "A"})
        if activity_map is _DEFAULT
        else activity_map,
    )


def _private_q(result, activity: str = "A") -> list:
    return [
        item
        for item in result.anchors
        if item.origin != "public" and item.group == "g_q" and item.activity == activity
    ]


def _chain_payload(chain) -> dict[str, str]:
    return {
        "source_id": chain.source_id,
        "publisher": chain.publisher,
        "dataset": chain.dataset,
        "licence": chain.licence,
        "retrieved": chain.retrieved,
        "sha256": chain.sha256,
        "period": chain.period,
        "method": chain.method,
        "method_version": chain.method_version,
    }


def _derived_hash(chains) -> str:
    from eii_core.manifest import canonical_json

    ordered = sorted(
        (_chain_payload(item) for item in chains),
        key=lambda row: canonical_json(row),
    )
    return hashlib.sha256(canonical_json(ordered).encode()).hexdigest()


def _further_ab(tmp_path: Path):
    return _further(
        tmp_path,
        nat_rows=(("A", "sentinel_alpha", "5"), ("A", "sentinel_beta", "5")),
        period=PERIOD,
        population=POPULATION,
    )


@pytest.mark.parametrize(
    "declaration,mapping",
    [
        (_decl(qatari_category=""), MAP_QG),
        (_decl(qatari_category="sentinel_unknown"), MAP_QG),
        (_decl(qatari_category="g_q"), MAP_QG),
        (_decl(confirmed=False), MAP_QG),
        (
            _decl(),
            CategoryMap(
                source_to_group={
                    "sentinel_alpha": "g_q",
                    "sentinel_beta": "g_q",
                },
                activity_to_activity={"A": "A"},
                period=PERIOD,
                confirmed=True,
            ),
        ),
    ],
)
def test_T13_unknown_qatari_never_private_beside_public(
    tmp_path: Path, declaration, mapping
) -> None:
    further = _further_ab(tmp_path)
    offer = _offer(_pair("11", 2, 8), tmp_path / "pub")
    result = _share_select(
        further, (offer,), tmp_path, declaration=declaration, mapping=mapping
    )
    public = [
        item
        for item in result.anchors
        if item.origin == "public" and item.activity == "A"
    ]
    if declaration.confirmed and declaration.qatari_category != "":
        assert public
        assert public[0].value == Fraction(1, 5)
    assert _private_q(result) == []
    assert any(gap.reason == "unmapped_qatari" for gap in result.gaps)


def test_T13_omitted_caller_word_still_leads_and_keeps_other_groups(
    tmp_path: Path,
) -> None:
    further = _further_ab(tmp_path)
    offer = _offer(_pair("11", 2, 8), tmp_path / "pub")
    result = _share_select(further, (offer,), tmp_path)
    public = [
        item
        for item in result.anchors
        if item.origin == "public" and item.activity == "A"
    ]
    assert len(public) == 1
    assert public[0].value == Fraction(1, 5)
    assert _private_q(result) == []
    other = [
        item
        for item in result.anchors
        if item.origin != "public" and item.group == "g_n" and item.activity == "A"
    ]
    assert len(other) == 1
    assert other[0].value == 5


def test_T13_unreadable_public_withholds_private_qatari(tmp_path: Path) -> None:
    further = _further_ab(tmp_path)
    offer = _offer(_pair("11", 2, 8), tmp_path / "pub", alter=True)
    result = _share_select(further, (offer,), tmp_path)
    assert [item for item in result.anchors if item.origin == "public"] == []
    assert _private_q(result) == []


def test_T14_integer_codes_match_text_and_refuse_bad_shapes(tmp_path: Path) -> None:
    text_offer = _offer(_pair("11", 2, 8), tmp_path / "text")
    text_anchors, _ = _take((text_offer,))
    text_share = next(item.value for item in text_anchors if item.origin == "public")
    int_rows = (
        {**_row("11", QAT, 2), "activity_code": 11, "value": 2},
        {**_row("11", NON, 8), "activity_code": 11, "value": 8},
    )
    int_offer = _offer(int_rows, tmp_path / "ints", columns=INT_COLUMNS)
    int_anchors, int_gaps = _take((int_offer,))
    public = [item for item in int_anchors if item.origin == "public"]
    assert public, int_gaps
    assert public[0].value == text_share == Fraction(1, 5)
    for bad in (True, 1.0, -1):
        bad_rows = (
            {**_row("11", QAT, 2), "activity_code": bad, "value": 2},
            {**_row("11", NON, 8), "activity_code": bad, "value": 8},
        )
        offer = _offer(bad_rows, tmp_path / f"bad{bad}", columns=INT_COLUMNS)
        anchors, gaps = _take(
            (offer,),
            activity_map=_amap(code_to_activity={"1": "A", "11": "A"}),
        )
        assert [item for item in anchors if item.origin == "public"] == []
        assert any(gap.reason == "unreadable_public" for gap in gaps)
    clash_map = _amap(code_to_activity={"11": "A", "011": "B"})
    clash_offer = _offer(int_rows, tmp_path / "clash", columns=INT_COLUMNS)
    anchors, gaps = _take((clash_offer,), activity_map=clash_map)
    assert [item for item in anchors if item.origin == "public"] == []
    assert any(gap.reason == "ambiguous_activity_code" for gap in gaps)


def test_T15_sex_declaration_unusual_name_unknown_column_gender_state(
    tmp_path: Path,
) -> None:
    further = _further(tmp_path, period=PERIOD, population=POPULATION)
    before = further.gender
    held = (before.status, before.table, before.chain)
    declared = _offer(
        _pair("11", 2, 8),
        tmp_path / "decl",
        public_splits=("nationality", "sex"),
    )
    result = select_calibration(
        further,
        (declared,),
        _request("nationality_share", POPULATION),
        MAP_QG,
        GRANT,
        needed_mounts=MOUNTS,
        needed_role=ROLE,
        share_declaration=_decl(),
        activity_map=_amap(),
    )
    assert [item for item in result.anchors if item.origin == "public"] == []
    assert any(gap.reason == "public_sex" for gap in result.gaps)
    extra = (("lnw", "string"),)
    rows = tuple(dict(row, lnw="invented_side") for row in _pair("11", 2, 8))
    named = _offer(rows, tmp_path / "lnw", extra_columns=extra)
    anchors, gaps = _take((named,))
    assert [item for item in anchors if item.origin == "public"] == []
    assert any(gap.reason == "public_sex" for gap in gaps)
    one = (("invented_band", "string"),)
    one_rows = tuple(dict(row, invented_band="only") for row in _pair("11", 2, 8))
    anchors, gaps = _take((_offer(one_rows, tmp_path / "one", extra_columns=one),))
    assert [item for item in anchors if item.origin == "public"] == []
    assert any(gap.reason == "unknown_dimension" for gap in gaps)
    two_rows = (
        dict(_row("11", QAT, 2), invented_band="left"),
        dict(_row("11", NON, 8), invented_band="right"),
    )
    anchors, gaps = _take((_offer(two_rows, tmp_path / "two", extra_columns=one),))
    assert [item for item in anchors if item.origin == "public"] == []
    assert any(gap.reason == "unknown_dimension" for gap in gaps)
    assert further.gender is before
    after = further.gender
    assert (after.status, after.table, after.chain) == held


def test_T16_each_share_keeps_its_own_chain_in_both_orders(tmp_path: Path) -> None:
    offer_a = _offer(_pair("11", 2, 8), tmp_path / "oa")
    offer_b = _offer(_pair("12", 3, 3), tmp_path / "ob", key=KEY_ALL)
    for offers in ((offer_a, offer_b), (offer_b, offer_a)):
        anchors, _gaps = _take(offers, activity_map=_amap())
        by_act = {item.activity: item for item in anchors if item.origin == "public"}
        assert by_act["A"].chain is offer_a.chain
        assert by_act["B"].chain is offer_b.chain
        assert by_act["A"].chain.sha256 == offer_a.chain.sha256
        assert by_act["B"].chain.sha256 == offer_b.chain.sha256
    under = _offer(_pair("11", 1, 2), tmp_path / "under", key=KEY_UNDER)
    ten = _offer(_pair("11", 3, 4), tmp_path / "ten", key=KEY_TEN)
    for offers in ((under, ten), (ten, under)):
        anchors, _gaps = _take(offers)
        public = [item for item in anchors if item.origin == "public"]
        assert len(public) == 1
        held = public[0].chains
        assert {item.sha256 for item in held} == {
            under.chain.sha256,
            ten.chain.sha256,
        }
        assert public[0].chain is not None
        assert public[0].chain.sha256 == _derived_hash((under.chain, ten.chain))
        assert "sum" in public[0].chain.method
    same_a = _offer(_pair("11", 2, 8), tmp_path / "ea", key=KEY_ALL)
    same_b = _offer(_pair("11", 2, 8), tmp_path / "eb", key=KEY_ALL_B)
    hashes = []
    for offers in ((same_a, same_b), (same_b, same_a)):
        anchors, _gaps = _take(offers)
        public = [item for item in anchors if item.origin == "public"]
        assert len(public) == 1
        held = public[0].chains
        assert len(held) == 2
        assert {item.sha256 for item in held} == {
            same_a.chain.sha256,
            same_b.chain.sha256,
        }
        assert public[0].chain is not None
        digest = _derived_hash((same_a.chain, same_b.chain))
        assert public[0].chain.sha256 == digest
        hashes.append(digest)
    assert hashes[0] == hashes[1]


MAP_TWO = CategoryMap(
    source_to_group={"sentinel_alpha": "g_q", "sentinel_beta": "g_n"},
    activity_to_activity={"A": "A", "B": "B"},
    period=PERIOD,
    confirmed=True,
)


def _two_activities(tmp_path: Path, offers, **changes: object):
    further = _further(
        tmp_path,
        nat_rows=tuple(
            (activity, group, "5")
            for activity in ("A", "B")
            for group in ("sentinel_alpha", "sentinel_beta")
        ),
        period=PERIOD,
        population=POPULATION,
    )
    codes = changes.pop("codes", {"11": "A", "12": "B"})
    result = _share_select(
        further,
        offers,
        tmp_path,
        mapping=MAP_TWO,
        activity_map=_amap(code_to_activity=codes),
    )
    public = {item.activity for item in result.anchors if item.origin == "public"}
    left = {
        (item.activity, item.group)
        for item in result.anchors
        if item.origin != "public"
    }
    return public, left


OTHERS = {("A", "g_n"), ("B", "g_n")}


@pytest.mark.parametrize("backwards", [False, True])
@pytest.mark.parametrize("handed", ["11", "12", "none", "strange"])
def test_T18_the_verified_rows_say_what_is_covered(
    tmp_path: Path, handed: str, backwards: bool
) -> None:
    offer = _offer(_pair("11", 2, 8) + _pair("12", 3, 3), tmp_path / "pub")
    rows = tuple(row for row in offer.rows if row["activity_code"] == handed)
    if handed == "strange":
        rows = _pair("99", 1, 1)
    offer = replace(offer, rows=rows)
    older = _offer(
        _pair("11", 1, 9, year="2017") + _pair("12", 1, 9, year="2017"),
        tmp_path / "old",
        key=KEY_ALL_B,
        period="2017",
    )
    offers = (older, offer) if backwards else (offer, older)
    assert _two_activities(tmp_path, offers) == ({"A", "B"}, OTHERS)


@pytest.mark.parametrize("handed", ["11", "12"])
def test_T18_one_table_covers_more_than_the_rows_handed_on(
    tmp_path: Path, handed: str
) -> None:
    offer = _offer(_pair("11", 2, 8) + _pair("12", 3, 3), tmp_path / "pub")
    rows = tuple(row for row in offer.rows if row["activity_code"] == handed)
    assert _two_activities(tmp_path, (replace(offer, rows=rows),)) == (
        {"A", "B"},
        OTHERS,
    )


def test_T18_an_activity_of_another_year_is_covered_by_the_verified_rows(
    tmp_path: Path,
) -> None:
    offer = _offer(_pair("11", 2, 8) + _pair("12", 3, 3, year="2017"), tmp_path / "pub")
    for rows in (offer.rows, offer.rows[:2], ()):
        given = replace(offer, rows=rows)
        assert _two_activities(tmp_path, (given,)) == ({"A"}, OTHERS)


@pytest.mark.parametrize("backwards", [False, True])
def test_T18_a_partial_map_leaves_the_cover_unknown(
    tmp_path: Path, backwards: bool
) -> None:
    offers = (
        _offer(_pair("11", 2, 8), tmp_path / "one"),
        _offer(_pair("12", 3, 3), tmp_path / "two", key=KEY_ALL_B),
    )
    offers = offers[::-1] if backwards else offers
    assert _two_activities(tmp_path, offers, codes={"11": "A"}) == ({"A"}, OTHERS)


def test_T18_an_activity_outside_the_public_table_keeps_its_private_rows(
    tmp_path: Path,
) -> None:
    offer = _offer(_pair("11", 2, 8), tmp_path / "pub")
    assert _two_activities(tmp_path, (offer,)) == ({"A"}, {*OTHERS, ("B", "g_q")})


def test_T18_one_unreadable_table_leaves_the_cover_unknown(tmp_path: Path) -> None:
    good = _offer(_pair("11", 2, 8), tmp_path / "good")
    bad = _offer(_pair("12", 3, 3), tmp_path / "bad", key=KEY_ALL_B, alter=True)
    for offers in ((good, bad), (bad, good)):
        assert _two_activities(tmp_path, offers) == ({"A"}, OTHERS)


@pytest.mark.parametrize("kind", ["parts", "cover", "single"])
def test_T19_every_source_reaches_the_activity_share(tmp_path: Path, kind: str) -> None:
    offers = {
        "parts": (
            _offer(_pair("11", 1, 2), tmp_path / "under", key=KEY_UNDER),
            _offer(_pair("11", 3, 4), tmp_path / "ten", key=KEY_TEN),
        ),
        "cover": (
            _offer(_pair("11", 2, 8), tmp_path / "ea", key=KEY_ALL),
            _offer(
                _pair("11", 2, 8) + _pair("12", 3, 3), tmp_path / "eb", key=KEY_ALL_B
            ),
        ),
        "single": (_offer(_pair("11", 2, 8), tmp_path / "s"),),
    }[kind]
    confirmed, mix = _mix()
    for order in (offers, offers[::-1]):
        anchors, _gaps = _take(order)
        shares = shares_from_selection(
            _selection(anchors), population=POPULATION, period=PERIOD
        )
        (share,) = activity_shares(
            confirmed,
            mix,
            shares,
            ("A",),
            GRANT,
            period=PERIOD,
            population=POPULATION,
            needed_mounts=MOUNTS,
            needed_role=ROLE,
        )
        held = share.public.chains
        assert len(held) == len(offers)
        assert {chain.sha256 for chain in held} == {o.chain.sha256 for o in offers}
        if len(offers) > 1:
            assert share.public.chain.sha256 == _derived_hash(held)
            total = share.public.chain
            for wrong in ((), held[:1], (held[0], held[0]), (total,), (*held, total)):
                with pytest.raises(CalibrationError, match="missing_calibration"):
                    replace(share.public, chains=wrong)
        else:
            assert held == (share.public.chain,)


@pytest.mark.parametrize(
    "setup,reason",
    [
        ("no_table", "no_public_table"),
        ("unknown_cover", "missing_metadata"),
        ("incomplete_lineage", "incomplete_lineage"),
        ("unconfirmed_map", "unconfirmed_mapping"),
        ("absent_map", "unconfirmed_mapping"),
        ("population", "mismatched_population"),
        ("period", "mismatched_period"),
        ("measure", "mismatched_measure"),
        ("chain_period", "mismatched_period"),
        ("unmapped_qatari", "unmapped_qatari"),
    ],
)
def test_T17_each_refusal_names_its_reason(
    tmp_path: Path, setup: str, reason: str
) -> None:
    further = _further_ab(tmp_path)
    offer = _offer(_pair("11", 2, 8), tmp_path / "pub")
    offers: tuple = (offer,)
    declaration = _decl()
    activity_map = _amap(code_to_activity={"11": "A"})
    mapping = MAP_QG
    if setup == "no_table":
        offers = ()
    elif setup == "unknown_cover":
        declaration = _decl(table_cover={KEY_ALL: "invented_cover"})
    elif setup == "incomplete_lineage":
        offers = (_offer(_pair("11", 2, 8), tmp_path / "lin", incomplete_chain=True),)
    elif setup == "unconfirmed_map":
        activity_map = _amap(confirmed=False, code_to_activity={"11": "A"})
    elif setup == "absent_map":
        activity_map = None
    elif setup == "population":
        offers = (
            _offer(
                _pair("11", 2, 8),
                tmp_path / "pop",
                population="invented_other",
            ),
        )
    elif setup == "period":
        offers = (_offer(_pair("11", 2, 8), tmp_path / "per", period="2017"),)
    elif setup == "measure":
        offers = (_offer(_pair("11", 2, 8), tmp_path / "mea", measure="employees"),)
    elif setup == "chain_period":
        offers = (_offer(_pair("11", 2, 8), tmp_path / "ch", chain_period="2017"),)
    elif setup == "unmapped_qatari":
        declaration = _decl(qatari_category="")
    result = _share_select(
        further,
        offers,
        tmp_path,
        declaration=declaration,
        mapping=mapping,
        activity_map=activity_map,
    )
    assert any(gap.reason == reason for gap in result.gaps)
    if setup != "unmapped_qatari":
        assert [item for item in result.anchors if item.origin == "public"] == []
