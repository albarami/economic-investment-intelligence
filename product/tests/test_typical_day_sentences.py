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
ARABIC_BY_KEY = {
    "work_outside_private_sector": (
        "يُبقى الأشخاص الذين يعملون خارج القطاع الخاص في منطقة سكنهم خلال ساعات العمل. "
        "المصادر المنشورة المستخدمة هنا لا تحدد مواقع هذه الوظائف. "
        "لا تتضمن الأرقام أي رحلة من رحلاتهم إلى العمل أو منه. "
        "لذلك قد تبدو المناطق ذات المساكن الكثيرة ممتلئة أكثر مما ينبغي في ساعات العمل، "
        "والمناطق ذات الوظائف الكثيرة من هذا النوع فارغة أكثر مما ينبغي."
    ),
    "weekday_profile": (
        "يغطي نمط أيام الأسبوع من الأحد إلى الخميس. وهو لا يميّز مساء الخميس."
    ),
    "typical_day_season": "يوم معتاد من الموسم، لا من شهر واحد بعينه.",
}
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


def _holds_arabic_letter(text: str) -> bool:
    """Return True when text holds a letter of the Arabic script."""
    return any(
        unicodedata.category(character) == "Lo"
        and unicodedata.name(character, "").startswith("ARABIC")
        for character in text
    )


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
        assert arabic == ARABIC_BY_KEY[key], key
        assert _holds_arabic_letter(arabic), key
        assert all(
            unicodedata.category(character) not in NUMERAL_CATEGORIES
            for character in arabic
        ), key
