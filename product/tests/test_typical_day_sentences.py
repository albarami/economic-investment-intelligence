"""Decision 0298 item 4 sentences stay in the catalogue, English and Arabic."""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from eii_product.assistant.catalogue.load import load_catalogue
from eii_product.assistant.catalogue.schema import Catalogue

ROOT = Path(__file__).resolve().parents[2]
DECISION = (
    ROOT / "docs" / "decisions" / "0298-the-typical-day-of-the-first-presence-run.md"
)
SHIPPED = ROOT / "product" / "assistant" / "catalogue"
KEYS = (
    "work_outside_private_sector",
    "weekday_profile",
    "typical_day_season",
)
ARABIC_LETTER = re.compile(r"[\u0600-\u06FF]")
NUMERAL_CATEGORIES = frozenset({"Nd", "Nl", "No"})
ITEM4_START = "4. **The limits are said where the figures stand.**"
QUOTED_SENTENCE = re.compile(r'^\s+- "([^"]+)"\s*$', re.MULTILINE)


def _decision_sentences() -> tuple[str, str, str]:
    """Return the three English sentences of decision 0298 item 4."""
    text = DECISION.read_text(encoding="utf-8")
    start = text.index(ITEM4_START)
    end = text.index("\n5. ", start)
    found = QUOTED_SENTENCE.findall(text[start:end])
    assert len(found) == 3, found
    return found[0], found[1], found[2]


def test_typical_day_sentences_match_the_decision() -> None:
    """The catalogue holds the three item-4 sentences, with Arabic drafts."""
    sentences = _decision_sentences()
    loaded = load_catalogue(SHIPPED)
    assert isinstance(loaded, Catalogue), loaded
    for key, english in zip(KEYS, sentences, strict=True):
        fragment = loaded.find_fragment(key)
        assert fragment is not None, key
        assert fragment.kind == "headline", key
        fields = dict(fragment.fields)
        assert fields["template_en"] == english, key
        arabic = fields["template_ar"]
        assert arabic.strip(), key
        assert ARABIC_LETTER.search(arabic) is not None, key
        assert all(
            unicodedata.category(character) not in NUMERAL_CATEGORIES
            for character in arabic
        ), key
