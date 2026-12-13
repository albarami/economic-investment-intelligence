"""Closed Comtrade policy, request descriptors and key-free failure text."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import cast
from urllib.parse import quote

from eii_custodian.publicdata.fetch.allowlist import approve_closed, canonical_https
from eii_custodian.publicdata.fetch.receipts import sha256_hex

SOURCE_ID = "un_comtrade"
HEADER_NAME = "Ocp-Apim-Subscription-Key"
QATAR_REPORTER = "QAT"
PARSER_METHOD = "comtrade.parse"
PARSER_VERSION = "1"
SCHEMA_VERSION = 1
NOT_STATED_BASIS = "not_stated_by_publisher"
NOT_STATED_WORDS = "not stated by the publisher"
CALENDAR_DAY = "calendar_day"
KEYED_SLOT = "keyed_slot"
# PO-S2-80 under decision 0155 item 4: the reset rule and the quota scope may be
# recorded as not stated, only with the reading that found them absent. Such a
# policy admits assembly from held answers only, never a live fetch plan.
NOT_STATED = "not_stated"
NOT_STATED_FIELDS = ("reset_rule", "quota_scope")
_ABSENCE_FIELDS = frozenset({"basis", "reading_key", "reading_sha256"})
_READING_KEY = re.compile(r"\A[a-z0-9_]+\Z")
PERIOD_YEAR_LENGTH = 4
PERIOD_MONTH_LENGTH = 7
DAY_LENGTH = 10
FORBIDDEN_FAMILIES = frozenset({"deliver", "bulk", "async"})
REVIEWED_SUBDIVISIONS = frozenset({"product"})
API_CLASSES = frozenset({"keyed", "public"})
ROLES = frozenset({"reporter", "mirror"})
FREQUENCIES = frozenset({"annual", "monthly"})
_DATE_TEXT = re.compile(r"\A\d{4}-\d{2}-\d{2}\Z")
_YEAR_TEXT = re.compile(r"\A\d{4}\Z")
_MONTH_TEXT = re.compile(r"\A\d{4}-\d{2}\Z")
_SHA = re.compile(r"\A[0-9a-f]{64}\Z")

POLICY_FIELDS = frozenset(
    {
        "confirmed",
        "version",
        "verified_on",
        "evidence_url",
        "evidence_sha256",
        "access_tier",
        "endpoint_templates",
        "allowed_redirect_hosts",
        "daily_calls",
        "keyed_record_limit",
        "public_record_limit",
        "reset_rule",
        "quota_scope",
        "daily_exhaustion_signal",
        "reporter_key",
        "mirror_partner_keys",
        "frequencies",
        "periods",
        "flows",
        "chapters",
        "subdivision_fields",
        "subdivision_values",
        "chapter_products",
        "response_schema",
        "count_bounds",
        "expected_last_periods",
        "schema_reviewed",
        "classification_revisions",
        "measure_units",
        "value_precision",
        "value_scale",
        "price_amount",
        "price_currency",
        "price_retrieved_on",
        "price_source",
        "price_unavailable_reason",
    }
)
TEMPLATE_FIELDS = frozenset({"api_class", "family", "host", "path"})
SCHEMA_FIELDS = frozenset(
    {
        "record_array",
        "count_field",
        "truncation_field",
        "error_field",
        "reporter_field",
        "partner_field",
        "partner2_field",
        "period_field",
        "flow_field",
        "product_field",
        "value_field",
        "quantity_field",
        "flag_field",
        "classification_field",
        "revision_field",
        "aggregation_field",
        "customs_field",
        "transport_field",
        "valuation_field",
    }
)


class PolicyError(Exception):
    """The policy document is not acceptable."""

    def __init__(self, detail: str) -> None:
        self.detail = detail
        super().__init__(detail)


@dataclass(frozen=True)
class SafeRefusal(Exception):
    """A failure whose text is the source, a canonical URL, the check and an endpoint id."""

    check: str
    safe_url: str
    endpoint_id: str
    source_id: str = SOURCE_ID

    def __str__(self) -> str:
        return (
            f"{self.source_id} {self.safe_url} {self.check} endpoint={self.endpoint_id}"
        )


@dataclass(frozen=True)
class EndpointTemplate:
    """One allow-listed host and path for an API class. No query is stored."""

    api_class: str
    family: str
    host: str
    path: str


@dataclass(frozen=True)
class ResponseSchema:
    """Reviewed field names; a null truncation reader means explicitly not stated."""

    record_array: str
    count_field: str
    truncation_field: str | None
    error_field: str
    reporter_field: str
    partner_field: str
    partner2_field: str
    period_field: str
    flow_field: str
    product_field: str
    value_field: str
    quantity_field: str
    flag_field: str
    classification_field: str
    revision_field: str
    aggregation_field: str
    customs_field: str
    transport_field: str
    valuation_field: str


@dataclass(frozen=True)
class CountBounds:
    """Inclusive row-count bounds. The policy is canonical."""

    minimum: int
    maximum: int


@dataclass(frozen=True)
class StatedAbsence:
    """The cited reading that found a policy field not stated by the publisher."""

    reading_key: str
    reading_sha256: str

    def __post_init__(self) -> None:
        """Validate a parsed or directly built citation by the same rule."""
        _check_reading(self.reading_key, self.reading_sha256)


@dataclass(frozen=True)
class UnconfirmedPolicy:
    """A registry policy that the lead has not activated."""

    confirmed: bool = False


@dataclass(frozen=True)
class Policy:
    """One activated closed policy. Limits and the selection are registry facts."""

    version: str
    verified_on: str
    evidence_url: str
    evidence_sha256: str
    access_tier: str
    endpoint_templates: tuple[EndpointTemplate, ...]
    allowed_redirect_hosts: tuple[str, ...]
    daily_calls: int
    keyed_record_limit: int
    public_record_limit: int
    reset_rule: str
    quota_scope: str
    daily_exhaustion_signal: str
    reporter_key: str
    mirror_partner_keys: tuple[str, ...]
    frequencies: tuple[str, ...]
    periods: tuple[str, ...]
    flows: tuple[str, ...]
    chapters: tuple[str, ...]
    subdivision_fields: tuple[str, ...]
    subdivision_values: tuple[tuple[str, tuple[str, ...]], ...]
    chapter_products: tuple[tuple[str, tuple[str, ...]], ...] | None
    response_schema: ResponseSchema
    count_bounds: CountBounds
    expected_last_periods: tuple[str, ...]
    schema_reviewed: bool
    classification_revisions: tuple[str, ...]
    measure_units: tuple[tuple[str, str], ...]
    value_precision: int
    value_scale: int
    price_amount: str
    price_currency: str
    price_retrieved_on: str
    price_source: str
    price_unavailable_reason: str
    confirmed: bool = True
    reset_rule_reading: StatedAbsence | None = None
    quota_scope_reading: StatedAbsence | None = None

    def __post_init__(self) -> None:
        """Hold the not-stated invariant for parsed and directly built policies."""
        _check_absences(
            (
                (self.reset_rule, self.reset_rule_reading),
                (self.quota_scope, self.quota_scope_reading),
            )
        )

    @property
    def held_only(self) -> bool:
        """Return whether the policy admits held-answer assembly only."""
        return self.reset_rule == NOT_STATED

    def limit_for(self, api_class: str) -> int:
        """Return the per-call record cap of one API class."""
        if api_class == "public":
            return self.public_record_limit
        return self.keyed_record_limit

    def template(self, api_class: str, family: str) -> EndpointTemplate | None:
        """Return the template for one class and family, if it is listed."""
        for item in self.endpoint_templates:
            if item.api_class == api_class and item.family == family:
                return item
        return None


@dataclass(frozen=True)
class Descriptor:
    """A closed request. Transport builds the address from this and the policy."""

    api_class: str
    endpoint_family: str
    series_role: str
    reporter_code: str
    partner_code: str
    frequency: str
    period: str
    flow_code: str
    chapter: str
    classification_revisions: tuple[str, ...]
    subdivision: tuple[tuple[str, str], ...] = ()

    def endpoint_id(self) -> str:
        """Return a stable identifier that is not an address."""
        parts = (
            self.api_class,
            self.endpoint_family,
            self.series_role,
            self.reporter_code,
            self.partner_code,
            self.frequency,
            self.period,
            self.flow_code,
            self.chapter,
            _dump(self.classification_revisions).decode("utf-8"),
        )
        extra = ",".join(f"{name}={value}" for name, value in self.subdivision)
        return "/".join(parts) + ("/" + extra if extra else "")

    def selectors(self) -> tuple[tuple[str, str], ...]:
        """Return the closed query selectors in a fixed order."""
        base = (
            ("chapter", self.chapter),
            ("flow", self.flow_code),
            ("frequency", self.frequency),
            ("partner", self.partner_code),
            ("period", self.period),
            ("reporter", self.reporter_code),
            ("role", self.series_role),
        )
        return base + tuple(sorted(self.subdivision))


def parse_policy(raw: object) -> Policy | UnconfirmedPolicy:
    """Parse a registry policy. Unknown fields are refused. Incomplete stays unconfirmed."""
    if not isinstance(raw, dict):
        raise PolicyError("comtrade_policy is not a map")
    unknown = set(raw) - POLICY_FIELDS
    if unknown:
        raise PolicyError(
            "unknown comtrade_policy field "
            + ",".join(sorted(str(item) for item in unknown))
        )
    confirmed = raw.get("confirmed")
    if confirmed is False:
        if set(raw) - {"confirmed"}:
            raise PolicyError("unconfirmed policy has fields")
        return UnconfirmedPolicy()
    if confirmed is not True:
        raise PolicyError("confirmed is not a boolean")
    return _activated(raw)


def activation_check(
    policy: Policy | UnconfirmedPolicy | None,
    *,
    row_count_min: int | None,
    row_count_max: int | None,
    period_first: str,
    period_last: str,
    licence_basis: str,
    decision_record: str,
) -> str | None:
    """Return the failed check, or None when the row matches the canonical policy.

    This is the live-fetch activation. A policy whose reset rule and quota scope
    are not stated is refused with ``held_only``: no budget can be planned.
    """
    return _activation(
        policy,
        held=False,
        row_count_min=row_count_min,
        row_count_max=row_count_max,
        period_first=period_first,
        period_last=period_last,
        licence_basis=licence_basis,
        decision_record=decision_record,
    )


def held_activation_check(
    policy: Policy | UnconfirmedPolicy | None,
    *,
    row_count_min: int | None,
    row_count_max: int | None,
    period_first: str,
    period_last: str,
    licence_basis: str,
    decision_record: str,
) -> str | None:
    """Return the failed check for assembly from held answers only, or None.

    Every live check stays, except that a reset rule and a quota scope both
    recorded as not stated, each with its cited reading, are admitted.
    """
    return _activation(
        policy,
        held=True,
        row_count_min=row_count_min,
        row_count_max=row_count_max,
        period_first=period_first,
        period_last=period_last,
        licence_basis=licence_basis,
        decision_record=decision_record,
    )


def _activation(
    policy: Policy | UnconfirmedPolicy | None,
    *,
    held: bool,
    row_count_min: int | None,
    row_count_max: int | None,
    period_first: str,
    period_last: str,
    licence_basis: str,
    decision_record: str,
) -> str | None:
    if not isinstance(policy, Policy) or not policy.confirmed:
        return "metadata_unconfirmed"
    if licence_basis != "provider_terms" or decision_record != "":
        return "licence_basis"
    if (
        row_count_min != policy.count_bounds.minimum
        or row_count_max != policy.count_bounds.maximum
    ):
        return "count_bounds"
    first, last = period_ends(policy.periods)
    if period_first != first or period_last != last:
        return "period_bounds"
    if not _frequencies_match(policy):
        return "period_frequency"
    if policy.held_only:
        if not held:
            return "held_only"
    else:
        if policy.reset_rule != CALENDAR_DAY:
            return "reset_rule"
        if policy.quota_scope != KEYED_SLOT:
            return "quota_scope"
    if policy.schema_reviewed is not True:
        return "schema_pending"
    if "product" in policy.subdivision_fields and not _chapter_mapping_ready(policy):
        return "chapter_products_pending"
    return None


COMPLETENESS_SELECTORS = (
    "type",
    "frequency",
    "classification",
    "period",
    "reporter",
    "commodity",
    "flow",
    "partner",
    "second_partner",
    "customs",
    "transport_mode",
    "aggregation",
    "breakdown",
)
COMPLETENESS_REFUSALS = (
    "cap_unknown",
    "count_missing",
    "count_ambiguous",
    "selector_mismatch",
    "vintage_mismatch",
    "count_at_cap",
    "data_capped",
    "record_count_mismatch",
)
CONSISTENT_BELOW_CAP = "consistent_below_cap"


def selection_completeness(
    *,
    tier_limit: int | None,
    max_records: int | None,
    count_answer: Mapping[str, object] | None,
    count_selectors: Mapping[str, object],
    data_selectors: Mapping[str, object],
    count_run: str,
    data_run: str,
    count_marker: str | None,
    data_marker: str | None,
    count_first: bool,
    data_record_count: int,
) -> str:
    """A passing pair is consistent below the cap, never complete.

    The caller supplies tier_limit from the held subscriptions page: None when
    that page states no per-call limit for the key's tier. All counts and limits
    have units of records for one selection and call (decision 0149, Option A).
    """
    if tier_limit is None:
        return "cap_unknown"
    cap = min(max_records, tier_limit) if max_records is not None else tier_limit
    if count_answer is None or type(count_answer.get("count")) is not int:
        return "count_missing"
    if (
        sum(isinstance(key, str) and key.casefold() == "count" for key in count_answer)
        > 1
    ):
        return "count_ambiguous"
    if any(
        (name in count_selectors) != (name in data_selectors)
        or type(count_selectors.get(name)) is not type(data_selectors.get(name))
        or count_selectors.get(name) != data_selectors.get(name)
        for name in COMPLETENESS_SELECTORS
    ):
        return "selector_mismatch"
    if (
        count_run != data_run
        or (count_marker is None) != (data_marker is None)
        or count_marker != data_marker
        or (count_marker is None and data_marker is None and not count_first)
    ):
        return "vintage_mismatch"
    count = cast(int, count_answer["count"])
    if count >= cap:
        return "count_at_cap"
    if data_record_count == cap:
        return "data_capped"
    if data_record_count != count:
        return "record_count_mismatch"
    return CONSISTENT_BELOW_CAP


def _chapter_mapping_ready(policy: Policy) -> bool:
    """Return whether every selected chapter has reviewed product children."""
    if policy.chapter_products is None:
        return False
    mapped = dict(policy.chapter_products)
    return all(bool(mapped.get(chapter)) for chapter in policy.chapters)


def products_for(policy: Policy, chapter: str) -> tuple[str, ...]:
    """Return the reviewed products of one chapter. A pending mapping yields none."""
    if policy.chapter_products is None:
        return ()
    return dict(policy.chapter_products).get(chapter, ())


def period_ends(periods: tuple[str, ...]) -> tuple[str, str]:
    """Return the earliest and latest period. The policy list is the selection."""
    ordered = tuple(sorted(periods))
    return ordered[0], ordered[-1]


def direction_ok(policy: Policy, descriptor: Descriptor) -> bool:
    """Reporter requests use Qatar. Mirror requests use the partner, with Qatar as partner."""
    if descriptor.series_role == "reporter":
        return (
            descriptor.reporter_code == policy.reporter_key
            and descriptor.partner_code in policy.mirror_partner_keys
        )
    if descriptor.series_role == "mirror":
        return (
            descriptor.reporter_code in policy.mirror_partner_keys
            and descriptor.partner_code == policy.reporter_key
        )
    return False


def safe_url(policy: Policy, descriptor: Descriptor) -> str:
    """Return the canonical URL, or a host-only URL when the family is not a template."""
    template = policy.template(descriptor.api_class, descriptor.endpoint_family)
    if template is None:
        host = policy.endpoint_templates[0].host
        return canonical_https(host, "/refused", ())
    return canonical_https(template.host, template.path, descriptor.selectors())


def url_approved(policy: Policy, descriptor: Descriptor) -> bool:
    """Return whether the canonical URL is on the policy hosts with those selectors."""
    template = policy.template(descriptor.api_class, descriptor.endpoint_family)
    if template is None:
        return False
    if template.family in FORBIDDEN_FAMILIES:
        return False
    url = canonical_https(template.host, template.path, descriptor.selectors())
    hosts = frozenset(item.host for item in policy.endpoint_templates)
    decision = approve_closed(url, hosts=hosts, selectors=descriptor.selectors())
    return decision.ok


def refusal_hiding(
    policy: Policy, descriptor: Descriptor, check: str, secret: str
) -> SafeRefusal:
    """Build a refusal whose rendered fields cannot carry a credential."""
    return refusal(policy, descriptor, check, secret)


def refusal(
    policy: Policy, descriptor: Descriptor, check: str, secret: str = ""
) -> SafeRefusal:
    """Build a refusal. A secret is removed before any descriptor field is rendered."""
    if _descriptor_holds(descriptor, secret):
        return SafeRefusal(check, "https://invalid.example/refused", "redacted")
    try:
        url = safe_url(policy, descriptor)
    except ValueError:
        url = "https://invalid.example/refused"
    endpoint = descriptor.endpoint_id()
    if _text_holds(url, secret) or _text_holds(endpoint, secret):
        return SafeRefusal(check, "https://invalid.example/refused", "redacted")
    return SafeRefusal(check, url, endpoint)


def _text_holds(text: str, secret: str) -> bool:
    if secret == "":
        return False
    encoded = quote(secret, safe="")
    return secret in text or (encoded != secret and encoded in text)


def _descriptor_holds(descriptor: Descriptor, secret: str) -> bool:
    if secret == "":
        return False
    parts = (
        descriptor.api_class,
        descriptor.endpoint_family,
        descriptor.series_role,
        descriptor.reporter_code,
        descriptor.partner_code,
        descriptor.frequency,
        descriptor.period,
        descriptor.flow_code,
        descriptor.chapter,
    )
    extra = tuple(name for name, _value in descriptor.subdivision) + tuple(
        value for _name, value in descriptor.subdivision
    )
    return any(
        _text_holds(part, secret)
        for part in parts + descriptor.classification_revisions + extra
    )


def policy_sha256(policy: Policy) -> str:
    """Hash the canonical policy. The selection is included, so a change is visible."""
    return sha256_hex(_dump(_policy_payload(policy)))


def selection_sha256(policy: Policy) -> str:
    """Hash only the closed selection. It is never taken from a fetched ranking."""
    payload = {
        "chapters": list(policy.chapters),
        "flows": list(policy.flows),
        "frequencies": list(policy.frequencies),
        "partners": list(policy.mirror_partner_keys),
        "periods": list(policy.periods),
        "revisions": list(policy.classification_revisions),
        "reporter": policy.reporter_key,
    }
    return sha256_hex(_dump(payload))


def contains_secret(text: str, secret: str) -> bool:
    """Return whether text holds a non-empty secret. The empty string is never a secret."""
    if secret == "":
        return False
    return secret in text


def _activated(raw: Mapping[object, object]) -> Policy:
    missing = POLICY_FIELDS - set(raw)
    if missing:
        raise PolicyError(
            "missing comtrade_policy field "
            + ",".join(sorted(str(item) for item in missing))
        )
    daily = _positive(raw, "daily_calls")
    keyed = _positive(raw, "keyed_record_limit")
    public = _positive(raw, "public_record_limit")
    precision = _positive(raw, "value_precision")
    scale = _non_negative(raw, "value_scale")
    if scale >= precision:
        raise PolicyError("value_scale is not below precision")
    bounds = _bounds(raw.get("count_bounds"))
    templates = _templates(raw.get("endpoint_templates"))
    schema = _schema(raw.get("response_schema"))
    frequencies = _choice_list(raw, "frequencies", FREQUENCIES)
    periods = _periods(raw.get("periods"), frequencies)
    partners = _text_list(raw, "mirror_partner_keys")
    reporter = _text_value(raw, "reporter_key")
    if reporter == "" or reporter in partners:
        raise PolicyError("reporter_key")
    measures = _pairs(raw.get("measure_units"))
    subdivisions = _subdivision(
        raw.get("subdivision_fields"), raw.get("subdivision_values")
    )
    chapter_products = _chapter_products(raw.get("chapter_products"))
    verified = _text_value(raw, "verified_on")
    if _DATE_TEXT.fullmatch(verified) is None:
        raise PolicyError("verified_on is not a date")
    evidence_hash = _text_value(raw, "evidence_sha256")
    if _SHA.fullmatch(evidence_hash) is None:
        raise PolicyError("evidence_sha256")
    reset_rule, reset_reading = _stated_or_absent(raw, "reset_rule")
    quota_scope, quota_reading = _stated_or_absent(raw, "quota_scope")
    _check_absences(((reset_rule, reset_reading), (quota_scope, quota_reading)))
    price_on = _text_value(raw, "price_retrieved_on")
    if price_on and _DATE_TEXT.fullmatch(price_on) is None:
        raise PolicyError("price_retrieved_on is not a date")
    amount = _text_value(raw, "price_amount")
    reason = _text_value(raw, "price_unavailable_reason")
    if amount == "" and reason == "":
        raise PolicyError("price evidence")
    if amount != "" and reason != "":
        raise PolicyError("price evidence")
    return Policy(
        version=_text_value(raw, "version"),
        verified_on=verified,
        evidence_url=_text_value(raw, "evidence_url"),
        evidence_sha256=evidence_hash,
        access_tier=_text_value(raw, "access_tier"),
        endpoint_templates=templates,
        allowed_redirect_hosts=_text_list(raw, "allowed_redirect_hosts"),
        daily_calls=daily,
        keyed_record_limit=keyed,
        public_record_limit=public,
        reset_rule=reset_rule,
        quota_scope=quota_scope,
        daily_exhaustion_signal=_text_value(raw, "daily_exhaustion_signal"),
        reporter_key=reporter,
        mirror_partner_keys=partners,
        frequencies=frequencies,
        periods=periods,
        flows=_text_list(raw, "flows"),
        chapters=_text_list(raw, "chapters"),
        subdivision_fields=subdivisions[0],
        subdivision_values=subdivisions[1],
        chapter_products=chapter_products,
        response_schema=schema,
        count_bounds=bounds,
        expected_last_periods=_expected_periods(raw.get("expected_last_periods")),
        schema_reviewed=_reviewed(raw.get("schema_reviewed")),
        classification_revisions=_revisions(raw.get("classification_revisions")),
        measure_units=measures,
        value_precision=precision,
        value_scale=scale,
        price_amount=amount,
        price_currency=_text_value(raw, "price_currency"),
        price_retrieved_on=price_on,
        price_source=_text_value(raw, "price_source"),
        price_unavailable_reason=reason,
        reset_rule_reading=reset_reading,
        quota_scope_reading=quota_reading,
    )


def _stated_or_absent(
    raw: Mapping[object, object], name: str
) -> tuple[str, StatedAbsence | None]:
    value = raw.get(name)
    if isinstance(value, str):
        if value in {NOT_STATED, NOT_STATED_BASIS}:
            raise PolicyError("not_stated_reading_missing")
        return value, None
    if not isinstance(value, dict):
        raise PolicyError(name)
    if set(value) - _ABSENCE_FIELDS:
        raise PolicyError("not_stated_mixed")
    if value.get("basis") != NOT_STATED_BASIS:
        raise PolicyError("not_stated_reading")
    key = value.get("reading_key")
    digest = value.get("reading_sha256")
    return NOT_STATED, StatedAbsence(cast(str, key), cast(str, digest))


def _check_reading(key: object, digest: object) -> None:
    # Missing first, by identity and equality only: a list or a map is never
    # hashed, so an unhashable member refuses as a PolicyError, not a TypeError.
    if key is None or key == "" or digest is None or digest == "":
        raise PolicyError("not_stated_reading_missing")
    if not isinstance(key, str) or _READING_KEY.fullmatch(key) is None:
        raise PolicyError("not_stated_reading")
    if not isinstance(digest, str) or _SHA.fullmatch(digest) is None:
        raise PolicyError("not_stated_reading")


def _check_absences(
    fields: tuple[tuple[str, StatedAbsence | None], ...],
) -> None:
    absent = 0
    for value, reading in fields:
        if value == NOT_STATED and reading is None:
            raise PolicyError("not_stated_reading_missing")
        if value != NOT_STATED and reading is not None:
            raise PolicyError("not_stated_reading_stray")
        if value == NOT_STATED:
            absent += 1
    # The live budget combines the reset rule and the quota scope, so a stated
    # value is never combined with an absence: both are stated or neither is.
    if absent not in {0, len(fields)}:
        raise PolicyError("not_stated_mixed")


def _absence_payload(value: str, reading: StatedAbsence | None) -> object:
    if reading is None:
        return value
    return {
        "basis": NOT_STATED_BASIS,
        "reading_key": reading.reading_key,
        "reading_sha256": reading.reading_sha256,
    }


def _frequencies_match(policy: Policy) -> bool:
    annual = [item for item in policy.periods if _YEAR_TEXT.fullmatch(item)]
    monthly = [item for item in policy.periods if _MONTH_TEXT.fullmatch(item)]
    if "annual" in policy.frequencies and not annual:
        return False
    if "monthly" in policy.frequencies and not monthly:
        return False
    if "annual" not in policy.frequencies and annual:
        return False
    if "monthly" not in policy.frequencies and monthly:
        return False
    return True


def _periods(value: object, frequencies: tuple[str, ...]) -> tuple[str, ...]:
    if not isinstance(value, list) or not value:
        raise PolicyError("periods")
    found: list[str] = []
    for item in value:
        if not isinstance(item, str):
            raise PolicyError("periods")
        if _YEAR_TEXT.fullmatch(item) or _MONTH_TEXT.fullmatch(item):
            found.append(item)
            continue
        raise PolicyError("periods")
    if len(found) != len(set(found)):
        raise PolicyError("periods")
    del frequencies
    return tuple(sorted(found))


def _bounds(value: object) -> CountBounds:
    if not isinstance(value, dict):
        raise PolicyError("count_bounds")
    if set(value) != {"minimum", "maximum"}:
        raise PolicyError("count_bounds")
    minimum = value.get("minimum")
    maximum = value.get("maximum")
    if isinstance(minimum, bool) or not isinstance(minimum, int):
        raise PolicyError("count_bounds")
    if isinstance(maximum, bool) or not isinstance(maximum, int):
        raise PolicyError("count_bounds")
    if minimum < 0 or maximum < minimum:
        raise PolicyError("count_bounds")
    return CountBounds(minimum, maximum)


def _templates(value: object) -> tuple[EndpointTemplate, ...]:
    if not isinstance(value, list) or not value:
        raise PolicyError("endpoint_templates")
    found: list[EndpointTemplate] = []
    for item in value:
        if not isinstance(item, dict) or set(item) != TEMPLATE_FIELDS:
            raise PolicyError("endpoint_templates")
        api_class = item.get("api_class")
        family = item.get("family")
        host = item.get("host")
        path = item.get("path")
        if not isinstance(api_class, str) or api_class not in API_CLASSES:
            raise PolicyError("endpoint_templates")
        if not isinstance(family, str) or family == "" or family in FORBIDDEN_FAMILIES:
            raise PolicyError("endpoint_templates")
        if not isinstance(host, str) or not isinstance(path, str):
            raise PolicyError("endpoint_templates")
        lowered = family.casefold()
        if any(
            token in lowered or token in path.casefold() for token in FORBIDDEN_FAMILIES
        ):
            raise PolicyError("endpoint_templates")
        try:
            canonical_https(host, path, ())
        except ValueError as exc:
            raise PolicyError("endpoint_templates") from exc
        found.append(EndpointTemplate(api_class, family, host.casefold(), path))
    return tuple(found)


def _revisions(value: object) -> tuple[str, ...]:
    found = _plain_list(value, "classification_revisions")
    if not found:
        raise PolicyError("classification_revisions")
    return tuple(sorted(found))


def _truncation_field(value: object) -> str | None:
    if isinstance(value, str) and value != "":
        return value
    if value == {"basis": NOT_STATED_BASIS}:
        return None
    raise PolicyError("truncation_basis_invalid")


def _schema(value: object) -> ResponseSchema:
    if isinstance(value, dict) and "truncation_field" not in value:
        raise PolicyError("truncation_basis_missing")
    if not isinstance(value, dict) or set(value) != SCHEMA_FIELDS:
        raise PolicyError("response_schema")
    truncation_field = _truncation_field(value["truncation_field"])
    texts: dict[str, str] = {}
    for name in SCHEMA_FIELDS - {"truncation_field"}:
        item = value.get(name)
        if not isinstance(item, str) or item == "":
            raise PolicyError("response_schema")
        texts[name] = item
    return ResponseSchema(
        record_array=texts["record_array"],
        count_field=texts["count_field"],
        truncation_field=truncation_field,
        error_field=texts["error_field"],
        reporter_field=texts["reporter_field"],
        partner_field=texts["partner_field"],
        partner2_field=texts["partner2_field"],
        period_field=texts["period_field"],
        flow_field=texts["flow_field"],
        product_field=texts["product_field"],
        value_field=texts["value_field"],
        quantity_field=texts["quantity_field"],
        flag_field=texts["flag_field"],
        classification_field=texts["classification_field"],
        revision_field=texts["revision_field"],
        aggregation_field=texts["aggregation_field"],
        customs_field=texts["customs_field"],
        transport_field=texts["transport_field"],
        valuation_field=texts["valuation_field"],
    )


def _subdivision(
    fields: object, values: object
) -> tuple[tuple[str, ...], tuple[tuple[str, tuple[str, ...]], ...]]:
    names = _plain_list(fields, "subdivision_fields")
    if any(name not in REVIEWED_SUBDIVISIONS for name in names):
        raise PolicyError("subdivision_fields")
    if not isinstance(values, dict) or set(values) != set(names):
        raise PolicyError("subdivision_values")
    pairs: list[tuple[str, tuple[str, ...]]] = []
    for name in names:
        options = values.get(name)
        if not isinstance(options, list) or not options:
            raise PolicyError("subdivision_values")
        if not all(isinstance(item, str) and item != "" for item in options):
            raise PolicyError("subdivision_values")
        if len(options) != len(set(options)):
            raise PolicyError("subdivision_values")
        pairs.append((name, tuple(str(item) for item in options)))
    return names, tuple(pairs)


def _chapter_products(
    value: object,
) -> tuple[tuple[str, tuple[str, ...]], ...] | None:
    """Read the reviewed chapter mapping. Null means the mapping is still pending."""
    if value is None:
        return None
    if not isinstance(value, dict) or not value:
        raise PolicyError("chapter_products")
    pairs: list[tuple[str, tuple[str, ...]]] = []
    for key, item in value.items():
        if not isinstance(key, str) or key == "":
            raise PolicyError("chapter_products")
        if not isinstance(item, list) or not item:
            raise PolicyError("chapter_products")
        if not all(isinstance(code, str) and code != "" for code in item):
            raise PolicyError("chapter_products")
        if len(item) != len(set(item)):
            raise PolicyError("chapter_products")
        pairs.append((key, tuple(code for code in item if isinstance(code, str))))
    return tuple(sorted(pairs))


def _pairs(value: object) -> tuple[tuple[str, str], ...]:
    if not isinstance(value, list) or not value:
        raise PolicyError("measure_units")
    found: list[tuple[str, str]] = []
    for item in value:
        if not isinstance(item, dict) or set(item) != {"measure", "unit"}:
            raise PolicyError("measure_units")
        measure = item.get("measure")
        unit = item.get("unit")
        if not isinstance(measure, str) or not isinstance(unit, str):
            raise PolicyError("measure_units")
        if measure == "" or unit == "":
            raise PolicyError("measure_units")
        found.append((measure, unit))
    return tuple(found)


def _choice_list(
    raw: Mapping[object, object], name: str, allowed: frozenset[str]
) -> tuple[str, ...]:
    found = _text_list(raw, name)
    if not found or any(item not in allowed for item in found):
        raise PolicyError(name)
    return found


def _text_list(raw: Mapping[object, object], name: str) -> tuple[str, ...]:
    return _plain_list(raw.get(name), name)


def _plain_list(value: object, name: str) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise PolicyError(name)
    if not all(isinstance(item, str) for item in value):
        raise PolicyError(name)
    texts = tuple(item for item in value if isinstance(item, str))
    if any(item == "" for item in texts) or len(texts) != len(set(texts)):
        raise PolicyError(name)
    return texts


def _text_value(raw: Mapping[object, object], name: str) -> str:
    value = raw.get(name)
    if not isinstance(value, str):
        raise PolicyError(name)
    return value


def _positive(raw: Mapping[object, object], name: str) -> int:
    value = _non_negative(raw, name)
    if value < 1:
        raise PolicyError(name)
    return value


def _non_negative(raw: Mapping[object, object], name: str) -> int:
    value = raw.get(name)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise PolicyError(name)
    return value


def _expected_periods(value: object) -> tuple[str, ...]:
    if not isinstance(value, list) or not value:
        raise PolicyError("expected_last_periods")
    found: list[str] = []
    for item in value:
        if not isinstance(item, str):
            raise PolicyError("expected_last_periods")
        if _YEAR_TEXT.fullmatch(item) or _MONTH_TEXT.fullmatch(item):
            found.append(item)
            continue
        raise PolicyError("expected_last_periods")
    if len(found) != len(set(found)):
        raise PolicyError("expected_last_periods")
    return tuple(sorted(found))


def _reviewed(value: object) -> bool:
    if not isinstance(value, bool):
        raise PolicyError("schema_reviewed")
    return value


def _policy_payload(policy: Policy) -> dict[str, object]:
    schema = policy.response_schema
    return {
        "access_tier": policy.access_tier,
        "allowed_redirect_hosts": list(policy.allowed_redirect_hosts),
        "chapters": list(policy.chapters),
        "classification_revisions": list(policy.classification_revisions),
        "count_bounds": {
            "maximum": policy.count_bounds.maximum,
            "minimum": policy.count_bounds.minimum,
        },
        "daily_calls": policy.daily_calls,
        "daily_exhaustion_signal": policy.daily_exhaustion_signal,
        "endpoint_templates": [
            {
                "api_class": item.api_class,
                "family": item.family,
                "host": item.host,
                "path": item.path,
            }
            for item in policy.endpoint_templates
        ],
        "evidence_sha256": policy.evidence_sha256,
        "evidence_url": policy.evidence_url,
        "expected_last_periods": list(policy.expected_last_periods),
        "flows": list(policy.flows),
        "frequencies": list(policy.frequencies),
        "keyed_record_limit": policy.keyed_record_limit,
        "measure_units": [
            {"measure": measure, "unit": unit} for measure, unit in policy.measure_units
        ],
        "mirror_partner_keys": list(policy.mirror_partner_keys),
        "periods": list(policy.periods),
        "price_amount": policy.price_amount,
        "price_currency": policy.price_currency,
        "price_retrieved_on": policy.price_retrieved_on,
        "price_source": policy.price_source,
        "price_unavailable_reason": policy.price_unavailable_reason,
        "public_record_limit": policy.public_record_limit,
        "quota_scope": _absence_payload(policy.quota_scope, policy.quota_scope_reading),
        "reporter_key": policy.reporter_key,
        "reset_rule": _absence_payload(policy.reset_rule, policy.reset_rule_reading),
        "response_schema": {
            "aggregation_field": schema.aggregation_field,
            "classification_field": schema.classification_field,
            "count_field": schema.count_field,
            "customs_field": schema.customs_field,
            "error_field": schema.error_field,
            "flag_field": schema.flag_field,
            "flow_field": schema.flow_field,
            "partner2_field": schema.partner2_field,
            "partner_field": schema.partner_field,
            "period_field": schema.period_field,
            "product_field": schema.product_field,
            "quantity_field": schema.quantity_field,
            "record_array": schema.record_array,
            "reporter_field": schema.reporter_field,
            "revision_field": schema.revision_field,
            "transport_field": schema.transport_field,
            "truncation_field": (
                {"basis": NOT_STATED_BASIS}
                if schema.truncation_field is None
                else schema.truncation_field
            ),
            "valuation_field": schema.valuation_field,
            "value_field": schema.value_field,
        },
        "schema_reviewed": policy.schema_reviewed,
        "chapter_products": (
            None
            if policy.chapter_products is None
            else {
                chapter: list(products) for chapter, products in policy.chapter_products
            }
        ),
        "subdivision_fields": list(policy.subdivision_fields),
        "subdivision_values": {
            name: list(values) for name, values in policy.subdivision_values
        },
        "value_precision": policy.value_precision,
        "value_scale": policy.value_scale,
        "verified_on": policy.verified_on,
        "version": policy.version,
    }


def _dump(payload: object) -> bytes:
    return json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    ).encode("utf-8")
