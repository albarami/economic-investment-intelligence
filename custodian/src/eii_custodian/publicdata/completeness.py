"""Pure, independent Public-pack evidence checks (PUB-04/13/85, DAT-106).

Inputs are already loaded by the caller. No cache discovery, transport, release
selection or successful-fetch inference occurs here. Part B supplies the joined
tasks' component inventories and verified output/table references.
"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Mapping, Sequence, Set
from dataclasses import dataclass, replace
from datetime import datetime

from eii_custodian.publicdata.fetch.private_use import align_private_use_expected
from eii_custodian.publicdata.fetch.receipts import sidecar_for
from eii_custodian.publicdata.fetch.registry import (
    _SKIP_LICENCE,
    _SKIP_TERMS,
    HELD_LAYERS,
    Entry,
    RegistryError,
    citation_sibling,
    held_layer_rows,
    held_skip_reason,
)
from eii_custodian.publicdata.fetch.relabels import (
    ReceiptRelabelError,
    reader_relabel_reason,
    relabel_receipt,
)

from .assembly_sources import CITATIONS

REGISTER_IDS = frozenset({"biz_register", "fc_register"})
# family_period_bounds writes this shape and no other note for published_label.
_LABEL_NOTE = re.compile(r"\Adistinct labels (?:0|[1-9][0-9]*)\Z")
# L-1001: pending terms fields (words, reading date, basis of use)
# are records and never exclude a source.
_VARIABLE = frozenset(
    {
        "bytes",
        "retrieved_utc",
        "source_modified",
        "row_count",
        "terms_sha256",
        "terms_words",
        "terms_read_on",
        "licence_basis",
        "portal_licence",
        "portal_licence_url",
        "fetch_url",
        "fetch_host",
    }
)
FORBIDDEN = frozenset({"traffic_tomtom_flow", "traffic_tomtom_range", "tiles3d_google"})
# Source identities, not fetch evidence: decisions 0023, 0040, 0046; doc 04 §2.
TASK_SOURCES = frozenset(
    "fdi_projects investqa_pages gis_land_price gis_rail gis_phcc gis_phcc_areas "
    "gis_landmarks "
    "gis_locator gis_zoning gis_address gis_parcels gis_poi_comm gis_boundaries "
    "gis_municipalities gis_districts "
    "gis_context gis_imagery_history bldg_3dglobfp bldg_wsf3d bank_credit_act "
    "tenders_pub dcool_capacity trade_ext survey_ext price_ext hotel_ext talent_ext "
    "jobseekers utilities_ext coverage_ext fdi_stats completions_ext un_comtrade "
    "cepii_baci cepii_gravity atlas_complexity wb_wdi unctad_fdi imf_weo ilostat_qat "
    "wage_sector wage_bands_priv work_hours_act cpi_group zone_population "
    "census_hh_type_2020 accident bnd_muni_2025 places_ovt bldg_ovt "
    "worldpop_qat_2020 census_2020_workbook insurance_tables events_visit_qatar "
    "events_qncc suppliers_tawteen manateq_tariffs monaqasat_classified "
    "schools_private_directory awards_owner_scrape".split()
)
# What a held layer's receipt shares with the receipt of the body that holds it.
_HELD_BODY = ("sha256", "retrieved_utc")
Record = list[dict[str, str]]


@dataclass(frozen=True)
class Pack:
    sources: Mapping[str, tuple[str, ...]]
    forbidden: frozenset[str]


@dataclass(frozen=True)
class Absence:
    reason: str
    caveat: str


def independent_inventory(
    family_counts: Mapping[str, int], decision_0019: Set[str], citations: Set[str]
) -> tuple[Mapping[str, int], frozenset[str]]:
    """Use caller-supplied expectations without importing repository tests.

    B9 moves their authoritative definitions after the dependency join; until
    then tests pass the existing constants without copying them here.
    """
    return family_counts, frozenset(decision_0019 | citations) | TASK_SOURCES


def section(text: str, heading: str) -> str:
    """Read a stable Markdown anchor, retaining its subordinate sections."""
    lines = text.splitlines()
    try:
        start = lines.index(heading)
    except ValueError:
        raise ValueError("pack_section_missing") from None
    level = len(heading) - len(heading.lstrip("#"))
    end = next(
        (
            i
            for i in range(start + 1, len(lines))
            if re.match(r"^#{1," + str(level) + r"} ", lines[i])
        ),
        len(lines),
    )
    return "\n".join(lines[start + 1 : end])


def pack_sources(text: str, family_counts: Mapping[str, int]) -> Pack:
    """Read document 04 §2.1, §2.3 and §2.4, never its coverage table."""
    sources: dict[str, tuple[str, ...]] = {}
    for prefix in ("### 2.1 ", "### 2.3 ", "### 2.4 "):
        heading = next(
            (line for line in text.splitlines() if line.startswith(prefix)), ""
        )
        if not heading:
            raise ValueError("pack_section_missing")
        block = section(text, heading)
        header = next(
            (line for line in block.splitlines() if line.startswith("| ")), ""
        )
        width = len(header.split("|"))
        block_seen: set[str] = set()
        for line in block.splitlines():
            cells = [cell.strip() for cell in line.split("|")]
            if len(cells) < 2 or not re.fullmatch(r"`[a-z0-9_]+`", cells[1]):
                continue
            source = cells[1].strip("`")
            # PO-S2-72: a family row is held to the larger of the header width
            # and five cells before the width skip can pass over it.
            if source in family_counts and len(cells) < max(width, 5):
                raise ValueError("pack_family_row_truncated")
            if len(cells) < max(width, 4):
                continue
            if source in block_seen or (
                source in sources
                and not (
                    source == "un_comtrade"
                    and prefix == "### 2.3 "
                    and not sources[source]
                )
            ):
                raise ValueError("pack_source_duplicate")
            block_seen.add(source)
            sources[source] = (
                tuple(re.findall(r"`([^`]+)`", cells[4]))
                if source in family_counts
                else ()
            )
    return Pack(sources, FORBIDDEN)


def table_catalogue(text: str) -> frozenset[str]:
    """Read document 03 §7.2; joined task contracts can extend the supplied set."""
    return frozenset(
        re.findall(r"^\| `([^`]+)` \|", section(text, "### 7.2 Table catalogue"), re.M)
    )


def _published_label(row: Entry) -> bool:
    """True when the registry period rule is the writer's published-label form."""
    if "form=" not in row.period_field:
        return False
    from eii_custodian.publicdata.additions.common import (
        AdditionError,
        parse_period_rule,
    )

    try:
        return parse_period_rule(row.period_field).form == "published_label"
    except AdditionError:
        return False


def _publisher_agrees(observed: object, expected: object) -> bool:
    """The fetch gate's fold: case and space runs, nothing else."""
    if not isinstance(observed, str) or not isinstance(expected, str):
        return False
    from eii_custodian.publicdata.fetch.kinds import _same_publisher

    return _same_publisher(observed, expected)


def receipt_disagreement(
    row: Entry,
    receipt: Mapping[str, object],
    *,
    observed_periods: tuple[str | None, str | None] | None = None,
) -> str:
    """Return the closed reason a receipt is not the writer's sidecar, or ''."""
    digest = receipt.get("sha256")
    if row.kind == "citation_only":
        if digest != "CITATION_ONLY":
            return "digest"
    elif not isinstance(digest, str) or re.fullmatch(r"[a-f0-9]{64}", digest) is None:
        return "digest"
    note = ""
    periods: tuple[str, str] | None = None
    if _published_label(row):
        # The writer stores no bound and the label count. Registry bounds stay
        # on the row for the period check and are not copied onto the receipt.
        observed = receipt.get("coverage_note")
        if not isinstance(observed, str) or _LABEL_NOTE.fullmatch(observed) is None:
            return "coverage_note"
        note = observed
        periods = ("", "")
    if periods is None and observed_periods is not None:
        periods = (
            row.period_first or observed_periods[0] or "",
            row.period_last or observed_periods[1] or "",
        )
    stored_row = row
    if (
        row.key == row.source_id
        and row.key in {"places_ovt", "bldg_ovt"}
        and receipt.get("key") == row.key + "/listing"
    ):
        stored_row = replace(row, key=row.key + "/listing", extension="json")
    if stored_row.source_id not in {"places_ovt", "bldg_ovt"}:
        try:
            receipt = relabel_receipt(stored_row, receipt)
        except ReceiptRelabelError as exc:
            reason = reader_relabel_reason(stored_row, receipt, str(exc))
            for field in (
                "source_id",
                "key",
                "licence_id",
                "licence_basis",
                "registry_licence_id",
            ):
                if reason == f"{stored_row.source_id}: receipt {field} mismatch":
                    return field
            return reason
    expected = sidecar_for(
        stored_row,
        digest=str(digest),
        nbytes=0,
        fetch_url=row.url,
        fetch_host=row.fetch_host,
        retrieved_utc="",
        publisher=row.publisher,
        source_modified="",
        row_count=None,
        terms_sha256="",
        observed_periods=periods,
        coverage_note=note,
    )
    if private_reason := align_private_use_expected(stored_row, receipt, expected):
        return private_reason
    if not expected.keys() <= receipt.keys():
        return "absent:" + sorted(expected.keys() - receipt.keys())[0]
    if not _publisher_agrees(receipt.get("publisher"), expected["publisher"]):
        return "publisher"
    for key, value in expected.items():
        if key in _VARIABLE or key == "publisher":
            continue
        if receipt[key] != value:
            return key
    # Ruling L-1001: pending terms fields (words, reading date, basis of use)
    # are records and never exclude a source; only identity, publisher, licence
    # id and fetch address have to be present.
    for key in ("publisher", "title_en", "licence_id", "fetch_url"):
        if not isinstance(receipt.get(key), str) or not str(receipt[key]).strip():
            return key
    retrieved = receipt.get("retrieved_utc")
    try:
        if (
            not isinstance(retrieved, str)
            or datetime.fromisoformat(retrieved.replace("Z", "+00:00")).tzinfo is None
        ):
            return "retrieved_utc"
    except ValueError:
        return "retrieved_utc"
    nbytes = receipt.get("bytes")
    if type(nbytes) is not int or nbytes < 0:
        return "bytes"
    if receipt.get("switched_off") is not False:
        return "switched_off"
    return ""


def receipt_valid(
    row: Entry,
    receipt: Mapping[str, object],
    *,
    observed_periods: tuple[str | None, str | None] | None = None,
) -> bool:
    """Validate receipt shape/identity against the producer, not a PASS log line.

    Snapshot bytes/hash verification belongs to the existing readers; this check
    verifies their supplied receipt and the registry chain, without reading data.
    """
    return receipt_disagreement(row, receipt, observed_periods=observed_periods) == ""


def in_use(
    row: Entry,
    receipts: Mapping[str, Mapping[str, object]],
    *,
    observed_periods: Mapping[str, tuple[str | None, str | None]] | None = None,
) -> bool:
    return (
        not row.skip_reason
        and row.key in receipts
        and receipt_valid(
            row,
            receipts[row.key],
            observed_periods=(observed_periods or {}).get(row.key),
        )
    )


def _held_marker(row: Entry) -> bool:
    """True for a row of the closed list that carries its one skip reason."""
    return row.key in HELD_LAYERS and row.skip_reason == held_skip_reason(row.key)


def register_in_use(row: Entry, receipts: Mapping[str, Mapping[str, object]]) -> bool:
    """A register file row is in use through its reviewed projection receipt.

    The ``lead_shell_file_input`` dispatch marker is not an evidence absence;
    the receipt is the file-input shape verified by the bundle reader.
    """
    receipt = receipts.get(row.key)
    if not isinstance(receipt, Mapping):
        return False
    digest = receipt.get("sha256")
    retrieved = receipt.get("retrieved_utc")
    try:
        stamp = (
            datetime.fromisoformat(retrieved.replace("Z", "+00:00"))
            if isinstance(retrieved, str)
            else None
        )
    except ValueError:
        stamp = None
    return (
        receipt.get("version") == "register_input_v1"
        and receipt.get("kind") == "register_file"
        and receipt.get("key") == row.key
        and receipt.get("source_id") == row.source_id
        and isinstance(receipt.get("period"), str)
        and isinstance(digest, str)
        and re.fullmatch(r"[a-f0-9]{64}", digest) is not None
        and stamp is not None
        and stamp.tzinfo is not None
        and all(
            isinstance(receipt.get(name), str) and str(receipt[name]).strip()
            for name in ("publisher", "dataset", "licence_id", "licence_basis")
        )
    )


def held_layer_in_use(
    row: Entry,
    entries: Sequence[Entry],
    receipts: Mapping[str, Mapping[str, object]],
    *,
    observed_periods: Mapping[str, tuple[str | None, str | None]] | None = None,
) -> bool:
    """A held layer's row is in use through the receipt bound from its holder.

    The ``held_with_<holder>`` dispatch marker is not an evidence absence: the
    layer is read with its holder and has no snapshot of its own. It is in use
    only when the assembly has bound it to the held body: the pair fits the
    closed list, its receipt is the writer's sidecar under its own identity,
    the holder's receipt is the writer's sidecar for the holder's own row, and
    the held receipt names the hash and the retrieval of the holder's receipt.
    Both receipts describe the one held body, so both are read with the
    periods observed for the holder, as the holder's own row is.
    """
    try:
        own, holder = held_layer_rows(row.key, entries)
    except RegistryError:
        return False
    receipt, held = receipts.get(own.key), receipts.get(holder.key)
    periods = (observed_periods or {}).get(holder.key)
    return (
        isinstance(receipt, Mapping)
        and isinstance(held, Mapping)
        and receipt_valid(own, receipt, observed_periods=periods)
        and receipt_valid(holder, held, observed_periods=periods)
        and all(receipt.get(name) == held.get(name) for name in _HELD_BODY)
    )


def check(
    *,
    entries: Sequence[Entry],
    pack: Pack,
    inventory: Mapping[str, tuple[str, ...]],
    catalogue: set[str] | frozenset[str],
    receipts: Mapping[str, Mapping[str, object]],
    outputs: Mapping[str, Sequence[str]],
    absences: Mapping[str, Absence],
    cached_source_ids: Sequence[str],
    family_counts: Mapping[str, int] | None = None,
    component_keys: Mapping[str, frozenset[str]] | None = None,
    observed_periods: Mapping[str, tuple[str | None, str | None]] | None = None,
    omitted: Mapping[str, str] | None = None,
) -> Record:
    """Check independent inventories, then registry, receipt and output evidence.

    `inventory` comes from independent_inventory plus the joined tasks' slug
    contracts, never by projecting the current registry. `outputs` lists tables
    actually verified by assembly, not merely each row's declared tables.
    `omitted` maps a registry key to the unit the run's release profile omits
    (proposed decision 0126); such a row is NO_DATA with that unit's closed
    reason only while it has no receipt and no output.
    """
    record: Record = []

    def add(
        key: str, state: str, reason: str = "", *, caveat: str | None = None
    ) -> None:
        item = {"id": key, "state": state, "reason": reason}
        if caveat is not None:
            item["caveat"] = caveat
        record.append(item)

    def fail(key: str, reason: str) -> None:
        add(key, "failed", reason)

    forbidden = pack.forbidden | FORBIDDEN
    components = component_keys or {}
    ids = {row.source_id for row in entries}
    keys = {row.key for row in entries}
    # A held layer and the row that holds its body stand or fall together: a
    # registry with only one of the two, or with a pair that does not fit the
    # closed list, is refused. The pack names each of them at its own entry.
    for held, (holder, _path) in sorted(HELD_LAYERS.items()):
        if (held in ids) != (holder in ids):
            fail(held, "source_completeness: held layer without its pair")
        elif held in ids:
            try:
                held_layer_rows(held, entries)
            except RegistryError:
                fail(held, "source_completeness: held layer pair")
    for source in sorted(
        (set(pack.sources) | set(inventory)) - forbidden - REGISTER_IDS
    ):
        if source not in pack.sources:
            fail(source, "source_completeness: missing pack source")
        if source not in ids:
            fail(source, "source_completeness: missing registry source")
        rows = [
            row
            for row in entries
            if row.source_id == source and row.key not in components.get(source, ())
        ]
        slugs = inventory.get(source) or pack.sources.get(source, ())
        if slugs:
            if len(set(slugs)) != len(slugs) or len(
                set(pack.sources.get(source, ()))
            ) != len(pack.sources.get(source, ())):
                fail(source, "source_completeness: duplicate slug")
            if set(slugs) != set(pack.sources.get(source, ())):
                fail(source, "source_completeness: pack slugs")
            if sorted(row.slug for row in rows) != sorted(slugs):
                fail(source, "source_completeness: registry slugs")
        elif components.get(source):
            expected_components = set(components[source])
            actual_keys = {row.key for row in entries if row.source_id == source}
            # A closed component family can have a named parent or consist
            # wholly of independently inventoried leaf sources. Unknown,
            # jointly omitted and duplicated rows still fail below.
            if source in CITATIONS:
                try:
                    sibling = citation_sibling(source, entries)
                except RegistryError:
                    fail(source, "source_completeness: component keys")
                else:
                    if sibling.key not in expected_components:
                        fail(source, "source_completeness: component keys")
            allowed_keys = (
                (expected_components | {source},)
                if source in CITATIONS
                else (expected_components, expected_components | {source})
            )
            if actual_keys not in allowed_keys:
                fail(source, "source_completeness: component keys")
            if expected_components - actual_keys or (
                rows and (len(rows) != 1 or rows[0].key != source)
            ):
                fail(source, "source_completeness: duplicate or missing row")
        elif len(rows) != 1:
            fail(source, "source_completeness: duplicate or missing row")
    if family_counts is not None:
        for source, count in family_counts.items():
            if (
                len(pack.sources.get(source, ())) != count
                or sum(row.source_id == source for row in entries) != count
            ):
                fail(source, "source_completeness: family count")
        if sum(len(pack.sources.get(source, ())) for source in family_counts) != 77:
            fail("PUB-85", "source_completeness: family total")
    for source in sorted(REGISTER_IDS):
        if source not in ids:
            add(source, "not yet read")
    for key, received in receipts.items():
        if key not in keys:
            fail(key, "source_receipt_missing: receipt without registry row")
        if received.get("source_id") in forbidden:
            fail(key, "source_completeness: forbidden receipt")
    for source in sorted(set(cached_source_ids) & forbidden):
        fail(source, "source_completeness: forbidden cached file")
    for row in entries:
        forbidden_row = row.source_id in forbidden
        if forbidden_row:
            fail(row.key, "source_completeness: forbidden row")
        elif row.source_id not in pack.sources and row.source_id not in REGISTER_IDS:
            fail(row.key, "source_completeness: extra registry source")
        if sum(other.key == row.key for other in entries) != 1:
            fail(row.key, "source_completeness: duplicate key")
        for table in row.release_tables:
            if table not in catalogue:
                fail(row.key, "source_table_uncatalogued: " + table)
        if forbidden_row:
            continue
        absence = absences.get(row.key)
        if omitted and row.key in omitted:
            from .release_profile import absence as profile_absence

            if row.key in receipts or outputs.get(row.key):
                fail(row.key, "source_completeness: evidence for omitted source")
            else:
                record.append({"id": row.key, **profile_absence(omitted[row.key])})
        elif row.kind == "register_file" or _held_marker(row):
            # A dispatch marker, never an absence: in use when bound, else failed.
            bound = (
                register_in_use(row, receipts)
                if row.kind == "register_file"
                else held_layer_in_use(
                    row, entries, receipts, observed_periods=observed_periods
                )
            )
            if not bound:
                fail(row.key, "source_receipt_missing: missing or invalid receipt")
            elif set(outputs.get(row.key, ())) != set(row.release_tables):
                fail(row.key, "source_completeness: output tables")
            else:
                add(row.key, "in use")
        elif absence is not None or row.skip_reason:
            # Reuse the registry's refusal markers, including for direct Entry
            # inputs; permission-based omissions are forbidden by D4 as well.
            if any(
                marker in reason.casefold()
                for reason in (row.skip_reason, absence.reason if absence else "")
                for marker in (_SKIP_LICENCE, _SKIP_TERMS, "permission")
            ):
                fail(row.key, "source_absence_terms_forbidden")
            elif (
                absence is None
                or not absence.reason.strip()
                or not absence.caveat.strip()
            ):
                fail(row.key, "source_absence_reason_missing")
            elif absence.caveat not in row.caveat_keys:
                fail(row.key, "source_absence_caveat_invalid")
            elif row.skip_reason and row.skip_reason != absence.reason:
                fail(row.key, "source_completeness: absence reason mismatch")
            else:
                add(row.key, "NO_DATA", absence.reason, caveat=absence.caveat)
            if outputs.get(row.key):
                fail(row.key, "source_completeness: output for absent source")
        elif row.key not in receipts:
            fail(row.key, "source_receipt_missing: missing or invalid receipt")
        elif why := receipt_disagreement(
            row,
            receipts[row.key],
            observed_periods=(observed_periods or {}).get(row.key),
        ):
            fail(row.key, "source_receipt_missing: field=" + why)
        elif set(outputs.get(row.key, ())) != set(row.release_tables):
            fail(row.key, "source_completeness: output tables")
        else:
            add(row.key, "in use")
    for key in (set(outputs) | set(absences)) - keys:
        fail(key, "source_completeness: evidence without registry row")
    return record


def committed_derived_check(
    files: Mapping[str, object], entries: Sequence[Entry]
) -> Record:
    """Inspect declared source IDs in committed objects and review CSV rows (B15)."""
    records: Record = []

    def visit(name: str, value: object) -> None:
        if isinstance(value, dict):
            if "source_id" in value:
                rows = [row for row in entries if row.source_id == value["source_id"]]
                if not rows or not all(
                    row.commit_allowed
                    and row.licence_basis == "dataset"
                    and row.licence_id.strip()
                    for row in rows
                ):
                    records.append(
                        {
                            "id": name,
                            "state": "failed",
                            "reason": "committed_source_value",
                        }
                    )
            for child in value.values():
                visit(name, child)
        elif isinstance(value, list):
            for child in value:
                visit(name, child)

    for name, value in files.items():
        if name.endswith(".csv") and isinstance(value, str):
            value = list(csv.DictReader(io.StringIO(value), strict=True))
        visit(name, value)
    return records
