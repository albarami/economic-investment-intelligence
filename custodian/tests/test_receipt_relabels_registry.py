"""The committed relabel table must agree with the committed source registry."""

from eii_custodian.publicdata.fetch.registry import load_registry
from eii_custodian.publicdata.fetch.relabels import load_receipt_relabels


def test_receipt_relabels_load_against_real_registry() -> None:
    registry = {entry.key: entry for entry in load_registry()}
    relabels = load_receipt_relabels()
    for row in relabels:
        assert row.after == getattr(registry[row.key], row.field), (
            f"receipt_relabel_after: {row.key} {row.field}"
        )
