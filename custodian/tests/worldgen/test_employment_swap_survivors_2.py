"""S4-T14: byte witness for the CSV line-feed convention."""

from pathlib import Path

from employment_swap_fixture import base_request

from eii_custodian.worldgen.adapters.employment_swap import inject_employment_swap


def test_employment_csv_records_end_with_single_line_feeds(tmp_path: Path) -> None:
    """One header and two invented spells require exactly three line feeds."""
    result = inject_employment_swap(base_request(tmp_path))
    payload = (result.bundle / "employment_spell.csv").read_bytes()

    assert b"\r" not in payload
    assert payload.count(b"\n") == 3
    records = payload.splitlines(keepends=True)
    assert len(records) == 3
    for record in records:
        assert record.endswith(b"\n")
        assert record[:-1]
        assert b"\n" not in record[:-1]
