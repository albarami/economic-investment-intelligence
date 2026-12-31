"""Reviewed English names of activity codes; invented rows only."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.publicdata.fetch import fingerprint as fp
from eii_custodian.publicdata.fetch.receipts import sha256_hex
from eii_custodian.publicdata.review.activity import FOOD_PREFIX, PLAYBOOK_CLASSES
from eii_custodian.publicdata.review.activity_names import (
    NAMES_COLUMNS,
    NamesError,
    admit_batch_english_names,
    codes_lacking_english_names,
    names_path,
    read_english_names,
)

COMMITTED = (
    Path(__file__).resolve().parents[1]
    / "publicdata"
    / "review"
    / "activity_names.en.csv"
)
SPINE = ("5610101", "5510101", "4711101", "5630101")
TITLES = ("Invented lodging class", "Invented dining class")
SECRET = "Invented dining hall"


def _row(**overrides: str) -> dict[str, str]:
    row = {
        "code": "5610101",
        "name_en": SECRET,
        "source": "invented source page",
        "source_place": "invented section 2",
        "written_by_role": "model review: invented_writer model, names specialist",
        "written_by_maker": "invented_writer",
        "read_by_role": "model review: invented_reader model, names specialist",
        "read_by_maker": "invented_reader",
        "read_on": "2026-11-22",
    }
    row.update(overrides)
    return row


def _write(
    path: Path, rows: list[dict[str, str]], header: tuple[str, ...] | None = None
) -> None:
    columns = header if header is not None else NAMES_COLUMNS
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(columns), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({name: row.get(name, "") for name in columns})


def _read(path: Path, **kwargs: object) -> tuple[object, ...]:
    titles = kwargs.get("class_titles", TITLES)
    codes = kwargs.get("spine_codes", SPINE)
    return read_english_names(path, codes, titles)  # type: ignore[arg-type]


def test_committed_file_holds_its_head_line_alone() -> None:
    text = COMMITTED.read_text(encoding="utf-8")
    lines = text.splitlines()
    assert lines == [",".join(NAMES_COLUMNS)]
    assert names_path() == COMMITTED
    assert read_english_names(COMMITTED, SPINE, TITLES) == ()


def test_valid_invented_row_is_read(tmp_path: Path) -> None:
    path = tmp_path / "activity_names.en.csv"
    _write(path, [_row()])
    rows = _read(path)
    assert len(rows) == 1
    assert rows[0].code == "5610101"
    assert rows[0].name_en == SECRET
    assert rows[0].read_by_maker == "invented_reader"


@pytest.mark.parametrize(
    "change,reason",
    [
        ({"name_en": ""}, "names_name_empty"),
        ({"name_en": "   "}, "names_name_empty"),
        ({"name_en": "Invented مطعم hall"}, "names_name_arabic"),
        ({"source": ""}, "names_source_missing"),
        ({"source_place": ""}, "names_source_place_missing"),
        ({"read_by_role": ""}, "names_reader_missing"),
        ({"read_by_maker": ""}, "names_reader_missing"),
        (
            {
                "read_by_role": "model review: Invented_Writer model, specialist",
                "read_by_maker": "Invented_Writer",
            },
            "names_reader_same_maker",
        ),
        ({"read_on": "22-11-2026"}, "names_date_invalid"),
        ({"read_on": "2026-13-01"}, "names_date_invalid"),
        ({"code": "9999999"}, "names_code_not_in_spine"),
        ({"name_en": "Invented dining class"}, "names_class_title"),
        ({"name_en": "Invented lodging class"}, "names_class_title"),
        ({"name_en": " invented  Lodging class "}, "names_class_title"),
        ({"name_en": "\u200b"}, "names_name_invisible"),
        ({"name_en": "Invented dining class\u200b"}, "names_name_invisible"),
        ({"name_en": "\uff29nvented dining class"}, "names_class_title"),
        ({"name_en": "123 -"}, "names_name_empty"),
        ({"written_by_role": ""}, "names_writer_missing"),
        ({"written_by_maker": "third_maker"}, "names_role_maker"),
        ({"read_by_maker": "third_maker"}, "names_role_maker"),
        ({"read_by_role": "model review: invented_reader"}, "names_role_maker"),
        ({"written_by_maker": ""}, "names_writer_missing"),
    ],
)
def test_reader_refuses_one_changed_field(
    tmp_path: Path, change: dict[str, str], reason: str
) -> None:
    path = tmp_path / "activity_names.en.csv"
    _write(path, [_row(**change)])
    with pytest.raises(NamesError, match=f"^{reason}$") as caught:
        _read(path)
    message = str(caught.value)
    assert SECRET not in message
    assert "invented source page" not in message
    assert "مطعم" not in message


def test_duplicate_code_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "activity_names.en.csv"
    _write(path, [_row(), _row(name_en="Invented second dining hall")])
    with pytest.raises(NamesError, match=r"^names_code_duplicate$"):
        _read(path)


def test_unknown_column_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "activity_names.en.csv"
    header = (*NAMES_COLUMNS, "extra")
    _write(path, [_row()], header=header)
    with pytest.raises(NamesError, match=r"^names_header_unknown$"):
        _read(path)


def test_missing_column_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "activity_names.en.csv"
    header = tuple(name for name in NAMES_COLUMNS if name != "source")
    _write(path, [_row()], header=header)
    with pytest.raises(NamesError, match=r"^names_header_missing$"):
        _read(path)


def test_reordered_header_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "activity_names.en.csv"
    header = tuple(reversed(NAMES_COLUMNS))
    _write(path, [_row()], header=header)
    with pytest.raises(NamesError, match=r"^names_header_missing$"):
        _read(path)


def test_missing_file_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "activity_names.en.csv"
    with pytest.raises(NamesError, match=r"^names_file_missing$") as caught:
        _read(path)
    assert SECRET not in str(caught.value)


def test_invalid_reader_maker_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "activity_names.en.csv"
    _write(path, [_row(read_by_maker="not a maker")])
    with pytest.raises(NamesError, match=r"^names_reader_missing$") as caught:
        _read(path)
    assert SECRET not in str(caught.value)
    assert "not a maker" not in str(caught.value)


def test_undecodable_code_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "activity_names.en.csv"
    _write(path, [_row(code="not-a-code")])
    with pytest.raises(NamesError, match=r"^names_code_not_in_spine$") as caught:
        _read(path)
    assert "not-a-code" not in str(caught.value)


def test_latin_near_miss_of_arabic_is_accepted(tmp_path: Path) -> None:
    path = tmp_path / "activity_names.en.csv"
    _write(path, [_row(name_en="Invented restaurant")])
    rows = _read(path)
    assert rows[0].name_en == "Invented restaurant"


def test_class_title_check_stands_when_titles_are_given(tmp_path: Path) -> None:
    path = tmp_path / "activity_names.en.csv"
    _write(path, [_row(name_en="Invented dining class")])
    with pytest.raises(NamesError, match=r"^names_class_title$"):
        read_english_names(path, SPINE, TITLES)


def test_codes_lacking_names_food_then_playbook_then_rest() -> None:
    lacking, count = codes_lacking_english_names(SPINE, ())
    food = tuple(code for code in sorted(SPINE) if code.startswith(FOOD_PREFIX))
    playbook = tuple(
        code
        for code in sorted(SPINE)
        if len(code) == 7
        and code[:4] in PLAYBOOK_CLASSES
        and not code.startswith(FOOD_PREFIX)
    )
    rest = tuple(
        code for code in sorted(SPINE) if code not in food and code not in playbook
    )
    assert lacking == food + playbook + rest
    assert count == len(lacking)
    assert lacking[0].startswith(FOOD_PREFIX)
    named, named_count = codes_lacking_english_names(SPINE, ("5610101",))
    assert "5610101" not in named
    assert named_count == len(SPINE) - 1


def test_code_without_a_row_stays_countable() -> None:
    lacking, count = codes_lacking_english_names(("5610101", "4711101"), ("5610101",))
    assert lacking == ("4711101",)
    assert count == 1


def test_batch_requires_a_row_for_each_code(tmp_path: Path) -> None:
    path = tmp_path / "activity_names.en.csv"
    _write(path, [_row()])
    held = admit_batch_english_names(path, SPINE, TITLES, ("5610101",))
    assert [row.code for row in held] == ["5610101"]
    with pytest.raises(NamesError, match=r"^names_batch_code_missing$"):
        admit_batch_english_names(path, SPINE, TITLES, ("5610101", "5510101"))


@pytest.mark.parametrize("tail", [",more", None])
def test_a_row_with_a_cell_too_many_or_too_few_is_refused(
    tmp_path: Path, tail: str | None
) -> None:
    path = tmp_path / "activity_names.en.csv"
    _write(path, [_row()])
    text = path.read_text(encoding="utf-8").rstrip("\n")
    path.write_text(text + tail if tail else text.rsplit(",", 1)[0], encoding="utf-8")
    with pytest.raises(NamesError, match=r"^names_row_cells$"):
        _read(path)


@pytest.mark.parametrize("row", [b"5610101,\xff\xfe name\n", b'5610101,"open\n'])
def test_a_file_that_cannot_be_read_refuses_without_its_text(
    tmp_path: Path, row: bytes
) -> None:
    path = tmp_path / "activity_names.en.csv"
    path.write_bytes(",".join(NAMES_COLUMNS).encode() + b"\n" + row)
    with pytest.raises(NamesError, match=r"^names_file_broken$") as caught:
        _read(path)
    assert caught.value.__cause__ is None


def test_the_crosswalk_of_the_fetch_cannot_open_the_names_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from custodian.tests.test_investment_crosswalk import cached_specimen

    from eii_custodian.publicdata.investment_contracts import InvestmentFailure

    c, _page, row, document, path, _good, cache = cached_specimen(tmp_path, monkeypatch)
    body = b"iso3\nINV\n"
    checks = {}
    for name in (COMMITTED.name, "invented-control.csv"):
        (c._REVIEW / name).write_bytes(body)
        row.update(target_resource=name, target_sha256=sha256_hex(body))
        path.write_text(json.dumps(document))
        loaded = c.load_crosswalk(cache)
        checks[name] = isinstance(loaded, InvestmentFailure) and loaded.check
    assert checks == {COMMITTED.name: "name_derived_key", "invented-control.csv": False}


def test_names_file_is_post_loop_only_and_leaves_the_fetch_fingerprint(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from custodian.tests.test_fetch_fingerprint import _rewrite, _stub_roots

    name = "review/activity_names.en.csv"
    assert fp.INPUT_PARTITION[name] == "post-loop-only"
    roots = _stub_roots(tmp_path, monkeypatch, files=(name,))
    before = fp._global_input(roots)
    _rewrite(roots.publicdata / name, "SYN names edit")
    assert fp._global_input(roots) == before


@settings(deadline=None, max_examples=40)
@given(
    maker=st.sampled_from(
        ["invented_reader", "Invented_Reader", "invented_writer", "Invented_Writer"]
    ),
    empty_name=st.booleans(),
)
def test_generated_maker_and_empty_name(
    tmp_path_factory: pytest.TempPathFactory, maker: str, empty_name: bool
) -> None:
    path = tmp_path_factory.mktemp("names") / "activity_names.en.csv"
    row = _row(
        read_by_role=f"model review: {maker} model, names specialist",
        read_by_maker=maker,
        name_en="" if empty_name else SECRET,
    )
    _write(path, [row])
    if empty_name:
        with pytest.raises(NamesError, match=r"^names_name_empty$"):
            _read(path)
        return
    if maker.casefold() == "invented_writer":
        with pytest.raises(NamesError, match=r"^names_reader_same_maker$"):
            _read(path)
        return
    rows = _read(path)
    assert rows[0].read_by_maker == maker
