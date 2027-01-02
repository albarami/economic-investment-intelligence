"""A pressed place waits less (S3-T44).

The months of the summary are read once, when the release is mounted, and a
read whose rows are the verified rows themselves needs no digest. No check is
left out: the manifest is read at every call, and every read of a press is
still compared. Every row here is invented.
"""

from collections import Counter
from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from hypothesis import assume, given, settings
from hypothesis import strategies as st
from product.tests.point_context_http_support import (
    altered,
    answered,
    area,
    ask,
    released,
    tables_with,
)
from product.tests.point_here_http_support import SPOT, world
from product.tests.public_http_support import Client
from product.tests.test_place_reads_parity import RecordingDriver

from eii_core.manifest import ColumnSpec, by_name
from eii_product.api import point_bind
from eii_product.api import release as release_module
from eii_product.api.point_bind import StoreRead, refuse_other_rows
from eii_product.api.release import MountedRelease
from eii_product.store.postgres import PostgresStore
from eii_product.store.protocol import QueryResult
from eii_product.store.registry import PACKAGED
from eii_product.store.release_check import digest_rows
from eii_product.tools.public_context_tools import venue

MANIFEST, MONTHS_READ = "public_release_manifest", "layer_night_lights_months"
# The months of the invented night lights, as their release file holds them.
FILE_MONTHS = ["2026-02", "2026-03"]
INDEXED = {"point_here_parcels", "point_here_zoning"}


@pytest.fixture(scope="module")
def wide(tmp_path_factory):
    """The widened invented release, mounted, and the folder of its files."""
    folder = tmp_path_factory.mktemp("press-wait")
    with world(folder) as held:
        yield (*held, folder)


def counted(patch, store):
    """Every read of the store from now on, counted by the name of its query."""
    fetch, counts = store.fetch, Counter()

    def recorded(query, params):
        counts[query.name] += 1
        return fetch(query, params)

    patch.setattr(store, "fetch", recorded)
    return counts


def lineage(client, fact_id):
    return client.get("/api/facts/" + fact_id + "/lineage")


# --- T1: the months are read once, the manifest each time -----------------------


def test_t1_ten_summaries_read_the_manifest_ten_times_and_the_months_never(
    wide, monkeypatch
):
    app, store = wide[0], wide[1]
    mount = app.state.release_mount
    stored = [row[0] for row in store.fetch(PACKAGED.lookup(MONTHS_READ), {}).rows]
    assert stored == FILE_MONTHS
    counts = counted(monkeypatch, store)
    answers = [mount.summary() for _ in range(10)]
    assert answers[0]["month_keys"] == stored
    assert all(answer == answers[0] for answer in answers)
    served = [Client(app).get("/api/release") for _ in range(2)]
    assert [response.status_code for response in served] == [200, 200]
    assert served[0].content == served[1].content
    assert served[0].json() == answers[0]
    assert counts == {MANIFEST: 12}


def test_t1_a_press_and_all_its_sources_read_the_months_never(wide, monkeypatch):
    app, store = wide[0], wide[1]
    visitor = Client(app)
    good = area(visitor, SPOT)
    counts = counted(monkeypatch, store)
    body = answered(ask(visitor, good))
    assert body["status"] == "OK" and len(body["facts"]) >= 20
    pressed = counts[MANIFEST]
    assert pressed >= 1
    for fact in body["facts"]:
        chain = answered(lineage(visitor, fact["fact_id"]))
        assert chain["fact_id"] == fact["fact_id"] and chain["sources"]
    # Each opened source still reads the manifest, once; none reads the months.
    assert counts[MANIFEST] == pressed + len(body["facts"])
    assert counts[MONTHS_READ] == 0


@pytest.mark.parametrize("way", ["kept of a press", "emitted by a card"])
def test_t1_an_opened_source_reads_the_manifest_once_and_the_months_never(
    wide, monkeypatch, way
):
    app, store = wide[0], wide[1]
    mount = app.state.release_mount
    visitor = Client(app)
    if way == "kept of a press":
        body = answered(ask(visitor, area(visitor, SPOT)))
        fact_id = body["payload"]["here"]["plot"]["fact_ids"][0]
        assert fact_id not in mount.emitted
        assert any(fact_id in chains for chains in mount.kept.values())
    else:
        card = venue(store, {"place_keys": ["INVENTED-venue-a"], "weekday": "monday"})
        mount.prepare_card(card)()
        fact_id = card.facts[0].fact_id
        assert fact_id in mount.emitted
        assert not any(fact_id in chains for chains in mount.kept.values())
    counts = counted(monkeypatch, store)
    first = answered(lineage(visitor, fact_id))
    assert first["fact_id"] == fact_id and first["sources"]
    assert answered(lineage(visitor, fact_id)) == first
    assert counts[MANIFEST] == 2
    assert counts[MONTHS_READ] == 0


# --- T2: the months kept are the months of the checked file ---------------------

OTHER_MONTHS = {
    "one month more": lambda rows: [*rows, {"period": "2026-04"}],
    "one month less": lambda rows: rows[:-1],
    "one month changed": lambda rows: [*rows[:-1], {"period": "2026-04"}],
    "one month twice": lambda rows: [*rows, rows[0]],
}


@pytest.mark.parametrize("name", OTHER_MONTHS)
def test_t2_months_that_differ_from_the_file_refuse_the_mount(wide, monkeypatch, name):
    _app, store, _ledger, _rows, folder = wide
    assert MountedRelease(store, folder).summary()["month_keys"] == FILE_MONTHS
    altered(monkeypatch, store, MONTHS_READ, OTHER_MONTHS[name])
    changed = [row[0] for row in store.fetch(PACKAGED.lookup(MONTHS_READ), {}).rows]
    assert changed != FILE_MONTHS and len(changed) in {1, 2, 3}
    with pytest.raises(ValueError, match=r"^mount_unverified$"):
        MountedRelease(store, folder)


def test_t2_the_months_in_another_order_are_kept_as_the_store_gave_them(
    wide, monkeypatch
):
    """The comparison is of the months, not of an order of the store."""
    _app, store, _ledger, _rows, folder = wide
    altered(monkeypatch, store, MONTHS_READ, lambda rows: rows[::-1])
    assert MountedRelease(store, folder).summary()["month_keys"] == FILE_MONTHS[::-1]


def test_t2_a_release_without_the_table_keeps_no_month_and_reads_none(
    tmp_path, monkeypatch
):
    folder = tmp_path / "dark"
    with released(folder, tables_with({"pub_night_lights": None})) as held:
        store = held[1]
        counts = counted(monkeypatch, store)
        mount = MountedRelease(store, folder)
        assert mount.summary()["month_keys"] == []
        assert held[0].state.release_mount.summary()["month_keys"] == []
        assert counts == {MANIFEST: 3}


# --- T3: a changed manifest still refuses ----------------------------------------


def test_t3_a_changed_manifest_refuses_the_next_call_and_the_next_batch(
    wide, monkeypatch
):
    app, store = wide[0], wide[1]
    mount = app.state.release_mount
    visitor = Client(app)
    good = area(visitor, SPOT)
    body = answered(ask(visitor, good))
    kept_fact = body["payload"]["here"]["plot"]["fact_ids"][0]
    card = venue(store, {"place_keys": ["INVENTED-venue-a"], "weekday": "monday"})
    mount.prepare_card(card)()
    assert mount.summary()["tables"]
    emitted = dict(mount.emitted)
    kept = {seat: dict(chains) for seat, chains in mount.kept.items()}
    monkeypatch.setattr(mount, "emitted", {})
    altered(monkeypatch, store, MANIFEST, lambda rows: rows[:-1])
    for _ in range(2):
        with pytest.raises(ValueError, match=r"^mount_unverified$"):
            mount.summary()
        with pytest.raises(ValueError, match=r"^mount_unverified$"):
            mount.prepare_card(card)
    assert mount.emitted == {}
    monkeypatch.setattr(mount, "emitted", emitted)
    for path in ("/api/release", "/api/facts/" + kept_fact + "/lineage"):
        response = visitor.get(path)
        assert response.status_code == 500
        assert response.json()["error"]["message_key"] == "mount_unverified"
    emitted_fact = lineage(visitor, card.facts[0].fact_id)
    assert emitted_fact.status_code == 500
    assert emitted_fact.json()["error"]["message_key"] == "mount_unverified"
    again = ask(visitor, good)
    assert again.status_code == 500
    assert again.json()["error"]["message_key"] == "chain_refused"
    assert {seat: dict(chains) for seat, chains in mount.kept.items()} == kept


# --- The reads of one press, as each engine gives them ---------------------------


def one_press(app, patch):
    """Every read of one press on unchanged rows, with what it was compared
    with: the reads of the tool, and those of each chain that it checks."""
    calls = []
    real = release_module.refuse_other_rows

    def keep(reads, rows, columns, plots=None):
        calls.extend((read, rows, columns, plots) for read in reads)
        return real(reads, rows, columns, plots)

    patch.setattr(release_module, "refuse_other_rows", keep)
    visitor = Client(app)
    body = answered(ask(visitor, area(visitor, SPOT)))
    assert body["status"] == "OK"
    compared = [call for call in calls if call[0].name != point_bind._LAND_CELLS]
    assert INDEXED <= {call[0].name for call in compared}
    return compared


@pytest.fixture(scope="module")
def pressed(wide):
    with pytest.MonkeyPatch.context() as patch:
        return one_press(wide[0], patch)


def recording(patch):
    """A recording function in place of digest_rows: the rows of each digest."""
    made = []

    def digest(rows, columns, key):
        made.append(len(rows))
        return digest_rows(rows, columns, key)

    patch.setattr(point_bind, "digest_rows", digest)
    return made


@pytest.fixture(scope="module")
def postgres(wide):
    """The PostgreSQL store over the recording stand-in for its connection."""
    names = {query.name for query in PACKAGED.queries}
    store = wide[1]
    return PostgresStore(RecordingDriver(store, names), store.release_id, PACKAGED)


def as_postgres(postgres, read):
    """The same read in the form that the PostgreSQL store hands over."""
    result = postgres.fetch(PACKAGED.lookup(read.name), read.params)
    return StoreRead(read.name, read.params, result)


# The reads of this press that stay on the two digests, because the held rows
# and both stores give one column in two types: the column, the type held and
# the type that a store hands over. A whole decimal comes from a store as a
# whole number, and an outline as its text.
ON_THE_DIGESTS = {
    "layer_zone_geometry": ("geometry", bytes, str),
    "layer_health_centres": ("geometry", bytes, str),
    "layer_rail_plan": ("geometry", bytes, str),
    "layer_district_geometry": ("geometry", bytes, str),
    "point_here_municipalities": ("geometry", bytes, str),
    "sector_facts_utility": ("value", Decimal, int),
    "sector_facts_utility_national": ("value", Decimal, int),
    "point_here_land_prices": ("guide_price", Decimal, int),
    "point_here_census_district": ("value", Decimal, int),
    "point_here_population": ("value", Decimal, int),
}


def first_other_type(read, rows):
    """The first column of a read whose value and held value differ in type."""
    table, expected = point_bind._verified(read, rows)
    entry = by_name(table)
    key = ("table_name",) if entry is None else entry.key
    names = read.result.columns

    def order(row):
        return tuple(str(row.get(name)) for name in key if name in names)

    found = [dict(zip(names, row, strict=True)) for row in read.result.rows]
    for left, right in zip(
        sorted(found, key=order), sorted(expected, key=order), strict=True
    ):
        for name in names:
            if type(left[name]) is not type(right.get(name)):
                return name, type(right.get(name)), type(left[name])
    return None


@pytest.mark.parametrize("engine", ["embedded", "postgres"])
def test_t4_a_press_on_unchanged_rows_digests_only_the_reads_named_here(
    pressed, postgres, monkeypatch, engine
):
    """T4 and result 5: with the rows of either engine a read that the first
    step calls equal makes no digest; the reads named above make the two
    digests of today, each for the named column and its two types."""
    made = recording(monkeypatch)
    digests, reasons = {}, {}
    for read, rows, columns, plots in pressed:
        if engine == "postgres":
            read = as_postgres(postgres, read)
        del made[:]
        refuse_other_rows([read], rows, columns, plots)
        digests.setdefault(read.name, set()).add(len(made))
        if read.name not in INDEXED and made:
            reasons[read.name] = first_other_type(read, rows)
            assert made == [len(read.result.rows)] * 2
    assert {name: reasons[name] for name in sorted(reasons)} == {
        name: ON_THE_DIGESTS[name] for name in sorted(ON_THE_DIGESTS)
    }
    held_whole = set(digests) - INDEXED - set(ON_THE_DIGESTS)
    assert len(held_whole) >= 8 and MANIFEST in held_whole
    assert {name: digests[name] for name in held_whole} == {
        name: {0} for name in held_whole
    }
    assert all(0 not in digests[name] for name in ON_THE_DIGESTS)


def test_t4_a_whole_press_makes_the_digests_of_those_reads_alone(wide, monkeypatch):
    """The same count on the press itself, over its route."""
    made = recording(monkeypatch)
    reads = one_press(wide[0], monkeypatch)
    expected = sum(
        len(read.result.rows) if read.name in INDEXED else 2
        for read, _rows, _columns, _plots in reads
        if read.name in INDEXED or read.name in ON_THE_DIGESTS
    )
    assert {read.name for read, *_ in reads} > set(ON_THE_DIGESTS) | INDEXED
    assert len(made) == expected


def test_t9_the_first_step_is_not_asked_for_the_two_large_tables(pressed, monkeypatch):
    asked, now = [], []
    real = getattr(point_bind, "_equal_rows", None)

    def first_step(*rows):
        asked.append(now[-1])
        return real(*rows)

    monkeypatch.setattr(point_bind, "_equal_rows", first_step, raising=False)
    for read, rows, columns, plots in pressed:
        now.append(read.name)
        refuse_other_rows([read], rows, columns, plots)
    assert INDEXED <= set(now)
    assert set(asked) == set(now) - INDEXED
    assert len(asked) == len([name for name in now if name not in INDEXED])


# --- T5: every changed read is refused -------------------------------------------


def other_sign(text):
    """The same text with its last sign changed; an outline stays an outline."""
    return text[:-1] + ("0" if text[-1] != "0" else "1")


def _first(rows, wanted):
    """The place of the first value that the test wants, or none."""
    for index, row in enumerate(rows):
        for name, value in row.items():
            if wanted(name, value):
                return index, name
    return None


def _with(rows, place, change):
    if place is None:
        return None
    index, name = place
    return [
        {**row, name: change(row[name])} if at == index else row
        for at, row in enumerate(rows)
    ]


CHANGES = {
    "one row left out": lambda rows, outlines: rows[1:] if rows else None,
    "one row added": lambda rows, outlines: _with(
        [*rows, *rows[:1]],
        (len(rows), next(iter(rows[0]))) if rows else None,
        lambda value: str(value) + "-INVENTED-added",
    ),
    "one row doubled": lambda rows, outlines: [*rows, rows[0]] if rows else None,
    "one text changed by one sign": lambda rows, outlines: _with(
        rows,
        _first(
            rows,
            lambda name, value: (
                type(value) is str and value != "" and name not in outlines
            ),
        ),
        other_sign,
    ),
    "one outline changed by one sign": lambda rows, outlines: _with(
        rows,
        _first(rows, lambda name, value: type(value) is str and name in outlines),
        other_sign,
    ),
    "a null in the place of a value": lambda rows, outlines: _with(
        rows, _first(rows, lambda name, value: value is not None), lambda value: None
    ),
}


def changed_reads(pressed):
    """Each read of the press that is compared, with each of its changes and
    with what the unchanged read was compared with."""
    cases = []
    for read, rows, columns, plots in pressed:
        names = read.result.columns
        table = (
            point_bind._INDEXED.get(read.name) or point_bind._verified(read, rows)[0]
        )
        outlines = {
            column.name
            for column in columns.get(table, ())
            if column.logical_type == "geometry"
        }
        found = [dict(zip(names, row, strict=True)) for row in read.result.rows]
        for change, make in CHANGES.items():
            other = make(found, outlines)
            if other is None:
                continue
            result = QueryResult(
                names, tuple(tuple(row[name] for name in names) for row in other)
            )
            changed = StoreRead(read.name, read.params, result)
            cases.append((read.name, change, changed, rows, columns, plots))
    return cases


def test_t5_every_changed_read_is_refused_by_the_comparison(pressed):
    """For every read that is compared, each change gives chain_refused."""
    told = {}
    for name, change, other, rows, columns, plots in changed_reads(pressed):
        try:
            refuse_other_rows([other], rows, columns, plots)
            told.setdefault((name, change), set()).add("answered")
        except ValueError as error:
            told.setdefault((name, change), set()).add(str(error))
    assert {
        key: value for key, value in told.items() if value != {"chain_refused"}
    } == {}
    names = {name for name, _change in told}
    assert names == {read.name for read, *_ in pressed}
    for change in CHANGES:
        with_it = {name for name, made in told if made == change}
        if change == "one outline changed by one sign":
            assert with_it == {
                "layer_zone_geometry",
                "layer_health_centres",
                "layer_rail_plan",
                "layer_district_geometry",
                "point_here_municipalities",
                "point_here_land_prices",
                *INDEXED,
            }
        else:
            assert with_it == names


def test_t5_a_changed_read_of_a_press_leaves_no_line_in_the_ledger(wide, pressed):
    """The same changes on the route of the press: no answer, no ledger line.

    The comparison refuses with chain_refused; a tool that cannot read the
    changed rows at all refuses before it, with its own closed reason.
    """
    app, store, ledger = wide[0], wide[1], wide[2]
    visitor = Client(app)
    good = area(visitor, SPOT)
    assert answered(ask(visitor, good))["status"] == "OK"
    cases = {}
    for name, change, other, *_held in changed_reads(pressed):
        cases.setdefault((name, change), other)
    assert len(cases) >= 100
    compared = ("layer_district_geometry", "one row added")
    assert compared in cases
    others = {}
    for (name, change), other in cases.items():
        before = ledger.row_count()
        with pytest.MonkeyPatch.context() as patch:
            fetch = store.fetch

            def read(query, params, name=name, other=other, fetch=fetch):
                if query.name == name and dict(params) == dict(other.params):
                    return other.result
                return fetch(query, params)

            patch.setattr(store, "fetch", read)
            response = ask(visitor, good)
        assert response.status_code == 500, (name, change)
        assert ledger.row_count() == before, (name, change)
        reason = response.json()["error"]["message_key"]
        if (name, change) == compared:
            assert reason == "chain_refused"
        if reason != "chain_refused":
            others[name, change] = reason
    assert others == OWN_REFUSALS, sorted(others.items())


# The changed rows that the tool itself cannot read: it refuses them with its
# own closed reason, before any comparison is made. Every other change of every
# read is refused by the comparison, with chain_refused.
OWN_REFUSALS = {
    # _Spot.land_price cannot name the price district before prepare_point.
    ("layer_district_geometry", "a null in the place of a value"): "input_key_missing",
    ("layer_district_geometry", "one row left out"): "input_key_missing",
    ("layer_district_geometry", "one text changed by one sign"): "input_key_missing",
    (
        "layer_district_geometry",
        "one outline changed by one sign",
    ): "source_geometry_invalid",
    ("layer_district_geometry", "one row doubled"): "duplicate_feature_key",
    ("layer_health_centres", "a null in the place of a value"): "input_type_invalid",
    ("layer_health_centres", "one row doubled"): "duplicate_feature_key",
    ("layer_rail_plan", "a null in the place of a value"): "input_type_invalid",
    ("layer_rail_plan", "one row doubled"): "duplicate_feature_key",
    ("layer_zone_geometry", "a null in the place of a value"): "input_type_invalid",
    (
        "layer_zone_geometry",
        "one outline changed by one sign",
    ): "source_geometry_invalid",
    ("layer_zone_geometry", "one row doubled"): "duplicate_feature_key",
    # _Spot.land_price calls _outline before prepare_point compares the reads.
    (
        "point_here_land_prices",
        "one outline changed by one sign",
    ): "source_geometry_invalid",
    (
        "point_here_municipalities",
        "one outline changed by one sign",
    ): "source_geometry_invalid",
    ("point_here_municipalities", "one row doubled"): "duplicate_feature_key",
    (
        "point_here_parcels",
        "one outline changed by one sign",
    ): "source_geometry_invalid",
    ("point_here_places", "one row doubled"): "duplicate_feature_key",
    ("point_here_places_fsq", "one row doubled"): "duplicate_feature_key",
    ("point_here_zoning", "one outline changed by one sign"): "source_geometry_invalid",
    ("public_lineage_for_table", "a null in the place of a value"): "lineage_ambiguous",
    ("public_lineage_for_table", "one row added"): "lineage_ambiguous",
    ("public_lineage_for_table", "one row left out"): "source_missing",
    ("public_lineage_for_table", "one text changed by one sign"): "lineage_ambiguous",
    ("sector_facts_lineage", "a null in the place of a value"): "lineage_missing",
    ("sector_facts_lineage", "one row left out"): "lineage_missing",
    ("sector_facts_lineage", "one text changed by one sign"): "lineage_missing",
    ("sector_facts_sources", "a null in the place of a value"): "source_missing",
    ("sector_facts_sources", "one row doubled"): "source_missing",
    ("sector_facts_sources", "one row left out"): "source_missing",
    ("sector_facts_sources", "one text changed by one sign"): "source_missing",
    ("sector_facts_utility", "a null in the place of a value"): "input_type_invalid",
    ("sector_facts_utility", "one row added"): "operation_failed",
    ("sector_facts_utility", "one row doubled"): "operation_failed",
    ("sector_facts_utility", "one row left out"): "operation_failed",
    ("sector_facts_utility", "one text changed by one sign"): "operation_failed",
    (
        "sector_facts_utility_national",
        "a null in the place of a value",
    ): "operation_failed",
    ("sector_facts_utility_national", "one row added"): "input_key_missing",
    ("sector_facts_utility_national", "one row left out"): "input_key_missing",
    (
        "sector_facts_utility_national",
        "one text changed by one sign",
    ): "input_key_missing",
}


# --- T6 to T8: the first step on invented rows -----------------------------------

SPECS = (
    ColumnSpec("table_name", "string", False),
    ColumnSpec("count", "int", True),
    ColumnSpec("share", "decimal", True),
    ColumnSpec("flag", "bool", True),
    ColumnSpec("name", "string", True),
    ColumnSpec("seen", "date", True),
    ColumnSpec("at", "timestamp", True),
    ColumnSpec("outline", "geometry", True),
)
NAMES = tuple(spec.name for spec in SPECS)


def invented(index, **values):
    """One invented row as a release file holds it."""
    return {
        "table_name": f"INVENTED-{index}",
        "count": index + 2,
        "share": Decimal("0.25") + index,
        "flag": None,
        "name": f"INVENTED name {index}",
        "seen": date(2026, 1, 1 + index),
        "at": None,
        "outline": bytes([1, index, 175]),
        **values,
    }


def as_stored(row):
    """The same row as a store hands it over: an outline as its text."""
    return {**row, "outline": row["outline"].hex().upper()}


def compared(found, held):
    """The arguments of one comparison of invented rows, under the name of a
    read that takes the whole of its table."""
    result = QueryResult(
        NAMES, tuple(tuple(row.get(name) for name in NAMES) for row in found)
    )
    read = StoreRead(MANIFEST, {}, result)
    return [read], {"release_manifest": held}, {"release_manifest": SPECS}


def both_digests(found, held):
    """What the two digests alone say, as before this change."""
    key = ("table_name",)
    try:
        return digest_rows(found, SPECS, key) == digest_rows(held, SPECS, key)
    except Exception:
        return False


def answer_of(found, held):
    try:
        refuse_other_rows(*compared(found, held))
    except ValueError as error:
        assert str(error) == "chain_refused"
        return False
    return True


TEXT_OUTLINE = {"outline": "0100AF"}
OTHER_TYPES = {
    "a truth value for a whole number": ("count", True, 1, False),
    "a whole number for a truth value": ("flag", 1, True, False),
    "a whole number for a decimal": ("share", 1, Decimal(1), True),
    "a decimal for a whole number": ("count", Decimal(1), 1, True),
    "a decimal for a truth value": ("flag", Decimal(1), True, False),
    "a truth value for a decimal": ("share", True, Decimal(1), False),
    "a fraction for a whole number": ("count", 1.0, 1, True),
}


@pytest.mark.parametrize("name", OTHER_TYPES)
def test_t6_a_value_of_another_type_does_not_pass_the_first_step(monkeypatch, name):
    """Python calls the two values equal; the two digests decide, as before."""
    column, read, kept, passes = OTHER_TYPES[name]
    assert read == kept and type(read) is not type(kept)
    held = [invented(0, **TEXT_OUTLINE), invented(1, **TEXT_OUTLINE, **{column: kept})]
    found = [dict(held[0]), {**held[1], column: read}]
    made = recording(monkeypatch)
    assert answer_of(found, held) is passes
    assert both_digests(found, held) is passes
    # The digests were asked: both, or the first alone where it refuses a value.
    assert made in ([2, 2], [2])


def test_t6_the_same_values_of_the_same_types_need_no_digest(monkeypatch):
    held = [invented(index, **TEXT_OUTLINE) for index in range(3)]
    made = recording(monkeypatch)
    assert answer_of([dict(row) for row in held], held) is True
    assert both_digests(held, held) is True
    assert made == []


def test_t7_rows_in_another_order_pass_and_the_same_rows_twice_do_not(monkeypatch):
    held = [invented(index, **TEXT_OUTLINE) for index in range(4)]
    found = [dict(row) for row in held]
    made = recording(monkeypatch)
    assert answer_of(found[::-1], held) is True
    assert answer_of([found[2], found[0], found[3], found[1]], held) is True
    assert made == []
    assert answer_of([*found, *found], held) is False
    assert answer_of([*found, found[0]], held) is False
    assert answer_of([found[0], *found[:3]], held) is False
    assert answer_of([*found, *found], [*held, *held]) is True


def test_t7_rows_in_another_order_pass_also_where_the_digests_decide(monkeypatch):
    """A whole decimal comes from a store as a whole number: no yes of the
    first step, and the digests still take the rows in any order."""
    held = [invented(index, share=Decimal(index)) for index in range(4)]
    found = [as_stored({**row, "share": int(row["share"])}) for row in held]
    made = recording(monkeypatch)
    assert answer_of(found[::-1], held) is True
    assert made == [4, 4]
    assert answer_of([*found[::-1], found[0]], held) is False


HELD_VALUES = {
    "count": st.none() | st.integers(-5, 5),
    "share": st.none()
    | st.integers(-3, 3).map(Decimal)
    | st.decimals(min_value=-3, max_value=3, places=2),
    "flag": st.none() | st.booleans(),
    "name": st.none() | st.text(max_size=3) | st.sampled_from(["é", "e\u0301"]),
    "seen": st.none() | st.dates(date(2026, 1, 1), date(2026, 1, 5)),
    "at": st.none()
    | st.integers(0, 3).map(lambda hours: datetime(2026, 1, 1, hours, tzinfo=UTC)),
    "outline": st.none()
    | st.binary(max_size=2).map(lambda rest: b"\x01" + rest)
    | st.binary(max_size=2).map(lambda rest: (b"\x01" + rest).hex().upper()),
}
ANY_VALUE = st.one_of(
    st.none(),
    st.booleans(),
    st.integers(-5, 5),
    st.integers(-3, 3).map(Decimal),
    st.integers(-3, 3).map(float),
    st.decimals(min_value=-3, max_value=3, places=2),
    st.text(max_size=3),
    st.sampled_from(["é", "e\u0301", "0100", "01", b"\x01\x00", b"INVENTED"]),
    st.dates(date(2026, 1, 1), date(2026, 1, 5)),
    st.integers(0, 3).map(
        lambda hours: datetime(
            2026, 1, 1, hours + 1, tzinfo=timezone(timedelta(hours=1))
        )
    ),
)


@st.composite
def held_and_read(draw):
    """Rows as a release holds them, the same rows as a store may hand them
    over, and one change: of a value, of the rows or of their order."""
    count = draw(st.integers(0, 4))
    held = [
        invented(index, **{name: draw(values) for name, values in HELD_VALUES.items()})
        for index in range(count)
    ]
    form = draw(st.sampled_from(["as held", "as stored"]))
    found = [dict(row) for row in held]
    if form == "as stored":
        found = [
            {
                **row,
                "share": int(row["share"])
                if row["share"] is not None and row["share"] == int(row["share"])
                else row["share"],
                "outline": row["outline"].hex().upper()
                if type(row["outline"]) is bytes
                else row["outline"],
            }
            for row in found
        ]
    change = draw(
        st.sampled_from(
            ["none", "value", "left out", "added", "doubled", "order", "key"]
        )
    )
    if found and change == "value":
        place = draw(st.integers(0, len(found) - 1))
        found[place] = {
            **found[place],
            draw(st.sampled_from(NAMES[1:])): draw(ANY_VALUE),
        }
    elif found and change == "left out":
        del found[draw(st.integers(0, len(found) - 1))]
    elif change == "added":
        found.append(invented(9, **TEXT_OUTLINE))
    elif found and change == "doubled":
        found.append(found[draw(st.integers(0, len(found) - 1))])
    elif change == "order":
        found = draw(st.permutations(found))
    elif found and change == "key":
        place = draw(st.integers(0, len(found) - 1))
        found[place] = {**found[place], "table_name": draw(ANY_VALUE)}
    return found, held


@settings(deadline=None, max_examples=400)
@given(rows=held_and_read())
def test_t8_the_comparison_says_what_the_two_digests_alone_say(rows):
    found, held = rows
    # A mounted release holds only rows that it could digest when it mounted.
    assume(both_digests(held, held))
    assert answer_of(found, held) is both_digests(found, held)


def test_t8_the_generated_rows_reach_both_answers_and_both_steps(monkeypatch):
    """The cases above are not all of one kind: a yes without a digest, a yes
    of the digests, and a no."""
    made = recording(monkeypatch)
    held = [invented(index, **TEXT_OUTLINE) for index in range(2)]
    assert answer_of([dict(row) for row in held], held) is True and made == []
    held = [invented(0, share=Decimal(2)), invented(1)]
    stored = [as_stored({**held[0], "share": 2}), as_stored(held[1])]
    assert answer_of(stored, held) is True and made == [2, 2]
    assert answer_of(stored[:1], held) is False and made == [2, 2, 1, 2]


def test_t6_two_times_that_python_calls_equal_are_left_to_the_digests(monkeypatch):
    """One instant written with two offsets is equal and of one type, and is
    two texts in a digest: the first step never answers for a time."""
    kept = datetime(2026, 1, 1, 0, tzinfo=UTC)
    read = datetime(2026, 1, 1, 1, tzinfo=timezone(timedelta(hours=1)))
    assert read == kept and type(read) is type(kept)
    held = [invented(0, **TEXT_OUTLINE, at=kept)]
    made = recording(monkeypatch)
    assert answer_of([{**held[0], "at": read}], held) is False
    assert made == [1, 1]
    assert answer_of([dict(held[0])], held) is True
    assert made == [1, 1, 1, 1]


def test_t6_a_first_step_that_fails_leaves_the_decision_to_the_digests(monkeypatch):
    """A failure of the first step is no refusal: the two digests decide, as
    before this change."""
    held = [invented(index, **TEXT_OUTLINE) for index in range(3)]
    found = [dict(row) for row in held]

    def failing(_scalar):
        raise RuntimeError("INVENTED failure of the first step")

    monkeypatch.setattr(point_bind, "_sort_token", failing, raising=False)
    made = recording(monkeypatch)
    assert answer_of(found[::-1], held) is True
    assert made == [3, 3]
    assert answer_of(found[1:], held) is False
    assert made == [3, 3, 2, 3]
