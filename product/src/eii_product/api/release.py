"""Verified mounted Public release and emitted-fact source-chain projections.

The index is process-local emission evidence, never a fact table or an ID decoder.
Only the fixed layer/card readers and playbook answers register companions;
an answer's facts resolve only for the admitted session that received it.
GET accepts no inputs.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Any, Literal, cast
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, Request
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, ConfigDict
from starlette.responses import JSONResponse

from eii_core.calc.point_reads import PERIOD_ABSENT
from eii_core.facts import (
    METRIC_KEYS,
    Fact,
    fact_id,
    validate_artefact_chain,
    validate_chain,
)
from eii_core.manifest import CatalogueTable, by_name
from eii_core.reasons import reason
from eii_product.api.area_context import trusted_seat, trusted_shapes
from eii_product.api.building_heights import _landing_page, heights_from_release
from eii_product.api.playbooks import PlaybookRoute, in_worker_thread, refusal
from eii_product.api.point_bind import (
    POINT_TABLES,
    Named,
    PointReads,
    StoreRead,
    named_slots,
    refuse_other_rows,
    verify_price,
    verify_price_words,
)
from eii_product.api.results import PublicResult, error_response
from eii_product.api.workers import AnswerWorkers
from eii_product.assistant.playbooks.models import Bundle
from eii_product.store.loader import _parquet_rows
from eii_product.store.protocol import ReleaseStore
from eii_product.store.receipt import read_receipt
from eii_product.store.release_check import (
    RELEASE_MANIFEST_COLUMNS,
    ReleaseRefusal,
    _loads,
    check_release,
    digest_rows,
    manifest_rows,
)
from eii_product.store.startup import LOW_MEMORY_READER
from eii_product.tools.plot_index import AREA_TABLES, PLOT_TABLES, PlotIndex
from eii_product.tools.public_context_tools import read

ZONE_TABLE = "zone"
FACT_ID = re.compile(r"f_[0-9a-f]{32}\Z")
# Four places of their own: four stories and eight tools already hold twelve of
# the forty default threads, and every open page asks these two routes.
RELEASE_AT_ONCE = 4
# The table and the kind of the rows that each point metric is calculated from.
POINT_ROWS = {
    "centre_distance": ("pub_health_centre", "centre"),
    "station_distance": ("pub_rail_plan", "planned_station"),
    "centres_in_radius": ("pub_health_centre", "centre"),
}


class Closed(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Table(Closed):
    releaseId: str
    tableName: str


class Artefact(Closed):
    releaseId: str
    path: str
    sha256: str


class Summary(Closed):
    release_id: str
    release_kind: Literal["public_only"]
    rules_version_id: str
    tables: list[Table]
    artefacts: list[Artefact]
    hour_keys: list[str]
    day_keys: list[str]
    month_keys: list[str]
    basemap_url: Literal["/tiles/basemap.pmtiles"] | None


class Source(Closed):
    sourceId: str
    kind: Literal["public_dataset", "public_document", "reviewed_config"]
    inputClass: Literal["public"]
    publisher: str
    datasetOrPage: str
    licenceOrTerms: str
    licenceBasis: Literal["dataset", "portal_terms", "provider_terms", "owner_decision"]
    termsWords: str
    termsReadOn: str
    retrievalDate: str
    sha256: str


class Lineage(Closed):
    lineageId: str
    releaseId: str
    tableName: str
    method: str
    methodVersion: str
    sourceIds: list[str]
    inputClasses: list[Literal["public"]]


class CitedLineage(Lineage):
    rowRetrievalDate: str
    providerUpdatedOn: str | None


class ArtefactLineage(Closed):
    link: Literal["artefact"]
    lineageId: str
    releaseId: str
    artefactPath: str
    artefactSha256: str
    method: str
    methodVersion: str
    sourceIds: list[str]
    inputClasses: list[Literal["public"]]


class Binding(Closed):
    metricKey: str
    presentation: Literal["ordinary"] = "ordinary"
    qualifiers: dict[str, str]


class PointBinding(Binding):
    """Closed binding of one point-read Fact: table transform plus MTH-127."""

    calculation: Literal["MTH-127"]
    calculationVersion: Literal["MTH-127-v1"]
    rowSourceId: str
    rowRetrievalDate: str


class _PermitBinding(Binding):
    """Inputs of the session's C18 calculation, private to its projection."""

    permit_source: str
    boundary_source: str
    method_id: str


# Plain-word method keys of a point-answer chain. The code names stay in lineage.
POINT_METHOD_KEYS = frozenset(
    (
        "published_figure",
        "licences_added",
        "straight_line_distance",
        "places_in_reach",
        "centres_in_radius",
        "zone_electricity",
    )
)
_METHOD_OF_METRIC = {
    "centre_distance": "straight_line_distance",
    "station_distance": "straight_line_distance",
    "place_straight_distance": "straight_line_distance",
    "centres_in_radius": "centres_in_radius",
    "places_in_reach": "places_in_reach",
    "ranked_ratio": "zone_electricity",
    "municipality_licences_active": "licences_added",
}


def method_key_of(metric: str) -> str:
    """The closed method key of one Fact of the point tool."""
    key = _METHOD_OF_METRIC.get(metric, "published_figure")
    if key not in POINT_METHOD_KEYS:
        raise ValueError("chain_refused")
    return key


class _CardBinding(Binding):
    """The table that a card read for one figure, private to its projection."""

    table: str


# The one table behind each figure of a card. The three publications on residents
# share their metric keys, so their card names the table beside every figure. The
# busyness table has one reader, and that reader alone names it, in its answer.
CARD_TABLES = {
    "night_lights_radiance": "pub_night_lights",
    "population_grid_people": "pub_pop_agesex_grid",
    "customs_import_million": "pub_customs_import",
    "customs_import_qar": "pub_customs_import",
    "active_count": "pub_licence_active",
    "issued_total": "pub_licence_issued",
    "issued_count": "pub_licence_issued",
    "cancelled_total": "pub_licence_cancelled",
    "cancelled_count": "pub_licence_cancelled",
    "cancelled_without_bulk": "pub_licence_cancelled",
    "hotel_occupancy": "pub_hotel_monthly",
    "hotel_adr": "pub_hotel_monthly",
    "hotel_revpar": "pub_hotel_monthly",
    "facilities": "pub_hotels_municipality",
    "place_listing": "pub_place_fsq",
    "district_residents": "pub_census_district",
    "pay_monthly_mean": "pub_wage_table",
    "pay_paid_workers": "pub_wage_table",
    "transit_users": "pub_transit_monthly",
    "transit_users_year": "pub_transit_monthly",
    "transit_users_change": "pub_transit_monthly",
}
# The business size card: each of its figures rests on the one size table.
CARD_TABLES.update(
    {
        "size_establishments": "pub_establishment_size",
        "size_employees": "pub_establishment_size",
        "size_establishments_share": "pub_establishment_size",
        "size_employees_share": "pub_establishment_size",
        "size_employees_per_establishment": "pub_establishment_size",
    }
)
# The visits card: a published count of visits and its change over one year.
CARD_TABLES.update(
    {
        "venue_visits": "pub_venue_visits",
        "venue_visits_change": "pub_venue_visits",
    }
)


def card_binding(
    metric: str, tags: Mapping[str, str], table: str | None = None
) -> _CardBinding:
    """The binding of one card figure; a metric without a table is refused."""
    table = table or CARD_TABLES.get(metric)
    if table is None:
        raise ValueError("metric_unbound")
    return _CardBinding(metricKey=metric, qualifiers=dict(tags), table=table)


class _PayBinding(_CardBinding):
    """A pay fact rests on the one publication of its rows, among its table's
    sources, and on the binding that its own identity gives it (DAT-93)."""

    rowSourceId: str


class _ResidentsBinding(_CardBinding):
    """The contributing publications of this figure, never of a whole table."""

    rowSourceIds: tuple[str, ...]


class _SizeBinding(_CardBinding):
    """A fact of the business size card rests on the registered source of its
    own table code, among its table's sources, and on the binding that its
    own identity gives it (DAT-93)."""

    rowSourceId: str


class _TransitBinding(_CardBinding):
    """A figure of monthly transport users rests on the one registered source
    of its table and on the binding that its own identity gives it (DAT-93).
    The source is the constant of the card, set and asked for by the admission."""

    rowSourceId: str


class _VisitBinding(_CardBinding):
    """A visit figure rests on the one publication of its kind of venue, among
    the two of its table, and on the binding that its own identity gives it."""

    rowSourceId: str


class _PlaceReadBinding(Binding):
    """Checked stored inputs of a fixed place read, retained for re-projection."""

    inputs: tuple[tuple[str, str], ...]
    method: str


class Chain(Closed):
    fact_id: str
    release_id: str
    lineage: Lineage | CitedLineage | ArtefactLineage
    sources: list[Source]
    binding: Binding | PointBinding
    method_key: str | None = None

    def model_dump(self, **kwargs: Any) -> dict[str, Any]:
        """Keep a layer chain at its five keys; a point chain adds method_key."""
        data = super().model_dump(**kwargs)
        key = data.get("method_key")
        if key is None:
            data.pop("method_key", None)
        elif key not in POINT_METHOD_KEYS:
            raise ValueError("chain_refused")
        return data


@dataclass(frozen=True)
class _KeptChain:
    """What a session keeps of one Fact of a point answer: its chain alone.

    The Fact holds the identifier of the chosen place and is never kept.
    """

    lineage_ref: str
    binding: Binding


@dataclass
class _TableProjection:
    lineage: Lineage
    source_rows: list[dict[str, Any]]

    @cached_property
    def sources(self) -> list[Source]:
        # The first fact's citation must be checked before projecting its sources.
        return _project_sources(self.source_rows)


def qualifiers(entry: Mapping[str, Any]) -> dict[str, str]:
    """Copy a card entry's selection qualifiers beside its Fact."""
    return {
        k: str(entry[v])
        for k, v in (
            ("day_of_week", "weekday"),
            ("hour", "hour"),
            ("age_band", "age_band"),
            ("sex", "sex"),
            ("goods", "goods"),
            ("origin", "origin"),
            ("activity", "activity_code"),
            ("star_class", "star_class"),
            ("facility_type", "facility_type"),
            ("indicator", "indicator"),
            ("series", "series"),
        )
        if v in entry
    }


def _market_metric(result: PublicResult, fact: Fact) -> str:
    """Each country-question fact names its own metric from unit and card."""
    if result.tool == "imports_sheet":
        return (
            "customs_import_million"
            if fact.unit == "qar_million"
            else "customs_import_qar"
        )
    if result.tool == "licence_table":
        return "active_count"
    if result.tool == "licence_changes":
        raw_entries = (result.payload or {}).get("entries", [])
        entries = raw_entries if isinstance(raw_entries, list) else []
        entry = next(
            (
                row
                for row in entries
                if isinstance(row, dict) and row.get("fact_id") == fact.fact_id
            ),
            {},
        )
        return {
            "issued_total": "issued_total",
            "issued_month": "issued_count",
            "cancelled_total": "cancelled_total",
            "cancelled_month": "cancelled_count",
            "cancelled_without_bulk": "cancelled_without_bulk",
        }[str(entry.get("kind", ""))]
    if result.tool == "hotel_sheet":
        if fact.unit == "count":
            return "facilities"
        indicator = str((result.payload or {}).get("indicator", ""))
        return {
            "occupancy": "hotel_occupancy",
            "adr": "hotel_adr",
            "revpar": "hotel_revpar",
        }[indicator]
    raise ValueError("metric_unbound")


class MountedRelease:
    """Bind checked files, completed loader receipt and actual named store reads."""

    def __init__(
        self,
        store: ReleaseStore,
        folder: Path,
        *,
        basemap_name: Literal["basemap.pmtiles"] | None = None,
    ):
        if basemap_name not in (None, "basemap.pmtiles"):
            raise ValueError("mount_unverified")
        self.store = store
        self.basemap_url: Literal["/tiles/basemap.pmtiles"] | None = (
            "/tiles/basemap.pmtiles" if basemap_name is not None else None
        )
        self.emitted: dict[str, tuple[Fact, Binding]] = {}
        # Playbook answer facts, by the admitted session's seat.
        self.answered: dict[str, dict[str, tuple[Fact, Binding]]] = {}
        # The chains of point answers, by seat and Fact identifier; no Fact.
        self.kept: dict[str, dict[str, _KeptChain]] = {}
        self.artefact_lineages: dict[str, list[dict[str, Any]]] = {}
        self.citations: dict[str, dict[str, Any]] = {}
        try:
            checked = check_release(folder)
            identity = checked.document["release_id"]
            if (
                identity != store.release_id
                or checked.document["release_kind"] != "public_only"
            ):
                raise ValueError("mount_unverified")
            receipt = read_receipt(folder, store.release_id)
            self.manifest = manifest_rows(checked.document)
            self.artefacts = tuple(
                Artefact(releaseId=identity, path=r["path"], sha256=r["sha256"])
                for r in cast(list[dict[str, Any]], checked.document["artefacts"])
            )
            if set(cast(list[str], receipt["tables"])) != {
                r["table_name"] for r in self.manifest
            } | {"release_manifest"}:
                raise ValueError("mount_unverified")
            names = {str(r["table_name"]) for r in self.manifest} | {"release_manifest"}
            counts = {r["table_name"]: r["row_count"] for r in self.manifest}
            counts["release_manifest"] = len(self.manifest)
            digests = receipt.get("digests")
            if (
                receipt.get("engines") != ["embedded", "postgres"]
                or receipt.get("row_counts") != counts
                or not isinstance(digests, dict)
                or set(digests) != names
                or any(
                    not isinstance(v, str) or re.fullmatch(r"[0-9a-f]{64}", v) is None
                    for v in digests.values()
                )
            ):
                raise ValueError("mount_unverified")
            import duckdb

            rows_reader = duckdb.connect()
            try:
                rows_reader.execute(LOW_MEMORY_READER)
                self.rows = {
                    name: _parquet_rows(
                        folder / ("tables/" + name + ".parquet"),
                        checked.schemas[name],
                        rows_reader,
                    )
                    for name in ("fact_lineage", "source_registry", *POINT_TABLES)
                    if name in checked.schemas
                }
            finally:
                rows_reader.close()
            for name, rows in self.rows.items():
                key = cast(CatalogueTable, by_name(name)).key
                if digest_rows(rows, checked.schemas[name], key) != digests[name]:
                    raise ValueError("mount_unverified")
            if (
                digest_rows(self.manifest, RELEASE_MANIFEST_COLUMNS, ("table_name",))
                != digests["release_manifest"]
            ):
                raise ValueError("mount_unverified")
            plots = {
                name: checked.schemas[name]
                for name in PLOT_TABLES
                if name in checked.schemas
            }
            self.point_columns = {
                **{name: checked.schemas[name] for name in self.rows},
                **plots,
                "release_manifest": RELEASE_MANIFEST_COLUMNS,
            }
            # The index of the two large tables; the application starts and
            # ends its making, and no mounting waits for it.
            areas = {
                name: checked.schemas[name]
                for name in AREA_TABLES
                if name in checked.schemas
            }
            self.plot_index = PlotIndex(checked.folder, plots, digests, areas)
            # The months of the night lights are read from the store once, here,
            # and kept: a release does not change. They are the months of the
            # checked file of that table, or nothing is mounted.
            self.month_keys: list[str] = []
            if "pub_night_lights" in checked.schemas:
                from eii_product.store.release_shape import _select_distinct

                reader = duckdb.connect()
                try:
                    in_file = _select_distinct(
                        folder / "tables/pub_night_lights.parquet",
                        tuple(
                            column
                            for column in checked.schemas["pub_night_lights"]
                            if column.name == "period"
                        ),
                        reader,
                    )
                finally:
                    reader.close()
                months = read(self.store, "layer_night_lights_months")
                self.month_keys = [row["period"] for row in months]
                # The file gives each month once: the store's are those months
                # when they are as many and no other month is among them.
                if len(months) != len(in_file) or set(self.month_keys) != {
                    row["period"] for row in in_file
                }:
                    raise ValueError("mount_unverified")
            self.summary()
        except Exception as error:
            raise ValueError(reason(error, "mount_unverified")) from None
        # The heights the checked release pins (S3-T16), refused by their own
        # closed reason, or none.
        self.heights = heights_from_release(
            checked.folder, checked.document["artefacts"]
        )

    def summary(self) -> dict[str, Any]:
        rows = read(self.store, "public_release_manifest")
        expected = sorted(self.manifest, key=lambda r: str(r["table_name"]))
        if rows != expected or not rows:
            raise ValueError("mount_unverified")
        return Summary(
            release_id=self.store.release_id,
            release_kind=rows[0]["release_kind"],
            rules_version_id=rows[0]["rules_version_id"],
            tables=[
                Table(releaseId=r["release_id"], tableName=r["table_name"])
                for r in rows
            ],
            artefacts=list(self.artefacts),
            hour_keys=[],
            day_keys=[],
            month_keys=list(self.month_keys),
            basemap_url=self.basemap_url,
        ).model_dump()

    def project(self, fact: Fact, binding: Binding) -> dict[str, Any]:
        return self._project(fact, binding, self.summary, {}).model_dump()

    def _project(
        self,
        fact: Fact,
        binding: Binding | PointBinding,
        summary: Callable[[], dict[str, Any]],
        tables: dict[str, _TableProjection],
        *,
        whole: bool = False,
    ) -> Chain:
        point = isinstance(binding, PointBinding)
        allowed_inputs = (
            ["public", "user_input"]
            if (point and binding.metricKey in {"centre_distance", "station_distance"})
            or binding.metricKey == "place_straight_distance"
            else ["public"]
        )
        if (
            fact.release_id != self.store.release_id
            or fact.provenance != "public"
            or fact.input_classes != allowed_inputs
        ):
            raise ValueError("chain_refused")
        if binding.metricKey not in METRIC_KEYS:
            raise ValueError("metric_unbound")
        if point != (binding.metricKey in POINT_ROWS):
            raise ValueError("metric_unbound")
        verified_summary = summary()
        if fact.lineage_ref in self.artefact_lineages:
            if isinstance(binding, _CardBinding):
                # A card reads tables only: a file is never the chain of its figure.
                raise ValueError("chain_refused")
            return self._project_artefact(fact, binding)
        if isinstance(binding, _PermitBinding):
            return self._project_permit(fact, binding, verified_summary)
        if isinstance(binding, _PlaceReadBinding):
            return self._project_place_read(fact, binding, verified_summary, tables)
        projection = tables.get(fact.lineage_ref)
        if projection is None:
            projection = self._table_projection(
                fact.lineage_ref, verified_summary, whole=whole or point
            )
            tables[fact.lineage_ref] = projection
        lineage = projection.lineage
        if isinstance(binding, _CardBinding) and lineage.tableName != binding.table:
            # A registered chain, right in itself, of a table the card did not read.
            raise ValueError("chain_refused")
        from eii_product.api.public_layers import own_month_sources

        # One checked answer a table and request; each figure keeps its month.
        kept = own_month_sources(lineage.tableName, lineage.sourceIds, fact.period)
        if isinstance(binding, _ResidentsBinding):
            from eii_product.tools.residents_reads import figure_source_reason

            reason = figure_source_reason(binding.rowSourceIds, kept)
            if reason is not None:
                raise ValueError(reason)
            kept = sorted(set(binding.rowSourceIds))
        if isinstance(binding, _PayBinding):
            # The wage table has several sources, and their means differ. A pay
            # fact rests on the one publication of its own table code alone,
            # under the binding of its own identity: the closed pairing of
            # table code, source and group is asked here again, before the
            # chain is narrowed, whatever the card has checked.
            from eii_product.tools.pay_reads import own_binding

            if binding.rowSourceId not in kept or not own_binding(
                fact, binding.metricKey, binding.qualifiers, binding.rowSourceId
            ):
                raise ValueError("chain_refused")
            kept = [binding.rowSourceId]
        if isinstance(binding, _SizeBinding):
            # The size table holds several publications. A fact of the size
            # card rests on the registered source of its own table code alone,
            # under the binding of its own identity: asked here again, before
            # the chain is narrowed, whatever the card has checked.
            from eii_product.tools import size_reads

            registered = size_reads.ROW_SOURCES.get(
                binding.qualifiers.get("table_code", "")
            )
            if (
                registered is None
                or binding.rowSourceId != registered
                or registered not in kept
                or not size_reads.own_binding(
                    fact, binding.metricKey, binding.qualifiers
                )
            ):
                raise ValueError("chain_refused")
            kept = [registered]
        if isinstance(binding, _TransitBinding):
            # The table of monthly transport users has one registered source.
            # The admission asks for that source by itself, and for the
            # binding of the fact's own identity, before the chain is
            # narrowed, whatever the card has checked.
            from eii_product.tools import transit_reads

            if (
                binding.rowSourceId != transit_reads.ROW_SOURCE
                or binding.rowSourceId not in kept
                or not transit_reads.own_binding(
                    fact, binding.metricKey, binding.qualifiers
                )
            ):
                raise ValueError("chain_refused")
            kept = [binding.rowSourceId]
        if isinstance(binding, _VisitBinding):
            # The table of visits has one source for each kind of venue. A
            # visit figure rests on the source of its own kind, under the
            # binding of its own identity: asked here again, before the chain
            # is narrowed, whatever the card has checked.
            from eii_product.tools.visit_reads import own_visit

            if binding.rowSourceId not in kept or not own_visit(
                fact, binding.metricKey, binding.qualifiers, binding.rowSourceId
            ):
                raise ValueError("chain_refused")
            kept = [binding.rowSourceId]
        narrowed = kept != lineage.sourceIds
        if narrowed:
            lineage = lineage.model_copy(update={"sourceIds": kept})
        if binding.metricKey == "venue_busyness_index":
            citation = self.citations.get(fact.fact_id)
            if citation is None or citation["rowRetrievalDate"] != fact.period:
                raise ValueError("row_citation_missing")
            lineage = CitedLineage.model_validate({**lineage.model_dump(), **citation})
        sources = projection.sources
        if narrowed:
            sources = [source for source in sources if source.sourceId in kept]
        if isinstance(binding, PointBinding):
            rows = self._bound(binding, projection)
            # The identity that DAT-93 gives this metric, place, period and
            # feature; the period is the one that the rows publish, or none.
            try:
                identity = fact_id(
                    release_id=fact.release_id,
                    metric_key=binding.metricKey,
                    geography=fact.geography,
                    period=fact.period,
                    qualifiers=binding.qualifiers,
                )
            except ValueError:
                raise ValueError("chain_refused") from None
            periods = {row.get("period") or PERIOD_ABSENT for row in rows}
            if fact.fact_id != identity or periods != {fact.period}:
                raise ValueError("chain_refused")
        return Chain(
            fact_id=fact.fact_id,
            release_id=fact.release_id,
            lineage=lineage,
            sources=sources,
            binding=binding,
        )

    def _project_permit(
        self, fact: Fact, binding: _PermitBinding, summary: dict[str, Any]
    ) -> Chain:
        """Recheck both stored inputs of the runtime lineage on each opening."""
        sources: dict[str, Source] = {}
        for table, key in (
            ("pub_building_permits", binding.permit_source),
            ("municipality", binding.boundary_source),
        ):
            ref = next(
                row["lineage_id"]
                for row in self.rows["fact_lineage"]
                if row["table_name"] == table and row["source_id"] == key
            )
            projection = self._table_projection(str(ref), summary)
            sources[key] = next(s for s in projection.sources if s.sourceId == key)
        method, version = binding.method_id.rsplit("@", 1)
        return Chain(
            fact_id=fact.fact_id,
            release_id=fact.release_id,
            binding=binding,
            sources=list(sources.values()),
            lineage=Lineage(
                lineageId=fact.lineage_ref,
                releaseId=fact.release_id,
                tableName="pub_building_permits",
                method=method,
                methodVersion=version,
                sourceIds=list(sources),
                inputClasses=["public"],
            ),
        )

    def _bound(
        self, binding: PointBinding, projection: _TableProjection
    ) -> list[dict[str, Any]]:
        """The verified rows of one point Fact, or a refusal of its binding.

        A distance is bound to the row of its feature and to that row's dated
        source; the count to every centre that was looked at. The source of a
        neighbour, right in itself, is not the source of this row.
        """
        table, kind = POINT_ROWS[binding.metricKey]
        rows = [row for row in self.rows.get(table, ()) if row["feature_kind"] == kind]
        wanted: set[str] = set()
        if binding.metricKey != "centres_in_radius":
            wanted = {"feature_key"}
            key = binding.qualifiers.get("feature_key")
            rows = [row for row in rows if row["feature_key"] == key]
        if set(binding.qualifiers) != wanted or not rows:
            raise ValueError("chain_refused")
        dated = {source.sourceId: source.retrievalDate for source in projection.sources}
        own = str(rows[0]["source_id"])
        if (
            projection.lineage.tableName != table
            or binding.rowSourceId != own
            or binding.rowRetrievalDate != dated.get(own)
            or any(str(row["source_id"]) not in dated for row in rows)
        ):
            raise ValueError("chain_refused")
        return rows

    def _project_place_read(
        self,
        fact: Fact,
        binding: _PlaceReadBinding,
        summary: dict[str, Any],
        tables: dict[str, _TableProjection],
    ) -> Chain:
        """Recheck the stored directory and borders, including their credits."""
        from eii_product.tools.place_reads import ReadBinding, runtime_ref

        read_binding = ReadBinding(
            binding.metricKey, binding.qualifiers, binding.inputs, binding.method
        )
        if runtime_ref(read_binding) != fact.lineage_ref:
            raise ValueError("chain_refused")
        sources: dict[str, Source] = {}
        for table, source_id in binding.inputs:
            line = next(
                (
                    row
                    for row in self.rows["fact_lineage"]
                    if row["table_name"] == table and row["source_id"] == source_id
                ),
                None,
            )
            if line is None:
                raise ValueError("chain_refused")
            ref = str(line["lineage_id"])
            projection = tables.get(ref)
            if projection is None:
                projection = self._table_projection(ref, summary)
                tables[ref] = projection
            selected = next(
                (src for src in projection.sources if src.sourceId == source_id), None
            )
            if selected is None:
                raise ValueError("chain_refused")
            sources[source_id] = selected
        if not sources:
            raise ValueError("chain_refused")
        method, version = binding.method.rsplit("@", 1)
        return Chain(
            fact_id=fact.fact_id,
            release_id=fact.release_id,
            lineage=Lineage(
                lineageId=fact.lineage_ref,
                releaseId=fact.release_id,
                tableName="pub_place_fsq",
                method=method,
                methodVersion=version,
                sourceIds=list(sources),
                inputClasses=["public"],
            ),
            sources=list(sources.values()),
            binding=Binding(metricKey=binding.metricKey, qualifiers=binding.qualifiers),
        )

    def _table_projection(
        self, ref: str, verified_summary: dict[str, Any], *, whole: bool = False
    ) -> _TableProjection:
        store: ReleaseStore = PointReads(self.store) if whole else self.store
        lines = read(store, "sector_facts_lineage", lineage=ref)
        sources = read(
            store,
            "sector_facts_sources",
            sources=sorted({r["source_id"] for r in lines}),
        )
        if isinstance(store, PointReads):
            # The chain of a point answer is the whole chain of the release:
            # a line that is gone counts as much as one that is changed.
            refuse_other_rows(store.reads, self.rows, self.point_columns)
        if (
            validate_chain(ref, lines, sources, require_credit=True) is not None
            or not lines
        ):
            raise ValueError("chain_refused")
        for name, found, key in (
            ("fact_lineage", lines, "lineage_id"),
            ("source_registry", sources, "source_id"),
        ):
            for row in found:
                original = next(
                    (
                        r
                        for r in self.rows[name]
                        if r[key] == row[key]
                        and (
                            name != "fact_lineage" or r["source_id"] == row["source_id"]
                        )
                    ),
                    None,
                )
                if original is None or any(
                    original.get(k) != v for k, v in row.items()
                ):
                    raise ValueError("chain_refused")
        names = {r["table_name"] for r in lines}
        transforms = {r["transform"] for r in lines}
        if (
            len(names) != 1
            or len(transforms) != 1
            or any(r["input_class"] != "public" for r in lines)
        ):
            raise ValueError("chain_refused")
        table = next(iter(names))
        if not any(r["tableName"] == table for r in verified_summary["tables"]):
            raise ValueError("chain_refused")
        from eii_product.api.public_layers import displaced_child

        held_ids = {str(r["source_id"]) for r in self.rows["source_registry"]}
        if displaced_child(table, (str(r["source_id"]) for r in lines), held_ids):
            raise ValueError("chain_refused")
        method, version = next(iter(transforms)).rsplit("@", 1)
        lineage_fields = dict(
            lineageId=ref,
            releaseId=self.store.release_id,
            tableName=table,
            method=method,
            methodVersion=version,
            sourceIds=sorted({r["source_id"] for r in lines}),
            inputClasses=["public"],
        )
        return _TableProjection(Lineage.model_validate(lineage_fields), sources)

    def _project_artefact(self, fact: Fact, binding: Binding) -> Chain:
        lines = [
            r
            for r in self.artefact_lineages[fact.lineage_ref]
            if r.get("lineage_id") == fact.lineage_ref
        ]
        sources = [
            r
            for r in self.rows["source_registry"]
            if r["source_id"] in {line.get("source_id") for line in lines}
        ]
        problem = validate_artefact_chain(
            fact.lineage_ref,
            lines,
            sources,
            [r.model_dump() for r in self.artefacts],
            self.store.release_id,
        )
        if problem is not None:
            raise ValueError(problem)
        first = lines[0]
        return Chain(
            fact_id=fact.fact_id,
            release_id=fact.release_id,
            lineage=ArtefactLineage(
                link="artefact",
                lineageId=fact.lineage_ref,
                releaseId=fact.release_id,
                artefactPath=first["artefact_path"],
                artefactSha256=first["artefact_sha256"],
                method=first["method"],
                methodVersion=first["method_version"],
                sourceIds=sorted({r["source_id"] for r in lines}),
                inputClasses=["public"],
            ),
            sources=_project_sources(sources),
            binding=binding,
        )

    def checked(
        self, facts: list[tuple[Fact, Binding]], *, whole: bool = False
    ) -> dict[str, tuple[Fact, Binding]]:
        """Validate the whole response before any fact is admitted."""
        verified_summary: dict[str, Any] | None = None

        def summary() -> dict[str, Any]:
            nonlocal verified_summary
            if verified_summary is None:
                verified_summary = self.summary()
            return verified_summary

        tables: dict[str, _TableProjection] = {}
        for fact, binding in facts:
            self._project(fact, binding, summary, tables, whole=whole)
        return {fact.fact_id: (fact, binding) for fact, binding in facts}

    def prepare(self, facts: list[tuple[Fact, Binding]]) -> Callable[[], None]:
        """Validate the whole response; the returned call admits every fact."""
        prepared = self.checked(facts)
        return lambda: self.emitted.update(prepared)

    def find(self, fact_id: str, seat: str | None) -> tuple[Fact, Binding] | None:
        """A process-wide fact, or one answered to this verified session only."""
        found = self.emitted.get(fact_id)
        if found is None and seat is not None:
            found = self.answered.get(seat, {}).get(fact_id)
        return found

    def forget_session(self, seat: str) -> None:
        """An ended session takes its Facts and its chains with it: both lose
        the key itself. What all visitors were shown stays (decision 0273)."""
        self.answered.pop(seat, None)
        self.kept.pop(seat, None)

    def opened(self, fact_id: str, seat: str | None) -> dict[str, Any] | None:
        """The chain of a Fact that this seat was answered or this process emitted.

        A chain kept of a point answer comes first, also when a layer has shown
        the same Fact: it is read again as a whole and bound again to its
        verified rows. Only then is its binding chosen, from that one read: the
        binding of the layer when a layer emitted this Fact with this lineage,
        in either order of the two requests, and the kept one otherwise.
        """
        kept = None if seat is None else self.kept.get(seat, {}).get(fact_id)
        if kept is None:
            found = self.find(fact_id, seat)
            return None if found is None else self.project(*found)
        projection = self._table_projection(
            kept.lineage_ref, self.summary(), whole=True
        )
        if isinstance(kept.binding, PointBinding):
            self._bound(kept.binding, projection)
        binding = kept.binding
        shown = self.emitted.get(fact_id)
        layer_shown = False
        if shown is not None and shown[0].lineage_ref == kept.lineage_ref:
            layer_shown = True
            binding = shown[1]
        return Chain(
            fact_id=fact_id,
            release_id=self.store.release_id,
            lineage=projection.lineage,
            sources=projection.sources,
            binding=binding,
            method_key=None if layer_shown else method_key_of(binding.metricKey),
        ).model_dump()

    def register(self, facts: list[tuple[Fact, Binding]]) -> None:
        self.prepare(facts)()

    def layer(
        self,
        body: dict[str, Any],
        *,
        seat: str | None = None,
        live: Callable[[str, Callable[[str], object]], object] | None = None,
    ) -> dict[str, Any]:
        from eii_product.api.public_layers import GUIDE_BOUNDS, METRICS

        # LayerRead and register make separate reads. Check the credit actually
        # sent with the geometry even if a subsequent lineage read is clean.
        registry = {r["source_id"]: r for r in self.rows["source_registry"]}
        if body["payload"]["layers"]:
            if "sources" not in body["payload"]:
                raise ValueError("chain_refused")
            whole_sources = getattr(body, "whole_sources", None)
            if (
                any(
                    layer["key"] == "night_lights" and layer["features"]
                    for layer in body["payload"]["layers"]
                )
                and not whole_sources
            ):
                raise ValueError("chain_refused")
            sources = [*body["payload"]["sources"], *(whole_sources or [])]
            for source in sources:
                held = registry.get(source["sourceId"])
                if (
                    held is None
                    or source.get("licenceBasis") != held["licence_basis"]
                    or source.get("termsWords") != held["terms_words"]
                    or source.get("termsReadOn") != held["terms_read_on"]
                ):
                    raise ValueError("chain_refused")
            from eii_product.api.public_layers import submitted_displaced_child

            if submitted_displaced_child(
                {**body, "payload": {**body["payload"], "sources": sources}},
                cast(Mapping[str, Mapping[str, object]], registry),
                self.rows["fact_lineage"],
            ):
                raise ValueError("chain_refused")
        estimates: dict[str, _PermitBinding] = {}
        companions: dict[str, str] = {}
        for layer in body["payload"]["layers"]:
            for feature in layer["features"]:
                if feature["metric_key"] != METRICS.get(layer["key"]):
                    raise ValueError("metric_unbound")
                companions[feature["fact_id"]] = feature["metric_key"]
                if layer["key"] == "construction_pipeline" and feature.get(
                    "apportioned_from"
                ):
                    estimates[feature["fact_id"]] = _PermitBinding(
                        metricKey=feature["metric_key"],
                        qualifiers={},
                        permit_source=feature["source_id"],
                        boundary_source=feature["boundary_source_id"],
                        method_id=feature["method_id"],
                    )
                for slot, metric in (
                    ("capex_fact_id", "fdi_capex"),
                    ("jobs_fact_id", "fdi_jobs"),
                    ("deal_count_fact_id", "district_sale_count"),
                    ("published_price_fact_id", "guide_price_published"),
                    ("lon_fact_id", "fdi_location"),
                    ("lat_fact_id", "fdi_location"),
                    ("source_zone_fact_id", "accident_source_zone"),
                ):
                    if feature.get(slot):
                        companions[feature[slot]] = metric
                for segments in feature.get("field_segments", {}).values():
                    for segment in segments:
                        if segment["kind"] == "reference":
                            companions[segment["recordId"]] = "fdi_field"
                if feature.get("announced"):
                    companions[feature["announced"]["recordId"]] = "fdi_field"
            if layer["key"] == "land_prices":
                for district in layer.get("not_ranked", ()):
                    for state in district["use_states"]:
                        if state["reason_key"] == "range_published":
                            for slot, metric, original, published in GUIDE_BOUNDS:
                                companions[state[slot]] = metric
                                if original in state:
                                    companions[state[original]] = published
            for options in body["payload"].get("filter_options", {}).values():
                for option in options:
                    for segment in option["label"]:
                        if segment["kind"] == "reference":
                            companions[segment["recordId"]] = "fdi_field"
        # These references were sealed against the register entry before
        # mounting. They live on the cards, never on the points.
        for card in body["payload"].get("company_cards", ()):
            for field in card["fields"]:
                for segment in field["segments"]:
                    if segment["kind"] == "reference":
                        companions[segment["recordId"]] = METRICS["company_points"]
        prepared = self.checked(
            [
                (
                    Fact.model_validate(f),
                    estimates.get(f["fact_id"])
                    or Binding(
                        metricKey=companions.get(f["fact_id"], ""), qualifiers={}
                    ),
                )
                for f in body["facts"]
            ]
        )
        own = {key: prepared.pop(key) for key in estimates}

        def keep(seat: str) -> None:
            self.answered.setdefault(seat, {}).update(own)

        if seat is not None and own:
            # `live` makes the write only while the session of the seat is live.
            if live is None:
                keep(seat)
            else:
                live(seat, keep)
        self.emitted.update(prepared)
        return body

    def prepare_card(self, result: PublicResult) -> Callable[[], None]:
        """Validate before the ledger transaction; admit only after its commit."""
        if result.tool == "residents_sheet":
            from eii_product.tools.residents_reads import card_bindings

            return self.prepare(
                [
                    (
                        fact,
                        _ResidentsBinding(
                            metricKey=metric,
                            qualifiers=tags,
                            table=tags["source_table"],
                            rowSourceIds=sources,
                        ),
                    )
                    for fact, metric, tags, sources in card_bindings(result)
                ]
            )
        if result.tool in {"listed_near", "district_compare"}:
            from eii_product.tools.place_reads import PlaceResult

            if not isinstance(result, PlaceResult):
                if not result.facts:
                    return self.prepare([])
                raise ValueError("chain_refused")
            bound_facts: list[tuple[Fact, Binding]] = []
            for fact in result.facts:
                bound = result.bindings.get(fact.fact_id)
                if bound is None:
                    raise ValueError("chain_refused")
                binding = (
                    _PlaceReadBinding(
                        metricKey=bound.metric,
                        qualifiers=dict(bound.qualifiers),
                        inputs=bound.inputs,
                        method=bound.method,
                    )
                    if bound.inputs
                    else card_binding(bound.metric, bound.qualifiers)
                )
                bound_facts.append((fact, binding))
            return self.prepare(bound_facts)
        if result.tool == "pay_sheet":
            from eii_product.tools.pay_reads import pay_bindings

            paid: list[tuple[Fact, Binding]] = []
            for fact, fields in pay_bindings(result):
                table = card_binding(str(fields["metricKey"]), {}).table
                binding = _PayBinding.model_validate({**fields, "table": table})
                paid.append((fact, binding))
            return self.prepare(paid)
        if result.tool == "business_size_sheet":
            from eii_product.tools.size_reads import size_bindings

            sized: list[tuple[Fact, Binding]] = []
            for fact, fields in size_bindings(result):
                table = card_binding(str(fields["metricKey"]), {}).table
                binding = _SizeBinding.model_validate({**fields, "table": table})
                sized.append((fact, binding))
            return self.prepare(sized)
        if result.tool == "transit_sheet":
            from eii_product.tools import transit_reads

            ridden: list[tuple[Fact, Binding]] = []
            for fact, fields in transit_reads.transit_bindings(result):
                # The table and the source are the card's own: the answer
                # names neither, and neither is taken from it.
                table = card_binding(str(fields["metricKey"]), {}).table
                held = {"table": table, "rowSourceId": transit_reads.ROW_SOURCE}
                ridden.append(
                    (fact, _TransitBinding.model_validate({**fields, **held}))
                )
            return self.prepare(ridden)
        if result.tool == "visits_sheet":
            from eii_product.tools.visit_reads import visit_bindings

            visited: list[tuple[Fact, Binding]] = []
            for fact, fields in visit_bindings(result):
                table = card_binding(str(fields["metricKey"]), {}).table
                visit = _VisitBinding.model_validate({**fields, "table": table})
                visited.append((fact, visit))
            return self.prepare(visited)
        metrics = {
            "night_lights": "night_lights_radiance",
            "population_age_sex": "population_grid_people",
            "venue_busyness": "venue_busyness_index",
        }
        entries = cast(list[dict[str, Any]], (result.payload or {}).get("entries", []))
        # Only the busyness answer is asked for its table: its reader named it.
        named = result.table if result.tool == "venue_busyness" else None
        facts: list[tuple[Fact, Binding]] = []
        for fact in result.facts:
            entry = next(
                (
                    e
                    for e in entries
                    if e.get("fact_id") == fact.fact_id
                    or e.get("exact_fact_id") == fact.fact_id
                ),
                {},
            )
            metric = metrics.get(result.tool) or _market_metric(result, fact)
            # Bound first: a figure without a table leaves no citation behind.
            binding = card_binding(metric, qualifiers(entry), named)
            if result.tool == "venue_busyness":
                if "retrieved_on" not in entry or "provider_updated_on" not in entry:
                    raise ValueError("row_citation_missing")
                self.citations[fact.fact_id] = dict(
                    rowRetrievalDate=entry["retrieved_on"],
                    providerUpdatedOn=entry["provider_updated_on"],
                )
            facts.append((fact, binding))
        return self.prepare(facts)

    def prepare_point(
        self, result: PublicResult, reads: Sequence[StoreRead], area_id: str
    ) -> Callable[..., None]:
        """Compare every read first, whatever the answer is; then validate the
        point Facts and their credits against whole chains, and keep after
        commit only the chain of each Fact, never the Fact with its place."""
        refuse_other_rows(
            reads,
            {**self.rows, "release_manifest": self.manifest},
            self.point_columns,
            self.plot_index.ready(),
        )
        payload = result.payload or {}
        here = cast(Mapping[str, Any], payload.get("here") or {})
        sent = [
            record
            for holder in (payload, *here.values())
            if isinstance(holder, Mapping)
            for record in cast(list[dict[str, Any]], holder.get("sources", []))
        ]
        registry = {str(row["source_id"]): row for row in self.rows["source_registry"]}
        for record in sent:
            held = registry.get(str(record.get("sourceId")))
            if (
                held is None
                or Source.model_validate(record) != _project_sources([held])[0]
            ):
                raise ValueError("chain_refused")
        identifiers = [fact.fact_id for fact in result.facts]
        if any(not isinstance(key, str) for key in identifiers):
            raise ValueError("chain_refused")
        if len(set(identifiers)) != len(identifiers):
            # An identifier stands once: equal or not, before or behind.
            raise ValueError("chain_refused")
        if here:
            verify_price(self.store, area_id, self.rows, here, result.facts)
            verify_price_words(
                self.store.release_id, area_id, self.rows, here["land_price"]
            )
        meant: dict[str, Named] = {}
        for slot in named_slots(payload, area_id):
            if meant.setdefault(slot.fact_id, slot) != slot:
                # One Fact has one meaning. Two slots may name it when they ask
                # for the same metric, table, geography and qualifiers, as the
                # centre that is among the nearest and inside the reach does.
                raise ValueError("chain_refused")
        if not meant.keys() <= set(identifiers):
            # A slot names a Fact that is not among the Facts.
            raise ValueError("chain_refused")
        facts: list[tuple[Fact, Binding]] = []
        for fact in result.facts:
            asked = meant.get(fact.fact_id)
            if asked is None:
                # A Fact that no slot names has no meaning in this answer.
                raise ValueError("chain_refused")
            # The identifier is made again from what the slot asks for and
            # from the pressed place. The Fact gives its period, nothing else.
            try:
                made = fact_id(
                    release_id=self.store.release_id,
                    metric_key=asked.metric,
                    geography=asked.geography,
                    period=fact.period,
                    qualifiers=asked.qualifiers,
                )
            except (TypeError, ValueError):
                raise ValueError("chain_refused") from None
            if made != fact.fact_id or fact.geography != asked.geography:
                # A figure under the name of another: no part of it leaves.
                raise ValueError("chain_refused")
            if asked.metric in POINT_ROWS:
                key = asked.qualifiers.get("feature_key", "")
                source_id, retrieved = self._row_source(asked.metric, key)
                facts.append(
                    (
                        fact,
                        PointBinding(
                            metricKey=asked.metric,
                            qualifiers=dict(asked.qualifiers),
                            calculation="MTH-127",
                            calculationVersion="MTH-127-v1",
                            rowSourceId=source_id,
                            rowRetrievalDate=retrieved,
                        ),
                    )
                )
            else:
                # A published figure of the spot, a count or a distance of its
                # listed places, or the ratio of a holding zone: the chain of
                # the table of its slot, compared as a card's table is. The
                # page is shown the qualifiers that it was shown before.
                shown = (
                    {"utility": "electricity"} if asked.metric == "ranked_ratio" else {}
                )
                facts.append((fact, card_binding(asked.metric, shown, asked.table)))
        prepared = self.checked(facts, whole=True) if facts else {}
        kept = {
            key: _KeptChain(fact.lineage_ref, binding)
            for key, (fact, binding) in prepared.items()
        }
        return lambda seat=None: (
            None if seat is None else self.kept.setdefault(seat, {}).update(kept)
        )

    def _row_source(self, metric: str, key: str) -> tuple[str, str]:
        """The dated source of the contributing row, never of a neighbour."""
        table = "pub_rail_plan" if metric == "station_distance" else "pub_health_centre"
        rows = self.rows[table]
        if metric == "centres_in_radius":
            chosen = [row for row in rows if row["feature_kind"] == "centre"]
            if not chosen:
                raise ValueError("chain_refused")
            source_id = str(chosen[0]["source_id"])
        else:
            match = next((row for row in rows if row["feature_key"] == key), None)
            if match is None:
                raise ValueError("chain_refused")
            source_id = str(match["source_id"])
        held = next(
            row for row in self.rows["source_registry"] if row["source_id"] == source_id
        )
        return source_id, str(held["retrieved_on"])

    def prepare_answer(self, bundle: Bundle) -> Callable[[str], None]:
        """Bind a playbook answer's facts as its cards' readers bind them; the
        returned call admits them for the admitted session `seat` only."""
        entries = [
            entry
            for step in bundle.steps
            if isinstance(step["payload"], dict)
            for entry in step["payload"].get("entries", [])
        ]
        prepared = self.checked(
            [
                (
                    evidence.fact,
                    Binding(
                        metricKey=evidence.metric_key,
                        qualifiers=qualifiers(
                            next((e for e in entries if e.get("fact_id") == key), {})
                        ),
                    ),
                )
                for key, evidence in bundle.facts.items()
            ]
        )
        return lambda seat: self.answered.setdefault(seat, {}).update(prepared)

    def card(self, result: PublicResult) -> PublicResult:
        """Internal proof reader; HTTP admission goes through respond's commit."""
        self.prepare_card(result)()
        return result


SEAT = Depends(trusted_seat)


def _project_sources(sources: list[dict[str, Any]]) -> list[Source]:
    """One wire projection for both lineage kinds; no inferred source metadata."""
    return [
        Source(
            sourceId=r["source_id"],
            kind=r["kind"],
            inputClass="public",
            publisher=r["publisher"],
            datasetOrPage=r["title"],
            licenceOrTerms=r["licence"],
            licenceBasis=r["licence_basis"],
            termsWords=r["terms_words"],
            termsReadOn=r["terms_read_on"],
            retrievalDate=str(r["retrieved_on"]),
            sha256=r["sha256"],
        )
        for r in sources
    ]


def source_records(
    mount: MountedRelease | None, source_ids: list[str]
) -> list[dict[str, Any]]:
    """Project each named registry row once, in the given order."""
    if mount is None:
        return []
    registry = {str(row["source_id"]): row for row in mount.rows["source_registry"]}
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    for source_id in source_ids:
        if source_id == "" or source_id not in registry:
            raise ValueError("chain_refused")
        if source_id in seen:
            continue
        seen.add(source_id)
        rows.append(registry[source_id])
    return [item.model_dump() for item in _project_sources(rows)]


SOURCE_PAGES = Path(__file__).with_name("source_pages.json")


def _source_pages() -> dict[str, str | None]:
    """Read the checked product table once, while building the application."""
    try:
        pages = _loads(SOURCE_PAGES.read_text(encoding="utf-8"))
        if not isinstance(pages, dict) or not pages:
            raise ValueError
        for page in pages.values():
            if page is not None and (
                not _landing_page(page) or urlsplit(page).username is not None
            ):
                raise ValueError
    except (OSError, ValueError, RecursionError, ReleaseRefusal):
        raise ValueError("source_pages_invalid") from None
    return pages


def lineage_answer(
    chain: Mapping[str, Any], pages: Mapping[str, str | None]
) -> dict[str, Any]:
    """Add links to the verified wire copy only, never to shared Source rows."""
    answer = Chain.model_validate(chain).model_dump()
    for source in answer["sources"]:
        key = source["sourceId"]
        source["publisherPage"] = pages.get(key, pages.get(key.partition("/")[0]))
    return answer


def build_release_router(mount: MountedRelease | None) -> APIRouter:
    pages = _source_pages()
    limiter = AnswerWorkers(RELEASE_AT_ONCE)
    router = APIRouter(route_class=PlaybookRoute, lifespan=limiter.lifespan)

    async def invalid(request: Request) -> bool:
        return bool(request.query_params or await request.body())

    def response(body: Mapping[str, Any]) -> JSONResponse:
        return JSONResponse(
            content=jsonable_encoder(body),
            headers={"X-Content-Type-Options": "nosniff"},
        )

    @router.get("/api/release")
    async def release(request: Request) -> JSONResponse:
        if await invalid(request):
            return refusal(422, "INVALID_ARGUMENT")
        if mount is None:
            return refusal(503, "STORE_UNAVAILABLE")
        try:

            def make() -> JSONResponse:
                return response(Summary.model_validate(mount.summary()).model_dump())

            return await in_worker_thread(make, limiter)
        except Exception as error:
            return error_response(error)

    @router.get("/api/facts/{fact_id}/lineage")
    async def lineage(
        fact_id: str, request: Request, seat: str | None = SEAT
    ) -> JSONResponse:
        if await invalid(request) or FACT_ID.fullmatch(fact_id) is None:
            return refusal(422, "INVALID_ARGUMENT")
        if mount is None:
            return refusal(503, "STORE_UNAVAILABLE")
        own = trusted_shapes(request, seat).seat
        try:

            def make() -> JSONResponse:
                chain = mount.opened(fact_id, own)
                if chain is None:
                    return refusal(404, "NOT_FOUND")
                return response(lineage_answer(chain, pages))

            return await in_worker_thread(make, limiter)
        except Exception as error:
            return error_response(error)

    return router
