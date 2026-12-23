"""Exact typed, per-field projection quarantine for published text."""

from __future__ import annotations

import unicodedata

from pydantic import ValidationError

from eii_core.facts import Fact

FIELDS = (
    "pub_place.name",
    "pub_place_fsq.name",
    "gazetteer_landmark.name_en",
    "fdi_projects.description",
)
ARABIC_INDIC = frozenset(chr(point) for point in range(0x0660, 0x066A))
BIDI_MARKS = frozenset({"\u200e", "\u200f", "\u061c"})
TAB_OR_LINE_BREAK = frozenset({"\t", "\n", "\r"})
SOFT_HYPHEN = frozenset({"\u00ad"})
ADMITTED = {
    "pub_place.name": ARABIC_INDIC,
    "pub_place_fsq.name": ARABIC_INDIC | BIDI_MARKS,
    "gazetteer_landmark.name_en": TAB_OR_LINE_BREAK,
    "fdi_projects.description": SOFT_HYPHEN,
}


def _classifier():
    from eii_core import layer_text

    classifier = getattr(layer_text, "_published_text_quarantine", None)
    assert callable(classifier), "the exact typed quarantine classifier is missing"
    return classifier


def test_only_the_reviewed_members_are_positive_for_their_field():
    classifier = _classifier()
    for field, characters in ADMITTED.items():
        for character in sorted(characters):
            assert classifier(field, "SYN 2A" + character + "B") is True, (
                field,
                f"U+{ord(character):04X}",
            )
    assert classifier("pub_place.name", "SYN Place 2") is False
    assert classifier("pub_place.name", "SYN Place") is False


def test_every_unlisted_refusing_character_and_every_cross_field_class_stays_hard():
    classifier = _classifier()
    checked = 0
    for point in range(0x110000):
        if 0xD800 <= point <= 0xDFFF:
            continue
        character = chr(point)
        if not (
            (character.isdigit() and character not in "0123456789")
            or unicodedata.category(character) in {"Cc", "Cf", "Zl", "Zp"}
        ):
            continue
        for field in FIELDS:
            if character in ADMITTED[field]:
                continue
            assert classifier(field, "SYN 2A" + character + "B") is False, (
                field,
                f"U+{point:04X}",
            )
            checked += 1
    assert checked > 0


def test_mixed_classes_unknown_fields_and_other_refusals_are_not_quarantine():
    classifier = _classifier()
    assert classifier("pub_place_fsq.name", "SYN 2A\u0661\u200fB") is False
    assert classifier("pub_place.name", "SYN 2A\u200dB") is False
    assert classifier("INVENTED-unknown", "SYN 2A\u0661B") is False
    for value in (
        "x" * 200 + "2",
        " SYN 2",
        "SYN " + "1" * 8,
        "SYN \u0661",
        " SYN 2A\u0661B",
        "x" * 200 + "2\u0661",
        "SYN " + "1" * 8 + "\u0661",
    ):
        assert classifier("pub_place.name", value) is False


def test_projected_operation_failed_cannot_replace_the_exact_typed_tuple(monkeypatch):
    classifier = _classifier()
    text = "SYN 2A\u0661B"
    other = ValidationError.from_exception_data(
        "Fact",
        [
            {
                "type": "value_error",
                "loc": (),
                "input": text,
                "ctx": {"error": ValueError("published_status_invalid")},
            }
        ],
    )
    original = Fact.model_validate

    def raise_once(error):
        calls = 0

        def validate(*args):
            nonlocal calls
            calls += 1
            if calls == 1:
                raise error
            return original(*args)

        return validate

    monkeypatch.setattr(Fact, "model_validate", raise_once(other))
    assert classifier("pub_place.name", text) is False

    class InventedValueError(ValueError):
        pass

    subclassed = ValidationError.from_exception_data(
        "Fact",
        [
            {
                "type": "value_error",
                "loc": (),
                "input": text,
                "ctx": {"error": InventedValueError("published_text_character")},
            }
        ],
    )
    monkeypatch.setattr(Fact, "model_validate", raise_once(subclassed))
    assert classifier("pub_place.name", text) is False

    character_detail = {
        "type": "value_error",
        "loc": (),
        "input": text,
        "ctx": {"error": ValueError("published_text_character")},
    }
    for details in (
        [dict(character_detail, loc=("value",))],
        [dict(character_detail, type="string_type")],
        [character_detail, character_detail],
    ):
        malformed = ValidationError.from_exception_data("Fact", details)
        monkeypatch.setattr(Fact, "model_validate", raise_once(malformed))
        assert classifier("pub_place.name", text) is False

    no_character = ValidationError.from_exception_data(
        "Fact", [dict(character_detail, input="SYN 2")]
    )
    monkeypatch.setattr(Fact, "model_validate", raise_once(no_character))
    assert classifier("pub_place.name", "SYN 2") is False
