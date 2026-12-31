"""Closed refusals of the reviewed register-words table."""

from __future__ import annotations

from pathlib import Path

import pytest
from custodian.tests.repository_root import repository_root
from custodian.tests.worldgen.month_support import month_args, month_rows

from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.register.snapshot import write_december_month
from eii_custodian.worldgen.register.words import read_register_words

ROOT = repository_root(Path(__file__))
COMMITTED = ROOT / "custodian/worldgen/register/register_words.csv"
HEADER = "field,source,published,public_source,value,status,reviewed_on\n"


def _write(path: Path, body: str) -> Path:
    path.write_text(body, encoding="utf-8")
    return path


def test_committed_words_file_holds_the_three_reviewed_rows() -> None:
    assert COMMITTED.read_text(encoding="utf-8").startswith(HEADER)
    table = read_register_words(COMMITTED)
    assert [
        (row.field, row.source, row.published, row.value, row.status)
        for row in table.rows
    ] == [
        ("registration_status", "biz_register", "active", "active", "mapped"),
        ("registration_status", "biz_register", "expired", None, "no_value"),
        ("licence_status", "biz_register", "active", "active", "mapped"),
    ]
    for row in table.rows:
        assert row.reviewed_on == "2026-12-30"
        assert "; https://" in row.public_source
        assert "; retrieved 2026-12-30; sha256 " in row.public_source
        assert len(row.public_source.rsplit(" ", 1)[1]) == 64


@pytest.mark.parametrize(
    ("field", "source", "word"),
    [
        ("licence_status", "biz_register", "expired"),
        ("registration_status", "biz_register", "\u0646\u0634\u0637\u0629"),
        ("licence_status", "biz_register", "\u0646\u0634\u0637\u0629"),
        ("registration_status", "biz_register", "suspended"),
        ("registration_status", "fc_register", "active"),
    ],
)
def test_words_without_a_reviewed_row_stay_open(
    field: str, source: str, word: str
) -> None:
    assert read_register_words(COMMITTED).lookup(field, source, word) is None


@pytest.mark.parametrize(
    "body,reason",
    [
        (
            "field,source,published,value,status,reviewed_on\n",
            "register_words_header",
        ),
        (
            HEADER
            + "licence_status,biz_register,SYN Month Word,SYN,active,mapped,2026-12-01\n"
            "unknown_field,biz_register,SYN Month Word,SYN,active,mapped,2026-12-01\n",
            "register_words_field",
        ),
        (
            HEADER
            + "licence_status,other_register,SYN Month Word,SYN,active,mapped,2026-12-01\n",
            "register_words_source",
        ),
        (
            HEADER
            + "licence_status,biz_register,SYN Month Word,SYN,active,guessed,2026-12-01\n",
            "register_words_status",
        ),
        (
            HEADER + "licence_status,biz_register,SYN Month Word,SYN,active,mapped,\n",
            "register_words_date",
        ),
        (
            HEADER
            + "licence_status,biz_register,SYN Month Word,SYN,active,mapped,2026-13-01\n",
            "register_words_date",
        ),
        (
            HEADER
            + "licence_status,biz_register,SYN Month Word,SYN,active,mapped,2026-12-01\n"
            + "licence_status,biz_register,syn  month   word,SYN,suspended,mapped,2026-12-01\n",
            "register_words_duplicate",
        ),
        (
            HEADER
            + "licence_status,biz_register,SYN Month Word,SYN,,mapped,2026-12-01\n",
            "register_words_value",
        ),
        (
            HEADER
            + "licence_status,biz_register,SYN Month Word,SYN,active,no_value,2026-12-01\n",
            "register_words_value",
        ),
        (
            HEADER
            + "licence_status,biz_register,SYN Month Word,SYN,,unsettled,2026-12-01\n",
            "register_words_unsettled",
        ),
        (
            HEADER
            + "establishment_nationality,biz_register,SYN Month Word,SYN,,no_value,2026-12-01\n",
            "register_words_no_value",
        ),
        (
            HEADER
            + "licence_status,biz_register,SYN Month Word,,active,mapped,2026-12-01\n",
            "register_words_public_source",
        ),
    ],
)
def test_words_table_closed_refusals(tmp_path: Path, body: str, reason: str) -> None:
    path = _write(tmp_path / "words.csv", body)
    with pytest.raises(WorldRefusal, match=reason) as caught:
        read_register_words(path)
    assert str(caught.value) == reason
    assert "SYN Month Word" not in str(caught.value)
    assert str(path) not in str(caught.value)


def test_reviewed_row_without_a_date_does_not_count(tmp_path: Path) -> None:
    path = _write(
        tmp_path / "words.csv",
        HEADER + "licence_status,biz_register,SYN Month Word,SYN,active,mapped,\n",
    )
    with pytest.raises(WorldRefusal, match="register_words_date"):
        read_register_words(path)


def test_first_unreviewed_word_refuses_on_the_committed_rows(tmp_path: Path) -> None:
    rows = month_rows(tmp_path, later=False, unresolved=0)
    folder = tmp_path / "committed-rows"
    folder.mkdir()
    args = list(month_args(folder, rows))
    args[2] = read_register_words(COMMITTED)
    with pytest.raises(WorldRefusal, match=r"^unknown_register_word:"):
        write_december_month(*args, seed="SYN-month-seed", interim=True)
    assert not args[4].exists()
    assert not args[5].exists()


def test_unreadable_words_file_refuses(tmp_path: Path) -> None:
    missing = tmp_path / "absent-words.csv"
    with pytest.raises(WorldRefusal, match="register_words_unreadable") as caught:
        read_register_words(missing)
    assert str(caught.value) == "register_words_unreadable"
    assert str(missing) not in str(caught.value)


def test_mapped_status_outside_the_contract_refuses(tmp_path: Path) -> None:
    path = _write(
        tmp_path / "words.csv",
        HEADER
        + "licence_status,biz_register,SYN Month Word,SYN,open,mapped,2026-12-01\n",
    )
    with pytest.raises(WorldRefusal, match="register_words_value") as caught:
        read_register_words(path)
    assert str(caught.value) == "register_words_value"
    assert "SYN Month Word" not in str(caught.value)


def test_mapped_nationality_without_a_value_refuses(tmp_path: Path) -> None:
    path = _write(
        tmp_path / "words.csv",
        HEADER
        + "establishment_nationality,biz_register,SYN Month Word,SYN,,mapped,2026-12-01\n",
    )
    with pytest.raises(WorldRefusal, match="register_words_value") as caught:
        read_register_words(path)
    assert str(caught.value) == "register_words_value"


def test_folded_word_matches_after_trim_and_inner_spaces(tmp_path: Path) -> None:
    path = _write(
        tmp_path / "words.csv",
        HEADER
        + "licence_status,biz_register,  SYN   Month Word ,SYN,active,mapped,2026-12-01\n",
    )
    table = read_register_words(path)
    found = table.lookup("licence_status", "biz_register", "syn month word")
    assert found is not None
    assert found.value == "active"
    near = table.lookup("licence_status", "biz_register", "SYN Month Wordly")
    assert near is None


@pytest.mark.parametrize(
    "field,value,status",
    [
        ("registration_status", "cancelled", "mapped"),
        ("registration_status", "", "no_value"),
        ("licence_status", "suspended", "mapped"),
        ("licence_status", "", "no_value"),
        ("establishment_nationality", "invented_group_alpha", "mapped"),
        ("establishment_nationality", "", "unsettled"),
    ],
)
def test_each_permitted_state_is_read_and_a_near_miss_is_not(
    tmp_path: Path, field: str, value: str, status: str
) -> None:
    body = f"{field},biz_register,SYN Month Word,SYN,{value},{status},2026-12-01\n"
    table = read_register_words(_write(tmp_path / "words.csv", HEADER + body))
    found = table.lookup(field, "biz_register", "SYN Month Word")
    assert found is not None
    assert (found.value or "", found.status) == (value, status)
    assert table.lookup(field, "biz_register", "SYN Month Words") is None
    assert table.lookup(field, "fc_register", "SYN Month Word") is None
