"""Invented native rows prove complete, value-free BACI binding preservation."""

from dataclasses import asdict, replace
from decimal import Decimal
from types import SimpleNamespace

import pytest

from eii_custodian.publicdata import trade_expansion as te
from eii_custodian.publicdata import trade_reconciliation as tr
from eii_custodian.publicdata.baci.contracts import Country, Release, Trade
from eii_custodian.publicdata.comtrade.parse import TradeRow

from .test_trade_reconciliation_release import portal, selection


def invented_release():
    row = Trade(
        "invented-version",
        "invented-revision",
        2020,
        "invented-other",
        "invented-target",
        "invented-product",
        "12.50",
        None,
        "invented-value-unit",
        "invented-mass",
        "invented-currency",
        "invented-basis",
        "source_missing",
        "cepii_baci",
        "f" * 64,
    )
    countries = tuple(
        Country("cepii_baci", "invented-version", code, "invented-name", iso)
        for code, iso in (("invented-target", "XAA"), ("invented-other", "XBB"))
    )
    return Release(
        (
            row,
            replace(
                row, exporter_code=row.importer_code, importer_code=row.exporter_code
            ),
        ),
        countries,
        (),
        {},
        (),
        {},
    )


def arguments():
    return dict(
        target_code="invented-target",
        flows=("import", "export"),
        partners=("XBB", "XAA"),
        years=(2020,),
        scopes=("invented-product",),
        currency="invented-currency",
        scale="invented-scale",
        coverage_key="invented-coverage",
        classification="invented-class",
        evidence_sha256="e" * 64,
    )


def complete(monkeypatch):
    release = invented_release()
    bindings = te.baci_bindings(release, **arguments())
    data = asdict(selection())
    data.update(partners=("XBB", "XAA"), years=(2020,), flows=("import", "export"))
    data["inputs"][1].update(source_id="cepii_baci", role="baci")
    data["bindings"][0]["partner"] = "XBB"
    data["bindings"] = (*data["bindings"], *(asdict(b) for b in bindings))
    monkeypatch.setattr(tr, "read_baci", lambda *args: release)
    monkeypatch.setattr(tr, "read_portal", portal)
    return release, tr.Selection.from_mapping(data)


def test_round_trip(tmp_path, monkeypatch):
    release, selected = complete(monkeypatch)
    result = tr._materialize(tmp_path, selected, None)
    assert len(result) == len(release.trade) + 1
    for ordinal, (row, binding, item) in enumerate(
        zip(release.trade, selected.bindings[1:], result[1:], strict=True)
    ):
        assert item.native == asdict(row)
        assert item.source_row_key == binding.row_key == str(ordinal)
        assert binding.target_code == "invented-target"
        assert binding.partner_code == "invented-other"
        assert binding.partner == item.figure.partner == "XBB"
        assert (
            binding.flow
            == binding.native_flow
            == item.figure.flow
            == ("import" if ordinal == 0 else "export")
        )
        assert binding.year == item.figure.year == row.year
        assert binding.product_scope == item.figure.product_scope == row.hs_code
        assert binding.hs_revision == item.figure.hs_revision == row.hs_revision
        assert binding.evidence_sha256 == item.binding_evidence_sha256 == "e" * 64
        assert binding.classification == item.figure.classification == "invented-class"
        assert binding.scale == item.figure.scale == "invented-scale"
        assert item.figure.currency == row.currency == "invented-currency"
        assert item.figure.unit == row.value_unit == "invented-value-unit"


@pytest.mark.parametrize(
    "case", ["target", "partner", "outside", "ambiguous", "selection", "argument"]
)
def test_binding_refusal(tmp_path, monkeypatch, case):
    release, selected = complete(monkeypatch)
    assert tr._materialize(tmp_path, selected, None)
    assert te.baci_bindings(release, **arguments()) == selected.bindings[1:]
    args = arguments()
    reason = {
        "target": "baci_target_not_in_dictionary",
        "partner": "baci_partner_not_in_dictionary",
        "outside": "baci_row_outside_target",
        "ambiguous": "baci_row_ambiguous_flow",
        "selection": "baci_binding_outside_selection",
        "argument": "baci_binding_argument",
    }[case]
    if case == "target":
        release = replace(release, country=release.country[1:])
    elif case == "partner":
        release = replace(
            release,
            trade=(
                replace(release.trade[0], exporter_code="invented-absent"),
                *release.trade[1:],
            ),
        )
    elif case == "outside":
        args["flows"] = ("import",)
    elif case == "ambiguous":
        release = replace(
            release,
            trade=(
                replace(release.trade[0], exporter_code="invented-target"),
                *release.trade[1:],
            ),
        )
    elif case == "selection":
        args["partners"] = ("invented-absent",)
    else:
        args["currency"] = ""
    if case in {"outside", "selection"}:
        rows = te.baci_bindings(release, **args)
        reason = "flow_not_selected" if case == "outside" else "partner_not_selected"
        expected = ("1",) if case == "outside" else ("0", "1")
        assert tuple(e.row_key for e in rows.exclusions) == expected
        assert all(e.reason == reason for e in rows.exclusions)
        assert rows.counts == [
            {
                "source_id": "cepii_baci",
                "role": "baci",
                "reason": reason,
                "count": len(expected),
            }
        ]
        assert len(rows) == (1 if case == "outside" else 0)
    else:
        with pytest.raises(ValueError, match=rf"^{reason}$"):
            te.baci_bindings(release, **args)


@pytest.mark.parametrize(
    "field,value",
    [
        ("currency", ""),
        ("scale", ""),
        ("coverage_key", ""),
        ("classification", ""),
        ("flows", ("invented-flow",)),
        ("evidence_sha256", "invented-invalid"),
    ],
)
def test_argument_members(field, value):
    release = invented_release()
    assert te.baci_bindings(release, **arguments())
    with pytest.raises(ValueError, match=r"^baci_binding_argument$"):
        te.baci_bindings(release, **{**arguments(), field: value})


@pytest.mark.parametrize(
    "field,value",
    [
        ("partners", ("invented-absent",)),
        ("years", (2021,)),
        ("scopes", ("invented-absent",)),
    ],
)
def test_selection_members(field, value):
    release = invented_release()
    assert te.baci_bindings(release, **arguments())
    if field in {"partners", "years"}:
        rows = te.baci_bindings(release, **{**arguments(), field: value})
        reason = "partner_not_selected" if field == "partners" else "year_not_selected"
        assert rows == ()
        assert tuple(e.row_key for e in rows.exclusions) == ("0", "1")
        assert all(e.reason == reason for e in rows.exclusions)
        assert rows.counts == [
            {"source_id": "cepii_baci", "role": "baci", "reason": reason, "count": 2}
        ]
    else:
        with pytest.raises(ValueError, match=r"^baci_binding_outside_selection$"):
            te.baci_bindings(release, **{**arguments(), field: value})


@pytest.mark.parametrize(
    "plant,reason",
    [
        ("flow", "binding_direction"),
        ("year", "binding_period"),
        ("currency", "binding_currency"),
        ("hs_revision", "binding_revision"),
        ("remove", "native_row_binding_missing"),
        ("extra", "unused_binding"),
        ("ordinal", "binding_direction"),
    ],
)
def test_materialize_guards(tmp_path, monkeypatch, plant, reason):
    _, selected = complete(monkeypatch)
    assert tr._materialize(tmp_path, selected, None)
    portal_binding, first, second = selected.bindings
    if plant == "remove":
        bindings = (portal_binding, second)
    elif plant == "extra":
        bindings = (*selected.bindings, replace(first, row_key="invented-extra"))
    elif plant == "ordinal":
        bindings = (
            portal_binding,
            replace(first, row_key=second.row_key),
            replace(second, row_key=first.row_key),
        )
    else:
        value = {
            "flow": "export",
            "year": 2021,
            "currency": "invented-other",
            "hs_revision": "invented-other",
        }[plant]
        bindings = (portal_binding, replace(first, **{plant: value}), second)
    with pytest.raises(ValueError, match=rf"^{reason}$"):
        tr._materialize(tmp_path, replace(selected, bindings=bindings), None)


def test_portal_classification_guard(tmp_path, monkeypatch):
    _, selected = complete(monkeypatch)
    assert tr._materialize(tmp_path, selected, None)

    def mutated(cache, source, selected_hash):
        rows, receipt = portal(cache, source, selected_hash)
        rows[0]["classification"] = "invented-other"
        return rows, receipt

    monkeypatch.setattr(tr, "read_portal", mutated)
    with pytest.raises(ValueError, match=r"^binding_classification$"):
        tr._materialize(tmp_path, selected, None)


def test_comtrade_classification_guard(tmp_path, monkeypatch):
    _, selected = complete(monkeypatch)
    first = replace(
        selected.bindings[1],
        source_id="un_comtrade",
        role="reporter",
        native_flow="invented-import",
    )
    mirror = replace(first, role="mirror", row_key="0")
    selected = replace(
        selected,
        inputs=(
            tr.SelectedInput("un_comtrade", "reporter", "a" * 64),
            tr.SelectedInput("un_comtrade", "mirror", "b" * 64),
        ),
        bindings=(first, mirror),
    )
    row = TradeRow(
        "un_comtrade",
        "reporter",
        "invented-target",
        "invented-other",
        "invented-second",
        "A",
        "2020",
        "invented-import",
        "invented-class",
        "invented-revision",
        "invented-product",
        2,
        "invented-customs",
        "invented-mode",
        "invented-basis",
        "invented-measure",
        Decimal("12.50"),
        "invented-unit",
        "invented-flag",
        "invented-version",
        "f" * 64,
    )
    other = replace(
        row,
        series_role="mirror",
        reporter_code=row.partner_code,
        partner_code=row.reporter_code,
    )
    monkeypatch.setattr(
        tr, "read_comtrade", lambda *args, **kwargs: SimpleNamespace(rows=(row, other))
    )
    selected = tr.Selection.from_mapping(asdict(selected))
    assert tr._materialize(tmp_path, selected, object())
    selected = replace(
        selected, bindings=(replace(first, classification="invented-other"), mirror)
    )
    with pytest.raises(ValueError, match=r"^binding_classification$"):
        tr._materialize(tmp_path, selected, object())


def test_pending_stays_pending(tmp_path, monkeypatch):
    assert (
        tr.load_selection().comparison_block_reason()
        == "comparison_input_pending_fetch"
    )
    _, selected = complete(monkeypatch)
    assert tr._materialize(tmp_path, selected, None)
    selected = replace(
        selected,
        inputs=(
            *selected.inputs,
            tr.SelectedInput("un_comtrade", "reporter", "", pending_fetch=True),
        ),
    )
    selected = tr.Selection.from_mapping(asdict(selected))
    with pytest.raises(ValueError, match=r"^comparison_input_pending_fetch$"):
        tr._materialize(tmp_path, selected, None)


def test_observations_and_counts():
    release = invented_release()
    outside = replace(release.trade[0], importer_code="invented-other")
    rows, counts = te.baci_observations(
        replace(release, trade=(*release.trade, outside)),
        target_code="invented-target",
        flows=("import", "export"),
    )
    assert [
        (r.ordinal, r.flow, r.partner_iso3, r.product_code, r.hs_revision, r.year)
        for r in rows
    ] == [
        (0, "import", "XBB", "invented-product", "invented-revision", 2020),
        (1, "export", "XBB", "invented-product", "invented-revision", 2020),
    ]
    assert counts == {
        "outside_target": 1,
        "flow_not_selected": 0,
        "origin_not_attributed": 0,
    }
    with pytest.raises(TypeError):
        counts["outside_target"] = 9


@pytest.mark.parametrize(
    "case,reason",
    [
        ("target", "activation_country"),
        ("partner", "activation_country"),
        ("null", "activation_country"),
        ("flow", "activation_flow"),
        ("count", "activation_product"),
    ],
)
def test_observation_refusals(case, reason):
    release = invented_release()
    args = dict(target_code="invented-target", flows=("import", "export"))
    assert te.baci_observations(release, **args)[0]
    if case == "target":
        args["target_code"] = "invented-absent"
    elif case == "partner":
        release = replace(
            release, trade=(replace(release.trade[0], exporter_code="invented-absent"),)
        )
    elif case == "null":
        release = replace(
            release,
            country=(release.country[0], replace(release.country[1], iso3=None)),
        )
    elif case == "flow":
        args["flows"] = ("invented-flow",)
    with pytest.raises(ValueError, match=rf"^{reason}$"):
        if case == "count":
            te._counts(invented=1)
        else:
            te.baci_observations(release, **args)


def test_partner_defence():
    release = invented_release()
    assert te.baci_bindings(release, **arguments())
    release = replace(
        release,
        trade=(
            replace(release.trade[0], exporter_code="invented-absent"),
            *release.trade[1:],
        ),
    )
    with pytest.raises(
        ValueError,
        match=r"^(baci_partner_not_in_dictionary|baci_binding_outside_selection)$",
    ):
        te.baci_bindings(release, **arguments())


def test_null_iso_outside_selection():
    release = invented_release()
    assert te.baci_bindings(release, **arguments())
    release = replace(
        release, country=(release.country[0], replace(release.country[1], iso3=None))
    )
    with pytest.raises(ValueError, match=r"^baci_binding_outside_selection$"):
        te.baci_bindings(release, **arguments())
