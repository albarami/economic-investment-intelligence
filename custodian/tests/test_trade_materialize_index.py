"""Invented native inputs pin the scan implementation before indexing."""

import hashlib
import json
import random
from dataclasses import asdict, replace
from types import SimpleNamespace

import pytest

from eii_custodian.publicdata import trade_reconciliation as tr

from .test_trade_expansion import invented_release
from .test_trade_expansion_native import comtrade
from .test_trade_reconciliation_release import portal, selection

BASE_MATERIALIZE_SHA256 = (
    "d0a0d3154488702618fde6d32c477cde42caaf9895e69db13ac6e41b781917bb"
)


def native_row(binding, slot, baci):
    """Extend existing native fixture builders without copying their row schemas."""
    year, scope, flow = binding.year, binding.product_scope, binding.flow
    if slot == 0:
        row = {
            **portal(None, "cus_imp_2019", "a" * 64)[0][0],
            "period": str(year),
            "tariff_code": scope,
            "currency": binding.currency,
            "unit": binding.unit,
            "hs_revision": binding.hs_revision,
            "classification": "HS",
        }
    elif slot == 1:
        row = replace(
            baci.trade[0],
            year=year,
            hs_code=scope,
            exporter_code=binding.partner_code
            if flow == "import"
            else binding.target_code,
            importer_code=binding.target_code
            if flow == "import"
            else binding.partner_code,
        )
    else:
        row = replace(
            comtrade(binding.role),
            period=str(year),
            product_code=scope,
            reporter_code=binding.target_code if slot == 2 else binding.partner_code,
            partner_code=binding.partner_code if slot == 2 else binding.target_code,
            flow_code=binding.native_flow,
            classification_revision=binding.hs_revision,
        )
        # Comtrade has no currency column: the reviewed binding supplies it.
    return row


def invented_inputs(count=420):
    """Exactly count bound rows, plus about one excluded native row in twenty."""
    rng = random.Random(726)
    base = selection()
    baci = invented_release()
    inputs = (
        base.inputs[0],
        tr.SelectedInput("cepii_baci", "baci", "b" * 64),
        tr.SelectedInput("un_comtrade", "reporter", "c" * 64),
        tr.SelectedInput("un_comtrade", "mirror", "d" * 64),
    )
    bindings, exclusions, rows_by_role = [], [], {}
    for slot, item in enumerate(inputs):
        rows = []
        required = count // len(inputs) + (slot < count % len(inputs))
        bound = 0
        while bound < required:
            ordinal = len(rows)
            year = 2020 + rng.randrange(3)
            scope = f"invented-scope-{rng.randrange(4)}"
            flow = "import" if slot == 0 else rng.choice(("import", "export"))
            binding = replace(
                base.bindings[0],
                source_id=item.source_id,
                role=item.role,
                row_key=str(ordinal),
                partner=f"invented-partner-{rng.randrange(10)}",
                year=year,
                flow=flow,
                product_scope=scope,
                hs_revision="invented-revision",
                classification="HS",
                currency="invented-currency",
                unit="invented-unit",
                target_code="invented-target",
                partner_code="invented-other",
                native_flow="invented-flow",
            )
            row = native_row(binding, slot, baci)
            rows.append(row)
            if ordinal % 20 == slot:
                exclusions.append(
                    tr.Exclusion(
                        item.source_id, item.role, str(ordinal), "year_not_selected"
                    )
                )
            else:
                bindings.append(binding)
                bound += 1
        rows_by_role[item.role] = rows
    rng.shuffle(bindings)
    selected = replace(
        base,
        inputs=inputs,
        bindings=tuple(bindings),
        exclusions=tuple(exclusions),
        partners=tuple(f"invented-partner-{i}" for i in range(10)),
        years=(2020, 2021, 2022),
        flows=("import", "export"),
        scopes=tuple(f"invented-scope-{i}" for i in range(4)),
    )
    return selected, rows_by_role, baci


def install_readers(patch, native, baci):
    patch.setattr(
        tr, "read_portal", lambda *args: (native["portal"], {"sha256": "a" * 64})
    )
    patch.setattr(
        tr, "read_baci", lambda *args: replace(baci, trade=tuple(native["baci"]))
    )
    patch.setattr(
        tr,
        "read_comtrade",
        lambda *args, **kwargs: SimpleNamespace(
            rows=(*native["reporter"], *native["mirror"])
        ),
    )


def materialize_digest(path, patch):
    selected, native, baci = invented_inputs()
    first = selected.bindings[0]
    selected = replace(
        selected,
        bindings=(*selected.bindings, replace(first, evidence_sha256="e" * 64)),
    )
    install_readers(patch, native, baci)
    result = tr._materialize(path, selected, object())
    raw = json.dumps(
        [asdict(row) for row in result], sort_keys=True, separators=(",", ":")
    ).encode()
    return hashlib.sha256(raw).hexdigest(), result, first


def test_materialize_base_digest_and_first_binding(tmp_path, monkeypatch):
    digest, result, first = materialize_digest(tmp_path, monkeypatch)
    assert digest == BASE_MATERIALIZE_SHA256
    identifier = ":".join((first.source_id, first.role, first.row_key))
    matched = next(row for row in result if row.figure.input_id == identifier)
    assert matched.figure.lineage[-1] == first.evidence_sha256
    assert matched.binding_evidence_sha256 == first.evidence_sha256


def test_materialize_refusal_order(tmp_path, monkeypatch):
    selected = selection()
    # Direction precedes period for this valid portal row with two bad bindings.
    bad = replace(selected.bindings[0], flow="export", year=2021)
    monkeypatch.setattr(tr, "read_portal", portal)
    with pytest.raises(ValueError, match=r"^binding_direction$"):
        tr._materialize(tmp_path, replace(selected, bindings=(bad,)), None)


def test_country_dictionary_is_per_baci_input(tmp_path, monkeypatch):
    base = selection()
    baci = invented_release()
    binding = replace(
        base.bindings[0],
        source_id="cepii_baci",
        role="baci",
        target_code="invented-target",
        partner_code="invented-other",
        currency="invented-currency",
        hs_revision="invented-revision",
    )
    selected = replace(
        base,
        inputs=(
            tr.SelectedInput("cepii_baci", "baci", "a" * 64),
            tr.SelectedInput("cepii_baci", "baci", "b" * 64),
        ),
        bindings=(binding,),
    )
    valid = replace(baci, trade=baci.trade[:1])
    missing = replace(valid, country=valid.country[:1])
    monkeypatch.setattr(
        tr, "read_baci", lambda path, digest: valid if digest == "a" * 64 else missing
    )
    with pytest.raises(ValueError, match=r"^binding_country_dictionary$"):
        tr._materialize(tmp_path, selected, None)
