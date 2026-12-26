"""Confirmed compatibility maps. A missing confirmation is a gap."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from eii_custodian.worldgen.calibration.values import _hidden

SPANNING_SIZE_CLASSES = frozenset({"s50_plus"})


@dataclass(frozen=True, slots=True, repr=False)
class PayMap:
    """Confirmed compatibility of a public pay activity with private cells."""

    confirmed: bool
    public_activity_to_private: Mapping[str, str]
    private_activities: frozenset[str]

    def __repr__(self) -> str:
        return _hidden("PayMap")

    def __str__(self) -> str:
        return _hidden("PayMap")


@dataclass(frozen=True, slots=True, repr=False)
class SizeRelation:
    """Confirmed relation of one public size class to one amended world band.

    The band name is the confirmation. The anchor keeps the public class.
    """

    confirmed: bool
    public_class_to_band: Mapping[str, str]

    def __repr__(self) -> str:
        return _hidden("SizeRelation")

    def __str__(self) -> str:
        return _hidden("SizeRelation")


def size_class_reason(label: str, relation: SizeRelation | None) -> str | None:
    """Gap reason for a public size class, or None when the relation confirms it."""
    if label in SPANNING_SIZE_CLASSES:
        return "spanning_class"
    if (
        relation is None
        or not relation.confirmed
        or not relation.public_class_to_band.get(label)
    ):
        return "incompatible_class"
    return None
