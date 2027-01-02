"""Invented residence-swap inputs. No real address, person or register row."""

from dataclasses import replace
from pathlib import Path

from builders import person, write_catalogue, write_register
from linkage_fixtures import (
    CELL_A,
    E_B,
    INVENTED_LINK_KEY,
    L_TWO,
    P_STAYER,
    WORKER_NATIONALITIES,
    link_work,
    one_establishment_world,
    register_rows,
    residence,
    salary_file,
    salary_record,
    shown_months,
    spell,
    write_feeds,
)

from eii_custodian.conformance.models import RegisterMonth
from eii_custodian.worldgen.adapters.residence_swap import (
    INVENTED_ADDRESS,
    OriginMarker,
    RawResidence,
    SwapLineage,
    SwapRequest,
    default_lineage,
    default_marker,
)
from eii_custodian.worldgen.employment.constants import FIXTURE_VOLUME_ENVELOPE

PERIOD = "2026-01/2026-01"
AS_OF = "2026-01-31"
SEED = "invented-swap-seed"


def raw_row(**overrides: str) -> RawResidence:
    """One invented raw row. Extra columns are added by the caller."""
    row = RawResidence(
        person_id=P_STAYER,
        raw_address_text=INVENTED_ADDRESS,
        property_type="family",
        region=CELL_A,
        as_of_date=AS_OF,
    )
    if not overrides:
        return row
    return replace(row, **overrides)


def base_request(directory: Path) -> SwapRequest:
    """A one-establishment world whose residence bundle the adapter replaces."""
    bundles, structure = one_establishment_world(directory / "companions")
    return _request(directory, bundles, structure, (raw_row(),))


def ambiguous_request(directory: Path) -> SwapRequest:
    """The existing ambiguous-registration companions, with a valid raw home."""
    legal, sites, activities = register_rows(("2026-01",))
    bundles = write_feeds(
        directory / "companions",
        legal=legal,
        sites=sites,
        activities=activities,
        spells=[spell("2026-01", P_STAYER, E_B)],
        files=[salary_file(1, L_TWO, "2026-01", "3000.00", "1")],
        records=[salary_record(1, "1", P_STAYER)],
        homes=[residence("2026-01", P_STAYER, CELL_A)],
        period=PERIOD,
    )
    return _request(directory, bundles, shown_months(("2026-01",)), (raw_row(),))


def _request(
    directory: Path,
    bundles: dict[str, Path],
    structure: tuple[RegisterMonth, ...],
    rows: tuple[RawResidence, ...],
) -> SwapRequest:
    support = directory / "support"
    support.mkdir(parents=True, exist_ok=True)
    catalogue = support / "cells.csv"
    write_catalogue(catalogue, ((CELL_A, "9", "true"),))
    register = support / "register.csv"
    centre = support / "centre.csv"
    write_register(register, ())
    write_register(centre, ())
    return SwapRequest(
        raw_rows=rows,
        seed=SEED,
        reference_period=PERIOD,
        marker=default_marker(),
        lineage=default_lineage(),
        volume_envelope=FIXTURE_VOLUME_ENVELOPE,
        output_dir=directory / "swap",
        bundles=bundles,
        register_file=register,
        fc_register_file=centre,
        cell_catalogue=catalogue,
        register_months=structure,
        link_key=INVENTED_LINK_KEY,
        link_output=directory / "link",
        nationality_groups=WORKER_NATIONALITIES,
        work_parent=link_work(directory / "link"),
    )


def with_person(request: SwapRequest, person_id: str) -> SwapRequest:
    """Replace the single raw person identifier."""
    return replace(
        request, raw_rows=(replace(request.raw_rows[0], person_id=person_id),)
    )


def with_extra(
    request: SwapRequest, columns: tuple[tuple[str, str], ...]
) -> SwapRequest:
    """Attach planted columns to the otherwise valid raw row."""
    return replace(request, raw_rows=(replace(request.raw_rows[0], extra=columns),))


def with_marker(request: SwapRequest, **overrides: str) -> SwapRequest:
    """Replace one origin-marker field."""
    marker: OriginMarker = replace(request.marker, **overrides)
    return replace(request, marker=marker)


def with_lineage(request: SwapRequest, **overrides: str) -> SwapRequest:
    """Replace one lineage field."""
    lineage: SwapLineage = replace(request.lineage, **overrides)
    return replace(request, lineage=lineage)


def other_person() -> str:
    """A second invented person, distinct from the swap row."""
    return person(2)
