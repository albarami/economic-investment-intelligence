"""SYN-08 list of one-at-a-time runs, and the settings file of one run.

This module lists the runs and writes the settings of one run. It builds no
small world, holds no size, counts no repeats, computes no figure and writes
no report. It opens no file, writes nothing and starts nothing. Reading and
every check of a settings file stay with ``validate_manifest``.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

import yaml

from eii_custodian.worldgen.calibration.manifest import (
    Manifest,
    Parameter,
    PublicAnchor,
    validate_manifest,
)
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.sealed import sha256

REFUSALS = frozenset(
    {
        "SWEEP_SHAPE",
        "SWEEP_DUPLICATE",
        "SWEEP_PARENT",
        "SWEEP_KEY",
        "SWEEP_ANCHORED",
        "SWEEP_PINNED",
        "SWEEP_VALUE",
        "SWEEP_PLACE",
        "SWEEP_REPLACE",
        "SWEEP_PROOF",
    }
)
_BLOCK = frozenset({"|", ">"})


class SweepError(WorldRefusal):
    """Only sweep refusals cross this boundary."""

    def __init__(self, code: str) -> None:
        super().__init__(
            code if type(code) is str and code in REFUSALS else "SWEEP_SHAPE"
        )


@dataclass(frozen=True, slots=True)
class SweepRun:
    """One listed run: key, place in the list, value, default flag, parent hash."""

    key: str
    place: int
    value: str | int | bool | Decimal
    is_default: bool
    sha256: str


def _number(value: object) -> Decimal | None:
    if type(value) is bool:
        return None
    if type(value) is int:
        return Decimal(value)
    if type(value) is Decimal:
        return value if value.is_finite() else None
    if type(value) is str:
        try:
            number = Decimal(value)
        except InvalidOperation:
            return None
        return number if number.is_finite() else None
    return None


def _same_listed(left: object, right: object) -> bool:
    if left == right and type(left) is type(right):
        return True
    if left == right:
        return True
    first, second = _number(left), _number(right)
    return first is not None and second is not None and first == second


def _refuse_duplicates(sweep: tuple[str | int | bool | Decimal, ...]) -> None:
    seen: list[str | int | bool | Decimal] = []
    for item in sweep:
        if any(_same_listed(item, prior) for prior in seen):
            raise SweepError("SWEEP_DUPLICATE")
        seen.append(item)


def sweep_runs(manifest: Manifest) -> tuple[tuple[SweepRun, ...], tuple[str, ...]]:
    """One run per listed value of each assumed setting; pinned keys named apart."""
    if type(manifest) is not Manifest:
        raise SweepError("SWEEP_SHAPE")
    runs: list[SweepRun] = []
    pinned: list[str] = []
    for entry in manifest.parameters:
        if entry.status == "ANCHORED":
            continue
        if not entry.sweep:
            pinned.append(entry.key)
            continue
        _refuse_duplicates(entry.sweep)
        for place, value in enumerate(entry.sweep):
            runs.append(
                SweepRun(
                    entry.key,
                    place,
                    value,
                    value == entry.value,
                    manifest.sha256,
                )
            )
    return tuple(runs), tuple(pinned)


def _entry(manifest: Manifest, key: str) -> Parameter:
    for item in manifest.parameters:
        if item.key == key:
            return item
    raise SweepError("SWEEP_KEY")


def _nodes(document: yaml.MappingNode, key: str) -> tuple[yaml.Node, yaml.SequenceNode]:
    for key_node, row in document.value:
        if key_node.value != key or not isinstance(row, yaml.MappingNode):
            continue
        value_node = None
        sweep_node = None
        for field, child in row.value:
            if field.value == "value":
                value_node = child
            elif field.value == "sweep":
                sweep_node = child
        if value_node is None or not isinstance(sweep_node, yaml.SequenceNode):
            raise SweepError("SWEEP_REPLACE")
        return value_node, sweep_node
    raise SweepError("SWEEP_KEY")


def _shared(node: yaml.Node, root: yaml.Node) -> bool:
    stack = [root]
    seen: set[int] = set()
    hits = 0
    while stack:
        current = stack.pop()
        ident = id(current)
        if ident in seen:
            if current is node:
                hits += 1
            continue
        seen.add(ident)
        if current is node:
            hits += 1
        if isinstance(current, yaml.MappingNode):
            for left, right in current.value:
                stack.append(left)
                stack.append(right)
        elif isinstance(current, yaml.SequenceNode):
            stack.extend(current.value)
    return hits > 1


def _scalar_text(text: str, node: yaml.Node) -> str:
    if not isinstance(node, yaml.ScalarNode) or node.style in _BLOCK:
        raise SweepError("SWEEP_REPLACE")
    raw = text[node.start_mark.index : node.end_mark.index]
    stripped = raw.lstrip()
    if not raw or stripped.startswith(("&", "*")) or "&" in raw or "*" in raw:
        raise SweepError("SWEEP_REPLACE")
    return raw


def _proof(
    parent: Manifest,
    changed: Manifest,
    run: SweepRun,
) -> None:
    if len(parent.parameters) != len(changed.parameters):
        raise SweepError("SWEEP_PROOF")
    differed = 0
    for left, right in zip(parent.parameters, changed.parameters, strict=True):
        if left.key != right.key or left.status != right.status:
            raise SweepError("SWEEP_PROOF")
        if left.source_ids != right.source_ids or left.sweep != right.sweep:
            raise SweepError("SWEEP_PROOF")
        if left.value != right.value:
            differed += 1
            if left.key != run.key or right.value != run.value:
                raise SweepError("SWEEP_PROOF")
    if run.is_default:
        if differed != 0 or changed.sha256 != parent.sha256:
            raise SweepError("SWEEP_PROOF")
        return
    if differed != 1:
        raise SweepError("SWEEP_PROOF")


def settings_for_run(
    body: bytes, sources: tuple[PublicAnchor, ...], run: SweepRun
) -> bytes:
    """Parent bytes with this one listed value in place of the default."""
    parent = validate_manifest(body, sources)
    if type(run) is not SweepRun or type(run.key) is not str:
        raise SweepError("SWEEP_SHAPE")
    if type(run.place) is not int or type(run.is_default) is not bool:
        raise SweepError("SWEEP_SHAPE")
    if type(run.sha256) is not str or sha256(body) != run.sha256:
        raise SweepError("SWEEP_PARENT")
    if parent.sha256 != run.sha256:
        raise SweepError("SWEEP_PARENT")
    entry = _entry(parent, run.key)
    if entry.status == "ANCHORED":
        raise SweepError("SWEEP_ANCHORED")
    if not entry.sweep:
        raise SweepError("SWEEP_PINNED")
    _refuse_duplicates(entry.sweep)
    if not any(_same_listed(run.value, item) for item in entry.sweep):
        raise SweepError("SWEEP_VALUE")
    if run.place < 0 or run.place >= len(entry.sweep):
        raise SweepError("SWEEP_PLACE")
    listed = entry.sweep[run.place]
    if not _same_listed(listed, run.value):
        raise SweepError("SWEEP_PLACE")
    if run.is_default != (listed == entry.value or _same_listed(listed, entry.value)):
        raise SweepError("SWEEP_PLACE")
    if run.is_default:
        _proof(parent, parent, run)
        return body
    try:
        text = body.decode()
        document = yaml.compose(text, Loader=yaml.SafeLoader)
        if not isinstance(document, yaml.MappingNode):
            raise SweepError("SWEEP_REPLACE")
        value_node, sweep_node = _nodes(document, run.key)
        if run.place >= len(sweep_node.value):
            raise SweepError("SWEEP_REPLACE")
        item = sweep_node.value[run.place]
        if _shared(value_node, document) or _shared(item, document):
            raise SweepError("SWEEP_REPLACE")
        replacement = _scalar_text(text, item)
        start, end = value_node.start_mark.index, value_node.end_mark.index
        _scalar_text(text, value_node)
        changed_text = text[:start] + replacement + text[end:]
        changed = changed_text.encode()
    except SweepError:
        raise
    except (UnicodeError, yaml.YAMLError, TypeError, ValueError, AttributeError):
        pass
    else:
        after = validate_manifest(changed, sources)
        _proof(parent, after, run)
        return changed
    raise SweepError("SWEEP_REPLACE")
