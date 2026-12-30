"""S4-T11 review plants. Each one reaches a guard on an otherwise valid fixture."""

from __future__ import annotations

import csv
import hashlib
import json
import re
from decimal import Decimal
from pathlib import Path

import pytest
from custodian.tests.test_calibration_further import (
    GENDER_COLUMNS,
    GRANT,
    MOUNTS,
    PAY_COLUMNS,
    REFERENCE,
    ROLE,
    _decl,
    _load,
    _world,
    _write,
)
from custodian.tests.test_calibration_selection import (
    _approved,
    _further,
    _offer,
    _request,
    _select,
    _wage_rows,
)
from custodian.tests.worldgen.further_support import completed, handed_further

from eii_custodian.publicdata.fetch.snapshots import SnapshotError, read_snapshot
from eii_custodian.worldgen.calibration import lineage
from eii_custodian.worldgen.calibration.declared import read_declaration
from eii_custodian.worldgen.calibration.relations import SizeRelation
from eii_custodian.worldgen.calibration.selection import (
    CategoryMap,
    PayMap,
    PublicOffer,
    SourceChain,
)
from eii_custodian.worldgen.calibration.table import CalibrationError


def _tokens(text: str) -> set[str]:
    return set(re.split(r"[^A-Za-z0-9]+", text))


def test_private_status_labels_omit_every_private_cell(tmp_path: Path) -> None:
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
    assert any(
        item.percentile == "p50" and item.origin == "private_missing_detail"
        for item in result.anchors
    )
    status = result.public_status()
    sinks = [status]
    for gap in result.gaps:
        sinks.append(gap.table)
        sinks.append(gap.reason)
    blob_tokens: set[str] = set()
    for sink in sinks:
        blob_tokens.update(_tokens(sink))
    for cell in ("p50", "14.5", "99", "sentinel_alpha", "basic"):
        assert cell not in blob_tokens
        assert cell not in status


def test_s50_plus_is_a_spanning_gap(tmp_path: Path) -> None:
    further = _further(tmp_path)
    row = {
        "year": "2018",
        "activity_code": "act_inv",
        "main_economic_activity": "act_inv",
        "lnsht_lqtsdy_lry_ysy": "act_inv",
        "size_of_establishment": "s50_plus",
        "hjm_lmnsh": "s50_plus",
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
    result = _select(further, (offer,), _request("establishments", "invented_sites"))
    assert not any(item.source_id == "sec_hr_size" for item in result.anchors)
    assert not any(item.class_label == "s50_plus" for item in result.anchors)
    assert any(gap.reason == "spanning_class" for gap in result.gaps)
    assert "s50_plus" not in result.public_status()


def test_unconfirmed_size_class_is_not_selected(tmp_path: Path) -> None:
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
    result = _select(further, (offer,), _request("establishments", "invented_sites"))
    assert not any(item.source_id == "sec_hr_size" for item in result.anchors)
    assert any(gap.reason == "incompatible_class" for gap in result.gaps)


def test_confirmed_relation_omitting_the_class_does_not_select(tmp_path: Path) -> None:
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
    relation = SizeRelation(True, {"other_class": "invented_band"})
    result = _select(
        further,
        (offer,),
        _request("establishments", "invented_sites"),
        size_relation=relation,
    )
    assert not any(item.source_id == "sec_hr_size" for item in result.anchors)
    assert any(gap.reason == "incompatible_class" for gap in result.gaps)


def test_unconfirmed_size_relation_does_not_select(tmp_path: Path) -> None:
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
    relation = SizeRelation(False, {"s01_09": "invented_band"})
    result = _select(
        further,
        (offer,),
        _request("establishments", "invented_sites"),
        size_relation=relation,
    )
    assert not any(item.source_id == "sec_hr_size" for item in result.anchors)
    assert any(gap.reason == "incompatible_class" for gap in result.gaps)
    assert "invented_band" not in result.public_status()


def test_partial_public_coverage_is_no_proof_that_the_rest_is_unpublished(
    tmp_path: Path,
) -> None:
    further = _further(
        tmp_path,
        pay_rows=(
            ("A", "1", "s01_09", "mean", "p50", "99"),
            ("B", "1", "s01_09", "mean", "p50", "88"),
            ("A", "1", "s01_09", "basic", "p50", "14.5"),
        ),
        period="2018",
        population="invented_paid",
    )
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
        pay_map=PayMap(True, {"occ_a": "A"}, frozenset({"A", "B"})),
    )
    assert any(
        item.origin == "public" and item.value == Decimal("17.5")
        for item in result.anchors
    )
    assert not any(item.value == Decimal(99) for item in result.anchors)
    assert not any(item.value == Decimal(88) for item in result.anchors)
    assert ("salary_spread", "unsupported_coverage") in {
        (gap.table, gap.reason) for gap in result.gaps
    }


def test_mismatched_source_ids_are_not_selected(tmp_path: Path) -> None:
    further = _further(tmp_path)
    offer = _offer(
        "wage_occ",
        "monthly_average_wage",
        _wage_rows(),
        population="invented_paid",
    )
    offer = PublicOffer(
        source_id=offer.source_id,
        population=offer.population,
        period=offer.period,
        measure=offer.measure,
        rows=offer.rows,
        entry=offer.entry,
        chain=SourceChain(
            source_id="other_source",
            publisher=offer.chain.publisher,
            dataset=offer.chain.dataset,
            licence=offer.chain.licence,
            retrieved=offer.chain.retrieved,
            sha256=offer.chain.sha256,
            period=offer.chain.period,
            method=offer.chain.method,
            method_version=offer.chain.method_version,
        ),
    )
    result = _select(
        further,
        (offer,),
        _request("monthly_average_wage", "invented_paid"),
        resolution=_approved(tmp_path),
    )
    assert not any(item.source_id == "wage_occ" for item in result.anchors)
    assert any(gap.reason == "mismatched_source" for gap in result.gaps)


def test_altered_public_bytes_are_refused(tmp_path: Path) -> None:
    further = _further(tmp_path)
    offer = _offer(
        "wage_occ",
        "monthly_average_wage",
        _wage_rows(),
        population="invented_paid",
        cache=tmp_path / "pub",
        alter=True,
    )
    result = _select(
        further,
        (offer,),
        _request("monthly_average_wage", "invented_paid"),
        resolution=_approved(tmp_path),
    )
    assert not any(item.source_id == "wage_occ" for item in result.anchors)
    assert any(gap.reason == "altered_content" for gap in result.gaps)
    assert "synth_a" not in result.public_status()


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("selected body hash mismatch", "altered_content"),
        ("snapshot_hash_mismatch", "altered_content"),
        ("invented_snapshot_refusal", "unreadable_public"),
        ("snapshot_hash_mismatch_extra", "unreadable_public"),
        ("extra_snapshot_hash_mismatch", "unreadable_public"),
        ("selected body hash mismatch extra", "unreadable_public"),
        ("", "unreadable_public"),
    ],
)
def test_snapshot_error_translation_is_exact(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, text: str, reason: str
) -> None:
    """L-1130: only the two exact hash refusals mean altered content."""
    offer = _offer(
        "wage_occ",
        "monthly_average_wage",
        _wage_rows(),
        population="invented_paid",
        cache=tmp_path / "pub",
    )

    def refuse(*_args: object) -> None:
        raise SnapshotError(text)

    monkeypatch.setattr(lineage, "selected_source", refuse)
    assert lineage.verified_rows(offer) == (reason, None)


def test_incomplete_public_receipt_is_refused(tmp_path: Path) -> None:
    further = _further(tmp_path)
    offer = _offer(
        "wage_occ",
        "monthly_average_wage",
        _wage_rows(),
        population="invented_paid",
        cache=tmp_path / "pub",
        omit_receipt=("publisher",),
    )
    result = _select(
        further,
        (offer,),
        _request("monthly_average_wage", "invented_paid"),
        resolution=_approved(tmp_path),
    )
    assert not any(item.source_id == "wage_occ" for item in result.anchors)
    assert any(gap.reason == "incomplete_receipt" for gap in result.gaps)
    assert "synth_a" not in result.public_status()


def test_private_period_is_not_relabelled(tmp_path: Path) -> None:
    columns = (
        ("act", "activity"),
        ("basis", "measure"),
        ("pct", "percentile"),
        ("pay", "amount"),
        ("when", "period"),
    )
    payload = {
        "min_companies": 1,
        "min_employees": 1,
        "salary_rounding_unit": "1",
        "further_tables": [
            _decl(
                "nationality_mix",
                "invented_mix.csv",
                (("act", "activity"), ("grp", "category"), ("n", "whole")),
            ),
            _decl("salary_spread", "invented_spread.csv", columns),
        ],
    }
    (tmp_path / "declared_format.json").write_text(json.dumps(payload))
    _write(
        tmp_path / "invented_mix.csv",
        ("act", "grp", "n"),
        (("A", "sentinel_alpha", "3"),),
    )
    _write(
        tmp_path / "invented_spread.csv",
        tuple(name for name, _kind in columns),
        (("A", "basic", "p50", "14.5", "2017"),),
    )
    from eii_custodian.worldgen.calibration.further import load_further

    tables, declaration = handed_further(tmp_path, period="2017")
    further = load_further(
        tables,
        read_declaration(declaration),
        REFERENCE,
        GRANT,
        needed_mounts=MOUNTS,
        needed_role=ROLE,
    )
    result = _select(
        further,
        (),
        _request("monthly_average_wage", "invented_paid"),
        resolution=_approved(tmp_path),
    )
    assert not any(
        item.period == "2018" and item.origin != "public" for item in result.anchors
    )
    assert not any(item.value == Decimal("14.5") for item in result.anchors)
    assert any(gap.reason == "mismatched_period" for gap in result.gaps)


def test_distinct_occupations_and_sizes_stay_distinct(tmp_path: Path) -> None:
    columns = (
        ("act", "activity"),
        ("occ", "occupation_group"),
        ("sz", "size"),
        ("basis", "measure"),
        ("pct", "percentile"),
        ("pay", "amount"),
    )
    payload = {
        "min_companies": 1,
        "min_employees": 1,
        "salary_rounding_unit": "1",
        "further_tables": [
            {
                **_decl(
                    "nationality_mix",
                    "invented_mix.csv",
                    (("act", "activity"), ("grp", "category"), ("n", "whole")),
                ),
                "period": "2018",
                "population": "invented_paid",
            },
            {
                **_decl("salary_spread", "invented_spread.csv", columns),
                "period": "2018",
                "population": "invented_paid",
            },
        ],
    }
    (tmp_path / "declared_format.json").write_text(json.dumps(payload))
    _write(
        tmp_path / "invented_mix.csv",
        ("act", "grp", "n"),
        (("A", "sentinel_alpha", "3"),),
    )
    _write(
        tmp_path / "invented_spread.csv",
        tuple(name for name, _kind in columns),
        (
            ("A", "1", "s01_09", "basic", "p50", "14.5"),
            ("A", "2", "s10_49", "basic", "p10", "15.5"),
        ),
    )
    from eii_custodian.worldgen.calibration.further import load_further

    tables, declaration = handed_further(tmp_path)
    further = load_further(
        tables,
        read_declaration(declaration),
        REFERENCE,
        GRANT,
        needed_mounts=MOUNTS,
        needed_role=ROLE,
    )
    result = _select(
        further,
        (),
        _request("monthly_average_wage", "invented_paid"),
        resolution=_approved(tmp_path),
        pay_map=PayMap(True, {}, frozenset({"A"})),
    )
    keys = {
        (item.group, item.class_label, item.percentile)
        for item in result.anchors
        if item.origin == "private_missing_detail"
    }
    assert ("1", "s01_09", "p50") in keys
    assert ("2", "s10_49", "p10") in keys
    assert len(keys) == 2


def test_mismatched_private_population_is_not_relabelled(tmp_path: Path) -> None:
    payload = {
        "min_companies": 1,
        "min_employees": 1,
        "salary_rounding_unit": "1",
        "further_tables": [
            {
                **_decl(
                    "nationality_mix",
                    "invented_mix.csv",
                    (("act", "activity"), ("grp", "category"), ("n", "whole")),
                ),
                "period": "2018",
                "population": "invented_other",
            },
            {
                **_decl("salary_spread", "invented_spread.csv", PAY_COLUMNS),
                "period": "2018",
                "population": "invented_other",
            },
        ],
    }
    (tmp_path / "declared_format.json").write_text(json.dumps(payload))
    _write(
        tmp_path / "invented_mix.csv",
        ("act", "grp", "n"),
        (("A", "sentinel_alpha", "3"),),
    )
    _write(
        tmp_path / "invented_spread.csv",
        tuple(name for name, _kind in PAY_COLUMNS),
        (("A", "basic", "p50", "14.5"),),
    )
    from eii_custodian.worldgen.calibration.further import load_further

    tables, declaration = handed_further(tmp_path)
    further = load_further(
        tables,
        read_declaration(declaration),
        REFERENCE,
        GRANT,
        needed_mounts=MOUNTS,
        needed_role=ROLE,
    )
    result = _select(
        further,
        (),
        _request("monthly_average_wage", "invented_paid"),
        resolution=_approved(tmp_path),
    )
    assert not any(item.population == "invented_paid" for item in result.anchors)
    assert not any(item.value == Decimal("14.5") for item in result.anchors)
    assert any(gap.reason == "mismatched_population" for gap in result.gaps)


@pytest.mark.parametrize(
    "role,file_name",
    [
        ("nationality_mix", "invented_mix.csv"),
        ("salary_spread", "invented_spread.csv"),
        ("gender_mix", "invented_gender.csv"),
    ],
)
def test_changed_bytes_refuse_the_expected_digest(
    tmp_path: Path, role: str, file_name: str
) -> None:
    gender = _decl("gender_mix", "invented_gender.csv", GENDER_COLUMNS)
    _world(tmp_path, gender=gender)
    if role == "gender_mix":
        _write(
            tmp_path / file_name,
            tuple(name for name, _kind in GENDER_COLUMNS),
            (("1", "A", "sentinel_gamma", "47"),),
        )
    path = tmp_path / "declared_format.json"
    raw = json.loads(path.read_text())
    body = (tmp_path / file_name).read_bytes()
    for item in raw["further_tables"]:
        if item["role"] == role:
            item["sha256"] = hashlib.sha256(body).hexdigest()
    path.write_text(json.dumps(raw))
    (tmp_path / file_name).write_bytes(body + b"\n")
    with pytest.raises(CalibrationError, match="digest") as caught:
        _load(tmp_path)
    assert "sentinel" not in str(caught.value)


@pytest.mark.parametrize(
    "raw",
    [
        "not-a-list",
        [{"role": "nationality_mix"}],
        [
            {
                "role": "nationality_mix",
                "file": "invented_mix.csv",
                "columns": [{"name": "act", "kind": "activity"}],
            },
            {
                "role": "nationality_mix",
                "file": "invented_other.csv",
                "columns": [{"name": "act", "kind": "activity"}],
            },
        ],
        [
            {
                "role": "nationality_mix",
                "file": "invented_mix.csv",
                "columns": [],
            }
        ],
        [
            {
                "role": "nationality_mix",
                "file": "invented_mix.csv",
                "columns": [{"name": "act", "kind": "invented_kind"}],
            }
        ],
        [
            {
                "role": "nationality_mix",
                "file": "invented_mix.csv",
                "columns": [{"name": "", "kind": "activity"}],
            }
        ],
        [
            {
                "role": "nationality_mix",
                "file": "invented_mix.csv",
                "columns": [
                    {"name": "act", "kind": "activity"},
                    {"name": "act", "kind": "category"},
                ],
            }
        ],
        [
            {
                "role": "invented_role",
                "file": "invented_mix.csv",
                "columns": [{"name": "act", "kind": "activity"}],
            }
        ],
    ],
)
def test_declared_shape_refuses(raw: object) -> None:
    payload = {
        "min_companies": 1,
        "min_employees": 1,
        "salary_rounding_unit": "1",
        "further_tables": raw,
    }
    with pytest.raises(CalibrationError, match="declared_format_shape"):
        read_declaration(completed(payload, {}))


def test_ambiguous_amount_column_emits_nothing(tmp_path: Path) -> None:
    columns = (
        ("act", "activity"),
        ("occ", "occupation_group"),
        ("sz", "size"),
        ("basis", "measure"),
        ("pct", "percentile"),
        ("pay", "amount"),
        ("other", "amount"),
    )
    payload = {
        "min_companies": 1,
        "min_employees": 1,
        "salary_rounding_unit": "1",
        "further_tables": [
            {
                **_decl(
                    "nationality_mix",
                    "invented_mix.csv",
                    (("act", "activity"), ("grp", "category"), ("n", "whole")),
                ),
                "period": "2018",
                "population": "invented_paid",
            },
            {
                **_decl("salary_spread", "invented_spread.csv", columns),
                "period": "2018",
                "population": "invented_paid",
            },
        ],
    }
    (tmp_path / "declared_format.json").write_text(json.dumps(payload))
    _write(
        tmp_path / "invented_mix.csv",
        ("act", "grp", "n"),
        (("A", "sentinel_alpha", "3"),),
    )
    _write(
        tmp_path / "invented_spread.csv",
        tuple(name for name, _kind in columns),
        (("A", "1", "s01_09", "basic", "p50", "14.5", "16.5"),),
    )
    from eii_custodian.worldgen.calibration.further import load_further

    tables, declaration = handed_further(tmp_path)
    further = load_further(
        tables,
        read_declaration(declaration),
        REFERENCE,
        GRANT,
        needed_mounts=MOUNTS,
        needed_role=ROLE,
    )
    result = _select(
        further,
        (),
        _request("monthly_average_wage", "invented_paid"),
        resolution=_approved(tmp_path),
        pay_map=PayMap(True, {}, frozenset({"A"})),
    )
    assert result.anchors == ()
    assert any(gap.reason == "unsupported_coverage" for gap in result.gaps)
    assert "14.5" not in result.public_status()


def test_salary_declaration_missing_refuses(tmp_path: Path) -> None:
    _world(tmp_path)
    path = tmp_path / "declared_format.json"
    payload = json.loads(path.read_text())
    payload["further_tables"] = [
        item for item in payload["further_tables"] if item["role"] != "salary_spread"
    ]
    path.write_text(json.dumps(payload))
    with pytest.raises(CalibrationError, match="missing_further_entry") as caught:
        _load(tmp_path)
    assert "sentinel" not in str(caught.value)


def test_salary_file_missing_refuses(tmp_path: Path) -> None:
    _world(tmp_path)
    (tmp_path / "invented_spread.csv").unlink()
    with pytest.raises(CalibrationError, match="readable") as caught:
        _load(tmp_path)
    assert "sentinel" not in str(caught.value)


def test_row_width_refuses(tmp_path: Path) -> None:
    _world(tmp_path, nat_rows=(("A", "sentinel_alpha"),))
    with pytest.raises(CalibrationError, match="rows_complete") as caught:
        _load(tmp_path)
    assert "sentinel_alpha" not in str(caught.value)


def test_invalid_whole_occupation_percentile_and_measure(tmp_path: Path) -> None:
    _world(tmp_path, nat_rows=(("A", "sentinel_alpha", "nope"),))
    with pytest.raises(CalibrationError, match="whole_numbers") as caught:
        _load(tmp_path)
    assert "nope" not in str(caught.value)
    gender = _decl("gender_mix", "invented_gender.csv", GENDER_COLUMNS)
    _world(tmp_path, gender=gender)
    _write(
        tmp_path / "invented_gender.csv",
        tuple(name for name, _kind in GENDER_COLUMNS),
        (("99", "A", "sentinel_gamma", "47"),),
    )
    with pytest.raises(CalibrationError, match="codes") as caught:
        _load(tmp_path)
    assert "99" not in str(caught.value)
    _world(tmp_path, pay_rows=(("A", "basic", "p5", "47.5"),))
    with pytest.raises(CalibrationError, match="codes") as caught:
        _load(tmp_path)
    assert "p5" not in str(caught.value)
    _world(tmp_path, pay_rows=(("A", "weekly", "p50", "47.5"),))
    with pytest.raises(CalibrationError, match="codes") as caught:
        _load(tmp_path)
    assert "weekly" not in str(caught.value)


def test_zero_public_workers_are_not_selected(tmp_path: Path) -> None:
    further = _further(tmp_path)
    rows = tuple(dict(row, paid_employment_workers=0) for row in _wage_rows())
    offer = _offer(
        "wage_occ",
        "monthly_average_wage",
        rows,
        population="invented_paid",
        cache=tmp_path / "pub",
    )
    result = _select(
        further,
        (offer,),
        _request("monthly_average_wage", "invented_paid"),
        resolution=_approved(tmp_path),
    )
    assert not any(item.source_id == "wage_occ" for item in result.anchors)
    assert any(gap.reason == "zero_workers" for gap in result.gaps)


def test_duplicate_public_gender_refuses(tmp_path: Path) -> None:
    further = _further(tmp_path)
    one = dict(_wage_rows()[0])
    offer = _offer(
        "wage_occ",
        "monthly_average_wage",
        (one, dict(one)),
        population="invented_paid",
        cache=tmp_path / "pub",
    )
    result = _select(
        further,
        (offer,),
        _request("monthly_average_wage", "invented_paid"),
        resolution=_approved(tmp_path),
    )
    assert not any(item.source_id == "wage_occ" for item in result.anchors)
    assert any(gap.reason == "duplicate_public_group" for gap in result.gaps)


def test_wrong_mapping_period_emits_nothing(tmp_path: Path) -> None:
    further = _further(tmp_path)
    mapping = CategoryMap(
        source_to_group={"sentinel_alpha": "g1", "sentinel_beta": "g1"},
        activity_to_activity={"A": "A"},
        period="2017",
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
    assert any(gap.reason == "mismatched_period" for gap in result.gaps)


def test_unmapped_activity_emits_nothing(tmp_path: Path) -> None:
    further = _further(tmp_path, period="2018", population="invented_workers")
    mapping = CategoryMap(
        source_to_group={"sentinel_alpha": "g1", "sentinel_beta": "g1"},
        activity_to_activity={},
        period="2018",
        confirmed=True,
    )
    result = _select(
        further,
        (),
        _request("nationality_share", "invented_workers"),
        mapping,
    )
    assert result.anchors == ()
    assert any(gap.reason == "unmapped_category" for gap in result.gaps)


def test_missing_public_entry_is_unreadable(tmp_path: Path) -> None:
    further = _further(tmp_path)
    offer = _offer(
        "wage_occ",
        "monthly_average_wage",
        _wage_rows(),
        population="invented_paid",
    )
    offer = PublicOffer(
        source_id=offer.source_id,
        population=offer.population,
        period=offer.period,
        measure=offer.measure,
        rows=offer.rows,
        entry=None,
        chain=offer.chain,
    )
    result = _select(
        further,
        (offer,),
        _request("monthly_average_wage", "invented_paid"),
        resolution=_approved(tmp_path),
    )
    assert not any(item.source_id == "wage_occ" for item in result.anchors)
    assert any(gap.reason == "unreadable_public" for gap in result.gaps)


def test_malformed_public_row_is_unreadable(tmp_path: Path) -> None:
    further = _further(tmp_path)
    row = dict(_wage_rows()[0])
    row.pop("monthly_average_wage_qr")
    offer = _offer(
        "wage_occ",
        "monthly_average_wage",
        (row, _wage_rows()[1]),
        population="invented_paid",
        cache=tmp_path / "pub",
    )
    result = _select(
        further,
        (offer,),
        _request("monthly_average_wage", "invented_paid"),
        resolution=_approved(tmp_path),
    )
    assert not any(item.source_id == "wage_occ" for item in result.anchors)
    assert any(gap.reason == "unreadable_public" for gap in result.gaps)


def test_unmatched_census_row_is_a_gap(tmp_path: Path) -> None:
    further = _further(tmp_path)
    offer = _offer(
        "est_census",
        "establishments",
        (
            {
                "period": "2017",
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
    assert not any(item.source_id == "est_census" for item in result.anchors)
    assert any(gap.reason == "mismatched_period" for gap in result.gaps)


def test_private_annual_pay_is_not_a_monthly_anchor(tmp_path: Path) -> None:
    further = _further(
        tmp_path,
        pay_rows=(("A", "1", "s01_09", "annual", "p50", "120"),),
        period="2018",
        population="invented_paid",
    )
    result = _select(
        further,
        (),
        _request("monthly_average_wage", "invented_paid"),
        resolution=_approved(tmp_path),
        pay_map=PayMap(True, {}, frozenset({"A"})),
    )
    assert not any(item.value == Decimal(120) for item in result.anchors)
    assert any(gap.reason == "annual_as_monthly" for gap in result.gaps)


def test_explicit_unconfirmed_mapping_emits_nothing(tmp_path: Path) -> None:
    further = _further(tmp_path)
    mapping = CategoryMap(
        source_to_group={"sentinel_alpha": "g1", "sentinel_beta": "g1"},
        activity_to_activity={"A": "A"},
        period="2018",
        confirmed=False,
    )
    result = _select(
        further,
        (),
        _request("nationality_share", "invented_workers"),
        mapping,
    )
    assert result.anchors == ()
    assert any(gap.reason == "unmapped_category" for gap in result.gaps)


def test_reordered_header_still_reads_the_named_cells(tmp_path: Path) -> None:
    _world(tmp_path)
    _write(
        tmp_path / "invented_mix.csv",
        ("n", "grp", "act"),
        (("41", "sentinel_alpha", "A"),),
    )
    loaded = _load(tmp_path)
    assert loaded.nationality.rows[0]["act"] == "A"
    assert loaded.nationality.rows[0]["grp"] == "sentinel_alpha"
    assert loaded.nationality.rows[0]["n"] == "41"


_SALARY_CELLS = (
    ("act", "activity", "A"),
    ("occ", "occupation_group", "1"),
    ("sz", "size", "s01_09"),
    ("basis", "measure", "basic"),
    ("pct", "percentile", "p50"),
    ("pay", "amount", "14.5"),
)
_NATIONALITY_CELLS = (
    ("act", "activity", "A"),
    ("grp", "category", "sentinel_alpha"),
    ("n", "whole", "3"),
)


def _changed_cells(
    cells: tuple[tuple[str, str, str], ...], kind: str, change: str
) -> tuple[tuple[str, str, str], ...]:
    """One semantic column removed, or a second column of that kind added."""
    if change == "missing":
        if kind == "period":
            return cells
        return tuple(item for item in cells if item[1] != kind)
    if kind == "period":
        return (*cells, ("when", "period", "2018"), ("whenb", "period", "2018"))
    name, found, value = next(item for item in cells if item[1] == kind)
    return (*cells, (f"{name}b", found, value))


def _load_changed(folder: Path, role: str, kind: str, change: str):
    salary = (
        _changed_cells(_SALARY_CELLS, kind, change)
        if role == "salary_spread"
        else _SALARY_CELLS
    )
    nationality = (
        _changed_cells(_NATIONALITY_CELLS, kind, change)
        if role == "nationality_mix"
        else _NATIONALITY_CELLS
    )

    def declared(
        table_role: str,
        file_name: str,
        cells: tuple[tuple[str, str, str], ...],
    ):
        item = _decl(
            table_role,
            file_name,
            tuple((name, column_kind) for name, column_kind, _value in cells),
        )
        item["period"] = "2018"
        item["population"] = "invented_paid"
        return item

    payload = {
        "min_companies": 1,
        "min_employees": 1,
        "salary_rounding_unit": "1",
        "further_tables": [
            declared("nationality_mix", "invented_mix.csv", nationality),
            declared("salary_spread", "invented_spread.csv", salary),
        ],
    }
    (folder / "declared_format.json").write_text(json.dumps(payload))
    _write(
        folder / "invented_mix.csv",
        tuple(name for name, _kind, _value in nationality),
        (tuple(value for _name, _kind, value in nationality),),
    )
    _write(
        folder / "invented_spread.csv",
        tuple(name for name, _kind, _value in salary),
        (tuple(value for _name, _kind, value in salary),),
    )
    from eii_custodian.worldgen.calibration.further import load_further

    tables, declaration = handed_further(folder)
    return load_further(
        tables,
        read_declaration(declaration),
        REFERENCE,
        GRANT,
        needed_mounts=MOUNTS,
        needed_role=ROLE,
    )


@pytest.mark.parametrize(
    ("role", "kind", "change", "reason"),
    [
        ("salary_spread", "activity", "missing", "unsupported_coverage"),
        ("salary_spread", "activity", "repeated", "unsupported_coverage"),
        ("salary_spread", "measure", "missing", "unsupported_coverage"),
        ("salary_spread", "measure", "repeated", "unsupported_coverage"),
        ("salary_spread", "occupation_group", "missing", "unsupported_coverage"),
        ("salary_spread", "occupation_group", "repeated", "unsupported_coverage"),
        ("salary_spread", "size", "missing", "unsupported_coverage"),
        ("salary_spread", "size", "repeated", "unsupported_coverage"),
        ("salary_spread", "percentile", "missing", "unsupported_coverage"),
        ("salary_spread", "percentile", "repeated", "unsupported_coverage"),
        ("salary_spread", "amount", "missing", "unsupported_coverage"),
        ("salary_spread", "amount", "repeated", "unsupported_coverage"),
        ("salary_spread", "period", "missing", "declared_period"),
        ("salary_spread", "period", "repeated", "unsupported_coverage"),
        ("nationality_mix", "activity", "missing", "unmapped_category"),
        ("nationality_mix", "activity", "repeated", "unmapped_category"),
        ("nationality_mix", "category", "missing", "unmapped_category"),
        ("nationality_mix", "category", "repeated", "unmapped_category"),
        ("nationality_mix", "whole", "missing", "unmapped_category"),
        ("nationality_mix", "whole", "repeated", "unmapped_category"),
        ("nationality_mix", "period", "missing", "declared_period"),
        ("nationality_mix", "period", "repeated", "unsupported_coverage"),
    ],
)
def test_semantic_column_keeps_its_own_reason(
    tmp_path: Path, role: str, kind: str, change: str, reason: str
) -> None:
    further = _load_changed(tmp_path, role, kind, change)
    if role == "salary_spread":
        result = _select(
            further,
            (),
            _request("monthly_average_wage", "invented_paid"),
            resolution=_approved(tmp_path),
            pay_map=PayMap(True, {}, frozenset({"A"})),
        )
    else:
        result = _select(
            further,
            (),
            _request("nationality_share", "invented_paid"),
            mapping=CategoryMap(
                source_to_group={"sentinel_alpha": "g1"},
                activity_to_activity={"A": "A"},
                period="2018",
                confirmed=True,
            ),
        )
    table_reasons = tuple(gap.reason for gap in result.gaps if gap.table == role)
    if reason == "declared_period":
        assert table_reasons == ()
        assert any(
            item.period == "2018" and item.origin == "private_missing_detail"
            for item in result.anchors
        )
        assert not any(
            gap.table == role and gap.reason == "unsupported_coverage"
            for gap in result.gaps
        )
        return
    assert table_reasons == (reason,)
    assert any(gap.table == role and gap.reason == reason for gap in result.gaps)
    assert result.anchors == ()


_NAT_SENTINEL = (
    ("act", "activity", "sentinel_act_nat"),
    ("grp", "category", "sentinel_grp_nat"),
    ("n", "whole", "83"),
)
_PAY_SENTINEL = (
    ("act", "activity", "sentinel_act_pay"),
    ("occ", "occupation_group", "8"),
    ("sz", "size", "sentinel_size_pay"),
    ("basis", "measure", "basic"),
    ("pct", "percentile", "p47"),
    ("pay", "amount", "91.25"),
)
_GENDER_SENTINEL = (
    ("occ", "occupation_group", "6"),
    ("act", "activity", "sentinel_act_gdr"),
    ("grp", "category", "sentinel_grp_gdr"),
    ("n", "whole", "97"),
)
_ROLE_FILE = {
    "nationality_mix": "invented_mix.csv",
    "salary_spread": "invented_spread.csv",
    "gender_mix": "invented_gender.csv",
}


def _private_cells() -> tuple[str, ...]:
    return tuple(
        value
        for table in (_NAT_SENTINEL, _PAY_SENTINEL, _GENDER_SENTINEL)
        for _name, _kind, value in table
    )


def _cell_in(text: str, cell: str) -> bool:
    if len(cell) == 1:
        return cell in set(re.split(r"[^A-Za-z0-9]+", text))
    return cell in text


def _exception_texts(exc: BaseException) -> tuple[str, ...]:
    texts: list[str] = []
    seen: set[int] = set()
    pending = [exc]
    while pending:
        current = pending.pop()
        if id(current) in seen:
            continue
        seen.add(id(current))
        texts.append(str(current))
        if current.__cause__ is not None:
            pending.append(current.__cause__)
        if current.__context__ is not None:
            pending.append(current.__context__)
    return tuple(texts)


def _assert_cells_absent(texts: tuple[str, ...]) -> None:
    for text in texts:
        for cell in _private_cells():
            assert not _cell_in(text, cell)


def _sentinel_reference():
    from eii_custodian.worldgen.isic import IsicReference

    return IsicReference(
        sections=("sentinel_act_nat", "sentinel_act_pay", "sentinel_act_gdr"),
        section_of_division={},
        classes={},
    )


def _sentinel_world(folder: Path) -> None:
    def declared(
        role: str, file_name: str, cells: tuple[tuple[str, str, str], ...]
    ) -> dict:
        item = _decl(
            role,
            file_name,
            tuple((name, kind) for name, kind, _value in cells),
        )
        item["period"] = "2018"
        item["population"] = "invented_paid"
        return item

    tables = (
        ("nationality_mix", "invented_mix.csv", _NAT_SENTINEL),
        ("salary_spread", "invented_spread.csv", _PAY_SENTINEL),
        ("gender_mix", "invented_gender.csv", _GENDER_SENTINEL),
    )
    payload = {
        "min_companies": 1,
        "min_employees": 1,
        "salary_rounding_unit": "1",
        "further_tables": [
            declared(role, file_name, cells) for role, file_name, cells in tables
        ],
    }
    (folder / "declared_format.json").write_text(json.dumps(payload))
    for _role, file_name, cells in tables:
        _write(
            folder / file_name,
            tuple(name for name, _kind, _value in cells),
            (tuple(value for _name, _kind, value in cells),),
        )


def _load_sentinels(folder: Path):
    from eii_custodian.worldgen.calibration.further import load_further

    tables, declaration = handed_further(folder)
    return load_further(
        tables,
        read_declaration(declaration),
        _sentinel_reference(),
        GRANT,
        needed_mounts=MOUNTS,
        needed_role=ROLE,
    )


def _report_texts(report) -> tuple[str, ...]:
    texts: list[str] = []
    for rule in report.rules:
        texts.extend(rule.places)
        texts.extend(rule.problems)
    return tuple(texts)


@pytest.mark.parametrize(
    "role",
    ["nationality_mix", "salary_spread", "gender_mix"],
)
def test_every_private_cell_stays_out_of_sinks(tmp_path: Path, role: str) -> None:
    _sentinel_world(tmp_path)
    loaded = _load_sentinels(tmp_path)
    if role == "nationality_mix":
        result = _select(
            loaded,
            (),
            _request("nationality_share", "invented_paid"),
            mapping=CategoryMap(
                source_to_group={"sentinel_grp_nat": "g1"},
                activity_to_activity={"sentinel_act_nat": "A"},
                period="2018",
                confirmed=True,
            ),
        )
        assert any(item.value == Decimal(83) for item in result.anchors)
    else:
        result = _select(
            loaded,
            (),
            _request("monthly_average_wage", "invented_paid"),
            resolution=_approved(tmp_path),
            pay_map=PayMap(True, {}, frozenset({"sentinel_act_pay"})),
        )
        if role == "salary_spread":
            assert any(item.value == Decimal("91.25") for item in result.anchors)
        else:
            assert loaded.gender.status == "drawn"
    texts = [result.public_status()]
    for report in loaded.reports:
        texts.extend(_report_texts(report))
    _assert_cells_absent(tuple(texts))
    path = tmp_path / _ROLE_FILE[role]
    rows = list(csv.reader(path.read_text().splitlines()))
    rows.append(rows[-1])
    with path.open("w", newline="") as handle:
        csv.writer(handle).writerows(rows)
    from eii_custodian.worldgen.calibration.further import _load_one

    tables, declaration = handed_further(tmp_path)
    declared = read_declaration(declaration)
    spec = next(item for item in declared.further if item.role == role)
    report, table = _load_one(tables[role], spec, _sentinel_reference())
    assert table is None
    _assert_cells_absent(_report_texts(report))
    with pytest.raises(CalibrationError) as caught:
        _load_sentinels(tmp_path)
    _assert_cells_absent(_exception_texts(caught.value))


def _refuse_wage(tmp_path: Path, offer, reason: str) -> None:
    further = _further(tmp_path)
    result = _select(
        further,
        (offer,),
        _request("monthly_average_wage", "invented_paid"),
        resolution=_approved(tmp_path),
    )
    assert not any(item.source_id == "wage_occ" for item in result.anchors)
    assert any(gap.table == "wage_occ" and gap.reason == reason for gap in result.gaps)


def test_missing_public_cache_refuses(tmp_path: Path) -> None:
    offer = _offer(
        "wage_occ",
        "monthly_average_wage",
        _wage_rows(),
        population="invented_paid",
        cache=tmp_path / "pub",
    )
    bare = PublicOffer(
        source_id=offer.source_id,
        population=offer.population,
        period=offer.period,
        measure=offer.measure,
        rows=offer.rows,
        entry=offer.entry,
        chain=offer.chain,
        cache=None,
    )
    _refuse_wage(tmp_path, bare, "unreadable_public")


def test_selected_receipt_mismatch_refuses(tmp_path: Path) -> None:
    offer = _offer(
        "wage_occ",
        "monthly_average_wage",
        _wage_rows(),
        population="invented_paid",
        cache=tmp_path / "pub",
    )
    assert offer.entry is not None
    folder = tmp_path / "pub" / offer.entry.key
    meta = read_snapshot(folder, offer.chain.sha256).receipt_path
    receipt = json.loads(meta.read_text())
    receipt["slug"] = "other_slug"
    meta.write_text(json.dumps(receipt))
    index = folder / "index" / f"{offer.chain.sha256}.json"
    selected = json.loads(index.read_text())
    selected["receipt_sha256"] = hashlib.sha256(meta.read_bytes()).hexdigest()
    index.write_text(json.dumps(selected))
    _refuse_wage(tmp_path, offer, "mismatched_source")


def test_public_json_not_rows_is_unreadable(tmp_path: Path) -> None:
    body = b'{"note":"invented_object"}'
    digest = hashlib.sha256(body).hexdigest()
    offer = _offer(
        "wage_occ",
        "monthly_average_wage",
        _wage_rows(),
        population="invented_paid",
        sha256=digest,
        body=body,
        cache=tmp_path / "pub",
    )
    read_snapshot(tmp_path / "pub" / "wage_occ", digest).path.write_bytes(body)
    _refuse_wage(tmp_path, offer, "unreadable_public")


def test_missing_public_body_is_unreadable(tmp_path: Path) -> None:
    offer = _offer(
        "wage_occ",
        "monthly_average_wage",
        _wage_rows(),
        population="invented_paid",
        cache=tmp_path / "pub",
    )
    read_snapshot(tmp_path / "pub" / "wage_occ", offer.chain.sha256).path.unlink()
    _refuse_wage(tmp_path, offer, "unreadable_public")
