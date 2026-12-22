"""The published-text helper asks the original refusal before quarantine."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from eii_core import layer_text


def test_reviewed_character_without_a_decimal_digit_is_neither_refusal_nor_quarantine():
    helper = layer_text._key_published_text_refusal_or_quarantine
    assert helper("fdi_projects.description", "SYN Desc\u00ad") == (None, False)
    assert helper("pub_place_fsq.name", "SYN Place\u200f") == (None, False)


def test_reviewed_decimal_case_is_quarantine():
    helper = layer_text._key_published_text_refusal_or_quarantine
    assert helper("pub_place.name", "SYN Place 2A\u0661B") == (None, True)


def _refusal_payload(error: ValidationError) -> list[tuple[object, ...]]:
    payload: list[tuple[object, ...]] = []
    for detail in error.errors(include_input=False):
        inner = detail.get("ctx", {}).get("error")
        payload.append(
            (
                detail.get("type"),
                detail.get("loc"),
                detail.get("msg"),
                type(inner),
                inner.args if isinstance(inner, BaseException) else None,
            )
        )
    return payload


def test_unreviewed_refusing_text_reraises_the_same_validation_error():
    text = "SYN Place 2A\u200dB"
    with pytest.raises(ValidationError, match="published_text_character") as direct:
        layer_text._key_published_text_refusal(text)
    with pytest.raises(ValidationError, match="published_text_character") as caught:
        layer_text._key_published_text_refusal_or_quarantine("pub_place.name", text)
    assert type(caught.value) is type(direct.value)
    assert _refusal_payload(caught.value) == _refusal_payload(direct.value)
