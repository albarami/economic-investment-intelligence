"""Exact reference refusal paths, using imported invented stock builders."""

import hashlib
import json
import re
from dataclasses import asdict, replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from unittest.mock import Mock, call

import pytest
from custodian.tests.test_calibration_selection import _approved, _offer
from custodian.tests.test_worldgen_wages_guards import (
    build,
    fixture,
    mean_case,
    rewrite_csv,
)

from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.wages import reference
from eii_custodian.worldgen.wages.coverage import Employer


def inputs_only(inputs):
    return {k: v for k, v in inputs.items() if k not in ("seed", "destination")}


def refused(error, expected):
    assert str(error.value) == expected


@pytest.mark.parametrize(
    "plant,reason",
    [
        ("period", "PAY_PERIOD"),
        ("order", "PAY_ORDER"),
        ("coverage", "PAY_COVERAGE"),
        ("quantum", "PAY_REFERENCE_DOMAIN"),
        ("unpin", "PAY_MEDIAN"),
        ("members", "PAY_MEMBERS"),
        ("short_row", "PAY_SCHEMA"),
        ("read_error", "PAY_INPUT"),
    ],
)
def test_read_refusals(tmp_path, plant, reason):
    inputs = fixture(tmp_path)
    build(inputs)
    folder = inputs["destination"]
    if plant == "period":
        path = folder / "pay_reference.json"
        metadata = json.loads(path.read_bytes())
        metadata["reference_month"] = "2025-11"
        path.write_text(json.dumps(metadata))
    elif plant == "members":
        (folder / "invented-extra").write_text("invented")
    elif plant == "read_error":
        (folder / "pay_reference.json").write_text("{")
    elif plant == "short_row":
        path = folder / "december_coverage.csv"
        lines = path.read_text().splitlines()
        lines[1] = lines[1].rsplit(",", 1)[0]
        path.write_text("\n".join(lines) + "\n")
    else:

        def change(rows, headers):
            if plant == "order":
                rows.reverse()
            elif plant == "coverage":
                rows[0]["coverage_class"] = "not_measured"
            elif plant == "quantum":
                rows[0]["reference_basic_qar"] = "1000.01"
            else:
                amounts = iter(("2000.00", "2999.00", "3001.00", "4000.00"))
                for row in rows:
                    row["reference_net_qar"] = next(amounts)

        table = (
            "december_coverage.csv"
            if plant == "coverage"
            else "december_pay_reference.csv"
        )
        rewrite_csv(folder, table, change)
        if plant == "quantum":
            inputs["pay_format"] = replace(inputs["pay_format"], quantum=Decimal(".1"))
            # Hash is refreshed for this independently changed declared quantum.
            # The quantum is a part of the one sum of the private parts.
            metadata_path = folder / "pay_reference.json"
            metadata = json.loads(metadata_path.read_bytes())
            metadata["input_hashes"]["private_inputs"] = reference._prepare(
                **inputs_only(inputs)
            ).hashes["private_inputs"]
            metadata_path.write_text(json.dumps(metadata))
    with pytest.raises(WorldRefusal) as caught:
        reference.read_reference(folder, **inputs_only(inputs))
    refused(caught, reason)
    if plant == "short_row":
        assert _raising_function(caught) == "_read"


@pytest.mark.parametrize("field", ["person_id", "establishment_id"])
def test_identifier_classification_refusal(tmp_path, field):
    inputs = fixture(tmp_path)
    result = build(inputs)
    context = reference._prepare(**inputs_only(inputs))
    # _prepare/read_december_stock rejects these identifiers before _validate.
    # At the direct validation seam, keys still agree but one identifier is bad.
    coverage = tuple({**r, field: "SYN-invalid"} for r in result.coverage)
    rows = tuple({**r, field: "SYN-invalid"} for r in result.reference)
    if field == "person_id":
        coverage, rows = coverage[:1], rows[:1]
    context = replace(context, coverage=coverage)
    with pytest.raises(WorldRefusal) as caught:
        reference._validate(replace(result, coverage=coverage, reference=rows), context)
    refused(caught, "PAY_KEYS")


@pytest.mark.parametrize("minimum,reason", [(4, None), (5, "PAY_MEDIAN")])
def test_minimum_cell_count(tmp_path, minimum, reason):
    inputs = fixture(tmp_path)
    result = build(inputs)
    context = reference._prepare(**inputs_only(inputs))
    context = replace(
        context, declared=replace(context.declared, min_employees=minimum)
    )
    if reason is None:
        reference._validate(result, context)
    else:
        with pytest.raises(WorldRefusal) as caught:
            reference._validate(result, context)
        refused(caught, reason)


@pytest.mark.parametrize(
    "plant,reason",
    [
        ("duplicates", "PAY_KEYS"),
        ("missing", "PAY_KEYS"),
        ("occupation", "PAY_CELL_MAPPING"),
    ],
)
def test_prepare_stock_guards(tmp_path, monkeypatch, plant, reason):
    inputs = fixture(tmp_path)
    stock = reference.read_december_stock(
        inputs["stock_folder"],
        inputs["register_keys"],
        input_record=inputs["input_record"],
    )
    targets = stock.targets
    if plant == "duplicates":
        targets = (*targets, targets[0])
    elif plant == "missing":
        targets = targets[1:]
    else:
        targets = ({**targets[0], "occupation_group": "2"}, *targets[1:])
    # The stock reader enforces the seam before these defensive reference checks.
    monkeypatch.setattr(
        reference,
        "read_december_stock",
        lambda folder, register_keys, input_record: replace(stock, targets=targets),
    )
    with pytest.raises(WorldRefusal) as caught:
        build(inputs)
    refused(caught, reason)


@pytest.mark.parametrize(
    "plant", ["status", "value", "unit", "policy", "missing", "shape"]
)
def test_manifest_refusals(tmp_path, monkeypatch, plant):
    inputs = fixture(tmp_path)
    manifest = {
        "wage.minimum": {"status": "ANCHORED", "value": "1000", "unit": "QAR/month"},
        "pop.coverage_exclusions": {"value": "reviewed_injected_policy"},
    }
    if plant in ("status", "value", "unit"):
        manifest["wage.minimum"][plant] = "invented"
    elif plant == "policy":
        manifest["pop.coverage_exclusions"]["value"] = "invented"
    elif plant == "missing":
        del manifest["wage.minimum"]
    else:
        manifest["wage.minimum"] = None
    original = Path.read_bytes

    def read(path):
        if path.name == "calibration_manifest.yaml":
            return json.dumps(manifest).encode()
        return original(path)

    monkeypatch.setattr(Path, "read_bytes", read)
    with pytest.raises(WorldRefusal) as caught:
        build(inputs)
    refused(caught, "PAY_MANIFEST")


@pytest.mark.parametrize("plant", ["existing", "dangling", "race", "io"])
def test_build_destination_refusals(tmp_path, monkeypatch, plant):
    inputs = fixture(tmp_path)
    destination = inputs["destination"]
    if plant == "existing":
        destination.mkdir()
    elif plant == "dangling":
        destination.symlink_to(tmp_path / "SYN-missing")
    elif plant == "race":
        original = reference._read

        def read(stage, context):
            result = original(stage, context)
            destination.mkdir()
            return result

        monkeypatch.setattr(reference, "_read", read)
    else:

        def fail(*args, **kwargs):
            raise OSError("invented failure")

        monkeypatch.setattr(reference.tempfile, "TemporaryDirectory", fail)
    with pytest.raises(WorldRefusal) as caught:
        build(inputs)
    refused(caught, "PAY_INPUT" if plant == "io" else "PAY_DESTINATION")


def test_build_stages_beside_destination(tmp_path, monkeypatch):
    inputs = fixture(tmp_path)
    original = reference.tempfile.TemporaryDirectory
    staging = Mock(wraps=original)
    original_read = reference._read

    def read(stage, context):
        assert stage.name == "bundle"
        assert stage.parent.parent == tmp_path
        return original_read(stage, context)

    monkeypatch.setattr(reference.tempfile, "TemporaryDirectory", staging)
    monkeypatch.setattr(reference, "_read", read)
    build(inputs)
    staging.assert_called_once_with(prefix="pay-stage-", dir=tmp_path)


def _raising_function(error):
    traceback = error.value.__traceback__
    while traceback.tb_next is not None:
        traceback = traceback.tb_next
    name = traceback.tb_frame.f_code.co_name
    match = re.fullmatch(r"x_(.+)__mutmut_(?:orig|[0-9]+)", name)
    return match.group(1) if match else name


def test_plain_and_canonical_literals():
    value = {
        "z": Employer("SYN-employer", "A", "A"),
        "a": [Decimal("1.20"), Fraction(2, 3), {"syn_b", "syn_a"}, "é"],
    }
    assert reference._plain(value) == {
        "z": {"establishment_id": "SYN-employer", "activity": "A", "section": "A"},
        "a": ["1.20", [2, 3], ["syn_a", "syn_b"], "é"],
    }
    assert (
        reference._canonical(value)
        == b'{"a":["1.20",[2,3],["syn_a","syn_b"],"\\u00e9"],"z":{"activity":"A","establishment_id":"SYN-employer","section":"A"}}'
    )
    assert reference._digest({"a": 1}) == hashlib.sha256(b'{"a":1}').hexdigest()


def test_canonical_rejects_nan():
    with pytest.raises(ValueError) as caught:
        reference._canonical(float("nan"))
    assert str(caught.value) == "Out of range float values are not JSON compliant: nan"


def public_case(tmp_path):
    _, selection, _, _ = mean_case()
    offers = tuple(
        _offer(
            source,
            "monthly_average_wage",
            (),
            population="covered_private",
            period="2025-12",
            cache=tmp_path,
        )
        for source in ("wage_act", "wage_occ")
    )
    anchors = tuple(
        replace(selection.anchors[0], source_id=o.source_id, chain=o.chain)
        for o in offers
    )
    return replace(selection, anchors=anchors), offers, _approved(tmp_path)


@pytest.mark.parametrize("field", ["entry", "cache"])
def test_public_hash_missing_receipt_location(tmp_path, field):
    selection, offers, resolution = public_case(tmp_path)
    offer = replace(offers[0], **{field: None})
    with pytest.raises(WorldRefusal) as caught:
        reference._public_hash(selection, (offer,), resolution)
    refused(caught, "PAY_MEAN_COMPATIBILITY")


def test_public_hash_records_exact_chain_and_approval(tmp_path, monkeypatch):
    selection, offers, resolution = public_case(tmp_path)
    # A nonselected offer preceding selected offers must not stop the traversal.
    unselected = replace(offers[0], source_id="SYN-unselected")
    digest = Mock(return_value="SYN-digest")
    monkeypatch.setattr(reference, "_digest", digest)
    assert (
        reference._public_hash(selection, (unselected, *reversed(offers)), resolution)
        == "SYN-digest"
    )
    expected = {
        "receipts": [
            {
                "chain": asdict(offers[0].chain),
                "receipt": hashlib.sha256(
                    (
                        tmp_path / "wage_act" / (offers[0].chain.sha256 + ".meta.json")
                    ).read_bytes()
                ).hexdigest(),
            },
            {
                "chain": asdict(offers[1].chain),
                "receipt": hashlib.sha256(
                    (
                        tmp_path / "wage_occ" / (offers[1].chain.sha256 + ".meta.json")
                    ).read_bytes()
                ).hexdigest(),
            },
        ],
        "approval": {
            "record": hashlib.sha256(resolution.record.read_bytes()).hexdigest(),
            "sign_off": hashlib.sha256(resolution.sign_off.read_bytes()).hexdigest(),
        },
    }
    digest.assert_called_once_with(expected)


@pytest.mark.parametrize("has_resolution", [False, True])
def test_private_chain_does_not_become_public_receipt(
    tmp_path, monkeypatch, has_resolution
):
    selection, offers, resolution = public_case(tmp_path)
    selection = replace(
        selection,
        anchors=tuple(
            replace(a, origin="private_missing_detail") for a in selection.anchors
        ),
    )
    digest = Mock(return_value="SYN-empty")
    monkeypatch.setattr(reference, "_digest", digest)
    assert (
        reference._public_hash(
            selection, offers, resolution if has_resolution else None
        )
        == "SYN-empty"
    )
    digest.assert_called_once_with({"receipts": [], "approval": None})


def test_prepare_hash_inputs_and_selection_arguments(tmp_path, monkeypatch):
    inputs = fixture(tmp_path)
    _, _, admissions, _ = mean_case()
    first = replace(admissions[0], source_id="syn_a")
    second = replace(admissions[0], source_id="syn_b")
    inputs["mean_admissions"] = (second, first)
    inputs["resolution"] = _approved(tmp_path)
    original_select = reference.select_calibration
    selection = Mock(wraps=original_select)
    digest = Mock(wraps=reference._digest)
    public_hash = Mock(wraps=reference._public_hash)
    monkeypatch.setattr(reference, "select_calibration", selection)
    monkeypatch.setattr(reference, "_digest", digest)
    monkeypatch.setattr(reference, "_public_hash", public_hash)
    context = reference._prepare(**inputs_only(inputs))
    selected_args, selected_kwargs = selection.call_args
    assert selected_args[2].worker_groups == frozenset()
    assert selected_kwargs["pay_map"] is inputs["pay_map"]
    public_hash.assert_called_once_with(context.selection, (), inputs["resolution"])
    salary = inputs["further"].salary
    # The table rows are independent literals from fixture's small invented table.
    calibration = {
        "sha256": salary.sha256,
        "rows": [
            {
                "act": "A",
                "occ": "1",
                "size": "micro",
                "basis": "basic",
                "pct": "p10",
                "pay": "900",
            },
            {
                "act": "A",
                "occ": "1",
                "size": "micro",
                "basis": "basic",
                "pct": "p50",
                "pay": "2000",
            },
            {
                "act": "A",
                "occ": "1",
                "size": "micro",
                "basis": "basic",
                "pct": "p90",
                "pay": "3400",
            },
            {
                "act": "A",
                "occ": "1",
                "size": "micro",
                "basis": "net",
                "pct": "p10",
                "pay": "900",
            },
            {
                "act": "A",
                "occ": "1",
                "size": "micro",
                "basis": "net",
                "pct": "p50",
                "pay": "2000",
            },
            {
                "act": "A",
                "occ": "1",
                "size": "micro",
                "basis": "net",
                "pct": "p90",
                "pay": "3400",
            },
        ],
        "columns": salary.columns,
    }
    # Canonical sort compares pay text before pct, so 2000, 3400, 900.
    calibration["rows"] = [calibration["rows"][i] for i in (1, 2, 0, 4, 5, 3)]
    digest.assert_has_calls(
        [
            call(list(inputs["employers"])),
            call(inputs["policy"]),
            call({"receipts": [], "approval": None}),
            call(inputs["fit"]),
            call([first, second]),
            call(inputs["declared"]),
            call(inputs["pay_format"]),
            call(calibration),
            call(inputs["pay_map"]),
        ]
    )


def test_csv_uses_lf_and_preserves_embedded_crlf():
    assert reference._csv(({"syn": "a\r\nb"},), ("syn",)) == b'syn\n"a\r\nb"\n'


@pytest.mark.parametrize(
    "register_keys",
    [None, (), "invented", [("SYN-employer", "SYN-register")]],
    ids=["none", "empty_tuple", "word", "list_of_pairs"],
)
def test_register_keys_must_be_a_mapping(tmp_path, register_keys):
    inputs = fixture(tmp_path)
    with pytest.raises(WorldRefusal) as caught:
        build({**inputs, "register_keys": register_keys})
    refused(caught, "PAY_INPUT")


@pytest.mark.parametrize(
    "spelling",
    ["03000.00", "+3000.00", "3000", "3e3", " 3000.00", "3_000.00"],
    ids=["leading_zero", "plus", "integer", "exponent", "leading_space", "underscore"],
)
def test_reference_amount_requires_canonical_spelling(tmp_path, spelling):
    inputs = fixture(tmp_path)
    build(inputs)
    assert Fraction(spelling) == Fraction(3000)

    def change(rows, headers):
        row = next(r for r in rows if r["reference_net_qar"] == "3000.00")
        row["reference_net_qar"] = spelling

    rewrite_csv(inputs["destination"], "december_pay_reference.csv", change)
    with pytest.raises(WorldRefusal) as caught:
        reference.read_reference(inputs["destination"], **inputs_only(inputs))
    refused(caught, "PAY_REFERENCE_DOMAIN")


def test_coverage_columns_require_declared_order(tmp_path):
    inputs = fixture(tmp_path)
    build(inputs)

    def change(rows, headers):
        headers.reverse()

    rewrite_csv(inputs["destination"], "december_coverage.csv", change)
    with pytest.raises(WorldRefusal) as caught:
        reference.read_reference(inputs["destination"], **inputs_only(inputs))
    refused(caught, "PAY_SCHEMA")
