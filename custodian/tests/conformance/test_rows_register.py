"""Invented row feeds compared with the unchanged whole-table register rules."""

import gc
import importlib
import importlib.util
import os
import random
import traceback
import tracemalloc
from collections import Counter

import pytest
from held_folder import held

from eii_custodian.conformance import key_log
from eii_custodian.conformance.constants import CONTRACT_TABLES
from eii_custodian.conformance.key_log import MESSAGE, KeyLogFailure
from eii_custodian.conformance.models import (
    FeedDependencies,
    NationalityList,
    RegisterMonth,
)
from eii_custodian.conformance.report import Entry
from eii_custodian.conformance.rules_register import MAP_HEADER, check_register
from eii_custodian.conformance.tally import Tally

TABLES = CONTRACT_TABLES["business_register.v1"]
MODULE = "eii_custodian.conformance.rows_register"
CATALOGUE = {"cell": ("8", "true"), "bad": ("7", "true")}
NATIONALITY = NationalityList(values=("other",))
DEPENDENCIES = FeedDependencies()


def _class():
    assert importlib.util.find_spec(MODULE) is not None, "RegisterRows is required"
    return importlib.import_module(MODULE).RegisterRows


def _old(
    tables,
    dependencies=DEPENDENCIES,
    nationality=NATIONALITY,
    catalogue=CATALOGUE,
    *,
    tally=None,
):
    tally = Tally() if tally is None else tally
    check_register(tally, tables, dependencies, nationality, catalogue)
    return tally.entries(), tally.quarantine


def _new(
    tables,
    dependencies=DEPENDENCIES,
    nationality=NATIONALITY,
    catalogue=CATALOGUE,
    *,
    folder=None,
    run_bytes=20_000_000,
    drafts=False,
    forget=None,
    tally=None,
):
    tally = Tally() if tally is None else tally
    with _class()(
        dependencies,
        nationality,
        catalogue,
        work_folder=held(folder),
        run_bytes=run_bytes,
    ) as rows:
        for table in TABLES:
            draft = tally.draft() if drafts else tally
            for index, row in enumerate(tables.get(table, ())):
                rows.row(draft, table, index, row)
            if table == forget:
                rows.forget(table)
            elif drafts:
                tally.take(draft)
        rows.end(tally)
    return tally.entries(), tally.quarantine


def _entity(entity="entity", date="jan", group=""):
    return {"legal_entity_id": entity, "as_of_date": date, "group_id": group}


def _est(shop="shop", date="jan", entity="entity", registration="", **extra):
    return {
        "establishment_id": shop,
        "as_of_date": date,
        "legal_entity_id": entity,
        "registration_number": registration,
        "address_status": "resolved",
        "registered_cell": "cell",
        **extra,
    }


def _act(shop="shop", date="jan", primary="true", **extra):
    return {
        "establishment_id": shop,
        "as_of_date": date,
        "is_primary": primary,
        "activity_basis": "register",
        "activity_code": "code",
        **extra,
    }


def _report(*reasons):
    return [
        Entry(rule_id=rule, reason=reason, count=count, verdict="refuse")
        for rule, reason, count in reasons
    ]


@pytest.mark.parametrize("case", range(10))
def test_t5_hand_reports(tmp_path, case):
    tables = {
        "legal_entity": (_entity(),),
        "establishment": (_est(),),
        "establishment_activity": (_act(),),
    }
    dependencies = FeedDependencies()
    expected = []
    marks = set()
    if case == 0:
        tables["establishment"] = (
            _est("one", registration="reg"),
            _est("two", registration="reg"),
            _est("one", registration="reg"),
            _est("one", "feb", registration="reg"),
        )
        tables["legal_entity"] += (_entity(date="feb"),)
        tables["establishment_activity"] = (
            _act("one"),
            _act("two"),
            _act("one", "feb"),
        )
        expected = _report(("DAT-12", "REGISTRATION_REPEATED", 3))
        marks = {("establishment", i) for i in range(3)}
    elif case == 1:
        tables["legal_entity"] = (_entity(date="feb"),)
        expected = _report(("DAT-20", "LEGAL_ENTITY_ABSENT", 1))
        marks = {("establishment", 0)}
    elif case == 2:
        tables["legal_entity"] = (
            _entity(group="old"),
            _entity(group="new"),
            _entity(date="feb", group="last"),
            _entity(date="mar"),
            _entity("second", group="old"),
        )
        tables["establishment"] += (_est("second", entity="second"),)
        tables["establishment_activity"] += (_act("second"),)
        dependencies = FeedDependencies(
            register_months=(
                RegisterMonth(
                    "jan",
                    frozenset(),
                    linked_groups=frozenset(
                        {frozenset({"shop"}), frozenset({"second"})}
                    ),
                ),
            )
        )
    elif case == 3:
        tables["legal_entity"] = (_entity(group="group"),)
        dependencies = FeedDependencies(
            register_months=(
                RegisterMonth(
                    "jan",
                    frozenset(),
                    linked_groups=frozenset({frozenset({"shop", "extra"})}),
                ),
            )
        )
        expected = _report(("DAT-20", "UNLINKED_GROUP", 1))
    elif case == 4:
        tables["establishment_activity"] = ()
        expected = _report(("DAT-23", "PRIMARY_ACTIVITY", 1))
    elif case == 5:
        tables["establishment_activity"] *= 2
        expected = _report(("DAT-23", "PRIMARY_ACTIVITY", 1))
    elif case == 6:
        tables["establishment_activity"] = (_act(date="feb"),)
        expected = _report(
            ("DAT-23", "PRIMARY_ACTIVITY", 1),
            ("DAT-23", "ACTIVITY_WITHOUT_ESTABLISHMENT", 1),
        )
    elif case == 7:
        mapping = tmp_path / "map.csv"
        mapping.write_text("wrong,header\n")
        tables = {}
        dependencies = FeedDependencies(activity_map=mapping)
        expected = _report(("DAT-03", "MAP_HEADER", 1))
    elif case == 8:
        tables["legal_entity"] = (_entity("", "", "group"),)
        tables["establishment"] = (_est("", "", "", "reg"),)
        tables["establishment_activity"] = (_act("", ""),)
        expected = _report(("DAT-20", "MISSING_REGISTER_LINKS", 1))
    else:
        tables["legal_entity"] += (_entity(date="feb"),)
        tables["establishment"] = (
            _est("one", registration="reg"),
            _est("one", registration="reg"),
            _est("two", "feb", registration="reg"),
        )
        tables["establishment_activity"] = (_act("one"), _act("two", "feb"))
    assert _old(tables, dependencies) == (expected, marks)
    assert _new(tables, dependencies, folder=tmp_path, run_bytes=1) == (expected, marks)
    assert not list(tmp_path.glob("tmp*"))


REASONS = {
    "REGISTRATION_REPEATED",
    "LEGAL_ENTITY_ABSENT",
    "MISSING_REGISTER_LINKS",
    "UNLINKED_GROUP",
    "MAP_HEADER",
    "ACTIVITY_BOTH_NULL",
    "AMBIGUOUS_MAPPING",
    "UNREVIEWED_MAPPING",
    "LEGACY_PREFIX_MAPPED",
    "MISSING_ISIC_CLASSES",
    "UNAPPROVED_ACTIVITY_MAP",
    "PRIMARY_ACTIVITY",
    "ACTIVITY_WITHOUT_ESTABLISHMENT",
    "REGISTER_UNRESOLVED_PLACED",
    "REGISTER_RESOLVED_NO_CELL",
    "MISSING_CELL_CATALOGUE",
    "CELL_NOT_IN_CATALOGUE",
    "CATALOGUE_RESOLUTION_MISSING",
    "QUALITY_SHARE_MISMATCH",
    "INTERNATIONAL_VISITORS_ON_COMPANY",
    "NATIONALITY_LIST_ABSENT",
    "NATIONALITY_LIST_INVALID",
    "NATIONALITY_LIST_STAND_IN",
    "NATIONALITY_NOT_IN_LIST",
}


def _seeded(seed, mapping):
    rng = random.Random(seed)

    def rows(fields):
        return tuple(
            {
                key: rng.choice(values)
                for key, values in fields.items()
                if rng.randrange(7)
            }
            for _ in range(rng.randrange(3, 9))
        )

    identities = {"as_of_date": ("", "jan", "feb"), "legal_entity_id": ("", "a", "b")}
    entities = rows({**identities, "group_id": ("", "g", "h")})
    establishments = rows(
        {
            **identities,
            "establishment_id": ("", "x", "y"),
            "registration_number": ("", "reg", "other"),
            "address_status": ("", "resolved", "unresolved"),
            "registered_cell": ("", "cell", "bad", "unknown"),
            "licence_status": ("", "active", "closed"),
            "establishment_nationality": (
                "",
                "other",
                "unknown",
                "international_visitors",
            ),
        }
    )
    activities = rows(
        {
            "as_of_date": ("", "jan", "feb"),
            "establishment_id": ("", "x", "y"),
            "activity_code": ("", "1234567", "561000", "123456"),
            "activity_text": ("", "text"),
            "is_primary": ("", "true", "false"),
        }
    )
    activities = tuple({**row, "activity_basis": "register"} for row in activities)
    deps = FeedDependencies(
        activity_map=mapping,
        isic_classes=rng.choice((None, frozenset({"1234"}))),
        register_months=()
        if seed % 3
        else (
            RegisterMonth(
                "jan", frozenset(), linked_groups=frozenset({frozenset({"x"})})
            ),
        ),
    )
    nationality = (
        NationalityList(
            refusal=(
                "NATIONALITY_LIST_ABSENT",
                "NATIONALITY_LIST_INVALID",
                "NATIONALITY_LIST_STAND_IN",
            )[seed % 3]
        )
        if seed % 4 == 0
        else NATIONALITY
    )
    catalogue = None if seed % 5 == 0 else CATALOGUE
    return (
        dict(zip(TABLES, (entities, establishments, activities), strict=True)),
        deps,
        nationality,
        catalogue,
    )


def _maps(tmp_path):
    good = tmp_path / "map.csv"
    good.write_text(
        ",".join(MAP_HEADER)
        + "\n"
        + "1234567,9999,mapped,2026-01-01\n1234567,8888,mapped,2026-01-01\n"
        + "text,1234,pending,\n123456,1234,mapped,2026-01-01\n"
        + "561000,1234,mapped,2026-01-01\n"
    )
    bad = tmp_path / "bad.csv"
    bad.write_text("bad\n")
    return good, bad


def test_t2_seeded_parity(tmp_path):
    maps = _maps(tmp_path)
    seen = Counter()
    for seed in range(2000):
        args = _seeded(seed, maps[seed % 11 == 0])
        old_tally = Tally()
        expected = _old(*args, tally=old_tally)
        seen.update({entry.reason for entry in expected[0]})
        for bound in (1, 1800, None):
            new_tally = Tally()
            actual = _new(
                *args,
                folder=tmp_path if bound else None,
                run_bytes=bound or 20_000_000,
                tally=new_tally,
            )
            assert actual == expected, (seed, bound, actual, expected)
            assert {key: place[:4] for key, (place, _) in new_tally._first.items()} == {
                key: place[:4] for key, (place, _) in old_tally._first.items()
            }, (seed, bound, "step, table, row and part")
    print("reason feed coverage:", dict(sorted(seen.items())))
    assert REASONS <= seen.keys(), seen
    assert all(seen[reason] >= 20 for reason in REASONS), seen


@pytest.mark.parametrize("forget", [None, *TABLES])
def test_t3_drafts_and_forget(tmp_path, forget):
    maps = _maps(tmp_path)
    for seed in range(40):
        tables, *rest = _seeded(seed, maps[0])
        expected_tables = {**tables, forget: ()} if forget else tables
        assert _new(
            tables, *rest, folder=tmp_path, run_bytes=1, drafts=True, forget=forget
        ) == _old(expected_tables, *rest), (seed, forget)
    # A refused establishment also loses the quality/nationality counters.
    if forget == "establishment":
        tables = {
            "establishment": (
                _est(
                    address_status="unresolved",
                    establishment_nationality="international_visitors",
                ),
            )
        }
        assert _new(
            tables, folder=tmp_path, run_bytes=1, drafts=True, forget=forget
        ) == _old({})


def test_t4_cleanup_and_table_refusal(tmp_path):
    cls = _class()
    with pytest.raises(ValueError, match="unknown register table"):
        cls._check_table("wrong")
    tally = Tally()
    for ending in ("end", "close", "row_error", "walk_error", "context"):
        folder = tmp_path / ending
        folder.mkdir()
        with cls(
            FeedDependencies(),
            NATIONALITY,
            CATALOGUE,
            work_folder=held(folder),
            run_bytes=1,
        ) as rows:
            for i in range(4):
                rows.row(tally, "establishment", i, _est(registration="reg"))
            assert len(list(folder.rglob("*"))) >= 3
            if ending == "end":
                rows.end(tally)
            elif ending == "close":
                rows.close()
            elif ending == "row_error":
                with pytest.raises(ValueError, match="unknown register table"):
                    rows.row(tally, "wrong", 0, {})
            elif ending == "walk_error":
                # Corrupt only this class's runs, so the real walk refuses.
                run = next(path for path in folder.rglob("*") if path.is_file())
                run.unlink()
                with pytest.raises(KeyLogFailure, match=MESSAGE):
                    rows.end(tally)
            if ending != "context":
                assert not list(folder.iterdir()), ending
        assert not list(folder.iterdir()), ending
    with cls(FeedDependencies(), NATIONALITY, CATALOGUE) as rows:
        with pytest.raises(ValueError, match="unknown register table"):
            rows.forget("wrong")


def test_a_failed_removal_hides_no_error_and_is_tried_again(tmp_path, monkeypatch):
    checker = _class()(
        FeedDependencies(),
        NATIONALITY,
        CATALOGUE,
        work_folder=held(tmp_path),
        run_bytes=1,
    )
    checker.row(Tally(), "establishment", 0, _est(registration="reg"))
    assert len({run.name.split("-")[0] for run in tmp_path.iterdir()}) == 4
    remove = os.unlink
    asked = []

    def fail_first(name, *, dir_fd):
        asked.append(name)
        if len(asked) == 1:
            raise OSError("invented removal fault")
        remove(name, dir_fd=dir_fd)

    monkeypatch.setattr(key_log.os, "unlink", fail_first)
    # The first error stays the one that is told, not the failed removal.
    with pytest.raises(ValueError, match=r"^unknown register table\n") as caught:
        checker.forget("extension")
    assert [path.name for path in tmp_path.iterdir()] == asked[:1]
    assert str(caught.value) == "unknown register table"
    told = "".join(traceback.format_exception(caught.value))
    assert told.count(key_log.HELD_NOTE) == 1  # the caller learns that files stayed
    checker.close()
    assert not list(tmp_path.iterdir())


class _WalkedValues(tuple):
    """List values that count how often somebody walks or searches them."""

    walks = 0

    def __iter__(self):
        type(self).walks += 1
        return super().__iter__()

    def __contains__(self, value):
        type(self).walks += 1
        return super().__contains__(value)


@pytest.mark.parametrize("count", [20, 200])
def test_the_nationality_list_is_prepared_once_for_all_rows(count):
    values = _WalkedValues(("other", "invented"))
    rows = tuple(
        _est(f"shop-{i}", establishment_nationality="other") for i in range(count)
    )
    _WalkedValues.walks = 0
    with _class()(DEPENDENCIES, NationalityList(values=values), CATALOGUE) as checker:
        for index, row in enumerate(rows):
            checker.row(Tally(), "establishment", index, row)
    assert _WalkedValues.walks == 1


@pytest.mark.parametrize("error", ["table", "log"])
def test_a_refused_forget_leaves_no_file(tmp_path, monkeypatch, error):
    # Outside a ``with``, so that nothing but the refused call can clean up.
    rows = _class()(
        FeedDependencies(),
        NATIONALITY,
        CATALOGUE,
        work_folder=held(tmp_path),
        run_bytes=1,
    )
    for table in ("legal_entity", "establishment"):
        rows.row(Tally(), table, 0, _est(registration="reg"))
    assert len(list(tmp_path.iterdir())) >= 2
    if error == "table":
        with pytest.raises(ValueError, match="unknown register table"):
            rows.forget("wrong")
    else:
        log = rows._logs["establishment", "entity"]
        close, failures = log.close, [OSError("invented")]

        def closed_with_an_error():
            close()
            if failures:
                raise failures.pop()

        monkeypatch.setattr(log, "close", closed_with_an_error)
        with pytest.raises(OSError, match="invented"):
            rows.forget("establishment")
    assert not list(tmp_path.iterdir())


def _memory(count, folder, streaming):
    gc.collect()
    tracemalloc.start()
    tally = Tally()
    if streaming:
        with _class()(
            FeedDependencies(),
            NATIONALITY,
            CATALOGUE,
            work_folder=held(folder),
            run_bytes=320_000,
        ) as rows:
            for i in range(count):
                rows.row(
                    tally,
                    "establishment",
                    i,
                    _est(f"shop-{i}", registration=f"reg-{i}"),
                )
            assert sum(path.is_file() for path in folder.rglob("*")) >= 3
            rows.end(tally)
    else:
        tables = {
            "establishment": tuple(
                _est(f"shop-{i}", registration=f"reg-{i}") for i in range(count)
            )
        }
        check_register(tally, tables, FeedDependencies(), NATIONALITY, CATALOGUE)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    return peak


def test_t1_memory(tmp_path):
    old_growth = _memory(12000, tmp_path, False) - _memory(4000, tmp_path, False)
    new_growth = _memory(12000, tmp_path, True) - _memory(4000, tmp_path, True)
    print("peak growth bytes:", {"new": new_growth, "old": old_growth})
    assert new_growth < old_growth / 10, (new_growth, old_growth)


def _one_key_end_peak(count, folder, case):
    """The most memory of the closing walk when all shops repeat one key."""
    group = "group" if case == "group" else ""
    entity = "absent" if case == "entity" else "entity"
    dependencies = FeedDependencies(
        register_months=(
            RegisterMonth(
                "jan", frozenset(), linked_groups=frozenset({frozenset({"one"})})
            ),
        )
    )
    tally = Tally()
    with _class()(
        dependencies,
        NATIONALITY,
        CATALOGUE,
        work_folder=held(folder),
        run_bytes=320_000,
    ) as rows:
        rows.row(tally, "legal_entity", 0, _entity(group=group))
        for i in range(count):
            registration = "reg" if case == "registration" else ""
            shop = _est(f"shop-{i}", entity=entity, registration=registration)
            rows.row(tally, "establishment", i, shop)
        assert sum(path.is_file() for path in folder.rglob("*")) >= 3
        gc.collect()
        tracemalloc.start()
        try:
            rows.end(tally)
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
    said = {entry.reason: entry.count for entry in tally.entries()}
    reason, times = {
        "registration": ("REGISTRATION_REPEATED", count),
        "entity": ("LEGAL_ENTITY_ABSENT", count),
        "group": ("UNLINKED_GROUP", 1),
    }[case]
    assert said[reason] == times
    return peak


@pytest.mark.parametrize("case", ["registration", "entity", "group"])
def test_t1_memory_does_not_grow_with_one_key(tmp_path, monkeypatch, case):
    # More rows are more runs, and each open run has a buffer: a small one here, so
    # that the buffers do not hide what the walk itself holds.
    real = os.fdopen
    monkeypatch.setattr(
        key_log.os, "fdopen", lambda *a, **k: real(*a, buffering=512, **k)
    )
    growth = _one_key_end_peak(12000, tmp_path, case) - _one_key_end_peak(
        4000, tmp_path, case
    )
    # Less than one held number for each further row.
    assert growth < 16 * 8000, growth


def test_t6_non_numeric_fields(tmp_path):
    # Register predicates never parse an amount or a numeric registration/code.
    tables = {
        "legal_entity": (_entity(),),
        "establishment": (_est(registration="not-a-number", amount="not-a-number"),),
        "establishment_activity": (_act(activity_code="not-a-number"),),
    }
    assert _old(tables) == ([], set())
    assert _new(tables, folder=tmp_path, run_bytes=1) == ([], set())
