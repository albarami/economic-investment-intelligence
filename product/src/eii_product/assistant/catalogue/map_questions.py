"""Load the closed map-question list, or the first refusal."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from eii_core.text import normalise
from eii_product.api.public_layers import PUBLIC_LAYER_KEYS
from eii_product.assistant.catalogue.entries import _string_key_mapping
from eii_product.assistant.catalogue.load import _read
from eii_product.assistant.catalogue.scan import find_numeral
from eii_product.assistant.catalogue.schema import FILE_VERSION, KEY, Refusal

FILE_NAME = "map_questions.yaml"
STATES = frozenset({"served", "not_yet", "not_offered"})
VIEWS = frozenset(
    {
        "ring",
        "drive",
        "route",
        "municipalities",
        "candidates",
        "district",
        "calm",
        "places",
        "districts",
        "zones",
        "country",
        "world",
        "twoplaces",
        "parcels",
        "asbefore",
        "signals",
    }
)
PARTS = frozenset(
    {
        "hours",
        "place",
        "bands",
        "ranking",
        "signals",
        "ages",
        "criteria",
        "list",
        "ownfile",
        "tenders",
        "events",
        "prices",
        "quarters",
        "months",
        "ratio",
        "years",
        "density",
        "profile",
        "steps",
        "pay",
        "parts",
        "origins",
        "shares",
        "table",
        "overlap",
        "nexttest",
        "export",
        "sources",
        "screen",
        "forecast",
        "scenario",
        "missing",
        "refuse",
    }
)
NEEDS = frozenset({"place", "activity"})
READS = frozenset(
    {
        "people_by_hour",
        "drive_time",
        "residents_in_drive",
        "trips_by_origin",
        "pay_and_homes",
        "age_by_area",
        "company_register",
        "own_file",
        "tenders",
        "awards",
        "events",
        "not_connected",
        "needs_subject",
        "needs_answer",
        "method",
        "not_held",
        "not_joined",
        "verdict",
        "withheld",
    }
)
# The closed tools whose card has its own answer on the page.
TOOL_READS = frozenset(
    {
        "tool:business_size_sheet",
        "tool:hotel_sheet",
        "tool:imports_sheet",
        "tool:licence_changes",
        "tool:licence_table",
        "tool:listed_near",
        "tool:pay_sheet",
        "tool:residents_sheet",
        "tool:transit_sheet",
        "tool:visits_sheet",
    }
)
LAYER_READS = frozenset(f"layer:{key}" for key in PUBLIC_LAYER_KEYS)
QUESTION_FIELDS = frozenset(
    {
        "question_key",
        "state",
        "read",
        "view",
        "part",
        "needs",
        "next_keys",
        "text_en",
        "text_ar",
        "wordings_en",
        "wordings_ar",
    }
)
TOP_FIELDS = frozenset({"version", "sentences", "values", "questions", "openings"})
OPENING_FIELDS = frozenset({"group", "question_key", "text_en", "text_ar"})
OPENING_GROUPS = frozenset(
    {
        "shop",
        "hotels",
        "factory",
        "market",
        "branch",
        "selling",
        "transport",
        "healthcare",
        "education",
        "property",
        "banking",
        "investing",
        "client",
        "jobs",
        "advertising",
    }
)
SENTENCE_FIELDS = frozenset({"sentence_en", "sentence_ar"})
VALUE_KINDS = ("business", "stage", "municipality", "when", "place")
VALUE_FIELDS = frozenset({"words_en", "words_ar"})
MAX_WORDING_WORDS = 5
_LAYERS = frozenset(PUBLIC_LAYER_KEYS)


@dataclass(frozen=True)
class Sentence:
    """The reviewed sentence of one unserved read."""

    sentence_en: str
    sentence_ar: str


@dataclass(frozen=True)
class ClosedValue:
    """One closed value and the words that name it."""

    key: str
    words_en: tuple[str, ...]
    words_ar: tuple[str, ...]


@dataclass(frozen=True)
class ClosedValues:
    """The closed value kinds of the list."""

    business: tuple[ClosedValue, ...]
    stage: tuple[ClosedValue, ...]
    municipality: tuple[ClosedValue, ...]
    when: tuple[ClosedValue, ...]
    place: tuple[ClosedValue, ...]


@dataclass(frozen=True)
class MapQuestion:
    """One row of the closed list."""

    question_key: str
    state: str
    read: str
    view: str
    part: str
    needs: tuple[str, ...]
    next_keys: tuple[str, ...]
    text_en: str
    text_ar: str
    wordings_en: tuple[str, ...]
    wordings_ar: tuple[str, ...]


@dataclass(frozen=True)
class Opening:
    """How one group of visitors is offered a question that is served today."""

    group: str
    question_key: str
    text_en: str
    text_ar: str


@dataclass(frozen=True)
class MapQuestions:
    """The fifth catalogue file, outside catalogue_version."""

    version: int
    sentences: dict[str, Sentence]
    values: ClosedValues
    questions: tuple[MapQuestion, ...]
    openings: tuple[Opening, ...]


def load_map_questions(folder: Path) -> MapQuestions | Refusal:
    """Load the map-question list, or the first refusal."""
    path = folder / FILE_NAME
    if not path.is_file():
        return Refusal("MISSING_PROPERTY", FILE_NAME)
    document = _read(path, FILE_NAME)
    if isinstance(document, Refusal):
        return document
    top = _exact(document, TOP_FIELDS, FILE_NAME)
    if top is not None:
        return top
    version = document["version"]
    if type(version) is not int or version != FILE_VERSION:
        return Refusal("FILE_VERSION", f"{FILE_NAME}.version")
    sentences = _sentences(document["sentences"])
    if isinstance(sentences, Refusal):
        return sentences
    values = _values(document["values"])
    if isinstance(values, Refusal):
        return values
    questions = _questions(document["questions"], sentences)
    if isinstance(questions, Refusal):
        return questions
    shared = _shared_wordings(questions, values)
    if shared is not None:
        return shared
    openings = _openings(document["openings"], questions)
    if isinstance(openings, Refusal):
        return openings
    return MapQuestions(version, sentences, values, questions, openings)


def _exact(row: dict[str, object], fields: frozenset[str], path: str) -> Refusal | None:
    unknown = [key for key in row if key not in fields]
    if unknown:
        return Refusal("UNKNOWN_PROPERTY", f"{path}.{unknown[0]}")
    missing = [key for key in sorted(fields) if key not in row]
    if missing:
        return Refusal("MISSING_PROPERTY", f"{path}.{missing[0]}")
    return None


def _sentences(value: object) -> dict[str, Sentence] | Refusal:
    mapping = _string_key_mapping(value, f"{FILE_NAME}.sentences")
    if isinstance(mapping, Refusal):
        return mapping
    sentences: dict[str, Sentence] = {}
    for key, item in mapping.items():
        path = f"{FILE_NAME}.sentences.{key}"
        row = _string_key_mapping(item, path)
        if isinstance(row, Refusal):
            return row
        refusal = _exact(row, SENTENCE_FIELDS, path)
        if refusal is not None:
            return refusal
        english = _plain(row["sentence_en"], f"{path}.sentence_en")
        if isinstance(english, Refusal):
            return english
        arabic = _plain(row["sentence_ar"], f"{path}.sentence_ar")
        if isinstance(arabic, Refusal):
            return arabic
        sentences[key] = Sentence(english, arabic)
    return sentences


def _values(value: object) -> ClosedValues | Refusal:
    mapping = _string_key_mapping(value, f"{FILE_NAME}.values")
    if isinstance(mapping, Refusal):
        return mapping
    refusal = _exact(mapping, frozenset(VALUE_KINDS), f"{FILE_NAME}.values")
    if refusal is not None:
        return refusal
    built: dict[str, tuple[ClosedValue, ...]] = {}
    for kind in VALUE_KINDS:
        items = _value_kind(mapping[kind], f"{FILE_NAME}.values.{kind}")
        if isinstance(items, Refusal):
            return items
        built[kind] = items
    return ClosedValues(
        built["business"],
        built["stage"],
        built["municipality"],
        built["when"],
        built["place"],
    )


def _value_kind(value: object, path: str) -> tuple[ClosedValue, ...] | Refusal:
    mapping = _string_key_mapping(value, path)
    if isinstance(mapping, Refusal):
        return mapping
    items: list[ClosedValue] = []
    for key, item in mapping.items():
        item_path = f"{path}.{key}"
        if KEY.fullmatch(key) is None:
            return Refusal("KEY_SHAPE", item_path)
        row = _string_key_mapping(item, item_path)
        if isinstance(row, Refusal):
            return row
        refusal = _exact(row, VALUE_FIELDS, item_path)
        if refusal is not None:
            return refusal
        english = _wordings(row["words_en"], f"{item_path}.words_en")
        if isinstance(english, Refusal):
            return english
        arabic = _wordings(row["words_ar"], f"{item_path}.words_ar")
        if isinstance(arabic, Refusal):
            return arabic
        items.append(ClosedValue(key, english, arabic))
    return tuple(items)


def _questions(
    value: object, sentences: dict[str, Sentence]
) -> tuple[MapQuestion, ...] | Refusal:
    if not isinstance(value, list):
        return Refusal("NOT_MAPPING", f"{FILE_NAME}.questions")
    rows: list[MapQuestion] = []
    seen: set[str] = set()
    for index, item in enumerate(value):
        path = f"{FILE_NAME}.questions[{index}]"
        row = _string_key_mapping(item, path)
        if isinstance(row, Refusal):
            return row
        built = _question(row, path, sentences, seen)
        if isinstance(built, Refusal):
            return built
        seen.add(built.question_key)
        rows.append(built)
    keys = {row.question_key: row for row in rows}
    served = {row.question_key for row in rows if row.state == "served"}
    for question in rows:
        refusal = _next_keys(question, keys, served)
        if refusal is not None:
            return refusal
    return tuple(rows)


def _question(
    row: dict[str, object],
    path: str,
    sentences: dict[str, Sentence],
    seen: set[str],
) -> MapQuestion | Refusal:
    refusal = _exact(row, QUESTION_FIELDS, path)
    if refusal is not None:
        return refusal
    key = row["question_key"]
    if not isinstance(key, str) or KEY.fullmatch(key) is None:
        return Refusal("KEY_SHAPE", f"{path}.question_key")
    if key in seen:
        return Refusal("DUPLICATE_KEY", f"{path}.question_key")
    state = row["state"]
    if not isinstance(state, str) or state not in STATES:
        return Refusal("UNKNOWN_STATE", f"{path}.state")
    view = row["view"]
    if not isinstance(view, str) or view not in VIEWS:
        return Refusal("UNKNOWN_VIEW", f"{path}.view")
    part = row["part"]
    if not isinstance(part, str) or part not in PARTS:
        return Refusal("UNKNOWN_PART", f"{path}.part")
    needs = _needs(row["needs"], f"{path}.needs")
    if isinstance(needs, Refusal):
        return needs
    read = row["read"]
    if not isinstance(read, str):
        return Refusal("UNKNOWN_READ", f"{path}.read")
    read_refusal = _read_ok(read, state, sentences, path)
    if read_refusal is not None:
        return read_refusal
    next_keys = _key_list(row["next_keys"], f"{path}.next_keys")
    if isinstance(next_keys, Refusal):
        return next_keys
    text_en = _plain(row["text_en"], f"{path}.text_en")
    if isinstance(text_en, Refusal):
        return text_en
    text_ar = _plain(row["text_ar"], f"{path}.text_ar")
    if isinstance(text_ar, Refusal):
        return text_ar
    wordings_en = _wordings(row["wordings_en"], f"{path}.wordings_en")
    if isinstance(wordings_en, Refusal):
        return wordings_en
    wordings_ar = _wordings(row["wordings_ar"], f"{path}.wordings_ar")
    if isinstance(wordings_ar, Refusal):
        return wordings_ar
    return MapQuestion(
        key,
        state,
        read,
        view,
        part,
        needs,
        next_keys,
        text_en,
        text_ar,
        wordings_en,
        wordings_ar,
    )


def _read_ok(
    read: str, state: str, sentences: dict[str, Sentence], path: str
) -> Refusal | None:
    if read.startswith("layer:"):
        layer = read.removeprefix("layer:")
        if layer not in _LAYERS:
            return Refusal("UNKNOWN_LAYER", f"{path}.read")
        if state != "served":
            return Refusal("SERVED_READ", f"{path}.read")
        return None
    if read in TOOL_READS:
        return None if state == "served" else Refusal("SERVED_READ", f"{path}.read")
    if read not in READS:
        return Refusal("UNKNOWN_READ", f"{path}.read")
    if state == "served":
        return Refusal("SERVED_READ", f"{path}.read")
    if read not in sentences:
        return Refusal("READ_SENTENCE", f"{path}.read")
    return None


def _next_keys(
    row: MapQuestion, keys: dict[str, MapQuestion], served: set[str]
) -> Refusal | None:
    path = f"{FILE_NAME}.{row.question_key}.next_keys"
    for item in row.next_keys:
        if item == row.question_key:
            return Refusal("NEXT_SELF", path)
        if item not in keys:
            return Refusal("UNKNOWN_NEXT", path)
    if row.state != "served" and not any(item in served for item in row.next_keys):
        return Refusal("NEXT_UNSERVED", path)
    return None


def _openings(
    value: object, questions: tuple[MapQuestion, ...]
) -> tuple[Opening, ...] | Refusal:
    if not isinstance(value, list):
        return Refusal("NOT_MAPPING", f"{FILE_NAME}.openings")
    served = {row.question_key for row in questions if row.state == "served"}
    items: list[Opening] = []
    seen: set[str] = set()
    for index, item in enumerate(value):
        path = f"{FILE_NAME}.openings[{index}]"
        row = _string_key_mapping(item, path)
        if isinstance(row, Refusal):
            return row
        refusal = _exact(row, OPENING_FIELDS, path)
        if refusal is not None:
            return refusal
        group = row["group"]
        if not isinstance(group, str) or group not in OPENING_GROUPS:
            return Refusal("UNKNOWN_GROUP", f"{path}.group")
        if group in seen:
            return Refusal("DUPLICATE_KEY", f"{path}.group")
        seen.add(group)
        key = row["question_key"]
        if not isinstance(key, str) or key not in served:
            return Refusal("OPENING_UNSERVED", f"{path}.question_key")
        english = _plain(row["text_en"], f"{path}.text_en")
        if isinstance(english, Refusal):
            return english
        arabic = _plain(row["text_ar"], f"{path}.text_ar")
        if isinstance(arabic, Refusal):
            return arabic
        items.append(Opening(group, key, english, arabic))
    return tuple(items)


def _needs(value: object, path: str) -> tuple[str, ...] | Refusal:
    if not isinstance(value, list):
        return Refusal("CATALOGUE_VALUE", path)
    items: list[str] = []
    for index, item in enumerate(value):
        if not isinstance(item, str) or item not in NEEDS:
            return Refusal("UNKNOWN_NEED", f"{path}[{index}]")
        items.append(item)
    return tuple(items)


def _key_list(value: object, path: str) -> tuple[str, ...] | Refusal:
    if not isinstance(value, list) or not value:
        return Refusal("MISSING_PROPERTY", path)
    items: list[str] = []
    for index, item in enumerate(value):
        if not isinstance(item, str) or KEY.fullmatch(item) is None:
            return Refusal("KEY_SHAPE", f"{path}[{index}]")
        items.append(item)
    return tuple(items)


def _plain(value: object, path: str) -> str | Refusal:
    if not isinstance(value, str) or value == "":
        return Refusal("MISSING_LANGUAGE", path)
    if find_numeral(value) is not None:
        return Refusal("TEMPLATE_NUMERAL", path)
    return value


def _wordings(value: object, path: str) -> tuple[str, ...] | Refusal:
    if not isinstance(value, list) or not value:
        return Refusal("MISSING_LANGUAGE", path)
    items: list[str] = []
    for index, item in enumerate(value):
        text = _plain(item, f"{path}[{index}]")
        if isinstance(text, Refusal):
            return text
        if len(text.split()) > MAX_WORDING_WORDS:
            return Refusal("WORDING_LENGTH", f"{path}[{index}]")
        items.append(text)
    return tuple(items)


def _shared_wordings(
    questions: tuple[MapQuestion, ...], values: ClosedValues
) -> Refusal | None:
    seen: dict[str, str] = {}
    for row in questions:
        for wording in (*row.wordings_en, *row.wordings_ar):
            folded = normalise(wording)
            owner = seen.get(folded)
            if owner is not None and owner != row.question_key:
                return Refusal("WORDING_SHARED", row.question_key)
            seen[folded] = row.question_key
    value_seen: dict[str, str] = {}
    for kind in VALUE_KINDS:
        group = getattr(values, kind)
        for item in group:
            for wording in (*item.words_en, *item.words_ar):
                folded = normalise(wording)
                owner = value_seen.get(folded)
                label = f"{kind}.{item.key}"
                if owner is not None and owner != label:
                    return Refusal("WORDING_SHARED", label)
                value_seen[folded] = label
    return None
