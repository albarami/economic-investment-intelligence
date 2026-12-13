"""Public bundle execution and BE-27 byte comparison."""

from collections.abc import Mapping
from datetime import date
from decimal import Decimal
from typing import Any

from eii_core.facts import Fact, fact_id
from eii_product.assistant.catalogue.schema import Catalogue
from eii_product.assistant.playbooks.models import Bundle, Evidence
from eii_product.assistant.playbooks.registry import Definition
from eii_product.assistant.templates.status import status_key
from eii_product.ledger.local import LocalLedger, tool_entry
from eii_product.store.protocol import ReleaseStore
from eii_product.store.registry import PACKAGED
from eii_product.tools.areas import canonical_json
from eii_product.tools.make_area import MakeAreaContext, ShapeMiss, make_area
from eii_product.tools.resolve import ResolveContext, resolve
from eii_product.tools.sector_facts import _read, sector_facts
from eii_product.tools.stage import stage


def comparable(value: object) -> object:
    """Remove precisely the BE-27 envelope exclusions, preserving list order."""
    if isinstance(value, date):
        return value.isoformat()
    if type(value) is float:
        return Decimal(str(value))
    if isinstance(value, Mapping):
        return {
            key: comparable(item)
            for key, item in value.items()
            if key not in {"engine", "call_id", "duration_ms", "timings"}
        }
    if isinstance(value, (list, tuple)):
        return [comparable(item) for item in value]
    return value


def require_identical(left: object, right: object) -> None:
    """A content or ordering difference fails the playbook proof."""
    if canonical_json(comparable(left)) != canonical_json(comparable(right)):
        raise ValueError("bundle_mismatch")


class UnregisteredShapes:
    """Shapes arrive with the later session-scoped shapes route."""

    def find(self, shape_id: str) -> ShapeMiss:
        return ShapeMiss("unknown")


def execute(
    store: ReleaseStore,
    definition: Definition,
    inputs: dict[str, Any],
    catalogue: Catalogue,
    ledger: LocalLedger,
    answer_id: str,
    *,
    area_context: MakeAreaContext | None = None,
) -> Bundle:
    """Execute the declared Public calls; verify the ledger before returning."""
    if ledger is None:
        raise ValueError("ledger_required")
    bundle = Bundle(store.release_id, dict(inputs), definition.name)
    context = area_context or MakeAreaContext(
        store.release_id, "public_only", definition.name, PACKAGED, UnregisteredShapes()
    )
    areas: list[str] = []
    entries = []
    for call in definition.calls:
        arguments = dict(call.arguments)
        identities: list[str] = []
        payload: object = None
        if call.tool == "resolve":
            arguments.update(text=inputs["activity"], lang=inputs["lang"])
            resolved = resolve(store, arguments, ResolveContext(PACKAGED))
            status, payload = resolved.status, resolved.payload
        elif call.tool == "make_area":
            pin = inputs["pin"]
            arguments.update(latitude=pin["lat"], longitude=pin["lon"])
            area = make_area(store, arguments, context)
            status, payload = area.status, area.payload
            area_id = None if area.payload is None else area.payload.get("area_id")
            if isinstance(area_id, str):
                areas.append(area_id)
        elif call.tool == "stage":
            if arguments["directive"] == "fly":
                arguments["target"] = dict(inputs["pin"])
            else:
                arguments["area_ids"] = list(areas)
            if arguments["directive"] == "rings" and not areas:
                status = "NO_DATA"
            else:
                result = stage(arguments, catalogue)
                status, payload = result["status"], result["payload"]
                bundle.stage.append(result["payload"]["directive"])
        else:
            arguments["activity"] = inputs["activity"]
            result = sector_facts(store, arguments)
            status, payload = result["status"], result["payload"]
            identities = [fact.fact_id for fact in result["facts"]]
            for fact in result["facts"]:
                lines = _read(store, "lineage", lineage=fact.lineage_ref)
                sources = _read(
                    store,
                    "sources",
                    sources=list(dict.fromkeys(row["source_id"] for row in lines)),
                )
                metric = unit_economics_metric(fact, inputs["activity"])
                bundle.facts[fact.fact_id] = Evidence(fact, metric, lines, sources)
            for block in result["blocks"]:
                bundle.cards.append(
                    dict(
                        card_id=call.key + "_" + str(len(bundle.cards)),
                        kind=block["block"],
                        status=block["status"],
                        fact_ids=block["fact_ids"],
                        caveat_keys=list(
                            dict.fromkeys(
                                key
                                for identity in block["fact_ids"]
                                for key in bundle.facts[identity].fact.caveat_keys
                            )
                        ),
                        template_key=status_key(block["status"]),
                    )
                )
        entry = tool_entry(
            answer_id=answer_id,
            tool=call.tool,
            arguments=arguments,
            release_id=store.release_id,
            engine=store.engine,
            status=status,
            fact_ids=identities,
        )
        ledger.write(entry)
        ledger.require_entry(entry)
        entries.append(entry)
        bundle.steps.append(
            {"key": call.key, "tool": call.tool, "status": status, "payload": payload}
        )
    ledger.require_entries(entries)
    return bundle


def unit_economics_metric(fact: Fact, activity: str) -> str:
    """Recover the closed C4 binding by its semantic identity, never its value."""
    matches = [
        key
        for key in (
            "compensation_percent",
            "surplus_percent",
            "goods_percent",
            "services_percent",
            "food",
            "beverages",
            "building_rent",
        )
        if fact.fact_id
        == fact_id(
            release_id=fact.release_id,
            metric_key=key,
            geography=fact.geography,
            period=fact.period,
            qualifiers={"activity": activity},
        )
    ]
    if len(matches) != 1:
        raise ValueError("fact_binding_invalid")
    return matches[0]
