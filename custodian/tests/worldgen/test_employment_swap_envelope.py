"""S4-T14 box 1: the employment swap's input envelope, end to end.

One invented real-shaped specimen passes with its fields, volume envelope,
keys, spells, gender missingness and origin marker asserted together. The
envelope's one uncovered class, a conflicting duplicate spell key, refuses
``KEY_NOT_UNIQUE`` (the swap family's closed name); the key's identifiers
compare as the unchanged stages normalise them (DAT-02), and an identical
repeat, in one spelling or another, stays a repeat for the unchanged linker
(DAT-04/DAT-32). An empty input and a
declared month without rows are refused by the unchanged checker's own period
rules, and the caller-declared ceiling refuses an oversized input (OI-n2).
"""

import json
import tempfile
from dataclasses import replace
from pathlib import Path

import pytest
from employment_swap_fixture import (
    ALIAS_WAYS,
    ARABIC_INDIC_DIGITS,
    EXTENDED_INDIC_DIGITS,
    MARKERS,
    SPELL_KEYS,
    base_request,
    drawn_request,
    identifier_alias,
    read_header,
    read_rows,
)
from hypothesis import given, settings
from hypothesis import strategies as st
from linkage_fixtures import E_A, P_LEAVER, P_STAYER

from eii_custodian.conformance.coverage_check import GENDER_GAP
from eii_custodian.conformance.feed_hash import feed_sha256
from eii_custodian.conformance.identifiers import normalise
from eii_custodian.conformance.schema_check import header_names, load_schema
from eii_custodian.worldgen.adapters.employment_swap import inject_employment_swap
from eii_custodian.worldgen.adapters.residence_swap import SwapRefusal

HEADER = header_names(load_schema("employment.v1", "employment_spell"))
ADAPTER_MANIFEST_KEYS = (
    "declarations",
    "feed_sha256",
    "fixture_name",
    "generator_name",
    "generator_version",
    "method",
    "method_version",
    "origin",
    "provenance",
    "seed",
    "tables",
)


def cell_rows(records) -> list[tuple[str, ...]]:
    """Each record's cells as written text; an absent cell reads as empty.

    A multiset, so preservation is asserted apart from any ordering.
    """
    return sorted(
        tuple(record[name] if record[name] is not None else "" for name in HEADER)
        for record in records
    )


def refused_reason(request) -> SwapRefusal:
    with pytest.raises(SwapRefusal) as caught:
        inject_employment_swap(request)
    return caught.value


@pytest.mark.parametrize("status", ["not_drawn", "drawn"])
def test_invented_real_shaped_employment_envelope_end_to_end(
    tmp_path: Path, status: str
) -> None:
    request = (
        base_request(tmp_path) if status == "not_drawn" else drawn_request(tmp_path)
    )
    result = inject_employment_swap(request)
    assert result.conformance.verdict == "pass"

    table = result.bundle / "employment_spell.csv"
    assert read_header(table) == HEADER
    written = read_rows(table)
    assert all(tuple(row) == HEADER for row in written)

    # Every field: each written row is a supplied record, no more and no less.
    assert cell_rows(written) == cell_rows(request.raw_rows)

    # Volume envelope: the supplied count stands inside the declared ceiling
    # and the manifest reports that same count.
    assert len(request.raw_rows) <= request.row_ceiling
    manifest = json.loads((result.bundle / "feed_manifest.json").read_text())
    assert manifest["tables"][0]["row_count"] == len(request.raw_rows) == len(written)

    # Keys: the written order is the spell-key order and every key is distinct.
    keys = [tuple(row[name] for name in SPELL_KEYS) for row in written]
    assert keys == sorted(keys)
    assert len(set(keys)) == len(keys)

    # Spells: each written spell is well formed and reaches into its month, the
    # unchanged linker merges none of them, and both invented workers link.
    for row in written:
        assert row["spell_start"] <= row["spell_end"] or row["spell_end"] == ""
        assert row["spell_start"][:7] <= row["reference_month"]
        assert row["spell_end"][:7] >= row["reference_month"] or row["spell_end"] == ""
    assert result.linkage_report.merged_spells == 0
    assert result.linkage_report.linked_job_months == 2
    assert result.linkage_report.linked_resident_months == 2

    # Gender missingness (decision 0037): not drawn means every cell is absent
    # and the coverage says so; drawn means the supplied cells stand, verbatim.
    coverage = json.loads((result.bundle / "coverage.json").read_text())
    if status == "not_drawn":
        assert [row["gender"] for row in written] == ["", ""]
        assert GENDER_GAP in coverage["known_gaps"]
    else:
        assert {row["person_id"]: row["gender"] for row in written} == {
            str(row["person_id"]): str(row["gender"]) for row in request.raw_rows
        }
        assert GENDER_GAP not in coverage["known_gaps"]

    # The adapter identifies the specimen. The feed states its contract marker.
    marker = json.loads(result.adapter_manifest.read_text())
    assert sorted(marker) == sorted(ADAPTER_MANIFEST_KEYS)
    assert marker["origin"] == request.marker.origin == "synthetic"
    assert marker["generator_name"] == request.marker.generator_name
    assert marker["generator_version"] == request.marker.generator_version
    assert marker["provenance"] == request.lineage.provenance == "Synthetic"
    assert marker["method"] == request.lineage.method
    assert marker["method_version"] == request.lineage.method_version
    assert marker["fixture_name"] == request.lineage.fixture_name
    assert marker["tables"] == {"employment_spell": manifest["tables"][0]["sha256"]}
    assert marker["feed_sha256"] == feed_sha256(result.bundle, "employment.v1")
    assert "provenance" not in manifest
    for level in (manifest, manifest["tables"][0], coverage, *written):
        assert MARKERS.items() <= level.items()
    assert result.adapter_manifest.parent == result.bundle.parent


def intervals() -> st.SearchStrategy:
    """Disjoint dated spells of one person inside the fixture month."""
    pair = st.tuples(st.integers(1, 31), st.integers(1, 31)).map(
        lambda days: (min(days), max(days))
    )

    def disjoint(spans: list[tuple[int, int]]) -> tuple[tuple[int, int], ...]:
        picked: list[tuple[int, int]] = []
        for start, end in sorted(spans):
            if picked and start <= picked[-1][1]:
                continue
            picked.append((start, end))
        return tuple(picked or [(1, 1)])

    return st.lists(pair, min_size=1, max_size=6).map(disjoint)


@settings(deadline=None)
@given(
    stayer=intervals(),
    leaver=intervals(),
)
def test_property_valid_distinct_key_spells_pass_the_whole_envelope(
    stayer: tuple[tuple[int, int], ...], leaver: tuple[tuple[int, int], ...]
) -> None:
    """Generated distinct-key spells: the oracle holds over the input domain."""
    rows: list[dict] = []
    for person, group, spans in (
        (P_STAYER, "invented_group_alpha", stayer),
        (P_LEAVER, "invented_group_beta", leaver),
    ):
        for start, end in spans:
            rows.append(
                {
                    **MARKERS,
                    "reference_month": "2026-01",
                    "person_id": person,
                    "establishment_id": E_A,
                    "spell_start": f"2026-01-{start:02d}",
                    "spell_end": f"2026-01-{end:02d}",
                    "occupation_text": f"invented generated title {len(rows)}",
                    "occupation_code": "1111",
                    "employer_sector": "private",
                    "worksite_basis": "registered_address",
                    "gender": None,
                    "nationality_group": group,
                }
            )
    with tempfile.TemporaryDirectory() as folder:
        request = replace(
            base_request(Path(folder)),
            raw_rows=tuple(rows),
            row_ceiling=max(64, len(rows)),
        )
        keys = {tuple((row[name] or "") for name in SPELL_KEYS) for row in rows}
        assert len(keys) == len(rows)
        result = inject_employment_swap(request)
        assert result.conformance.verdict == "pass"
        written = read_rows(result.bundle / "employment_spell.csv")
        written_keys = [tuple(row[name] for name in SPELL_KEYS) for row in written]
        assert written_keys == sorted(written_keys)
        assert cell_rows(written) == cell_rows(request.raw_rows)
        manifest = json.loads((result.bundle / "feed_manifest.json").read_text())
        assert manifest["tables"][0]["row_count"] == len(rows)
        assert result.linkage_report.merged_spells == 0
        assert result.linkage_report.linked_job_months == 2
        assert result.linkage_report.linked_resident_months == 2
        assert [row["gender"] for row in written] == [""] * len(rows)


# The whitespace ``_translate`` drops only at a boundary: the two characters
# it removes inside the identifier plus a sample of the wider class ``strip``
# drops (ASCII controls, the next-line character and separator spaces).
TRIM_WHITESPACE = (
    " ",
    "\u00a0",
    "\t",
    "\n",
    "\r",
    "\x0b",
    "\x0c",
    "\x85",
    "\u2028",
    "\u2029",
    "\u3000",
)


def identifier_aliases(identifier: str) -> st.SearchStrategy[str]:
    """Every re-spelling the DAT-02 translation removes, per character and gap.

    Inside the identifier only a space and a nonbreaking space are removed,
    so inner gaps draw from those alone; the two boundary gaps draw the wider
    whitespace class ``strip`` removes, so trimming is generated apart from
    internal space removal.
    """

    def spelling(character: str) -> st.SearchStrategy[str]:
        choices = [character]
        if character.isalpha():
            choices += [character.lower(), character.upper()]
        if character.isdigit():
            choices += [
                character.translate(ARABIC_INDIC_DIGITS),
                character.translate(EXTENDED_INDIC_DIGITS),
            ]
        return st.sampled_from(choices)

    boundary = st.text(alphabet=TRIM_WHITESPACE, max_size=2)
    return st.tuples(
        st.tuples(*(spelling(character) for character in identifier)),
        boundary,
        st.lists(
            st.sampled_from(("", " ", "\u00a0")),
            min_size=len(identifier) - 1,
            max_size=len(identifier) - 1,
        ),
        boundary,
    ).map(
        lambda parts: (
            parts[1]
            + "".join(
                character + gap
                for character, gap in zip(parts[0], parts[2], strict=False)
            )
            + parts[0][-1]
            + parts[3]
        )
    )


@settings(deadline=None)
@given(
    data=st.data(),
    field=st.sampled_from(("person_id", "establishment_id")),
)
def test_property_any_identifier_spelling_holds_one_spell_key(
    data: st.DataObject, field: str
) -> None:
    """Generated re-spellings of one identifier keep one spell key (DAT-02):
    a conflict under any of them refuses, over the whole spelling domain."""
    with tempfile.TemporaryDirectory() as folder:
        request = base_request(Path(folder))
        identifier = request.raw_rows[0][field]
        assert isinstance(identifier, str)
        alias = data.draw(identifier_aliases(identifier))
        assert normalise(alias) == normalise(identifier)
        conflict = {
            **request.raw_rows[0],
            field: alias,
            "occupation_text": "invented other title",
        }
        planted = replace(request, raw_rows=(*request.raw_rows, conflict))
        assert refused_reason(planted).reason == "KEY_NOT_UNIQUE"
        assert not request.output_dir.exists()
        assert not request.link_output.exists()


# The envelope's refusal classes, one changed input each.


def test_empty_input_is_refused_by_the_unchanged_checker(tmp_path: Path) -> None:
    """Zero rows inside a positive ceiling: the checker's period rule answers."""
    request = replace(base_request(tmp_path), raw_rows=())
    caught = refused_reason(request)
    assert caught.reason == "FEED_REFUSED"
    # A CSV without rows holds no marker: the general reason and that of its level.
    assert caught.rule_ids == ("DAT-173", "DAT-173", "DAT-05")
    assert not request.output_dir.exists()
    assert not request.link_output.exists()
    assert not (request.output_dir / "adapter_manifest.json").exists()


def test_a_declared_month_without_rows_is_refused(tmp_path: Path) -> None:
    """The monthly below-envelope: a declared month holds no spell (DAT-05)."""
    from employment_swap_fixture import MONTH, NEXT_MONTH

    request = base_request(tmp_path, months=(MONTH, NEXT_MONTH))
    assert {row["reference_month"] for row in request.raw_rows} == {MONTH}
    caught = refused_reason(request)
    assert caught.reason == "FEED_REFUSED"
    assert "DAT-05" in caught.rule_ids
    assert not request.link_output.exists()


def test_an_oversized_input_refuses_the_declared_envelope(tmp_path: Path) -> None:
    """Repeats of the valid fixture rows oversize the input; repeats are allowed."""
    request = base_request(tmp_path)
    planted = replace(
        request, raw_rows=request.raw_rows * (request.row_ceiling * 32 + 1)
    )
    caught = refused_reason(planted)
    assert caught.reason == "VOLUME_ENVELOPE"
    assert not request.output_dir.exists()
    assert not request.link_output.exists()


def test_a_conflicting_duplicate_spell_key_is_refused(tmp_path: Path) -> None:
    """The same spell key claimed with different values: the uncovered class."""
    request = base_request(tmp_path)
    conflict = {**request.raw_rows[0], "occupation_text": "invented other title"}
    planted = replace(request, raw_rows=(*request.raw_rows, conflict))
    caught = refused_reason(planted)
    assert caught.reason == "KEY_NOT_UNIQUE"
    assert not request.output_dir.exists()
    assert not request.link_output.exists()


def test_an_identical_repeat_is_still_absorbed_by_the_linker(
    tmp_path: Path,
) -> None:
    """An explicit absence and an empty cell are one record: a repeat, not a key."""
    request = base_request(tmp_path)
    twin = {**request.raw_rows[0], "spell_end": ""}
    assert twin["spell_end"] != request.raw_rows[0]["spell_end"]
    planted = replace(request, raw_rows=(*request.raw_rows, twin))
    result = inject_employment_swap(planted)
    assert len(read_rows(result.bundle / "employment_spell.csv")) == 3
    assert result.linkage_report.merged_spells == 1
    assert result.linkage_report.linked_job_months == 2


@pytest.mark.parametrize("way", ALIAS_WAYS)
@pytest.mark.parametrize("field", ["person_id", "establishment_id"])
def test_an_alias_only_repeat_is_still_absorbed_by_the_linker(
    tmp_path: Path, field: str, way: str
) -> None:
    """A repeat in another DAT-02 spelling is a repeat, not a conflict: the
    supplied cells are written verbatim and the unchanged linker absorbs it."""
    request = base_request(tmp_path)
    identifier = request.raw_rows[0][field]
    assert isinstance(identifier, str)
    alias = identifier_alias(identifier, way)
    repeat = {**request.raw_rows[0], field: alias}
    planted = replace(request, raw_rows=(*request.raw_rows, repeat))
    result = inject_employment_swap(planted)
    written = read_rows(result.bundle / "employment_spell.csv")
    assert len(written) == 3
    assert alias in {row[field] for row in written}
    assert result.linkage_report.merged_spells == 1
    assert result.linkage_report.linked_job_months == 2


def test_a_single_row_input_passes(tmp_path: Path) -> None:
    request = base_request(tmp_path)
    request = replace(request, raw_rows=request.raw_rows[:1])
    result = inject_employment_swap(request)
    assert result.conformance.verdict == "pass"
    written = read_rows(result.bundle / "employment_spell.csv")
    assert len(written) == 1
    assert cell_rows(written) == cell_rows(request.raw_rows)
    assert result.linkage_report.merged_spells == 0
    assert result.linkage_report.linked_job_months == 1
