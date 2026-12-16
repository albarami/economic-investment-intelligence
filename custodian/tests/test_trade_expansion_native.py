"""Invented native-reader rows: behaviour, isolated refusals and set properties."""

from dataclasses import MISSING, asdict, fields, replace
from hashlib import sha256
from types import SimpleNamespace

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from eii_custodian.publicdata import trade_expansion as te
from eii_custodian.publicdata import trade_reconciliation as tr
from eii_custodian.publicdata.baci.contracts import Country, Release, Trade
from eii_custodian.publicdata.comtrade.parse import TradeRow
from eii_custodian.publicdata.series.parse import country_crosswalk
from eii_custodian.publicdata.trade_reconciliation import Selection

from .fixtures.comtrade.invented import invented_policy

REFERENCE = frozenset(
    value for value in country_crosswalk().values() if value is not None
)
PARTNERS = ("FRA", "DEU", "ITA")
SHAPE = te.ChapterShape(6, 2, frozenset({2, 4}), frozenset({"TOTAL"}))


def behaviour(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except ValueError as exc:
        assert exc is None, f"behaviour unexpectedly refused: {exc}"


def trade(exporter="X01", importer="X00", code="010101"):
    return Trade(
        "invented-version",
        "H-test",
        2020,
        exporter,
        importer,
        code,
        "1",
        None,
        "USD",
        "kg",
        "USD",
        "unknown",
        "missing",
        "cepii_baci",
        "a" * 64,
    )


def release(*rows, countries=None):
    if countries is None:
        countries = tuple(
            Country("cepii_baci", "invented-version", code, "invented-country", iso)
            for code, iso in (("X00", "QAT"), ("X01", "FRA"), ("X02", "DEU"))
        )
    return Release(tuple(rows), countries, (), {}, (), {})


def comtrade(role="reporter", **changes):
    row = TradeRow(
        "un_comtrade",
        role,
        "X00",
        "X01",
        "",
        "A",
        "2020",
        "M",
        "HS",
        "H-test",
        "010101",
        6,
        "",
        "",
        "unknown",
        "trade_value",
        None,
        "USD",
        "",
        "invented-version",
        "a" * 64,
    )
    return replace(row, **changes)


def portal(origin="FRA", **changes):
    return dict(
        period="2020-01",
        tariff_code="010101010101",
        description_en="invented",
        description_ar="",
        origin_iso3=origin,
        quantity=None,
        quantity_unit="not stated by the source",
        weight_kg=None,
        value_qar="1",
        valuation_basis="not stated by the source",
        **changes,
    )


def observation(
    source="cepii_baci",
    role="baci",
    year=2020,
    partner="FRA",
    code="010101",
    flow="import",
):
    return te.Observation(source, role, 0, year, flow, partner, code, "H-test")


def expand(rows=None, **changes):
    if rows is None:
        rows = {("cepii_baci", "baci"): (observation(),)}
    args = dict(
        years=(2020, 2021),
        flows=("import",),
        reference_iso3=REFERENCE,
        chapter_shapes={(source, "H-test"): SHAPE for source, _ in rows},
    )
    args.update(changes)
    return te.expand_directives(rows, **args)


def test_baci_adapter():
    rows, counts = behaviour(
        te.baci_observations,
        release(trade(), trade("X00", "X02"), trade("X01", "X02")),
        target_code="X00",
        flows=("import", "export"),
    )
    assert [
        (r.ordinal, r.flow, r.partner_iso3, r.hs_revision, r.product_code, r.year)
        for r in rows
    ] == [
        (0, "import", "FRA", "H-test", "010101", 2020),
        (1, "export", "DEU", "H-test", "010101", 2020),
    ]
    assert counts == {
        "outside_target": 1,
        "flow_not_selected": 0,
        "origin_not_attributed": 0,
    }
    with pytest.raises(TypeError):
        counts["outside_target"] = 9


def test_comtrade_adapter():
    rows, counts = behaviour(
        te.comtrade_observations,
        [comtrade(), comtrade(flow_code="X"), comtrade(reporter_code="X02")],
        role="reporter",
        target_code="X00",
        flow_map={"M": "import", "X": None},
        country_iso3={"X01": "FRA"},
    )
    assert rows == (observation("un_comtrade", "reporter"),)
    assert counts == {
        "outside_target": 1,
        "flow_not_selected": 1,
        "origin_not_attributed": 0,
    }
    mirror, _ = behaviour(
        te.comtrade_observations,
        [comtrade("mirror", reporter_code="X02", partner_code="X00", flow_code="X")],
        role="mirror",
        target_code="X00",
        flow_map={"X": "import"},
        country_iso3={"X02": "DEU"},
    )
    assert mirror == (observation("un_comtrade", "mirror", partner="DEU"),)


def test_portal_adapter():
    rows, counts = behaviour(
        te.portal_observations,
        [portal(None), portal()],
        source_id="cus_imp_2025",
        hs_revision="H-test",
    )
    assert rows == (
        replace(
            observation("cus_imp_2025", "portal"),
            ordinal=1,
            product_code="010101010101",
        ),
    )
    assert counts == {
        "outside_target": 0,
        "flow_not_selected": 0,
        "origin_not_attributed": 1,
    }


def membership_rows():
    return {
        ("cepii_baci", "baci"): (observation(), observation(year=2021, partner="DEU")),
        ("un_comtrade", "reporter"): (
            observation("un_comtrade", "reporter"),
            observation("un_comtrade", "reporter", 2021, "DEU"),
            observation("un_comtrade", "reporter", 2020, "ITA", "020101"),
        ),
        ("un_comtrade", "mirror"): (
            observation("un_comtrade", "mirror"),
            observation("un_comtrade", "mirror", 2021, "DEU"),
        ),
    }


def test_expansion_membership():
    inputs = membership_rows()
    result = behaviour(
        expand, inputs, counts={key: {"outside_target": 2} for key in inputs}
    )
    assert result.partners_by_year == {
        ("import", 2020): frozenset({"FRA"}),
        ("import", 2021): frozenset({"DEU"}),
    }
    assert result.partner_union == ("DEU", "FRA")
    assert result.chapter_union == ("01", "02")
    assert result.scopes == ("TOTAL", "01", "02")
    expected_inventories = {
        (s, r, "import", y): frozenset({"01", "02"})
        if (s, r, y) == ("un_comtrade", "reporter", 2020)
        else frozenset({"01"})
        for s, r in inputs
        for y in (2020, 2021)
    }
    assert result.inventories == expected_inventories
    expected = {
        ("import", y, p, s, r, "partner_absent_in_role")
        for s, r in inputs
        for y, p in ((2020, "DEU"), (2021, "FRA"))
    }
    expected |= {
        ("import", y, "02", s, r, "chapter_absent_in_source")
        for s, r in inputs
        for y in (2020, 2021)
        if (s, r, y) != ("un_comtrade", "reporter", 2020)
    }
    assert result.absent_cells == tuple(sorted(expected))
    assert result.counts == {key: {"outside_target": 2} for key in inputs}
    assert te.decode_expansion(te.encode_expansion(result)) == result
    with pytest.raises(TypeError):
        result.inventories[("a", "b", "import", 2020)] = frozenset()
    with pytest.raises(TypeError):
        result.counts[next(iter(inputs))]["outside_target"] = 3


@pytest.mark.parametrize(
    "case",
    [
        "baci_target",
        "baci_unknown",
        "baci_null",
        "comtrade_missing",
        "comtrade_null",
        "reference",
    ],
)
def test_country_refusals(case):
    with pytest.raises(ValueError, match=r"\Aactivation_country\Z"):
        if case.startswith("baci"):
            countries = None
            target = "X-missing" if case == "baci_target" else "X00"
            row = trade("X-missing") if case == "baci_unknown" else trade()
            if case == "baci_null":
                countries = (
                    Country("cepii_baci", "v", "X00", "invented", "QAT"),
                    Country("cepii_baci", "v", "X01", "invented", None),
                )
            te.baci_observations(
                release(row, countries=countries), target_code=target, flows=("import",)
            )
        elif case.startswith("comtrade"):
            te.comtrade_observations(
                [comtrade()],
                role="reporter",
                target_code="X00",
                flow_map={"M": "import"},
                country_iso3={} if case == "comtrade_missing" else {"X01": None},
            )
        else:
            expand(reference_iso3=frozenset({"DEU"}))


@pytest.mark.parametrize(
    "case",
    [
        "shape",
        "missing_shape",
        "portal_revision",
        "comtrade_year",
        "portal_year",
        "shape_length",
        "portal_null_product",
    ],
)
def test_product_refusals(case):
    with pytest.raises(ValueError, match=r"\Aactivation_product\Z"):
        if case == "shape":
            expand({("cepii_baci", "baci"): (observation(code="01X101"),)})
        elif case == "missing_shape":
            expand(chapter_shapes={})
        elif case == "portal_revision":
            te.portal_observations([portal()], source_id="cus_imp_2025", hs_revision="")
        elif case == "comtrade_year":
            te.comtrade_observations(
                [comtrade(period="20X0")],
                role="reporter",
                target_code="X00",
                flow_map={"M": "import"},
                country_iso3={"X01": "FRA"},
            )
        elif case == "portal_null_product":
            row = portal()
            row["tariff_code"] = None
            observations, _ = te.portal_observations(
                [row], source_id="cus_imp_2025", hs_revision="H-test"
            )
            assert observations[0].product_code is None
            expand(
                {("cus_imp_2025", "portal"): observations},
                chapter_shapes={
                    ("cus_imp_2025", "H-test"): replace(SHAPE, leaf_length=12)
                },
            )
        elif case == "portal_year":
            row = portal()
            row["period"] = "123"
            te.portal_observations(
                [row], source_id="cus_imp_2025", hs_revision="H-test"
            )
        else:
            expand(
                chapter_shapes={
                    ("cepii_baci", "H-test"): replace(SHAPE, chapter_length=7)
                }
            )


@pytest.mark.parametrize(
    "case",
    [
        "native",
        "row_role",
        "role",
        "mapped",
        "baci",
        "expanded",
        "observation_role",
        "observation_flow",
    ],
)
def test_flow_refusals(case):
    with pytest.raises(ValueError, match=r"\Aactivation_flow\Z"):
        if case == "baci":
            te.baci_observations(
                release(trade()), target_code="X00", flows=("unknown",)
            )
        elif case == "expanded":
            expand(flows=("unknown",))
        elif case == "observation_role":
            expand({("cepii_baci", "baci"): (observation(role="reporter"),)})
        elif case == "observation_flow":
            expand({("cepii_baci", "baci"): (observation(flow="unknown"),)})
        else:
            te.comtrade_observations(
                [comtrade("mirror" if case == "row_role" else "reporter")],
                role="unknown" if case == "role" else "reporter",
                target_code="X00",
                flow_map={}
                if case == "native"
                else {"M": "unknown" if case == "mapped" else "import"},
                country_iso3={"X01": "FRA"},
            )


def test_other_role_flow_is_not_a_reporter_import():
    def read(flow):
        return te.comtrade_observations(
            [comtrade(flow_code=flow)],
            role="reporter",
            target_code="X00",
            flow_map={"M": "import"},
            country_iso3={"X01": "FRA"},
        )

    assert read("M")[0][0].flow == "import"
    with pytest.raises(ValueError, match=r"\Aactivation_flow\Z"):
        read("X")


def test_aggregates_and_empty_roles():
    rows = {
        ("cepii_baci", "baci"): tuple(
            observation(code=c) for c in ("TOTAL", "02", "0301", "010101")
        ),
        ("un_comtrade", "reporter"): (),
    }
    result = behaviour(expand, rows)
    assert result.partner_union == ()
    assert result.chapter_union == ("01",)
    assert result.counts[("cepii_baci", "baci")] == {"published_aggregate": 3}
    assert te.decode_expansion(te.encode_expansion(result)) == result
    assert (
        result.inventories[("un_comtrade", "reporter", "import", 2020)] == frozenset()
    )
    assert result.absent_cells == (
        ("import", 2020, "01", "un_comtrade", "reporter", "chapter_absent_in_source"),
        ("import", 2021, "01", "cepii_baci", "baci", "chapter_absent_in_source"),
        ("import", 2021, "01", "un_comtrade", "reporter", "chapter_absent_in_source"),
    )


def _directive_selection():
    return dict(
        confirmed=True,
        partners=["pending:all_common_partners_per_year"],
        years=[2020, 2021],
        flows=["import"],
        scopes=["TOTAL", "pending:all_present_hs2"],
        inputs=[
            dict(source_id=s, role=r, selected_hash="a" * 64)
            for s, r in membership_rows()
        ],
        bindings=[],
        causes=[],
        obstacles=[],
    )


def test_directive_form():
    result = behaviour(expand, membership_rows())
    selection = _directive_selection()
    assert (
        Selection.from_mapping(selection).comparison_block_reason()
        == "comparison_scope_pending_review"
    )
    expanded = behaviour(te.expanded_selection, selection, result)
    assert expanded["partners"] == ["DEU", "FRA"]
    assert expanded["scopes"] == ["TOTAL", "01", "02"]
    assert selection["partners"] == ["pending:all_common_partners_per_year"]
    assert Selection.from_mapping(expanded).comparison_block_reason() is None
    assert behaviour(te.expanded_selection, expanded, result) == expanded

    missing = membership_rows()
    del missing[("un_comtrade", "mirror")]
    with pytest.raises(ValueError, match=r"\Aexpansion_roles\Z"):
        te.expanded_selection(selection, expand(missing))


def test_prepare_recomputes_reviewed_expansion():
    mapping, native = complete_native()
    mapping["expansion_sha256"] = "e" * 64
    with pytest.raises(ValueError, match=r"^expansion_changed$"):
        prepare(mapping, native)


def test_changed_expansion_after_review():
    selection = _directive_selection()
    result = expand(membership_rows())
    reviewed = dict(
        selection, expansion_sha256=sha256(te.encode_expansion(result)).hexdigest()
    )
    changed = membership_rows()
    key = ("un_comtrade", "reporter")
    changed[key] = changed[key][:-1]
    with pytest.raises(ValueError, match=r"\Aexpansion_changed\Z"):
        te.expanded_selection(reviewed, expand(changed))
    assert te.expanded_selection(reviewed, result) == te.expanded_selection(
        selection, result
    )


@pytest.mark.parametrize(
    "key,directive,reason",
    [
        ("partners", "pending:all_common_partners_per_year", "activation_country"),
        ("scopes", "pending:all_present_hs2", "activation_product"),
    ],
)
def test_empty_directives(key, directive, reason):
    empty = behaviour(expand, {})
    with pytest.raises(ValueError, match=rf"\A{reason}\Z"):
        te.expanded_selection({key: [directive]}, empty)


def test_counts_closed():
    with pytest.raises(ValueError, match=r"\Aactivation_product\Z"):
        expand(counts={("cepii_baci", "baci"): {"invented": 1}})


def test_no_ranking():
    partners = sorted(REFERENCE)
    rows = tuple(observation(partner=p) for p in partners)
    result = behaviour(expand, {("cepii_baci", "baci"): rows})
    assert result.partner_union == tuple(partners)
    assert len(partners) > 100


@given(
    st.lists(
        st.tuples(
            st.integers(0, 2),
            st.integers(2020, 2021),
            st.sampled_from(PARTNERS),
            st.sampled_from(("010101", "020101")),
            st.sampled_from(("import", "export")),
        ),
        max_size=40,
    )
)
@example([])
@example([(r, 2020, "FRA", "010101", "import") for r in range(3)])
def test_expansion_properties(cells):
    roles = tuple(membership_rows())
    rows = {key: [] for key in roles}
    for r, year, partner, code, flow in cells:
        source, role = roles[r]
        rows[(source, role)].append(
            observation(source, role, year, partner, code, flow)
        )
    counts = {key: {"outside_target": i} for i, key in enumerate(roles)}
    result = behaviour(expand, rows, flows=("import", "export"), counts=counts)
    assert result.counts == counts
    for (flow, year), common in result.partners_by_year.items():
        per_role = [
            {p for r, y, p, _, f in cells if (r, y, f) == (i, year, flow)}
            for i in range(3)
        ]
        assert all(common <= present for present in per_role)
        for partner in PARTNERS:
            assert (partner in common) == all(
                partner in present for present in per_role
            )
    assert set(result.partner_union) == set().union(*result.partners_by_year.values())
    encoded = behaviour(te.encode_expansion, result)
    assert encoded.endswith(b"\n")
    decoded = behaviour(te.decode_expansion, encoded)
    assert decoded == result
    assert behaviour(te.encode_expansion, decoded) == encoded
    reordered = behaviour(
        expand,
        dict(reversed(list(rows.items()))),
        flows=("import", "export"),
        counts=counts,
    )
    assert behaviour(te.encode_expansion, reordered) == encoded


# These complete controls exercise native binding guards without pending inputs.


KEYS = (
    ("cus_imp_2025", "portal"),
    ("un_comtrade", "reporter"),
    ("un_comtrade", "mirror"),
    ("cepii_baci", "baci"),
)


def complete_native():
    reporter = (comtrade(), comtrade(partner_code="X02", period="2021"))
    mirror = tuple(
        replace(
            r,
            series_role="mirror",
            reporter_code=r.partner_code,
            partner_code=r.reporter_code,
            flow_code="X",
        )
        for r in reporter
    )
    assembled = (reporter[0], mirror[0], reporter[1], mirror[1])
    portal_rows = [portal(), {**portal("DEU"), "period": "2021-01"}]
    native = {
        KEYS[0]: portal_rows,
        KEYS[1]: assembled,
        KEYS[2]: assembled,
        KEYS[3]: release(trade(), replace(trade("X02"), year=2021)),
    }
    mapping = dict(
        confirmed=True,
        partners=["pending:all_common_partners_per_year"],
        years=[2020, 2021],
        flows=["import"],
        scopes=["010101", "010101010101"],
        inputs=[
            dict(source_id=s, role=r, selected_hash=chr(97 + i) * 64)
            for i, (s, r) in enumerate(KEYS)
        ],
        bindings=[],
        causes=[],
        obstacles=[],
    )
    return mapping, native


def reviewed_sources():
    return {
        key: te.ReviewedSource(
            target_code="X00",
            country_iso3={"X00": "QAT", "X01": "FRA", "X02": "DEU"},
            flow_map={"M": "import", "X": "import"},
            hs_revision="H-test",
            classification="HS",
            currency="USD",
            unit="invented-unit",
            scale="invented-scale",
            coverage_key="invented-coverage",
            evidence_sha256="e" * 64,
        )
        for key in KEYS
    }


def prepare(mapping, native, **changes):
    args = dict(
        native=native,
        reviewed=reviewed_sources(),
        years=(2020, 2021),
        flows=("import",),
        reference_iso3=REFERENCE,
        chapter_shapes={
            (s, "H-test"): replace(SHAPE, leaf_length=12) if r == "portal" else SHAPE
            for s, r in KEYS
        },
    )
    args.update(changes)
    return te.prepare_comparison(mapping, **args)


def install_readers(monkeypatch, native):
    monkeypatch.setattr(
        tr,
        "read_portal",
        lambda *a: (
            native[KEYS[0]],
            {"sha256": "f" * 64, "source_modified": "invented-version"},
        ),
    )
    monkeypatch.setattr(
        tr, "read_comtrade", lambda *a, **k: SimpleNamespace(rows=native[KEYS[1]])
    )
    monkeypatch.setattr(tr, "read_baci", lambda *a: native[KEYS[3]])


def test_weight_is_accounted_for_without_a_monetary_binding(tmp_path, monkeypatch):
    mapping, native = complete_native()
    before = prepare(mapping, native)
    rows = native[KEYS[1]]
    native[KEYS[1]] = native[KEYS[2]] = (*rows, replace(rows[0], measure="net_weight"))
    selected = prepare(mapping, native)
    assert selected.bindings == before.bindings
    assert selected.exclusions == (
        tr.Exclusion("un_comtrade", "reporter", "2", "measure_not_selected"),
    )
    install_readers(monkeypatch, native)
    digest = tr.build_reconciliation(
        tmp_path, selected, comtrade_policy=invented_policy()
    )
    result = tr.read_reconciliation(tmp_path, digest, comtrade_policy=invented_policy())
    assert result.manifest["owner_report"]["excluded_counts"] == [
        dict(
            source_id="un_comtrade",
            role="reporter",
            reason="measure_not_selected",
            count=1,
        )
    ]


def test_monetary_row_cannot_use_weight_exclusion(tmp_path, monkeypatch):
    mapping, native = complete_native()
    selected = prepare(mapping, native)
    install_readers(monkeypatch, native)
    key = tr.Exclusion("un_comtrade", "reporter", "0", "measure_not_selected")
    selected = replace(
        selected,
        exclusions=(key,),
        bindings=tuple(
            b
            for b in selected.bindings
            if not (b.role == "reporter" and b.row_key == "0")
        ),
    )
    with pytest.raises(ValueError, match=r"^binding_measure$"):
        tr.build_reconciliation(tmp_path, selected, comtrade_policy=invented_policy())


def test_complete_roundtrip(tmp_path, monkeypatch):
    mapping, native = complete_native()
    selected = prepare(mapping, native)
    install_readers(monkeypatch, native)
    digest = tr.build_reconciliation(
        tmp_path, selected, comtrade_policy=invented_policy()
    )
    result = tr.read_reconciliation(tmp_path, digest, comtrade_policy=invented_policy())
    expected = [
        *native[KEYS[0]],
        *(asdict(r) for r in native[KEYS[1]] if r.series_role == "reporter"),
        *(asdict(r) for r in native[KEYS[2]] if r.series_role == "mirror"),
        *(asdict(r) for r in native[KEYS[3]].trade),
    ]
    assert len(result.inputs) == len(expected) == len(selected.bindings)
    for i, (item, binding, row) in enumerate(
        zip(result.inputs, selected.bindings, expected, strict=True)
    ):
        assert item.native == row
        assert item.source_row_key == binding.row_key == str(i % 2)
        assert item.figure.input_id == f"{binding.source_id}:{binding.role}:{i % 2}"
        assert item.figure.role == binding.role
        assert (
            item.figure.partner == binding.partner == ("FRA" if i % 2 == 0 else "DEU")
        )
        assert item.figure.flow == binding.flow == "import"
        assert item.figure.year == binding.year == (2020 if i % 2 == 0 else 2021)
        assert item.figure.periods == (str(row.get("period", row.get("year"))),)
        assert item.figure.product_scope == binding.product_scope
        assert item.figure.scale == "invented-scale"
        assert binding.scale == "invented-scale"
        assert item.figure.coverage_key == "invented-coverage"
        assert binding.coverage_key == "invented-coverage"
        expected_currency = reviewed_sources()[
            (binding.source_id, binding.role)
        ].currency
        assert item.figure.currency == expected_currency
        assert binding.currency == expected_currency
        assert item.figure.classification == "HS"
        assert binding.classification == "HS"
        assert (
            item.figure.hs_revision
            == binding.hs_revision
            == reviewed_sources()[(binding.source_id, binding.role)].hs_revision
        )
        assert item.binding_evidence_sha256 == binding.evidence_sha256 == "e" * 64
        assert item.receipt_sha256 == (
            "f" * 64 if binding.role == "portal" else "a" * 64
        )
        assert item.figure.lineage == (
            mapping["inputs"][i // 2]["selected_hash"],
            item.receipt_sha256,
            "e" * 64,
        )
        if binding.role in {"reporter", "mirror"}:
            endpoints = (binding.target_code, binding.partner_code)
            assert (row["reporter_code"], row["partner_code"]) == (
                endpoints if binding.role == "reporter" else endpoints[::-1]
            )
            assert binding.native_flow == row["flow_code"]
    assert selected.partners == ("DEU", "FRA")
    assert selected.scopes == tuple(mapping["scopes"])


def producer_args(selected, role):
    common = dict(
        partners=selected.partners,
        years=selected.years,
        scopes=selected.scopes,
        scale="invented-scale",
        coverage_key="invented-coverage",
        classification="HS",
        evidence_sha256="e" * 64,
    )
    if role == "portal":
        reviewed = reviewed_sources()[("cus_imp_2025", "portal")]
        return dict(
            common,
            source_id="cus_imp_2025",
            currency=reviewed.currency,
            hs_revision=reviewed.hs_revision,
            unit=reviewed.unit,
        )
    return dict(
        common,
        role=role,
        target_code="X00",
        flow_map={"M": "import", "X": "import"},
        country_iso3={"X00": "QAT", "X01": "FRA", "X02": "DEU"},
        hs_revision="H-test",
        currency="USD",
    )


@pytest.mark.parametrize("role", ["portal", "reporter", "mirror"])
@pytest.mark.parametrize("through_review", [False, True])
def test_reviewed_binding_literals(role, through_review):
    selection = SimpleNamespace(
        partners=PARTNERS[:2],
        years=(2020, 2021),
        scopes=("010101", "010101010101"),
    )
    args = producer_args(selection, role)
    args.update(
        scale="invented-direct-scale",
        coverage_key="invented-direct-coverage",
        classification="invented-direct-classification",
    )
    if role == "portal":
        args["currency"] = "invented-direct-currency"
        rows = [portal(currency="invented-direct-currency"), portal("DEU")]
        key = KEYS[0]
    else:
        args.update(
            currency="invented-direct-currency",
            flow_map={"M": "export", "X": "export"},
        )
        rows = [
            comtrade(
                role,
                reporter_code="X00" if role == "reporter" else "X01",
                partner_code="X01" if role == "reporter" else "X00",
                flow_code=code,
                classification="invented-direct-classification",
            )
            for code in ("M", "X")
        ]
        key = ("un_comtrade", role)
    if through_review:
        review = replace(
            reviewed_sources()[key],
            scale="invented-direct-scale",
            coverage_key="invented-direct-coverage",
            classification="invented-direct-classification",
            currency="invented-direct-currency",
            flow_map={"M": "export", "X": "export"},
        )
        bindings = te._source_bindings(key, rows, review, vars(selection))
    else:
        producer = te.portal_bindings if role == "portal" else te.comtrade_bindings
        bindings = producer(rows, **args)
    assert len(bindings) == 2
    for index, binding in enumerate(bindings):
        assert binding.scale == "invented-direct-scale"
        assert binding.coverage_key == "invented-direct-coverage"
        assert binding.classification == "invented-direct-classification"
        assert binding.currency == "invented-direct-currency"
        assert binding.flow == ("import" if role == "portal" else "export")
        if role != "portal":
            assert binding.native_flow == ("M", "X")[index]


def test_reviewed_source_requires_every_field():
    for field in fields(te.ReviewedSource):
        assert field.default is MISSING, field.name
        assert field.default_factory is MISSING, field.name


@pytest.mark.parametrize(
    "case,reason",
    [
        ("origin", "origin_not_attributed"),
        ("empty_origin", "origin_not_attributed"),
        ("empty_tariff_code", "portal_binding_outside_selection"),
        ("space_origin", "origin_not_attributed"),
        ("space_tariff_code", "portal_binding_outside_selection"),
        ("non_portal_source", "portal_binding_argument"),
        ("partners", "portal_binding_outside_selection"),
        ("years", "portal_binding_outside_selection"),
        ("scopes", "portal_binding_outside_selection"),
        *(
            (f, "portal_binding_argument")
            for f in (
                "scale",
                "coverage_key",
                "classification",
                "source_id",
                "evidence_sha256",
            )
        ),
    ],
)
def test_portal_binding_refusals(tmp_path, monkeypatch, case, reason):
    mapping, native = complete_native()
    selected = prepare(mapping, native)
    install_readers(monkeypatch, native)
    assert tr._materialize(tmp_path, selected, invented_policy())
    args = producer_args(selected, "portal")
    rows = native[KEYS[0]]
    assert te.portal_bindings(rows, **args) == selected.bindings[:2]
    if case == "origin":
        rows = [{**rows[0], "origin_iso3": None}, rows[1]]
    elif case == "empty_origin":
        rows = [{**rows[0], "origin_iso3": ""}, rows[1]]
        args["partners"] = (*args["partners"], "")
    elif case == "empty_tariff_code":
        rows = [{**rows[0], "tariff_code": ""}, rows[1]]
        args["scopes"] = (*args["scopes"], "")
    elif case == "space_origin":
        rows = [{**rows[0], "origin_iso3": " \t"}, rows[1]]
        args["partners"] = (*args["partners"], " \t")
    elif case == "space_tariff_code":
        rows = [{**rows[0], "tariff_code": " \t"}, rows[1]]
        args["scopes"] = (*args["scopes"], " \t")
    elif case == "non_portal_source":
        args["source_id"] = "un_comtrade"
    else:
        args[case] = () if case in {"partners", "years", "scopes"} else ""
    if case in {"origin", "empty_origin", "space_origin"}:
        result = te.portal_bindings(rows, **args)
        assert result == selected.bindings[1:2]
        assert result.exclusions == (
            tr.Exclusion("cus_imp_2025", "portal", "0", reason),
        )
        return
    with pytest.raises(ValueError, match=rf"\A{reason}\Z"):
        te.portal_bindings(rows, **args)


@pytest.mark.parametrize(
    "case,reason",
    [
        ("target", "comtrade_row_outside_target"),
        ("unselected", "comtrade_row_flow_not_selected"),
        ("unmapped", "comtrade_flow_unmapped"),
        ("invalid_flow", "comtrade_flow_unmapped"),
        ("country", "comtrade_country_unmapped"),
        ("null_country", "comtrade_country_unmapped"),
        ("empty_country", "comtrade_country_unmapped"),
        ("empty_product", "comtrade_binding_outside_selection"),
        ("null_product", "comtrade_binding_outside_selection"),
        ("space_country", "comtrade_country_unmapped"),
        ("space_product", "comtrade_binding_outside_selection"),
        ("revision", "comtrade_row_revision"),
        ("empty_revision", "comtrade_row_revision"),
        ("classification", "comtrade_row_classification"),
        *(
            (f, "comtrade_binding_outside_selection")
            for f in ("partners", "years", "scopes")
        ),
        *(
            (f, "comtrade_binding_argument")
            for f in ("role", "currency", "scale", "coverage_key", "evidence_sha256")
        ),
    ],
)
def test_comtrade_binding_refusals(tmp_path, monkeypatch, case, reason):
    mapping, native = complete_native()
    selected = prepare(mapping, native)
    install_readers(monkeypatch, native)
    assert tr._materialize(tmp_path, selected, invented_policy())
    args = producer_args(selected, "reporter")
    rows = native[KEYS[1]]
    assert te.comtrade_bindings(rows, **args) == selected.bindings[2:4]
    mutations = dict(
        target=("target_code", "X-missing"),
        unselected=("flow_map", {"M": None, "X": "import"}),
        unmapped=("flow_map", {"X": "import"}),
        invalid_flow=("flow_map", {"M": "invented-invalid"}),
        country=("country_iso3", {}),
        null_country=("country_iso3", {"X01": None}),
        revision=("hs_revision", "invented-other"),
        empty_revision=("hs_revision", ""),
    )
    key, value = mutations.get(
        case, (case, () if case in {"partners", "years", "scopes"} else "")
    )
    if case == "empty_country":
        args["country_iso3"] = {**args["country_iso3"], rows[0].partner_code: ""}
        args["partners"] = (*args["partners"], "")
    elif case == "empty_product":
        rows = (replace(rows[0], product_code=""), *rows[1:])
        args["scopes"] = (*args["scopes"], "")
    elif case == "null_product":
        rows = (replace(rows[0], product_code=None), *rows[1:])
        args["scopes"] = (*args["scopes"], None)
    elif case == "space_country":
        args["country_iso3"] = {**args["country_iso3"], rows[0].partner_code: " \t"}
        args["partners"] = (*args["partners"], " \t")
    elif case == "space_product":
        rows = (replace(rows[0], product_code=" \t"), *rows[1:])
        args["scopes"] = (*args["scopes"], " \t")
    else:
        args[key] = value
    with pytest.raises(ValueError, match=rf"\A{reason}\Z"):
        te.comtrade_bindings(rows, **args)


@pytest.mark.parametrize("missing", ["native", "reviewed"])
def test_missing_role_inventory_is_refused(missing):
    mapping, native = complete_native()
    reviewed = reviewed_sources()
    assert prepare(mapping, native, reviewed=reviewed)
    del (native if missing == "native" else reviewed)[("un_comtrade", "mirror")]
    with pytest.raises((KeyError, ValueError)) as caught:
        prepare(mapping, native, reviewed=reviewed)
    assert type(caught.value) is ValueError
    assert str(caught.value) == "expansion_roles"


def test_pending_before_adapter(tmp_path, monkeypatch):
    mapping, native = complete_native()
    selected = prepare(mapping, native)
    install_readers(monkeypatch, native)
    assert tr._materialize(tmp_path, selected, invented_policy())
    calls = []
    for name in (
        "portal_observations",
        "comtrade_observations",
        "baci_observations",
        "expand_directives",
    ):
        original = getattr(te, name)

        def spy(*a, _name=name, _original=original, **k):
            calls.append(_name)
            return _original(*a, **k)

        monkeypatch.setattr(te, name, spy)
    mapping["inputs"][1].update(pending_fetch=True, selected_hash="")
    with pytest.raises(ValueError, match=r"\Acomparison_input_pending_fetch\Z"):
        prepare(mapping, native)
    assert calls == []


@pytest.mark.parametrize(
    "plant,reason",
    [
        ("direction", "binding_direction"),
        ("index", "native_row_binding_missing"),
        ("missing", "native_row_binding_missing"),
        ("extra", "unused_binding"),
        ("repeat", "duplicate_binding"),
        ("policy", "comtrade_policy_required"),
    ],
)
def test_native_contract_refusals(tmp_path, monkeypatch, plant, reason):
    mapping, native = complete_native()
    selected = prepare(mapping, native)
    install_readers(monkeypatch, native)
    assert tr._materialize(tmp_path, selected, invented_policy())
    bindings = list(selected.bindings)
    if plant == "direction":
        bindings[2] = replace(bindings[2], target_code="X01", partner_code="X00")
    elif plant == "index":
        bindings[3] = replace(bindings[3], row_key="2")
    elif plant == "missing":
        del bindings[2]
    elif plant == "extra":
        bindings.append(replace(bindings[2], row_key="invented-extra"))
    elif plant == "repeat":
        bindings.append(bindings[2])
    with pytest.raises(ValueError, match=rf"\A{reason}\Z"):
        changed = Selection.from_mapping(
            asdict(replace(selected, bindings=tuple(bindings)))
        )
        tr.build_reconciliation(
            tmp_path,
            changed,
            comtrade_policy=None if plant == "policy" else invented_policy(),
        )


def test_scope_directive_leaf_contract():
    mapping, native = complete_native()
    assert prepare(mapping, native)
    mapping["scopes"] = ["TOTAL", "pending:all_present_hs2"]
    selected = prepare(mapping, native)
    assert selected.scopes == ("TOTAL", "01")
    assert all(b.chapter == "01" for b in selected.bindings)


def test_scope_directive_leaf_outside_chapter():
    mapping, native = complete_native()
    mapping["scopes"] = ["TOTAL", "02"]
    with pytest.raises(ValueError, match=r"\Aportal_binding_outside_selection\Z"):
        prepare(mapping, native)


@pytest.mark.parametrize("flow", ["import", "export"])
@given(
    st.lists(
        st.tuples(st.sampled_from(PARTNERS[:2]), st.integers(2020, 2021)), max_size=20
    )
)
@example([])
@example([("FRA", 2020), ("DEU", 2021), ("FRA", 2020)])
def test_producer_keys(flow, cells):
    mapping, native = complete_native()
    selected = prepare(mapping, native)
    codes = {"FRA": "X01", "DEU": "X02"}
    portal_rows = [{**portal(p), "period": str(y)} for p, y in cells]
    assembled = tuple(
        row
        for p, y in cells
        for row in (
            comtrade(partner_code=codes[p], period=str(y)),
            comtrade(
                "mirror",
                reporter_code=codes[p],
                partner_code="X00",
                period=str(y),
                flow_code="X",
            ),
        )
    )
    reporter_args = producer_args(selected, "reporter")
    mirror_args = producer_args(selected, "mirror")
    reporter_args["flow_map"] = mirror_args["flow_map"] = {"M": flow, "X": flow}
    bindings = (
        *te.portal_bindings(portal_rows, **producer_args(selected, "portal")),
        *te.comtrade_bindings(assembled, **reporter_args),
        *te.comtrade_bindings(assembled, **mirror_args),
    )
    baci = release(*(replace(trade(codes[p]), year=y) for p, y in cells))
    baci_args = producer_args(selected, "reporter")
    for key in ("role", "flow_map", "country_iso3", "hs_revision"):
        del baci_args[key]
    bindings = (*bindings, *te.baci_bindings(baci, flows=("import",), **baci_args))
    keys = [(b.source_id, b.role, b.row_key) for b in bindings]
    expected = {(s, r, str(i)) for s, r in KEYS for i in range(len(cells))}
    assert len(keys) == len(portal_rows) + len(assembled) + len(baci.trade)
    assert len(keys) == len(set(keys))
    assert set(keys) == expected
    for binding in bindings:
        assert binding.scale == "invented-scale"
        assert binding.coverage_key == "invented-coverage"
        assert (
            binding.currency
            == reviewed_sources()[(binding.source_id, binding.role)].currency
        )
        assert binding.classification == "HS"
        assert binding.flow == (
            flow if binding.role in {"reporter", "mirror"} else "import"
        )
        if binding.role in {"reporter", "mirror"}:
            assert binding.native_flow == ("M" if binding.role == "reporter" else "X")


@pytest.mark.parametrize("case", ["portal_null", "comtrade_null", "comtrade_none_flow"])
def test_binding_defences(tmp_path, monkeypatch, case):
    mapping, native = complete_native()
    selected = prepare(mapping, native)
    install_readers(monkeypatch, native)
    assert tr._materialize(tmp_path, selected, invented_policy())
    role = "portal" if case == "portal_null" else "reporter"
    args = producer_args(selected, role)
    rows = native[KEYS[0] if role == "portal" else KEYS[1]]
    if case == "portal_null":
        rows = [{**rows[0], "origin_iso3": None}, rows[1]]
        result = te.portal_bindings(rows, **args)
        assert result == selected.bindings[1:2]
        assert result.exclusions == (
            tr.Exclusion("cus_imp_2025", "portal", "0", "origin_not_attributed"),
        )
        return
    elif case == "comtrade_null":
        args["country_iso3"] = {"X01": None, "X02": "DEU"}
        reasons = "comtrade_country_unmapped|comtrade_binding_outside_selection"
    else:
        args["flow_map"] = {"M": None, "X": "import"}
        reasons = "comtrade_row_flow_not_selected|comtrade_flow_unmapped"
    with pytest.raises(ValueError, match=rf"\A({reasons})\Z"):
        (te.portal_bindings if role == "portal" else te.comtrade_bindings)(rows, **args)


def test_complete_year_absence(tmp_path, monkeypatch):
    mapping, native = complete_native()
    reviews = reviewed_sources()
    adapted = {
        key: te._source_observations(key, native[key], reviews[key], ("import",))[0]
        for key in KEYS
    }
    result = te.expand_directives(
        adapted,
        years=(2020, 2021),
        flows=("import",),
        reference_iso3=REFERENCE,
        chapter_shapes={
            (s, "H-test"): replace(SHAPE, leaf_length=12) if r == "portal" else SHAPE
            for s, r in KEYS
        },
    )
    assert result.partners_by_year == {
        ("import", 2020): frozenset({"FRA"}),
        ("import", 2021): frozenset({"DEU"}),
    }
    assert set(result.absent_cells) == {
        ("import", year, partner, source, role, "partner_absent_in_role")
        for year, partner in ((2020, "DEU"), (2021, "FRA"))
        for source, role in KEYS
    }
    selected = prepare(mapping, native)
    install_readers(monkeypatch, native)
    _, pairs = tr._outputs(tmp_path, selected, invented_policy())
    absent = [p for p in pairs if (p.year, p.partner) in {(2020, "DEU"), (2021, "FRA")}]
    assert absent
    assert all(p.left_input_id is None and p.right_input_id is None for p in absent)
    assert all("missing_side" in p.mismatch_codes for p in absent)


@given(st.lists(st.sampled_from(("FRA", "DEU", None, "", " \t")), max_size=20))
@example(["FRA", None, "", " \t", "DEU"])
@example([])
def test_portal_unattributed_mix(origins):
    mapping, native = complete_native()
    selected = prepare(mapping, native)
    args = producer_args(selected, "portal")
    rows = [portal(origin) for origin in origins]
    result = te.portal_bindings(rows, **args)
    attributed = [i for i, origin in enumerate(origins) if origin in PARTNERS]
    unattributed = [i for i, origin in enumerate(origins) if origin not in PARTNERS]
    assert tuple(result) == tuple(
        replace(selected.bindings[0], row_key=str(i), partner=origins[i])
        for i in attributed
    )
    assert result.exclusions == tuple(
        tr.Exclusion("cus_imp_2025", "portal", str(i), "origin_not_attributed")
        for i in unattributed
    )
    assert result.counts == (
        [
            dict(
                source_id="cus_imp_2025",
                role="portal",
                reason="origin_not_attributed",
                count=len(unattributed),
            )
        ]
        if unattributed
        else []
    )
    observations, counts = te.portal_observations(
        rows, source_id="cus_imp_2025", hs_revision="H-test"
    )
    assert [row.ordinal for row in observations] == attributed
    assert counts["origin_not_attributed"] == len(unattributed)
    assert sorted(
        [int(b.row_key) for b in result] + [int(e.row_key) for e in result.exclusions]
    ) == list(range(len(rows)))


def test_portal_unattributed_materialize(tmp_path, monkeypatch):
    mapping, native = complete_native()
    before = prepare(mapping, native)
    native[KEYS[0]].append(portal(None))
    selected = prepare(mapping, native)
    assert selected.bindings == before.bindings
    assert selected.exclusions == (
        tr.Exclusion("cus_imp_2025", "portal", "2", "origin_not_attributed"),
    )
    install_readers(monkeypatch, native)
    inputs = tr._materialize(tmp_path, selected, invented_policy())
    assert [(i.figure.source_id, i.figure.role, i.source_row_key) for i in inputs] == [
        (b.source_id, b.role, b.row_key) for b in before.bindings
    ]
    assert [i.native for i in inputs if i.figure.role == "portal"] == native[KEYS[0]][
        :2
    ]
    assert len(inputs) + len(selected.exclusions) == 9
    digest = tr.build_reconciliation(
        tmp_path, selected, comtrade_policy=invented_policy()
    )
    result = tr.read_reconciliation(tmp_path, digest, comtrade_policy=invented_policy())
    assert result.manifest["owner_report"]["excluded_counts"] == [
        dict(
            source_id="cus_imp_2025",
            role="portal",
            reason="origin_not_attributed",
            count=1,
        )
    ]


@pytest.mark.parametrize(
    "case", ["equal", "disagree", "observations_only", "bindings_only", "missing_count"]
)
def test_portal_unattributed_tally(monkeypatch, case):
    mapping, native = complete_native()
    native[KEYS[0]].append(portal(None))
    original_observations = te._source_observations
    original_bindings = te._source_bindings

    def observations(key, *args):
        rows, counts = original_observations(key, *args)
        if key == KEYS[0]:
            counts = dict(counts)
            if case == "disagree":
                counts["origin_not_attributed"] = 2
            elif case == "bindings_only":
                counts["origin_not_attributed"] = 0
            elif case == "missing_count":
                del counts["origin_not_attributed"]
        return rows, counts

    def bindings(key, *args, **kwargs):
        result = original_bindings(key, *args, **kwargs)
        if key == KEYS[0] and case == "observations_only":
            return te.BindingRows(result, ())
        return result

    monkeypatch.setattr(te, "_source_observations", observations)
    monkeypatch.setattr(te, "_source_bindings", bindings)
    if case == "equal":
        assert prepare(mapping, native).exclusions == (
            tr.Exclusion("cus_imp_2025", "portal", "2", "origin_not_attributed"),
        )
    else:
        with pytest.raises(ValueError, match=r"\Aportal_unattributed_tally\Z"):
            prepare(mapping, native)
