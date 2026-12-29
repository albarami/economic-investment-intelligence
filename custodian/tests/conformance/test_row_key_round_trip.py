"""Invented card identities retain their exact spelling through both checks."""

from dataclasses import FrozenInstanceError, replace
from pathlib import Path

import pytest
from builders import MAIN_NUMBER, ident, write_bundle, write_register, write_release
from custodian.tests.worldgen.invented_register import loaded_bundle, write_activity_map
from feed_builders import (
    activity,
    catalogue,
    establishment,
    legal_entity,
    register_feed,
)
from hypothesis import given
from hypothesis import strategies as st

from eii_custodian.conformance import (
    check_feed,
    check_release,
    constants,
    feed,
    identifiers,
    models,
)
from eii_custodian.conformance.models import FeedDependencies, ReleaseDependencies
from eii_custodian.conformance.readers import read_parquet_table
from eii_custodian.conformance.report import Report
from eii_custodian.conformance.tally import Tally
from eii_custodian.publicdata.registers.contracts import ROW_KEY
from eii_custodian.worldgen.register import reader

KEY = "ROW-" + "abcdefghijklmnopabcd"


def _findings(report: Report) -> set[tuple[str, str]]:
    return {(entry.rule_id, entry.reason) for entry in report.entries}


def _files(folder: Path, commerce: tuple[str, ...], centre: tuple[str, ...] = ()):
    folder.mkdir(parents=True, exist_ok=True)
    main, fc = folder / "commerce.csv", folder / "centre.csv"
    write_register(main, commerce)
    write_register(fc, centre)
    return main, fc


def _cards(commerce: tuple[str, ...], centre: tuple[str, ...] = ()):
    cls = getattr(models, "CardNumbers", None)
    assert cls is not None, "CardNumbers must be a closed, frozen input"
    return cls(commerce=frozenset(commerce), centre=frozenset(centre))


def _dependencies(commerce: tuple[str, ...], centre: tuple[str, ...] = ()):
    return FeedDependencies(card_numbers=_cards(commerce, centre))


def _release_for_cards(tmp_path, loaded, companies, cards):
    public = [
        {name: "" if value is None else str(value) for name, value in row.items()}
        for row in loaded.tables["pub_register_company"]
    ]
    listed = [
        dict(
            registration_number=c.key,
            period="2026-01",
            employee_count="4",
            suppression_reason_code="",
        )
        for c in companies
    ]
    specimen = write_release(
        tmp_path / "release",
        "protected",
        {"pub_register_company": public, "register_company_list": listed},
    )
    numbers = cards.commerce | cards.centre
    released = check_release(specimen, ReleaseDependencies(register_numbers=numbers))
    assert ("DAT-140", "REGISTRATION_ABSENT") not in _findings(released)
    # This minimal specimen has unrelated completeness findings; compare an ordinary-key twin.
    substitutions = {
        key: f"INVENTED-CARD-{index}" for index, key in enumerate(sorted(numbers))
    }
    ordinary_public = [
        row | {"registration_number": substitutions[row["registration_number"]]}
        for row in public
    ]
    ordinary_list = [
        row | {"registration_number": substitutions[row["registration_number"]]}
        for row in listed
    ]
    twin = write_release(
        tmp_path / "ordinary",
        "protected",
        {
            "pub_register_company": ordinary_public,
            "register_company_list": ordinary_list,
        },
    )
    assert (
        released.entries
        == check_release(
            twin,
            ReleaseDependencies(register_numbers=frozenset(substitutions.values())),
        ).entries
    )
    _, release_rows, _ = read_parquet_table(
        specimen / "tables/register_company_list.parquet"
    )
    return public, release_rows


def test_row_key_goes_from_card_to_release(tmp_path: Path, monkeypatch) -> None:
    loaded, bundle, pin, cells = loaded_bundle(tmp_path)
    inputs = reader.read_registers(bundle, pin, cells, write_activity_map(tmp_path))
    companies = [company for company in inputs.rows if company.cell is not None]
    assert any(
        company.key.startswith("ROW-") and any(c.islower() for c in company.key)
        for company in companies
    )
    legal, establishments, activities = [], [], []
    for index, company in enumerate(companies):
        legal_id, establishment_id = (
            ident("L", f"AB{index:02d}CD"),
            ident("E", f"EF{index:02d}GH"),
        )
        legal.append(legal_entity(legal_entity_id=legal_id))
        establishments.append(
            establishment(
                establishment_id=establishment_id,
                legal_entity_id=legal_id,
                registration_number=company.key,
                trade_name=company.name,
                registered_cell=str(company.cell),
            )
        )
        activities.append(activity(establishment_id=establishment_id))
    source = register_feed(tmp_path / "feed", legal, establishments, activities)
    cell_file = catalogue(tmp_path, tuple((str(cell), "9", "true") for cell in cells))
    paths = _files(
        tmp_path / "files",
        tuple(c.key for c in inputs.rows if c.source == "biz_register"),
        tuple(c.key for c in inputs.rows if c.source == "fc_register"),
    )
    # Exact in-memory card lists expose the feed's case fold on the old code.
    commerce = frozenset(c.key for c in inputs.rows if c.source == "biz_register")
    centre = frozenset(c.key for c in inputs.rows if c.source == "fc_register")
    for index, row in enumerate(establishments):
        tally = Tally()
        feed._identifiers(tally, "establishment", index, row, commerce, centre)
        assert not tally.entries(), "card identity must pass the feed unchanged"
    checked = {}
    original = feed._identifiers

    def capture(tally, table, index, row, main, fc):
        repaired = original(tally, table, index, row, main, fc)
        if table == "establishment":
            checked[row["trade_name"]] = row["registration_number"]
        return repaired

    monkeypatch.setattr(feed, "_identifiers", capture)
    report = check_feed(source, "business_register.v1", *paths, cell_file)
    assert report.verdict == "pass", report.text()
    cards = reader.card_numbers(inputs)
    assert cards.commerce == frozenset(
        c.key for c in inputs.rows if c.source == "biz_register"
    )
    assert cards.centre == frozenset(
        c.key for c in inputs.rows if c.source == "fc_register"
    )
    report = check_feed(
        source,
        "business_register.v1",
        *paths,
        cell_file,
        FeedDependencies(card_numbers=cards),
    )
    assert report.verdict == "pass", report.text()
    public, release_rows = _release_for_cards(tmp_path, loaded, companies, cards)
    for company in companies:
        card = next(
            row
            for row in public
            if row["name_en"] == company.name or row["name_ar"] == company.name
        )
        assert card["registration_number"] == checked[company.name] == company.key
        assert any(
            row["registration_number"] == checked[company.name] for row in release_rows
        )


ALTERED = (
    KEY.upper(),
    KEY[:4] + KEY[4].upper() + KEY[5:],
    " " + KEY,
    KEY[:9] + " " + KEY[9:],
    KEY[:9] + "\u00a0" + KEY[9:],
    KEY[:-1],
    KEY + "a",
    KEY[:-1] + "q",
    KEY[:-1] + "7",
)


@pytest.mark.parametrize(
    "value",
    ALTERED,
    ids=[
        "upper",
        "mixed",
        "leading-space",
        "inner-space",
        "nbsp",
        "short",
        "long",
        "q",
        "digit",
    ],
)
@pytest.mark.parametrize("listed", [False, True])
def test_altered_spelling_refuses(tmp_path: Path, value: str, listed: bool) -> None:
    paths = _files(tmp_path, (KEY, value) if listed else (KEY,))
    source = register_feed(
        tmp_path / "feed", establishment_rows=[establishment(registration_number=value)]
    )
    report = check_feed(source, "business_register.v1", *paths, catalogue(tmp_path))
    assert ("DAT-12", "REGISTRATION_ABSENT") in _findings(report)


def test_centre_never_has_the_form(tmp_path: Path) -> None:
    paths = _files(tmp_path, (), (KEY,))
    source = register_feed(
        tmp_path / "feed", establishment_rows=[establishment(registration_number=KEY)]
    )
    report = check_feed(source, "business_register.v1", *paths, catalogue(tmp_path))
    assert ("DAT-12", "REGISTRATION_ABSENT") in _findings(report)


def test_ordinary_numbers_as_before(tmp_path: Path) -> None:
    ordinary = "INVENTED-12-34"
    paths = _files(tmp_path, (ordinary,))
    source = register_feed(
        tmp_path / "ordinary",
        establishment_rows=[establishment(registration_number=" invented- ١٢-۳۴ ")],
    )
    assert (
        check_feed(source, "business_register.v1", *paths, catalogue(tmp_path)).verdict
        == "pass"
    )
    for index, value in enumerate((*constants.PLACEHOLDERS, "AAAA")):
        source = register_feed(
            tmp_path / f"placeholder-{index}",
            establishment_rows=[establishment(registration_number=value)],
        )
        assert ("DAT-02", "PLACEHOLDER") in _findings(
            check_feed(source, "business_register.v1", *paths, catalogue(tmp_path))
        )


@pytest.mark.parametrize("adapter", ["invented-live", "Synthetic", " synthetic "])
def test_card_lists_only_for_the_synthetic_adapter(
    tmp_path: Path, adapter: str
) -> None:
    deps = _dependencies((MAIN_NUMBER,))
    paths = _files(tmp_path, (MAIN_NUMBER,))
    tables = {
        "legal_entity": [legal_entity()],
        "establishment": [establishment()],
        "establishment_activity": [activity()],
    }
    source = write_bundle(
        tmp_path / "feed", "business_register.v1", tables, adapter=adapter
    )
    report = check_feed(
        source, "business_register.v1", *paths, catalogue(tmp_path), deps
    )
    assert ("DAT-12", "MISSING_REGISTER_FILE") in _findings(report)


@pytest.mark.parametrize("existing", [False, True])
def test_card_lists_open_no_file(tmp_path: Path, monkeypatch, existing: bool) -> None:
    deps = _dependencies((KEY,))
    paths = (
        _files(tmp_path, ("INVENTED-OTHER",))
        if existing
        else (tmp_path / "absent-main", tmp_path / "absent-centre")
    )
    source = register_feed(
        tmp_path / "feed", establishment_rows=[establishment(registration_number=KEY)]
    )
    cell_file = catalogue(tmp_path)
    original = Path.open

    def open_checked(path, *args, **kwargs):
        assert path not in paths, "card lists must open neither register file"
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", open_checked)
    assert (
        check_feed(source, "business_register.v1", *paths, cell_file, deps).verdict
        == "pass"
    )
    absent = replace(deps, card_numbers=_cards(("INVENTED-OTHER",)))
    assert ("DAT-12", "REGISTRATION_ABSENT") in _findings(
        check_feed(source, "business_register.v1", *paths, cell_file, absent)
    )


@pytest.mark.parametrize(
    "fault", ["card-case", "dependency-case", "both-case", "text-egress"]
)
def test_release_keeps_the_exact_key(tmp_path: Path, fault: str) -> None:
    listed_key = KEY.upper() if fault != "text-egress" else KEY
    public_key = KEY.upper() if fault == "dependency-case" else KEY
    deps = ReleaseDependencies(
        register_numbers=frozenset({KEY.upper() if fault == "card-case" else KEY})
    )
    tables = {
        "pub_register_company": [{"registration_number": public_key}],
        "register_company_list": [
            {
                "registration_number": listed_key,
                "period": "2026-01",
                "employee_count": "4",
                "suppression_reason_code": "",
            }
        ],
    }
    if fault == "text-egress":
        tables["pub_place"] = [{"name_en": "invented prefix " + KEY + " suffix"}]
    source = write_release(tmp_path / "release", "protected", tables)
    findings = _findings(check_release(source, deps))
    assert (
        ("DAT-101", "REGISTER_CODE")
        if fault == "text-egress"
        else ("DAT-140", "REGISTRATION_ABSENT")
    ) in findings


def test_one_form() -> None:
    form = getattr(constants, "ROW_KEY", None)
    assert form is not None, "conformance must declare the exact card identity form"
    assert form.pattern == ROW_KEY.pattern


def test_no_key_in_text(tmp_path: Path) -> None:
    cards = _cards((KEY,))
    deps = FeedDependencies(card_numbers=cards)
    with pytest.raises(FrozenInstanceError):
        cards.commerce = frozenset()
    assert isinstance(cards.commerce, frozenset) and isinstance(cards.centre, frozenset)
    assert KEY not in str(cards) + repr(cards) + repr(deps)
    paths = _files(tmp_path, (KEY,))
    source = register_feed(
        tmp_path / "feed",
        establishment_rows=[establishment(registration_number=KEY.upper())],
    )
    report = check_feed(
        source, "business_register.v1", *paths, catalogue(tmp_path), deps
    )
    assert ("DAT-12", "REGISTRATION_ABSENT") in _findings(report)
    assert KEY not in report.text() and KEY.upper() not in report.text()


@given(st.text(alphabet="abcdefghijklmnop", min_size=20, max_size=20))
def test_generated_card_identity_preserves_spelling(body: str) -> None:
    function = getattr(identifiers, "registration_key", None)
    assert function is not None, "registration_key must preserve card identities"
    key = "ROW-" + body
    assert function(key) == key
    assert function(function(key)) == key
    tally = Tally()
    row = {"registration_number": key}
    feed._identifiers(tally, "establishment", 0, row, frozenset({key}), frozenset())
    assert not tally.entries()
    assert row["registration_number"] == key
