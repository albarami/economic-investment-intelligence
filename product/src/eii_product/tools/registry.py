"""Closed tool registry. This task registers make_area alone."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from eii_product.store.normalise import ToolResult
from eii_product.store.parity import ParityCase, ToolDescriptor
from eii_product.store.protocol import Param, ReleaseStore
from eii_product.tools.make_area import (
    QUERY_NAMES,
    MakeAreaContext,
    MakeAreaResult,
    canonical_payload,
    make_area,
)

TOOL_KEY = "make_area"


def tool_keys() -> tuple[str, ...]:
    """The closed list. A second tool is not registered here."""
    return (TOOL_KEY,)


def parity_cases(shape_id: str) -> tuple[ParityCase, ...]:
    """Public-only cases. The pin is a gazetteer key and the polygon a shape id."""
    return (
        ParityCase(
            TOOL_KEY,
            (("place_key", "SYN-pin"), ("mode", "walk"), ("cutoff", 5)),
        ),
        ParityCase(
            TOOL_KEY,
            (("place_key", "SYN-pin"), ("mode", "drive"), ("cutoff", 10)),
        ),
        ParityCase(TOOL_KEY, (("shape_id", shape_id),)),
    )


def require_cases(tools: Sequence[ToolDescriptor], cases: Sequence[ParityCase]) -> None:
    """Refuse a registered tool that has no parity case."""
    from eii_product.store.protocol import StoreRefusal

    covered = {case.tool for case in cases}
    for tool in tools:
        if tool.key not in covered:
            raise StoreRefusal("tool case missing")


def descriptor(context: MakeAreaContext, payloads: list[bytes]) -> ToolDescriptor:
    """Bind the context into ``run``. The placeholder carries no facts."""

    def run(store: ReleaseStore, inputs: Mapping[str, Param]) -> ToolResult:
        result = make_area(store, dict(inputs), context)
        payloads.append(canonical_payload(result))
        return _placeholder(store, result)

    return ToolDescriptor(TOOL_KEY, run, QUERY_NAMES)


def _placeholder(store: ReleaseStore, result: MakeAreaResult) -> ToolResult:
    return ToolResult(
        store.engine,
        "make_area",
        0,
        TOOL_KEY,
        result.status,
        store.release_id,
        (),
    )
