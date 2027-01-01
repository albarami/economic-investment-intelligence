"""The catalogue names the one event calendar that the movement figures use."""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

import yaml

from eii_product.assistant.catalogue.load import load_catalogue
from eii_product.assistant.catalogue.schema import Catalogue

ROOT = Path(__file__).resolve().parents[2]
SHIPPED = ROOT / "product" / "assistant" / "catalogue"
SOURCES = ROOT / "docs" / "04_PUBLIC_DATA_PACK.md"
REGISTRY = ROOT / "custodian" / "publicdata" / "sources.yaml"
MOVEMENT = ROOT / "custodian" / "src" / "eii_custodian" / "mobility"
KEY = "event_calendar_used"
ENGLISH = (
    "Dated events come from one calendar only, the Visit Qatar events calendar. "
    "It may not hold every event."
)
ARABIC = (
    "تؤخذ الفعاليات المؤرخة من تقويم واحد فقط، هو تقويم فعاليات Visit Qatar. "
    "وقد لا يضم هذا التقويم كل الفعاليات."
)


def _registered_name() -> str:
    """Return the name of the first calendar in the table of the public sources."""
    row = re.compile(
        r"^\| `events_visit_qatar` \| ([^|]+) \| Dated event", re.MULTILINE
    )
    found = row.findall(SOURCES.read_text(encoding="utf-8"))
    assert len(found) == 1, found
    return str(found[0])


def test_the_sentence_names_the_registered_calendar_in_both_languages() -> None:
    """Decision 0255 item 6: the screen names the calendar that it used."""
    loaded = load_catalogue(SHIPPED)
    assert isinstance(loaded, Catalogue), loaded
    fragment = loaded.find_fragment(KEY)
    assert fragment is not None
    assert fragment.kind == "headline"
    fields = dict(fragment.fields)
    assert fields["template_en"] == ENGLISH
    assert fields["template_ar"] == ARABIC
    assert f"the {_registered_name()}." in ENGLISH
    assert "Visit Qatar" in ARABIC
    for text in (ENGLISH, ARABIC):
        assert not any(unicodedata.category(character)[0] == "N" for character in text)


def test_the_movement_program_names_no_other_event_calendar() -> None:
    """The sentence says one calendar only; a second one in use turns this red."""
    rows = yaml.safe_load(REGISTRY.read_text(encoding="utf-8"))["sources"]
    calendars = {
        row["source_id"]
        for row in rows
        if row.get("refetch", {}).get("family") == "event_pages"
    }
    assert len(calendars) > 1, calendars
    words = {
        word
        for path in MOVEMENT.rglob("*.py")
        for word in re.findall(r"\w+", path.read_text(encoding="utf-8"))
    }
    assert words & calendars == {"events_visit_qatar"}
