"""Caller-supplied inputs that a bundle is not allowed to carry (DAT-09)."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

GenderStatus = Literal["drawn", "not_drawn"]


@dataclass(frozen=True, repr=False)
class GenderDeclaration:
    """Handed private format; its text form never contains the codebook."""

    confirmed: bool
    version: str
    columns: tuple[tuple[str, str], ...]
    codes: tuple[str, ...]
    category_codes: tuple[tuple[str, str], ...]
    occupations: tuple[tuple[str, str], ...]
    activities: tuple[tuple[str, str], ...]
    weight_kind: str
    normalisation: str
    null: str
    period: str
    population: str


def validate_declaration(declaration: GenderDeclaration | None) -> GenderDeclaration:
    """Validate independently of generation; failures contain closed codes only."""
    if declaration is None:
        raise ValueError("GENDER_DECLARATION_REQUIRED")
    if not isinstance(declaration, GenderDeclaration):
        raise ValueError("GENDER_DECLARATION_INVALID")
    if declaration.confirmed is not True:
        raise ValueError("GENDER_DECLARATION_REQUIRED")
    if (
        any(
            not isinstance(value, str) or not value
            for value in (
                declaration.version,
                declaration.period,
                declaration.population,
            )
        )
        or declaration.null != ""
        or not isinstance(declaration.codes, tuple)
        or not declaration.codes
        or any(not isinstance(code, str) or not code for code in declaration.codes)
        or len(set(declaration.codes)) != len(declaration.codes)
        or declaration.weight_kind not in ("whole", "share")
        or declaration.normalisation
        != {"whole": "count", "share": "unit"}[declaration.weight_kind]
        or not _declaration_pairs(declaration.columns, allow_empty=True)
    ):
        raise ValueError("GENDER_DECLARATION_INVALID")
    for pairs in (
        declaration.category_codes,
        declaration.occupations,
        declaration.activities,
    ):
        if not _declaration_pairs(pairs) or len(dict(pairs)) != len(pairs):
            raise ValueError("GENDER_DECLARATION_INVALID")
    if set(dict(declaration.category_codes).values()) != set(declaration.codes):
        raise ValueError("GENDER_DECLARATION_INVALID")
    return declaration


def _declaration_pairs(pairs: object, *, allow_empty: bool = False) -> bool:
    return (
        isinstance(pairs, tuple)
        and (allow_empty or bool(pairs))
        and all(
            isinstance(pair, tuple)
            and len(pair) == 2
            and all(isinstance(item, str) and bool(item) for item in pair)
            for pair in pairs
        )
    )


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
    gender_status: GenderStatus = "not_drawn"
    gender_declaration: GenderDeclaration | None = field(default=None, repr=False)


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
