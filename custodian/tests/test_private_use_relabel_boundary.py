"""Closed private-format and historical receipt rules at each read boundary.

Every fixture is invented. Empty expected reasons mean acceptance; field names
below expand to the reader's exact diagnostic, never a generic refusal.
"""

from dataclasses import asdict, replace

import pytest
from custodian.tests import test_receipt_relabels as existing
from custodian.tests.test_private_use_readers import (
    LISTED_KEYS,
    TWELFTH_KEY,
    _cases,
    _original,
    _private,
    _publish,
    _row,
    _side,
)
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.publicdata.completeness import receipt_disagreement
from eii_custodian.publicdata.fetch.private_use import PRIVATE_USE_MARKER
from eii_custodian.publicdata.fetch.relabels import (
    ReceiptRelabelError,
    reader_relabel_reason,
    relabel_receipt,
)
from eii_custodian.publicdata.fetch.snapshots import read_snapshot
from eii_custodian.publicdata.frame.build import read_cached
from eii_custodian.publicdata.frame.checks import FrameError
from eii_custodian.publicdata.series import parse

# case, relabel field, frame field, series reason, completeness field.
# The exact reviewed historical tuple passes through the relabel rule; the bare
# marker keeps the raw helper's legacy diagnostic and maps only at the readers.
EXPECTED = (
    ("listed:private", "", "", "", ""),
    ("listed:original", "", "", "", ""),
    (
        "listed:wrong_field",
        "registry_licence_id",
        "registry_licence_id",
        "selected receipt mismatch",
        "registry_licence_id",
    ),
    (
        "listed:no_field",
        "licence_id",
        "registry_licence_id",
        "selected receipt mismatch",
        "registry_licence_id",
    ),
    (
        "listed:drifted",
        "licence_id",
        "licence_id",
        "selected receipt mismatch",
        "licence_id",
    ),
    (
        "listed:field_only",
        "licence_id",
        "licence_id",
        "selected receipt mismatch",
        "licence_id",
    ),
    (
        "listed:wrong_field_only",
        "licence_id",
        "licence_id",
        "selected receipt mismatch",
        "licence_id",
    ),
    (
        "listed:drifted_field",
        "licence_id",
        "licence_id",
        "selected receipt mismatch",
        "licence_id",
    ),
    (
        "listed:empty_field",
        "registry_licence_id",
        "registry_licence_id",
        "selected receipt mismatch",
        "registry_licence_id",
    ),
    (
        "outside:private",
        "licence_id",
        "licence_id",
        "selected receipt mismatch",
        "licence_id",
    ),
    ("outside:original", "", "", "", ""),
    (
        "outside:wrong_field",
        "licence_id",
        "licence_id",
        "selected receipt mismatch",
        "licence_id",
    ),
    (
        "outside:no_field",
        "licence_id",
        "licence_id",
        "selected receipt mismatch",
        "licence_id",
    ),
    (
        "outside:drifted",
        "licence_id",
        "licence_id",
        "selected receipt mismatch",
        "licence_id",
    ),
    (
        "outside:field_only",
        "registry_licence_id",
        "registry_licence_id",
        "selected receipt mismatch",
        "registry_licence_id",
    ),
    (
        "outside:wrong_field_only",
        "registry_licence_id",
        "registry_licence_id",
        "selected receipt mismatch",
        "registry_licence_id",
    ),
    (
        "outside:drifted_field",
        "registry_licence_id",
        "registry_licence_id",
        "selected receipt mismatch",
        "registry_licence_id",
    ),
    (
        "outside:empty_field",
        "licence_id",
        "licence_id",
        "selected receipt mismatch",
        "licence_id",
    ),
    ("historical_exact", "", "", "", ""),
    ("current_original", "", "", "", ""),
    ("current_valid_marker", "", "", "", ""),
    (
        "obsolete_unconfirmed",
        "licence_id",
        "licence_id",
        "selected receipt mismatch",
        "licence_id",
    ),
    (
        "wrong_before",
        "licence_id",
        "licence_id",
        "selected receipt mismatch",
        "licence_id",
    ),
    (
        "unlisted_empty",
        "licence_id",
        "licence_id",
        "selected receipt mismatch",
        "licence_id",
    ),
    (
        "wrong_source",
        "source_id",
        "source_id",
        "selected receipt mismatch",
        "source_id",
    ),
    ("wrong_key", "key", "key", "selected receipt mismatch", "key"),
    (
        "wrong_basis",
        "licence_basis",
        "licence_basis",
        "selected receipt mismatch",
        "licence_basis",
    ),
    (
        "wrong_after_entry",
        "licence_id",
        "licence_id",
        "selected receipt mismatch",
        "licence_id",
    ),
    (
        "marker_empty_registry",
        "registry_licence_id",
        "registry_licence_id",
        "selected receipt mismatch",
        "registry_licence_id",
    ),
    (
        "empty_with_registry_field",
        "licence_id",
        "licence_id",
        "selected receipt mismatch",
        "licence_id",
    ),
)


def matrix_inputs():
    cases = {label: (_row(key), side) for label, key, side in _cases()}
    source = existing.entry()
    original = _original(replace(source, licence_id=""))
    outside = existing.entry("util_elec")
    cases.update(
        historical_exact=(source, original),
        current_original=(source, _original(source)),
        current_valid_marker=(source, _side(source)),
        obsolete_unconfirmed=(source, dict(original, licence_id="unconfirmed")),
        wrong_before=(source, dict(original, licence_id="SYN-wrong")),
        unlisted_empty=(outside, _original(replace(outside, licence_id=""))),
        wrong_source=(source, dict(original, source_id="SYN-wrong")),
        wrong_key=(source, dict(original, key="SYN-wrong")),
        wrong_basis=(source, dict(original, licence_basis="SYN-wrong")),
        wrong_after_entry=(replace(source, licence_id="SYN-wrong"), original),
        marker_empty_registry=(source, _side(replace(source, licence_id=""))),
        empty_with_registry_field=(
            source,
            dict(original, registry_licence_id=source.licence_id),
        ),
    )
    return cases


def assert_reader(call, error_type, reason):
    if reason:
        with pytest.raises(error_type) as caught:
            call()
        assert str(caught.value) == reason
        return None
    return call()


def assert_boundaries(cache, row, side, expected):
    raw, frame, series, complete = expected
    before = dict(side)
    digest = _publish(cache, row, side)
    snapshot = read_snapshot(cache / row.key, digest)
    archived = snapshot.receipt_path.read_bytes()

    def diagnostic(field):
        return f"{row.source_id}: receipt {field} mismatch" if field else ""

    found = assert_reader(
        lambda: relabel_receipt(row, side), ReceiptRelabelError, diagnostic(raw)
    )
    framed = assert_reader(
        lambda: read_cached(cache, row, digest=digest), FrameError, diagnostic(frame)
    )
    selected = assert_reader(
        lambda: parse.selected_body(cache, row, digest), ValueError, series
    )
    assert receipt_disagreement(row, side) == complete
    if not raw:
        assert found is not side
        if side["licence_id"] == "":
            assert found["licence_id"] == row.licence_id
            assert found["receipt_relabels"] == [
                asdict(item) for item in existing.reviewed_rows() if item.key == row.key
            ]
        else:
            assert found == side
        assert framed[1]["licence_id"] == found["licence_id"]
        assert selected[1] == found
    assert side == before
    assert snapshot.receipt_path.read_bytes() == archived


@pytest.mark.parametrize(
    "case,raw,frame,series,complete", EXPECTED, ids=[r[0] for r in EXPECTED]
)
def test_matrix(tmp_path, case, raw, frame, series, complete):
    inputs = matrix_inputs()
    assert set(inputs) == {row[0] for row in EXPECTED}
    row, side = inputs[case]
    assert_boundaries(tmp_path, row, side, (raw, frame, series, complete))


@pytest.mark.parametrize("key", LISTED_KEYS)
def test_each_listed_key_passes_unchanged(tmp_path, key):
    row = _row(key)
    assert_boundaries(tmp_path, row, _private(row), ("", "", "", ""))


def test_bare_marker_keeps_the_unchanged_property_assertion():
    existing.assert_unreviewed_receipt_licence_refuses(
        existing.entry(), existing.reviewed_rows(), PRIVATE_USE_MARKER
    )


@pytest.mark.parametrize(
    "change,value,reason,expected",
    (
        ("", "", "licence_id", "registry_licence_id"),
        ("key", TWELFTH_KEY, "licence_id", "licence_id"),
        ("licence_id", PRIVATE_USE_MARKER + "_extra", "licence_id", "licence_id"),
        ("registry_licence_id", None, "licence_id", "licence_id"),
        ("", "", "source_id", "source_id"),
        ("", "", "key", "key"),
        ("", "", "licence_basis", "licence_basis"),
    ),
)
def test_reader_mapping_is_exact(change, value, reason, expected):
    row = _row("gis_rail")
    side = _private(row)
    side.pop("registry_licence_id")
    if change == "key":
        row = _row(value)
        side["key"] = row.key
        side["source_id"] = row.source_id
    elif change:
        side[change] = value
    before = dict(side)
    prefix = f"{row.source_id}: receipt "
    assert reader_relabel_reason(row, side, prefix + reason + " mismatch") == (
        prefix + expected + " mismatch"
    )
    assert reader_relabel_reason(row, side, "receipt_relabel_after") == (
        "receipt_relabel_after"
    )
    assert side == before


@pytest.mark.parametrize("field", ("source_id", "key", "licence_basis"))
def test_private_format_keeps_identity_checks(tmp_path, field):
    row = _row("gis_rail")
    side = dict(_private(row), **{field: "SYN-wrong"})
    assert_boundaries(
        tmp_path, row, side, (field, field, "selected receipt mismatch", field)
    )


@pytest.mark.parametrize("case", ("listed:field_only", "outside:field_only"))
def test_series_licence_check_independently(tmp_path, monkeypatch, case):
    """Keep series' own guard reachable even with an already-read receipt."""
    row, side = matrix_inputs()[case]
    digest = _publish(tmp_path, row, side)
    monkeypatch.setattr(parse, "relabel_receipt", lambda entry, receipt: dict(receipt))
    with pytest.raises(ValueError) as caught:
        parse.selected_body(tmp_path, row, digest)
    assert str(caught.value) == "selected receipt mismatch"


@settings(deadline=None)
@given(
    key=st.sampled_from((*LISTED_KEYS, TWELFTH_KEY)),
    value=st.one_of(
        st.none(), st.booleans(), st.integers(), st.text(), st.lists(st.text())
    ),
)
def test_registry_field_cannot_be_hidden_or_relabelled(key, value):
    row = _row(key)
    side = dict(_private(row), registry_licence_id=value)
    before = dict(side)
    reason = "registry_licence_id" if key in LISTED_KEYS else "licence_id"
    if key in LISTED_KEYS and value == row.licence_id:
        assert relabel_receipt(row, side) == side
    else:
        with pytest.raises(ReceiptRelabelError) as caught:
            relabel_receipt(row, side)
        assert str(caught.value) == f"{row.source_id}: receipt {reason} mismatch"
    assert side == before
