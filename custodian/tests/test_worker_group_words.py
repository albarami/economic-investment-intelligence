"""Public reference words and invented counts only; no calibration-set access."""

from __future__ import annotations

import csv
import hashlib
import io
from pathlib import Path

import pytest
from custodian.tests.repository_root import repository_root
from custodian.tests.test_calibration_groups import confirm, group_case
from hypothesis import given
from hypothesis import strategies as st

from eii_custodian.worldgen.calibration.group_words import (
    make_group_words,
    omitted_group_words,
)
from eii_custodian.worldgen.calibration.groups import read_group_words
from eii_custodian.worldgen.calibration.values import CalibrationError

ROOT = repository_root(Path(__file__))
FOLDER = ROOT / "custodian/worldgen/calibration"
SOURCE = FOLDER / "worker_groups_source.csv"
WORDS = FOLDER / "worker_groups.csv"
PAGE = FOLDER / "WORKER_GROUPS.md"
SOURCE_SHA256 = "356bdb8a2d981341cec4624bed58c4c7d63a58be8642a83c6fc627e365fa62a6"
SOURCE_COLUMNS = ("m49", "item", "labelEn", "labelAr", "peopleEn")
DATE = "2018-06-01"  # Invented test review, never a committed review.
REVIEWED = "2026-12-31"  # The committed review; WORKER_GROUPS.md names it.
LONG_WORD = "A word for people that is much too long for the category code"


def source_bytes(rows: list[tuple[str, ...]]) -> bytes:
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(SOURCE_COLUMNS)
    writer.writerows(rows)
    return stream.getvalue().encode("utf-8")


def csv_rows(data: bytes) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(data.decode("utf-8"), newline="")))


def invented_rows() -> list[tuple[str, ...]]:
    return [
        (
            "001",
            "urn:fiction:alpha",
            "Écho Isles",
            "اسم تجريبي أ",
            f"Échian|Echian|Shared|{LONG_WORD}",
        ),
        ("002", "urn:fiction:beta", "Beta Isles", "اسم تجريبي ب", "Shared|Betan"),
        ("003", "urn:fiction:gamma", "Gamma", "اسم تجريبي ج", ""),
    ]


def test_T1_exact_bytes_and_source_chain() -> None:
    made = make_group_words(SOURCE.read_bytes(), REVIEWED)
    assert WORDS.read_bytes() == made
    digest = hashlib.sha256(SOURCE.read_bytes()).hexdigest()
    assert digest == SOURCE_SHA256
    assert digest in PAGE.read_text(encoding="utf-8")
    assert "483c6c56264f7d89" in PAGE.read_text(encoding="utf-8")
    assert "04a710d756d23f91" in PAGE.read_text(encoding="utf-8")
    assert "a8b9e6dc3dea06d5" in PAGE.read_text(encoding="utf-8")


def test_T2_every_source_row_accounted_for() -> None:
    source = SOURCE.read_bytes()
    made = csv_rows(make_group_words(source))
    omitted = omitted_group_words(source)
    original = csv_rows(source)
    assert len(original) == 248
    assert len({row["m49"] for row in original}) == len(original)
    assert len({row["item"] for row in original}) == len(original)
    assert len({row["code"] for row in made}) == len(made)
    for row in original:
        entries = [entry for entry in made if row["item"] in entry["source"].split()]
        assert entries or row["labelEn"] in omitted, row["m49"]
        for entry in entries:
            position = entry["source"].split().index(row["item"])
            assert entry["name_en"].split(" / ")[position] == row["labelEn"]
            assert entry["name_ar"].split(" / ")[position] == row["labelAr"]
    page = PAGE.read_text(encoding="utf-8")
    for word in omitted:
        assert word in page


def test_T2_no_kingdom_over_other_rows() -> None:
    source = {row["m49"]: row["item"] for row in csv_rows(SOURCE.read_bytes())}
    assert source["208"].endswith("/Q35")
    assert source["528"].endswith("/Q55")
    left_out = PAGE.read_text(encoding="utf-8").split("## The rows left out")[1]
    codes = [line[2:5] for line in left_out.splitlines() if line[2:5].isdigit()]
    assert len(codes) == 40
    assert {code for code in codes if code in source} == {"208", "528"}


def test_T3_review_is_explicit() -> None:
    source = SOURCE.read_bytes()
    reviewed = make_group_words(source, DATE)
    assert all(word.reviewed_on == DATE for word in read_group_words(reviewed).entries)
    with pytest.raises(CalibrationError, match=r"^unmapped_category$"):
        read_group_words(make_group_words(source))


def test_T3_the_committed_list_carries_its_review_and_is_read() -> None:
    """The date belongs to the bytes that were read: another source needs another."""
    words = read_group_words(WORDS.read_bytes())
    assert {word.reviewed_on for word in words.entries} == {REVIEWED}
    page = " ".join(PAGE.read_text(encoding="utf-8").split())
    assert f"signed on {REVIEWED}" in page
    assert hashlib.sha256(SOURCE.read_bytes()).hexdigest() == SOURCE_SHA256


def test_T4_invented_source_edges() -> None:
    source = source_bytes(invented_rows())
    made = make_group_words(source)
    entries = csv_rows(made)
    by_code = {entry["code"]: entry for entry in entries}
    assert [entry["code"] for entry in entries] == [
        "beta_isles",
        "betan",
        "echian",
        "echo_isles",
        "gamma",
        "shared",
        "other_nationalities",
    ]
    assert by_code["echian"]["name_en"] == "Écho Isles"
    assert by_code["echian"]["name_ar"] == "اسم تجريبي أ"
    assert by_code["shared"]["name_en"] == "Écho Isles / Beta Isles"
    assert by_code["shared"]["name_ar"] == "اسم تجريبي أ / اسم تجريبي ب"
    assert by_code["shared"]["source"] == "urn:fiction:alpha urn:fiction:beta"
    assert omitted_group_words(source) == (LONG_WORD,)
    assert make_group_words(source_bytes(invented_rows()[::-1])) == made
    rest = entries[-1]
    assert rest == dict(
        code="other_nationalities",
        kind="rest",
        name_en="Other nationalities",
        name_ar="جنسيات أخرى",
        qatari="",
        overlaps="",
        source="decision 0241",
        reviewed_on="",
    )


def test_T5_overlap_pairs() -> None:
    entries = csv_rows(make_group_words(source_bytes(invented_rows())))
    pairs = [
        (row["code"], other)
        for row in entries
        for other in row["overlaps"].split(";")
        if other
    ]
    assert set(pairs) == {
        ("beta_isles", "betan"),
        ("beta_isles", "shared"),
        ("betan", "shared"),
        ("echian", "echo_isles"),
        ("echian", "shared"),
        ("echo_isles", "shared"),
    }
    assert len(set(pairs)) == len(pairs)
    assert all(left < right for left, right in pairs)
    assert all("other_nationalities" not in pair for pair in pairs)
    assert all(
        row["overlaps"].split(";") == sorted(row["overlaps"].split(";"))
        for row in entries
    )


def test_T6_exactly_qatari_marked() -> None:
    entries = csv_rows(make_group_words(SOURCE.read_bytes()))
    assert [row["code"] for row in entries if row["qatari"]] == ["qatari"]
    assert all(row["kind"] == "group" for row in entries[:-1])
    assert [row["code"] for row in entries[:-1]] == sorted(
        row["code"] for row in entries[:-1]
    )
    assert entries[-1]["code"] == "other_nationalities"


def test_T7_confirm_invented_counts() -> None:
    words = make_group_words(SOURCE.read_bytes(), DATE)
    valid = (
        ("A", "qatari", "40"),
        ("A", "afghan", "20"),
        ("A", "albanian", "30"),
        ("A", "other_nationalities", "10"),
    )
    result = confirm(group_case(rows=valid, words=words))
    assert result.codes == ("afghan", "albanian", "other_nationalities", "qatari")
    assert result.qatari_code == "qatari"
    overlapping = (
        ("A", "qatari", "40"),
        ("A", "afghan", "30"),
        ("A", "afghanistan", "30"),
    )
    with pytest.raises(CalibrationError, match=r"^unmapped_category$"):
        confirm(group_case(rows=overlapping, words=words))
    qatar = tuple(
        (activity, "qatar" if code == "qatari" else code, count)
        for activity, code, count in valid
    )
    with pytest.raises(CalibrationError, match=r"^unmapped_category$"):
        confirm(group_case(rows=qatar, words=words))


@given(st.permutations(invented_rows()), st.booleans())
def test_T4_row_and_demonym_order_invariant(rows, reverse_words: bool) -> None:
    permuted = [
        (*row[:-1], "|".join(row[-1].split("|")[::-1]) if reverse_words else row[-1])
        for row in rows
    ]
    source = source_bytes(permuted)
    assert make_group_words(source) == make_group_words(source_bytes(invented_rows()))
    assert omitted_group_words(source) == (LONG_WORD,)


@pytest.mark.parametrize(
    "fault",
    ["empty", "encoding", "csv", "header", "short", "long", "blank", "duplicate"],
)
def test_source_shape_refusal(fault: str) -> None:
    rows = invented_rows()
    data = source_bytes(rows)
    if fault in {"empty", "encoding", "csv", "header"}:
        data = {
            "empty": b"",
            "encoding": b"\xff",
            "csv": b'"unclosed',
            "header": data.replace(b"m49", b"bad", 1),
        }[fault]
    elif fault == "short":
        data = source_bytes([rows[0][:-1], *rows[1:]])
    elif fault == "long":
        data = source_bytes([(*rows[0], "extra"), *rows[1:]])
    elif fault == "blank":
        data = source_bytes([(*rows[0][:3], "", rows[0][-1]), *rows[1:]])
    else:
        data = source_bytes([*rows, rows[0]])
    with pytest.raises(ValueError, match=r"^source_shape$"):
        make_group_words(data)


def test_unlisted_world_region_refused() -> None:
    words = make_group_words(SOURCE.read_bytes(), DATE)
    rows = (("A", "qatari", "40"), ("A", "asia", "60"))
    with pytest.raises(CalibrationError, match=r"^unmapped_category$"):
        confirm(group_case(rows=rows, words=words))
