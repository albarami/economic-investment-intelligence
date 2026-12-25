"""Committed size map: four classes and the staff limits of each band."""

from pathlib import Path

from custodian.tests.repository_root import repository_root

from eii_custodian.worldgen.employment.stock import _band, _bands

ROOT = repository_root(Path(__file__))
MAPPING = ROOT / "custodian/worldgen/register/size_bands.csv"


def test_committed_size_map_classes_and_limits() -> None:
    bands = _bands(MAPPING)
    assert bands == (
        ("micro", 1, 9, "s01_09"),
        ("small", 10, 49, "s10_49"),
        ("medium", 50, 99, "s50_plus"),
        ("large", 100, None, "s50_plus"),
    )
    assert [_band(count, bands) for count in (9, 10, 49, 50, 99, 100)] == [
        "s01_09",
        "s10_49",
        "s10_49",
        "s50_plus",
        "s50_plus",
        "s50_plus",
    ]
