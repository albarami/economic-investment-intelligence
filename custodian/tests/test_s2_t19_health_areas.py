"""The service areas of the health centres name their own dataset (S2-T19).

Invented centres, areas, bodies and receipts only. The good body and its
receipt are made by the collector's own paged fetch; each refusal starts from
that good case and changes one thing. The row of the areas carries one skip
reason, so the assembly's own check of the selections asks it for no snapshot;
the layer step binds it to the held body of the centres.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from dataclasses import replace
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from custodian.tests.repository_root import repository_root
from custodian.tests.test_production_adapters import context
from custodian.tests.test_source_completeness import entry as invented_entry
from custodian.tests.test_source_completeness import receipt as invented_receipt
from public_assembly_fixture import dump, inputs

from eii_custodian.publicdata import completeness as c
from eii_custodian.publicdata.assembly import AssemblyError
from eii_custodian.publicdata.assembly_reports import draw_tables, gather_audit
from eii_custodian.publicdata.assembly_sources import PACK_IDENTITIES
from eii_custodian.publicdata.fetch import private_use, registry
from eii_custodian.publicdata.fetch.build import fetch_entry, run_build
from eii_custodian.publicdata.fetch.receipts import sidecar_for
from eii_custodian.publicdata.fetch.registry import Entry, load_registry
from eii_custodian.publicdata.fetch.snapshots import SnapshotError, read_snapshot
from eii_custodian.publicdata.fetch.transport import Response
from eii_custodian.publicdata.frame.build import FrameResult
from eii_custodian.publicdata.frame.checks import FrameError
from eii_custodian.publicdata.gis import layers as gis
from eii_custodian.publicdata.review.cache_fixture import select_fixture, write_cached
from eii_custodian.release import producer

CENTRES = "gis_phcc"
AREAS = "gis_phcc_areas"
HOST = "services.gisqatar.org.qa"
CENTRES_PATH = "/server/rest/services/Vector/PHCC_LOCATION_2026/MapServer"
# The address of the registry entry of the centres: what a release shows for them.
CENTRES_URL = f"https://{HOST}{CENTRES_PATH}"
AREAS_PATH = "/server/rest/services/Vector/PHCC_CATCHMENT_2026_Q/MapServer"
AREAS_TITLE = "PHCC_CATCHMENT_2026_Q"
AREAS_URL = f"https://{HOST}{AREAS_PATH}"
OTHER_PATH = "/server/rest/services/Vector/INVENTED_OTHER/MapServer"
# An invented page of terms on the host of the services, which a run may ask.
TERMS_PATH = "/INVENTED/terms"
TABLE = "pub_health_centre"
# The stored record of the layer step, which the producer reads.
PHASE = "assembly/gis_property_singles.json"
# The one skip reason of the row of the areas: the word the fetch log says.
HELD_REASON = "held_with_gis_phcc"
ROOT = repository_root(Path(__file__))
# The day of retrieval differs from the day the registry read the terms, so a
# source row shows which of the two it copied.
RETRIEVED = "2026-12-03T04:05:06Z"
RETRIEVED_DAY = "2026-12-03"
_CENTRE = {
    "attributes": {
        "HC_NAME": "SYN CENTRE",
        "A_HC_NAME": "SYN CENTRE AR",
        "HC_CODE": "SYN-C1",
        "HC_ZONE": "SYN-Z1",
    },
    "geometry": {"x": 10.25, "y": 20.5, "spatialReference": {"wkid": 4326}},
}
_AREA = {
    "attributes": {
        "HC_CODE": "SYN-C1",
        "ENAME": "SYN AREA",
        "ANAME": "SYN AREA AR",
        "NAME": "SYN AREA",
        "HC_REGION": 1,
        "REGION_NAM": "SYN REGION",
        "DIST_KEY": 7,
    },
    "geometry": {
        "rings": [[[0, 0], [0, 1], [1, 1], [1, 0], [0, 0]]],
        "spatialReference": {"wkid": 4326},
    },
}
_FEATURES = {CENTRES_PATH: [_CENTRE], AREAS_PATH: [_AREA]}


def _clock() -> str:
    return RETRIEVED


def _sleep(_seconds: float) -> None:
    return None


def _centres_row() -> Entry:
    return next(row for row in load_registry() if row.key == CENTRES)


def _areas_row() -> Entry:
    """The entry of the service areas as this job requires it, built here."""
    return replace(
        _centres_row(),
        key=AREAS,
        source_id=AREAS,
        title_en=AREAS_TITLE,
        url=AREAS_URL,
        landing_url=AREAS_URL,
        columns=(
            ("HC_CODE", "string"),
            ("ENAME", "string"),
            ("ANAME", "string"),
            ("NAME", "string"),
            ("HC_REGION", "integer"),
            ("REGION_NAM", "string"),
            ("DIST_KEY", "integer"),
            ("SHAPE", "object"),
        ),
        basis_note="INVENTED note",
        skip_reason=HELD_REASON,
    )


class _Publisher:
    """Hand-made answers of the two services and of the terms page."""

    def __init__(self) -> None:
        self.urls: list[str] = []

    def __call__(self, url: str) -> Response:
        self.urls.append(url)
        parts = urlsplit(url)
        if parts.hostname != HOST or parts.path == TERMS_PATH:
            return Response(final_url=url, body=b"<html>INVENTED terms</html>", hops=())
        features = next(
            rows for path, rows in _FEATURES.items() if parts.path.startswith(path)
        )
        params = {key: values[0] for key, values in parse_qs(parts.query).items()}
        if "returnCountOnly" in params:
            body: object = {"count": len(features)}
        elif not parts.path.endswith("/query"):
            body = {
                "maxRecordCount": 2000,
                "fields": [{"name": "OBJECTID", "type": "esriFieldTypeOID"}],
            }
        else:
            offset = int(params.get("resultOffset", "0"))
            size = int(params.get("resultRecordCount", "0"))
            body = {"features": features[offset : offset + size]}
        return Response(final_url=url, body=json.dumps(body).encode(), hops=())


def _collected(cache: Path) -> str:
    """Hold the good body with the collector's own fetch; return its identity."""
    pins = cache / "snapshot_pins.json"
    if pins.exists():
        return str(json.loads(pins.read_text())[CENTRES])
    assert fetch_entry(_centres_row(), _Publisher(), cache, _clock, _sleep) is None
    (index,) = sorted((cache / CENTRES).glob("**/index/*.json"))
    select_fixture(cache, CENTRES, index.stem)
    return index.stem


def _good_layers(cache: Path) -> list[dict[str, object]]:
    snapshot = read_snapshot(cache / CENTRES, _collected(cache))
    layers = json.loads(snapshot.body)["layers"]
    assert [layer["service_path"] for layer in layers] == [CENTRES_PATH, AREAS_PATH]
    return layers


def _held(
    cache: Path, layers: list[dict[str, object]], row: Entry | None = None
) -> str:
    """Hold a changed body in the collector's form; return its identity.

    With ``row`` the layers are the good ones and only the receipt differs: the
    body is spaced differently so that it is held beside the good one.
    """
    body = json.dumps(
        {"layers": layers}, sort_keys=True, indent=None if row is None else 1
    ).encode()
    path = write_cached(
        cache, row or _centres_row(), body, retrieved_utc=RETRIEVED, select=False
    )
    return path.stem


def _assembled(cache: Path, identity: str, entries: tuple[Entry, ...] | None = None):
    build = context(
        cache, (_centres_row(), _areas_row()) if entries is None else entries
    )
    build.selected = {CENTRES: identity}
    build.frame_result = FrameResult({"grid_cell": []}, [], {})
    build.gis_property_singles()
    return build


def _sources(rows) -> list[tuple[object, object]]:
    return [(row["feature_kind"], row.get("source_id")) for row in rows]


def _registered_pair() -> tuple[Entry, Entry]:
    """The two rows as the registry holds them, the centres first."""
    rows = {row.key: row for row in load_registry()}
    assert AREAS in rows, "the registry has no entry of its own for the service areas"
    return rows[CENTRES], rows[AREAS]


# The assembly's own steps that the two rows pass through, in their own order.
_STEPS = ("reviewed_selections", "gis_property_singles")


def _build(cache: Path, entries: tuple[Entry, ...] | None = None):
    """An assembly over the two registry rows. Only the frame is given to it:
    the frame is the step of other sources."""
    build = replace(
        context(cache, _registered_pair() if entries is None else entries), root=ROOT
    )
    build.frame_result = FrameResult({"grid_cell": []}, [], {})
    return build


def _stepped(cache: Path, entries: tuple[Entry, ...] | None = None):
    """Run the check of the selections, then the layer step; return the build."""
    build = _build(cache, entries)
    for name in _STEPS:
        getattr(build, name)()
    return build


def _refused(cache: Path, entries: tuple[Entry, ...] | None = None):
    """The step that refuses, the class of its refusal and its closed reason."""
    build = _build(cache, entries)
    for name in _STEPS:
        try:
            getattr(build, name)()
        except (AssemblyError, SnapshotError, FrameError, gis.LayerError) as error:
            return name, type(error).__name__, str(error)
    return "", "", ""


def _outcome(call) -> tuple[str, str]:
    """What really comes of ``call``: the class of its refusal and its reason.

    Every exception is caught, also one that no guard raised, so a deleted
    guard shows as another outcome at the comparison, never as an error of
    the test itself. Nothing refused is ``("", "")``.
    """
    try:
        call()
    except Exception as error:
        return type(error).__name__, str(error)
    return "", ""


def _rows_of(record, *keys: str) -> list[dict[str, str]]:
    return [item for item in record if item["id"] in keys]


def _audited(build) -> list[dict[str, str]]:
    """The check of completeness as the assembly's final audit runs it.

    The audit reads the whole registry, so the other rows are present here as
    rows only: no step of theirs ran. What it reads of the two rows is what
    the steps before it bound: their receipts, their selection and their table.
    """
    ordinary = tuple(
        row for row in load_registry() if row.kind not in {"company_web", "cdse_backup"}
    )
    assert set(build.entries) <= set(ordinary)
    return gather_audit(replace(build, entries=ordinary))["completeness"]


# --- result 1: an entry of its own, never fetched by itself -----------------


def test_the_service_areas_have_a_source_entry_of_their_own() -> None:
    rows = {row.key: row for row in load_registry()}
    assert AREAS in rows, "the registry has no entry of its own for the service areas"
    areas, centres = rows[AREAS], rows[CENTRES]
    assert (areas.source_id, areas.title_en, areas.url) == (
        AREAS,
        AREAS_TITLE,
        AREAS_URL,
    )
    assert (centres.title_en, centres.url) == (
        "PHCC_LOCATION_2026",
        f"https://{HOST}{CENTRES_PATH}",
    )
    # Exactly one named reason on the row of the areas; the centres carry none.
    assert (areas.skip_reason, centres.skip_reason) == (HELD_REASON, "")
    for name in (
        "publisher",
        "licence_id",
        "licence_basis",
        "decision_record",
        "terms_url",
        "terms_words",
        "terms_read_on",
        "fetch_host",
        "kind",
    ):
        assert getattr(areas, name) == getattr(centres, name), name
    assert replace(_areas_row(), basis_note=areas.basis_note) == areas
    assert AREAS in centres.basis_note


def test_the_entry_leans_on_the_centres_by_a_closed_named_list() -> None:
    held = getattr(registry, "HELD_LAYERS", None)
    assert held == {AREAS: (CENTRES, AREAS_PATH)}
    # The closed list knows the one reason: the word of the fetch log, by its key.
    reason = getattr(registry, "held_skip_reason", None)
    assert reason is not None, "the closed list does not know the skip reason"
    assert reason(AREAS) == HELD_REASON
    rows = (_centres_row(), _areas_row())
    assert rows[1].skip_reason == HELD_REASON and rows[0].skip_reason == ""
    assert registry.held_layer_rows(AREAS, rows) == (rows[1], rows[0])
    # The path of the closed list is a declared layer of the holder's own fetch.
    from eii_custodian.publicdata.gis.fields import declarations

    declared = {layer.service_path for layer in declarations()[CENTRES].layers}
    assert declared == {CENTRES_PATH, AREAS_PATH}
    assert AREAS not in declarations()


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (lambda centres, areas: (centres,), "held_layer_count"),
        (lambda centres, areas: (areas,), "held_layer_count"),
        (lambda centres, areas: (centres, areas, areas), "held_layer_count"),
        (
            lambda centres, areas: (centres, replace(areas, url=AREAS_URL + "/x")),
            "held_layer_mismatch",
        ),
        (
            lambda centres, areas: (centres, replace(areas, kind="https_file")),
            "held_layer_mismatch",
        ),
        (
            lambda centres, areas: (centres, replace(areas, licence_id="INVENTED")),
            "held_layer_mismatch",
        ),
        (
            lambda centres, areas: (
                centres,
                replace(areas, terms_read_on="2026-01-01"),
            ),
            "held_layer_mismatch",
        ),
        (
            lambda centres, areas: (centres, replace(areas, source_id=CENTRES)),
            "held_layer_count",
        ),
        (
            lambda centres, areas: (centres, replace(areas, fetch_host="")),
            "held_layer_mismatch",
        ),
        (
            lambda centres, areas: (centres, replace(areas, skip_reason="")),
            "held_layer_mismatch",
        ),
        (
            lambda centres, areas: (
                centres,
                replace(areas, skip_reason="schema_unconfirmed"),
            ),
            "held_layer_mismatch",
        ),
        (
            lambda centres, areas: (
                replace(centres, skip_reason="schema_unconfirmed"),
                areas,
            ),
            "held_layer_mismatch",
        ),
        (
            lambda centres, areas: (replace(centres, skip_reason=HELD_REASON), areas),
            "held_layer_mismatch",
        ),
        (
            lambda centres, areas: (centres, replace(areas, source_id="gis_other")),
            "held_layer_mismatch",
        ),
        (
            lambda centres, areas: (replace(centres, source_id="gis_other"), areas),
            "held_layer_mismatch",
        ),
        (
            # The two rows still share their kind: only the kind itself refuses.
            lambda centres, areas: (
                replace(centres, kind="https_file"),
                replace(areas, kind="https_file"),
            ),
            "held_layer_mismatch",
        ),
    ],
    ids=[
        "areas_absent",
        "centres_absent",
        "areas_twice",
        "address",
        "kind",
        "licence",
        "terms_day",
        "source_id_of_the_centres",
        "host_empty",
        "areas_without_the_reason",
        "areas_with_another_reason",
        "centres_with_a_reason",
        "centres_with_the_reason_of_the_areas",
        "areas_with_the_source_of_another",
        "centres_with_the_source_of_another",
        "both_of_another_kind",
    ],
)
def test_a_pair_that_does_not_fit_the_closed_list_is_refused(change, reason) -> None:
    resolve = getattr(registry, "held_layer_rows", None)
    assert resolve is not None, "no closed resolution of the held layer"
    rows = change(_centres_row(), _areas_row())
    assert _outcome(lambda: resolve(AREAS, rows)) == ("RegistryError", reason)


def test_a_key_outside_the_closed_list_is_refused() -> None:
    resolve = getattr(registry, "held_layer_rows", None)
    assert resolve is not None, "no closed resolution of the held layer"
    rows = (_centres_row(), _areas_row())
    assert _outcome(lambda: resolve(CENTRES, rows)) == (
        "RegistryError",
        "held_layer_unknown",
    )


def test_an_ordinary_run_asks_the_publisher_nothing_more(tmp_path: Path) -> None:
    alone, both = _Publisher(), _Publisher()
    first = run_build(
        (_centres_row(),), alone, tmp_path / "alone", _clock, _sleep, _fetch_only=True
    )
    second = run_build(
        (_centres_row(), _areas_row()),
        both,
        tmp_path / "both",
        _clock,
        _sleep,
        _fetch_only=True,
    )
    assert len(alone.urls) == 6
    assert len(both.urls) == 6
    assert both.urls == alone.urls
    assert first.failure is None and second.failure is None
    assert f"SKIP {AREAS} held_with_{CENTRES}" in second.lines
    # The row carries a skip reason and names a page of terms: the one line of
    # the areas is the held one, and neither a request nor a file is theirs.
    assert _areas_row().skip_reason == HELD_REASON and _areas_row().terms_url
    assert [line for line in second.lines if AREAS in line] == [
        f"SKIP {AREAS} {HELD_REASON}"
    ]
    assert not (tmp_path / "both" / AREAS).exists()


def test_an_ordinary_run_asks_for_no_terms_page_of_the_areas(tmp_path: Path) -> None:
    """Every other row with a skip reason has its page of terms read apart.

    The committed page of terms is on a host that no run may ask, so the test
    above cannot count that request. Here both rows name a page on the host of
    the services: it is asked once, for the centres, and never for the areas.
    """
    terms = f"https://{HOST}{TERMS_PATH}"
    centres = replace(_centres_row(), terms_url=terms)
    areas = replace(_areas_row(), terms_url=terms)
    alone, both = _Publisher(), _Publisher()
    first = run_build(
        (centres,), alone, tmp_path / "alone", _clock, _sleep, _fetch_only=True
    )
    second = run_build(
        (centres, areas), both, tmp_path / "both", _clock, _sleep, _fetch_only=True
    )
    assert first.failure is None and second.failure is None
    assert alone.urls.count(terms) == 1
    assert len(both.urls) == len(alone.urls)
    assert both.urls == alone.urls
    assert [line for line in second.lines if AREAS in line] == [
        f"SKIP {AREAS} {HELD_REASON}"
    ]
    assert not (tmp_path / "both" / AREAS).exists()


# --- result 2: each row names its own source --------------------------------


def test_one_centre_and_one_area_each_name_their_own_source(tmp_path: Path) -> None:
    build = _assembled(tmp_path, _collected(tmp_path))
    assert _sources(build.tables[TABLE]) == [("centre", CENTRES), ("catchment", AREAS)]
    assert build.table_sources[TABLE] == {CENTRES, AREAS}
    assert build.source_tables == {CENTRES: [TABLE], AREAS: [TABLE]}


def test_every_other_value_key_and_order_stays_as_it_was(tmp_path: Path) -> None:
    """The rows without their source are the rows the key rule made before."""
    layers = _good_layers(tmp_path)
    before = gis.assign_feature_keys(
        [
            {
                "feature_kind": kind,
                "name_en": name_en,
                "name_ar": name_ar,
                "period": None,
                "geometry": gis.geometry_wkb(layer["features"][0]["geometry"], shape),
            }
            for layer, kind, shape, name_en, name_ar in (
                (layers[0], "centre", "point", "SYN CENTRE", "SYN CENTRE AR"),
                (layers[1], "catchment", "polygon", "SYN AREA", "SYN AREA AR"),
            )
        ]
    )
    build = _assembled(tmp_path, _collected(tmp_path))
    rows = build.tables[TABLE]
    assert [
        {name: value for name, value in row.items() if name != "source_id"}
        for row in rows
    ] == before
    assert [list(row) for row in rows] == [[*before[0], "source_id"]] * 2
    assert [row["feature_key"] for row in rows] == [
        "fea-1afb-3f32-2220-c11b",
        "fea-f888-de66-3ffc-03ab",
    ]


def test_a_polygon_layer_from_another_service_is_refused(tmp_path: Path) -> None:
    layers = _good_layers(tmp_path)
    other = {**layers[1], "service_path": OTHER_PATH}
    identity = _held(tmp_path, [*layers, other])
    with pytest.raises(gis.LayerError) as caught:
        _assembled(tmp_path, identity)
    assert caught.value.detail == "health_layer_service"


def test_a_point_layer_from_the_service_of_the_areas_is_refused(tmp_path: Path) -> None:
    layers = _good_layers(tmp_path)
    moved = {**layers[0], "service_path": AREAS_PATH}
    identity = _held(tmp_path, [moved, layers[1]])
    with pytest.raises(gis.LayerError) as caught:
        _assembled(tmp_path, identity)
    assert caught.value.detail == "health_layer_service"


# --- result 4: the refusals, each from the good case with one change --------


def test_a_body_without_the_layer_of_the_areas_is_refused(tmp_path: Path) -> None:
    layers = _good_layers(tmp_path)
    identity = _held(tmp_path, layers[:1])
    with pytest.raises(gis.LayerError) as caught:
        _assembled(tmp_path, identity)
    assert caught.value.detail == "held_layer_missing"


def test_a_body_with_the_layer_of_the_areas_twice_is_refused(tmp_path: Path) -> None:
    layers = _good_layers(tmp_path)
    identity = _held(tmp_path, [*layers, layers[1]])
    with pytest.raises(gis.LayerError) as caught:
        _assembled(tmp_path, identity)
    assert caught.value.detail == "held_layer_repeated"


def test_a_body_with_the_layer_of_the_centres_twice_is_refused(tmp_path: Path) -> None:
    """A centre read twice would be counted twice by every figure around a point."""
    layers = _good_layers(tmp_path)
    identity = _held(tmp_path, [layers[0], *layers])
    with pytest.raises(gis.LayerError) as caught:
        _assembled(tmp_path, identity)
    assert caught.value.detail == "held_layer_repeated"


def test_a_body_without_the_layer_of_the_centres_is_refused(tmp_path: Path) -> None:
    layers = _good_layers(tmp_path)
    identity = _held(tmp_path, layers[1:])
    with pytest.raises(gis.LayerError) as caught:
        _assembled(tmp_path, identity)
    assert caught.value.detail == "held_layer_missing"


@pytest.mark.parametrize(
    "entries",
    [
        "centres_alone",
        "areas_changed",
        "areas_without_the_reason",
        "areas_with_another_reason",
    ],
)
def test_an_assembly_without_the_fitting_pair_is_refused(tmp_path, entries) -> None:
    rows = {
        "centres_alone": (_centres_row(),),
        "areas_changed": (_centres_row(), replace(_areas_row(), url=AREAS_URL + "/x")),
        "areas_without_the_reason": (
            _centres_row(),
            replace(_areas_row(), skip_reason=""),
        ),
        "areas_with_another_reason": (
            _centres_row(),
            replace(_areas_row(), skip_reason="schema_unconfirmed"),
        ),
    }[entries]
    identity = _collected(tmp_path)
    assert _outcome(lambda: _assembled(tmp_path, identity, rows)) == (
        "AssemblyError",
        "assembly_lineage_missing",
    )


def test_binding_the_areas_without_the_fitting_pair_is_refused(tmp_path) -> None:
    """The binding asks the closed list itself, whoever built the rows."""
    from eii_custodian.publicdata import assembly_layers

    bind = getattr(assembly_layers, "_bind_held_layers", None)
    assert bind is not None, "nothing binds the areas to the receipt of the body"
    build = context(tmp_path, (_centres_row(),))
    assert _outcome(lambda: bind(build, _centres_row(), [])) == (
        "AssemblyError",
        "assembly_lineage_missing",
    )


# --- result 4 through the assembly's own steps: one closed reason each -------


def _no_pin(cache: Path) -> None:
    _collected(cache)
    (cache / "snapshot_pins.json").unlink()


def _only_the_areas_pinned(cache: Path) -> None:
    identity = _collected(cache)
    dump(cache / "snapshot_pins.json", {AREAS: identity})


def _body_without_the_areas(cache: Path) -> None:
    select_fixture(cache, CENTRES, _held(cache, _good_layers(cache)[:1]))


def _body_with_the_centres_twice(cache: Path) -> None:
    layers = _good_layers(cache)
    select_fixture(cache, CENTRES, _held(cache, [layers[0], *layers]))


def _body_with_the_areas_alone(cache: Path) -> None:
    select_fixture(cache, CENTRES, _held(cache, _good_layers(cache)[1:]))


def _receipt_of_another_source(cache: Path) -> None:
    other = replace(_centres_row(), source_id="gis_rail")
    select_fixture(cache, CENTRES, _held(cache, _good_layers(cache), other))


def _receipt_of_another_key(cache: Path) -> None:
    """A whole held snapshot of another entry, laid in the folder of the centres."""
    good = cache.parent / "good"
    good.mkdir()
    layers = _good_layers(good)
    other = replace(_centres_row(), key="gis_rail", source_id="gis_rail")
    foreign = cache.parent / "foreign"
    identity = _held(foreign, layers, other)
    shutil.copytree(foreign / "gis_rail", cache / CENTRES)
    select_fixture(cache, CENTRES, identity)


def _bytes_changed(cache: Path) -> None:
    body = read_snapshot(cache / CENTRES, _collected(cache)).path
    changed = body.read_bytes().replace(b"SYN AREA", b"SYN AREB")
    assert changed != body.read_bytes() and len(changed) == body.stat().st_size
    body.write_bytes(changed)


def _areas_pinned_to_the_held_body(cache: Path) -> None:
    select_fixture(cache, AREAS, _collected(cache))


def _areas_pinned_to_a_body_of_their_own(cache: Path) -> None:
    body = json.dumps({"layers": _good_layers(cache)[1:]}).encode()
    write_cached(cache, _areas_row(), body, retrieved_utc=RETRIEVED)
    assert set(json.loads((cache / "snapshot_pins.json").read_text())) == {
        CENTRES,
        AREAS,
    }


@pytest.mark.parametrize(
    ("change", "refusal"),
    [
        (
            _no_pin,
            ("reviewed_selections", "AssemblyError", "snapshot_selection_invalid"),
        ),
        (
            _only_the_areas_pinned,
            ("reviewed_selections", "AssemblyError", "snapshot_selection_invalid"),
        ),
        (
            _body_without_the_areas,
            ("gis_property_singles", "LayerError", "held_layer_missing"),
        ),
        (
            _body_with_the_centres_twice,
            ("gis_property_singles", "LayerError", "held_layer_repeated"),
        ),
        (
            _body_with_the_areas_alone,
            ("gis_property_singles", "LayerError", "held_layer_missing"),
        ),
        (
            _receipt_of_another_source,
            ("reviewed_selections", "AssemblyError", "assembly_lineage_missing"),
        ),
        (
            _receipt_of_another_key,
            ("reviewed_selections", "AssemblyError", "assembly_lineage_missing"),
        ),
        (
            _bytes_changed,
            ("reviewed_selections", "SnapshotError", "snapshot_hash_mismatch"),
        ),
        (
            _areas_pinned_to_the_held_body,
            ("gis_property_singles", "AssemblyError", "snapshot_selection_invalid"),
        ),
        (
            _areas_pinned_to_a_body_of_their_own,
            ("gis_property_singles", "AssemblyError", "snapshot_selection_invalid"),
        ),
    ],
    ids=[
        "no_snapshot_of_the_centres",
        "only_the_areas_pinned",
        "body_without_the_layer_of_the_areas",
        "body_with_the_layer_of_the_centres_twice",
        "body_with_the_layer_of_the_areas_alone",
        "receipt_of_another_source",
        "receipt_of_another_key",
        "bytes_not_those_of_the_receipt",
        "areas_pinned_to_the_held_body",
        "areas_pinned_to_a_body_of_their_own",
    ],
)
def test_a_missing_or_foreign_body_is_refused_through_the_steps(
    tmp_path: Path, change, refusal
) -> None:
    """Each case is the good case with one change, through the assembly's steps."""
    cache = tmp_path / "cache"
    cache.mkdir()
    change(cache)
    assert _refused(cache) == refusal


def test_the_good_case_passes_the_same_steps(tmp_path: Path) -> None:
    """The control of the refusals above: nothing changed, nothing refused."""
    _collected(tmp_path)
    assert _refused(tmp_path) == ("", "", "")


def test_bytes_changed_after_the_selections_are_refused_by_the_layer_step(
    tmp_path: Path,
) -> None:
    identity = _collected(tmp_path)
    build = _build(tmp_path)
    build.reviewed_selections()
    body = read_snapshot(tmp_path / CENTRES, identity).path
    body.write_bytes(body.read_bytes().replace(b"SYN AREA", b"SYN AREB"))
    with pytest.raises(FrameError) as caught:
        build.gis_property_singles()
    assert str(caught.value) == f"{CENTRES}: snapshot_hash_mismatch"
    assert TABLE not in build.tables and AREAS not in build.receipts


def _derive():
    derive = getattr(gis, "held_layer_receipt", None)
    assert derive is not None, "no receipt of the held layer: the areas have no source"
    return derive


def _receipt_and_layers(tmp_path: Path):
    layers = _good_layers(tmp_path)
    snapshot = read_snapshot(tmp_path / CENTRES, _collected(tmp_path))
    return dict(snapshot.sidecar), layers


def test_the_receipt_of_the_areas_copies_the_receipt_of_the_held_body(tmp_path) -> None:
    derive = _derive()
    receipt, layers = _receipt_and_layers(tmp_path)
    # Values that differ from the registry's own, so a copy from the registry shows.
    receipt.update(
        registry_licence_id="INVENTED-licence",
        licence_basis="INVENTED-basis",
        terms_words="INVENTED terms words",
        terms_read_on="2026-12-01",
        publisher="INVENTED publisher",
    )
    derived = derive(_areas_row(), _centres_row(), receipt, layers)
    # The licence is the one the held receipt records beside its marker; the
    # areas have no receipt file, so theirs is not in the marker's form.
    assert receipt["licence_id"] == private_use.PRIVATE_USE_MARKER
    assert derived.pop("licence_id") == "INVENTED-licence"
    assert "registry_licence_id" not in derived
    del receipt["licence_id"], receipt["registry_licence_id"]
    own = {
        "key": AREAS,
        "source_id": AREAS,
        "title_en": AREAS_TITLE,
        "fetch_url": AREAS_URL,
        "landing_url": AREAS_URL,
        "columns": [
            {"name": name, "type": kind} for name, kind in _areas_row().columns
        ],
    }
    assert {name: derived[name] for name in own} == own
    assert {name: value for name, value in derived.items() if name not in own} == {
        name: value for name, value in receipt.items() if name not in own
    }
    assert derived["retrieved_utc"] == RETRIEVED != _areas_row().terms_read_on
    assert (
        derived["sha256"]
        == hashlib.sha256(
            read_snapshot(tmp_path / CENTRES, derived["sha256"]).body
        ).hexdigest()
    )
    assert receipt["key"] == CENTRES and receipt["title_en"] == "PHCC_LOCATION_2026"


@pytest.mark.parametrize("field", ["licence_id", "retrieved_utc", "sha256"])
@pytest.mark.parametrize(
    "value", ["absent", "", "  ", 7], ids=["absent", "empty", "blank", "number"]
)
def test_a_receipt_that_lacks_a_value_is_refused_not_filled(tmp_path, field, value):
    derive = _derive()
    receipt, layers = _receipt_and_layers(tmp_path)
    if value == "absent":
        del receipt[field]
    else:
        receipt[field] = value
    assert _outcome(lambda: derive(_areas_row(), _centres_row(), receipt, layers)) == (
        "LayerError",
        "held_layer_" + field,
    )


@pytest.mark.parametrize(
    "value", ["absent", "", "  ", 7], ids=["absent", "empty", "blank", "number"]
)
def test_a_marked_receipt_without_its_recorded_licence_is_refused(tmp_path, value):
    """The marker alone is never released as the licence of the areas."""
    derive = _derive()
    receipt, layers = _receipt_and_layers(tmp_path)
    assert receipt["licence_id"] == private_use.PRIVATE_USE_MARKER
    if value == "absent":
        del receipt["registry_licence_id"]
    else:
        receipt["registry_licence_id"] = value
    with pytest.raises(gis.LayerError) as caught:
        derive(_areas_row(), _centres_row(), receipt, layers)
    assert caught.value.detail == "held_layer_licence_id"


@pytest.mark.parametrize(
    "change",
    [
        {"key": "gis_rail"},
        {"source_id": "gis_rail"},
        {"key": AREAS, "source_id": AREAS},
    ],
    ids=["key", "source_id", "own_identity"],
)
def test_a_receipt_of_another_source_is_refused(tmp_path, change) -> None:
    derive = _derive()
    receipt, layers = _receipt_and_layers(tmp_path)
    receipt.update(change)
    with pytest.raises(gis.LayerError) as caught:
        derive(_areas_row(), _centres_row(), receipt, layers)
    assert caught.value.detail == "held_layer_receipt"


def test_a_holder_outside_the_closed_list_is_refused(tmp_path) -> None:
    derive = _derive()
    receipt, layers = _receipt_and_layers(tmp_path)
    other = replace(_centres_row(), key="gis_rail", source_id="gis_rail")
    receipt.update(key="gis_rail", source_id="gis_rail")
    with pytest.raises(gis.LayerError) as caught:
        derive(_areas_row(), other, receipt, layers)
    assert caught.value.detail == "held_layer_receipt"


@pytest.mark.parametrize(
    "change",
    [
        {"fetch_url": f"https://www.gisqatar.org.qa{AREAS_PATH}/1/query"},
        {"fetch_url": ""},
        {"fetch_url": None},
        {"entry_url": f"https://{HOST}{CENTRES_PATH}"},
        {"entry_url": AREAS_URL + "/"},
        {"holder_url": f"https://www.gisqatar.org.qa{CENTRES_PATH}"},
        {"holder_url": CENTRES_URL + "?f=json"},
        {"holder_url": f"http://{HOST}{CENTRES_PATH}"},
        {"holder_url": "https://[INVENTED" + CENTRES_PATH},
    ],
    ids=[
        "receipt_host",
        "receipt_blank",
        "receipt_null",
        "entry_path",
        "entry_slash",
        "holder_host",
        "holder_query",
        "holder_scheme",
        "holder_unreadable",
    ],
)
def test_an_address_the_receipt_and_the_layer_do_not_give_is_refused(tmp_path, change):
    """The address of each row is the host of the receipt and the path of its layer.

    The row of the centres is asked as the row of the areas is: a release
    shows its address only when the receipt and the layer give exactly it.
    """
    derive = _derive()
    receipt, layers = _receipt_and_layers(tmp_path)
    areas, centres = _areas_row(), _centres_row()
    if "entry_url" in change:
        areas = replace(areas, url=change["entry_url"])
    elif "holder_url" in change:
        centres = replace(centres, url=change["holder_url"])
    else:
        receipt.update(change)
    assert _outcome(lambda: derive(areas, centres, receipt, layers)) == (
        "LayerError",
        "held_layer_address",
    )


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (lambda layers: [layers[0], *layers], "held_layer_repeated"),
        (lambda layers: layers[1:], "held_layer_missing"),
        (lambda layers: [*layers, layers[1]], "held_layer_repeated"),
        (lambda layers: layers[:1], "held_layer_missing"),
    ],
    ids=["centres_twice", "centres_missing", "areas_twice", "areas_missing"],
)
def test_each_service_stands_once_in_the_held_body(tmp_path, change, reason) -> None:
    """The binding counts the layer of the centres as it counts the layer of the areas."""
    derive = _derive()
    receipt, layers = _receipt_and_layers(tmp_path)
    assert derive(_areas_row(), _centres_row(), receipt, layers)["key"] == AREAS
    changed = change(layers)
    assert _outcome(lambda: derive(_areas_row(), _centres_row(), receipt, changed)) == (
        "LayerError",
        reason,
    )


@pytest.mark.parametrize("emptied", [0, 1], ids=["centres", "areas"])
def test_a_layer_without_a_feature_is_still_a_layer(tmp_path: Path, emptied) -> None:
    """An empty layer of a service is counted: only an absent one is missing."""
    layers = _good_layers(tmp_path)
    layers[emptied] = {**layers[emptied], "features": [], "count": 0}
    kept = [("catchment", AREAS), ("centre", CENTRES)][emptied]
    select_fixture(tmp_path, CENTRES, _held(tmp_path, layers))
    build = _build(tmp_path)
    assert _outcome(lambda: [getattr(build, name)() for name in _STEPS]) == ("", "")
    assert _sources(build.tables[TABLE]) == [kept]
    assert build.table_sources[TABLE] == {CENTRES, AREAS}


# --- results 3 and 5: the whole way to the source rows of the producer ------


def _columns() -> list[dict[str, object]]:
    text = [
        dict(name=name, logical_type="string", nullable=nullable)
        for name, nullable in (
            ("feature_kind", False),
            ("name_en", True),
            ("name_ar", True),
            ("period", True),
        )
    ]
    return [
        *text,
        dict(
            name="geometry",
            logical_type="geometry",
            nullable=False,
            srid=4326,
            geometry_type="Geometry",
        ),
        dict(name="feature_key", logical_type="string", nullable=False),
        dict(name="source_id", logical_type="string", nullable=False),
    ]


def _reference(cache: Path, identity: str) -> dict[str, object]:
    snapshot = read_snapshot(cache / CENTRES, identity)
    return dict(
        format="sidecar",
        receipt=dict(
            path=snapshot.receipt_path.relative_to(cache).as_posix(),
            sha256=hashlib.sha256(snapshot.receipt_path.read_bytes()).hexdigest(),
        ),
        body=dict(
            path=snapshot.path.relative_to(cache).as_posix(), sha256=snapshot.sha256
        ),
    )


def _whole_way(
    cache: Path,
    areas_identity: str | None = None,
    centres_identity: str | None = None,
):
    """Held body, the assembly's own steps, release spec: all the producer reads.

    The check of the selections and the layer step are the assembly's own, over
    the two rows of the registry. The fixture's other source and its audit of
    the whole inventory stand in for the steps of other sources only.
    """
    spec = inputs(cache)
    identity = _collected(cache)
    build = _stepped(cache)
    assert build.selected == {CENTRES: identity}
    spec["sources"] = {
        CENTRES: _reference(cache, centres_identity or identity),
        AREAS: _reference(cache, areas_identity or identity),
    }
    spec["tables"] = [
        dict(
            name=TABLE,
            phase="gis_property_singles",
            columns=_columns(),
            source_keys=[CENTRES, AREAS],
        )
    ]
    dump(cache / "review/release_spec.json", spec)
    return build, read_snapshot(cache / CENTRES, identity)


def _prepared(cache: Path):
    try:
        return producer.prepare(cache), None
    except ValueError as error:
        return None, str(error)


def test_the_whole_way_from_the_held_body_to_the_source_rows(tmp_path: Path) -> None:
    """The assembly's own steps in their own order, with both rows of the registry.

    The check of the selections, the layer step, the check of completeness as
    the final audit runs it, and the source rows of the producer. Nothing of
    the two rows is replaced by a stand-in.
    """
    build, snapshot = _whole_way(tmp_path)
    # The check of the selections asked the areas for no snapshot and bound
    # none; the layer step bound them to the held body of the centres.
    assert AREAS not in build.selected
    assert build.selection_reads[AREAS] == build.selection_reads[CENTRES]
    assert _sources(build.tables[TABLE]) == [("centre", CENTRES), ("catchment", AREAS)]
    assert build.table_sources[TABLE] == {CENTRES, AREAS}
    # The check of completeness: both in use, the areas never "no data".
    record = _audited(build)
    assert _rows_of(record, CENTRES, AREAS) == [
        {"id": CENTRES, "state": "in use", "reason": ""},
        {"id": AREAS, "state": "in use", "reason": ""},
    ]
    candidate, refusal = _prepared(tmp_path)
    assert refusal is None
    tables = {table["name"]: table["rows"] for table in candidate["tables"]}
    assert _sources(tables[TABLE]) == [("centre", CENTRES), ("catchment", AREAS)]
    rows = {row["source_id"]: row for row in tables["source_registry"]}
    assert set(rows) == {CENTRES, AREAS}
    receipt = snapshot.sidecar
    assert (rows[AREAS]["title"], rows[AREAS]["url"]) == (AREAS_TITLE, AREAS_URL)
    assert (rows[CENTRES]["title"], rows[CENTRES]["url"]) == (
        "PHCC_LOCATION_2026",
        CENTRES_URL,
    )
    # The collector read the areas last, so the address of the fetch is a
    # query of their service. The receipt, the receipt the layer step bound
    # and the stored record of that step still hold it: only the row differs.
    fetched = read_snapshot(tmp_path / CENTRES, snapshot.sha256).sidecar["fetch_url"]
    assert fetched == receipt["fetch_url"] != CENTRES_URL
    assert urlsplit(fetched).path == AREAS_PATH + "/1/query"
    assert build.receipts[CENTRES]["fetch_url"] == fetched
    stored = json.loads((tmp_path / PHASE).read_bytes())["source_chain"]
    assert (stored[CENTRES]["fetch_url"], stored[AREAS]["fetch_url"]) == (
        fetched,
        AREAS_URL,
    )
    # Everything else of both rows is the one receipt's: one held body, one
    # hash, one day of retrieval, one licence, one reading of the terms.
    shared = {
        name: value
        for name, value in rows[CENTRES].items()
        if name not in {"source_id", "title", "url"}
    }
    assert {
        name: value
        for name, value in rows[AREAS].items()
        if name not in {"source_id", "title", "url"}
    } == shared
    assert shared == dict(
        kind="public_dataset",
        publisher=receipt["publisher"],
        licence=receipt["registry_licence_id"],
        licence_basis=receipt["licence_basis"],
        terms_words=receipt["terms_words"],
        terms_read_on=receipt["terms_read_on"],
        retrieved_on=RETRIEVED_DAY,
        sha256=hashlib.sha256(snapshot.body).hexdigest(),
        commit_allowed=False,
        attribution=receipt["publisher"],
        public_splits=None,
    )
    assert shared["retrieved_on"] != shared["terms_read_on"] == "2026-11-27"
    lineage = [
        row["source_id"] for row in tables["fact_lineage"] if row["table_name"] == TABLE
    ]
    assert lineage == [CENTRES, AREAS]
    assert [
        (source["source_id"], source["title"], source["url"], source["sha256"])
        for source in candidate["sources"]
    ] == [
        (CENTRES, "PHCC_LOCATION_2026", CENTRES_URL, shared["sha256"]),
        (AREAS, AREAS_TITLE, AREAS_URL, shared["sha256"]),
    ]


def test_the_table_and_the_list_of_sources_show_the_address_of_the_centres(
    tmp_path: Path,
) -> None:
    """Result 1 in one comparison: the row of the table and the entry of the list."""
    _whole_way(tmp_path)
    candidate, refusal = _prepared(tmp_path)
    assert refusal is None
    tables = {table["name"]: table["rows"] for table in candidate["tables"]}
    shown = {
        "source_registry": {
            row["source_id"]: row["url"] for row in tables["source_registry"]
        },
        "sources": {
            source["source_id"]: source["url"] for source in candidate["sources"]
        },
    }
    both = {CENTRES: CENTRES_URL, AREAS: AREAS_URL}
    assert shown == {"source_registry": both, "sources": both}


def test_an_area_row_without_its_source_is_not_given_the_first(tmp_path: Path) -> None:
    """A stored area row that lost its source is refused, never credited."""
    _whole_way(tmp_path)
    path = tmp_path / "assembly/gis_property_singles.json"
    phase = json.loads(path.read_bytes())
    assert phase["tables"][TABLE][1].pop("source_id", None) == AREAS
    dump(path, phase)
    assert _prepared(tmp_path) == (None, "producer_chain_incomplete")


def _stored(cache: Path, change) -> None:
    """Change the stored record of the layer step, as the producer reads it."""
    phase = json.loads((cache / PHASE).read_bytes())
    change(phase)
    dump(cache / PHASE, phase)


def _spec(cache: Path, change) -> None:
    spec = json.loads((cache / producer.SPEC).read_bytes())
    change(spec)
    dump(cache / producer.SPEC, spec)


def _one_source(cache: Path, kept: str, row: int | None = None) -> None:
    """The stored record and the spec name ``kept`` alone for the health table.

    With ``row`` only that stored row stays; else both stay and both name
    ``kept``. Everything else of the record and the spec is as the steps wrote it.
    """
    gone = AREAS if kept == CENTRES else CENTRES

    def record(phase) -> None:
        rows = phase["tables"][TABLE]
        phase["tables"][TABLE] = [
            {**item, "source_id": kept}
            for item in (rows if row is None else [rows[row]])
        ]
        phase["table_sources"][TABLE] = [kept]
        del phase["source_tables"][gone], phase["source_chain"][gone]

    def spec(document) -> None:
        del document["sources"][gone]
        document["tables"][0]["source_keys"] = [kept]

    _stored(cache, record)
    _spec(cache, spec)


def _set_row(index: int, **values):
    return lambda phase: phase["tables"][TABLE][index].update(values)


@pytest.mark.parametrize(
    "change",
    [
        _set_row(1, source_id=CENTRES),
        _set_row(0, source_id=AREAS),
        _set_row(0, feature_kind="INVENTED kind"),
        _set_row(1, feature_kind="INVENTED kind"),
        _set_row(0, feature_kind="catchment"),
        _set_row(1, feature_kind="centre"),
        _set_row(1, feature_kind=None),
    ],
    ids=[
        "an_area_with_the_source_of_the_centres",
        "a_centre_with_the_source_of_the_areas",
        "a_centre_of_an_unknown_kind",
        "an_area_of_an_unknown_kind",
        "a_row_of_the_centres_called_an_area",
        "a_row_of_the_areas_called_a_centre",
        "an_area_without_a_kind",
    ],
)
def test_a_stored_row_names_the_source_of_its_kind(tmp_path: Path, change) -> None:
    """A centre names the centres and an area names the areas, or nothing is released.

    Each case is the stored record of the good pair with one value of one row
    changed; both sources are sources of the table, so membership alone passes.
    """
    _whole_way(tmp_path)
    assert _prepared(tmp_path)[1] is None
    _stored(tmp_path, change)
    assert _prepared(tmp_path) == (None, "producer_chain_incomplete")


@pytest.mark.parametrize("tag", ["named", "absent"])
def test_a_spec_of_the_centres_alone_cannot_credit_an_area(tmp_path: Path, tag) -> None:
    """One source in the spec: an area is not given it, named on the row or not."""
    _whole_way(tmp_path)
    _one_source(tmp_path, CENTRES)
    if tag == "absent":
        _stored(tmp_path, lambda phase: phase["tables"][TABLE][1].pop("source_id"))
    assert _prepared(tmp_path) == (None, "producer_chain_incomplete")


def test_a_spec_of_the_centres_alone_with_centres_only_is_released(
    tmp_path: Path,
) -> None:
    """The counter-case: the same record and spec with the row of the centres alone."""
    _whole_way(tmp_path)
    _one_source(tmp_path, CENTRES, row=0)
    candidate, refusal = _prepared(tmp_path)
    assert refusal is None
    tables = {table["name"]: table["rows"] for table in candidate["tables"]}
    assert _sources(tables[TABLE]) == [("centre", CENTRES)]
    assert [row["source_id"] for row in tables["source_registry"]] == [CENTRES]


def _second_receipt(cache: Path, identity: str, name: str, **changes) -> dict:
    """The reference of another receipt of the held body, with its own right hash."""
    snapshot = read_snapshot(cache / CENTRES, identity)
    body = (
        json.dumps({**snapshot.sidecar, **changes}, sort_keys=True).encode()
        if changes
        else snapshot.receipt_path.read_bytes()
    )
    path = cache / "review" / name
    path.write_bytes(body)
    return {
        **_reference(cache, identity),
        "receipt": dict(
            path=path.relative_to(cache).as_posix(),
            sha256=hashlib.sha256(body).hexdigest(),
        ),
    }


@pytest.mark.parametrize("key", [AREAS, CENTRES])
def test_a_second_receipt_of_the_one_body_is_refused(tmp_path: Path, key) -> None:
    """Two rows of one body have one reference: one receipt, one day of the terms.

    The second receipt has its own right hash, the same body and the same
    retrieval, and another valid day on which the terms were read.
    """
    _, snapshot = _whole_way(tmp_path)
    assert _prepared(tmp_path)[1] is None
    second = _second_receipt(
        tmp_path, snapshot.sha256, "second.meta.json", terms_read_on="2026-12-01"
    )
    good = _reference(tmp_path, snapshot.sha256)
    assert second["body"] == good["body"] and second["receipt"] != good["receipt"]
    row, _ = producer._source(tmp_path, key, second, {})
    assert row["terms_read_on"] == "2026-12-01" != snapshot.sidecar["terms_read_on"]
    _spec(tmp_path, lambda spec: spec["sources"].update({key: second}))
    assert _prepared(tmp_path) == (None, "producer_chain_incomplete")


_OTHER_TERMS = {"terms_read_on": "2026-12-01", "terms_words": "INVENTED other terms"}


def _replace_pair_receipt(cache: Path, field: str) -> None:
    """Both references agree, but one term differs from the assembly's record."""
    _, snapshot = _whole_way(cache)
    value = _OTHER_TERMS[field]
    assert snapshot.sidecar[field] != value
    other = _second_receipt(cache, snapshot.sha256, "other.meta.json", **{field: value})
    _spec(cache, lambda spec: spec["sources"].update({CENTRES: other, AREAS: other}))


@pytest.mark.parametrize("field", _OTHER_TERMS)
def test_the_shared_receipt_must_match_the_recorded_terms(
    tmp_path: Path, field
) -> None:
    _replace_pair_receipt(tmp_path, field)
    assert _prepared(tmp_path) == (None, "producer_chain_incomplete")


@pytest.mark.parametrize("key", [CENTRES, AREAS])
@pytest.mark.parametrize("field", _OTHER_TERMS)
def test_each_held_source_needs_both_recorded_terms(tmp_path: Path, key, field) -> None:
    _whole_way(tmp_path)
    _stored(tmp_path, lambda phase: phase["source_chain"][key].pop(field))
    assert _prepared(tmp_path) == (None, "producer_chain_incomplete")


@pytest.mark.parametrize("key", [CENTRES, AREAS])
def test_each_held_source_matches_its_own_record(tmp_path: Path, key) -> None:
    _whole_way(tmp_path)
    _stored(
        tmp_path,
        lambda phase: phase["source_chain"][key].update(terms_read_on="2026-12-01"),
    )
    assert _prepared(tmp_path) == (None, "producer_chain_incomplete")


def test_a_held_pair_needs_a_record_even_without_a_table(tmp_path: Path) -> None:
    """Extra spec sources still reach the registry even if no table lists them."""
    inputs(tmp_path)
    ref = _reference(tmp_path, _collected(tmp_path))
    _spec(tmp_path, lambda spec: spec["sources"].update({CENTRES: ref, AREAS: ref}))
    assert _prepared(tmp_path) == (None, "producer_chain_incomplete")


def test_the_same_receipt_at_another_place_is_another_reference(tmp_path: Path) -> None:
    """The reference is compared in every part, the path of the receipt included."""
    _, snapshot = _whole_way(tmp_path)
    copied = _second_receipt(tmp_path, snapshot.sha256, "copied.meta.json")
    original = _reference(tmp_path, snapshot.sha256)["receipt"]
    assert copied["receipt"]["sha256"] == original["sha256"]
    assert copied["receipt"]["path"] != original["path"]
    assert producer._source(tmp_path, AREAS, copied, {})[0]["source_id"] == AREAS
    _spec(tmp_path, lambda spec: spec["sources"].update({AREAS: copied}))
    assert _prepared(tmp_path) == (None, "producer_chain_incomplete")


def _with_recorded_terms(check):
    """Keep terms fixed while varying just the references under test."""
    terms = dict(terms_words="INVENTED terms", terms_read_on="2026-11-27")
    pair = {CENTRES: terms, AREAS: terms}
    return lambda refs: check(refs, pair, [pair])


@pytest.mark.parametrize(
    "leaf",
    [
        ("format",),
        ("receipt", "path"),
        ("receipt", "sha256"),
        ("body", "path"),
        ("body", "sha256"),
    ],
    ids=["format", "receipt_path", "receipt_sha256", "body_path", "body_sha256"],
)
def test_each_part_of_the_two_references_is_compared(tmp_path: Path, leaf) -> None:
    """One part of the reference of the areas changed alone: the pair is refused."""
    compare = getattr(producer, "_held_references", None)
    assert compare is not None, "nothing compares the two references of one body"
    compare = _with_recorded_terms(compare)
    good = _reference(tmp_path, _collected(tmp_path))
    assert compare({CENTRES: good, AREAS: json.loads(json.dumps(good))}) is None
    changed = json.loads(json.dumps(good))
    holder = changed
    for name in leaf[:-1]:
        holder = holder[name]
    holder[leaf[-1]] += "x"
    assert _outcome(lambda: compare({CENTRES: good, AREAS: changed})) == (
        "ValueError",
        "producer_chain_incomplete",
    )
    assert _outcome(lambda: compare({CENTRES: changed, AREAS: good})) == (
        "ValueError",
        "producer_chain_incomplete",
    )


def test_the_references_of_other_sources_are_not_compared(tmp_path: Path) -> None:
    """Only a held layer is bound to its holder: every other key stays free."""
    compare = getattr(producer, "_held_references", None)
    assert compare is not None, "nothing compares the two references of one body"
    compare = _with_recorded_terms(compare)
    good = _reference(tmp_path, _collected(tmp_path))
    other = {**good, "format": "manifest"}
    assert compare({CENTRES: good}) is None
    assert compare({CENTRES: good, "gis_rail": other}) is None
    assert compare({"gis_rail": other}) is None
    assert _outcome(lambda: compare({AREAS: good})) == (
        "ValueError",
        "producer_chain_incomplete",
    )


def test_a_spec_of_the_areas_without_the_centres_is_refused(tmp_path: Path) -> None:
    """The areas are read from the body of the centres: never released alone.

    The stored record and the spec name the areas alone and agree with each
    other, so nothing but the missing holder stands against them.
    """
    _whole_way(tmp_path)
    _one_source(tmp_path, AREAS, row=1)
    assert _prepared(tmp_path) == (None, "producer_chain_incomplete")


def test_the_address_of_the_centres_is_checked_before_it_is_shown(
    tmp_path: Path,
) -> None:
    """A receipt from another host gives no address of the centres to show."""
    moved = replace(_centres_row(), url=f"https://www.gisqatar.org.qa{CENTRES_PATH}")
    changed = _held(tmp_path, _good_layers(tmp_path), moved)
    _whole_way(tmp_path, centres_identity=changed)
    reference = _reference(tmp_path, changed)
    assert _outcome(lambda: producer._source(tmp_path, CENTRES, reference, {})) == (
        "LayerError",
        "held_layer_address",
    )
    assert _prepared(tmp_path) == (None, "held_layer_address")


def test_a_body_of_the_centres_alone_shows_the_address_of_its_fetch(
    tmp_path: Path,
) -> None:
    """The ordinary way: without the layer of the areas the row is the receipt's.

    The address is an invented query of the centres' own service, so it shows
    whether the row copied the receipt or the registry.
    """
    fetched = CENTRES_URL + "/1/query?where=1%3D1&f=json"
    row = replace(_centres_row(), url=fetched)
    identity = _held(tmp_path, _good_layers(tmp_path)[:1], row)
    reference = _reference(tmp_path, identity)
    shown: list = []
    assert _outcome(
        lambda: shown.extend(producer._source(tmp_path, CENTRES, reference, {}))
    ) == ("", "")
    source, receipt = shown
    assert source["url"] == receipt["fetch_url"] == fetched != CENTRES_URL
    assert (source["source_id"], source["title"]) == (CENTRES, "PHCC_LOCATION_2026")


def test_the_areas_add_three_rows_of_lineage_one_for_each_table(tmp_path: Path) -> None:
    """The second source adds one row of lineage for each of three tables."""
    _whole_way(tmp_path)
    candidate, refusal = _prepared(tmp_path)
    assert refusal is None
    tables = {table["name"]: table["rows"] for table in candidate["tables"]}
    lineage = [(row["source_id"], row["table_name"]) for row in tables["fact_lineage"]]
    named = [TABLE, "fact_lineage", "source_registry"]
    assert sorted(lineage) == sorted(
        (key, name) for key in (CENTRES, AREAS) for name in named
    )
    assert [name for key, name in lineage if key == AREAS] == named
    assert len(lineage) - len([key for key, _ in lineage if key == CENTRES]) == 3


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (lambda layers: layers[:1], "held_layer_missing"),
        (lambda layers: [*layers, layers[1]], "held_layer_repeated"),
        (lambda layers: {"0": layers[1]}, "producer_schema_refused"),
        (lambda layers: [*layers, 7], "producer_schema_refused"),
        (lambda layers: [layers[0], *layers], "held_layer_repeated"),
        (lambda layers: layers[1:], "held_layer_missing"),
    ],
    ids=[
        "missing",
        "repeated",
        "not_a_list",
        "not_objects",
        "centres_repeated",
        "centres_missing",
    ],
)
def test_the_producer_refuses_a_body_that_does_not_hold_the_areas_once(
    tmp_path: Path, change, reason
) -> None:
    changed = _held(tmp_path, change(_good_layers(tmp_path)))
    _whole_way(tmp_path, changed)
    assert _prepared(tmp_path) == (None, reason)


def test_the_producer_refuses_a_registry_without_the_fitting_pair(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _whole_way(tmp_path)
    assert _prepared(tmp_path)[1] is None
    alone = (_centres_row(),)
    monkeypatch.setattr(producer, "load_registry", lambda: alone)
    assert _outcome(lambda: producer.prepare(tmp_path)) == (
        "ValueError",
        "producer_chain_incomplete",
    )


def test_the_producer_refuses_an_address_of_another_host(tmp_path: Path) -> None:
    moved = replace(_centres_row(), url=f"https://www.gisqatar.org.qa{CENTRES_PATH}")
    changed = _held(tmp_path, _good_layers(tmp_path), moved)
    _whole_way(tmp_path, changed)
    assert _prepared(tmp_path) == (None, "held_layer_address")


# --- result 6: the closed lists and the check of completeness ---------------


def _checked(entries, pack=(CENTRES, AREAS)) -> list[dict[str, str]]:
    return c.check(
        entries=entries,
        pack=c.Pack(dict.fromkeys(pack, ()), frozenset()),
        inventory={CENTRES: (), AREAS: ()},
        catalogue={TABLE},
        receipts={},
        outputs={},
        absences={},
        cached_source_ids=(),
    )


def _completeness(record) -> list[tuple[str, str]]:
    return [
        (item["id"], item["reason"])
        for item in record
        if item["reason"].startswith("source_completeness")
    ]


def test_completeness_accepts_the_pair_when_the_pack_names_both() -> None:
    assert _completeness(_checked((_centres_row(), _areas_row()))) == []


def test_completeness_refuses_a_pack_that_names_only_the_centres() -> None:
    """The pack names each service at its own entry: one row never covers both."""
    found = _completeness(_checked((_centres_row(), _areas_row()), pack=(CENTRES,)))
    assert found == [
        (AREAS, "source_completeness: missing pack source"),
        (AREAS, "source_completeness: extra registry source"),
    ]


@pytest.mark.parametrize("kept", [CENTRES, AREAS])
def test_completeness_refuses_a_registry_with_one_of_the_two(kept: str) -> None:
    row = _centres_row() if kept == CENTRES else _areas_row()
    missing = AREAS if kept == CENTRES else CENTRES
    found = _completeness(_checked((row,)))
    assert (AREAS, "source_completeness: held layer without its pair") in found
    assert (missing, "source_completeness: missing registry source") in found


def test_completeness_refuses_a_pair_that_does_not_fit() -> None:
    rows = (_centres_row(), replace(_areas_row(), url=AREAS_URL + "/x"))
    assert _completeness(_checked(rows)) == [
        (AREAS, "source_completeness: held layer pair")
    ]


def test_completeness_still_refuses_a_source_the_pack_does_not_name() -> None:
    """A source without a pack row of its own is refused, held layer or not."""
    other = replace(_areas_row(), key="gis_other", source_id="gis_other")
    found = _completeness(_checked((_centres_row(), _areas_row(), other)))
    assert found == [("gis_other", "source_completeness: extra registry source")]
    record = c.check(
        entries=(_areas_row(),),
        pack=c.Pack({}, frozenset()),
        inventory={AREAS: ()},
        catalogue={TABLE},
        receipts={},
        outputs={},
        absences={},
        cached_source_ids=(),
    )
    assert (AREAS, "source_completeness: missing pack source") in _completeness(record)


def test_the_closed_list_of_source_ids_knows_both() -> None:
    assert PACK_IDENTITIES.get(AREAS, "absent") == ()
    assert PACK_IDENTITIES[CENTRES] == ()
    assert {CENTRES, AREAS} <= c.TASK_SOURCES


def test_the_private_form_of_the_receipts_reads_the_receipt_of_the_areas(
    tmp_path: Path,
) -> None:
    """The marker's closed list keeps the keys that have a receipt file.

    The areas have none: their receipt is the held one under their own
    identity, in the form the writer gives a key outside that list, with the
    licence the held receipt records beside its marker.
    """
    receipt, layers = _receipt_and_layers(tmp_path)
    assert receipt["licence_id"] == private_use.PRIVATE_USE_MARKER
    derived = _derive()(_areas_row(), _centres_row(), receipt, layers)
    assert CENTRES in private_use.PRIVATE_USE_KEYS
    assert AREAS not in private_use.PRIVATE_USE_KEYS
    assert derived["licence_id"] == receipt["registry_licence_id"] == "not_stated"
    assert "registry_licence_id" not in derived
    assert private_use.released_licence_id(derived) == "not_stated"
    assert private_use.released_licence_id(derived) == private_use.released_licence_id(
        receipt
    )
    assert private_use.receipt_licence_disagreement(_areas_row(), derived) == ""
    assert c.receipt_disagreement(_areas_row(), derived) == ""
    writer = sidecar_for(
        _areas_row(),
        digest=receipt["sha256"],
        nbytes=receipt["bytes"],
        fetch_url=AREAS_URL,
        fetch_host=HOST,
        retrieved_utc=RETRIEVED,
        publisher=receipt["publisher"],
        source_modified="",
        row_count=receipt["row_count"],
        terms_sha256="",
    )
    assert derived == writer


def test_completeness_takes_the_pair_as_the_assembly_binds_it(tmp_path: Path) -> None:
    """The check reads the receipts and the tables that the assembly bound."""
    build = _assembled(tmp_path, _collected(tmp_path))
    record = c.check(**_bound(build))
    assert [item for item in record if item["id"] in {CENTRES, AREAS}] == [
        {"id": CENTRES, "state": "in use", "reason": ""},
        {"id": AREAS, "state": "in use", "reason": ""},
    ]
    assert [item for item in record if item["state"] == "failed"] == []


# --- result 5: "in use" when the held body is bound, never "no data" ---------

_UNBOUND = ("failed", "source_receipt_missing: missing or invalid receipt")
_PAIR = ("failed", "source_completeness: held layer pair")


def _bound(build) -> dict[str, object]:
    """What the check reads once the assembly has bound the pair: the good case."""
    return dict(
        entries=(_centres_row(), _areas_row()),
        pack=c.Pack({CENTRES: (), AREAS: ()}, frozenset()),
        inventory={CENTRES: (), AREAS: ()},
        catalogue={TABLE},
        receipts={key: dict(value) for key, value in build.receipts.items()},
        outputs={key: tuple(tables) for key, tables in build.source_tables.items()},
        absences={},
        cached_source_ids=(CENTRES,),
    )


def _states(record, key: str) -> list[tuple[str, str]]:
    return [(item["state"], item["reason"]) for item in record if item["id"] == key]


def test_the_areas_are_in_use_when_bound_and_an_absence_is_never_taken(
    tmp_path: Path,
) -> None:
    args = _bound(_assembled(tmp_path, _collected(tmp_path)))
    assert _states(c.check(**args), AREAS) == [("in use", "")]
    # The marker is no absence: an absence offered under it changes nothing.
    args["absences"] = {AREAS: c.Absence(HELD_REASON, "invented_caveat")}
    record = c.check(**args)
    assert _states(record, AREAS) == [("in use", "")]
    assert [item for item in record if item["state"] == "NO_DATA"] == []


def test_a_pair_whose_body_has_observed_periods_stays_in_use(tmp_path: Path) -> None:
    """The holder is asked with the periods the check was given for it.

    The receipt of the areas copies the receipt of the held body, its periods
    included, so a good pair passes wherever the row of the centres passes.
    """
    periods = ("2026-01", "2026-02")
    args = _bound(_assembled(tmp_path, _collected(tmp_path)))
    for receipt in args["receipts"].values():
        receipt.update(period_first=periods[0], period_last=periods[1])
    args["observed_periods"] = {CENTRES: periods}
    assert _rows_of(c.check(**args), CENTRES, AREAS) == [
        {"id": CENTRES, "state": "in use", "reason": ""},
        {"id": AREAS, "state": "in use", "reason": ""},
    ]
    # Without them neither receipt is the writer's, and both rows fail.
    del args["observed_periods"]
    assert [item["state"] for item in _rows_of(c.check(**args), CENTRES, AREAS)] == [
        "failed",
        "failed",
    ]


def test_the_draw_takes_the_health_table_with_the_source_of_each_row(
    tmp_path: Path,
) -> None:
    """After the layer step the draw leaves the health table out no longer."""
    _collected(tmp_path)
    build = _stepped(tmp_path)
    readers = draw_tables(build)
    assert build.draw_exclusions == []
    assert TABLE in readers
    # The lineage of the draw still names the address of the fetch.
    assert build.receipts[CENTRES]["fetch_url"] != CENTRES_URL


def _drop(name: str, key: str):
    return lambda args: args[name].pop(key)


def _set(field: str, value: str):
    return lambda args: args["receipts"][AREAS].update({field: value})


def _entries(**changes):
    def change(args) -> None:
        centres, areas = args["entries"]
        args["entries"] = (centres, replace(areas, **changes))

    return change


@pytest.mark.parametrize(
    ("change", "states"),
    [
        (_drop("receipts", AREAS), [_UNBOUND]),
        (_drop("receipts", CENTRES), [_UNBOUND]),
        (_set("sha256", "b" * 64), [_UNBOUND]),
        (_set("retrieved_utc", "2026-12-04T04:05:06Z"), [_UNBOUND]),
        (
            lambda args: args["receipts"].update(
                {AREAS: dict(args["receipts"][CENTRES])}
            ),
            [_UNBOUND],
        ),
        (
            lambda args: args["receipts"][CENTRES].update(source_id="gis_rail"),
            [_UNBOUND],
        ),
        (
            _drop("outputs", AREAS),
            [("failed", "source_completeness: output tables")],
        ),
        (_entries(url=AREAS_URL + "/x"), [_PAIR, _UNBOUND]),
        (
            _entries(skip_reason="schema_unconfirmed"),
            [
                _PAIR,
                ("failed", "source_absence_reason_missing"),
                ("failed", "source_completeness: output for absent source"),
            ],
        ),
    ],
    ids=[
        "no_receipt_of_the_areas",
        "no_receipt_of_the_centres",
        "the_hash_of_another_body",
        "another_retrieval",
        "the_receipt_of_the_centres_unchanged",
        "the_receipt_of_the_centres_of_another_source",
        "no_table_of_the_areas",
        "a_pair_that_does_not_fit",
        "another_skip_reason",
    ],
)
def test_the_areas_fail_when_the_held_body_is_not_bound(
    tmp_path: Path, change, states
) -> None:
    """Each case is the bound case with one change; none of them is "no data"."""
    args = _bound(_assembled(tmp_path, _collected(tmp_path)))
    assert _states(c.check(**args), AREAS) == [("in use", "")]
    change(args)
    record: list[dict[str, str]] = []
    assert _outcome(lambda: record.extend(c.check(**args))) == ("", "")
    assert _states(record, AREAS) == states
    assert [item for item in record if item["state"] == "NO_DATA"] == []


@pytest.mark.parametrize("reason", ["schema_unconfirmed", HELD_REASON])
def test_the_skip_reason_of_another_entry_means_what_it_meant_before(reason) -> None:
    """Another skipped entry is still "no data" with its caveat, or fails as before.

    Also when it carries the word of the areas: only the key of the closed
    list makes a held layer, never the word alone.
    """
    other = invented_entry(source="gis_other", skip_reason=reason)
    args = dict(
        entries=[other],
        pack=c.Pack({other.source_id: ()}, frozenset()),
        inventory={other.source_id: ()},
        catalogue={"pub_invented"},
        receipts={},
        outputs={},
        absences={other.key: c.Absence(reason, "invented_caveat")},
        cached_source_ids=(),
    )
    assert _rows_of(c.check(**args), other.key) == [
        {
            "id": other.key,
            "state": "NO_DATA",
            "reason": reason,
            "caveat": "invented_caveat",
        }
    ]
    # Without its absence it fails, and a receipt never puts it in use.
    args.update(
        absences={},
        receipts={other.key: invented_receipt(other)},
        outputs={other.key: ("pub_invented",)},
    )
    assert _states(c.check(**args), other.key) == [
        ("failed", "source_absence_reason_missing"),
        ("failed", "source_completeness: output for absent source"),
    ]


@pytest.mark.parametrize(
    "name",
    ["publisher", "licence_basis", "decision_record", "terms_url", "terms_words"],
)
def test_each_other_value_the_two_rows_share_is_asked(name) -> None:
    """One shared value of the row of the areas changed alone: the pair is refused.

    The kind, the licence, the day of the terms and the host have their cases
    in the test of the pair above; these are the other names of the closed
    list of what the two rows share.
    """
    centres, areas = _centres_row(), _areas_row()
    changed = replace(areas, **{name: getattr(areas, name) + " INVENTED"})
    assert getattr(changed, name) != getattr(centres, name)
    with pytest.raises(registry.RegistryError) as caught:
        registry.held_layer_rows(AREAS, (centres, changed))
    assert caught.value.detail == "held_layer_mismatch"


# --- the ordinary way: a body of the centres that holds no layer to bind ----


@pytest.mark.parametrize(
    "body",
    [b"no json", b"[]", b"{}", b'{"layers": [7]}'],
    ids=["no_json", "a_list", "no_layers", "layers_no_objects"],
)
def test_a_body_the_collector_did_not_write_shows_the_address_of_its_fetch(
    tmp_path: Path, body: bytes
) -> None:
    """The ordinary way: such a body holds no layer of the areas to bind.

    The row of the centres is the receipt's, as it was before the areas had a
    source of their own; the form of the body refuses nothing here.
    """
    fetched = CENTRES_URL + "/1/query?where=1%3D1&f=json"
    held = write_cached(
        tmp_path,
        replace(_centres_row(), url=fetched),
        body,
        retrieved_utc=RETRIEVED,
        select=False,
    )
    reference = _reference(tmp_path, held.stem)
    shown: list = []
    assert _outcome(
        lambda: shown.extend(producer._source(tmp_path, CENTRES, reference, {}))
    ) == ("", "")
    source, receipt = shown
    assert source["url"] == receipt["fetch_url"] == fetched != CENTRES_URL
