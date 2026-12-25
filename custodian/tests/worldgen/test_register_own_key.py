"""Two companies keep two keys, each spelled as in the bundle; no record crosses."""

from pathlib import Path

from custodian.tests.worldgen.invented_register import (
    loaded_bundle,
    stage_bundle,
    write_activity_map,
)

from eii_custodian.worldgen.register.reader import read_registers


def test_two_companies_keep_two_bundle_keys(tmp_path: Path) -> None:
    loaded, _bundle, _pin, _cells = loaded_bundle(tmp_path)
    bundle, pin, cells = stage_bundle(tmp_path / "read")
    result = read_registers(bundle, pin, cells, write_activity_map(tmp_path / "read"))
    bundle_keys = [
        row["registration_number"] for row in loaded.tables["pub_register_company"]
    ]
    reader_keys = [row.key for row in result.rows]
    assert sorted(reader_keys) == sorted(bundle_keys)
    assert len(set(reader_keys)) == len(reader_keys)
    for row in result.rows:
        assert row.key == next(
            item["registration_number"]
            for item in loaded.tables["pub_register_company"]
            if item["registration_number"] == row.key
        )
        assert row.legal_key == row.key
        assert (
            row.key == row.key.lower()
            or row.key.startswith("ROW-")
            or row.key[:1].isdigit()
        )
        assert row.key != row.key.upper() or row.key.isdigit() or "/" in row.key
    shared = [row for row in result.rows if row.key.startswith("ROW-")]
    assert len(shared) == 4
    assert len({row.legal_key for row in shared}) == 4
