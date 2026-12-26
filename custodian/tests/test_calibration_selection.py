"""S4-T11 public-first calibration selection on invented inputs."""

from __future__ import annotations

import csv
import hashlib
import json
import re
from decimal import Decimal
from pathlib import Path

import pytest

from eii_custodian.publicdata.fetch.registry import Entry
from eii_custodian.publicdata.fetch.snapshots import publish_snapshot
from eii_custodian.publicdata.series.parse import FIELD_MAP
from eii_custodian.publicdata.series.reconcile import Resolution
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
from eii_custodian.worldgen.calibration.table import CalibrationError, read_format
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
UNSUPPORTED = (
    "comp_nat_act",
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
    (folder / "declared_format.json").write_text(json.dumps(payload))
    _write(folder / "invented_mix.csv", tuple(name for name, _k in NAT), nat_rows)
    _write(folder / "invented_spread.csv", tuple(name for name, _k in PAY), pay_rows)
    return load_further(
        folder,
        read_format(folder / "declared_format.json"),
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
    result = _select(
        further,
        (planted,),
        _request("nationality_share", "invented_workers"),
        mapping,
    )
    chosen = [
        item for item in result.anchors if item.consumer == "employment.stock._groups"
    ]
    assert len(chosen) == 1
    assert chosen[0].group == "g1"
    assert chosen[0].value == Decimal(8)
    assert chosen[0].activity == "A"
    assert chosen[0].period == "2018"
    assert chosen[0].origin == "private_missing_detail"
    assert "g2" not in {item.group for item in chosen}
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


def test_private_mean_fills_when_public_pay_is_absent(tmp_path: Path) -> None:
    further = _further(tmp_path, period="2018", population="invented_paid")
    result = _select(
        further,
        (),
        _request("monthly_average_wage", "invented_paid"),
        resolution=_approved(tmp_path),
        pay_map=PayMap(True, {}, frozenset({"A"})),
    )
    means = [item for item in result.anchors if item.measure == "mean"]
    assert len(means) == 1
    assert means[0].value == Decimal(99)
    assert means[0].origin == "private_missing_detail"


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
        gap.table == "comp_nat_act" and gap.reason == "unsupported_coverage"
        for gap in result.gaps
    )
    assert not any(gap.reason == "mismatched_measure" for gap in result.gaps)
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
