"""The output guard (PRV-95) and a worksite column on a linked table."""

import hashlib
from pathlib import Path

import pytest
from linkage_fixtures import (
    INVENTED_LINK_KEY,
    INVENTED_LINK_KEY_OTHER,
    P_STAYER,
    WORKER_NATIONALITIES,
    link_work,
    one_establishment_world,
)

from eii_custodian.conformance.identifiers import normalise
from eii_custodian.linkage import LinkageRefusal, guard, link
from eii_custodian.linkage.tokens import keyed_token

TOKEN = "ab" * 32
JOB_HEADER = (
    "month",
    "person_token",
    "group_token",
    "legal_entity_token",
    "establishment_token",
    "registered_cell",
    "occupation_code",
    "nationality_group",
    "net_salary",
    "basic_salary",
    "extra_income",
    "deductions",
    "working_days",
    "wage_status",
)
RESIDENT_HEADER = (
    "month",
    "person_token",
    "residence_cell",
    "cell_status",
    "housing_class",
    "group_token",
    "establishment_token",
    "net_salary",
)


def _job(**overrides: str) -> dict[str, str]:
    row = {
        "month": "2026-01",
        "person_token": TOKEN,
        "group_token": TOKEN,
        "legal_entity_token": TOKEN,
        "establishment_token": TOKEN,
        "registered_cell": "42",
        "occupation_code": "1111",
        "nationality_group": "invented_group_alpha",
        "net_salary": "1.00",
        "basic_salary": "1.00",
        "extra_income": "0.00",
        "deductions": "0.00",
        "working_days": "20",
        "wage_status": "linked",
    }
    row.update(overrides)
    return row


def _guard(job_rows: list[dict[str, str]], seen: frozenset[str] = frozenset()) -> None:
    guard(
        JOB_HEADER,
        job_rows,
        RESIDENT_HEADER,
        [],
        seen,
        frozenset(),
        WORKER_NATIONALITIES,
    )


def test_prv95_raw_identifier_in_a_linked_row_is_refused() -> None:
    """PRV-95: a raw identifier planted in a linked row is refused."""
    with pytest.raises(LinkageRefusal) as caught:
        _guard([_job(nationality_group=P_STAYER)], frozenset({P_STAYER}))
    assert caught.value.reason == "RAW_IDENTIFIER"


def test_prv95_token_of_63_characters_is_refused() -> None:
    """PRV-95: a token shorter than 64 hexadecimal characters is refused."""
    with pytest.raises(LinkageRefusal) as caught:
        _guard([_job(person_token="a" * 63)])
    assert caught.value.reason == "TOKEN_LENGTH"


def test_prv95_unkeyed_hash_without_namespace_is_refused() -> None:
    """PRV-95: a token equal to the unkeyed hash of the identifier is refused."""
    bare = hashlib.sha256(normalise(P_STAYER).encode()).hexdigest()
    with pytest.raises(LinkageRefusal) as caught:
        _guard([_job(person_token=bare)], frozenset({P_STAYER}))
    assert caught.value.reason == "UNKEYED_HASH"


def test_prv95_unkeyed_hash_with_namespace_prefix_is_refused() -> None:
    """PRV-95: a token equal to the unkeyed hash of the prefixed identifier is refused."""
    prefixed = hashlib.sha256(f"person:{normalise(P_STAYER)}".encode()).hexdigest()
    with pytest.raises(LinkageRefusal) as caught:
        _guard([_job(person_token=prefixed)], frozenset({P_STAYER}))
    assert caught.value.reason == "UNKEYED_HASH"


def test_prv95_token_differs_under_two_keys_and_two_namespaces() -> None:
    """PRV-93: the token changes with the key and with the namespace."""
    import hmac

    message = f"person:{normalise(P_STAYER)}".encode()
    expected = hmac.new(INVENTED_LINK_KEY, message, hashlib.sha256).hexdigest()
    first = keyed_token(INVENTED_LINK_KEY, "person", P_STAYER)
    assert first == expected
    assert len(first) == 64
    assert first != keyed_token(INVENTED_LINK_KEY_OTHER, "person", P_STAYER)
    assert first != keyed_token(INVENTED_LINK_KEY, "establishment", P_STAYER)


def test_prv95_short_link_key_is_refused(tmp_path: Path) -> None:
    """A link key that is not 32 bytes is refused by name."""
    bundles, structure = one_establishment_world(tmp_path / "in")
    short = b"SHORT-INVENTED-KEY"
    with pytest.raises(LinkageRefusal) as caught:
        link(
            bundles,
            structure,
            short,
            tmp_path / "out",
            WORKER_NATIONALITIES,
            work_parent=link_work(tmp_path / "out"),
        )
    assert caught.value.reason == "LINK_KEY_LENGTH"
    assert short not in str(caught.value).encode()


def test_prv95_link_key_bytes_absent_from_files_and_errors(tmp_path: Path) -> None:
    """PRV-93: the link key is never written, logged or put in an error."""
    bundles, structure = one_establishment_world(tmp_path / "in")
    link(
        bundles,
        structure,
        INVENTED_LINK_KEY,
        tmp_path / "out",
        WORKER_NATIONALITIES,
        work_parent=link_work(tmp_path / "out"),
    )
    for path in (tmp_path / "out").iterdir():
        assert INVENTED_LINK_KEY not in path.read_bytes()
    with pytest.raises(LinkageRefusal) as caught:
        link(
            bundles,
            structure,
            b"short",
            tmp_path / "bad",
            WORKER_NATIONALITIES,
            work_parent=link_work(tmp_path / "bad"),
        )
    assert INVENTED_LINK_KEY not in str(caught.value).encode()
    assert b"short" not in str(caught.value).encode()


def test_prv97_worksite_cell_in_a_linked_table_fails_the_schema() -> None:
    """A worksite cell column on a linked table fails the closed schema."""
    header = (*JOB_HEADER, "worksite_cell")
    with pytest.raises(LinkageRefusal) as caught:
        guard(
            header,
            [_job()],
            RESIDENT_HEADER,
            [],
            frozenset(),
            frozenset(),
            WORKER_NATIONALITIES,
        )
    assert caught.value.reason == "SCHEMA_REJECTED"


def test_dat04_duplicate_job_month_handed_to_the_guard_is_refused() -> None:
    """DAT-04: one person twice in a group and month, handed to the guard, is refused."""
    with pytest.raises(LinkageRefusal) as caught:
        _guard([_job(), _job()])
    assert caught.value.reason == "DUPLICATE_JOB_MONTH"


@pytest.mark.parametrize("table", ["job", "resident"])
@pytest.mark.parametrize(
    "column",
    [
        "sex",
        "gender",
        "age",
        "name",
        "nationality",
        "citizenship",
        "ethnicity",
        "religion",
        "language",
        "worker_gender",
        "age_band",
        "person_name",
        "Citizenship_Code",
        "nationality_group_code",
    ],
)
def test_a1_forbidden_attribute_column_is_refused(column: str, table: str) -> None:
    """Rule 10, DAT-141: a planted attribute on either linked table is refused."""
    with pytest.raises(LinkageRefusal) as caught:
        guard(
            (*JOB_HEADER, column) if table == "job" else JOB_HEADER,
            [_job()],
            (*RESIDENT_HEADER, column) if table == "resident" else RESIDENT_HEADER,
            [],
            frozenset(),
            frozenset(),
            WORKER_NATIONALITIES,
        )
    assert caught.value.reason == "FORBIDDEN_ATTRIBUTE"


def test_a1_the_nationality_group_stands_on_the_job_table_only() -> None:
    """Rule 10: the group of the job table is allowed, on the residents it is not."""
    _guard([_job()])
    with pytest.raises(LinkageRefusal) as caught:
        guard(
            JOB_HEADER,
            [_job()],
            (*RESIDENT_HEADER, "nationality_group"),
            [],
            frozenset(),
            frozenset(),
            WORKER_NATIONALITIES,
        )
    assert caught.value.reason == "FORBIDDEN_ATTRIBUTE"
