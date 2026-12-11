"""Sourced use on a flagship candidate. Invented rows stay in the test."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from custodian.tests.repository_root import repository_root

from eii_custodian.publicdata.places import PlacesError
from eii_custodian.publicdata.places.review import load_flagship_candidates

_REPO = repository_root(Path(__file__)) / "custodian" / "publicdata" / "review"
_BASE = {
    "place_key": "building:syn-use",
    "kind": "building",
    "name_en": "SYN Use Building",
    "name_ar": "SYN",
    "aliases": None,
    "source_id": "bldg_ovt",
    "record_ref": "syn-use-ref",
    "arabic_review": "pending native review",
}
_USE = {
    "use": "commercial",
    "use_link": "https://example.test/syn-operator",
    "use_check_date": "2026-12-10",
    "use_reviewer_role": "model reviewer (grok-4.7-high), lead-supervised",
    "use_source_id": "official_website",
}
_PROVENANCE = (
    "use_link",
    "use_check_date",
    "use_reviewer_role",
    "use_source_id",
)


def _write(path: Path, row: dict[str, object]) -> None:
    path.write_text(json.dumps([row]), encoding="utf-8")


def _load(path: Path) -> dict[str, object]:
    _origin, rows = load_flagship_candidates(path, None)
    assert len(rows) == 1
    return dict(rows[0])


def test_sourced_use_loads(tmp_path: Path) -> None:
    """A lower-case use with all four provenance fields loads."""
    path = tmp_path / "flagship_candidates.yaml"
    _write(path, {**_BASE, **_USE})
    row = _load(path)
    assert row["use"] == "commercial"
    assert row["use_link"] == "https://example.test/syn-operator"
    assert row["use_check_date"] == "2026-12-10"
    assert row["use_source_id"] == "official_website"


def test_row_without_use_loads_unchanged(tmp_path: Path) -> None:
    """A row with no use key and no use_ key loads with those keys absent."""
    path = tmp_path / "flagship_candidates.yaml"
    _write(path, dict(_BASE))
    row = _load(path)
    assert row["place_key"] == "building:syn-use"
    assert "use" not in row
    assert not any(str(key).startswith("use_") for key in row)


def test_accepted_public_authority_use_loads(tmp_path: Path) -> None:
    """public_authority stays an accepted source for a sourced use."""
    path = tmp_path / "flagship_candidates.yaml"
    row = {**_BASE, **_USE, "use_source_id": "public_authority"}
    _write(path, row)
    assert _load(path)["use_source_id"] == "public_authority"


@pytest.mark.parametrize(
    "change",
    [
        {"use": ""},
        {"use": "Commercial"},
        {"use_link": "  "},
        {"use_check_date": ""},
        {"use_reviewer_role": ""},
        {"use_source_id": ""},
    ],
)
def test_blank_or_mixed_case_use_is_unsourced(
    tmp_path: Path, change: dict[str, str]
) -> None:
    """One blank or non-lower-case use field refuses with use_unsourced."""
    path = tmp_path / "flagship_candidates.yaml"
    _write(path, {**_BASE, **_USE, **change})
    with pytest.raises(PlacesError, match=r"^use_unsourced$"):
        load_flagship_candidates(path, None)


def test_use_missing_reviewer_role_is_unsourced(tmp_path: Path) -> None:
    """A use with one provenance key missing refuses with use_unsourced."""
    path = tmp_path / "flagship_candidates.yaml"
    row = {**_BASE, **_USE}
    del row["use_reviewer_role"]
    _write(path, row)
    with pytest.raises(PlacesError, match=r"^use_unsourced$"):
        load_flagship_candidates(path, None)


def test_use_link_http_refuses(tmp_path: Path) -> None:
    """A use_link of http refuses with use_link_form."""
    path = tmp_path / "flagship_candidates.yaml"
    row = {**_BASE, **_USE, "use_link": "http://example.test/syn-operator"}
    _write(path, row)
    with pytest.raises(PlacesError, match=r"^use_link_form$"):
        load_flagship_candidates(path, None)


def test_use_link_without_host_refuses(tmp_path: Path) -> None:
    """An https use_link with no host refuses with use_link_form."""
    path = tmp_path / "flagship_candidates.yaml"
    row = {**_BASE, **_USE, "use_link": "https://"}
    _write(path, row)
    with pytest.raises(PlacesError, match=r"^use_link_form$"):
        load_flagship_candidates(path, None)


def test_use_check_date_words_refuse(tmp_path: Path) -> None:
    """A use_check_date of 9 Dec refuses with use_check_date."""
    path = tmp_path / "flagship_candidates.yaml"
    row = {**_BASE, **_USE, "use_check_date": "9 Dec"}
    _write(path, row)
    with pytest.raises(PlacesError, match=r"^use_check_date$"):
        load_flagship_candidates(path, None)


def test_use_source_review_site_refuses(tmp_path: Path) -> None:
    """A use_source_id of review_site refuses with use_source_refused."""
    path = tmp_path / "flagship_candidates.yaml"
    row = {**_BASE, **_USE, "use_source_id": "review_site"}
    _write(path, row)
    with pytest.raises(PlacesError, match=r"^use_source_refused$"):
        load_flagship_candidates(path, None)


def test_use_source_unknown_refuses(tmp_path: Path) -> None:
    """A use_source_id outside the accepted set refuses with use_source_unknown."""
    path = tmp_path / "flagship_candidates.yaml"
    row = {**_BASE, **_USE, "use_source_id": "SYN-UNKNOWN"}
    _write(path, row)
    with pytest.raises(PlacesError, match=r"^use_source_unknown$"):
        load_flagship_candidates(path, None)


def test_use_link_without_use_refuses(tmp_path: Path) -> None:
    """A use_link with no use refuses with use_without_value."""
    path = tmp_path / "flagship_candidates.yaml"
    row = {**_BASE, "use_link": "https://example.test/syn-operator"}
    _write(path, row)
    with pytest.raises(PlacesError, match=r"^use_without_value$"):
        load_flagship_candidates(path, None)


def test_committed_building_7_use_loads() -> None:
    """The committed building:7 row loads with a sourced use; other rows have none."""
    _origin, rows = load_flagship_candidates(_REPO / "flagship_candidates.yaml", None)
    others = [row for row in rows if row.get("place_key") != "building:7"]
    assert len(others) == 7
    assert all(
        "use" not in row and not any(str(key).startswith("use_") for key in row)
        for row in others
    )
    building = next(row for row in rows if row.get("place_key") == "building:7")
    assert isinstance(building.get("use"), str)
    assert building["use"]
    assert building["use"] == building["use"].lower()
    for key in _PROVENANCE:
        value = building.get(key)
        assert isinstance(value, str)
        assert value.strip()
