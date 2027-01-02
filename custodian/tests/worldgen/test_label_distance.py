"""Decision 0344, in the order of its test table; invented names only.

Equal-length two-edit, three-edit and swapped-letter cases count edits below.
The short-name list is generated deterministically: 200 names, lengths 2 to 6,
including cx. An independent integer edit oracle checks 300 generated pairs.
No product case or seat display exists today; the wording test holds the list.
"""

import json
from functools import cache
from itertools import islice, product
from pathlib import Path
from random import Random
from types import SimpleNamespace

import pytest
import yaml
from custodian.tests.repository_root import repository_root
from custodian.tests.worldgen.test_calibration_keys import FAMILIES
from custodian.tests.worldgen.test_sealed_world_manifest import anchor

from eii_custodian.mobility import inputs as movement
from eii_custodian.mobility.models import S1_UNWRITTEN, MobilityRefusal
from eii_custodian.publicdata.name_inventory import Contribution
from eii_custodian.publicdata.places_fsq.errors import PlacesFsqError
from eii_custodian.publicdata.places_fsq.names import check_labels
from eii_custodian.worldgen import build
from eii_custodian.worldgen.calibration.manifest import ManifestError, validate_manifest
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.register import labels as first

ROOT = repository_root(Path(__file__))
MANIFEST = ROOT / "custodian/worldgen/calibration_manifest.yaml"
LABELS = ROOT / "custodian/worldgen/employment/labels.json"
KEY = "name.min_edit_distance"
OLDER = "emp.municipal_share_census_weight"
LIMITS = (2, 3, 4)


def entry():
    document = yaml.safe_load(MANIFEST.read_bytes())
    assert KEY in document
    return document[KEY]


def parameter_file(tmp_path, row):
    path = tmp_path / "invented.yaml"
    path.write_text(json.dumps({KEY: row}), encoding="utf-8")
    return path


def scenario_reader(row, names=("velxumor",), *, missing=False):
    """Invoke the scenario door alone, using only invented in-memory bytes."""
    source = anchor(file_key="test_public")
    checked = validate_manifest(
        json.dumps({"test.other": row} if missing else {KEY: row}).encode(),
        (source,),
    )
    run = object.__new__(build._Admission)
    run.checked = checked
    run.inventory = (Contribution("invented-names", names, {}),)
    run.admitted = SimpleNamespace(
        body=json.dumps(
            {
                "plants": [
                    {
                        "kind": "canary",
                        "label": "SYN-CANARY-zaxqunor",
                        "marker": "CANARY-pivxelum",
                    }
                ]
            }
        ).encode()
    )
    return run


def oracle(left, right):
    """Minimum edit count by recursive suffixes, independently of the checker."""

    @cache
    def count(i, j):
        if i == len(left):
            return len(right) - j
        if j == len(right):
            return len(left) - i
        if left[i] == right[j]:
            return count(i + 1, j + 1)
        return 1 + min(count(i + 1, j), count(i, j + 1), count(i + 1, j + 1))

    return count(0, 0)


def test_entry():
    row = entry()
    assert row["status"] == "ASSUMED"
    assert type(row["value"]) is int and row["value"] == 3
    assert row["range"] == [2, 4]
    assert row["sweep"] == [2, 3, 4]
    assert all(type(n) is int for n in (*row["range"], *row["sweep"]))
    assert "decision 0344" in row["rule"]


@pytest.mark.parametrize("reader", ["first", "second"])
@pytest.mark.parametrize("limit", [None, *LIMITS])
def test_readers_independent(tmp_path, monkeypatch, reader, limit):
    row = entry()
    row["value"] = limit if limit is not None else row["value"]
    if reader == "first":
        assert first._read_limit(MANIFEST) == entry()["value"]
        monkeypatch.setattr(
            build._Admission, "canaries", lambda *_: pytest.fail("second")
        )
        path = parameter_file(tmp_path, row)
        if limit is None:
            path.write_text("{}", encoding="utf-8")
            with pytest.raises(WorldRefusal, match=r"^missing_calibration$"):
                first._read_limit(path)
        else:
            assert first._read_limit(path) == limit
    else:
        monkeypatch.setattr(first, "_read_limit", lambda *_: pytest.fail("first"))
        run = scenario_reader(
            row,
            names=("velxumor",) if limit is None else ("zexqunar",),
            missing=limit is None,
        )
        # zaxqunor -> zexqunar: a->e, o->a, two substitutions.
        if limit is None:
            with pytest.raises(ManifestError, match=r"^MANIFEST_MISSING_KEY$"):
                run.canaries()
        elif limit > 2:
            with pytest.raises(build.WorldBuildError, match=r"^WORLD_NAME_COLLISION$"):
                run.canaries()
        else:
            assert run.canaries() is None


@pytest.mark.parametrize("reader", ["first", "second"])
@pytest.mark.parametrize(
    "value,status",
    [
        ("3", "ASSUMED"),
        (2.5, "ASSUMED"),
        (0, "ASSUMED"),
        (True, "ASSUMED"),
        (3, "ANCHORED"),
    ],
)
def test_wrong_entry(tmp_path, reader, value, status):
    row = entry()
    row.update(value=value, status=status, range=[value], sweep=[value])
    if status == "ANCHORED":
        row = {
            "status": status,
            "value": value,
            "source_ids": [anchor().source_id],
            "source_keys": [anchor().source_id],
        }
    if reader == "first":
        with pytest.raises((ValueError, TypeError, PlacesFsqError)) as caught:
            first._read_limit(parameter_file(tmp_path, row))
    else:
        # validate_manifest admits each of these; the second reader must refuse itself.
        run = scenario_reader(row)
        with pytest.raises((ValueError, TypeError, PlacesFsqError)) as caught:
            run.canaries()
    assert type(caught.value) is WorldRefusal
    assert caught.value.args == ("invalid_calibration",)


@pytest.mark.parametrize("name,ok", [("zexqunar", False), ("zexqunam", True)])
def test_equal_length_edits(name, ok):
    # zaxqunor -> zexqunar: a->e, o->a (two edits).
    # zaxqunor -> zexqunam: a->e, o->a, r->m (three edits).
    limit = first._read_limit(MANIFEST)
    assert len(name) == len("zaxqunor")
    assert check_labels(("zaxqunor",), (name,), limit).ok is ok
    rng = Random(344)
    pairs = [
        (
            "".join(rng.choices("abxz", k=rng.randrange(2, 9))),
            "".join(rng.choices("abxz", k=rng.randrange(2, 9))),
        )
        for _ in range(300)
    ]
    for left, right in pairs:
        distance = oracle(left, right)
        for threshold in LIMITS:
            assert check_labels((left,), (right,), threshold).ok == (
                distance >= threshold
            )


def test_swapped_pair():
    # zaxqunor -> zxaqunor: a->x and x->a (two edits, no transposition shortcut).
    limit = first._read_limit(MANIFEST)
    assert len("zaxqunor") == len("zxaqunor")
    assert not check_labels(("zaxqunor",), ("zxaqunor",), limit).ok
    assert check_labels(("zaxqunor",), ("zxaqunor",), 2).ok


def test_short_name_list():
    first._read_limit(MANIFEST)
    # Forty distinct words at each length, ordered from a fixed invented alphabet.
    names = [
        "".join(chars)
        for size in range(2, 7)
        for chars in islice(product("cxzqjvk", repeat=size), 40)
    ]
    assert len(names) == len(set(names)) == 200
    assert "cx" in names and {len(n) for n in names} == set(range(2, 7))
    labels = json.loads(LABELS.read_bytes())
    for limit in LIMITS:
        assert check_labels(labels, names, limit).ok


@pytest.mark.parametrize(
    "label,name,ok",
    [
        ("cx", "cz", False),  # A one-edit short label must still be checked.
        ("cx", "ziv cx qav", False),
        ("ziv cx qav", "cx", False),
        ("cx", "ziv acxb qav", True),
        ("ziv acxb qav", "cx", True),
    ],
)
def test_short_label_and_whole_words(label, name, ok):
    first._read_limit(MANIFEST)
    for limit in (1, *LIMITS):
        if (label, name) == ("cx", "cz") and limit == 1:
            continue
        assert check_labels((label,), (name,), limit).ok is ok


def test_wording_list():
    first._read_limit(MANIFEST)
    assert json.loads(LABELS.read_bytes()) == [
        "company_a",
        "company_b",
        "sample case C1",
        "sample case C2",
        "sample case C3",
        "sample case C4",
    ]


@pytest.mark.parametrize("reader", ["split", "document"])
@pytest.mark.parametrize(
    "blocked",
    [
        None,
        OLDER,
        *(key for family in FAMILIES.values() for key in family),
        "event.match_day.trip_factor",
        "event.invented.unlisted",
    ],
)
def test_movement_doors(tmp_path, reader, blocked):
    row = entry()
    body = {KEY: row, movement.SPLIT_KEY: {"value": movement.SPLIT_VALUE}}
    path = tmp_path / "movement.yaml"
    if blocked is not None:
        body[blocked] = {"value": 1}
    path.write_text(json.dumps(body), encoding="utf-8")
    read = (
        movement.load_split_rule
        if reader == "split"
        else (lambda p: movement._document_after_guard(p, S1_UNWRITTEN))
    )
    if blocked is None:
        assert read(path)
    else:
        with pytest.raises(MobilityRefusal, match=r"^s1_value_written$"):
            read(path)


@pytest.mark.parametrize("name", ["zaxqunor", "pivxelum"])
def test_scenario_collision_is_value_free(name):
    run = scenario_reader(entry(), names=(name,))
    with pytest.raises(
        build.WorldBuildError, match=r"^WORLD_NAME_COLLISION$"
    ) as caught:
        run.canaries()
    error = caught.value
    assert error.args == ("WORLD_NAME_COLLISION",)
    assert error.__cause__ is error.__context__ is None
    assert name not in str(error) and name not in repr(error.args)
