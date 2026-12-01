"""Pure BACI observations and complete, caller-reviewed native row bindings."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType

from eii_custodian.publicdata.baci import contracts as baci_contracts
from eii_custodian.publicdata.benchmarks.config import digest_ok, require
from eii_custodian.publicdata.trade_reconciliation import Binding

COUNT_NAMES = frozenset(
    {
        "outside_target",
        "flow_not_selected",
        "origin_not_attributed",
        "published_aggregate",
    }
)


@dataclass(frozen=True)
class Observation:
    source_id: str
    role: str
    ordinal: int
    year: int
    flow: str
    partner_iso3: str
    product_code: str | None
    hs_revision: str


def _counts(**values: int) -> Mapping[str, int]:
    require(set(values) <= COUNT_NAMES, "activation_product")
    return MappingProxyType(dict(sorted(values.items())))


def baci_observations(
    release: baci_contracts.Release, *, target_code: str, flows: Sequence[str]
) -> tuple[tuple[Observation, ...], Mapping[str, int]]:
    countries = {row.country_code: row.iso3 for row in release.country}
    require(target_code in countries, "activation_country")
    require(set(flows) <= {"import", "export"}, "activation_flow")
    output = []
    outside = 0
    for ordinal, row in enumerate(release.trade):
        matched = False
        for flow in flows:
            endpoint, partner = (
                (row.importer_code, row.exporter_code)
                if flow == "import"
                else (row.exporter_code, row.importer_code)
            )
            if endpoint != target_code:
                continue
            matched = True
            iso3 = countries.get(partner)
            require(iso3 is not None, "activation_country")
            output.append(
                Observation(
                    row.source_id,
                    "baci",
                    ordinal,
                    row.year,
                    flow,
                    str(iso3),
                    row.hs_code,
                    row.hs_revision,
                )
            )
        if not matched:
            outside += 1
    return tuple(output), _counts(
        outside_target=outside, flow_not_selected=0, origin_not_attributed=0
    )


def baci_bindings(
    release: baci_contracts.Release,
    *,
    target_code: str,
    flows: Sequence[str],
    partners: Sequence[str],
    scopes: Sequence[str],
    years: Sequence[int],
    currency: str,
    scale: str,
    coverage_key: str,
    classification: str,
    evidence_sha256: str,
) -> tuple[Binding, ...]:
    """Bind every native row or refuse; classification and scale are caller-supplied."""
    require(
        bool(currency)
        and bool(scale)
        and bool(coverage_key)
        and bool(classification)
        and set(flows) <= {"import", "export"}
        and digest_ok(evidence_sha256),
        "baci_binding_argument",
    )
    countries = {row.country_code: row.iso3 for row in release.country}
    require(target_code in countries, "baci_target_not_in_dictionary")
    output = []
    for ordinal, row in enumerate(release.trade):
        matched = [
            flow
            for flow in flows
            if (row.importer_code if flow == "import" else row.exporter_code)
            == target_code
        ]
        require(bool(matched), "baci_row_outside_target")
        require(len(matched) <= 1, "baci_row_ambiguous_flow")
        for flow in matched:
            partner_code = row.exporter_code if flow == "import" else row.importer_code
            require(partner_code in countries, "baci_partner_not_in_dictionary")
            partner = countries.get(partner_code)
            require(
                partner is not None
                and partner in partners
                and row.year in years
                and row.hs_code in scopes,
                "baci_binding_outside_selection",
            )
            output.append(
                Binding(
                    source_id="cepii_baci",
                    role="baci",
                    row_key=str(ordinal),
                    partner=str(partner),
                    flow=flow,
                    year=row.year,
                    product_scope=row.hs_code,
                    coverage_key=coverage_key,
                    currency=currency,
                    scale=scale,
                    hs_revision=row.hs_revision,
                    classification=classification,
                    evidence_sha256=evidence_sha256,
                    target_code=target_code,
                    partner_code=partner_code,
                    native_flow=flow,
                )
            )
    return tuple(output)
