"""S4-T11 public-first calibration selection on invented inputs."""

from __future__ import annotations

import csv
import hashlib
import json
import re
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest
from custodian.tests.worldgen.further_support import handed_further
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from eii_custodian.publicdata.fetch.registry import Entry
from eii_custodian.publicdata.fetch.snapshots import publish_snapshot
from eii_custodian.publicdata.series.parse import FIELD_MAP
from eii_custodian.publicdata.series.reconcile import Resolution
from eii_custodian.worldgen.calibration.declared import read_declaration
from eii_custodian.worldgen.calibration.fit import PASS, matched_outcome
from eii_custodian.worldgen.calibration.further import load_further
from eii_custodian.worldgen.calibration.sandbox import SandboxGrant
from eii_custodian.worldgen.calibration.selection import (
    CategoryMap,
    PayMap,
    PublicOffer,
    SelectionRequest,
    SizeRelation,
    SourceChain,
    select_calibration,
)
from eii_custodian.worldgen.calibration.table import CalibrationError
from eii_custodian.worldgen.isic import IsicReference

REFERENCE = IsicReference(sections=("A", "B", "C"), section_of_division={}, classes={})
MOUNTS = frozenset({"calibration_mount"})
ROLE = "invented_reader"
GRANT = SandboxGrant(mounts=MOUNTS, role=ROLE)
NAT = (("act", "activity"), ("grp", "category"), ("n", "whole"))
PAY = (
    ("act", "activity"),
    ("occ", "occupation_group"),
    ("sz", "size"),
    ("basis", "measure"),
    ("pct", "percentile"),
    ("pay", "amount"),
)
GENDER = (
    ("occ", "occupation_group"),
    ("act", "activity"),
    ("grp", "category"),
    ("n", "whole"),
)
UNSUPPORTED = (
    "est_size_act",
    "census_2020_workbook",
    "est_census_2015_muni",
)


def _decl(role: str, file_name: str, columns: tuple[tuple[str, str], ...]) -> dict:
    return {
        "role": role,
        "file": file_name,
        "columns": [{"name": name, "kind": kind} for name, kind in columns],
    }


def _write(
    path: Path, header: tuple[str, ...], rows: tuple[tuple[str, ...], ...]
) -> None:
    with path.open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


def _further(
    folder: Path,
    nat_rows: tuple[tuple[str, ...], ...] = (
        ("A", "sentinel_alpha", "3"),
        ("A", "sentinel_beta", "5"),
    ),
    pay_rows: tuple[tuple[str, ...], ...] = (
        ("A", "1", "s01_09", "basic", "p50", "14.5"),
        ("A", "1", "s01_09", "mean", "p50", "99"),
        ("A", "1", "s01_09", "establishments", "p50", "99"),
    ),
    *,
    period: str | None = None,
    population: str | None = None,
    gender_rows: tuple[tuple[str, ...], ...] | None = None,
):
    def declared(role: str, file_name: str, columns: tuple[tuple[str, str], ...]):
        item = _decl(role, file_name, columns)
        if period is not None:
            item["period"] = period
        if population is not None:
            item["population"] = population
        return item

    payload = {
        "min_companies": 1,
        "min_employees": 1,
        "salary_rounding_unit": "1",
        "further_tables": [
            declared("nationality_mix", "invented_mix.csv", NAT),
            declared("salary_spread", "invented_spread.csv", PAY),
        ],
    }
    if gender_rows is not None:
        payload["further_tables"].append(
            declared("gender_mix", "invented_gender.csv", GENDER)
        )
        _write(
            folder / "invented_gender.csv",
            tuple(name for name, _k in GENDER),
            gender_rows,
        )
    (folder / "declared_format.json").write_text(json.dumps(payload))
    _write(folder / "invented_mix.csv", tuple(name for name, _k in NAT), nat_rows)
    _write(folder / "invented_spread.csv", tuple(name for name, _k in PAY), pay_rows)
    tables, declaration = handed_further(folder)
    return load_further(
        tables,
        read_declaration(declaration),
        REFERENCE,
        GRANT,
        needed_mounts=MOUNTS,
        needed_role=ROLE,
    )


def _entry(source_id: str, release: tuple[str, ...] = ()) -> Entry:
    kinds = {
        "paid_employment_workers": "integer",
        "monthly_average_wage_qr": "number",
        "number_of_employees": "integer",
        "number_of_establishments": "integer",
    }
    columns = tuple(
        (name, kinds.get(name, "string")) for name in FIELD_MAP.get(source_id, {})
    )
    return Entry(
        key=source_id,
        source_id=source_id,
        slug="invented",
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
        public_splits=(),
        commit_allowed=False,
        release_tables=release,
        caveat_keys=(),
        columns=columns,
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


def _chain(source_id: str, period: str, sha256: str) -> SourceChain:
    return SourceChain(
        source_id=source_id,
        publisher="Invented Publisher",
        dataset="invented-dataset",
        licence="invented-licence",
        retrieved="2018-06-01",
        sha256=sha256,
        period=period,
        method="public-series",
        method_version="1",
    )


def _request(measure: str, population: str) -> SelectionRequest:
    return SelectionRequest(
        population=population,
        period="2018",
        measure=measure,
        worker_groups=frozenset({"g1", "g2", "g_a", "g_b", "g_q", "g_n"}),
    )


def _wage_rows() -> tuple[dict[str, object], ...]:
    def row(gender: str, workers: int, wage: str) -> dict[str, object]:
        return {
            "year": "2018",
            "gender": gender,
            "lnw": gender,
            "occupation": "occ_a",
            "lmhn": "occ_a",
            "paid_employment_workers": workers,
            "monthly_average_wage_qr": Decimal(wage),
        }

    return (row("synth_a", 2, "10"), row("synth_b", 6, "20"))


def _canonical(rows: tuple[dict[str, object], ...]) -> bytes:
    def encode(value: object) -> str:
        if isinstance(value, Decimal):
            return f"DECIMAL:{value}"
        raise TypeError(type(value).__name__)

    text = json.dumps(
        [dict(row) for row in rows], default=encode, separators=(",", ":")
    )
    text = re.sub(r'"DECIMAL:([0-9]+(?:\.[0-9]+)?)"', r"\1", text)
    return text.encode()


def _offer(
    source_id: str,
    measure: str,
    rows: tuple[dict[str, object], ...],
    *,
    population: str,
    period: str = "2018",
    sha256: str | None = None,
    release: tuple[str, ...] = (),
    cache: Path | None = None,
    omit_receipt: tuple[str, ...] = (),
    alter: bool = False,
    body: bytes | None = None,
) -> PublicOffer:
    body = _canonical(rows) if body is None else body
    digest = hashlib.sha256(body).hexdigest() if sha256 is None else sha256
    entry = _entry(source_id, release)
    if cache is not None and digest:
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
        # Match fetch.receipts.commit_pair, including its receipt aliases.
        snapshot = publish_snapshot(
            folder, entry.extension, body, receipt, compatibility=True
        )
        if alter:
            snapshot.path.write_bytes(body + b"\n")
    return PublicOffer(
        source_id=source_id,
        population=population,
        period=period,
        measure=measure,
        rows=rows,
        entry=entry,
        chain=_chain(source_id, period, digest),
        cache=cache,
    )


def _approved(folder: Path) -> Resolution:
    record = folder / "wage-record.json"
    record.write_text('{"item":"R2"}\n')
    digest = hashlib.sha256(record.read_bytes()).hexdigest()
    sources = ["wage_act", "wage_occ"]
    note = {
        "approved": True,
        "reviewer_role": "owner-delegated advisor",
        "record": record.name,
        "record_sha256": digest,
        "sources": sources,
    }
    sign_off = folder / "sign-off.json"
    sign_off.write_text(json.dumps(note))
    return Resolution(record, sign_off, frozenset(sources))


def _select(
    further,
    offers,
    request,
    mapping=None,
    resolution=None,
    grant=GRANT,
    pay_map=None,
    size_relation=None,
):
    return select_calibration(
        further,
        offers,
        request,
        mapping,
        grant,
        needed_mounts=MOUNTS,
        needed_role=ROLE,
        resolution=resolution,
        pay_map=pay_map,
        size_relation=size_relation,
    )


def _assert_unsupported(result) -> None:
    for name in UNSUPPORTED:
        assert any(
            gap.table == name and gap.reason == "unsupported_coverage"
            for gap in result.gaps
        )


@pytest.mark.parametrize(
    "category",
    (
        "sentinel_total",
        "sentinel_subtotal",
        "sentinel_unknown",
        "sentinel_rest",
        "other",
        "international_visitors",
        "invented_alpha",
    ),
)
def test_T3_unconfirmed_group_category(category: str) -> None:
    from custodian.tests.test_calibration_groups import confirm, group_case, refusal

    case = group_case((("A", "sentinel_alpha", "40"), ("A", category, "60")))
    refusal(lambda: confirm(case), "unmapped_category")


@pytest.mark.parametrize("side", (0, 1))
def test_T3_overlap_is_symmetric(side: int) -> None:
    from custodian.tests.test_calibration_groups import (
        confirm,
        group_case,
        refusal,
        word_rows,
        words_bytes,
    )

    rows = word_rows()
    rows[side]["overlaps"] = rows[1 - side]["code"]
    case = group_case(words=words_bytes(rows))
    refusal(lambda: confirm(case), "unmapped_category")


def test_T3_missing_marked_group() -> None:
    from custodian.tests.test_calibration_groups import confirm, group_case, refusal

    case = group_case((("A", "sentinel_beta", "100"),))
    refusal(lambda: confirm(case), "unmapped_category")


def test_T3_exact_code_boundary() -> None:

    from custodian.tests.test_calibration_groups import confirm, group_case, refusal
    from custodian.tests.worldgen.further_support import table_bytes

    case = group_case((("A", "sentinel_alpha", "100"),))
    # Independently defend this handed-value boundary as well as the reader's
    # codes rule. Keep the digest correct while planting a case-only likeness.
    data = table_bytes(("act", "grp", "n"), (("A", "SENTINEL_ALPHA", "100"),))
    digest = hashlib.sha256(data).hexdigest()
    raw = json.loads(case.declaration)
    raw["further_tables"][0]["sha256"] = digest
    declaration = json.dumps(raw).encode()
    mix = replace(
        case.mix,
        rows=({"act": "A", "grp": "SENTINEL_ALPHA", "n": "100"},),
        sha256=digest,
    )
    first = replace(case.first, declared_format=read_declaration(declaration))
    refusal(
        lambda: confirm(case, mix=mix, first_table=first, declaration=declaration),
        "unmapped_category",
    )


@pytest.mark.parametrize(
    "fault",
    (
        "two_marked",
        "no_marked",
        "rest_marked",
        "rest_overlap_from",
        "rest_overlap_to",
        "two_rests",
    ),
)
def test_group_word_list_decision_cases(fault: str) -> None:
    from custodian.tests.test_calibration_groups import broken_words, refusal

    from eii_custodian.worldgen.calibration.groups import read_group_words

    refusal(lambda: read_group_words(broken_words(fault)), "unmapped_category")


@pytest.mark.parametrize(
    "whole,count",
    ((100, 97), (100, 103), (50, 48), (50, 52), (1, 0), (1, 2), (100, 104)),
)
def test_T6_outside_limit(whole: int, count: int) -> None:
    from custodian.tests.test_calibration_groups import confirm, group_case, refusal

    case = group_case(
        (("A", "sentinel_alpha", str(count)),),
        workforce=(("1", "A", "s01_09", str(whole), "7"),),
    )
    refusal(lambda: confirm(case), "FIT_OUT_OF_TOLERANCE")


@pytest.mark.parametrize("whole,count", ((100, 98), (100, 102), (50, 49), (50, 51)))
def test_T6_exact_limit_passes(whole: int, count: int) -> None:
    from custodian.tests.test_calibration_groups import confirm, group_case

    case = group_case(
        (("A", "sentinel_alpha", str(count)),),
        workforce=(("1", "A", "s01_09", str(whole), "7"),),
    )
    assert confirm(case).activities == ("A",)


@pytest.mark.parametrize("count", ("104", "2"))
def test_T6_missing_small_cells_and_pool_widen_nothing(count: str) -> None:
    from custodian.tests.test_calibration_groups import confirm, group_case, refusal

    workforce = (("1", "A", "s50_plus", "100", "7"), ("2", "*", "*", "2", "7"))
    activity = "A" if count == "104" else "B"
    case = group_case(((activity, "sentinel_alpha", count),), workforce=workforce)
    refusal(lambda: confirm(case), "FIT_OUT_OF_TOLERANCE")


def test_T6_missing_activity_in_mix_is_for_later_shares() -> None:
    from custodian.tests.test_calibration_groups import confirm, group_case

    case = group_case(
        workforce=(("1", "A", "s01_09", "100", "7"), ("1", "B", "s01_09", "50", "7"))
    )
    assert confirm(case).activities == ("A",)


@pytest.mark.parametrize("whole", (50, 100))
@pytest.mark.parametrize("slipped", ("sentinel_total", "sentinel_subtotal"))
@pytest.mark.parametrize("missing_small", (False, True))
def test_T6_known_total_or_subtotal_found_only_by_sum(
    whole: int, slipped: str, missing_small: bool
) -> None:
    from custodian.tests.test_calibration_groups import (
        confirm,
        group_case,
        refusal,
        word_rows,
        words_bytes,
    )

    words = word_rows()
    words.append(
        dict(
            words[1],
            code=slipped,
            name_en="Fictional Additional",
            name_ar="اسم تجريبي إضافي",
        )
    )
    band = "s50_plus" if missing_small else "s01_09"
    case = group_case(
        (("A", "sentinel_alpha", str(whole)), ("A", slipped, str(whole // 50 + 1))),
        workforce=(("1", "A", band, str(whole), "7"),),
        words=words_bytes(words),
    )
    refusal(lambda: confirm(case), "FIT_OUT_OF_TOLERANCE")


@pytest.mark.parametrize("kind", ("category", "size"))
def test_group_shape_decision_cases(kind: str) -> None:
    from custodian.tests.test_calibration_groups import (
        COLUMNS,
        confirm,
        group_case,
        refusal,
    )

    extra = "sentinel_beta" if kind == "category" else "whole"
    case = group_case(
        (("A", "sentinel_alpha", "100", extra),),
        columns=(*COLUMNS, ("extra", kind)),
    )
    refusal(lambda: confirm(case), "unmapped_category")


def test_worker_weighted_public_mean_leads_when_pay_is_released(tmp_path: Path) -> None:
    further = _further(tmp_path, period="2018", population="invented_paid")
    offer = _offer(
        "wage_occ",
        "monthly_average_wage",
        _wage_rows(),
        population="invented_paid",
        cache=tmp_path / "pub",
    )
    result = _select(
        further,
        (offer,),
        _request("monthly_average_wage", "invented_paid"),
        resolution=_approved(tmp_path),
        pay_map=PayMap(True, {"occ_a": "A"}, frozenset({"A"})),
    )
    public = [item for item in result.anchors if item.origin == "public"]
    assert len(public) == 1
    assert public[0].value == Decimal("17.5")
    assert public[0].period == "2018"
    assert public[0].consumer == "pay"
    assert public[0].group == "occ_a"
    assert public[0].source_id == "wage_occ"
    assert all(item.value != Decimal(99) for item in result.anchors)
    assert any(
        item.origin == "private_missing_detail" and item.value == Decimal("14.5")
        for item in result.anchors
    )
    assert result.gender_draw == "not_drawn"
    status = result.public_status()
    assert "synth_a" not in status
    assert "synth_b" not in status
    assert "14.5" not in status
    assert "99" not in status
    _assert_unsupported(result)


def test_unresolved_pay_is_withheld(tmp_path: Path) -> None:
    further = _further(tmp_path)
    offer = _offer(
        "wage_occ",
        "monthly_average_wage",
        _wage_rows(),
        population="invented_paid",
        cache=tmp_path / "pub",
    )
    result = _select(
        further,
        (offer,),
        _request("monthly_average_wage", "invented_paid"),
    )
    assert not any(
        item.source_id in {"wage_occ", "wage_act"} for item in result.anchors
    )
    assert not any(item.value == Decimal("17.5") for item in result.anchors)
    assert not any(item.value == Decimal(99) for item in result.anchors)
    assert any(
        gap.table == "wage_occ" and gap.reason == "unresolved_pay"
        for gap in result.gaps
    )
    status = result.public_status()
    assert "17.5" not in status
    assert "99" not in status
    assert result.gender_draw == "not_drawn"
    assert "synth_a" not in status


def test_public_size_leads_and_keeps_the_source_class(tmp_path: Path) -> None:
    further = _further(tmp_path)
    row = {
        "year": "2018",
        "activity_code": "act_inv",
        "main_economic_activity": "act_inv",
        "lnsht_lqtsdy_lry_ysy": "act_inv",
        "size_of_establishment": "s01_09",
        "hjm_lmnsh": "s01_09",
        "number_of_employees": 3,
        "number_of_establishments": 4,
    }
    offer = _offer(
        "sec_hr_size",
        "establishments",
        (row,),
        population="invented_sites",
        release=("pub_sector_accounts",),
        cache=tmp_path / "pub",
    )
    result = _select(
        further,
        (offer,),
        _request("establishments", "invented_sites"),
        size_relation=SizeRelation(True, {"s01_09": "invented_band"}),
    )
    chosen = [item for item in result.anchors if item.source_id == "sec_hr_size"]
    assert len(chosen) == 1
    assert chosen[0].value == Decimal(4)
    assert chosen[0].class_label == "s01_09"
    assert chosen[0].period == "2018"
    assert chosen[0].origin == "public"
    assert all(item.value != Decimal(99) for item in result.anchors)


def test_incompatible_size_class_is_not_rebanded(tmp_path: Path) -> None:
    further = _further(tmp_path)
    row = {
        "year": "2018",
        "activity_code": "act_inv",
        "main_economic_activity": "act_inv",
        "lnsht_lqtsdy_lry_ysy": "act_inv",
        "size_of_establishment": "wide_sentinel",
        "hjm_lmnsh": "wide_sentinel",
        "number_of_employees": 3,
        "number_of_establishments": 6,
    }
    offer = _offer(
        "sec_hr_size",
        "establishments",
        (row,),
        population="invented_sites",
        cache=tmp_path / "pub",
    )
    result = _select(further, (offer,), _request("establishments", "invented_sites"))
    assert not any(item.source_id == "sec_hr_size" for item in result.anchors)
    assert not any(
        item.class_label in {"s01_09", "s10_49", "s50_plus", "no_payroll"}
        for item in result.anchors
    )
    assert any(gap.reason == "incompatible_class" for gap in result.gaps)
    assert "wide_sentinel" not in result.public_status()


def test_census_anchor_keeps_source_period(tmp_path: Path) -> None:
    further = _further(tmp_path)
    offer = _offer(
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
        cache=tmp_path / "pub",
    )
    result = _select(further, (offer,), _request("establishments", "invented_sites"))
    chosen = [item for item in result.anchors if item.source_id == "est_census"]
    assert len(chosen) == 1
    assert chosen[0].value == Decimal(4)
    assert chosen[0].period == "2018"
    assert chosen[0].origin == "public"
    assert all(
        item.consumer != "census" or item.value != Decimal(3) for item in result.anchors
    )


def test_named_tables_without_readers_stay_gaps(tmp_path: Path) -> None:
    further = _further(tmp_path)
    offer = PublicOffer(
        source_id="comp_nat_act",
        population="invented_workers",
        period="2018",
        measure="nationality_share",
        rows=({"share": "sentinel_public_share", "value": 999},),
        entry=None,
        chain=_chain(
            "comp_nat_act", "2018", hashlib.sha256(b"invented-unsupported").hexdigest()
        ),
    )
    result = _select(
        further,
        (offer,),
        _request("nationality_share", "invented_workers"),
    )
    _assert_unsupported(result)
    assert any(
        gap.table == "comp_nat_act" and gap.reason == "missing_metadata"
        for gap in result.gaps
    )
    assert all(item.value != Decimal(999) for item in result.anchors)
    assert "sentinel_public_share" not in result.public_status()


@pytest.mark.parametrize(
    "population,period,measure,reason",
    [
        ("invented_other", "2018", "monthly_average_wage", "mismatched_population"),
        ("invented_paid", "2017", "monthly_average_wage", "mismatched_period"),
        ("invented_paid", "2018", "employees", "mismatched_measure"),
    ],
)
def test_incompatible_public_offer_is_not_selected(
    tmp_path: Path, population: str, period: str, measure: str, reason: str
) -> None:
    further = _further(tmp_path)
    offer = _offer(
        "wage_occ",
        measure,
        _wage_rows(),
        population=population,
        period=period,
    )
    result = _select(
        further,
        (offer,),
        _request("monthly_average_wage", "invented_paid"),
        resolution=_approved(tmp_path),
    )
    assert not any(item.source_id == "wage_occ" for item in result.anchors)
    assert any(gap.reason == reason for gap in result.gaps)
    assert "17.5" not in result.public_status()


def test_annual_compensation_is_not_a_monthly_anchor(tmp_path: Path) -> None:
    further = _further(tmp_path)
    offer = _offer(
        "wage_occ",
        "annual_compensation",
        _wage_rows(),
        population="invented_paid",
    )
    result = _select(
        further,
        (offer,),
        _request("monthly_average_wage", "invented_paid"),
        resolution=_approved(tmp_path),
    )
    assert any(gap.reason == "annual_as_monthly" for gap in result.gaps)
    assert not any(item.value == Decimal(120) for item in result.anchors)
    assert not any(item.value == Decimal(10) for item in result.anchors)
    assert not any(item.source_id == "wage_occ" for item in result.anchors)


def test_incomplete_lineage_is_refused(tmp_path: Path) -> None:
    further = _further(tmp_path)
    offer = _offer(
        "wage_occ",
        "monthly_average_wage",
        _wage_rows(),
        population="invented_paid",
        sha256="",
    )
    result = _select(
        further,
        (offer,),
        _request("monthly_average_wage", "invented_paid"),
        resolution=_approved(tmp_path),
    )
    assert any(gap.reason == "incomplete_lineage" for gap in result.gaps)
    assert not any(item.source_id == "wage_occ" for item in result.anchors)


def test_private_mix_fills_only_mapped_groups(tmp_path: Path) -> None:
    further = _further(tmp_path, period="2018", population="invented_workers")
    mapping = CategoryMap(
        source_to_group={"sentinel_alpha": "g1", "sentinel_beta": "g1"},
        activity_to_activity={"A": "A"},
        period="2018",
        confirmed=True,
    )
    planted = PublicOffer(
        source_id="comp_nat_act",
        population="invented_workers",
        period="2018",
        measure="nationality_share",
        rows=({"value": 999},),
        entry=None,
        chain=_chain(
            "comp_nat_act", "2018", hashlib.sha256(b"invented-unsupported").hexdigest()
        ),
    )
    filled = _select(
        further,
        (),
        _request("nationality_share", "invented_workers"),
        mapping,
    )
    chosen = [
        item for item in filled.anchors if item.consumer == "employment.stock._groups"
    ]
    assert len(chosen) == 1
    assert chosen[0].group == "g1"
    assert chosen[0].value == Decimal(8)
    assert chosen[0].activity == "A"
    assert chosen[0].period == "2018"
    assert chosen[0].origin == "private_missing_detail"
    assert "g2" not in {item.group for item in chosen}
    result = _select(
        further,
        (planted,),
        _request("nationality_share", "invented_workers"),
        mapping,
    )
    withheld = [
        item for item in result.anchors if item.consumer == "employment.stock._groups"
    ]
    assert withheld == []
    assert any(gap.reason == "unmapped_qatari" for gap in result.gaps)
    assert "sentinel_alpha" not in result.public_status()
    assert all(item.value != Decimal(999) for item in result.anchors)
    _assert_unsupported(result)


def test_unmapped_category_emits_no_draw_anchor(tmp_path: Path) -> None:
    further = _further(tmp_path, period="2018", population="invented_workers")
    mapping = CategoryMap(
        source_to_group={"sentinel_alpha": "g1"},
        activity_to_activity={"A": "A"},
        period="2018",
        confirmed=True,
    )
    result = _select(
        further,
        (),
        _request("nationality_share", "invented_workers"),
        mapping,
    )
    assert not any(
        item.consumer == "employment.stock._groups" for item in result.anchors
    )
    assert not any(item.group in {"g1", "g_a", "g_b"} for item in result.anchors)
    assert any(gap.reason == "unmapped_category" for gap in result.gaps)


def test_unconfirmed_mapping_emits_no_draw_anchor(tmp_path: Path) -> None:
    further = _further(tmp_path)
    result = _select(
        further, (), _request("nationality_share", "invented_workers"), None
    )
    assert result.anchors == ()
    assert any(gap.reason == "unmapped_category" for gap in result.gaps)


def test_private_mean_never_fills_when_no_public_pay_was_looked_at(
    tmp_path: Path,
) -> None:
    further = _further(tmp_path, period="2018", population="invented_paid")
    result = _select(
        further,
        (),
        _request("monthly_average_wage", "invented_paid"),
        resolution=_approved(tmp_path),
        pay_map=PayMap(True, {}, frozenset({"A"})),
    )
    means = [item for item in result.anchors if item.measure == "mean"]
    assert means == []
    assert ("salary_spread", "unsupported_coverage") in {
        (gap.table, gap.reason) for gap in result.gaps
    }


def test_unsupported_offer_is_not_compared_as_a_wage(tmp_path: Path) -> None:
    further = _further(tmp_path)
    offer = PublicOffer(
        source_id="comp_nat_act",
        population="invented_paid",
        period="2018",
        measure="monthly_average_wage",
        rows=({"value": 999, "note": "sentinel_public_share"},),
        entry=None,
        chain=_chain(
            "comp_nat_act", "2018", hashlib.sha256(b"invented-unsupported").hexdigest()
        ),
    )
    result = _select(
        further,
        (offer,),
        _request("monthly_average_wage", "invented_paid"),
        resolution=_approved(tmp_path),
    )
    assert any(
        gap.table == "comp_nat_act" and gap.reason == "mismatched_measure"
        for gap in result.gaps
    )
    assert all(item.value != Decimal(999) for item in result.anchors)
    assert "sentinel_public_share" not in result.public_status()


def test_size_source_is_outside_the_pay_gate() -> None:
    from eii_custodian.worldgen.calibration.selection import _pay_withheld

    assert _pay_withheld("sec_hr_size", None) is False


def test_selection_refuses_without_a_grant(tmp_path: Path) -> None:
    further = _further(tmp_path)
    offer = _offer(
        "wage_occ",
        "monthly_average_wage",
        _wage_rows(),
        population="invented_paid",
    )
    with pytest.raises(CalibrationError, match="sandbox_refused") as caught:
        _select(
            further,
            (offer,),
            _request("monthly_average_wage", "invented_paid"),
            grant=None,
        )
    assert "synth_a" not in str(caught.value)
    assert "17.5" not in str(caught.value)


_PAY_MEANS = (
    ("A", "1", "s01_09", "mean", "p50", "99"),
    ("B", "1", "s01_09", "mean", "p50", "88"),
    ("C", "1", "s01_09", "mean", "p50", "77"),
    ("A", "1", "s01_09", "basic", "p50", "14.5"),
)
_PAY_MAP = PayMap(True, {"occ_a": "A", "act_b": "B"}, frozenset({"A", "B", "C"}))
_PRIVATE = "private_missing_detail"


def _activity_wage_rows() -> tuple[dict[str, object], ...]:
    def row(gender: str, workers: int, wage: str) -> dict[str, object]:
        return {
            "year": "2018",
            "gender": gender,
            "lnw": gender,
            "economic_activity": "act_b",
            "lnsht_lqtsdy": "act_b",
            "paid_employment_workers": workers,
            "monthly_average_wage_qr": Decimal(wage),
        }

    return (row("synth_a", 1, "30"), row("synth_b", 3, "50"))


def _means(result) -> list[tuple[str, str, str, Decimal]]:
    """Every mean among the anchors: its origin, source, activity and value."""
    return sorted(
        (item.origin, item.source_id, item.activity, item.value)
        for item in result.anchors
        if item.measure in {"monthly_average_wage", "mean"}
    )


@pytest.mark.parametrize(
    "order", [("wage_occ", "wage_act"), ("wage_act", "wage_occ")], ids="-".join
)
def test_public_mean_leads_in_both_orders_of_the_offers(
    tmp_path: Path, order: tuple[str, str]
) -> None:
    """Decision 0040 item 5: where both cover an activity, the public mean leads."""
    further = _further(
        tmp_path, pay_rows=_PAY_MEANS, period="2018", population="invented_paid"
    )
    rows = {"wage_occ": _wage_rows(), "wage_act": _activity_wage_rows()}
    offers = tuple(
        _offer(
            name,
            "monthly_average_wage",
            rows[name],
            population="invented_paid",
            cache=tmp_path / "pub",
        )
        for name in order
    )
    result = _select(
        further,
        offers,
        _request("monthly_average_wage", "invented_paid"),
        resolution=_approved(tmp_path),
        pay_map=_PAY_MAP,
    )
    assert _means(result) == [
        (_PRIVATE, "salary_spread", "C", Decimal(77)),
        ("public", "wage_act", "act_b", Decimal(45)),
        ("public", "wage_occ", "occ_a", Decimal("17.5")),
    ]
    origins = [item.origin for item in result.anchors]
    assert origins == ["public", "public", _PRIVATE, _PRIVATE]
    assert [item.source_id for item in result.anchors[:2]] == list(order)
    assert any(
        item.measure == "basic" and item.value == Decimal("14.5")
        for item in result.anchors
    )
    status = result.public_status()
    for cell in ("99", "88", "77", "14.5"):
        assert cell not in status


def test_private_mean_stays_out_where_no_public_mean_is_offered(
    tmp_path: Path,
) -> None:
    """The control of the case above: the same table, and no public offer."""
    further = _further(
        tmp_path, pay_rows=_PAY_MEANS, period="2018", population="invented_paid"
    )
    result = _select(
        further,
        (),
        _request("monthly_average_wage", "invented_paid"),
        resolution=_approved(tmp_path),
        pay_map=_PAY_MAP,
    )
    assert _means(result) == []


def _pay_selection(tmp_path: Path, order: tuple[str, ...], **changes):
    """The invented pay table beside the public means that are named."""
    options: dict = {
        "resolution": _approved(tmp_path),
        "pay_map": _PAY_MAP,
        "measure": "monthly_average_wage",
    }
    options |= changes
    rows = {"wage_occ": _wage_rows(), "wage_act": _activity_wage_rows()}
    return _select(
        _further(
            tmp_path, pay_rows=_PAY_MEANS, period="2018", population="invented_paid"
        ),
        tuple(
            _offer(
                name,
                "monthly_average_wage",
                rows[name],
                population="invented_paid",
                cache=tmp_path / "pub",
            )
            for name in order
        ),
        _request(options.pop("measure"), "invented_paid"),
        **options,
    )


@pytest.mark.parametrize(
    "order", [("wage_occ", "wage_act"), ("wage_act", "wage_occ")], ids="-".join
)
def test_a_private_mean_stays_beside_the_public_one_as_an_unjudged_check(
    tmp_path: Path, order: tuple[str, str]
) -> None:
    """Decision 0040: the private mean is kept for a later comparison, never leads."""
    result = _pay_selection(tmp_path, order)
    kept = {
        (item.public.source_id, item.public.activity, item.public.value): (
            item.private.origin,
            item.private.activity,
            item.private.group,
            item.private.class_label,
            item.private.measure,
            item.private.value,
        )
        for item in result.checks
    }
    assert kept == {
        ("wage_occ", "occ_a", Decimal("17.5")): (
            *(_PRIVATE, "A", "1", "s01_09", "mean"),
            Decimal(99),
        ),
        ("wage_act", "act_b", Decimal(45)): (
            *(_PRIVATE, "B", "1", "s01_09", "mean"),
            Decimal(88),
        ),
    }
    assert len(result.checks) == 2
    for item in result.checks:
        assert item.public in result.anchors
        assert item.private not in result.anchors
        assert item.private.chain is not None
        assert item.private.chain.complete()
        assert (item.private.period, item.private.population) == (
            item.public.period,
            item.public.population,
        )


def test_the_kept_pair_is_a_gap_and_is_never_judged(tmp_path: Path) -> None:
    """The public mean is of a whole activity, the private one of one cell in it.

    Decision 0040 item 5: a mismatch is a gap, not permission to override a
    tolerance. Each difference refuses on its own, so bending one guard is no way in.
    """
    result = _pay_selection(tmp_path, ("wage_occ", "wage_act"))
    assert len(result.checks) == 2
    for item in result.checks:
        public, private = item.public, item.private
        assert public.class_label == "" and private.class_label == "s01_09"
        assert matched_outcome(public, private, "MEANS") == "INCOMPATIBLE_CLASS"
        # The amounts are made equal: a pair that were judged would pass.
        alike = replace(
            private,
            value=public.value,
            class_label=public.class_label,
            group=public.group,
            activity=public.activity,
            measure=public.measure,
        )
        assert matched_outcome(public, alike, "MEANS") == PASS
        for field, reason in (
            ("class_label", "INCOMPATIBLE_CLASS"),
            ("group", "UNCONFIRMED_MAPPING"),
            ("activity", "UNCONFIRMED_MAPPING"),
            ("measure", "MISSING_DECLARATIONS"),
        ):
            pair = replace(alike, **{field: getattr(private, field)})
            assert matched_outcome(public, pair, "MEANS") == reason


@pytest.mark.parametrize(
    "order", [("wage_occ", "wage_act"), ("wage_act", "wage_occ")], ids="-".join
)
def test_two_public_means_on_one_private_activity_keep_a_pair_each(
    tmp_path: Path, order: tuple[str, str]
) -> None:
    both = PayMap(True, {"occ_a": "A", "act_b": "A"}, frozenset({"A", "B", "C"}))
    result = _pay_selection(tmp_path, order, pay_map=both)
    assert [
        (item.public.source_id, item.private.activity, item.private.value)
        for item in result.checks
    ] == [(name, "A", Decimal(99)) for name in order]
    assert _means(result) == [
        (_PRIVATE, "salary_spread", "B", Decimal(88)),
        (_PRIVATE, "salary_spread", "C", Decimal(77)),
        ("public", "wage_act", "act_b", Decimal(45)),
        ("public", "wage_occ", "occ_a", Decimal("17.5")),
    ]


def test_a_mean_that_both_tables_leave_out_is_an_anchor_and_no_check(
    tmp_path: Path,
) -> None:
    result = _pay_selection(tmp_path, ("wage_occ", "wage_act"))
    assert [item.private.activity for item in result.checks] == ["A", "B"]
    assert [item[2] for item in _means(result) if item[0] == _PRIVATE] == ["C"]


_FAILING = {
    "another_population": {"population": "invented_other"},
    "another_period": {"period": "2017"},
    "another_measure": {"measure": "annual_compensation"},
    "invalid_rows": {"rows": "doubled"},
    "no_lineage": {"cache": None},
    "not_offered": None,
}


def _one_fails(tmp_path: Path, failing: str, how: str, **changes):
    """Both published pay tables, the named one with one fault or not offered."""
    rows = {"wage_occ": _wage_rows(), "wage_act": _activity_wage_rows()}
    offers = []
    for name in ("wage_occ", "wage_act"):
        fault = dict(_FAILING[how] or {}) if name == failing else {}
        if name == failing and _FAILING[how] is None:
            continue
        given = rows[name]
        if fault.pop("rows", None):
            given = (*given, given[0])
        options = {"population": "invented_paid", "cache": tmp_path / "pub"} | fault
        measure = options.pop("measure", "monthly_average_wage")
        offers.append(_offer(name, measure, given, **options))
    options = {"resolution": _approved(tmp_path), "pay_map": _PAY_MAP} | changes
    return _select(
        _further(
            tmp_path, pay_rows=_PAY_MEANS, period="2018", population="invented_paid"
        ),
        tuple(offers),
        _request("monthly_average_wage", "invented_paid"),
        **options,
    )


@pytest.mark.parametrize("how", sorted(_FAILING))
@pytest.mark.parametrize(
    ("failing", "read", "led"),
    [("wage_act", "wage_occ", "A"), ("wage_occ", "wage_act", "B")],
)
def test_a_table_that_fails_is_no_proof_that_a_mean_is_unpublished(
    tmp_path: Path, failing: str, read: str, led: str, how: str
) -> None:
    """Decision 0051 item 1: what could not be compared stays a gap."""
    result = _one_fails(tmp_path, failing, how)
    assert [item[:2] for item in _means(result)] == [("public", read)]
    assert [item.private.activity for item in result.checks] == [led]
    assert ("salary_spread", "unsupported_coverage") in {
        (gap.table, gap.reason) for gap in result.gaps
    }
    # The percentiles have no published counterpart and stay as they were.
    assert [i.value for i in result.anchors if i.measure == "basic"] == [
        Decimal("14.5")
    ]


@pytest.mark.parametrize(
    ("mapped", "kept"),
    [
        # act_b has no confirmed partner, so it could be any of the others.
        ({"occ_a": "A"}, ["A"]),
        ({"act_b": "B"}, ["B"]),
    ],
)
def test_an_unmapped_published_activity_is_no_proof_either(
    tmp_path: Path, mapped: dict[str, str], kept: list[str]
) -> None:
    pay_map = PayMap(True, mapped, frozenset({"A", "B", "C"}))
    result = _pay_selection(tmp_path, ("wage_occ", "wage_act"), pay_map=pay_map)
    assert {item[0] for item in _means(result)} == {"public"}
    assert [item.private.activity for item in result.checks] == kept


@pytest.mark.parametrize("partner", ["C", None])
def test_a_published_activity_without_a_mean_is_withheld_and_not_unpublished(
    tmp_path: Path, partner: str | None
) -> None:
    empty = {**_activity_wage_rows()[0], "paid_employment_workers": 0}
    empty |= {"economic_activity": "act_c", "lnsht_lqtsdy": "act_c"}
    offers = tuple(
        _offer(
            name,
            "monthly_average_wage",
            rows,
            population="invented_paid",
            cache=tmp_path / "pub",
        )
        for name, rows in (
            ("wage_occ", _wage_rows()),
            ("wage_act", (*_activity_wage_rows(), empty)),
        )
    )
    known = {**_PAY_MAP.public_activity_to_private}
    known |= {"act_c": partner} if partner else {}
    result = _select(
        _further(
            tmp_path, pay_rows=_PAY_MEANS, period="2018", population="invented_paid"
        ),
        offers,
        _request("monthly_average_wage", "invented_paid"),
        resolution=_approved(tmp_path),
        pay_map=PayMap(True, known, frozenset({"A", "B", "C"})),
    )
    assert [item[:3] for item in _means(result)] == [
        ("public", "wage_act", "act_b"),
        ("public", "wage_occ", "occ_a"),
    ]


def test_one_table_offered_twice_with_one_fault_is_not_read_whole(
    tmp_path: Path,
) -> None:
    offers = [
        _offer(
            name,
            "monthly_average_wage",
            rows,
            population=population,
            cache=tmp_path / "pub",
        )
        for name, rows, population in (
            ("wage_occ", _wage_rows(), "invented_paid"),
            ("wage_act", _activity_wage_rows(), "invented_paid"),
            ("wage_act", _activity_wage_rows(), "invented_other"),
        )
    ]
    for order in (offers, offers[::-1]):
        result = _select(
            _further(
                tmp_path,
                pay_rows=_PAY_MEANS,
                period="2018",
                population="invented_paid",
            ),
            tuple(order),
            _request("monthly_average_wage", "invented_paid"),
            resolution=_approved(tmp_path),
            pay_map=_PAY_MAP,
        )
        assert {item[0] for item in _means(result)} == {"public"}


@pytest.mark.parametrize(
    "changes",
    [{"resolution": None}, {"pay_map": None}],
    ids=["pay_withheld", "no_confirmed_map"],
)
def test_no_check_is_handed_on_where_pay_or_its_map_is_not_free(
    tmp_path: Path, changes: dict
) -> None:
    result = _pay_selection(tmp_path, ("wage_occ", "wage_act"), **changes)
    assert result.checks == ()
    assert not any(item.measure == "mean" for item in result.anchors)


def test_a_private_check_shows_in_no_text(tmp_path: Path) -> None:
    result = _pay_selection(tmp_path, ("wage_occ", "wage_act"))
    texts = [result.public_status(), repr(result), str(result)]
    texts += [form(item) for item in result.checks for form in (repr, str)]
    assert len(texts) == 7
    for text in texts:
        for cell in ("99", "88", "77", "s01_09", "salary_spread"):
            assert cell not in text


def test_the_comparison_of_a_kept_pair_is_a_named_gap_and_no_pass(
    tmp_path: Path,
) -> None:
    """The judging is S4-T12's. A cell of one size is no mean of an activity."""
    result = _pay_selection(tmp_path, ("wage_occ", "wage_act"))
    found = {
        matched_outcome(item.public, item.private, "MEANS") for item in result.checks
    }
    assert found == {"INCOMPATIBLE_CLASS"}


def test_the_size_classes_have_no_private_check_and_say_so(tmp_path: Path) -> None:
    size = _select(
        _further(tmp_path), (), _request("establishments", "invented_establishments")
    )
    assert size.checks == ()
    named = [(gap.table, gap.reason) for gap in size.gaps]
    assert named.count(("private_size_classes", "unsupported_coverage")) == 1
    pay = _pay_selection(tmp_path, ())
    assert "private_size_classes" not in {gap.table for gap in pay.gaps}


@pytest.mark.parametrize(
    ("gender_rows", "state"),
    [(None, "not_drawn"), ((("1", "A", "sentinel_gamma", "47"),), "drawn")],
    ids=["no_gender_table", "gender_table"],
)
def test_public_split_by_sex_never_reaches_the_gender_state(
    tmp_path: Path, gender_rows: tuple[tuple[str, ...], ...] | None, state: str
) -> None:
    """Decision 0040 item 6: a public sex split never anchors the gender draw."""
    further = _further(
        tmp_path,
        period="2018",
        population="invented_paid",
        gender_rows=gender_rows,
    )
    before = further.gender
    held = (before.status, before.table, before.chain)
    assert before.status == state

    def select(offers: tuple[PublicOffer, ...]):
        return _select(
            further,
            offers,
            _request("monthly_average_wage", "invented_paid"),
            resolution=_approved(tmp_path),
            pay_map=PayMap(True, {"occ_a": "A"}, frozenset({"A"})),
        )

    offer = _offer(
        "wage_occ",
        "monthly_average_wage",
        _wage_rows(),
        population="invented_paid",
        cache=tmp_path / "pub",
    )
    sexes = {str(row["gender"]) for row in offer.rows}
    assert sexes == {"synth_a", "synth_b"}
    without = select(())
    with_offer = select((offer,))
    assert [item.value for item in with_offer.anchors if item.origin == "public"] == [
        Decimal("17.5")
    ]
    assert without.gender_draw == state
    assert with_offer.gender_draw == state
    assert further.gender is before
    after = further.gender
    assert (after.status, after.table, after.chain) == held
    assert (after.table is None) == (gender_rows is None)
    for item in with_offer.anchors:
        shown = {item.activity, item.group, item.class_label, item.percentile}
        assert not shown & sexes


@pytest.mark.parametrize("bad_period", ["2018", "2017"])
@pytest.mark.parametrize("bad_index", [0, 1, 2], ids=["first", "middle", "last"])
@pytest.mark.parametrize("value", [-1, -0.5])
def test_negative_census_count_withholds_source_anchor(
    tmp_path: Path, bad_period: str, bad_index: int, value: int | float
) -> None:
    row = {
        "period": "2018",
        "indicator": "establishments",
        "value": 4,
        "unit": "establishments",
    }
    records = [
        dict(row, period="2016" if bad_period == "2018" else "2018"),
        dict(row, period="2019"),
    ]
    records.insert(bad_index, dict(row, period=bad_period, value=value))
    offer = _offer(
        "est_census",
        "establishments",
        tuple(records),
        population="invented_sites",
        release=("pub_census_national",),
        cache=tmp_path / "pub",
    )
    result = _select(
        _further(tmp_path), (offer,), _request("establishments", "invented_sites")
    )
    assert [
        (gap.table, gap.reason) for gap in result.gaps if gap.table == "est_census"
    ] == [("est_census", "unreadable_public")]
    assert not any(item.source_id == "est_census" for item in result.anchors)


def test_zero_census_count_keeps_source_anchor(tmp_path: Path) -> None:
    offer = _offer(
        "est_census",
        "establishments",
        (
            {
                "period": "2018",
                "indicator": "establishments",
                "value": 0,
                "unit": "establishments",
            },
        ),
        population="invented_sites",
        release=("pub_census_national",),
        cache=tmp_path / "pub",
    )
    result = _select(
        _further(tmp_path), (offer,), _request("establishments", "invented_sites")
    )
    chosen = [item for item in result.anchors if item.source_id == "est_census"]
    assert len(chosen) == 1
    assert chosen[0].value == Decimal(0)
    assert chosen[0].period == "2018"
    assert chosen[0].origin == "public"
    assert chosen[0].chain == offer.chain
    assert not any(gap.table == "est_census" for gap in result.gaps)


def _size_rows() -> tuple[dict[str, object], ...]:
    """Distinct invented activities with the source's existing size-row shape."""
    return tuple(
        {
            "year": "2018",
            "activity_code": activity,
            "main_economic_activity": activity,
            "lnsht_lqtsdy_lry_ysy": activity,
            "size_of_establishment": "s01_09",
            "hjm_lmnsh": "s01_09",
            "number_of_employees": 3,
            "number_of_establishments": 4,
        }
        for activity in ("act_first", "act_middle", "act_last")
    )


@pytest.mark.parametrize("bad_index", (0, 1, 2))
@pytest.mark.parametrize("bad_count", (-1, None, True, "bad"))
def test_bad_size_count_withholds_the_whole_source(
    tmp_path: Path, bad_index: int, bad_count: object
) -> None:
    rows = list(_size_rows())
    rows[bad_index] = dict(rows[bad_index], number_of_establishments=bad_count)
    offer = _offer(
        "sec_hr_size",
        "establishments",
        tuple(rows),
        population="invented_sites",
        release=("pub_sector_accounts",),
        cache=tmp_path / "pub",
    )
    result = _select(
        _further(tmp_path),
        (offer,),
        _request("establishments", "invented_sites"),
        size_relation=SizeRelation(True, {"s01_09": "s01_09"}),
    )
    assert result.anchors == ()
    assert [(gap.table, gap.reason) for gap in result.gaps] == [
        *((name, "unsupported_coverage") for name in UNSUPPORTED),
        ("sec_hr_size", "unreadable_public"),
        ("private_size_classes", "unsupported_coverage"),
    ]


@pytest.mark.parametrize("bad_source", ("wage_occ", "wage_act"))
@pytest.mark.parametrize("bad_index", (0, 1, 2))
@pytest.mark.parametrize("workers", (0, 2))
def test_negative_wage_withholds_source_and_private_mean(
    tmp_path: Path, bad_source: str, bad_index: int, workers: int
) -> None:
    given = {"wage_occ": _wage_rows(), "wage_act": _activity_wage_rows()}
    rows = [
        *given[bad_source],
        dict(given[bad_source][0], gender="synth_c", lnw="synth_c"),
    ]
    rows[bad_index] = dict(
        rows[bad_index], paid_employment_workers=workers, monthly_average_wage_qr=-1
    )
    given[bad_source] = tuple(rows)
    offers = tuple(
        _offer(
            source,
            "monthly_average_wage",
            given[source],
            population="invented_paid",
            cache=tmp_path / "pub",
        )
        for source in ("wage_occ", "wage_act")
    )
    caught = None
    result = None
    try:
        result = _select(
            _further(
                tmp_path, pay_rows=_PAY_MEANS, period="2018", population="invented_paid"
            ),
            offers,
            _request("monthly_average_wage", "invented_paid"),
            resolution=_approved(tmp_path),
            pay_map=_PAY_MAP,
        )
    except ValueError as exc:
        caught = exc
    assert caught is None, (
        "bad public wage must become unreadable_public, not an exception"
    )
    assert result is not None
    assert not any(item.source_id == bad_source for item in result.anchors)
    healthy = "wage_act" if bad_source == "wage_occ" else "wage_occ"
    assert [(item[0], item[1]) for item in _means(result)] == [("public", healthy)]
    assert [
        (gap.table, gap.reason) for gap in result.gaps if gap.table == bad_source
    ] == [(bad_source, "unreadable_public")]
    assert ("salary_spread", "unsupported_coverage") in {
        (gap.table, gap.reason) for gap in result.gaps
    }


@pytest.mark.parametrize("zero", (0, Decimal("-0")))
def test_zero_size_count_is_kept_in_source_order(tmp_path: Path, zero: object) -> None:
    rows = tuple(dict(row, number_of_establishments=zero) for row in _size_rows())
    # The existing helper encodes positive Decimals only; supply the signed JSON zero.
    body = _canonical(rows).replace(b'"DECIMAL:-0"', b"-0.0")
    offer = _offer(
        "sec_hr_size",
        "establishments",
        rows,
        population="invented_sites",
        release=("pub_sector_accounts",),
        cache=tmp_path / "pub",
        body=body,
    )
    # Admit the Decimal form for this number while keeping every source field typed.
    from dataclasses import replace

    assert offer.entry is not None
    offer = replace(
        offer,
        entry=replace(
            offer.entry,
            columns=tuple(
                (name, "number" if name == "number_of_establishments" else kind)
                for name, kind in offer.entry.columns
            ),
        ),
    )
    result = _select(
        _further(tmp_path),
        (offer,),
        _request("establishments", "invented_sites"),
        size_relation=SizeRelation(True, {"s01_09": "s01_09"}),
    )
    assert [(item.activity, item.value) for item in result.anchors] == [
        ("act_first", Decimal(0)),
        ("act_middle", Decimal(0)),
        ("act_last", Decimal(0)),
    ]
    assert [(gap.table, gap.reason) for gap in result.gaps] == [
        *((name, "unsupported_coverage") for name in UNSUPPORTED),
        ("private_size_classes", "unsupported_coverage"),
    ]


@pytest.mark.parametrize("zero", (0, Decimal("-0")))
@pytest.mark.parametrize("workers", (0, 2))
def test_zero_wage_and_workers_keep_base_outcome(
    tmp_path: Path, zero: object, workers: int
) -> None:
    rows = tuple(
        dict(row, monthly_average_wage_qr=zero, paid_employment_workers=workers)
        for row in _wage_rows()
    )
    offer = _offer(
        "wage_occ",
        "monthly_average_wage",
        rows,
        population="invented_paid",
        cache=tmp_path / "pub",
        body=_canonical(rows).replace(b'"DECIMAL:-0"', b"-0.0"),
    )
    caught = None
    result = None
    try:
        result = _select(
            _further(tmp_path),
            (offer,),
            _request("monthly_average_wage", "invented_paid"),
            resolution=_approved(tmp_path),
        )
    except ValueError as exc:
        caught = exc
    assert caught is None, "zero must keep its base outcome without an exception"
    assert result is not None
    assert [item.value for item in result.anchors if item.source_id == "wage_occ"] == (
        [] if workers == 0 else [Decimal(0)]
    )
    assert [
        (gap.table, gap.reason) for gap in result.gaps if gap.table == "wage_occ"
    ] == ([("wage_occ", "zero_workers")] if workers == 0 else [])


@pytest.mark.parametrize("source", ("sec_hr_size", "wage_occ", "wage_act"))
def test_negative_number_in_another_year_is_not_read(
    tmp_path: Path, source: str
) -> None:
    size = source == "sec_hr_size"
    rows = (
        _size_rows()
        if size
        else (_wage_rows() if source == "wage_occ" else _activity_wage_rows())
    )
    field = "number_of_establishments" if size else "monthly_average_wage_qr"
    other_year = dict(rows[0], year="2017", **{field: -1})
    measure = "establishments" if size else "monthly_average_wage"
    population = "invented_sites" if size else "invented_paid"
    further = _further(tmp_path)
    options = (
        {"size_relation": SizeRelation(True, {"s01_09": "s01_09"})}
        if size
        else {"resolution": _approved(tmp_path)}
    )

    def select(given):
        return _select(
            further,
            (
                _offer(
                    source,
                    measure,
                    given,
                    population=population,
                    cache=tmp_path / "pub",
                    release=("pub_sector_accounts",) if size else (),
                ),
            ),
            _request(measure, population),
            **options,
        )

    before = select(rows)
    after = select((other_year, *rows))
    assert [(item.activity, item.value) for item in after.anchors] == [
        (item.activity, item.value) for item in before.anchors
    ]
    assert [(gap.table, gap.reason) for gap in after.gaps] == [
        (gap.table, gap.reason) for gap in before.gaps
    ]


@settings(
    max_examples=16,
    derandomize=True,
    database=None,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)
@given(bad_index=st.integers(0, 2), bad_count=st.integers(max_value=-1))
def test_generated_negative_size_counts_withhold_whole_source(
    tmp_path: Path, bad_index: int, bad_count: int
) -> None:
    test_bad_size_count_withholds_the_whole_source(tmp_path, bad_index, bad_count)
