"""S3-T12 box 4: a stored public split reaches a fact unchanged.

Official nationality rows are read by the visitor-markets tool. The published
grid's sex category is read by the population reader. Catalogue refusal keeps
every other public sex or nationality breakdown on a tabulated subject.
"""

from __future__ import annotations

from typing import Literal

from product.tests.sector_fixture import (
    IDENTITY,
    fixed_rows,
    release_store,
    with_lineage,
)
from product.tests.test_public_context import AREA, RELEASE, context, pop_rows, square

from eii_core.calc.facts import NoData
from eii_core.facts import Fact, fact_id
from eii_product.api.release import _project_sources
from eii_product.assistant.catalogue.schema import (
    PUBLIC_BREAKDOWNS,
    SUBJECTS,
    Refusal,
    Slot,
)
from eii_product.assistant.catalogue.slots import (
    breakdown_refusal,
    mixed_breakdown_index,
)
from eii_product.store.protocol import ReleaseStore
from eii_product.tools.public_context import read_population_age_sex
from eii_product.tools.sector_facts import _read, sector_facts

_PATH = "claims[0].slots[0].breakdown"
_ACTIVITY = "SYN-restaurant"
_GROUP_A = "SYN-group-a"
_GROUP_B = "SYN-group-b"
_BREAKDOWN = "SYN-entry"
_PERIOD_A = "2024"
_PERIOD_B = "2025"
_TABLE = "pub_visitor_markets"
_TABLE_CODE = "SYN-visitors"
_LINEAGE = "lin_pub_visitor_markets"
_RETRIEVED = "2025-01-01"
_PUBLISHER = "SYN-publisher"
_LICENCE = "SYN-fixture-licence"
_TABULATED = frozenset({"municipality", "national", "sector"})
_GRID = "population_grid_people"
_OTHER_METRIC = "employee_count"
_STORED_SEX: Literal["female"] = "female"
_GRID_PERIOD = "2025"
_GRID_BAND = "20"
_REQUEST_GEOGRAPHY = "municipality:SYN-local"
_NATIONAL = {"kind": "national"}


def _visitor_rows() -> list[dict[str, object]]:
    """Two stored nationality groups, each with its own period."""
    return [
        dict(
            table_code=_TABLE_CODE,
            nationality_group=group,
            breakdown_key=_BREAKDOWN,
            period=period,
            indicator="arrivals",
            value=value,
            unit="persons",
            source_id="SYN-" + _TABLE,
        )
        for group, period, value in (
            (_GROUP_A, _PERIOD_A, 11),
            (_GROUP_B, _PERIOD_B, 13),
        )
    ]


def _release() -> dict[str, list[dict[str, object]]]:
    data = fixed_rows()
    data[_TABLE] = _visitor_rows()
    stored = with_lineage(data)
    for source in stored["source_registry"]:
        source["kind"] = "public_dataset"
        source["licence_basis"] = "dataset"
        source["terms_words"] = "INVENTED terms of this receipt"
        source["terms_read_on"] = "2026-04-05"
    return stored


def _arrivals(facts: list[Fact]) -> list[Fact]:
    return [fact for fact in facts if fact.lineage_ref == _LINEAGE]


def _qualifiers(group: str) -> dict[str, str]:
    return {
        "activity": _ACTIVITY,
        "breakdown_key": _BREAKDOWN,
        "indicator": "arrivals",
        "nationality_group": group,
        "table_code": _TABLE_CODE,
    }


def _call(store: ReleaseStore) -> list[Fact]:
    result = sector_facts(
        store,
        {
            "activity": _ACTIVITY,
            "topic": "visitor_markets",
            "geography": _REQUEST_GEOGRAPHY,
        },
    )
    facts = result["facts"]
    if not isinstance(facts, list):
        raise AssertionError("visitor facts missing")
    return facts


def test_visitor_period_is_the_stored_row() -> None:
    """The fact period is the stored row's period, on the table's geography."""
    with release_store(_release()) as store:
        arrivals = _arrivals(_call(store))
    assert sorted(fact.period for fact in arrivals) == [_PERIOD_A, _PERIOD_B]
    assert [fact.geography for fact in arrivals] == [_NATIONAL, _NATIONAL]
    assert {fact.provenance for fact in arrivals} == {"public"}


def test_visitor_nationality_category_is_stored() -> None:
    """Each stored nationality group and breakdown key is the fact's own."""
    with release_store(_release()) as store:
        arrivals = _arrivals(_call(store))
    assert len(arrivals) == len(_visitor_rows())
    seen: set[str] = set()
    for fact in arrivals:
        assert fact.geography == _NATIONAL
        assert fact.provenance == "public"
        assert fact.input_classes == ["public"]
        for group in (_GROUP_A, _GROUP_B):
            identity = fact_id(
                release_id=IDENTITY,
                metric_key="arrivals",
                geography=_NATIONAL,
                period=fact.period,
                qualifiers=_qualifiers(group),
            )
            if fact.fact_id == identity:
                seen.add(group)
    assert seen == {_GROUP_A, _GROUP_B}


def test_visitor_source_chain_keeps_retrieval_date() -> None:
    """The projected chain names the stored source and its retrieval date."""
    with release_store(_release()) as store:
        arrivals = _arrivals(_call(store))
        assert arrivals
        lines = _read(store, "lineage", lineage=arrivals[0].lineage_ref)
        sources = _read(
            store,
            "sources",
            sources=list(dict.fromkeys(row["source_id"] for row in lines)),
        )
    projected = _project_sources(sources)
    assert len(projected) == 1
    source = projected[0]
    assert source.publisher == _PUBLISHER
    assert source.datasetOrPage == "SYN-" + _TABLE
    assert source.licenceOrTerms == _LICENCE
    assert source.retrievalDate == _RETRIEVED


def test_grid_sex_category_is_the_stored_sex() -> None:
    """The grid fact keeps the stored sex, period and area geography."""
    result = read_population_age_sex(
        pop_rows(),
        area=square(0, 0, 1, 1),
        area_id=AREA,
        period=_GRID_PERIOD,
        sex=_STORED_SEX,
        age_band=_GRID_BAND,
        **context("pub_pop_agesex_grid"),
    )
    assert not isinstance(result, NoData)
    fact = result.fact
    assert fact.provenance == "public"
    assert fact.period == _GRID_PERIOD
    assert fact.geography == {"kind": "area_shape", "area_id": AREA}
    stored = fact_id(
        release_id=RELEASE,
        metric_key=_GRID,
        geography=fact.geography,
        period=fact.period,
        qualifiers={"sex": _STORED_SEX, "age_band": _GRID_BAND},
    )
    other = fact_id(
        release_id=RELEASE,
        metric_key=_GRID,
        geography=fact.geography,
        period=fact.period,
        qualifiers={"sex": "male", "age_band": _GRID_BAND},
    )
    assert fact.fact_id == stored
    assert fact.fact_id != other


def _public(subject: str, breakdown: str, metric: str) -> Refusal | None:
    return breakdown_refusal(subject, breakdown, ("public",), metric, _PATH)


def test_public_split_refused_off_its_tabulated_geography() -> None:
    """Sex and nationality stay on tabulated subjects; the grid sex is admitted."""
    refused = Refusal("BREAKDOWN", _PATH)
    assert _public("area", "sex", _OTHER_METRIC) == refused
    assert _public("area", "sex", _GRID) is None
    for breakdown in sorted(PUBLIC_BREAKDOWNS):
        assert _public("area", breakdown, _GRID) == (
            None if breakdown == "sex" else refused
        )
        for subject in sorted(SUBJECTS - _TABULATED - {"area"}):
            for metric in (_GRID, _OTHER_METRIC):
                assert _public(subject, breakdown, metric) == refused
        for subject in sorted(_TABULATED):
            for metric in (_GRID, _OTHER_METRIC):
                assert _public(subject, breakdown, metric) is None


def _slot(name: str, breakdown: str, provenance: tuple[str, ...]) -> Slot:
    return Slot(
        name,
        "arrivals",
        "count",
        "national",
        "calendar_year",
        provenance,
        breakdown,
    )


def test_split_beside_synthetic_or_simulated_is_refused() -> None:
    """mixed_breakdown_index returns the public split slot beside the other."""
    for breakdown in sorted(PUBLIC_BREAKDOWNS):
        for other in (("synthetic",), ("simulated",)):
            slots = (
                _slot("split", breakdown, ("public",)),
                _slot("beside", "none", other),
            )
            assert mixed_breakdown_index(slots) == 0
        alone = (
            _slot("split", breakdown, ("public",)),
            _slot("beside", "none", ("public",)),
        )
        assert mixed_breakdown_index(alone) is None


def test_arrivals_units_stay_unshown_beside_a_known_unit() -> None:
    data = _release()
    known = data[_TABLE][0]
    data[_TABLE] = [
        known,
        *(
            {**known, "table_code": code, "unit": "arrivals"}
            for code in ("arrivals_by_mode", "arrivals_by_region", "arrival_trends")
        ),
    ]
    with release_store(data) as store:
        arrivals = _arrivals(_call(store))
    assert len(arrivals) == 1
    assert arrivals[0].value == known["value"]
    assert arrivals[0].unit == "count"
    assert arrivals[0].period == known["period"]
    assert arrivals[0].fact_id == fact_id(
        release_id=IDENTITY,
        metric_key="arrivals",
        geography=_NATIONAL,
        period=_PERIOD_A,
        qualifiers=_qualifiers(_GROUP_A),
    )
