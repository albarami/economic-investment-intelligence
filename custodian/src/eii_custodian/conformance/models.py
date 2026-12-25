"""Caller-supplied inputs that a bundle is not allowed to carry (DAT-09)."""

from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class RegisterMonth:
    """One month of a register snapshot passed beside the bundle."""

    month: str
    establishment_ids: frozenset[str]
    legal_entity_establishments: tuple[tuple[str, frozenset[str]], ...] = ()
    linked_groups: frozenset[frozenset[str]] = frozenset()


@dataclass(frozen=True)
class WageMonth:
    """One person-month net amount from the wages feed, passed beside another bundle."""

    person_id: str
    establishment_id: str
    month: str
    net: str


@dataclass(frozen=True, repr=False)
class CardNumbers:
    """Exact identities from the pinned card table, for the synthetic adapter only."""

    commerce: frozenset[str]
    centre: frozenset[str]


@dataclass(frozen=True)
class FeedDependencies:
    """Cross-feed and reference inputs. Absence is a named refusal, not a pass."""

    register_months: tuple[RegisterMonth, ...] = ()
    activity_map: Path | None = None
    occupation_map: Path | None = None
    isic_classes: frozenset[str] | None = None
    release_window: tuple[str, ...] | None = None
    occupation_release: tuple[tuple[str, str], ...] = ()
    wage_months: tuple[WageMonth, ...] = ()
    normalisation_sif: int | None = None
    normalisation_payment: int | None = None
    card_numbers: CardNumbers | None = field(default=None, repr=False)


@dataclass(frozen=True)
class NationalityList:
    """Group values taken from one source, or a named refusal and no values."""

    values: tuple[str, ...] | None = None
    refusal: str | None = None


@dataclass(frozen=True)
class ReleaseDependencies:
    """Inputs a hand-made release specimen does not invent for itself."""

    access_score_grid_named: bool = False
    # True when the cache holds a reviewed, verified accident selection.
    accident_selection_verified: bool = False
    register_numbers: frozenset[str] | None = None
    incomplete_wage_months: frozenset[str] = frozenset()
