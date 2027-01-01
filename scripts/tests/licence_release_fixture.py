"""An invented release whose licence tables come from the real builder.

The rows go through the series stage, the spec draft, the producer and the
release build. No released column is supplied by hand, so a column that the
builder does not write is absent here as it would be in a live release.
"""

from __future__ import annotations

import importlib
import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from typing import Any
from unittest import mock

import custodian_tests_support  # noqa: F401 - expose invented fixtures under -P
import public_release_fixture as fixture
from public_assembly_fixture import approve, dump, inputs

from eii_custodian.publicdata.assembly import AssemblyError
from eii_custodian.publicdata.fetch.snapshots import read_snapshot
from eii_custodian.release import assembly, declared_keys, producer, spec_draft

RESTAURANTS = "5610101"
OTHER_ACTIVITY = "4649501"
CALENDAR = tuple(f"{2015 + i // 12}-{i % 12 + 1:02}" for i in range(125))
# The nine months that decision 0078 item 2 pins on the published counts, and
# that custodian/data_tests/test_pinned_methods.py checks on the real cache.
PINNED_BULK_MONTHS = (
    "2015-12",
    "2017-06",
    "2020-07",
    "2020-11",
    "2021-02",
    "2021-04",
    "2021-06",
    "2022-06",
    "2024-09",
)
# One municipality alone passes three times its own median here; the country
# does not. A flag made after the municipal split would mark it.
LOCAL_SPIKE = "2019-03"
UNDATED_COUNT = 500
MUNICIPALITIES = (("SYN-A", "بلدية مخترعة"), ("SYN-B", "بلدية مخترعة ثانية"))
SERIES_TABLES = ("pub_licence_active", "pub_licence_cancelled", "pub_licence_issued")


def cancelled_rows() -> list[dict[str, object]]:
    """Two municipalities, every month of the C2 calendar and an undated rest.

    Nationally a plain month holds 4, its triple is 12: a pinned month holds
    44, the local spike 10. The second municipality is flat at 2 throughout.
    """
    rows = []
    for month in CALENDAR:
        first = 42 if month in PINNED_BULK_MONTHS else 8 if month == LOCAL_SPIKE else 2
        # The first municipality's count is split over two activities.
        for name, activity, count in (
            (MUNICIPALITIES[0][1], RESTAURANTS, first - 1),
            (MUNICIPALITIES[0][1], OTHER_ACTIVITY, 1),
            (MUNICIPALITIES[1][1], RESTAURANTS, 2),
        ):
            rows.append(_cancelled(name, activity, month[:4], int(month[5:]), count))
    rows.append(
        _cancelled(MUNICIPALITIES[0][1], RESTAURANTS, None, None, UNDATED_COUNT)
    )
    return rows


@contextmanager
def undated_row_reviewed() -> Iterator[None]:
    """Review the one invented undated row, as the published ones were reviewed."""
    row = {
        "municipality_code": MUNICIPALITIES[0][0],
        "activity_code": RESTAURANTS,
        "period": None,
        "cancelled_count": UNDATED_COUNT,
        "bulk_month": False,
        "source_id": "lic_cancelled",
    }
    reviewed = {"pub_licence_cancelled": declared_keys.known_rows([row])}
    with mock.patch.dict(declared_keys.KNOWN_ROWS, reviewed):
        yield


def _cancelled(
    name: str, activity: str, year: str | None, month: int | None, count: int
) -> dict[str, object]:
    return {
        "lbldy": name,
        "sm_lnsht_ltjry": "نشاط مخترع",
        "year": year,
        "month": month,
        "business_activity_code": activity,
        "number_of_canceled_certificates": count,
        "municipality": "INVENTED municipality",
    }


def source_rows() -> dict[str, list[dict[str, object]]]:
    """The invented published rows of the three licence datasets."""
    return {
        "lic_active": [
            {
                "lbldy": name,
                "rmz_lnsht_ltjry": activity,
                "lnsht_ltjry": "نشاط مخترع",
                "dd_lrkhs_lnsht": 9,
            }
            for _, name in MUNICIPALITIES
            for activity in (RESTAURANTS, OTHER_ACTIVITY)
        ],
        "lic_cancelled": cancelled_rows(),
        "lic_issued": [
            {
                "lbldy": name,
                "sm_lnsht_ltjry": "نشاط مخترع",
                "year": month[:4],
                "month": int(month[5:]),
                "business_activity_code": RESTAURANTS,
                "number_of_issued_certificates": 3,
                "municipality": "INVENTED municipality",
            }
            for _, name in MUNICIPALITIES
            for month in CALENDAR[-24:]
        ],
    }


def series_phase(
    cache: Path, rows: dict[str, list[dict[str, object]]]
) -> dict[str, dict[str, str]]:
    """Run the assembly's own series stage; return the draft's source listing."""
    # By name: these test modules carry no annotations for the type check.
    adapters = importlib.import_module("custodian.tests.test_production_adapters")
    series = importlib.import_module("custodian.tests.test_public_series")
    series.frame_output(cache, MUNICIPALITIES)
    entries, selected = [], {}
    for source in rows:
        entry, digest = series.series_cache(cache, source, rows[source])
        entries.append(entry)
        selected[entry.key] = digest
    build = adapters.context(cache, entries)
    build.selected.update(selected)
    try:
        build.series_stage()
    except AssemblyError as error:
        # Invented counts never meet the pinned figures of the published data.
        # The stage writes its record before it compares them.
        if str(error) != "assembly_regression_refused":
            raise
    listing = {}
    for key, digest in selected.items():
        snapshot = read_snapshot(cache / key, digest)
        listing[key] = dict(
            format="sidecar",
            receipt=snapshot.receipt_path.relative_to(cache).as_posix(),
            body=snapshot.path.relative_to(cache).as_posix(),
        )
    return listing


def _stored(value: object) -> object:
    if isinstance(value, bytes):
        return {"wkb_hex": value.hex()}
    return str(value) if isinstance(value, Decimal) else value


def frame_phase(cache: Path) -> None:
    """The municipalities, in the columns of document 03, as a stored phase."""
    table = next(t for t in fixture._playbook_frames() if t.name == "municipality")
    base = {name: _stored(value) for name, value in table.rows[0].items()}
    other = json.loads((cache / "assembly/gis_property_singles.json").read_bytes())
    dump(
        cache / "assembly/frame.json",
        dict(
            method="public-assembly.frame",
            method_version="1",
            source_chain=other["source_chain"],
            table_sources={"municipality": ["INVENTED-source"]},
            tables={
                "municipality": [
                    {
                        **base,
                        "municipality_code": code,
                        "name_ar": name,
                        "source_id": "INVENTED-source",
                    }
                    for code, name in MUNICIPALITIES
                ]
            },
        ),
    )


def prepare_inputs(
    cache: Path,
    *,
    rows: dict[str, list[dict[str, object]]] | None = None,
    change: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Stored phases and the reviewed spec that the draft makes from them.

    ``change`` edits the stored series record before the spec is drafted: a
    planted fault of the stage, never a repair of its output.
    """
    spec = inputs(cache)
    listing = {
        key: dict(
            format=ref["format"],
            receipt=ref["receipt"]["path"],
            body=ref["body"]["path"],
        )
        for key, ref in spec["sources"].items()
    }
    listing.update(series_phase(cache, source_rows() if rows is None else rows))
    frame_phase(cache)
    if change is not None:
        path = cache / "assembly/series_stage.json"
        record = json.loads(path.read_bytes())
        change(record)
        dump(path, record)
    document = spec_draft.draft(cache, listing)
    assert document.pop("unresolved_columns") == []
    assert document.pop("omitted_empty_tables") == []
    document["scalars"] = spec["scalars"]
    dump(cache / producer.SPEC, document)
    return document


def build_licence_release(cache: Path, destination: Path) -> str:
    """Draft, approve, produce and build; return the release identity."""
    prepare_inputs(cache)
    with undated_row_reviewed():
        approve(cache)
        producer.produce(cache)
        destination.mkdir(parents=True, exist_ok=True)
        return assembly.build(cache, destination)
