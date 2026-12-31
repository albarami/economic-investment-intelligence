"""T1-T10: municipality publications stay exact, complete and separate."""

import logging
import random
from collections.abc import Callable, Mapping
from dataclasses import replace
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

import pytest
from product.tests.market_reads_support import M1, M2, M3
from product.tests.residents_reads_support import (
    AGES,
    MUNICIPALITIES,
    TABLES,
    ResidentsStore,
    answer,
    entries,
    population_tables,
    values,
)
from product.tests.test_market_reads import mount_for
from pydantic import ValidationError

from eii_core.calc.residents_reads import age_entries, survey_entries
from eii_core.facts import Fact, validate_chain
from eii_product.api.results import PublicResult
from eii_product.tools.fact_builder import build_published
from eii_product.tools.public_context_tools import CARD_MODELS


def test_t1_hand_totals_shares_order_and_bars() -> None:
    assert "residents_sheet" in CARD_MODELS
    result = answer()
    assert result.payload is not None
    assert result.payload["period"] == "2025"
    years = entries(result, "country_year")
    assert [r["period"] for r in years] == [str(y) for y in range(2020, 2026)]
    assert values(result, years) == [600, 630, 660, 690, 720, 750]
    assert [r["bar"] for r in years] == [800, 840, 880, 920, 960, 1000]
    municipalities = entries(result, "municipality")
    assert [r["municipality_code"] for r in municipalities] == [M3, M2, M1]
    assert values(result, municipalities) == [350, 250, 150]
    assert [r["bar"] for r in municipalities] == [1000, 714, 429]
    ages = entries(result, "age")
    assert [r["age_group"] for r in ages] == list(AGES)
    assert [(r["from_age"], r["to_age"]) for r in ages] == [
        (0, 0),
        (1, 9),
        (10, 79),
        (80, None),
    ]
    assert values(result, ages) == [3, 6, 9, 462]
    assert values(result, ages, "share_fact_id") == [
        Decimal("0.6"),
        Decimal("1.3"),
        Decimal("1.9"),
        Decimal("96.3"),
    ]
    assert [r["bar"] for r in ages] == [6, 13, 19, 1000]
    one = answer(municipality_code=M1)
    assert values(one, entries(one, "year")) == [100, 110, 120, 130, 140, 150]
    assert [r["bar"] for r in entries(one, "year")] == [667, 733, 800, 867, 933, 1000]
    assert values(one, entries(one, "age"), "share_fact_id")[1] == Decimal("1.3")


def test_t2_generated_exact_sums_shares_and_monotone_bars() -> None:
    assert "residents_sheet" in CARD_MODELS
    rng = random.Random(26_122_026)
    for _ in range(12):
        tables = population_tables()
        for table in TABLES:
            for row in tables[table]:
                row["value"] = rng.randint(1, 99999)
        result = answer(ResidentsStore(tables))
        years = entries(result, "country_year")
        assert values(result, years) == [
            sum(r["value"] for r in tables[TABLES[0]] if r["period"] == str(y))
            for y in range(2020, 2026)
        ]
        ages = entries(result, "age")
        total = sum(values(result, ages))
        assert values(result, ages, "share_fact_id") == [
            (v * 100 / total).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
            for v in values(result, ages)
        ]
        for kind in ("country_year", "municipality", "age", "age_sex"):
            rows = entries(result, kind)
            ordered = sorted(
                zip(values(result, rows), [r["bar"] for r in rows], strict=True)
            )
            assert [bar for _, bar in ordered] == sorted(bar for _, bar in ordered)
            assert max(r["bar"] for r in rows) == 1000


def test_t2_fractional_rows_keep_exact_sums_and_shares_in_core() -> None:
    rng = random.Random(26_122_026)
    for _ in range(12):
        tables = population_tables()
        for table in TABLES:
            for row in tables[table]:
                row["value"] = Decimal(rng.randint(1, 99999)) / Decimal(10000)
        _, years = survey_entries(tables[TABLES[0]], MUNICIPALITIES, None)
        assert [r["value"] for r in years if r["kind"] == "country_year"] == [
            sum(r["value"] for r in tables[TABLES[0]] if r["period"] == str(y))
            for y in range(2020, 2026)
        ]
        _, ages = age_entries(tables[TABLES[1]], MUNICIPALITIES, sex=False)
        _, sexes = age_entries(tables[TABLES[2]], MUNICIPALITIES, sex=True)
        total = sum(r["value"] for r in ages)
        assert [r["share"] for r in ages] == [
            (r["value"] * 100 / total).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
            for r in ages
        ]
        for rows in (
            [r for r in years if r["kind"] == "country_year"],
            [r for r in years if r["kind"] == "municipality"],
            ages,
            sexes,
        ):
            ordered = sorted((r["value"], r["bar"]) for r in rows)
            assert [bar for _, bar in ordered] == sorted(bar for _, bar in ordered)
            assert max(r["bar"] for r in rows) == 1000


def test_t3_missing_municipality_and_year_are_visible() -> None:
    assert "residents_sheet" in CARD_MODELS
    tables = population_tables()
    tables[TABLES[0]] = [
        r
        for r in tables[TABLES[0]]
        if (r["municipality_code"], r["period"]) != (M2, "2022")
    ]
    for result, kind, reason in (
        (answer(ResidentsStore(tables)), "country_year", "period_incomplete"),
        (answer(ResidentsStore(tables), municipality_code=M2), "year", "not_published"),
    ):
        rows = entries(result, kind)
        assert [r["period"] for r in rows] == [str(y) for y in range(2020, 2026)]
        missing = rows[2]
        assert missing["status"] == "NO_DATA"
        assert missing["reason_key"] == reason
        assert "fact_id" not in missing and "bar" not in missing


def test_t4_newest_complete_age_year() -> None:
    assert "residents_sheet" in CARD_MODELS
    tables = population_tables()
    tables[TABLES[1]] = [
        r
        for r in tables[TABLES[1]]
        if (r["municipality_code"], r["period"], r["age_group"]) != (M2, "2024", "0")
    ]
    result = answer(ResidentsStore(tables))
    assert result.payload is not None
    assert result.payload["age_period"] == "2023"
    assert {r["period"] for r in entries(result, "age")} == {"2023"}
    local = answer(ResidentsStore(tables), municipality_code=M1)
    assert local.payload is not None and local.payload["age_period"] == "2024"


@pytest.mark.parametrize(
    "groups",
    [
        ("unknown", "1 - 9", "10 - 79", "80 +"),
        ("0 - 2", "1 - 9", "10 - 79", "80 +"),
        ("0", "2 - 9", "10 - 79", "80 +"),
        ("1", "2 - 9", "10 - 79", "80 +"),
        ("0", "1 - 9", "10 - 79", "80 - 90"),
    ],
)
@pytest.mark.parametrize("table,kind", [(TABLES[1], "age"), (TABLES[2], "age_sex")])
def test_t5_invalid_age_partition_withholds_only_its_part(
    groups: tuple[str, ...], table: str, kind: str
) -> None:
    assert "residents_sheet" in CARD_MODELS
    tables = population_tables()
    replacement = dict(zip(AGES, groups, strict=True))
    tables[table] = [
        dict(r, age_group=replacement[r["age_group"]]) for r in tables[table]
    ]
    result = answer(ResidentsStore(tables))
    assert entries(result, kind) == [
        {"kind": kind, "status": "NO_DATA", "reason_key": "age_groups_unknown"}
    ]
    assert all(r["status"] == "OK" for r in entries(result, "country_year"))


def test_t6_publications_and_employed_are_never_mixed() -> None:
    assert "residents_sheet" in CARD_MODELS
    tables = population_tables()
    for table in TABLES:
        tables[table] += [
            dict(r, indicator="employed", value=999999) for r in tables[table]
        ]
    result = answer(ResidentsStore(tables))
    assert values(result, entries(result, "country_year"))[-1] == 750
    assert sum(values(result, entries(result, "age"))) == 480
    assert sum(values(result, entries(result, "age_sex"))) == 240
    assert values(result, entries(result, "age"), "share_fact_id")[1] == Decimal("1.3")


def test_t7_every_fact_chain_qualifiers_caveats_and_prepare_card() -> None:
    assert "residents_sheet" in CARD_MODELS
    store = ResidentsStore()
    for result in (answer(store), answer(store, municipality_code=M1)):
        mount = mount_for(store)
        mount.prepare_card(result)()
        assert result.payload is not None
        for entry in entries(result):
            for key in ("fact_id", "share_fact_id"):
                if key not in entry:
                    continue
                fact, binding = mount.emitted[entry[key]]
                table = (
                    TABLES[2]
                    if entry["kind"] == "age_sex"
                    else TABLES[1]
                    if entry["kind"] == "age"
                    else TABLES[0]
                )
                assert fact.lineage_ref == "lin_" + table
                assert (
                    validate_chain(
                        fact.lineage_ref,
                        store.tables["fact_lineage"],
                        store.tables["source_registry"],
                    )
                    is None
                )
                assert fact.period == entry["period"]
                assert binding.qualifiers["period"] == entry["period"]
                if "age_group" in entry:
                    assert binding.qualifiers["age_group"] == entry["age_group"]
                assert ("sex" in binding.qualifiers) == (entry["kind"] == "age_sex")
                if "municipality_code" in entry or result.payload["municipality_code"]:
                    assert "whole_municipality" in fact.caveat_keys
                    code = (
                        result.payload["municipality_code"]
                        or entry["municipality_code"]
                    )
                    assert isinstance(code, str)
                    assert fact.geography["public_code"] == "municipality:" + code
                if (
                    entry["kind"] == "country_year"
                    or entry["kind"] == "age"
                    or key == "share_fact_id"
                ):
                    assert "calculated" in fact.caveat_keys
                assert fact.input_classes == ["public"]
    for table, kind in zip(TABLES, ("country_year", "age", "age_sex"), strict=True):
        cut = ResidentsStore()
        cut.tables["source_registry"] = [
            r
            for r in cut.tables["source_registry"]
            if r["source_id"]
            != {
                TABLES[0]: "SYN-pop-survey",
                TABLES[1]: "SYN-pop-age",
                TABLES[2]: "SYN-pop-sex",
            }[table]
        ]
        result = answer(cut)
        assert all(r["reason_key"] == "chain_refused" for r in entries(result, kind))


@pytest.mark.parametrize("missing", [TABLES[:1], TABLES[1:2], TABLES[2:], TABLES])
def test_t8_missing_tables_stay_independent(missing: tuple[str, ...]) -> None:
    assert "residents_sheet" in CARD_MODELS
    store = ResidentsStore()
    store.tables["release_manifest"] = [
        r for r in store.tables["release_manifest"] if r["table_name"] not in missing
    ]
    result = answer(store)
    assert result.status == ("NO_DATA" if len(missing) == 3 else "OK")
    if len(missing) == 3:
        assert result.reason == "missing_input"
    else:
        for table, kind in zip(TABLES, ("country_year", "age", "age_sex"), strict=True):
            rows = entries(result, kind)
            if table in missing:
                assert rows == [
                    {"kind": kind, "status": "NO_DATA", "reason_key": "missing_input"}
                ]
            else:
                assert all(r["status"] == "OK" for r in rows)


def test_t8_refusals_are_closed_and_never_echo(
    caplog: pytest.LogCaptureFixture,
) -> None:
    assert "residents_sheet" in CARD_MODELS
    caplog.set_level(logging.DEBUG)
    args: Mapping[str, object]
    for args in (
        {"municipality_code": "SYN-absent"},
        {"district": "SYN-district"},
        {"radius": 123},
        {"area_id": "SYN-area"},
        {"period": "2020"},
        {"municipality_code": 12},
        {"municipality_code": ""},
    ):
        with pytest.raises(ValueError, match=r"^INVALID_ARGUMENT$") as caught:
            try:
                answer(None, **args)
            except ValidationError:
                raise ValueError("INVALID_ARGUMENT") from None
        assert all(
            str(v) not in str(caught.value) + caplog.text
            for v in args.values()
            if v != ""
        )


def test_t10_sex_year_completeness_and_own_values() -> None:
    assert "residents_sheet" in CARD_MODELS
    store = ResidentsStore()
    result = answer(store)
    assert result.payload is not None
    assert result.payload["sex_period"] == "2023"
    rows = entries(result, "age_sex")
    assert [(r["age_group"], r["sex"]) for r in rows] == [
        (age, sex) for age in AGES for sex in ("female", "male")
    ]
    assert values(result, rows) == [21, 39, 21, 39, 21, 39, 21, 39]
    assert [r["bar"] for r in rows] == [538, 1000, 538, 1000, 538, 1000, 538, 1000]
    store.tables[TABLES[2]] = [
        r
        for r in store.tables[TABLES[2]]
        if (r["period"], r["municipality_code"], r["age_group"], r["sex"])
        != ("2023", M2, "0", "female")
    ]
    result = answer(store)
    assert result.payload is not None
    assert result.payload["sex_period"] == "2022"
    assert {r["period"] for r in entries(result, "age_sex")} == {"2022"}
    local = answer(store, municipality_code=M1)
    assert local.payload is not None and local.payload["sex_period"] == "2023"
    store.tables[TABLES[2]][0]["sex"] = "SYN-third"
    assert entries(answer(store), "age_sex") == [
        {"kind": "age_sex", "status": "NO_DATA", "reason_key": "table_form_unknown"}
    ]


@pytest.mark.parametrize(
    "field,bad",
    [
        ("value", True),
        ("value", -1),
        ("value", Decimal("Infinity")),
        ("value", "7"),
        ("unit", "households"),
        ("period", "bad-year"),
    ],
)
@pytest.mark.parametrize(
    "table,kind", tuple(zip(TABLES, ("country_year", "age", "age_sex"), strict=True))
)
def test_t8_bad_table_field_refuses_only_its_publication(
    table: str, kind: str, field: str, bad: object
) -> None:
    assert "residents_sheet" in CARD_MODELS
    tables = population_tables()
    tables[table][0][field] = bad
    result = answer(ResidentsStore(tables))
    assert entries(result, kind) == [
        {"kind": kind, "status": "NO_DATA", "reason_key": "table_form_unknown"}
    ]
    assert result.status == "OK"


@pytest.mark.parametrize(
    "table,kind", tuple(zip(TABLES, ("country_year", "age", "age_sex"), strict=True))
)
def test_t8_duplicates_empty_rows_and_missing_lineage(table: str, kind: str) -> None:
    assert "residents_sheet" in CARD_MODELS
    store = ResidentsStore()
    store.tables[table].append(dict(store.tables[table][0]))
    assert entries(answer(store), kind) == [
        {"kind": kind, "status": "NO_DATA", "reason_key": "table_form_unknown"}
    ]
    store = ResidentsStore()
    store.tables[table] = []
    assert entries(answer(store), kind) == [
        {"kind": kind, "status": "NO_DATA", "reason_key": "missing_input"}
    ]
    store = ResidentsStore()
    store.tables["fact_lineage"] = [
        r for r in store.tables["fact_lineage"] if r["table_name"] != table
    ]
    assert all(r["reason_key"] == "chain_refused" for r in entries(answer(store), kind))


def test_t8_no_complete_age_year_and_zero_denominator_are_not_filled() -> None:
    assert "residents_sheet" in CARD_MODELS
    store = ResidentsStore()
    store.tables[TABLES[1]] = [
        r for r in store.tables[TABLES[1]] if r["municipality_code"] != M2
    ]
    assert entries(answer(store), "age") == [
        {"kind": "age", "status": "NO_DATA", "reason_key": "period_incomplete"}
    ]
    store = ResidentsStore()
    store.tables[TABLES[1]] = [dict(r, value=0) for r in store.tables[TABLES[1]]]
    assert entries(answer(store), "age") == [
        {"kind": "age", "status": "NO_DATA", "reason_key": "not_published"}
    ]


def _without_share(**kw: Any) -> Fact | None:
    return None if kw["metric_key"] == "residents_share" else build_published(**kw)


def test_t7_existing_count_contract_and_partial_fact_failure_stay_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert "residents_sheet" in CARD_MODELS
    store = ResidentsStore()
    store.tables[TABLES[0]][0]["value"] = Decimal("0.25")
    assert entries(answer(store), "country_year")[0]["reason_key"] == "chain_refused"
    from eii_product.tools import residents_reads

    monkeypatch.setattr(residents_reads, "build_published", _without_share)
    result = answer()
    assert all(r["reason_key"] == "chain_refused" for r in entries(result, "age"))
    assert all(f.lineage_ref != "lin_" + TABLES[1] for f in result.facts)


def test_t7_orphan_fact_cannot_be_admitted() -> None:
    assert "residents_sheet" in CARD_MODELS
    from dataclasses import replace

    from eii_product.tools.residents_reads import card_bindings

    result = answer()
    try:
        with pytest.raises(ValueError, match=r"^chain_refused$"):
            card_bindings(replace(result, payload={"entries": []}))
    except TypeError as error:
        raise AssertionError("An orphan fact requires chain_refused") from error


def test_t8_direct_runner_validates_extra_fields_types_and_unknown_code(
    caplog: pytest.LogCaptureFixture,
) -> None:
    assert "residents_sheet" in CARD_MODELS
    from eii_product.tools.residents_reads import run_residents

    caplog.set_level(logging.DEBUG)
    args: Mapping[str, object]
    for args in (
        {"zone_code": "SYN-zone"},
        {"point": [1, 2]},
        {"minutes": 10},
        {"municipality_code": None},
        {"municipality_code": True},
        {"municipality_code": []},
        {"municipality_code": {}},
        {"municipality_code": "SYN-absent"},
    ):
        with pytest.raises(ValueError, match=r"^INVALID_ARGUMENT$") as caught:
            run_residents(ResidentsStore(), args)
        assert str(caught.value) == "INVALID_ARGUMENT"
    assert "SYN-absent" not in caplog.text


def test_t3_latest_survey_incomplete_and_tie_order() -> None:
    assert "residents_sheet" in CARD_MODELS
    store = ResidentsStore()
    store.tables[TABLES[0]] = [
        r
        for r in store.tables[TABLES[0]]
        if (r["municipality_code"], r["period"]) != (M3, "2025")
    ]
    for row in store.tables[TABLES[0]]:
        if row["period"] == "2024":
            row["value"] = 10
    result = answer(store)
    assert result.payload is not None
    assert result.payload["period"] == "2024"
    assert entries(result, "country_year")[-1]["reason_key"] == "period_incomplete"
    assert [r["municipality_code"] for r in entries(result, "municipality")] == [
        M1,
        M2,
        M3,
    ]


def test_t7_partial_fact_and_missing_lineage_are_closed_results(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert "residents_sheet" in CARD_MODELS
    from eii_product.tools import residents_reads

    store = ResidentsStore()
    store.tables["fact_lineage"] = [
        r for r in store.tables["fact_lineage"] if r["table_name"] != TABLES[1]
    ]
    try:
        missing = answer(store)
    except ValueError as error:
        raise AssertionError(
            "Missing lineage requires a chain_refused entry"
        ) from error
    assert all(r["reason_key"] == "chain_refused" for r in entries(missing, "age"))
    monkeypatch.setattr(residents_reads, "build_published", _without_share)
    try:
        result = answer()
    except IndexError as error:
        raise AssertionError(
            "A partial fact pair requires a chain_refused entry"
        ) from error
    assert all(r["reason_key"] == "chain_refused" for r in entries(result, "age"))


def test_t8_all_tables_absent_is_the_market_missing_envelope() -> None:
    assert "residents_sheet" in CARD_MODELS
    store = ResidentsStore()
    store.tables["release_manifest"] = [
        r for r in store.tables["release_manifest"] if r["table_name"] not in TABLES
    ]
    result = answer(store)
    assert result.status == "NO_DATA"
    assert result.reason == "missing_input"
    assert result.payload == {
        "entries": [{"status": "NO_DATA", "reason_key": "missing_input"}]
    }


def test_t7_no_unpaired_age_fact_can_leave(monkeypatch: pytest.MonkeyPatch) -> None:
    assert "residents_sheet" in CARD_MODELS
    from eii_product.tools import residents_reads

    monkeypatch.setattr(residents_reads, "build_published", _without_share)
    try:
        result = answer()
    except IndexError as error:
        raise AssertionError(
            "A partial fact pair requires NO_DATA/chain_refused"
        ) from error
    assert all(r["reason_key"] == "chain_refused" for r in entries(result, "age"))
    assert all(f.lineage_ref != "lin_" + TABLES[1] for f in result.facts)


def test_t8_empty_code_has_two_independent_refusals() -> None:
    assert "residents_sheet" in CARD_MODELS
    from eii_product.tools.residents_reads import run_residents

    with pytest.raises(ValueError, match=r"^INVALID_ARGUMENT$"):
        run_residents(ResidentsStore(), {"municipality_code": ""})


def _foreign(
    tables: dict[str, list[dict[str, Any]]], chosen: Callable[[dict[str, Any]], bool]
) -> ResidentsStore:
    """The rows that `chosen` names stand under the source of the age table."""
    tables[TABLES[0]] = [
        dict(r, source_id="SYN-pop-age") if chosen(r) else r for r in tables[TABLES[0]]
    ]
    return ResidentsStore(tables)


def _refused_survey(result: PublicResult) -> None:
    rows = [r for r in entries(result) if r["kind"] not in ("age", "age_sex")]
    assert rows
    assert {(r["status"], r.get("reason_key")) for r in rows} == {
        ("NO_DATA", "source_missing")
    }
    assert not any("bar" in r or "fact_id" in r for r in rows)
    assert all(f.lineage_ref != "lin_" + TABLES[0] for f in result.facts)
    assert all(r["status"] == "OK" for r in entries(result, "age"))
    assert all(r["status"] == "OK" for r in entries(result, "age_sex"))


@pytest.mark.parametrize("args", [{}, {"municipality_code": M1}])
def test_t7_a_survey_under_another_registered_source_is_withheld(
    args: dict[str, str],
) -> None:
    store = _foreign(population_tables(), lambda row: True)
    assert "SYN-pop-age" in {r["source_id"] for r in store.tables["source_registry"]}
    result = answer(store, **args)
    _refused_survey(result)
    mount_for(store).prepare_card(result)()


def test_t7_one_row_of_another_source_withholds_what_it_enters() -> None:
    def row(r: dict[str, Any]) -> bool:
        return (r["municipality_code"], r["period"]) == (M2, "2021")

    for args in ({}, {"municipality_code": M2}):
        result = answer(_foreign(population_tables(), row), **args)
        for entry in entries(result):
            if entry["kind"] in ("country_year", "year") and entry["period"] == "2021":
                assert (entry["status"], entry.get("reason_key")) == (
                    "NO_DATA",
                    "source_missing",
                )
                assert not {"bar", "fact_id", "share_fact_id"} & entry.keys()
            else:
                assert entry["status"] == "OK"
        refused_ids = {
            f.fact_id
            for f in result.facts
            if f.lineage_ref == "lin_" + TABLES[0] and f.period == "2021"
        }
        assert refused_ids == set()
    other = answer(_foreign(population_tables(), row), municipality_code=M1)
    assert all(r["status"] == "OK" for r in entries(other))


@pytest.mark.parametrize("key", ["fact_id", "share_fact_id"])
@pytest.mark.parametrize("wrong", [TABLES[0], TABLES[2]])
def test_t7_the_admission_refuses_the_lineage_of_another_publication(
    key: str, wrong: str
) -> None:
    store = ResidentsStore()
    result = answer(store)
    chosen = entries(result, "age")[1][key]
    moved = replace(
        result,
        facts=tuple(
            f.model_copy(update={"lineage_ref": "lin_" + wrong})
            if f.fact_id == chosen
            else f
            for f in result.facts
        ),
    )
    mount = mount_for(store)
    with pytest.raises(ValueError, match=r"^chain_refused$"):
        mount.prepare_card(moved)
    assert mount.emitted == {}
    mount.prepare_card(result)()
    assert chosen in mount.emitted


def _since(store: ResidentsStore, **args: object) -> tuple[object, object]:
    payload = answer(store, **args).payload
    assert payload is not None
    return payload["age_since"], payload["sex_since"]


def test_t11_a_repeated_count_names_its_first_year_until_one_cell_changes() -> None:
    # The invented tables repeat 2023 as 2024 by age, and 2022 as 2023 by sex.
    store = ResidentsStore()
    assert _since(store) == ("2023", "2022")
    assert _since(store, municipality_code=M1) == ("2023", "2022")
    for table, period in ((TABLES[1], "2024"), (TABLES[2], "2023")):
        cell = next(
            row
            for row in store.tables[table]
            if row["period"] == period and row["municipality_code"] == M2
        )
        cell["value"] += 1
    assert _since(store) == ("", "")
    assert _since(store, municipality_code=M2) == ("", "")
    assert _since(store, municipality_code=M1) == ("2023", "2022")


def test_t11_no_shown_year_has_no_first_year() -> None:
    store = ResidentsStore()
    for row in store.tables[TABLES[1]]:
        row["unit"] = "SYN-other"
    del store.tables[TABLES[2]]
    store.tables["release_manifest"] = [
        row
        for row in store.tables["release_manifest"]
        if row["table_name"] != TABLES[2]
    ]
    result = answer(store)
    assert result.payload is not None
    assert result.payload["age_period"] == result.payload["sex_period"] == ""
    assert _since(store) == ("", "")
