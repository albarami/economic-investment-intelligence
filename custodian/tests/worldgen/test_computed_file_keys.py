"""Each computed row names files that the registry holds (S4-T07, decision 0313)."""

from __future__ import annotations

import json
from dataclasses import replace

import pytest
from custodian.tests.worldgen import test_input_record as invented
from custodian.tests.worldgen.test_computed_entries import row
from custodian.tests.worldgen.test_computed_run import checked, pair
from custodian.tests.worldgen.test_sealed_world_manifest import anchor

from eii_custodian.publicdata.fetch.registry import load_registry
from eii_custodian.worldgen import input_record as records
from eii_custodian.worldgen.calibration.manifest import ManifestError
from eii_custodian.worldgen.calibration.public_entries import PUBLIC_ENTRIES
from eii_custodian.worldgen.calibration.visitor_stay import VISITOR_STAY
from eii_custodian.worldgen.computed_part import ComputedEntryRecord
from eii_custodian.worldgen.computed_run import ComputedRunError, run_computed
from eii_custodian.worldgen.sealed import SealedWorldError, canonical, sha256

ROWS = (*PUBLIC_ENTRIES, VISITOR_STAY)
REGISTRY = {entry.key: entry for entry in load_registry()}
TWO = ("invented_split/first", "invented_split/second")


def public_file(key, *, body=b"7"):
    return pair(key, source=key.split("/")[0], body=body)


def sealed(public, **changes):
    """An anchor whose own receipt fits it, whatever was changed."""
    public = replace(public, **changes)
    fields = {name: getattr(public, name) for name in json.loads(public.receipt)}
    return replace(public, receipt=canonical(fields))


def two_files():
    return public_file(TWO[0], body=b"3"), public_file(TWO[1], body=b"4")


def split_row(**changes):
    def add(files, _years, _reviewed):
        assert tuple(entry.key for entry, _public in files) == TWO
        return sum(json.loads(public.payload) for _entry, public in files)

    base = replace(row(), function=add, source_keys=("invented_split",))
    return replace(base, file_keys=TWO, **changes)


def declare(declared, anchors):
    years = (2031,) if declared.needs_complete_years else ()
    return checked(declared, years=years, anchors=anchors)


def run(declared, files):
    manifest = declare(declared, tuple(public for _entry, public in files))
    return run_computed(manifest, files, {}, (declared,))[0]


@pytest.mark.parametrize("declared", ROWS, ids=lambda item: item.key)
def test_f1_each_row_passes_check_and_run_with_its_registry_files(declared):
    if declared.key == "mob.split_anchor.visitor_arrivals":
        # This declaration deliberately names no selected table yet. It must not
        # acquire a fake successful computation through this generic file test.
        assert declared.file_keys == ()
        assert declared.files() == ("visitors_markets",)
        assert "visitors_markets" not in REGISTRY
        with pytest.raises(ComputedRunError, match=r"^COMPUTED_MISSING_FILE$"):
            run_computed(checked(declared), (), {}, (declared,))
        return
    files = []
    for key in declared.files():
        entry = REGISTRY[key]
        public = sealed(
            anchor(entry.source_id, key),
            publisher=entry.publisher,
            dataset=entry.title_en,
        )
        files.append((entry, public))
    handed = replace(declared, function=lambda *_args: 1, result="number")
    result = run(handed, tuple(files))
    assert result.value == 1
    assert {entry.source_id for entry, _public in files} == set(declared.source_keys)


def test_f2_two_files_of_one_source_reach_the_function_in_the_order_of_the_row():
    files = two_files()
    assert run(split_row(), files[::-1]).value == 7
    assert tuple(
        source.sha256 for source in run(split_row(), files[::-1]).record.sources
    ) == (sha256(b"3"), sha256(b"4"))


def test_f3_a_file_missing_foreign_or_twice_refuses():
    files = two_files()
    foreign = public_file("invented_split/third")
    manifest = declare(split_row(), tuple(public for _entry, public in files))
    for handed, word in (
        (files[:1], "COMPUTED_MISSING_FILE"),
        ((*files, foreign), "COMPUTED_FOREIGN_FILE"),
        ((*files, files[0]), "COMPUTED_DUPLICATE_FILE"),
    ):
        with pytest.raises(ComputedRunError, match=rf"^{word}$"):
            run_computed(manifest, handed, {}, (split_row(),))


def test_f4_the_same_file_twice_refuses_in_the_manifest_check():
    (_entry, first), _second = two_files()
    changed = sealed(first, payload=b"5", sha256=sha256(b"5"))
    for twice in (first, changed):
        with pytest.raises(ManifestError, match=r"^MANIFEST_SOURCE_CHAIN$"):
            declare(split_row(), (first, twice))


def crossed(files):
    """Each entry beside the anchor of the other file."""
    (first, held), (second, other) = files
    return (first, other), (second, held)


@pytest.mark.parametrize(
    "change",
    [
        crossed,
        lambda files: (files[0], (files[1][0], public_file("invented_split/third")[1])),
        lambda files: (files[0], (files[1][0], files[0][1])),
        lambda files: (
            files[0],
            (files[1][0], sealed(files[1][1], file_key=TWO[0])),
        ),
    ],
    ids="crossed third reused relabelled".split(),
)
def test_f8_an_anchor_of_another_file_refuses_before_any_call(change):
    calls = []

    def note(*handed):
        calls.append(handed)
        return 1

    files = two_files()
    declared = replace(split_row(), function=note)
    manifest = declare(declared, tuple(public for _entry, public in files))
    with pytest.raises(ComputedRunError, match=r"^COMPUTED_FILE$"):
        run_computed(manifest, change(files), {}, (declared,))
    assert calls == []
    assert run_computed(manifest, files, {}, (declared,))[0].value == 1
    assert len(calls) == 1


@pytest.mark.parametrize("key", ["invented_other", "invented_split_more/first", ""])
def test_f9_an_anchor_whose_key_is_not_of_its_source_refuses(key):
    (_entry, public), _second = two_files()
    with pytest.raises(ManifestError, match=r"^MANIFEST_SOURCE_CHAIN$"):
        sealed(public, file_key=key).verify()


@pytest.mark.parametrize(
    "keys",
    [
        list(TWO),
        (TWO[0], TWO[0]),
        ("invented_other/first",),
        (*TWO, "invented_other/first"),
        ("invented_split_more/first",),
    ],
)
def test_f5_files_that_do_not_belong_to_the_sources_refuse(keys):
    files = two_files()
    manifest = declare(split_row(), tuple(public for _entry, public in files))
    wrong = replace(split_row(), file_keys=keys)
    with pytest.raises(ComputedRunError, match=r"^COMPUTED_DECLARATION$"):
        run_computed(manifest, files, {}, (wrong,))


def test_f6_a_source_without_a_file_refuses():
    two_sources = split_row(source_keys=("invented_split", "invented_other"))
    files = (*two_files(), public_file("invented_other"))
    with pytest.raises(ComputedRunError, match=r"^COMPUTED_DECLARATION$"):
        run(two_sources, files)


def record_of(sources):
    entry = ComputedEntryRecord(
        "test.computed",
        "invented_method",
        "v1",
        "people",
        sources,
        "absent",
        sha256(b"7"),
    )
    files = {f"/public/{source.file_key}": source.sha256 for source in sources}
    return records.to_bytes(
        invented.build(public_files=tuple(files.items()), computed_entries=(entry,))
    )


@pytest.mark.parametrize("bodies", [(b"3", b"4"), (b"4", b"3"), (b"3", b"3")])
def test_f7_the_record_holds_both_files_in_one_order_and_none_twice(bodies):
    first, second = (
        public_file(key, body=body)[1] for key, body in zip(TWO, bodies, strict=True)
    )
    held = record_of((first, second))
    assert held == record_of((second, first))
    sources = json.loads(held)["computed_entries"][0]["sources"]
    assert [(row["file_key"], row["sha256"]) for row in sources] == [
        (key, sha256(body)) for key, body in zip(TWO, bodies, strict=True)
    ]
    with pytest.raises(SealedWorldError, match=r"^RECORD_SHAPE$"):
        record_of((first, first))


def test_f10_two_files_of_the_same_bytes_run_and_are_recorded():
    files = tuple(public_file(key, body=b"3") for key in TWO)
    result = run(split_row(), files)
    assert result.value == 6
    assert record_of(result.record.sources) == record_of(result.record.sources[::-1])
