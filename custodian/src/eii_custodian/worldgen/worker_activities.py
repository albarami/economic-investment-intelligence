"""Document 05, Dimensions. Read the stated job schedules without inferring any."""

from itertools import product
from typing import Literal, cast

import yaml

from eii_custodian.mobility.door import UNREAD_SCALARS, YAML_MAPPING, YAML_TEXT
from eii_custodian.mobility.models import WORKER_ACTIVITIES
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.isic import IsicReference
from eii_custodian.worldgen.residence.parameters import GROUPS
from eii_custodian.worldgen.sealed import sha256


def _document(body: bytes) -> object:
    # Keep the nodes. Constructing a dict first would silently choose a duplicate.
    try:
        return yaml.compose(body.decode(), Loader=yaml.SafeLoader)
    except (yaml.YAMLError, *UNREAD_SCALARS, RecursionError):
        pass
    raise WorldRefusal("activity_yaml")


def _text(node: object) -> str | None:
    if isinstance(node, yaml.ScalarNode) and node.tag == YAML_TEXT:
        return cast(str, node.value)
    return None


def _mapping(node: object) -> dict[str, object]:
    """Inspect just this level, without expanding merges or constructing values."""
    if not isinstance(node, yaml.MappingNode) or node.tag != YAML_MAPPING:
        raise WorldRefusal("activity_mapping")
    fields: dict[str, object] = {}
    for key, value in node.value:
        name = _text(key)
        if name is None:
            raise WorldRefusal("activity_key")
        if name in fields:
            raise WorldRefusal("activity_duplicate")
        fields[name] = value
    return fields


def _kind(node: object) -> str:
    kind = _text(node)
    if kind is None or kind not in WORKER_ACTIVITIES:
        raise WorldRefusal("activity_kind")
    return kind


def _entry(node: object, alternative: bool) -> str:
    fields = _mapping(node)
    if fields.keys() - {"kind", "reason", "other"}:
        raise WorldRefusal("activity_field")
    reason = _text(fields.get("reason"))
    if not reason or not reason.strip():
        raise WorldRefusal("activity_reason")
    kind = _kind(fields.get("kind"))
    if "other" not in fields:
        return kind
    other = _kind(fields["other"])
    if other == kind:
        raise WorldRefusal("activity_same")
    return other if alternative else kind


def read_worker_activities(
    body: bytes,
    expected_sha256: str,
    isic: IsicReference,
    *,
    status: Literal["ACCEPTED", "PROPOSED"] = "ACCEPTED",
    alternative: bool = False,
) -> dict[tuple[str, str], str]:
    """Check the handed bytes against the caller's pin and the world ISIC reference.

    Only invented trials request PROPOSED. Both readings must be valid even
    when the caller asks for the primary schedule alone.
    """
    if (
        type(body) is not bytes
        or type(expected_sha256) is not str
        or sha256(body) != expected_sha256
    ):
        raise WorldRefusal("activity_digest")
    if type(isic) is not IsicReference or not isic.sections:
        raise WorldRefusal("activity_reference")
    if type(alternative) is not bool:
        raise WorldRefusal("activity_reading")
    table = _mapping(_document(body))
    if table.keys() - {"status", "groups"}:
        raise WorldRefusal("activity_field")
    if (
        type(status) is not str
        or status not in ("ACCEPTED", "PROPOSED")
        or _text(table.get("status")) != status
    ):
        raise WorldRefusal("activity_status")

    result = {}
    for group, rows in _mapping(table.get("groups")).items():
        if group not in GROUPS:
            raise WorldRefusal("activity_group")
        for section, row in _mapping(rows).items():
            if section not in isic.sections:
                raise WorldRefusal("activity_section")
            result[group, section] = _entry(row, alternative)
    if not set(product(GROUPS, isic.sections)) <= result.keys():
        raise WorldRefusal("activity_missing")
    return result
