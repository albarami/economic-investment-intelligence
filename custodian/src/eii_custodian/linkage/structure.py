"""Refuse a legal entity or group the caller does not show (DAT-01)."""

from collections import defaultdict
from collections.abc import Mapping

from eii_custodian.conformance.models import RegisterMonth
from eii_custodian.linkage.bundles import Loaded
from eii_custodian.linkage.refusals import LinkageRefusal
from eii_custodian.linkage.tokens import keyed_token

Row = dict[str, str]


def month_of(as_of: str) -> str:
    """Return the YYYY-MM of a snapshot date."""
    if len(as_of) < 7 or as_of[4] != "-":
        raise LinkageRefusal("PERIOD_SHAPE")
    return as_of[:7]


def entity_groups(loaded: Loaded) -> dict[tuple[str, str], str]:
    """Map a month and legal entity to its group identifier, or to itself."""
    found: dict[tuple[str, str], str] = {}
    for row in loaded.legal_entity:
        found[(month_of(row["as_of_date"]), row["legal_entity_id"])] = row.get(
            "group_id", ""
        )
    return found


def check_structure(
    loaded: Loaded, register_months: tuple[RegisterMonth, ...], link_key: bytes
) -> None:
    """The caller must show every multi-establishment entity and every group."""
    by_month: dict[str, RegisterMonth] = {}
    for item in register_months:
        if item.month in by_month:
            raise LinkageRefusal("DUPLICATE_REGISTER_MONTH")
        by_month[item.month] = item
    entities: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    known_entities = entity_groups(loaded)
    grouped: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    for row in loaded.establishment:
        month = month_of(row["as_of_date"])
        entity = row["legal_entity_id"]
        if (month, entity) not in known_entities:
            raise LinkageRefusal("LEGAL_ENTITY_ABSENT")
        entities[month][entity].add(row["establishment_id"])
        group = known_entities[(month, entity)]
        if group:
            grouped[month][group].add(row["establishment_id"])
    for month, members in entities.items():
        multi = {entity: sites for entity, sites in members.items() if len(sites) > 1}
        groups = grouped.get(month, {})
        if not multi and not groups:
            continue
        snapshot = by_month.get(month)
        if snapshot is None:
            raise LinkageRefusal("REGISTER_STRUCTURE_ABSENT")
        _shown_entities(multi, snapshot, link_key)
        _shown_groups(groups, snapshot, link_key)


def _shown_entities(
    multi: Mapping[str, set[str]], snapshot: RegisterMonth, link_key: bytes
) -> None:
    shown: dict[str, frozenset[str]] = {}
    for entity, listed in snapshot.legal_entity_establishments:
        key = keyed_token(link_key, "legal_entity", entity)
        member_set = frozenset(
            keyed_token(link_key, "establishment", item) for item in listed
        )
        if key in shown and shown[key] != member_set:
            raise LinkageRefusal("UNSHOWN_LEGAL_ENTITY")
        shown[key] = member_set
    for entity, sites in multi.items():
        if shown.get(entity) != frozenset(sites):
            raise LinkageRefusal("UNSHOWN_LEGAL_ENTITY")


def _shown_groups(
    groups: Mapping[str, set[str]], snapshot: RegisterMonth, link_key: bytes
) -> None:
    known = {
        frozenset(keyed_token(link_key, "establishment", item) for item in group)
        for group in snapshot.linked_groups
    }
    for members in groups.values():
        if frozenset(members) not in known:
            raise LinkageRefusal("UNSHOWN_GROUP")
