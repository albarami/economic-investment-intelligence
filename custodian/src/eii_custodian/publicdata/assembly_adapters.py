"""Production public builders, each invoked through one named phase.

The independent inventory lives in assembly_inventory, never in this map. No
fixture graph mode, invented producer or source discovery is used here.
"""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from typing import Any, cast

from .assembly import AssemblyError, Step, run_steps
from .assembly_intake import write_intake_evidence
from .assembly_inventory import INVENTORY, InventoryItem, validate_inventory
from .assembly_io import HeldRecord, bound_files, local, read_object, write_record
from .fetch.bounded import file_hash
from .fetch.private_use import released_licence_id
from .fetch.registry import Entry, RegistryError, parse_yaml, read_yaml, registry_path
from .fetch.relabels import ReceiptRelabelError, relabel_receipt
from .fetch.snapshots import Snapshot, read_snapshot, reviewed_selections
from .fetch.transport import Transport
from .frame.build import FrameResult, build_public_frame, read_cached
from .release_profile import Profile, absence, parse, plan
from .trade_reconciliation import Selection

# docs/07_ECONOMIC_METHODS.md, C10 Staffing bands beside published averages
# and the statutory minimum — Statutory minimum (Public). Monthly QAR.
STATUTORY_MINIMUM_QAR = (
    ("statutory_minimum_basic", "1000.00"),
    ("statutory_minimum_housing_allowance", "500.00"),
    ("statutory_minimum_food_allowance", "300.00"),
)


# PUB-53/PUB-54. This local review is a release input, never a fetch entry.
PLACE_REVIEW_KEY = "verified_places"
VERIFICATION_TABLE = "pub_place_verification"
PLACE_REVIEW_PATH = registry_path().parent / "review" / "verified_places.csv"
_REVIEW_BLOB = (
    "https://github.com/albarami/economic-investment-intelligence/blob/"
    "8461307b783c61e0275a31b86bb3add065a578c0/"
)
PLACE_REVIEW: dict[str, Any] = {
    "key": PLACE_REVIEW_KEY,
    "source_id": PLACE_REVIEW_KEY,
    "kind": "reviewed_config",
    "title_en": "Economic Investment Intelligence place verification register (PUB-53/PUB-54)",
    "publisher": "Economic Investment Intelligence (project review)",
    "fetch_url": _REVIEW_BLOB + "custodian/publicdata/review/verified_places.csv",
    "licence_id": "All rights reserved",
    "licence_basis": "dataset",
    "terms_url": _REVIEW_BLOB + "LICENSE",
    "terms_words": (
        "No permission is granted to use, copy, modify or distribute this repository "
        "or any part of it without prior written permission from the copyright holder."
    ),
    "terms_read_on": "2026-12-22",
    # The tracked file's publication instant. Each check keeps its own date.
    "retrieved_utc": "2026-12-11T06:21:52Z",
    "sha256": "bea9110aa6d371b442a1f964391909e561db1b481905f6126869c9de064256c1",
    "commit_allowed": False,
}


def place_review_body(rows: list[dict[str, Any]]) -> bytes:
    """Check the staged bases and all six fields against the same pinned bytes."""
    from eii_custodian.release import pinned

    from .places.review import ACCEPTED_SOURCES, VERIFIED_COLUMNS

    path = PLACE_REVIEW_PATH
    with (
        pinned.root(path.parent, "assembly_path_invalid") as root,
        pinned.target(root, path.name, create=False) as leaf,
    ):
        body = pinned.read(leaf)
    if body is None or sha256(body).hexdigest() != PLACE_REVIEW["sha256"]:
        raise AssemblyError("assembly_input_refused")
    if not isinstance(rows, list) or any(
        not isinstance(row, dict)
        or not isinstance(row.get("source_id"), str)
        or row["source_id"] not in ACCEPTED_SOURCES
        for row in rows
    ):
        raise ValueError("lineage_inputs_incomplete")
    # The stage preserves the loader's file order and trims each field.
    reader = csv.DictReader(io.StringIO(body.decode("utf-8"), newline=""))
    columns = (*VERIFIED_COLUMNS[:-1], "source_id")
    if [tuple(row.get(field) for field in columns) for row in rows] != [
        tuple(item[field].strip() for field in VERIFIED_COLUMNS) for item in reader
    ]:
        raise ValueError("lineage_table_mismatch")
    return body


def stage_place_review(cache: Path, body: bytes) -> dict[str, str]:
    """Publish only absent files. Reuse a held pair only after checking both."""
    from eii_core.manifest import canonical_json
    from eii_custodian.release import pinned

    files = {}
    with pinned.root(cache, "assembly_path_invalid") as root:
        for name, content in (
            ("reviewed_config/verified_places.csv", body),
            (
                "reviewed_config/verified_places.meta.json",
                canonical_json(PLACE_REVIEW).encode(),
            ),
        ):
            with pinned.target(root, name) as leaf:
                if leaf.identity is None:
                    with pinned.publish(leaf, replace=False) as stream:
                        stream.write(content)
                files[name] = sha256(content).hexdigest()
    bound_files(cache, files)
    return files


def bind_place_review(data: dict[str, Any]) -> None:
    """Extend only the release frame. Fetch completeness still audits Overture."""
    data["source_chain"][PLACE_REVIEW_KEY] = source_link(PLACE_REVIEW)
    bindings = data["table_sources"]
    bindings[VERIFICATION_TABLE].append(PLACE_REVIEW_KEY)
    if "source_tables" in data:
        data["source_tables"].setdefault(PLACE_REVIEW_KEY, []).append(
            VERIFICATION_TABLE
        )
    else:
        inverse: dict[str, list[str]] = {}
        for name, keys in bindings.items():
            for key in keys:
                inverse.setdefault(key, []).append(name)
        data["source_tables"] = inverse


def source_link(receipt: dict[str, Any], *, terms: bool = True) -> dict[str, Any]:
    fields: tuple[str, ...] = (
        "source_id",
        "publisher",
        "licence_id",
        "licence_basis",
        "retrieved_utc",
        "sha256",
        "fetch_url",
    )
    # Terms travel with the source-bearing phase records. The frozen draw
    # envelopes keep their historical source-chain bytes.
    if terms:
        fields += ("terms_words", "terms_read_on")
    return {
        field: released_licence_id(receipt, "")
        if field == "licence_id"
        else receipt.get(field, "")
        for field in fields
    }


def _fsq_manifest(cache: Path, key: str, identity: str) -> tuple[Snapshot, str]:
    """Resolve one reviewed digest inside exactly one dated release namespace."""
    from .places_fsq.errors import PlacesFsqError
    from .places_fsq.releases import validate_release

    matches = sorted(local(cache, key).glob(f"*/manifests/index/{identity}.json"))
    if len(matches) != 1:
        raise AssemblyError("assembly_lineage_missing")
    directory = matches[0].parent.parent
    release = directory.parent.name
    try:
        validate_release(release)
    except PlacesFsqError:
        raise AssemblyError("assembly_lineage_missing") from None
    return read_snapshot(directory, identity), release


@dataclass
class Production:
    entries: tuple[Entry, ...]
    cache: Path
    review: Path
    root: Path
    transport: Transport
    clock: Callable[[], str]
    sleep: Callable[[float], None]
    seed: int
    environ: Mapping[str, str]
    fetcher: Callable[[], Any] | None = None
    reconciliation_selection: Selection | None = None
    pin_generation_config: Mapping[str, object] | None = None
    pin_rows: Sequence[Mapping[str, object]] = ()
    pin_auto_supply: bool = False
    pin_pending_reason: str = ""
    selected: dict[str, str] = field(default_factory=dict)
    receipts: dict[str, dict[str, Any]] = field(default_factory=dict)
    # The selection resolved by this read and its independently verified body hash.
    selection_reads: dict[str, tuple[str, str]] = field(default_factory=dict)
    tables: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    table_sources: dict[str, set[str]] = field(default_factory=dict)
    source_tables: dict[str, list[str]] = field(default_factory=dict)
    frame_result: FrameResult | None = None
    lines: list[str] = field(default_factory=list)
    fetched: Any = None
    files: dict[str, str] = field(default_factory=dict)
    data_files: dict[str, str] = field(default_factory=dict)
    audit: dict[str, Any] = field(default_factory=dict)
    stamp: str = ""
    draw_exclusions: list[dict[str, Any]] = field(default_factory=list)
    held_phases: dict[str, HeldRecord] = field(default_factory=dict)
    intake_refusal: str = ""
    # Proposed decision 0126: the closed profile, chosen before any stage, and
    # the units it omits in this run (fixed by run() before the first stage).
    profile: Profile = Profile.FULL
    omitted: frozenset[str] = frozenset()

    def adapters(self) -> dict[str, Callable[[], Mapping[str, str]]]:
        return {
            "intake_evidence": self.intake_evidence,
            "fetch_archive": self.fetch_archive,
            "investment_capture": self.investment_capture,
            "reviewed_selections": self.reviewed_selections,
            "frame": self.frame,
            "register_tables": self.register_tables,
            "routing": self.routing,
            "spine_graph": self.spine_graph,
            "additions": self.additions,
            "gis_property_singles": self.gis_property_singles,
            "fsq": self.fsq,
            "series_stage": self.series_stage,
            "heights": self.heights,
            "trade_reconciliation": self.trade_reconciliation,
            "busyness": self.busyness,
            "method_pins": self.method_pins,
            "final_audit": self.final_audit,
            "draw": self.draw,
            "reports": self.reports,
        }

    def run(self) -> tuple[str, ...]:
        from .assembly_refusals import stage_refusals

        with stage_refusals(self.lines, "require_complete"):
            if type(self.seed) is not int:
                raise AssemblyError("figure_seed_invalid")
            adapters = self.adapters()
            validate_inventory(adapters)
            paths = [
                local(self.cache, path) for item in INVENTORY for path in item.outputs
            ]
            graph = local(self.cache, "assembly/graph")
            for path in paths:
                path.unlink(missing_ok=True)
            if graph.exists():
                graph.rmdir()
            self.fetched = None
            self.lines.clear()
            self.files.clear()
            self.data_files.clear()
            self.tables.clear()
            self.held_phases.clear()
            self.source_tables.clear()
            self.table_sources.clear()
            self.receipts.clear()
            self.selection_reads.clear()
            self.selected.clear()
            self.audit.clear()
            self.frame_result = None
            self.intake_refusal = ""
            self.pin_pending_reason = ""
            self.profile = parse(self.profile)
            self.omitted = frozenset()
            # Persist the seed before the clock, review, cache or source reader.
            write_record(self.cache, "assembly/build.json", self._build_record())
            self.omitted = self._plan()
            self.stamp = self.clock()
            steps = tuple(
                Step(item.name, adapters[item.name], self._declared_outputs(item))
                for item in INVENTORY
            )
        try:
            completed = run_steps(self.cache, steps, lines=self.lines)
            from .assembly_reports import release_may_be_built

            with stage_refusals(self.lines, "require_complete"):
                release_may_be_built(self.audit, self.profile)
            return completed
        finally:
            self.held_phases.clear()

    def _build_record(self) -> dict[str, object]:
        """The seed, and the profile of a run that is not ``full``."""
        if self.profile is Profile.FULL:
            return {"figure_seed": self.seed}
        return {"figure_seed": self.seed, "profile": self.profile.value}

    def _plan(self) -> frozenset[str]:
        """The omitted units, from the state before the first stage runs."""
        from .stage import LOCAL_EXPECTATIONS_DIR

        if self.profile is Profile.FULL:
            return frozenset()
        expected = local(self.cache, LOCAL_EXPECTATIONS_DIR + "/PUB-71.json")
        if expected.is_symlink() or (expected.exists() and not expected.is_file()):
            raise AssemblyError("assembly_input_refused")
        pins = next(item for item in INVENTORY if item.name == "method_pins")
        return plan(
            self.profile,
            pub71_expected=expected.is_file(),
            pins_pending=not self._declared_outputs(pins),
            social_unconfirmed=self._social_unconfirmed(),
        )

    def _social_unconfirmed(self) -> bool:
        """The social-services slug is selected and its indicators are open."""
        from .additions.industry import indicators_unconfirmed
        from .release_profile import UNITS

        (key,) = UNITS["industry_additions"]
        entry = next((e for e in self.entries if e.key == key), None)
        return (
            entry is not None
            and not entry.skip_reason
            and indicators_unconfirmed(entry, self.review)
        )

    def _declared_outputs(self, item: InventoryItem) -> tuple[str, ...]:
        """The pending pin phase declares no outputs: it writes nothing.

        Ruling L-1494: unbound S2-T08 part B inputs never stop the live build.
        The phase records its closed pending reason and the gate refuses the
        pending build after reports, so the step owns no file in that state.
        """
        from .assembly_method_pins import pin_inputs_bound
        from .method_pin_config import configuration_pending

        if item.name == "method_pins" and not pin_inputs_bound(
            self.pin_generation_config, self.pin_rows
        ):
            if (
                not self.pin_auto_supply
                or self.pin_generation_config is None
                or configuration_pending(self.pin_generation_config)
            ):
                return ()
        return item.outputs

    def record(self, phase: str, value: object) -> dict[str, str]:
        if not isinstance(value, dict):
            raise AssemblyError("assembly_output_invalid")
        chain = {
            key: source_link(receipt, terms=phase not in {"draw", "draw_values"})
            for key, receipt in self.receipts.items()
        }
        name = "assembly/" + phase + ".json"
        envelope = {
            "method": "public-assembly." + phase,
            "method_version": "1",
            "source_chain": chain,
            **value,
            **(
                {
                    "table_sources": {
                        name: sorted(keys)
                        for name, keys in self.table_sources.items()
                        if name in value["tables"]
                    }
                }
                if "tables" in value
                else {}
            ),
        }
        if phase == "frame" and VERIFICATION_TABLE in value.get("tables", {}):
            body = place_review_body(value["tables"][VERIFICATION_TABLE])
            self.files.update(stage_place_review(self.cache, body))
            bind_place_review(envelope)
        result = write_record(self.cache, name, envelope)
        self.held_phases.pop(name, None)
        if isinstance(envelope.get("tables"), dict):
            self.held_phases[name] = HeldRecord.capture(envelope, result[name])
        self.files.update(result)
        return result

    def table(
        self, name: str, rows: Sequence[Mapping[str, Any]], sources: Sequence[str]
    ) -> None:
        if name in self.tables:
            raise AssemblyError("assembly_table_duplicate")
        if not sources or any(key not in self.receipts for key in sources):
            raise AssemblyError("assembly_lineage_missing")
        from .grids.population import PopulationTable

        if isinstance(rows, PopulationTable):
            # This sequence already owns its columns and file constants; copying
            # it here would restore the retained per-pixel dictionaries.
            self.tables[name] = cast("list[dict[str, Any]]", rows)
        else:
            self.tables[name] = [dict(row) for row in rows]
        self.table_sources[name] = set(sources)
        for key in sources:
            self.source_tables.setdefault(key, []).append(name)

    def raw(
        self, entry: Entry, *, standard_json: bool = False, family_archive: bool = False
    ) -> Any:
        digest = self.selected.get(entry.key, "")
        decode = None
        if family_archive:
            from .singles.families import decode_family_archive

            decode = decode_family_archive
        from .fetch.own_run import is_own_run_entry, is_tender_entry, own_run_cache

        if is_tender_entry(entry) and not is_own_run_entry(entry):
            raise AssemblyError("snapshot_selection_invalid")

        source_cache = (
            own_run_cache(self.cache) if is_own_run_entry(entry) else self.cache
        )
        payload, receipt = read_cached(
            source_cache, entry, digest=digest, decode=decode
        )
        self.receipts[entry.key] = receipt
        # read_cached has verified this receipt against the selected snapshot.
        self.selection_reads[entry.key] = (digest, str(receipt["sha256"]))
        if standard_json:
            return json.loads(
                read_snapshot(local(source_cache, entry.key), digest).body
            )
        return payload

    def routing(self) -> dict[str, str]:
        from .routing import build_routing

        return build_routing(self)

    def needed_frame(self) -> FrameResult:
        if self.frame_result is None:
            raise AssemblyError("assembly_frame_incomplete")
        return self.frame_result

    def intake_evidence(self) -> dict[str, str]:
        document = read_yaml(self.review / "s2_t29_sources.yaml")
        if not isinstance(document, dict):
            raise AssemblyError("assembly_intake_invalid")
        try:
            return write_intake_evidence(
                self.cache,
                document,
                self.seed,
                self.stamp or self.clock(),
                awards_selected=any(
                    entry.source_id == "awards_owner_scrape" and not entry.skip_reason
                    for entry in self.entries
                ),
            )
        except AssemblyError as exc:
            if str(exc) not in {
                "assembly_input_refused",
                "assembly_intake_invalid",
                "assembly_intake_bound",
                "assembly_seed_mismatch",
            }:
                raise
            # Preserve the refusal; an independent portal read can still run
            # in full. The refused workbook never enters a successful assembly.
            self.intake_refusal = str(exc)
            return write_record(
                self.cache,
                "assembly/intake_evidence.json",
                {
                    "method": "assembly-intake.v1",
                    "awards": {"state": "refused", "reason": self.intake_refusal},
                },
            )

    def fetch_archive(self) -> dict[str, str]:
        if self.fetcher is None:
            raise AssemblyError("assembly_fetch_unbound")
        self.fetched = self.fetcher()
        self.lines.extend(self.fetched.lines)
        if self.fetched.failure is not None:
            raise AssemblyError("assembly_fetch_refused")
        if self.intake_refusal:
            raise AssemblyError(self.intake_refusal)
        from .fetch.own_run import is_own_run_entry

        if any(
            entry.kind == "paged_cards"
            and not entry.skip_reason
            and not is_own_run_entry(entry)
            for entry in self.entries
        ):
            raise AssemblyError("assembly_tender_pages_incomplete")
        return self.record(
            "fetch_archive",
            {
                "lines": self.fetched.lines,
                "manifests": self.fetched.manifests,
                "unavailable": self.fetched.unavailable,
                "tender_archives": {},
            },
        )

    def investment_capture(self) -> dict[str, str]:
        from .fetch.build import _archive_investment_attempts
        from .investment_contracts import EvidenceAuditEntry

        if self.fetched is None:
            raise AssemblyError("assembly_fetch_unbound")
        from .assembly_milestones import load_milestones

        milestones = load_milestones(self.cache, self.entries)
        audits: list[EvidenceAuditEntry] = []
        failure = _archive_investment_attempts(
            self.entries,
            list(self.fetched.investment_attempts),
            self.cache,
            self.clock,
            self.lines,
            audit_history=True,
            audit_entries=audits,
            milestones=milestones,
        )
        if failure is not None:
            raise AssemblyError("assembly_investment_refused")
        return self.record(
            "investment_capture",
            {"attempts": self.fetched.investment_attempts, "audit": audits},
        )

    def reviewed_selections(self) -> dict[str, str]:
        selected = reviewed_selections(self.cache)
        unavailable = self.fetched.unavailable if self.fetched else ()
        selected = {
            key: digest for key, digest in selected.items() if key not in unavailable
        }
        from .confirm_s2_t13 import (
            completion_evidence,
            load_confirmation,
            own_run_pending,
        )
        from .fetch.own_run import is_own_run_entry, is_tender_entry, own_run_cache

        if any(
            is_tender_entry(entry) and not is_own_run_entry(entry)
            for entry in self.entries
        ):
            raise AssemblyError("snapshot_selection_invalid")

        confirmation = (
            load_confirmation(self.review / "s2_t13_confirmation.yaml")
            if any(is_own_run_entry(entry) for entry in self.entries)
            else None
        )
        if not selected and (
            not self.entries
            or not all(
                entry.key in unavailable
                or (
                    confirmation is not None
                    and own_run_pending(confirmation, entry, None)
                )
                for entry in self.entries
            )
        ):
            raise AssemblyError("snapshot_selection_invalid")
        keys = {entry.key for entry in self.entries}
        investment_keys = {
            entry.key + "/evidence"
            for entry in self.entries
            if entry.source_id in {"fdi_projects", "investqa_pages"}
        }
        keys |= investment_keys
        if set(selected) - keys:
            raise AssemblyError("snapshot_selection_invalid")
        from .assembly_native import NATIVE_SOURCES, read_native
        from .release_profile import source_units

        omitted = source_units(self.omitted)
        for entry in self.entries:
            if entry.key in unavailable:
                continue
            if entry.source_id in NATIVE_SOURCES and entry.key in selected:
                read_native(self, entry, selected[entry.key])
                continue
            if entry.skip_reason or entry.kind == "besttime":
                continue
            if entry.kind == "citation_only":
                path = local(self.cache, entry.key + "/citation.json")
                if not path.exists():
                    continue
                try:
                    citation = read_object(path.parent, path.name)
                except AssemblyError:
                    raise AssemblyError("assembly_citation_invalid") from None
                if (
                    citation.get("key") != entry.key
                    or citation.get("source_id") != entry.source_id
                ):
                    raise AssemblyError("assembly_lineage_missing")
                self.receipts[entry.key] = citation
                continue
            if entry.key not in selected:
                if entry.key in omitted:
                    continue
                if confirmation is not None and own_run_pending(
                    confirmation, entry, None
                ):
                    continue
                raise AssemblyError("snapshot_selection_invalid")
            source_cache = (
                own_run_cache(self.cache) if is_own_run_entry(entry) else self.cache
            )
            directory = local(source_cache, entry.key)
            stored_key = entry.key
            if entry.key in {"places_ovt", "bldg_ovt"}:
                stored_key = entry.key + "/listing"
                directory = local(self.cache, stored_key)
            if entry.key == "places_fsq/copy":
                snapshot, _ = _fsq_manifest(self.cache, entry.key, selected[entry.key])
            else:
                snapshot = read_snapshot(directory, selected[entry.key])
            if (
                snapshot.sidecar.get("key") != stored_key
                or snapshot.sidecar.get("source_id") != entry.source_id
            ):
                raise AssemblyError("assembly_lineage_missing")
            if entry.key in omitted:
                # A pinned input of an omitted unit is verified, never bound.
                continue
            receipt = snapshot.sidecar
            if entry.source_id not in {"places_ovt", "bldg_ovt"}:
                try:
                    # Match the same storage key checked above, including listings.
                    receipt = relabel_receipt(replace(entry, key=stored_key), receipt)
                except ReceiptRelabelError as exc:
                    raise AssemblyError("assembly_lineage_missing") from exc
            self.receipts[entry.key] = receipt
            self.selection_reads[entry.key] = (selected[entry.key], snapshot.sha256)
            if is_own_run_entry(entry):
                assert confirmation is not None
                completion_evidence(confirmation, entry, receipt)
                from .assembly_tenders import verify_archive_terms, verify_intake_match

                verify_archive_terms(snapshot.body, snapshot.sidecar)
                verify_intake_match(
                    self.cache, snapshot.body, self.stamp or self.clock()
                )
            if entry.source_id in {"fdi_projects", "investqa_pages"}:
                from .assembly_native import read_investment

                evidence_identity = selected.get(entry.key + "/evidence")
                if evidence_identity is None:
                    raise AssemblyError("assembly_investment_review_missing")
                read_investment(self, entry, snapshot.sha256, evidence_identity)
        self.selected = selected
        from .investment_build import page_public_totals

        return self.record(
            "reviewed_selections",
            {
                "selected": self.selected,
                "tables": self.tables.copy(),
                "page_public_totals": page_public_totals(
                    self.tables.get("pub_investqa_page", [])
                ),
            },
        )

    def frame(self) -> dict[str, str]:
        from .building_inputs import (
            BUILDING_MANIFEST_RELATIVE,
            BuildingError,
            invalidate_buildings,
            verify_building_manifest,
        )
        from .frame.municipality_output import (
            MUNICIPALITY_OUTPUT,
            write_municipality_output,
        )
        from .heights.model import BUILDINGS_RELATIVE
        from .places.integrate import areas_before_stage, build_lines

        invalidate_buildings(self.cache)
        with build_lines(self.lines):
            areas_before_stage(self.cache, self.lines, self.review)
        try:
            with build_lines(self.lines):
                result = build_public_frame(
                    self.cache,
                    self.entries,
                    self.review,
                    selections=self.selected,
                    build_date=datetime.fromisoformat(
                        self.stamp or self.clock().replace("Z", "+00:00")
                    ).date(),
                )
        except BuildingError as exc:
            self.lines.append(f"FAIL buildings check={exc.name}")
            if exc.name == "building_frame_absent":
                raise AssemblyError("assembly_frame_incomplete") from None
            raise
        if any(
            not result.tables.get(name)
            for name in ("municipality", "zone", "district", "grid_cell")
        ):
            raise AssemblyError("assembly_frame_incomplete")
        self.frame_result = result
        building = local(self.cache.parent, BUILDINGS_RELATIVE)
        if not building.is_file():
            raise AssemblyError("assembly_buildings_incomplete")
        verify_building_manifest(self.cache, self.entries, self.selected, building)
        building_paths = {
            name: file_hash(local(self.cache.parent, name))
            for name in (BUILDINGS_RELATIVE, BUILDING_MANIFEST_RELATIVE)
        }
        self.data_files.update(building_paths)
        write_municipality_output(
            self.cache, result.tables["municipality"], result.sources
        )
        paths = {
            MUNICIPALITY_OUTPUT.as_posix(): file_hash(self.cache / MUNICIPALITY_OUTPUT)
        }
        for filename in (
            "pub_place.jsonl",
            "pub_place_verification.jsonl",
            "place_points.json",
            "build_report.json",
            "flagship_check.json",
        ):
            name = "places_s2_t06/" + filename
            path = local(self.cache, name)
            if not path.is_file():
                raise AssemblyError("assembly_places_incomplete")
            paths[name] = file_hash(path)
        self.files.update(paths)
        # Only frame-returned tables are credited; registry declarations alone
        # cannot supply a released table or a source-to-table edge.
        for name, rows in result.tables.items():
            sources = [
                e.key
                for e in self.entries
                # Grid sources are keyed by their entry key (one per month or
                # band), the other frame sources by their source id.
                if (e.source_id in result.sources or e.key in result.sources)
                and name in e.release_tables
            ]
            if sources:
                self.table(name, rows, sources)
        place_keys = tuple(
            e.key
            for e in self.entries
            if e.source_id == "places_ovt" and e.key in self.receipts
        )
        if place_keys:
            self.table("pub_place", self.read_places(), place_keys)
            verification = [
                json.loads(line)
                for line in local(
                    self.cache, "places_s2_t06/pub_place_verification.jsonl"
                )
                .read_text(encoding="utf-8")
                .splitlines()
            ]
            # Both fetch entries declare this output for place membership.
            # record() adds its reviewed source only to the frame envelope.
            self.table(VERIFICATION_TABLE, verification, place_keys)
        building_keys = [
            e.key
            for e in self.entries
            if e.source_id == "bldg_ovt"
            and e.key in self.receipts
            and "gazetteer" in e.release_tables
        ]
        if "gazetteer" in self.tables:
            for key in building_keys:
                self.table_sources["gazetteer"].add(key)
                self.source_tables.setdefault(key, []).append("gazetteer")
        return self.record(
            "frame",
            {
                "tables": {
                    **result.tables,
                    **{
                        name: self.tables[name]
                        for name in ("pub_place", "pub_place_verification")
                        if name in self.tables
                    },
                },
                "sources": result.sources,
                "report": result.report,
                "files": paths,
                "data_files": building_paths,
            },
        )

    def register_tables(self) -> dict[str, str]:
        """Consume the lead-staged, pin-verified register projection bundle."""
        from .registers.bundle import BUNDLE, PIN, load_bundle
        from .registers.contracts import REGISTRY_KEYS

        cells = frozenset(
            int(row["cell"]) for row in self.needed_frame().tables["grid_cell"]
        )
        directory, pin = local(self.cache, BUNDLE), local(self.cache, PIN)
        if "register_tables" in self.omitted:
            # A staged bundle is still verified in full; its tables are not used.
            if any(path.exists() or path.is_symlink() for path in (directory, pin)):
                load_bundle(directory, pin, cells)
            return self._omit("register_tables")
        bundle = load_bundle(directory, pin, cells)
        for item in bundle.receipts:
            if item["use"] != "current":
                continue
            receipt = dict(item["receipt"])
            # A register file has no fetch address; the reviewed capture digest
            # stands as the snapshot identity used by the figure draw.
            receipt["fetch_url"] = ""
            receipt["sha256"] = item["receipt_sha256"]
            self.receipts[str(receipt["key"])] = receipt
        sources = tuple(sorted(REGISTRY_KEYS.values()))
        row_sources = {
            name: [REGISTRY_KEYS[str(row["source_id"])] for row in rows]
            for name, rows in bundle.tables.items()
        }
        for name, rows in bundle.tables.items():
            self.table(name, rows, sources)
        self.files.update(
            {
                PIN: bundle.pin_sha256,
                BUNDLE + "/manifest.json": bundle.manifest_sha256,
                **{
                    BUNDLE + "/tables/" + name + ".parquet": digest
                    for name, digest in bundle.table_sha256.items()
                },
            }
        )
        return self.record(
            "register_tables",
            {
                "manifest_sha256": bundle.manifest_sha256,
                "frame_sha256": bundle.manifest["frame_sha256"],
                "release_kind": bundle.manifest["release_kind"],
                "tables": {name: self.tables[name] for name in bundle.tables},
                "table_files": bundle.table_sha256,
                "row_sources": row_sources,
                "receipts": [
                    {
                        "key": item["key"],
                        "source_id": item["receipt"]["source_id"],
                        "use": item["use"],
                        "period": item["receipt"]["period"],
                        "receipt_sha256": item["receipt_sha256"],
                    }
                    for item in bundle.receipts
                ],
                "snapshot_coverage": bundle.coverage,
                "field_absences": bundle.manifest["field_absences"],
                "activity_check": bundle.manifest["activity_check"],
            },
        )

    def _omit(self, unit: str) -> dict[str, str]:
        """Proposed decision 0126: the phase publishes nothing, visibly."""
        self.lines.append("NO_DATA " + unit + " " + absence(unit)["reason"])
        return self.record(unit, {**absence(unit), "tables": {}})

    def spine_graph(self) -> dict[str, str]:
        from .review.activity import (
            SpineError,
            basket_membership,
            load_activity_inputs,
            read_activity_rows,
        )
        from .review.graph import build_graph, read_allowlist, write_graph

        activities, _, _ = read_activity_rows(self.cache, self.entries, self.selected)
        try:
            baskets_bytes = (self.review / "baskets.yaml").read_bytes()
            baskets = parse_yaml(baskets_bytes)
            playbook, suppliers = basket_membership(baskets, activities)
        except (SpineError, OSError, RegistryError, KeyError, TypeError) as error:
            raise AssemblyError("assembly_membership_invalid") from error
        inputs = load_activity_inputs(
            self.cache,
            playbook,
            supplier_membership=suppliers,
            registry=self.entries,
            review_path=self.review / "activity_spine.csv",
            selections=self.selected,
        )
        places = self.read_places()
        categories = tuple(
            sorted({str(row["category"]) for row in places if row.get("category")})
        )
        graph = build_graph(
            inputs.spine,
            inputs.activities,
            inputs.classes,
            read_allowlist(self.review / "category_allowlist.csv"),
            categories,
            self.entries,
            mode="release",
        )
        directory = local(self.cache, "assembly/graph")
        # The graph writer refuses replacement; a rebuild uses its own staged
        # output and the existing complete directory is never taken as evidence.
        if directory.exists():
            raise AssemblyError("assembly_graph_exists")
        node, edge = write_graph(
            graph, directory, registry=self.entries, mode="release"
        )
        result = self.record(
            "spine_graph",
            {
                "spine": inputs.spine,
                "membership": {
                    "playbook_codes": playbook,
                    "supplier_codes": suppliers.codes,
                    "supplier_classes": sorted({code[:4] for code in suppliers.codes}),
                    "baskets_sha256": sha256(baskets_bytes).hexdigest(),
                },
                "manifest": inputs.manifest,
                "left_out": inputs.left_out,
            },
        )
        result.update(
            {p.relative_to(self.cache).as_posix(): file_hash(p) for p in (node, edge)}
        )
        self.files.update(result)
        return result

    def read_places(self) -> list[dict[str, Any]]:
        name = "places_s2_t06/pub_place.jsonl"
        if name not in self.files:
            raise AssemblyError("assembly_places_incomplete")
        bound_files(self.cache, {name: self.files[name]})
        rows = [
            json.loads(line)
            for line in local(self.cache, name).read_text(encoding="utf-8").splitlines()
        ]
        if any(not isinstance(row, dict) for row in rows):
            raise AssemblyError("assembly_places_incomplete")
        return rows

    def additions(self) -> dict[str, str]:
        from .additions.build import build_additions
        from .additions.common import ADDITION_FAMILIES
        from .release_profile import source_units

        omitted = source_units(self.omitted)
        selected = {
            e.key: self.selected[e.key]
            for e in self.entries
            if e.source_id in ADDITION_FAMILIES
            and not e.skip_reason
            and e.key not in omitted
        }
        self._validate_omitted_additions(omitted)
        if any(
            entry.source_id == "prop_resi_units" and entry.key in selected
            for entry in self.entries
        ):
            from .assembly_layers import check_property_districts

            check_property_districts(self)
        output = build_additions(
            self.cache,
            self.entries,
            selected,
            self.review,
            self.review,
            local(self.cache, "additions"),
        )
        manifest = read_object(output, "manifest.json")
        files = {}
        for item in manifest["tables"]:
            name = "additions/current/tables/" + item["name"] + ".parquet"
            files[name] = item["sha256"]
        bound_files(self.cache, files)
        if manifest["pending_slugs"]:
            raise AssemblyError("assembly_additions_pending")
        from .review.cache_fixture import read_parquet
        from .series.establishment import sec_hr_size_establishment_rows
        from .series.parse import confirmed_rows, selected_source

        size_entry = next(
            (
                item
                for item in self.entries
                if item.key == "sec_hr_size"
                and not item.skip_reason
                and item.key in self.selected
            ),
            None,
        )
        size_rows: list[dict[str, Any]] = []
        if size_entry is not None:
            raw, size_receipt = selected_source(
                self.cache, size_entry, self.selected[size_entry.key]
            )
            size_rows = sec_hr_size_establishment_rows(confirmed_rows(size_entry, raw))
            for row in size_rows:
                row["source_key"] = size_entry.key
            self.receipts[size_entry.key] = size_receipt

        names = []
        by_name: dict[str, tuple[dict[str, Any], ...]] = {}
        for item in manifest["tables"]:
            name = item["name"]
            by_name[name] = read_parquet(
                local(
                    self.cache, "additions/current/tables/" + name + ".parquet"
                ).read_bytes()
            )
        if size_rows:
            by_name["pub_establishment_size"] = (
                *by_name.get("pub_establishment_size", ()),
                *size_rows,
            )
        for name, rows in by_name.items():
            sources = tuple(sorted({str(row["source_key"]) for row in rows}))
            if not sources:
                sources = tuple(
                    sorted(
                        e.key
                        for e in self.entries
                        if e.key in selected and name in e.release_tables
                    )
                )
            self.table(name, rows, sources)
            names.append(name)
        self.files.update(files)
        return self.record(
            "additions",
            {
                "manifest": manifest,
                "files": files,
                "tables": {name: self.tables[name] for name in names},
            },
        )

    def _validate_omitted_additions(self, omitted: Mapping[str, str]) -> None:
        """A selected export of an omitted slug keeps its published shape."""
        from .additions.build import _cached_export
        from .additions.industry import validate_unlabelled

        for entry in self.entries:
            if entry.key in omitted and entry.key in self.selected:
                raw, _ = _cached_export(self.cache, entry, self.selected[entry.key])
                validate_unlabelled(entry, raw, self.review)

    def gis_property_singles(self) -> dict[str, str]:
        from .assembly_layers import build_layers

        before = dict(self.tables)
        bulletin_coverage = build_layers(self)
        names = {
            name for name, rows in self.tables.items() if before.get(name) is not rows
        }
        return self.record(
            "gis_property_singles",
            {
                "tables": {name: self.tables[name] for name in sorted(names)},
                "source_tables": self.source_tables,
                "bulletin_coverage": bulletin_coverage,
            },
        )

    def fsq(self) -> dict[str, str]:
        from .places_fsq.assemble import build_places
        from .places_fsq.constants import ATTRIBUTION, RELEASE_KEY
        from .places_fsq.policy import PlaceStandIn, assert_policy, load_mapping
        from .places_fsq.select import FRAME_BOX

        if "fsq" in self.omitted:
            return self._omit("fsq")
        row = next((e for e in self.entries if e.key == RELEASE_KEY), None)
        if row is None or row.key not in self.selected:
            raise AssemblyError("assembly_fsq_missing")
        snapshot, release = _fsq_manifest(self.cache, row.key, self.selected[row.key])
        manifest = json.loads(snapshot.body)
        if manifest.get("release") != release:
            raise AssemblyError("assembly_fsq_missing")
        assert_policy(self.review / "places_fsq_policy.yaml")
        paths = {}
        hashes = {}
        for item in manifest["files"]:
            name, digest = item["name"], item["sha256"]
            if name in paths:
                raise AssemblyError("assembly_output_invalid")
            paths[name] = read_snapshot(
                local(self.cache, f"{row.key}/{release}/files"), digest
            ).path
            hashes[name] = digest
        places = self.read_places()
        standins = tuple(
            PlaceStandIn(
                str(r["place_id"]),
                str(r["name"]),
                r["name_ar"],
                float(r["lon"]),
                float(r["lat"]),
                False,
            )
            for r in places
        )
        categories = frozenset(str(r["category"]) for r in places if r.get("category"))
        result = build_places(
            files=paths,
            expected_sha256=hashes,
            frame=FRAME_BOX,
            grid=self.needed_frame().tables["grid_cell"],
            places=standins,
            mapping=load_mapping(self.review / "places_fsq_categories.csv", categories),
            labels=(),
            min_edit_distance=1,
            release=release,
            attribution=manifest["attribution"],
            receipt_sha256=snapshot.sha256,
        )
        self.table("pub_place_fsq", [asdict(r) for r in result.rows], (row.key,))
        if result.release != release or manifest["attribution"] != ATTRIBUTION:
            raise AssemblyError("assembly_fsq_missing")
        return self.record(
            "fsq",
            {
                "tables": {"pub_place_fsq": self.tables["pub_place_fsq"]},
                "coverage": result.coverage,
                "release": result.release,
                "receipt_sha256": snapshot.sha256,
            },
        )

    def series_stage(self) -> dict[str, str]:
        from .completeness import receipt_valid
        from .series.figures import build_series
        from .series.frame import frame_municipalities
        from .series.parse import FIELD_MAP
        from .series.support import SUPPORT_KEYS

        selected = {
            e.source_id: self.selected[e.key]
            for e in self.entries
            if e.source_id in FIELD_MAP and not e.skip_reason
        }
        result = build_series(
            self.cache,
            self.entries,
            selected,
            municipalities=frame_municipalities(self.cache)
            if any(source.startswith("lic_") for source in selected)
            else (),
            supporting_selected={
                key: self.selected[key] for key in SUPPORT_KEYS if key in self.selected
            },
        )
        from .series.figures import validate_figure

        # build_series has cleared series/regression; the unowned figures are
        # written after it and compared by final_audit.
        section10 = self.section10()
        names = sorted(
            {table for source in selected for table, _ in FIELD_MAP[source].values()}
        )
        minimum = next((e for e in self.entries if e.key == "ref_min_wage"), None)
        minimum_valid = (
            minimum is not None
            and minimum.key in self.receipts
            and receipt_valid(minimum, self.receipts[minimum.key])
        )
        if minimum_valid and "pub_wage_table" not in names:
            names.append("pub_wage_table")
        produced = {}
        row_sources = {}
        by_source = series_sources(self.entries)
        for name in names:
            relative = "series/internal/" + name + ".json"
            path = local(self.cache, relative)
            if not path.is_file():
                if name != "pub_wage_table" or not minimum_valid:
                    continue
                envelope: dict[str, Any] = {
                    "rows": [],
                    "source_chain": [],
                    "row_sources": [],
                }
            else:
                envelope = read_object(self.cache, relative)
                validate_figure(envelope)
                self.files[relative] = file_hash(path)
            keys = []
            for source in envelope["source_chain"]:
                entry = by_source[source["source_id"]]
                snapshot = read_snapshot(
                    local(self.cache, entry.key), self.selected[entry.key]
                )
                if source["sha256"] != snapshot.sha256:
                    raise AssemblyError("assembly_lineage_missing")
                self.receipts[entry.key] = snapshot.sidecar
                self.selection_reads[entry.key] = (
                    self.selected[entry.key],
                    snapshot.sha256,
                )
                keys.append(entry.key)
            rows = list(envelope["rows"])
            sources = list(envelope["row_sources"])
            if name == "pub_wage_table" and minimum_valid:
                keys.append("ref_min_wage")
                for indicator, value in STATUTORY_MINIMUM_QAR:
                    rows.append(
                        {
                            "table_code": "ref_min_wage",
                            "period": "2020",
                            "breakdown_key": "ALL",
                            "indicator": indicator,
                            "unit": "QAR",
                            "value": value,
                            "source_id": "ref_min_wage",
                        }
                    )
                    sources.append("ref_min_wage")
            self.table(name, rows, tuple(keys))
            produced[name] = self.tables[name]
            row_sources[name] = sources
        output = self.record(
            "series_stage",
            {
                **result,
                "tables": produced,
                "row_sources": row_sources,
                "section10": list(section10),
            },
        )
        # run_stage names a missing required (owned) figure as the mismatch.
        # Unowned section 10 figures stay in ``missing`` and final_audit
        # compares them after every producer has run.
        if result["mismatch"]:
            raise AssemblyError("assembly_regression_refused")
        return output

    def section10(self) -> tuple[str, ...]:
        """Section 10 figures from their selected snapshots; none selected, none written."""
        from .places.fetch import FILE_KEYS
        from .series.section10 import SECTION10_REFUSED, SOURCES, Input, produce

        inputs: dict[str, Input] = {}
        try:
            for entry in self.entries:
                if (
                    entry.source_id not in SOURCES
                    or entry.skip_reason
                    or entry.key not in self.selected
                    # The places listing is not the places file PUB-73 reads.
                    or (entry.source_id == "places_ovt" and entry.key not in FILE_KEYS)
                ):
                    continue
                if entry.source_id in inputs:
                    raise ValueError("duplicate_source")
                if entry.source_id == "places_ovt":
                    # The verified snapshot path; its bytes are read by DuckDB.
                    snapshot = read_snapshot(
                        local(self.cache, entry.key), self.selected[entry.key]
                    )
                    receipt = snapshot.sidecar
                    if (receipt.get("key"), receipt.get("source_id")) != (
                        entry.key,
                        entry.source_id,
                    ):
                        raise ValueError("places_receipt_mismatch")
                    inputs[entry.source_id] = (entry, snapshot.path, receipt)
                    continue
                payload = self.raw(entry)
                inputs[entry.source_id] = (entry, payload, self.receipts[entry.key])
            withheld = frozenset({"PUB-71"} if "pub71" in self.omitted else ())
            return produce(self.cache, self.review, inputs, withheld=withheld)
        except (ValueError, KeyError, TypeError):
            raise AssemblyError(SECTION10_REFUSED) from None

    def heights(self) -> dict[str, str]:
        from .building_inputs import BUILDING_MANIFEST_RELATIVE
        from .heights.model import (
            BUILDINGS_RELATIVE,
            HEIGHTS_FILE,
            HEIGHTS_RELATIVE,
            MANIFEST_FILE,
        )
        from .heights.step import build_heights

        # The existing asset convention is relative to the data directory.
        building = local(self.cache.parent, BUILDINGS_RELATIVE)
        output = local(self.cache.parent, HEIGHTS_RELATIVE)
        # Earlier outputs are removed here, outside the producer, so only files
        # this invocation wrote can be hashed and recorded as built.
        for name in (HEIGHTS_FILE, MANIFEST_FILE):
            (output / name).unlink(missing_ok=True)
        build_heights(
            self.cache,
            self.entries,
            building,
            output,
            self.lines,
            terms_attempts=tuple(self.fetched.terms_attempts) if self.fetched else (),
            selections=self.selected,
            unavailable=self.fetched.unavailable if self.fetched else (),
        )
        if not all((output / name).is_file() for name in (HEIGHTS_FILE, MANIFEST_FILE)):
            raise AssemblyError("assembly_heights_incomplete")
        paths = {
            name: file_hash(output / name) for name in (HEIGHTS_FILE, MANIFEST_FILE)
        }
        self.data_files.update(
            {HEIGHTS_RELATIVE + "/" + name: digest for name, digest in paths.items()}
        )
        building_paths = {
            name: file_hash(local(self.cache.parent, name))
            for name in (BUILDINGS_RELATIVE, BUILDING_MANIFEST_RELATIVE)
        }
        self.data_files.update(building_paths)
        return self.record(
            "heights",
            {"state": "built", "files": paths, "building_files": building_paths},
        )

    def trade_reconciliation(self) -> dict[str, str]:
        from .trade_reconciliation import build_reconciliation, load_selection

        selection = self.reconciliation_selection
        if selection is None:
            selection = load_selection()
        if selection is None:
            return self.record(
                "trade_reconciliation",
                {"state": "NO_DATA", "reason": "comparison_selection_absent"},
            )
        reason = selection.comparison_block_reason()
        if reason is not None:
            return self.record(
                "trade_reconciliation", {"state": "NO_DATA", "reason": reason}
            )
        from .comtrade.policy import Policy

        policy = next(
            (
                e.comtrade_policy
                for e in self.entries
                if isinstance(e.comtrade_policy, Policy)
            ),
            None,
        )
        if policy is not None:
            selection.require_comtrade_manifest(
                self.receipts.get("un_comtrade", {}).get("sha256")
            )
        digest = build_reconciliation(self.cache, selection, comtrade_policy=policy)
        manifest_name = "trade_reconciliation/" + digest + ".manifest.json"
        manifest = read_object(self.cache, manifest_name)
        self.files[manifest_name] = digest
        self.files["trade_reconciliation/" + manifest["output_sha256"] + ".json"] = (
            manifest["output_sha256"]
        )
        bound_files(self.cache, self.files)
        return self.record("trade_reconciliation", {"state": "built", "sha256": digest})

    def busyness(self) -> dict[str, str]:
        from .busyness.build import build_busyness, verified_besttime_hold
        from .busyness.keys import (
            BESTTIME_ABSENCE_COVERAGE,
            both_keys_present,
            ordinary_keyless_absence,
            retained_evidence_kinds,
        )
        from .busyness.security import assert_clean

        if "busyness" in self.omitted:
            # No provider request is made; the secret-output check still runs.
            assert_clean(self.environ, self.lines)
            return self._omit("busyness")
        eligible = [
            entry
            for entry in self.entries
            if entry.kind == "besttime" and not entry.skip_reason
        ]
        keyless = False
        venue_count = 0
        if eligible and not both_keys_present(self.environ):
            from .busyness.review import VENUE_FILE, load_venues

            venue_count = len(load_venues(self.review / VENUE_FILE))
            keyless = ordinary_keyless_absence(self.environ, venue_count)
        results = {}
        skipped = False
        for entry in eligible:
            kinds = retained_evidence_kinds(
                local(self.cache, entry.key),
                memory_receipt=entry.key in self.receipts,
                memory_table=bool(self.source_tables.get(entry.key)),
            )
            if keyless and kinds:
                held = verified_besttime_hold(self.cache, entry.key)
                if held is None:
                    raise AssemblyError("assembly_output_invalid")
                results[entry.key] = held[0]
                continue
            if keyless:
                skipped = True
                continue
            results[entry.key] = build_busyness(
                entry,
                self.transport,
                self.cache,
                self.clock,
                self.environ,
                self.review,
            )
        tables = {}
        from .fetch.receipts import sha256_hex

        for entry in self.entries:
            if entry.key not in results:
                continue
            name = entry.key + "/manifest.json"
            manifest_body = local(self.cache, name).read_bytes()
            if sha256_hex(manifest_body.removesuffix(b"\n")) != results[entry.key]:
                raise AssemblyError("assembly_output_invalid")
            manifest = read_object(self.cache, name)
            snapshot = read_snapshot(
                local(self.cache, entry.key), manifest["table_sha256"]
            )
            self.receipts[entry.key] = snapshot.sidecar
            rows = [
                json.loads(line) for line in snapshot.body.decode("utf-8").splitlines()
            ]
            self.table("pub_venue_busyness", rows, (entry.key,))
            tables["pub_venue_busyness"] = self.tables["pub_venue_busyness"]
            self.files[name] = file_hash(local(self.cache, name))
            self.files[snapshot.path.relative_to(self.cache).as_posix()] = (
                snapshot.sha256
            )
        assert_clean(self.environ, self.lines, ordinary_nonempty=venue_count > 0)
        recorded = {"manifests": results, "tables": tables}
        if skipped:
            recorded["coverage"] = BESTTIME_ABSENCE_COVERAGE
        return self.record("busyness", recorded)

    def method_pins(self) -> dict[str, str]:
        from .assembly_method_pins import (
            PIN_INPUTS_MISSING,
            pin_inputs_bound,
            write_pin_pair,
        )
        from .method_pin_config import configuration_pending
        from .method_pin_rows import collect_pin_rows

        pin_rows = self.pin_rows
        if (
            self.pin_auto_supply
            and self.pin_generation_config is not None
            and not pin_rows
        ):
            if configuration_pending(self.pin_generation_config):
                self.pin_pending_reason = "pin_configuration_pending"
                return {}
            pin_rows = collect_pin_rows(self, self.pin_generation_config)

        if not pin_inputs_bound(self.pin_generation_config, pin_rows):
            # Ruling L-1494: unbound S2-T08 part B inputs write no pair and
            # never stop the live build; the closed pending reason is recorded
            # for the build report and the gate refuses the pending build.
            self.pin_pending_reason = PIN_INPUTS_MISSING
            return {}
        output = write_pin_pair(self.cache, self.pin_generation_config, pin_rows)
        self.files.update(output)
        return {
            **self.record("method_pins", {"outputs": sorted(output)}),
            **output,
        }

    def final_audit(self) -> dict[str, str]:
        from .assembly_reports import gather_audit
        from .stage import run_stage

        bound_files(self.cache, self.files)
        bound_files(self.cache.parent, self.data_files)
        self._check_profile()
        # Every section 10 record produced in this run (series_stage cleared
        # the folder) is compared again; one the series stage does not own is
        # compared only here. A figure no producer wrote stays not measured.
        section = run_stage(self.cache, evidence=True)
        if section.mismatch or section.unrecorded:
            raise AssemblyError("assembly_regression_refused")
        # The audit reports this complete comparison, not the series stage's
        # earlier one, which ran before the unowned figures were written.
        self.audit = {
            **gather_audit(self),
            "regressions": {"missing": list(section.missing), "mismatch": ""},
        }
        return self.record("final_audit", self.audit)

    def _check_profile(self) -> None:
        """The bound profile and its plan, checked again before the audit."""
        from .registers.bundle import _TABLES
        from .release_profile import source_units

        if self.profile is Profile.FULL:
            # full is the assembly as it was: nothing may be omitted.
            if self.omitted:
                raise AssemblyError("assembly_profile_mismatch")
            return
        bound = read_object(self.cache, "assembly/build.json")
        if bound != self._build_record() or self.omitted != self._plan():
            raise AssemblyError("assembly_profile_mismatch")
        omitted_tables = {
            "register_tables": _TABLES,
            "busyness": ("pub_venue_busyness",),
            "fsq": ("pub_place_fsq",),
        }
        for unit, names in omitted_tables.items():
            if unit in self.omitted and set(names) & self.tables.keys():
                raise AssemblyError("assembly_output_invalid")
        keys = source_units(self.omitted).keys()
        if keys & (self.receipts.keys() | self.source_tables.keys()):
            raise AssemblyError("assembly_output_invalid")

    def draw(self) -> dict[str, str]:
        from .assembly_reports import draw_tables
        from .draw import draw

        figures = draw(
            draw_tables(self), self.seed, local(self.cache, "assembly/build.json")
        )
        output = self.record(
            "draw",
            {
                "figure_ids": [f.figure_id for f in figures],
                "figure_seed": self.seed,
                "excluded_tables": self.draw_exclusions,
            },
        )
        output.update(
            self.record(
                "draw_values",
                {"seed": self.seed, "figures": [asdict(f) for f in figures]},
            )
        )
        output.update(
            write_record(
                self.cache,
                "assembly/draw_review_values.json",
                [asdict(f) for f in figures],
            )
        )
        output["assembly/build.json"] = file_hash(
            local(self.cache, "assembly/build.json")
        )
        self.files.update(output)
        return output

    def reports(self) -> dict[str, str]:
        from .assembly_reports import write_reports

        return write_reports(self)


def series_sources(entries: Sequence[Entry]) -> dict[str, Entry]:
    """Pin citation series lineage to parent rows; retain other last-row wins."""
    from .assembly_sources import CITATIONS

    return {
        entry.source_id: entry
        for entry in entries
        if entry.source_id not in CITATIONS or entry.key == entry.source_id
    }
