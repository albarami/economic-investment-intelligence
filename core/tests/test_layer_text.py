"""The shared published-text classifier keeps the product API and rules."""

import pytest
from pydantic import ValidationError


def test_aliases_and_rule_boundaries():
    from eii_core import layer_text
    from eii_product.api import public_layers

    for name in (
        "FDI_FIELDS",
        "_OPAQUE_PROBE",
        "_PUBLISHED_TEXT_WITHHELD_REASONS",
        "_key_published_text_refusal",
        "_published_text_quarantine",
        "_published_text_reason",
    ):
        assert getattr(layer_text, name) is getattr(public_layers, name)

    cases = (
        ("x" * 199 + "2", None),
        ("x" * 200 + "2", "published_text_length"),
        ("INVENTED-" + "1" * 7, None),
        ("INVENTED-" + "1" * 8, "published_text_identifier"),
        ("INVENTED-" + "1" * 9, None),
        ("INVENTED-" + "1" * 10, None),
        ("INVENTED-" + "1" * 11, "published_text_identifier"),
        ("INVENTED-" + "1" * 12, None),
        (" INVENTED 2", "published_text_form"),
        ("INVENTED 2 ", "published_text_form"),
        ("INVENTED ٢", "published_text_form"),
    )
    for value, expected in cases:
        assert layer_text._key_published_text_refusal(value) == expected
    with pytest.raises(ValidationError, match="published_text_character"):
        layer_text._key_published_text_refusal("2\u200d")
