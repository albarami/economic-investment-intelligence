"""Pure BACI observations and complete, caller-reviewed native row bindings."""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping, Sequence, Set
from dataclasses import asdict, dataclass
from types import MappingProxyType
from typing import Any, cast

from eii_custodian.publicdata.baci import contracts as baci_contracts
from eii_custodian.publicdata.benchmarks.config import digest_ok, require
from eii_custodian.publicdata.comtrade.parse import MEASURE_QUANTITY, TradeRow
from eii_custodian.publicdata.fetch.receipts import sha256_hex
from eii_custodian.publicdata.trade_reconciliation import (
    SOURCES,
    Binding,
    Exclusion,
    Selection,
)

COUNT_NAMES = frozenset(
    {
        "outside_target",
        "flow_not_selected",
        "measure_not_selected",
        "origin_not_attributed",
        "published_aggregate",
        "partner_not_selected",
        "year_not_selected",
    }
)


@dataclass(frozen=True)
class Observation:
    source_id: str
    role: str
    ordinal: int
    year: int
    flow: str
    partner_iso3: str
    product_code: str | None
    hs_revision: str


def _counts(**values: int) -> Mapping[str, int]:
    require(set(values) <= COUNT_NAMES, "activation_product")
    return MappingProxyType(dict(sorted(values.items())))


def baci_observations(
    release: baci_contracts.Release, *, target_code: str, flows: Sequence[str]
) -> tuple[tuple[Observation, ...], Mapping[str, int]]:
    countries = {row.country_code: row.iso3 for row in release.country}
    require(target_code in countries, "activation_country")
    require(set(flows) <= {"import", "export"}, "activation_flow")
    output = []
    outside = 0
    for ordinal, row in enumerate(release.trade):
        matched = False
        for flow in flows:
            endpoint, partner = (
                (row.importer_code, row.exporter_code)
                if flow == "import"
                else (row.exporter_code, row.importer_code)
            )
            if endpoint != target_code:
                continue
            matched = True
            iso3 = countries.get(partner)
            require(iso3 is not None, "activation_country")
            output.append(
                Observation(
                    row.source_id,
                    "baci",
                    ordinal,
                    row.year,
                    flow,
                    str(iso3),
                    row.hs_code,
                    row.hs_revision,
                )
            )
        if not matched:
            outside += 1
    return tuple(output), _counts(
        outside_target=outside, flow_not_selected=0, origin_not_attributed=0
    )


class BindingRows(tuple[Binding, ...]):
    """Tuple-compatible bindings with a retained, typed exclusion ledger."""

    exclusions: tuple[Exclusion, ...]

    def __new__(
        cls, bindings: Iterable[Binding], exclusions: Iterable[Exclusion]
    ) -> BindingRows:
        result = super().__new__(cls, bindings)
        result.exclusions = tuple(exclusions)
        return result

    @property
    def counts(self) -> list[dict[str, Any]]:
        from eii_custodian.publicdata.trade_reconciliation import exclusion_counts

        return exclusion_counts(self.exclusions)


def _row_selection(
    source: str,
    role: str,
    ordinal: int,
    flow: str,
    partner: str,
    year: int,
    code: str,
    *,
    partners: Sequence[str],
    years: Sequence[int],
    scopes: Sequence[str],
    shape: ChapterShape | None,
    partners_by_year: Mapping[PeriodKey, frozenset[str]] | None,
) -> tuple[str, Exclusion | None]:
    chapter = _chapter(code, shape) if shape is not None else ""
    reason = (
        "published_aggregate"
        if shape is not None and chapter is None
        else "partner_not_selected"
        if partner not in partners
        or (
            partners_by_year is not None
            and year in years
            and partner not in partners_by_year.get((flow, year), frozenset())
        )
        else "year_not_selected"
        if year not in years
        else ""
    )
    if reason:
        return "", Exclusion(source, role, str(ordinal), reason)
    require(
        code in scopes or (bool(chapter) and chapter in scopes),
        f"{role if role in {'portal', 'baci'} else 'comtrade'}_binding_outside_selection",
    )
    return (
        (chapter or "")
        if code not in scopes or "TOTAL" in scopes or chapter in scopes
        else ""
    ), None


def baci_bindings(
    release: baci_contracts.Release,
    *,
    target_code: str,
    flows: Sequence[str],
    partners: Sequence[str],
    scopes: Sequence[str],
    years: Sequence[int],
    currency: str,
    scale: str,
    coverage_key: str,
    classification: str,
    evidence_sha256: str,
    chapter_shape: ChapterShape | None = None,
    partners_by_year: Mapping[PeriodKey, frozenset[str]] | None = None,
) -> BindingRows:
    """Bind every native row or refuse; classification and scale are caller-supplied."""
    require(
        bool(currency)
        and bool(scale)
        and bool(coverage_key)
        and bool(classification)
        and set(flows) <= {"import", "export"}
        and digest_ok(evidence_sha256),
        "baci_binding_argument",
    )
    countries = {row.country_code: row.iso3 for row in release.country}
    require(target_code in countries, "baci_target_not_in_dictionary")
    require(
        bool(partners) and bool(years) and bool(scopes),
        "baci_binding_outside_selection",
    )
    output = []
    exclusions = []
    for ordinal, row in enumerate(release.trade):
        matched = [
            flow
            for flow in flows
            if (row.importer_code if flow == "import" else row.exporter_code)
            == target_code
        ]
        require(
            target_code in {row.exporter_code, row.importer_code},
            "baci_row_outside_target",
        )
        if not matched:
            require(
                row.exporter_code in countries and row.importer_code in countries,
                "baci_partner_not_in_dictionary",
            )
            exclusions.append(
                Exclusion("cepii_baci", "baci", str(ordinal), "flow_not_selected")
            )
            continue
        require(len(matched) <= 1, "baci_row_ambiguous_flow")
        for flow in matched:
            partner_code = row.exporter_code if flow == "import" else row.importer_code
            require(partner_code in countries, "baci_partner_not_in_dictionary")
            partner = countries.get(partner_code)
            require(partner is not None, "baci_binding_outside_selection")
            assert partner is not None
            chapter, excluded = _row_selection(
                "cepii_baci",
                "baci",
                ordinal,
                flow,
                partner,
                row.year,
                row.hs_code,
                partners=partners,
                years=years,
                scopes=scopes,
                shape=chapter_shape,
                partners_by_year=partners_by_year,
            )
            if excluded is not None:
                exclusions.append(excluded)
                continue
            output.append(
                Binding(
                    source_id="cepii_baci",
                    role="baci",
                    row_key=str(ordinal),
                    partner=str(partner),
                    flow=flow,
                    year=row.year,
                    product_scope=row.hs_code,
                    coverage_key=coverage_key,
                    currency=currency,
                    scale=scale,
                    hs_revision=row.hs_revision,
                    classification=classification,
                    evidence_sha256=evidence_sha256,
                    target_code=target_code,
                    partner_code=partner_code,
                    native_flow=flow,
                    chapter=chapter,
                    leaf_length=chapter_shape.leaf_length
                    if chapter and chapter_shape is not None
                    else 0,
                    chapter_length=chapter_shape.chapter_length
                    if chapter and chapter_shape is not None
                    else 0,
                )
            )
    return BindingRows(output, exclusions)


RoleKey = tuple[str, str]
PeriodKey = tuple[str, int]
InventoryKey = tuple[str, str, str, int]
AbsentCell = tuple[str, int, str, str, str, str]


@dataclass(frozen=True)
class ChapterShape:
    leaf_length: int
    chapter_length: int
    aggregate_lengths: frozenset[int]
    total_codes: frozenset[str]


@dataclass(frozen=True)
class Expansion:
    partners_by_year: Mapping[PeriodKey, frozenset[str]]
    partner_union: tuple[str, ...]
    inventories: Mapping[InventoryKey, frozenset[str]]
    chapter_union: tuple[str, ...]
    scopes: tuple[str, ...]
    absent_cells: tuple[AbsentCell, ...]
    counts: Mapping[RoleKey, Mapping[str, int]]


def _year(period: object) -> int:
    require(
        isinstance(period, str)
        and len(period[:4]) == 4
        and all(c in "0123456789" for c in period[:4]),
        "activation_product",
    )
    return int(str(period)[:4])


def comtrade_observations(
    rows: Iterable[TradeRow],
    *,
    role: str,
    target_code: str,
    flow_map: Mapping[str, str | None],
    country_iso3: Mapping[str, str | None],
) -> tuple[tuple[Observation, ...], Mapping[str, int]]:
    require(role in {"reporter", "mirror"}, "activation_flow")
    output = []
    outside = unselected = 0
    for ordinal, row in enumerate(rows):
        require(row.series_role == role, "activation_flow")
        require(row.flow_code in flow_map, "activation_flow")
        flow = flow_map.get(row.flow_code)
        if flow is None:
            unselected += 1
            continue
        require(flow in {"import", "export"}, "activation_flow")
        endpoint, partner = (
            (row.reporter_code, row.partner_code)
            if role == "reporter"
            else (row.partner_code, row.reporter_code)
        )
        if endpoint != target_code:
            outside += 1
            continue
        iso3 = country_iso3.get(partner)
        require(iso3 is not None, "activation_country")
        output.append(
            Observation(
                row.source_id,
                role,
                ordinal,
                _year(row.period),
                flow,
                str(iso3),
                row.product_code,
                row.classification_revision,
            )
        )
    return tuple(output), _counts(
        outside_target=outside, flow_not_selected=unselected, origin_not_attributed=0
    )


def portal_observations(
    rows: Iterable[Mapping[str, object]],
    *,
    source_id: str,
    hs_revision: str,
) -> tuple[tuple[Observation, ...], Mapping[str, int]]:
    require(bool(hs_revision), "activation_product")
    output = []
    unattributed = 0
    for ordinal, row in enumerate(rows):
        iso3 = row["origin_iso3"]
        if iso3 is None or str(iso3).strip() == "":
            unattributed += 1
            continue
        output.append(
            Observation(
                source_id,
                "portal",
                ordinal,
                _year(row["period"]),
                "import",
                str(iso3),
                cast(str | None, row["tariff_code"]),
                hs_revision,
            )
        )
    return tuple(output), _counts(
        outside_target=0, flow_not_selected=0, origin_not_attributed=unattributed
    )


def _chapter(code: str | None, shape: ChapterShape | None) -> str | None:
    require(shape is not None and isinstance(code, str), "activation_product")
    assert shape is not None and isinstance(code, str)
    if code in shape.total_codes or (
        code.isascii() and code.isdigit() and len(code) in shape.aggregate_lengths
    ):
        return None
    require(
        code.isascii()
        and code.isdigit()
        and len(code) == shape.leaf_length
        and 0 < shape.chapter_length <= shape.leaf_length,
        "activation_product",
    )
    return code[: shape.chapter_length]


def expand_directives(
    observations: Mapping[RoleKey, Iterable[Observation]],
    *,
    years: Sequence[int],
    flows: Sequence[str],
    reference_iso3: Set[str],
    chapter_shapes: Mapping[tuple[str, str], ChapterShape],
    counts: Mapping[RoleKey, Mapping[str, int]] | None = None,
) -> Expansion:
    require(set(flows) <= {"import", "export"}, "activation_flow")
    partners: dict[InventoryKey, set[str]] = {}
    chapters: dict[InventoryKey, set[str]] = {}
    aggregate_counts: dict[RoleKey, int] = {}
    for source, role in sorted(observations):
        for flow in flows:
            for year in years:
                key = (source, role, flow, year)
                partners[key] = set()
                chapters[key] = set()
        for row in observations[(source, role)]:
            require((row.source_id, row.role) == (source, role), "activation_flow")
            require(row.partner_iso3 in reference_iso3, "activation_country")
            require(row.flow in {"import", "export"}, "activation_flow")
            chapter = _chapter(
                row.product_code, chapter_shapes.get((source, row.hs_revision))
            )
            if chapter is None:
                aggregate_counts[(source, role)] = (
                    aggregate_counts.get((source, role), 0) + 1
                )
            key = (source, role, row.flow, row.year)
            if key not in partners:
                continue
            partners[key].add(row.partner_iso3)
            if chapter is not None:
                chapters[key].add(chapter)
    per_year = {}
    for flow in flows:
        for year in years:
            sets = [
                partners[(source, role, flow, year)] for source, role in observations
            ]
            per_year[(flow, year)] = frozenset(
                set.intersection(*sets) if sets else set()
            )
    partner_union = tuple(sorted(set().union(*per_year.values())))
    chapter_union = tuple(sorted(set().union(*chapters.values())))
    absent: list[AbsentCell] = []
    for (source, role, flow, year), present in sorted(partners.items()):
        absent.extend(
            (flow, year, partner, source, role, "partner_absent_in_role")
            for partner in partner_union
            if partner not in present
        )
        absent.extend(
            (flow, year, chapter, source, role, "chapter_absent_in_source")
            for chapter in chapter_union
            if chapter not in chapters[(source, role, flow, year)]
        )
    frozen_counts = {
        key: _counts(**dict(value)) for key, value in (counts or {}).items()
    }
    for aggregate_key, count in aggregate_counts.items():
        frozen_counts[aggregate_key] = _counts(
            **(
                dict(frozen_counts.get(aggregate_key, {}))
                | {"published_aggregate": count}
            )
        )
    return Expansion(
        MappingProxyType(per_year),
        partner_union,
        MappingProxyType({key: frozenset(value) for key, value in chapters.items()}),
        chapter_union,
        ("TOTAL", *chapter_union),
        tuple(sorted(absent)),
        MappingProxyType(frozen_counts),
    )


def expanded_selection(
    selection_mapping: Mapping[str, Any], expansion: Expansion
) -> dict[str, Any]:
    result = dict(selection_mapping)
    if "inputs" in result:
        expected = {
            (item["source_id"], item["role"], flow, year)
            for item in result["inputs"]
            if item["selected_hash"]
            for flow in result["flows"]
            for year in result["years"]
        }
        require(expected == set(expansion.inventories), "expansion_roles")
    if "expansion_sha256" in result:
        require(
            result.pop("expansion_sha256") == sha256_hex(encode_expansion(expansion)),
            "expansion_changed",
        )
    for key, directive, values, reason in (
        (
            "partners",
            "pending:all_common_partners_per_year",
            expansion.partner_union,
            "activation_country",
        ),
        (
            "scopes",
            "pending:all_present_hs2",
            expansion.chapter_union,
            "activation_product",
        ),
    ):
        if directive not in result.get(key, ()):
            continue
        require(bool(values), reason)
        result[key] = [
            replacement
            for value in result[key]
            for replacement in (values if value == directive else (value,))
        ]
    return result


def encode_expansion(expansion: Expansion) -> bytes:
    data = {
        "partners_by_year": [
            [*key, sorted(value)]
            for key, value in sorted(expansion.partners_by_year.items())
        ],
        "partner_union": expansion.partner_union,
        "inventories": [
            [*key, sorted(value)]
            for key, value in sorted(expansion.inventories.items())
        ],
        "chapter_union": expansion.chapter_union,
        "scopes": expansion.scopes,
        "absent_cells": expansion.absent_cells,
        "counts": [
            [*key, dict(value)] for key, value in sorted(expansion.counts.items())
        ],
    }
    return (
        json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        + "\n"
    ).encode("utf-8")


def decode_expansion(body: bytes) -> Expansion:
    data = json.loads(body.decode("utf-8"))
    return Expansion(
        MappingProxyType(
            {
                (flow, year): frozenset(values)
                for flow, year, values in data["partners_by_year"]
            }
        ),
        tuple(data["partner_union"]),
        MappingProxyType(
            {
                (source, role, flow, year): frozenset(values)
                for source, role, flow, year, values in data["inventories"]
            }
        ),
        tuple(data["chapter_union"]),
        tuple(data["scopes"]),
        tuple(tuple(cell) for cell in data["absent_cells"]),
        MappingProxyType(
            {
                (source, role): _counts(**values)
                for source, role, values in data["counts"]
            }
        ),
    )


def _reviewed_value(
    row: Mapping[str, object], field: str, reviewed: str, *, alias: str = ""
) -> str:
    value = row.get(field, row.get(alias, reviewed) if alias else reviewed)
    require(bool(reviewed) and value == reviewed, "portal_binding_" + field)
    return reviewed


def portal_bindings(
    rows: Sequence[Mapping[str, object]],
    *,
    source_id: str,
    partners: Sequence[str],
    years: Sequence[int],
    scopes: Sequence[str],
    scale: str,
    coverage_key: str,
    classification: str,
    evidence_sha256: str,
    currency: str = "",
    hs_revision: str = "",
    unit: str = "",
    chapter_shape: ChapterShape | None = None,
    partners_by_year: Mapping[PeriodKey, frozenset[str]] | None = None,
    flows: Sequence[str] = ("import",),
) -> BindingRows:
    """Preserve every portal ordinal, excluding rows with no origin country."""
    require(
        bool(scale)
        and bool(coverage_key)
        and bool(classification)
        and source_id in SOURCES
        and SOURCES[source_id] == ("portal",)
        and digest_ok(evidence_sha256),
        "portal_binding_argument",
    )
    require(
        bool(partners) and bool(years) and bool(scopes),
        "portal_binding_outside_selection",
    )
    output = []
    exclusions = []
    for ordinal, row in enumerate(rows):
        partner = row["origin_iso3"]
        if partner is None or str(partner).strip() == "":
            exclusions.append(
                Exclusion(source_id, "portal", str(ordinal), "origin_not_attributed")
            )
            continue
        year = _year(row["period"])
        scope = row["tariff_code"]
        require(
            scope is not None and str(scope).strip() != "",
            "portal_binding_outside_selection",
        )
        if "import" not in flows:
            exclusions.append(
                Exclusion(source_id, "portal", str(ordinal), "flow_not_selected")
            )
            continue
        chapter, excluded = _row_selection(
            source_id,
            "portal",
            ordinal,
            "import",
            str(partner),
            year,
            str(scope),
            partners=partners,
            years=years,
            scopes=scopes,
            shape=chapter_shape,
            partners_by_year=partners_by_year,
        )
        if excluded is not None:
            exclusions.append(excluded)
            continue
        row_currency = _reviewed_value(row, "currency", currency)
        row_revision = _reviewed_value(
            row, "hs_revision", hs_revision, alias="classification_revision"
        )
        row_unit = _reviewed_value(row, "unit", unit)
        output.append(
            Binding(
                source_id=source_id,
                role="portal",
                row_key=str(ordinal),
                partner=str(partner),
                flow="import",
                year=year,
                product_scope=str(scope),
                coverage_key=coverage_key,
                currency=row_currency,
                scale=scale,
                hs_revision=row_revision,
                classification=str(row.get("classification", classification)),
                evidence_sha256=evidence_sha256,
                chapter=chapter,
                leaf_length=chapter_shape.leaf_length
                if chapter and chapter_shape is not None
                else 0,
                chapter_length=chapter_shape.chapter_length
                if chapter and chapter_shape is not None
                else 0,
                unit=row_unit,
            )
        )
    return BindingRows(output, exclusions)


def comtrade_bindings(
    rows: Sequence[TradeRow],
    *,
    role: str,
    target_code: str,
    flow_map: Mapping[str, str | None],
    country_iso3: Mapping[str, str | None],
    hs_revision: str,
    classification: str,
    partners: Sequence[str],
    years: Sequence[int],
    scopes: Sequence[str],
    currency: str,
    scale: str,
    coverage_key: str,
    evidence_sha256: str,
    chapter_shape: ChapterShape | None = None,
    partners_by_year: Mapping[PeriodKey, frozenset[str]] | None = None,
    flows: Sequence[str] | None = None,
) -> BindingRows:
    """Bind all rows of one role in role-local order, without selecting rows away."""
    require(
        role in {"reporter", "mirror"}
        and bool(currency)
        and bool(scale)
        and bool(coverage_key)
        and digest_ok(evidence_sha256),
        "comtrade_binding_argument",
    )
    require(
        bool(partners) and bool(years) and bool(scopes),
        "comtrade_binding_outside_selection",
    )
    output = []
    exclusions = []
    for ordinal, row in enumerate(r for r in rows if r.series_role == role):
        endpoint, partner_code = (
            (row.reporter_code, row.partner_code)
            if role == "reporter"
            else (row.partner_code, row.reporter_code)
        )
        require(endpoint == target_code, "comtrade_row_outside_target")
        require(row.flow_code in flow_map, "comtrade_flow_unmapped")
        flow = flow_map.get(row.flow_code)
        require(flow is not None, "comtrade_row_flow_not_selected")
        require(flow in {"import", "export"}, "comtrade_flow_unmapped")
        partner = country_iso3.get(partner_code)
        require(
            partner is not None and partner.strip() != "",
            "comtrade_country_unmapped",
        )
        assert partner is not None
        require(
            bool(hs_revision) and hs_revision == row.classification_revision,
            "comtrade_row_revision",
        )
        require(
            bool(classification) and classification == row.classification,
            "comtrade_row_classification",
        )
        year = _year(row.period)
        require(
            row.product_code is not None and row.product_code.strip() != "",
            "comtrade_binding_outside_selection",
        )
        if row.measure == MEASURE_QUANTITY:
            exclusions.append(
                Exclusion(row.source_id, role, str(ordinal), "measure_not_selected")
            )
            continue
        if flows is not None and flow not in flows:
            exclusions.append(
                Exclusion(row.source_id, role, str(ordinal), "flow_not_selected")
            )
            continue
        chapter, excluded = _row_selection(
            row.source_id,
            role,
            ordinal,
            str(flow),
            partner,
            year,
            row.product_code,
            partners=partners,
            years=years,
            scopes=scopes,
            shape=chapter_shape,
            partners_by_year=partners_by_year,
        )
        if excluded is not None:
            exclusions.append(excluded)
            continue
        output.append(
            Binding(
                source_id=row.source_id,
                role=role,
                row_key=str(ordinal),
                partner=str(partner),
                flow=str(flow),
                year=year,
                product_scope=row.product_code,
                coverage_key=coverage_key,
                currency=currency,
                scale=scale,
                hs_revision=hs_revision,
                classification=classification,
                evidence_sha256=evidence_sha256,
                target_code=target_code,
                partner_code=partner_code,
                native_flow=row.flow_code,
                chapter=chapter,
                leaf_length=chapter_shape.leaf_length
                if chapter and chapter_shape is not None
                else 0,
                chapter_length=chapter_shape.chapter_length
                if chapter and chapter_shape is not None
                else 0,
            )
        )
    return BindingRows(output, exclusions)


@dataclass(frozen=True)
class ReviewedSource:
    """Explicit reviewed arguments for one selected source/role; no inferred defaults."""

    target_code: str
    country_iso3: Mapping[str, str | None]
    flow_map: Mapping[str, str | None]
    hs_revision: str
    classification: str
    currency: str
    unit: str
    scale: str
    coverage_key: str
    evidence_sha256: str


def _source_observations(
    key: RoleKey, rows: Any, review: ReviewedSource, flows: Sequence[str]
) -> tuple[tuple[Observation, ...], Mapping[str, int]]:
    source, role = key
    if role == "portal":
        return portal_observations(
            rows, source_id=source, hs_revision=review.hs_revision
        )
    if role == "baci":
        return baci_observations(rows, target_code=review.target_code, flows=flows)
    return comtrade_observations(
        (row for row in rows if row.series_role == role),
        role=role,
        target_code=review.target_code,
        flow_map=review.flow_map,
        country_iso3=review.country_iso3,
    )


def _source_bindings(
    key: RoleKey,
    rows: Any,
    review: ReviewedSource,
    selection: Mapping[str, Any],
    *,
    chapter_shape: ChapterShape | None = None,
    partners_by_year: Mapping[PeriodKey, frozenset[str]] | None = None,
) -> BindingRows:
    source, role = key
    common = dict(
        chapter_shape=chapter_shape,
        partners_by_year=partners_by_year,
        partners=selection["partners"],
        years=selection["years"],
        scopes=selection["scopes"],
        scale=review.scale,
        coverage_key=review.coverage_key,
        classification=review.classification,
        evidence_sha256=review.evidence_sha256,
    )
    if role == "portal":
        return portal_bindings(
            rows,
            flows=selection.get("flows", ("import",)),
            source_id=source,
            currency=review.currency,
            hs_revision=review.hs_revision,
            unit=review.unit,
            **common,
        )
    if role == "baci":
        return baci_bindings(
            rows,
            target_code=review.target_code,
            flows=selection["flows"],
            currency=review.currency,
            **common,
        )
    return comtrade_bindings(
        rows,
        flows=selection.get("flows"),
        role=role,
        target_code=review.target_code,
        flow_map=review.flow_map,
        country_iso3=review.country_iso3,
        hs_revision=review.hs_revision,
        currency=review.currency,
        **common,
    )


def prepare_comparison(
    selection_mapping: Mapping[str, Any],
    *,
    native: Mapping[RoleKey, Any],
    reviewed: Mapping[RoleKey, ReviewedSource],
    years: Sequence[int],
    flows: Sequence[str],
    reference_iso3: Set[str],
    chapter_shapes: Mapping[tuple[str, str], ChapterShape],
) -> Selection:
    """Resolve inventories then bind all native rows; native holds reader rows or BACI release."""
    require(
        not any(
            item.get("pending_fetch", False) for item in selection_mapping["inputs"]
        ),
        "comparison_input_pending_fetch",
    )
    selection = dict(selection_mapping)
    selection.pop("expansion_sha256", None)
    selected = Selection.from_mapping(selection)
    observations = {}
    counts = {}
    for item in selected.inputs:
        if not item.selected_hash:
            continue
        key = (item.source_id, item.role)
        require(key in native and key in reviewed, "expansion_roles")
        observations[key], counts[key] = _source_observations(
            key, native[key], reviewed[key], flows
        )
    expansion = expand_directives(
        observations,
        years=years,
        flows=flows,
        reference_iso3=reference_iso3,
        chapter_shapes=chapter_shapes,
        counts=counts,
    )
    expanded = expanded_selection(selection_mapping, expansion)
    batches = [
        _source_bindings(
            (item.source_id, item.role),
            native[(item.source_id, item.role)],
            reviewed[(item.source_id, item.role)],
            expanded,
            chapter_shape=chapter_shapes.get(
                (item.source_id, reviewed[(item.source_id, item.role)].hs_revision)
            ),
            partners_by_year=expansion.partners_by_year
            if "pending:all_common_partners_per_year" in selection_mapping["partners"]
            else None,
        )
        for item in selected.inputs
        if item.selected_hash
    ]
    for item, batch in zip(
        (item for item in selected.inputs if item.selected_hash), batches, strict=True
    ):
        if item.role == "portal":
            require(
                sum(e.reason == "origin_not_attributed" for e in batch.exclusions)
                == counts[(item.source_id, item.role)].get("origin_not_attributed", 0),
                "portal_unattributed_tally",
            )
    expanded["bindings"] = [asdict(binding) for batch in batches for binding in batch]
    expanded["exclusions"] = [
        asdict(excluded) for batch in batches for excluded in batch.exclusions
    ]
    return Selection.from_mapping(expanded)
