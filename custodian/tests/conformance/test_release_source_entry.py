"""A source entry names its publisher, its title and its licence basis (decision 0301)."""

import hashlib
import itertools
import json
from pathlib import Path

import public_release_fixture
import pytest
from builders import write_release
from release_builders import _registry_row, manifest_schema_errors, restate_manifest
from test_fifth_specimen import COMPANY_A, COMPANY_B, _protected_tables

from eii_core.source_chain import (
    SOURCE_KEYS,
    ChainTable,
    SourceChainRefusal,
    require_public_chain,
)
from eii_custodian.conformance import release_bind
from eii_custodian.conformance.contract_compare import compare
from eii_custodian.conformance.locate import repository_root
from eii_custodian.conformance.models import ReleaseDependencies
from eii_custodian.conformance.release import check_release
from eii_custodian.conformance.release_bind import bind_manifest
from eii_custodian.conformance.release_pass import source_identity
from eii_custodian.conformance.report import Report
from eii_custodian.conformance.schema_check import document_errors, load_json_schema
from eii_custodian.conformance.tally import Tally
from eii_custodian.release import public_only

# The five names of document 03 before decision 0301. The schema requires these.
FIVE = ("source_id", "url", "licence", "retrieved_on", "sha256")
# The three names that decision 0301 adds. Only these may be null.
THREE = ("publisher", "title", "licence_basis")
PUBLIC_KINDS = ("public_dataset", "public_document", "reviewed_config")
GENERATED_KINDS = ("synthetic_feed", "simulation_output")
PUBLIC, SYNTHETIC, SIMULATED = "src-stand-in", "src-synthetic", "src-simulated"
ABSENT = "src-absent"
ROWS = (
    {"source_id": PUBLIC, "kind": "public_dataset"},
    {"source_id": SYNTHETIC, "kind": "synthetic_feed"},
    {"source_id": SIMULATED, "kind": "simulation_output"},
)
SOURCE_WORDS = frozenset({"SOURCE_ITEM", "SOURCE_SHA", "SOURCE_DATE"})
DEPS = ReleaseDependencies(register_numbers=frozenset({COMPANY_A, COMPANY_B}))
SCHEMA_PATH = "contracts/release.v1/manifest.schema.json"
TITLE = "INVENTED-title-that-no-report-may-show"
VALID = {
    "licence": "INVENTED-licence",
    "licence_basis": "INVENTED-basis",
    "publisher": "INVENTED-publisher",
    "retrieved_on": "2026-01-15",
    "sha256": "ab" * 32,
    "source_id": PUBLIC,
    "title": TITLE,
    "url": "https://example.invalid/stand-in",
}


def _entry(source_id: str = PUBLIC, **changes: object) -> dict[str, object]:
    return {**VALID, "source_id": source_id, **changes}


def _without(name: str, source_id: str = PUBLIC) -> dict[str, object]:
    return {key: value for key, value in _entry(source_id).items() if key != name}


def _words(
    entry: object, kind: str = "protected", rows: tuple[dict[str, str], ...] = ROWS
) -> set[str]:
    """The words of the manifest bind and of the source identity for one entry."""
    document: dict[str, object] = {"sources": [entry]}
    tally = Tally()
    bind_manifest(document, kind, tally, rows)
    source_identity(document, tally)
    return {item.reason for item in tally.entries()} & SOURCE_WORDS


def _item_schema() -> dict[str, object]:
    schema = load_json_schema("release.v1", "manifest")
    item = schema["properties"]["sources"]["items"]
    assert isinstance(item, dict)
    return item


def _schema_errors(entry: dict[str, object]) -> tuple[str, ...]:
    return document_errors(_item_schema(), entry)


def _refused(
    entry: dict[str, object],
    kind: str = "protected",
    rows: tuple[dict[str, str], ...] = ROWS,
) -> bool:
    """The whole answer of the check for one entry: its words and its schema."""
    return bool(_words(entry, kind, rows)) or bool(_schema_errors(entry))


def _chain_refused(entry: dict[str, object]) -> bool:
    """The answer of the source chain in core for the entry alone.

    The registry row is complete and the lineage table is present, so
    ``source_link_incomplete`` can only name the entry.
    """
    row = {**VALID, "source_id": entry.get("source_id") or PUBLIC}
    tables = (ChainTable("source_registry", (row,)), ChainTable("fact_lineage", ()))
    try:
        require_public_chain((entry,), tables)
    except SourceChainRefusal as refusal:
        return refusal.reason == "source_link_incomplete"
    return False


def _reasons(report: Report) -> set[str]:
    return {entry.reason for entry in report.entries}


def _generated_row(source_id: str, kind: str) -> dict[str, str]:
    """A registry row of a source that nobody published (document 03, section 7.3)."""
    return {**_registry_row(source_id), "kind": kind, "url": "", "licence_basis": ""}


@pytest.fixture(scope="module")
def specimen(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """One protected specimen whose registry holds a row of each generated kind."""
    tables = _protected_tables()
    tables["source_registry"] = [
        _generated_row(SYNTHETIC, "synthetic_feed"),
        _generated_row(SIMULATED, "simulation_output"),
    ]
    return write_release(
        tmp_path_factory.mktemp("specimen") / "release",
        "protected",
        tables,
        window_period="2026-01/2026-02",
        complete=True,
    )


def _specimen_reasons(specimen: Path, *entries: dict[str, object]) -> set[str]:
    restate_manifest(specimen, sources=list(entries))
    return _reasons(check_release(specimen, DEPS))


def test_the_check_and_the_chain_hold_the_same_eight_names() -> None:
    assert frozenset(SOURCE_KEYS) == release_bind._SOURCE_KEYS
    assert set(SOURCE_KEYS) == set(FIVE) | set(THREE)
    assert len(SOURCE_KEYS) == len(set(SOURCE_KEYS)) == 8


def test_t2_a_release_of_the_writer_has_no_finding_on_its_sources(
    tmp_path: Path,
) -> None:
    public_only.write_public_only(
        tmp_path,
        public_release_fixture._scalars(),
        public_release_fixture._manifest_sources(),
        public_release_fixture.fixture_tables(),
    )
    path = tmp_path / "manifest.json"
    before = path.read_bytes()
    document = json.loads(before)
    sources = document["sources"]
    assert [set(entry) for entry in sources] == [set(SOURCE_KEYS)]
    report = check_release(tmp_path)
    found = {(entry.rule_id, entry.reason) for entry in report.entries}
    print("writer release findings:", sorted(found))
    print("writer manifest schema errors:", manifest_schema_errors(document))
    print("writer manifest sha256:", hashlib.sha256(before).hexdigest())
    assert {pair for pair in found if pair[1] in SOURCE_WORDS} == set()
    assert [_schema_errors(entry) for entry in sources] == [()]
    # Result 7: the check reads, and the identity of the writer stands.
    assert path.read_bytes() == before
    assert ("DAT-80", "RELEASE_ID_MISMATCH") not in found
    assert release_bind.release_id_of(document) == document["release_id"]
    # The rule of the base, on the same entries, with the five names of the base.
    base = Tally()
    release_bind._object_items(sources, frozenset(FIVE), "SOURCE_ITEM", base)
    assert [(item.rule_id, item.reason) for item in base.entries()] == [
        ("DAT-80", "SOURCE_ITEM")
    ]


@pytest.mark.parametrize("source_id", [PUBLIC, SYNTHETIC, SIMULATED, ABSENT])
def test_t3_an_entry_with_the_eight_names_stands(source_id: str) -> None:
    assert _words(_entry(source_id)) == set()


@pytest.mark.parametrize("source_id", [PUBLIC, SYNTHETIC, SIMULATED])
@pytest.mark.parametrize("name", SOURCE_KEYS)
def test_t3_each_name_left_out_is_refused(name: str, source_id: str) -> None:
    assert "SOURCE_ITEM" in _words(_without(name, source_id))


def _old(source_id: str = PUBLIC, **changes: object) -> dict[str, object]:
    """An entry in the form of the contract before decision 0301."""
    return {**{name: _entry(source_id)[name] for name in FIVE}, **changes}


@pytest.mark.parametrize("kind", ["protected", "public_only"])
@pytest.mark.parametrize("source_id", [PUBLIC, SYNTHETIC, SIMULATED, ABSENT])
def test_t7_an_entry_that_was_valid_before_stays_valid(
    kind: str, source_id: str
) -> None:
    assert _words(_old(source_id), kind) == set()
    assert _schema_errors(_old(source_id)) == ()


def test_t7_only_the_two_whole_forms_stand() -> None:
    """All 256 choices of the eight names, for both kinds of release."""
    for kind in ("protected", "public_only"):
        standing = [
            set(names)
            for size in range(len(SOURCE_KEYS) + 1)
            for names in itertools.combinations(SOURCE_KEYS, size)
            if "SOURCE_ITEM" not in _words({name: VALID[name] for name in names}, kind)
        ]
        assert standing == [set(FIVE), set(SOURCE_KEYS)], kind


def test_t7_a_sixth_name_beside_the_five_is_refused() -> None:
    for name in (*THREE, "ninth"):
        assert _words(_old(**{name: "INVENTED"})) == {"SOURCE_ITEM"}, name


def test_t7_the_two_forms_do_not_stand_in_one_release() -> None:
    def words(*entries: dict[str, object]) -> set[str]:
        tally = Tally()
        bind_manifest({"sources": list(entries)}, "protected", tally, ROWS)
        return {item.reason for item in tally.entries()} & SOURCE_WORDS

    assert words(_old(), _old(SYNTHETIC)) == set()
    assert words(_entry(), _entry(SYNTHETIC)) == set()
    assert words(_entry(), _old(SYNTHETIC)) == {"SOURCE_ITEM"}
    assert words(_old(), _entry(SYNTHETIC)) == {"SOURCE_ITEM"}


def test_t7_the_date_and_the_hash_of_an_old_entry_are_still_checked() -> None:
    assert _words(_old(retrieved_on="2026-02-30")) == {"SOURCE_DATE"}
    assert _words(_old(sha256="ab")) == {"SOURCE_SHA"}


def test_t7_loading_and_publishing_refuse_the_old_form(tmp_path: Path) -> None:
    """Both ask the source chain, which needs the eight names."""
    assert _chain_refused(_old())
    assert not _chain_refused(_entry())
    sources = [
        {name: entry[name] for name in FIVE}
        for entry in public_release_fixture._manifest_sources()
    ]
    with pytest.raises(public_only.WriterRefusal, match=r"^source_link_incomplete$"):
        public_only.write_public_only(
            tmp_path,
            public_release_fixture._scalars(),
            sources,
            public_release_fixture.fixture_tables(),
        )
    assert not (tmp_path / "manifest.json").exists()


def test_t7_whole_check_takes_an_old_release_of_each_kind(
    specimen: Path, tmp_path: Path
) -> None:
    assert _specimen_reasons(specimen, _old(), _old(SYNTHETIC)) == set()
    assert _specimen_reasons(specimen, _entry(), _old(SYNTHETIC)) == {"SOURCE_ITEM"}
    release = write_release(
        tmp_path / "public",
        "public_only",
        {"source_registry": [_generated_row(SYNTHETIC, "synthetic_feed")]},
        complete=True,
    )
    restate_manifest(release, sources=[_entry()])
    before = _reasons(check_release(release, DEPS))
    restate_manifest(release, sources=[_old()])
    assert _reasons(check_release(release, DEPS)) == before
    assert "SOURCE_ITEM" not in before


@pytest.mark.parametrize("source_id", [PUBLIC, SYNTHETIC, SIMULATED])
def test_t3_a_ninth_name_is_refused(source_id: str) -> None:
    assert "SOURCE_ITEM" in _words(_entry(source_id, ninth="INVENTED-ninth"))
    assert "SOURCE_ITEM" in _words(_entry(source_id, kind="synthetic_feed"))


@pytest.mark.parametrize("name", THREE)
def test_t3_whole_check_refuses_a_left_out_name_and_a_ninth(
    specimen: Path, name: str
) -> None:
    assert _specimen_reasons(specimen, _entry()) == set()
    # The schema does not require the three names. Only the check refuses.
    assert _specimen_reasons(specimen, _without(name)) == {"SOURCE_ITEM"}
    assert _specimen_reasons(specimen, _without(name, SYNTHETIC)) == {"SOURCE_ITEM"}
    assert _specimen_reasons(specimen, _entry(ninth="INVENTED-ninth")) == {
        "MANIFEST_INVALID",
        "SOURCE_ITEM",
    }


@pytest.mark.parametrize("kind", PUBLIC_KINDS)
@pytest.mark.parametrize("name", THREE)
def test_t4_null_is_refused_for_a_public_source(name: str, kind: str) -> None:
    rows = ({"source_id": PUBLIC, "kind": kind},)
    assert _words(_entry(), "protected", rows) == set()
    assert _words(_entry(**{name: None}), "protected", rows) == {"SOURCE_ITEM"}


@pytest.mark.parametrize("name", THREE)
def test_t4_null_is_refused_for_an_id_the_registry_does_not_know(name: str) -> None:
    assert _words(_entry(ABSENT)) == set()
    assert _words(_entry(ABSENT, **{name: None})) == {"SOURCE_ITEM"}
    assert _words(_entry(SYNTHETIC, **{name: None}), "protected", ()) == {"SOURCE_ITEM"}
    # The id is matched exactly: another case or a space is another id.
    for near in (SYNTHETIC.upper(), f"{SYNTHETIC} ", ""):
        assert "SOURCE_ITEM" in _words(_entry(near, **{name: None})), near


@pytest.mark.parametrize("generated", GENERATED_KINDS)
@pytest.mark.parametrize("name", THREE)
def test_t4_null_is_refused_in_a_public_only_release(name: str, generated: str) -> None:
    rows = ({"source_id": PUBLIC, "kind": generated},)
    assert _words(_entry(**{name: None}), "protected", rows) == set()
    assert _words(_entry(), "public_only", rows) == set()
    assert _words(_entry(**{name: None}), "public_only", rows) == {"SOURCE_ITEM"}
    # A kind that the manifest schema refuses frees no entry either.
    assert _words(_entry(**{name: None}), "", rows) == {"SOURCE_ITEM"}


@pytest.mark.parametrize("source_id", [SYNTHETIC, SIMULATED])
@pytest.mark.parametrize("name", THREE)
def test_t4_null_is_accepted_for_each_generated_kind(name: str, source_id: str) -> None:
    entry = _entry(source_id, **{name: None})
    assert _words(entry) == set()
    assert _schema_errors(entry) == ()
    every = _entry(source_id, **dict.fromkeys(THREE))
    assert _words(every) == set()
    assert _schema_errors(every) == ()


@pytest.mark.parametrize("name", THREE)
def test_t4_a_registry_that_is_not_plainly_generated_frees_no_null(name: str) -> None:
    entry = _entry(SYNTHETIC, **{name: None})
    mixed = (*ROWS, {"source_id": SYNTHETIC, "kind": "public_dataset"})
    assert _words(entry, "protected", mixed) == {"SOURCE_ITEM"}
    for kind in ("", "synthetic", "SYNTHETIC_FEED", "synthetic_feed "):
        rows = ({"source_id": SYNTHETIC, "kind": kind},)
        assert _words(entry, "protected", rows) == {"SOURCE_ITEM"}, kind
    assert _words(entry, "protected", ({"source_id": SYNTHETIC},)) == {"SOURCE_ITEM"}


def test_t4_whole_check_null_by_kind(specimen: Path) -> None:
    nulls = dict.fromkeys(THREE)
    assert _specimen_reasons(specimen, _entry(SYNTHETIC, **nulls)) == set()
    assert _specimen_reasons(specimen, _entry(SIMULATED, **nulls)) == set()
    for name in THREE:
        one = {name: None}
        assert _specimen_reasons(specimen, _entry(SYNTHETIC, **one)) == set()
        assert _specimen_reasons(specimen, _entry(PUBLIC, **one)) == {"SOURCE_ITEM"}
        assert _specimen_reasons(specimen, _entry(ABSENT, **one)) == {"SOURCE_ITEM"}
    # `url` stays text: the schema refuses a null there, for every kind.
    assert _specimen_reasons(specimen, _entry(SYNTHETIC, url=None)) == {
        "MANIFEST_INVALID"
    }


def test_t4_whole_check_null_in_a_public_only_release(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "public",
        "public_only",
        {"source_registry": [_generated_row(SYNTHETIC, "synthetic_feed")]},
        complete=True,
    )
    restate_manifest(release, sources=[_entry(SYNTHETIC)])
    before = _reasons(check_release(release, DEPS))
    assert "SOURCE_ITEM" not in before
    restate_manifest(release, sources=[_entry(SYNTHETIC, publisher=None)])
    assert _reasons(check_release(release, DEPS)) == before | {"SOURCE_ITEM"}


_STATES = ("INVENTED-text", "", None)
_DRAWN_TEXT = {"retrieved_on": "2026-01-15", "sha256": "ab" * 32}


def _drawn() -> list[dict[str, object]]:
    """Every entry whose eight values are each a text, an empty text or a null."""
    return [
        {
            name: _DRAWN_TEXT.get(name, state) if state == _STATES[0] else state
            for name, state in zip(SOURCE_KEYS, states, strict=True)
        }
        for states in itertools.product(_STATES, repeat=len(SOURCE_KEYS))
    ]


def _drawn_for(source_id: str) -> list[dict[str, object]]:
    """The drawn entries of one id: the seven other values in every state."""
    return [
        {**entry, "source_id": source_id}
        for entry in _drawn()
        if entry["source_id"] == _STATES[0]
    ]


def _draw_id(entry: dict[str, object]) -> str:
    return "|".join(
        "null" if entry[name] is None else "empty" if entry[name] == "" else "text"
        for name in SOURCE_KEYS
    )


@pytest.mark.parametrize("kind", PUBLIC_KINDS)
def test_t5_the_check_and_the_chain_answer_alike_for_a_public_source(kind: str) -> None:
    refused = 0
    for entry in _drawn():
        source_id = entry["source_id"]
        rows = ({"source_id": source_id, "kind": kind},) if source_id else ()
        chain = _chain_refused(entry)
        for release_kind, held in (("protected", rows), ("public_only", rows)):
            assert _refused(entry, release_kind, held) == chain, _draw_id(entry)
        assert _refused(entry, "protected", ()) == chain, _draw_id(entry)
        refused += chain
    # Three entries stand: every text, and each licence text empty alone.
    assert refused == 3 ** len(SOURCE_KEYS) - 3


def test_t5_named_empty_texts_of_a_public_source() -> None:
    for name in ("publisher", "title", "url", "source_id"):
        entry = _entry(**{name: ""})
        assert _words(entry) == {"SOURCE_ITEM"}, name
        assert _chain_refused(entry), name
    both = _entry(licence="", licence_basis="")
    assert _words(both) == {"SOURCE_ITEM"}
    assert _chain_refused(both)
    for name in ("licence", "licence_basis"):
        one = _entry(**{name: ""})
        assert _words(one) == set(), name
        assert not _chain_refused(one), name
    # A text of spaces is a text, in the check and in the chain alike.
    assert _words(_entry(publisher=" ")) == set()
    assert not _chain_refused(_entry(publisher=" "))


@pytest.mark.parametrize("source_id", [SYNTHETIC, SIMULATED])
def test_t5_a_generated_source_carries_no_text_rule(source_id: str) -> None:
    drawn = _drawn_for(source_id)
    assert len(drawn) == 3 ** (len(SOURCE_KEYS) - 1)
    for entry in drawn:
        expected = any(entry[name] is None for name in FIVE) or (
            entry["retrieved_on"] == "" or entry["sha256"] == ""
        )
        assert _refused(entry) == expected, _draw_id(entry)


def test_t6_the_schema_requires_the_five_names_and_allows_the_three() -> None:
    item = _item_schema()
    assert item["required"] == list(FIVE)
    assert item["additionalProperties"] is False
    properties = item["properties"]
    assert isinstance(properties, dict)
    assert set(properties) == set(SOURCE_KEYS)
    for name in THREE:
        assert properties[name] == {"type": ["string", "null"]}, name
    assert properties["url"] == {"type": "string"}


def test_t6_the_schema_accepts_what_the_check_accepts() -> None:
    accepted = 0
    for source_id in (PUBLIC, SYNTHETIC, SIMULATED, ABSENT):
        for entry in _drawn_for(source_id):
            if _words(entry) or any(entry[name] is None for name in FIVE):
                continue
            assert _schema_errors(entry) == (), _draw_id(entry)
            accepted += 1
    # A public and an unknown id: three standing entries each. A generated id:
    # the three names in each of three states, `url` and `licence` in two.
    assert accepted == 2 * 3 + 2 * (3 * 3 * 3 * 2 * 2)


def test_t6_the_schema_on_the_named_cases() -> None:
    assert _schema_errors(_entry()) == ()
    assert _schema_errors(_entry(**dict.fromkeys(THREE))) == ()
    for name in THREE:
        assert _schema_errors(_without(name)) == (), name
        assert _schema_errors(_entry(**{name: None})) == (), name
        assert _schema_errors(_entry(**{name: 4})) == (f"type:{name}",), name
        assert _schema_errors(_entry(**{name: ["text"]})) == (f"type:{name}",), name
    for name in FIVE:
        assert _schema_errors(_without(name)) == (f"required:{name}",), name
        assert _schema_errors(_entry(**{name: None})) == (f"type:{name}",), name
    assert _schema_errors(_entry(ninth="INVENTED-ninth")) == ("additional:ninth",)


def test_t6_the_three_names_are_a_minor_change_and_required_ones_a_major() -> None:
    after = (repository_root() / SCHEMA_PATH).read_bytes()
    document = json.loads(after)
    item = document["properties"]["sources"]["items"]
    assert set(THREE) <= set(item["properties"])
    for name in THREE:
        del item["properties"][name]
    before = json.dumps(document).encode("utf-8")
    minor = compare({SCHEMA_PATH: before}, {SCHEMA_PATH: after}, consumed=())
    assert minor.verdict == "minor"
    document = json.loads(after)
    document["properties"]["sources"]["items"]["required"].extend(THREE)
    required = json.dumps(document).encode("utf-8")
    major = compare({SCHEMA_PATH: before}, {SCHEMA_PATH: required}, consumed=())
    assert major.verdict == "major"


def test_a_refusal_shows_no_value_of_the_entry(specimen: Path) -> None:
    cases = (
        _entry(publisher=None),
        _entry(publisher=""),
        _entry(licence="", licence_basis=""),
        _entry(ABSENT, title=TITLE, licence_basis=None),
        _without("publisher"),
        _entry(ninth="INVENTED-ninth"),
    )
    for entry in cases:
        restate_manifest(specimen, sources=[entry])
        report = check_release(specimen, DEPS)
        text = report.text()
        for value in entry.values():
            if isinstance(value, str) and value:
                assert value not in text
        assert report.verdict == "refuse"
        assert _reasons(report) - {"MANIFEST_INVALID"} == {"SOURCE_ITEM"}
        for item in report.entries:
            assert (item.rule_id, item.verdict) in {
                ("DAT-80", "refuse"),
                ("DAT-70", "refuse"),
            }
            assert item.count == 1


@pytest.mark.parametrize(
    ("entry", "words", "schema"),
    [
        (None, {"SOURCE_ITEM"}, None),
        (4, {"SOURCE_ITEM"}, None),
        ("INVENTED-text", {"SOURCE_ITEM"}, None),
        ([], {"SOURCE_ITEM"}, None),
        (["source_id"], {"SOURCE_ITEM"}, None),
        ({}, {"SOURCE_ITEM"}, tuple(f"required:{name}" for name in FIVE)),
        (_entry(source_id=["INVENTED-list"]), set(), ("type:source_id",)),
        (_entry(source_id={"INVENTED": "object"}), set(), ("type:source_id",)),
        (_entry(source_id=4), set(), ("type:source_id",)),
        (_entry(source_id=None), set(), ("type:source_id",)),
        (_entry(publisher=4), set(), ("type:publisher",)),
        (_entry(title=["INVENTED-list"]), set(), ("type:title",)),
        (_entry(licence_basis={"INVENTED": "object"}), set(), ("type:licence_basis",)),
        (_entry(licence=None, licence_basis=None), {"SOURCE_ITEM"}, ("type:licence",)),
        (_entry(licence=[], licence_basis=""), set(), ("type:licence",)),
    ],
)
def test_a_malformed_entry_raises_nothing_and_gets_its_exact_words(
    entry: object, words: set[str], schema: tuple[str, ...] | None
) -> None:
    """A wrong type is the schema's to refuse; the bind names only its own faults."""
    for kind in ("protected", "public_only"):
        assert _words(entry, kind) == words
    if isinstance(entry, dict):
        assert _schema_errors(entry) == schema


@pytest.mark.parametrize("sources", [None, 4, "INVENTED-text", {}, {"source_id": 4}])
def test_sources_that_are_no_list_are_left_to_the_schema(sources: object) -> None:
    tally = Tally()
    bind_manifest({"sources": sources}, "protected", tally, ROWS)
    assert "SOURCE_ITEM" not in {item.reason for item in tally.entries()}


def test_a_wrong_type_in_one_of_the_three_names_is_refused_by_the_schema(
    specimen: Path,
) -> None:
    for name in THREE:
        assert _specimen_reasons(specimen, _entry(**{name: 4})) == {
            "MANIFEST_INVALID"
        }, name
        assert _specimen_reasons(specimen, _entry(SYNTHETIC, **{name: 4})) == {
            "MANIFEST_INVALID"
        }, name
