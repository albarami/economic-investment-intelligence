"""Closed tool registry. make_area and resolve are the registered tools."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from eii_product.store.normalise import ToolResult
from eii_product.store.parity import ParityCase, ToolDescriptor
from eii_product.store.protocol import Param, ReleaseStore
from eii_product.tools.areas import canonical_json
from eii_product.tools.make_area import (
    QUERY_NAMES,
    MakeAreaContext,
    MakeAreaResult,
    canonical_payload,
    make_area,
)
from eii_product.tools.resolve import QUERY_NAMES as RESOLVE_QUERY_NAMES
from eii_product.tools.resolve import ResolveContext, ResolveResult, resolve

TOOL_KEY = "make_area"
RESOLVE_KEY = "resolve"


def tool_keys() -> tuple[str, ...]:
    """The closed list of registered tools."""
    return (TOOL_KEY, RESOLVE_KEY)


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


def resolve_parity_cases() -> tuple[ParityCase, ...]:
    """The pack's parity strings, each language, place and activity."""
    return (
        ParityCase(
            RESOLVE_KEY, (("text", "Lusail"), ("lang", "en"), ("kind", "place"))
        ),
        ParityCase(
            RESOLVE_KEY, (("text", "Lusail"), ("lang", "ar"), ("kind", "place"))
        ),
        ParityCase(
            RESOLVE_KEY,
            (("text", "Italian restaurant"), ("lang", "en"), ("kind", "activity")),
        ),
        ParityCase(
            RESOLVE_KEY,
            (("text", "Italian restaurant"), ("lang", "ar"), ("kind", "activity")),
        ),
    )


def resolve_descriptor(
    context: ResolveContext, payloads: list[bytes]
) -> ToolDescriptor:
    """Bind the context into ``run``. The placeholder carries no facts."""

    def run(store: ReleaseStore, inputs: Mapping[str, Param]) -> ToolResult:
        result = resolve(store, dict(inputs), context)
        payloads.append(_resolve_payload(result))
        return _resolve_placeholder(store, result)

    return ToolDescriptor(RESOLVE_KEY, run, RESOLVE_QUERY_NAMES)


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


def _resolve_payload(result: ResolveResult) -> bytes:
    body = {
        "status": result.status,
        "reason": result.reason,
        "payload": result.payload,
    }
    return canonical_json(body)


def _resolve_placeholder(store: ReleaseStore, result: ResolveResult) -> ToolResult:
    return ToolResult(
        store.engine,
        "resolve",
        0,
        RESOLVE_KEY,
        result.status,
        store.release_id,
        (),
    )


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
