"""S4-T05 comparison invariants on invented folders and generator source."""

import io
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from custodian.tests.repository_root import repository_root
from custodian.tests.worldgen.sealed_world_helpers import digest
from custodian.tests.worldgen.test_sealed_world_scenario import assert_closed
from hypothesis import example, given, settings
from hypothesis import strategies as st

from eii_custodian.worldgen import reproduce
from eii_custodian.worldgen.sealed import SealedWorldError

SOURCE = repository_root(Path(__file__)) / "custodian/src/eii_custodian"
NAMES = st.tuples(
    st.sampled_from(("", "one/", "one/two/", "two/")),
    st.text(alphabet="abcxyz-λ", min_size=1, max_size=8),
).map("".join)


def _builds(root, files):
    left, right = root / "left", root / "right"
    for directory, names in ((left, files), (right, reversed(files))):
        for name in names:
            path = directory / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(files[name])
    return left, right, root / "evidence"


FILES = st.dictionaries(
    NAMES, st.binary(min_size=1, max_size=64), min_size=1, max_size=5
)
FIVE_FILES = {
    "one/two/yzbzcxyx": b"\x9c",
    "two/cx": b"\x1e",
    "two/zya": b",\xb0\x99qv\xc6",
    "two/-yx": b"\xc8\xbf\x9b",
    "one/x": b"\xd01\xd4",
}


def _assert_hashes(left, right, output, files):
    rows = reproduce.compare_builds(left, right, output)
    assert [(row.name, row.sha256) for row in rows] == [
        (key, digest(files[key])) for key in sorted(files)
    ]


# Keep the repeat check independent of the four mutation cases, with the same
# total number of drawn trees. Both work with files, so no draw has a limit of time.
@settings(max_examples=400, deadline=None)
@example(FIVE_FILES)
@given(FILES)
def test_unchanged_lists(files):
    with TemporaryDirectory() as folder:
        root = Path(folder)
        left, right, evidence = _builds(root, files)
        _assert_hashes(left, right, evidence, files)
        _assert_hashes(left, right, root / "repeat", files)


@st.composite
def _edits(draw):
    files = draw(FILES)
    name = draw(st.sampled_from(sorted(files)))
    index = draw(st.integers(0, len(files[name]) - 1))
    return files, name, index, draw(st.integers(1, 255))


@pytest.mark.parametrize("change", ["byte", "name", "folder", "length"])
@settings(deadline=None)
@example((FIVE_FILES, "one/x", 0, 1))
@given(_edits())
def test_one_change(change, edit):
    files, name, index, mask = edit
    body = files[name]
    with TemporaryDirectory() as folder:
        root = Path(folder)
        left, right, evidence = _builds(root, files)
        _assert_hashes(left, right, evidence, files)
        path = right / name
        if change == "byte":
            changed = bytearray(body)
            changed[index] ^= mask
            path.write_bytes(changed)
        elif change == "name":
            path.rename(path.with_suffix(".renamed"))
        elif change == "folder":
            (path.parent / "empty").mkdir()
        else:
            path.write_bytes(body[:-1])
        code = "REPRO_BYTES" if change in {"byte", "length"} else "REPRO_INVENTORY"
        with pytest.raises(SealedWorldError, match=rf"^{code}$"):
            reproduce.compare_builds(left, right, root / "changed")


def test_only_relative_names_and_exact_hashes(tmp_path):
    files = {"z": b"", "nested/a file": b"\0binary\n"}
    left, right, evidence = _builds(tmp_path, files)
    reproduce.compare_builds(left, right, evidence)
    expected = "".join(f"{digest(files[k])}  {k}\n" for k in sorted(files)).encode()
    assert sorted(p.name for p in evidence.iterdir()) == [
        "first.sha256",
        "second.sha256",
    ]
    for path in evidence.iterdir():
        assert path.read_bytes() == expected


def test_each_side_keeps_its_own_evidence_on_mismatch(tmp_path):
    left, right, evidence = _builds(tmp_path, {"feed": b"A"})
    (right / "feed").write_bytes(b"B")
    with pytest.raises(SealedWorldError, match=r"^REPRO_BYTES$"):
        reproduce.compare_builds(left, right, evidence)
    for name, body in (("first", b"A"), ("second", b"B")):
        assert (
            evidence / f"{name}.sha256"
        ).read_bytes() == f"{digest(body)}  feed\n".encode()


@pytest.mark.parametrize(
    "case", ["same", "child", "parent", "file", "occupied", "link"]
)
def test_clean_destinations(tmp_path, case):
    left, right = tmp_path / "left", tmp_path / "right"
    left.mkdir()
    reproduce.require_empty_destinations(left, right)
    if case == "same":
        right = left
    elif case == "child":
        right = left / "inner"
    elif case == "parent":
        left = right / "inner"
    elif case == "file":
        right.touch()
    elif case == "occupied":
        (left / "folder").mkdir()
    else:
        right.symlink_to(tmp_path / "other")
    with pytest.raises(SealedWorldError, match=r"^REPRO_DESTINATION$"):
        reproduce.require_empty_destinations(left, right)


@pytest.mark.parametrize(
    "case", ["same", "child", "parent", "root-link", "parent-link"]
)
def test_build_roots(tmp_path, case):
    left, right, evidence = _builds(tmp_path, {"folder/feed": b"A"})
    if case == "same":
        right = left
    elif case == "child":
        right = left / "folder"
    elif case == "parent":
        left = right / "folder"
    else:
        alias = tmp_path / "alias"
        alias.symlink_to(right, target_is_directory=True)
        right = alias if case == "root-link" else alias / "folder"
    with pytest.raises(SealedWorldError, match=r"^REPRO_DESTINATION$"):
        reproduce.compare_builds(left, right, evidence)
    assert not evidence.exists()


@pytest.mark.parametrize("case", ["left", "right", "existing", "alias", "dangling"])
def test_evidence_destination(tmp_path, case):
    left, right, evidence = _builds(tmp_path, {"feed": b"A"})
    if case in {"left", "right"}:
        evidence = tmp_path / case / "evidence"
    elif case == "existing":
        evidence.mkdir()
    elif case == "alias":
        evidence = left
    else:
        evidence.symlink_to(tmp_path / "absent")
    with pytest.raises(SealedWorldError, match=r"^REPRO_DESTINATION$"):
        reproduce.compare_builds(left, right, evidence)
    assert not (evidence / "first.sha256").exists()


@pytest.mark.parametrize("case", ["missing", "file", "empty", "directories"])
def test_incomplete_build(tmp_path, case):
    left, _, evidence = _builds(tmp_path, {"feed": b"A"})
    other = tmp_path / "other"
    if case == "file":
        other.touch()
    elif case == "empty":
        other.mkdir()
    elif case == "directories":
        (other / "folder").mkdir(parents=True)
    with pytest.raises(SealedWorldError, match=r"^REPRO_INVENTORY$"):
        reproduce.compare_builds(left, other, evidence)
    assert not evidence.exists()


@pytest.mark.parametrize("case", ["symlink", "hardlink", "directory-link", "fifo"])
def test_not_an_independent_regular_file(tmp_path, monkeypatch, case):
    left, right, evidence = _builds(tmp_path, {"feed": b"A"})
    item = right / "feed"
    item.unlink()
    if case == "symlink":
        item.symlink_to(left / "feed")
    elif case == "hardlink":
        item.hardlink_to(left / "feed")
    elif case == "directory-link":
        item.symlink_to(left, target_is_directory=True)
    else:
        os.mkfifo(item)
        original = Path.open

        def no_fifo(path, *args, **kwargs):
            assert path != item, "never open a FIFO for hashing"
            return original(path, *args, **kwargs)

        monkeypatch.setattr(Path, "open", no_fifo)
    with pytest.raises(SealedWorldError, match=r"^REPRO_INVENTORY$"):
        reproduce.compare_builds(left, right, evidence)
    assert not evidence.exists()


def test_unreadable_subtree(tmp_path, monkeypatch):
    left, right, evidence = _builds(tmp_path, {"feed": b"A"})
    for build in (left, right):
        (build / "folder").mkdir()
    (right / "folder/extra").touch()
    original = os.scandir

    def scan(path):
        if path == str(right / "folder"):
            raise PermissionError("unreadable")
        return original(path)

    monkeypatch.setattr(os, "scandir", scan)
    with pytest.raises(SealedWorldError, match=r"^REPRO_INVENTORY$") as caught:
        reproduce.compare_builds(left, right, evidence)
    assert_closed(caught.value, "REPRO_INVENTORY")
    assert not evidence.exists()


def test_evidence_write_error_is_closed(tmp_path):
    left, right, evidence = _builds(tmp_path, {"feed": b"A"})
    with pytest.raises(SealedWorldError, match=r"^REPRO_INVENTORY$") as caught:
        reproduce.compare_builds(left, right, evidence / "missing-parent")
    assert_closed(caught.value, "REPRO_INVENTORY")


def test_bad_name_keeps_the_sealed_refusal(tmp_path):
    left, right, evidence = _builds(tmp_path, {"feed": b"A"})
    (right / "bad\nname").touch()
    with pytest.raises(SealedWorldError, match=r"^WORLD_INPUT$"):
        reproduce.compare_builds(left, right, evidence)
    assert not evidence.exists()


def test_byte_comparison_reads_past_first_block(tmp_path):
    prefix = b"A" * io.DEFAULT_BUFFER_SIZE
    left, right, _ = _builds(tmp_path, {"feed": prefix + b"X"})
    (right / "feed").write_bytes(prefix + b"Y")
    assert not reproduce._same_bytes(left / "feed", right / "feed")


@pytest.mark.parametrize("side", ["left", "right"])
def test_change_after_byte_read(tmp_path, monkeypatch, side):
    left, right, evidence = _builds(tmp_path, {"feed": b"A"})
    read = reproduce._same_bytes

    def change(first, second):
        result = read(first, second)
        (tmp_path / side / "feed").write_bytes(b"B")
        return result

    monkeypatch.setattr(reproduce, "_same_bytes", change)
    with pytest.raises(SealedWorldError, match=r"^REPRO_BYTES$"):
        reproduce.compare_builds(left, right, evidence)


@pytest.mark.parametrize(
    "source",
    [
        b"from os import getpid as pid; pid()",
        b"from os import urandom as draw; draw(1)",
        b"import os as system; system.uname()",
        b"from socket import gethostname as host; host()",
        b"import uuid as ids; ids.uuid4()",
        b"from secrets import token_hex as token; token()",
        b"from datetime import datetime as date; date.now()",
        b"from random import random as draw; draw()",
        b"import numpy.random as rng; rng.random()",
        b"import random as rng; rng.Random()",
        b"def incomplete(",
    ],
)
def test_ambient_alias_or_invalid_source(source):
    with pytest.raises(SealedWorldError, match=r"^REPRO_BYTES$") as caught:
        reproduce.audit_generator_source(source)
    assert_closed(caught.value, "REPRO_BYTES")


def test_seeded_alias_returns_source_hash():
    source = b"from random import Random as stream; stream(0).random()"
    assert reproduce.audit_generator_source(source) == digest(source)


@pytest.mark.parametrize("package", ["worldgen", "mobility"])
def test_generator_sources(package):
    paths = sorted((SOURCE / package).rglob("*.py"))
    assert paths
    for path in paths:
        body = path.read_bytes()
        assert reproduce.audit_generator_source(body) == digest(body), path


def test_comparison_codes_are_closed(tmp_path):
    with pytest.raises(SealedWorldError, match=r"^REPRO_DESTINATION$") as caught:
        reproduce.require_empty_destinations(tmp_path, tmp_path)
    assert_closed(caught.value, "REPRO_DESTINATION")
    refusal = type(caught.value)
    assert_closed(refusal("other"), "WORLD_INPUT")
    assert_closed(refusal("SCENARIO_SHAPE"), "WORLD_INPUT")
