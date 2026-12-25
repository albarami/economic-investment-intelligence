"""The production nationality list is an environment file, never a committed stand-in."""

from pathlib import Path

import pytest
from builders import ESTABLISHMENT, GROUPS, employment_row, write_bundle, write_release

from eii_custodian.conformance import check_feed, check_release
from eii_custodian.conformance.locate import repository_root
from eii_custodian.conformance.models import FeedDependencies, RegisterMonth
from eii_custodian.conformance.report import Report

ENV_NAME = "EII_NATIONALITY_GROUPS_FILE"
HEADER = "nationality_group,label_ar,label_en\n"
OLD_PATH = repository_root() / "contracts" / "closed" / "nationality_group.csv"
LIST_REASONS = frozenset(
    {
        "NATIONALITY_LIST_ABSENT",
        "NATIONALITY_LIST_INVALID",
        "NATIONALITY_LIST_STAND_IN",
        "NATIONALITY_NOT_IN_LIST",
    }
)


def _reasons(report: Report) -> set[str]:
    return {entry.reason for entry in report.entries}


def _clear(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(ENV_NAME, raising=False)


def _point(monkeypatch: pytest.MonkeyPatch, path: Path) -> None:
    monkeypatch.setenv(ENV_NAME, str(path))


def _employment(tmp_path: Path, nationality: str) -> Report:
    bundle = write_bundle(
        tmp_path / "employment",
        "employment.v1",
        {"employment_spell": [employment_row(nationality_group=nationality)]},
    )
    return check_feed(
        bundle,
        "employment.v1",
        tmp_path / "main.csv",
        tmp_path / "centre.csv",
        None,
        FeedDependencies(
            register_months=(
                RegisterMonth(
                    month="2026-01", establishment_ids=frozenset({ESTABLISHMENT})
                ),
            )
        ),
    )


def _write(path: Path, rows: tuple[str, ...], header: str = HEADER) -> None:
    body = "".join(f"{value},label-ar,label-en\n" for value in rows)
    path.write_text(header + body, encoding="utf-8")


def _split(tmp_path: Path, value: str) -> Report:
    release = write_release(
        tmp_path / "release",
        "protected",
        {
            "presence_count": [
                {
                    "unit_id": "unit-alpha",
                    "day_type": "weekday",
                    "hour": "8",
                    "summer": "false",
                    "segment": segment,
                    "status": "published",
                    "estimate": "2",
                    "low": "1",
                    "high": "3",
                    "suppression_reason_code": "",
                }
                for segment in ("resident", "worker", "visitor")
            ],
            "presence_split": [
                {
                    "unit_id": "unit-alpha",
                    "day_type": "weekday",
                    "hour": "8",
                    "summer": "false",
                    "split_kind": "nationality_group",
                    "split_value": value,
                    "status": "published",
                    "count": "4",
                    "suppression_reason_code": "",
                }
            ],
        },
    )
    return check_release(release)


def test_stand_in_fixtures_begin_with_the_marker() -> None:
    assert GROUPS
    assert all(value.startswith("invented_") for value in GROUPS)


def test_environment_file_supplies_the_production_list(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write(tmp_path / "groups.csv", ("sample_alpha",))
    _point(monkeypatch, tmp_path / "groups.csv")
    report = _employment(tmp_path, "sample_alpha")
    assert LIST_REASONS.isdisjoint(_reasons(report))
    assert report.verdict == "pass"


def test_release_reads_the_same_environment_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write(tmp_path / "groups.csv", ("sample_alpha",))
    _point(monkeypatch, tmp_path / "groups.csv")
    report = _split(tmp_path, "sample_alpha")
    assert "NATIONALITY_LIST_ABSENT" not in _reasons(report)
    assert "NATIONALITY_NOT_IN_LIST" not in _reasons(report)


def test_unset_missing_empty_and_unreadable_are_absent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _clear(monkeypatch)
    assert "NATIONALITY_LIST_ABSENT" in _reasons(
        _employment(tmp_path / "unset", "sample_alpha")
    )
    missing = tmp_path / "missing.csv"
    _point(monkeypatch, missing)
    assert "NATIONALITY_LIST_ABSENT" in _reasons(
        _employment(tmp_path / "missing", "sample_alpha")
    )
    empty = tmp_path / "empty.csv"
    empty.write_text("", encoding="utf-8")
    _point(monkeypatch, empty)
    assert "NATIONALITY_LIST_ABSENT" in _reasons(
        _employment(tmp_path / "empty", "sample_alpha")
    )
    blocked = tmp_path / "blocked.csv"
    _write(blocked, ("sample_alpha",))
    blocked.chmod(0)
    try:
        _point(monkeypatch, blocked)
        report = _employment(tmp_path / "blocked", "sample_alpha")
    finally:
        blocked.chmod(0o644)
    assert _reasons(report) & {
        "NATIONALITY_LIST_ABSENT",
        "NATIONALITY_LIST_INVALID",
    } == {"NATIONALITY_LIST_ABSENT"}


def test_a_different_header_is_invalid(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write(
        tmp_path / "groups.csv",
        ("sample_alpha",),
        header="group,label_ar,label_en\n",
    )
    _point(monkeypatch, tmp_path / "groups.csv")
    reasons = _reasons(_employment(tmp_path, "sample_alpha"))
    assert "NATIONALITY_LIST_INVALID" in reasons
    assert "NATIONALITY_LIST_ABSENT" not in reasons
    assert "NATIONALITY_NOT_IN_LIST" not in reasons


def test_a_duplicate_value_is_invalid(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write(tmp_path / "groups.csv", ("sample_alpha", "sample_alpha"))
    _point(monkeypatch, tmp_path / "groups.csv")
    reasons = _reasons(_employment(tmp_path, "sample_alpha"))
    assert "NATIONALITY_LIST_INVALID" in reasons
    assert "NATIONALITY_NOT_IN_LIST" not in reasons


def test_an_empty_value_is_invalid(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write(tmp_path / "groups.csv", ("sample_alpha", ""))
    _point(monkeypatch, tmp_path / "groups.csv")
    reasons = _reasons(_employment(tmp_path, "sample_alpha"))
    assert "NATIONALITY_LIST_INVALID" in reasons
    assert "NATIONALITY_NOT_IN_LIST" not in reasons


def test_a_system_value_is_invalid(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for value in ("international_visitors", "other"):
        _write(tmp_path / "groups.csv", (value,))
        _point(monkeypatch, tmp_path / "groups.csv")
        reasons = _reasons(_employment(tmp_path / value, "sample_alpha"))
        assert "NATIONALITY_LIST_INVALID" in reasons
        assert "NATIONALITY_NOT_IN_LIST" not in reasons


def test_the_first_column_is_compared_exactly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "groups.csv"
    path.write_text(
        "nationality_group,label_ar,label_en\nlisted_one,label-ar,sample_alpha\n",
        encoding="utf-8",
    )
    _point(monkeypatch, path)
    reasons = _reasons(_employment(tmp_path, "sample_alpha"))
    assert "NATIONALITY_NOT_IN_LIST" in reasons
    assert "NATIONALITY_LIST_ABSENT" not in reasons
    assert "NATIONALITY_LIST_INVALID" not in reasons


def test_a_stand_in_file_is_refused_and_an_injected_stand_in_is_used(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write(tmp_path / "groups.csv", ("invented_group_alpha",))
    _point(monkeypatch, tmp_path / "groups.csv")
    refused = _employment(tmp_path / "file", "invented_group_alpha")
    assert "NATIONALITY_LIST_STAND_IN" in _reasons(refused)
    assert "NATIONALITY_LIST_ABSENT" not in _reasons(refused)
    assert "NATIONALITY_NOT_IN_LIST" not in _reasons(refused)
    bundle = write_bundle(
        tmp_path / "injected",
        "employment.v1",
        {
            "employment_spell": [
                employment_row(nationality_group="invented_group_alpha")
            ]
        },
    )
    accepted = check_feed(
        bundle,
        "employment.v1",
        tmp_path / "main.csv",
        tmp_path / "centre.csv",
        None,
        FeedDependencies(
            register_months=(
                RegisterMonth(
                    month="2026-01", establishment_ids=frozenset({ESTABLISHMENT})
                ),
            )
        ),
        ("invented_group_alpha",),
    )
    assert "NATIONALITY_LIST_STAND_IN" not in _reasons(accepted)
    assert "NATIONALITY_NOT_IN_LIST" not in _reasons(accepted)
    assert "NATIONALITY_LIST_ABSENT" not in _reasons(accepted)


def test_a_file_at_the_old_contract_path_is_not_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _clear(monkeypatch)
    OLD_PATH.parent.mkdir(parents=True, exist_ok=True)
    OLD_PATH.write_text(
        "nationality_group,label_ar,label_en\nsample_alpha,label-ar,label-en\n",
        encoding="utf-8",
    )
    try:
        reasons = _reasons(_employment(tmp_path, "sample_alpha"))
    finally:
        OLD_PATH.unlink(missing_ok=True)
    assert "NATIONALITY_LIST_ABSENT" in reasons
    assert "NATIONALITY_NOT_IN_LIST" not in reasons


def test_blank_environment_value_is_absent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(ENV_NAME, "")
    assert "NATIONALITY_LIST_ABSENT" in _reasons(_employment(tmp_path, "sample_alpha"))
