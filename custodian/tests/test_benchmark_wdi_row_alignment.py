"""Reviewed registry declarations do not activate the pending WDI source."""

from dataclasses import asdict, replace

import pytest

from eii_custodian.publicdata.benchmarks.config import Policy, load_policies
from eii_custodian.publicdata.benchmarks.fetch import entry_check, fetch_benchmark
from eii_custodian.publicdata.fetch.registry import load_registry


@pytest.fixture
def tracked_pair():
    policy = load_policies()["wb_wdi"]
    entry = next(row for row in load_registry() if row.key == policy.source_id)
    return entry, policy


@pytest.fixture
def confirmed_pair(tracked_pair):
    entry, policy = tracked_pair
    mapping = asdict(policy)
    mapping.update(
        confirmed=True,
        url=entry.url,
        reviewed_urls=[policy.page, entry.url],
    )
    confirmed = Policy.from_mapping(mapping)
    assert confirmed.confirmed is True
    assert confirmed.reviewed_urls == (policy.page, entry.url)
    return replace(entry, skip_reason=""), confirmed


def test_confirmed_copy_passes_entry_check(confirmed_pair):
    entry, policy = confirmed_pair
    entry_check(entry, policy)


@pytest.mark.parametrize("plant", ["column_name", "column_kind", "row_bound"])
def test_entry_check_refuses_single_field_plant(confirmed_pair, plant):
    entry, policy = confirmed_pair
    entry_check(entry, policy)
    if plant == "row_bound":
        changed = replace(entry, row_count_min=policy.raw_rows[0] + 1)
        reason = "raw_bounds"
    else:
        name, kind = entry.columns[0]
        column = (
            ("invented-wrong-column", kind)
            if plant == "column_name"
            else (name, "number")
        )
        changed = replace(entry, columns=(column, *entry.columns[1:]))
        reason = "native_schema"
    with pytest.raises(ValueError, match=rf"^{reason}$"):
        entry_check(changed, policy)


def assert_period_alignment(entry, policy):
    assert entry.period_first == policy.periods[0], "period_first alignment"
    assert entry.period_last == policy.periods[-1], "period_last alignment"


def test_tracked_wdi_has_period_ends(tracked_pair):
    entry, _policy = tracked_pair
    assert entry.period_first, "wb_wdi period_first empty"
    assert entry.period_last, "wb_wdi period_last empty"


def test_all_declared_benchmark_period_ends_align():
    entries = {entry.key: entry for entry in load_registry()}
    for source, policy in load_policies().items():
        entry = entries[source]
        if entry.period_first or entry.period_last:
            assert_period_alignment(entry, policy)


@pytest.mark.parametrize("field", ["period_first", "period_last"])
def test_period_alignment_refuses_single_field_plant(confirmed_pair, field):
    entry, policy = confirmed_pair
    entry_check(entry, policy)
    assert_period_alignment(entry, policy)
    changed = replace(entry, **{field: "invented-wrong-period"})
    # The production entry check deliberately has no period-alignment guard.
    entry_check(changed, policy)
    with pytest.raises(AssertionError, match=rf"^{field} alignment(?:\n|$)"):
        assert_period_alignment(changed, policy)


def test_tracked_pair_stays_pending_without_io(tracked_pair, tmp_path):
    entry, policy = tracked_pair
    assert policy.confirmed is False
    assert policy.url == ""
    assert policy.reviewed_urls == ()
    assert entry.skip_reason == "benchmark_metadata_unconfirmed"

    def forbidden(*_args):
        pytest.fail("pending WDI attempted I/O")

    with pytest.raises(ValueError, match=r"^wb_wdi benchmark_metadata_unconfirmed$"):
        fetch_benchmark(
            entry, policy, forbidden, forbidden, tmp_path, forbidden, forbidden
        )
    assert not tuple(tmp_path.iterdir())
