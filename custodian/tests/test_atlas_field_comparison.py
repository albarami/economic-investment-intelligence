"""Atlas field marks against L-3824; stored metadata only, no network."""

import hashlib
import re

import pytest
from custodian.tests.test_trade_publisher_readings import (
    FIELD_COMPARISON,
    anchor_present,
    check_stated_quotes,
    claim_map_rows,
    readings,
    stated_mark_parts,
)

FIELDS = (
    ("HS revision", "Observed", "a", 1),
    ("Country key (scheme and the Qatar row)", "Observed", "b", 2),
    (
        "Units of each released measure",
        "Observed; global_market_share no unit stated",
        "c",
        3,
    ),
    ("Missing coverage", "RECORDED AS NOT STATED", "d", 4),
)
GRAVITY_SHA256 = {
    "rows": "68d96bde033cc91bceaecd8cda94f165e368d65d6a0f2d0e80986df3702c442e",
    "items": "dca9f58c30e586dcb0285357e6b7f0a8fbad13a57668ef4328fa875b4d2cbab0",
    "bullets": "516f3acd4c4b87e58cce4ddac23b95ba1ade980098a7908c64bd05380d2aa0c5",
    "claims": "69f9356ecec40ec0ce05d9410a6a07ba6e1d644951af236f79412862a9745847",
    "result": "a153e0526a0ae496947fa38a4ddcdee11fae14fe6ce24596939500a640c61b39",
    "round7": "9e0611229d3aa837354ee241151ee0de5a6d063833d1ce726128a95702a89664",
}
SHARE = re.compile(r"(?<!\w)global_market_share(?!\w)")
UNIT = re.compile(r"(?<!\w)(?:USD|%|percent|dimensionless|ratio unit)(?!\w)")


def atlas_rows(document: str) -> tuple[tuple[str, str, str], ...]:
    """Return field, stated cell and state from Atlas's section 2 rows."""
    section = document.split("## 2. Field comparison", 1)[1].split("\n## ", 1)[0]
    return tuple(
        (cells[2], cells[3], cells[5])
        for line in section.splitlines()
        if line.startswith("| Atlas |")
        for cells in ([cell.strip() for cell in line.split("|")],)
    )


def atlas_items(document: str) -> tuple[str, ...]:
    """Only the numbered Atlas items in section 3."""
    section = document.split("## 3.", 1)[1].split("### Inferred detail found", 1)[0]
    return tuple(
        line for line in section.splitlines() if re.match(r"[5-8]\. Atlas,", line)
    )


def atlas_results(document: str) -> tuple[str, ...]:
    """Only Atlas's Result bullets."""
    section = document.split("## Result", 1)[1].split("\n## ", 1)[0]
    return tuple(line for line in section.splitlines() if line.startswith("- Atlas,"))


def check_atlas_quotes(text: str) -> None:
    """Reuse the round-7 quotation guard with all stored Atlas sentences."""
    sentences = tuple(
        sentence
        for page in readings()["sources"]["atlas_complexity"]["pages"]
        for sentence in page["sentences"]
    )
    check_stated_quotes(text, sentences)


def check_market_share_units(text: str) -> None:
    """Check period/line-delimited sentences, including inside quotations."""
    for sentence in re.split(r"[.!?\n]", text):
        if SHARE.search(sentence):
            assert not UNIT.search(sentence), "global_market_share unit stated"


def gravity_parts(document: str) -> dict[str, str]:
    """Select each frozen Gravity part without normalising its bytes."""
    field = document.split("## 2. Field comparison", 1)[1].split("\n## ", 1)[0]
    items = document.split("## 3.", 1)[1].split("### Inferred detail found", 1)[0]
    bullets = document.split("### Inferred detail found", 1)[1].split(
        "**Stated on another retained page", 1
    )[0]
    claims = document.split("## Claim map", 1)[1].split("\n## ", 1)[0]
    result = document.split("## Result", 1)[1].split("\n## ", 1)[0]
    return {
        "rows": "\n".join(
            line for line in field.splitlines() if line.startswith("| Gravity |")
        ),
        "items": "\n".join(line for line in items.splitlines() if "Gravity," in line),
        "bullets": "\n".join(
            line for line in bullets.splitlines() if line.startswith("- `gravity.yaml`")
        ),
        "claims": "\n".join(
            line
            for line in claims.splitlines()
            if line.startswith("| ")
            and any(token in line for token in ("gravity", "Gravity", "L-3627"))
        ),
        "result": "\n".join(
            line for line in result.splitlines() if line.startswith("- Gravity,")
        ),
        "round7": next(
            line for line in document.splitlines() if line.startswith("Round 7 ")
        ),
    }


def test_atlas_field_states_are_the_ruling_marks() -> None:
    rows = atlas_rows(FIELD_COMPARISON.read_text())
    assert len(rows) == 4
    assert tuple((field, state) for field, _stated, state in rows) == tuple(
        (field, state) for field, state, _letter, _section in FIELDS
    )


def test_atlas_marked_parts_name_their_ruling_letter() -> None:
    rows = atlas_rows(FIELD_COMPARISON.read_text())
    for (field, stated, _state), (expected, _mark, letter, _section) in zip(
        rows, FIELDS, strict=True
    ):
        assert field == expected
        assert "RETAINED" not in stated
        parts = stated_mark_parts(stated)
        assert parts, "Atlas stated cell lacks mark-led parts"
        for _mark, text in parts:
            assert f"L-3824 item 1 ({letter})" in text


def test_atlas_quotes_are_stored_sentences() -> None:
    document = FIELD_COMPARISON.read_text()
    items = atlas_items(document)
    assert len(items) == 4, "Atlas numbered readings missing"
    results = atlas_results(document)
    assert len(results) == 4
    for text in (
        *(stated for _field, stated, _state in atlas_rows(document)),
        *items,
        *results,
    ):
        check_atlas_quotes(text)


def test_atlas_quotes_refuse_unstored_description() -> None:
    units = atlas_rows(FIELD_COMPARISON.read_text())[2][1]
    check_atlas_quotes(units)
    with pytest.raises(AssertionError, match=r"^Global market share(?:\n|$)"):
        check_atlas_quotes(units + ' "Global market share"')


def test_atlas_global_market_share_has_no_unit() -> None:
    # All mentions in this record are Atlas mentions; includes the claim map and notes.
    check_market_share_units(FIELD_COMPARISON.read_text())


@pytest.mark.parametrize("unit", ["USD", "%", "percent", "dimensionless", "ratio unit"])
def test_atlas_market_share_refuses_each_unit(unit: str) -> None:
    units = atlas_rows(FIELD_COMPARISON.read_text())[2][1]
    check_market_share_units(units)
    with pytest.raises(
        AssertionError, match=r"^global_market_share unit stated(?:\n|$)"
    ):
        check_market_share_units(units + f" global_market_share in {unit}.")


@pytest.mark.parametrize(
    "unit",
    [
        "xUSD",
        "USDx",
        "x%",
        "%x",
        "xpercent",
        "percentx",
        "xdimensionless",
        "dimensionlessx",
        "xratio unit",
        "ratio unitx",
    ],
)
def test_atlas_unit_tokens_do_not_match_inside_words(unit: str) -> None:
    check_market_share_units(f"global_market_share in {unit}.")


@pytest.mark.parametrize("name", ["xglobal_market_share", "global_market_sharex"])
def test_atlas_measure_token_does_not_match_inside_words(name: str) -> None:
    check_market_share_units(f"{name} in USD.")


def test_atlas_observed_parts_cite_the_locator_section() -> None:
    document = FIELD_COMPARISON.read_text()
    for (_field, stated, _state), (_expected, _mark, _letter, section) in zip(
        atlas_rows(document), FIELDS, strict=True
    ):
        # Also pins the locator on the not-stated missing-coverage cell.
        assert anchor_present(stated, f"atlas_locators.md, section {section}")
        for mark, text in stated_mark_parts(stated):
            if mark == "Observed":
                assert anchor_present(text, f"atlas_locators.md, section {section}")
    observed = [
        line
        for _claim, kind, line in claim_map_rows(document)
        if kind == "Observed"
        and line not in gravity_parts(document)["claims"].splitlines()
    ]
    assert observed, "Atlas observed claim map missing"
    for line in observed:
        letters = re.findall(r"L-3824 item 1 \(([a-d])\)", line)
        assert len(letters) == 1
        section = "abcd".index(letters[0]) + 1
        assert anchor_present(line, f"atlas_locators.md, section {section}")


def test_gravity_parts_unchanged() -> None:
    parts = gravity_parts(FIELD_COMPARISON.read_text())
    assert {
        key: hashlib.sha256(text.encode()).hexdigest() for key, text in parts.items()
    } == GRAVITY_SHA256
