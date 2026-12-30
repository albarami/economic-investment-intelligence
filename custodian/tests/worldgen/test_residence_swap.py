"""Residence source-swap tests. The generator and protection stages are absent."""

import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pytest
from builders import person
from hypothesis import given
from hypothesis import strategies as st
from linkage_fixtures import CELL_A
from residence_swap_fixture import (
    AS_OF,
    SEED,
    ambiguous_request,
    base_request,
    other_person,
    raw_row,
    with_extra,
    with_lineage,
    with_marker,
    with_person,
)

from eii_custodian.conformance.constants import RESIDENCE_DENY_COLUMNS
from eii_custodian.conformance.feed_hash import feed_sha256
from eii_custodian.linkage.refusals import LinkageRefusal
from eii_custodian.worldgen.adapters import residence_swap
from eii_custodian.worldgen.adapters.residence_swap import (
    FORBIDDEN_ADDRESS_SENTINEL,
    NON_SEEDABLE,
    SwapRefusal,
    SwapRequest,
    compare_generated_and_swap,
    inject_residence_swap,
)

from .test_swap_no_trace import observed_feed


def _reason(request: SwapRequest) -> str:
    """Return the adapter refusal reason."""
    with pytest.raises(SwapRefusal) as caught:
        inject_residence_swap(request)
    return caught.value.reason


def _read_rows(bundle: Path) -> list[dict[str, str]]:
    import csv

    text = (bundle / "residence.csv").read_text(encoding="utf-8")
    return list(csv.DictReader(text.splitlines()))


def test_adapter_manifest_carries_the_origin_marker(tmp_path: Path) -> None:
    """The adapter's own manifest holds origin, name and version."""
    result = inject_residence_swap(base_request(tmp_path))
    manifest = json.loads(result.adapter_manifest.read_text(encoding="utf-8"))
    assert manifest["origin"] == "synthetic"
    assert manifest["generator_name"] == "residence_swap"
    assert manifest["generator_version"] == "1"
    assert manifest["provenance"] == "Synthetic"
    assert manifest["method"] == "residence_swap"
    assert manifest["method_version"] == "1"
    assert manifest["fixture_name"] == "invented_residence_swap"
    assert manifest["seed"] == SEED
    assert list(manifest) == sorted(manifest)
    digest = hashlib.sha256((result.bundle / "residence.csv").read_bytes()).hexdigest()
    assert manifest["feed_sha256"] == feed_sha256(result.bundle, "residence.v1")
    feed = json.loads(
        (result.bundle / "feed_manifest.json").read_text(encoding="utf-8")
    )
    assert feed["adapter"] == "synthetic"
    assert feed["tables"][0]["sha256"] == digest
    assert feed["origin"] == "synthetic"
    assert feed["generator_name"] == "worldgen"
    assert feed["generator_version"] == "va"


def test_positive_raw_address_emits_a_dat50_free_contract(tmp_path: Path) -> None:
    """An invented raw address is accepted and is absent from the contract file."""
    result = inject_residence_swap(base_request(tmp_path))
    text = (result.bundle / "residence.csv").read_text(encoding="utf-8")
    header = text.splitlines()[0].split(",")
    assert set(header).isdisjoint(RESIDENCE_DENY_COLUMNS)
    assert "gender" not in header
    assert "INVENTED BLOCK LABEL" not in text
    assert FORBIDDEN_ADDRESS_SENTINEL not in text
    assert result.feed_verdict == "pass"
    assert result.linked_resident_months == 1


def test_generated_shape_and_swap_share_schema_and_differ(tmp_path: Path) -> None:
    """Same contract shape, distinct record values. No residence generator exists."""
    result = inject_residence_swap(base_request(tmp_path))
    swap = _read_rows(result.bundle)
    generated = [dict(row) for row in swap]
    generated[0]["person_id"] = other_person()
    comparison = compare_generated_and_swap(generated, swap)
    assert comparison.same_schema
    assert comparison.same_shape
    assert comparison.records_differ
    identical = compare_generated_and_swap(swap, swap)
    assert identical.same_schema
    assert identical.same_shape
    assert not identical.records_differ


def test_reordered_or_wider_rows_are_not_the_same_schema(tmp_path: Path) -> None:
    """Field order and an extra field each fail the schema comparison."""
    swap = _read_rows(inject_residence_swap(base_request(tmp_path)).bundle)
    wider = [dict(row) for row in swap]
    wider[0]["street"] = "INVENTED"
    assert not compare_generated_and_swap(wider, swap).same_schema
    reordered = [{key: row[key] for key in reversed(tuple(row))} for row in swap]
    assert not compare_generated_and_swap(reordered, swap).same_schema
    doubled = [dict(swap[0]), dict(swap[0])]
    doubled[1]["person_id"] = other_person()
    shape = compare_generated_and_swap(doubled, swap)
    assert shape.same_schema
    assert not shape.same_shape
    assert shape.records_differ
    uneven = [dict(row) for row in doubled]
    uneven[1]["street"] = "INVENTED"
    assert not compare_generated_and_swap(uneven, doubled).same_schema
    assert not compare_generated_and_swap(doubled, uneven).same_schema


def test_existing_stages_repeat_under_one_seed(tmp_path: Path) -> None:
    """Adapter, feed check and linkage repeat. This is not the CPU fallback."""
    first = inject_residence_swap(base_request(tmp_path / "first"))
    second = inject_residence_swap(base_request(tmp_path / "second"))
    assert (first.bundle / "residence.csv").read_bytes() == (
        second.bundle / "residence.csv"
    ).read_bytes()
    assert (first.bundle / "coverage.json").read_bytes() == (
        second.bundle / "coverage.json"
    ).read_bytes()
    assert first.adapter_manifest.read_bytes() == second.adapter_manifest.read_bytes()
    assert (first.bundle / "feed_manifest.json").read_bytes() == (
        second.bundle / "feed_manifest.json"
    ).read_bytes()
    for name in (
        "linked_job_month.csv",
        "linked_resident_month.csv",
        "linkage_report.json",
    ):
        assert (first.link_output / name).read_bytes() == (
            second.link_output / name
        ).read_bytes()


def test_simulated_origin_is_accepted(tmp_path: Path) -> None:
    """The closed origin list admits simulated as well as synthetic."""
    request = with_marker(base_request(tmp_path), origin="simulated")
    result = inject_residence_swap(request)
    manifest = json.loads(result.adapter_manifest.read_text(encoding="utf-8"))
    assert manifest["origin"] == "simulated"


def test_bare_eight_digit_identifier_is_refused(tmp_path: Path) -> None:
    """Rule 9: a bare eight-digit identifier is refused on its own line."""
    assert _reason(with_person(base_request(tmp_path), "4" * 8)) == "BARE_EIGHT_DIGIT"


def test_bare_eleven_digit_identifier_is_refused(tmp_path: Path) -> None:
    """Rule 9: a bare eleven-digit identifier is refused on its own line."""
    assert _reason(with_person(base_request(tmp_path), "5" * 11)) == "BARE_ELEVEN_DIGIT"


def test_realistic_person_identifier_is_refused(tmp_path: Path) -> None:
    """A name-shaped identifier that is not SYN-P- is refused."""
    assert _reason(with_person(base_request(tmp_path), "LOOKALIKE RESIDENT")) == (
        "REALISTIC_PERSON"
    )


def test_forbidden_address_sentinel_is_refused(tmp_path: Path) -> None:
    """The planted sentinel is refused. No general address recognition is claimed."""
    request = base_request(tmp_path)
    planted = replace(request.raw_rows[0], raw_address_text=FORBIDDEN_ADDRESS_SENTINEL)
    assert _reason(replace(request, raw_rows=(planted,))) == "ADDRESS_SENTINEL"


def test_gender_column_is_refused(tmp_path: Path) -> None:
    """Rule 10: a gender column on a raw residence row is refused."""
    assert _reason(with_extra(base_request(tmp_path), (("gender", "planted"),))) == (
        "GENDER_ATTRIBUTE"
    )


def test_emitted_dat50_field_is_refused(tmp_path: Path) -> None:
    """A raw column that would be emitted as an address field is refused."""
    assert _reason(with_extra(base_request(tmp_path), (("address", "INVENTED"),))) == (
        "DAT50_EMITTED"
    )


def test_duplicate_person_month_is_refused(tmp_path: Path) -> None:
    """Key uniqueness refuses two rows for one person and snapshot."""
    request = base_request(tmp_path)
    assert (
        _reason(replace(request, raw_rows=(raw_row(), raw_row()))) == "KEY_NOT_UNIQUE"
    )


def test_missing_month_is_refused_apart_from_volume(tmp_path: Path) -> None:
    """Monthly coverage refuses a gap while the row count stays inside the envelope."""
    request = replace(base_request(tmp_path), reference_period="2026-01/2026-02")
    assert _reason(request) == "MONTH_COVERAGE"


def test_unparsed_period_is_refused(tmp_path: Path) -> None:
    """A reference period that names no month is a coverage refusal."""
    assert (
        _reason(replace(base_request(tmp_path), reference_period=""))
        == "MONTH_COVERAGE"
    )


def test_row_count_equal_to_the_envelope_passes(tmp_path: Path) -> None:
    """One row at an envelope of one passes. A greater-or-equal check would refuse."""
    request = replace(base_request(tmp_path), volume_envelope=1)
    assert inject_residence_swap(request).feed_verdict == "pass"


def test_month_outside_the_period_is_refused(tmp_path: Path) -> None:
    """A snapshot outside the reference period is a coverage refusal."""
    request = replace(base_request(tmp_path), reference_period="2026-03/2026-03")
    assert _reason(request) == "MONTH_COVERAGE"


def test_labour_and_institution_map_to_housing_classes(tmp_path: Path) -> None:
    """Each closed property type emits its housing class."""
    expected = (
        ("labour", "labour_accommodation"),
        ("institution", "institution"),
    )
    for property_type, housing_class in expected:
        request = base_request(tmp_path / property_type)
        planted = replace(request.raw_rows[0], property_type=property_type)
        result = inject_residence_swap(replace(request, raw_rows=(planted,)))
        assert _read_rows(result.bundle)[0]["housing_class"] == housing_class
        linked = (result.link_output / "linked_resident_month.csv").read_text(
            encoding="utf-8"
        )
        assert housing_class in linked


def test_unknown_housing_is_emitted_and_the_feed_check_counts_it(
    tmp_path: Path,
) -> None:
    """One unknown housing row is emitted, then the unchanged feed check refuses it."""
    request = base_request(tmp_path)
    planted = replace(request.raw_rows[0], property_type="unknown")
    screened = replace(request, raw_rows=(planted,))
    with observed_feed(residence_swap) as seen:
        with pytest.raises(SwapRefusal) as caught:
            inject_residence_swap(screened)
    assert "unknown" in seen.files["residence.csv"].decode("utf-8")
    assert not screened.output_dir.exists()
    assert not screened.link_output.exists()
    assert caught.value.reason == "FEED_REFUSED"
    assert "DAT-54" in caught.value.rule_ids


def test_volume_envelope_is_refused_apart_from_coverage(tmp_path: Path) -> None:
    """Three covered rows refuse when the fixture envelope is two."""
    request = base_request(tmp_path)
    rows = tuple(raw_row(person_id=person(index)) for index in (1, 2, 3))
    assert _reason(replace(request, raw_rows=rows, volume_envelope=2)) == (
        "VOLUME_ENVELOPE"
    )


def test_unknown_property_type_is_refused(tmp_path: Path) -> None:
    """A property type outside the closed housing map is refused."""
    request = base_request(tmp_path)
    planted = replace(request.raw_rows[0], property_type="planted")
    assert _reason(replace(request, raw_rows=(planted,))) == "PROPERTY_TYPE"


def test_missing_generator_name_is_refused(tmp_path: Path) -> None:
    """The adapter manifest refuses an empty generator name."""
    assert _reason(with_marker(base_request(tmp_path), generator_name="")) == (
        "MISSING_GENERATOR_NAME"
    )


def test_missing_generator_version_is_refused(tmp_path: Path) -> None:
    """The adapter manifest refuses an empty generator version."""
    assert _reason(with_marker(base_request(tmp_path), generator_version="")) == (
        "MISSING_GENERATOR_VERSION"
    )


def test_missing_origin_is_refused(tmp_path: Path) -> None:
    """An empty origin is refused before the allowed-value check."""
    assert _reason(with_marker(base_request(tmp_path), origin="")) == "MISSING_ORIGIN"


def test_invalid_origin_is_refused(tmp_path: Path) -> None:
    """An origin outside synthetic and simulated is refused."""
    assert _reason(with_marker(base_request(tmp_path), origin="public")) == (
        "ORIGIN_REJECTED"
    )


def test_lineage_provenance_is_refused_when_not_synthetic(tmp_path: Path) -> None:
    """Lineage requires the Synthetic provenance class."""
    assert _reason(with_lineage(base_request(tmp_path), provenance="")) == (
        "LINEAGE_BREAK"
    )


def test_lineage_method_is_refused_when_empty(tmp_path: Path) -> None:
    """Lineage requires a method name."""
    assert _reason(with_lineage(base_request(tmp_path), method="")) == "LINEAGE_BREAK"


def test_lineage_method_version_is_refused_when_empty(tmp_path: Path) -> None:
    """Lineage requires a method version."""
    assert _reason(with_lineage(base_request(tmp_path), method_version="")) == (
        "LINEAGE_BREAK"
    )


def test_lineage_fixture_name_is_refused_when_empty(tmp_path: Path) -> None:
    """Lineage requires the invented fixture name."""
    assert _reason(with_lineage(base_request(tmp_path), fixture_name="")) == (
        "LINEAGE_BREAK"
    )


def test_missing_seed_is_refused(tmp_path: Path) -> None:
    """An empty seed is an explicit refusal, not a diverging pair of runs."""
    assert _reason(replace(base_request(tmp_path), seed="")) == "MISSING_SEED"


def test_non_seedable_input_is_refused(tmp_path: Path) -> None:
    """The non-seedable token is refused before any output is written."""
    assert _reason(replace(base_request(tmp_path), seed=NON_SEEDABLE)) == "NON_SEEDABLE"


def test_cell_outside_the_catalogue_is_refused_by_the_feed_check(
    tmp_path: Path,
) -> None:
    """The unchanged residence feed check refuses a cell it cannot catalogue."""
    request = base_request(tmp_path)
    planted = replace(request.raw_rows[0], region="99")
    with pytest.raises(SwapRefusal) as caught:
        inject_residence_swap(replace(request, raw_rows=(planted,)))
    assert caught.value.reason == "FEED_REFUSED"
    assert "DAT-51" in caught.value.rule_ids


def test_ambiguous_registration_reaches_the_unchanged_linkage(
    tmp_path: Path,
) -> None:
    """Linkage's existing ambiguous-registration refusal is left unchanged."""
    with pytest.raises(LinkageRefusal) as caught:
        inject_residence_swap(ambiguous_request(tmp_path))
    assert caught.value.reason == "AMBIGUOUS_REGISTRATION"


def test_snapshot_date_is_kept(tmp_path: Path) -> None:
    """The emitted snapshot is the invented raw as-of date."""
    result = inject_residence_swap(base_request(tmp_path))
    rows = _read_rows(result.bundle)
    assert rows[0]["as_of_date"] == AS_OF
    assert rows[0]["housing_class"] == "family_housing"
    assert rows[0]["cell_status"] == "resolved"
    assert rows[0]["residence_cell"] == CELL_A
    assert rows[0]["address_updated_on"] == ""


def test_emitted_rows_follow_snapshot_then_person(tmp_path: Path) -> None:
    """Two accepted rows are written in snapshot and person order."""
    request = base_request(tmp_path)
    rows = (raw_row(person_id=person(2)), raw_row(person_id=person(1)))
    result = inject_residence_swap(replace(request, raw_rows=rows))
    emitted = [row["person_id"] for row in _read_rows(result.bundle)]
    assert emitted == [person(1), person(2)]


def test_same_person_on_two_snapshots_is_kept(tmp_path: Path) -> None:
    """One person on two month-ends is two keys."""
    request = base_request(tmp_path)
    second = replace(request.raw_rows[0], as_of_date="2026-02-28")
    screened = replace(
        request,
        raw_rows=(request.raw_rows[0], second),
        reference_period="2026-01/2026-02",
    )
    result = inject_residence_swap(screened)
    assert result.feed_verdict == "pass"
    assert len(_read_rows(result.bundle)) == 2


def test_empty_tables_compare_equal() -> None:
    """Two empty tables share schema and shape and do not differ."""
    comparison = compare_generated_and_swap((), ())
    assert comparison.same_schema
    assert comparison.same_shape
    assert not comparison.records_differ


@pytest.mark.parametrize("length", [8, 11])
def test_address_digit_run_is_refused(tmp_path: Path, length: int) -> None:
    request = base_request(tmp_path)
    planted = raw_row(raw_address_text="INVENTED " + "4" * length + " LABEL")
    assert _reason(replace(request, raw_rows=(planted,))) == "ADDRESS_DIGIT_RUN"
    assert not request.output_dir.exists()


@given(st.integers(1, 16), st.sampled_from(("2", "٢", "۲")))
def test_address_guard_checks_whole_digit_runs(length: int, digit: str) -> None:
    text = "INVENTED 1-" + digit * length + "-2"
    if length in (8, 11):
        with pytest.raises(SwapRefusal, match=r"^ADDRESS_DIGIT_RUN$"):
            residence_swap._guard_address(text)
    else:
        residence_swap._guard_address(text)


@pytest.mark.parametrize("column", ["unknown_column", "housing_class", "origin"])
def test_residence_extra_never_disappears_or_overwrites(
    tmp_path: Path, column: str
) -> None:
    request = with_extra(base_request(tmp_path), ((column, "institution"),))
    assert _reason(request) == "RAW_FIELD_REJECTED"
    assert not request.output_dir.exists()


def test_additional_month_reaches_the_feed_period_check(tmp_path: Path) -> None:
    request = base_request(tmp_path)
    rows = (*request.raw_rows, raw_row(as_of_date="2026-02-28"))
    with pytest.raises(SwapRefusal, match=r"^FEED_REFUSED$") as caught:
        inject_residence_swap(replace(request, raw_rows=rows))
    assert caught.value.rule_ids == ("DAT-05", "DAT-10")
    assert not request.link_output.exists()
