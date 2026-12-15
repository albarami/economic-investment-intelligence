"""L-2113 (b): option B capacity, exercised only with invented catalogues."""

from dataclasses import replace
from itertools import combinations

import pytest
from product.tests.test_catalogue_foundations import (
    _brief,
    _claim,
    _claims,
    _copy,
    _fact,
    _load,
    _slot,
)
from product.tests.test_playbook_accounting import invented_bundle

from eii_product.assistant.accounting import account
from eii_product.assistant.catalogue.schema import Catalogue, Refusal
from eii_product.assistant.catalogue.slots import match_slots, subject_refusal
from eii_product.assistant.playbooks.registry import Selection, load_playbook
from eii_product.assistant.templates.writer import compose


def case_claim(family="scenario", subject="scenario", metrics=None, **kw):
    if metrics is None:
        metrics = [family + "_" + part for part in ("low", "middle", "high")]
        if family == "estimate":
            metrics.append("estimate_driver_swing")
    slots = "".join(
        _slot(name=m, metric=m, unit="qar", geo="user_scenario") for m in metrics
    )
    kw.setdefault(
        "key", "scenario_revenue_case" if family == "scenario" else "site_revenue_case"
    )
    return _claim(
        section="inferred",
        subject=subject,
        slots=slots,
        strengths="[indicative]",
        caveats=(
            "[estimate_on_simulated_inputs, movement_not_purchases]"
            if family == "estimate"
            else "[your_inputs, scenario_not_forecast, movement_not_purchases]"
        ),
        en="Cases: " + " ".join("{" + m + "}" for m in metrics) + ".",
        ar="الحالات: " + " و".join("{" + m + "}" for m in metrics) + ".",
        **kw,
    )


def test_scenario_public_capacity(tmp_path):
    _, cat = _load(tmp_path, _claims(case_claim()))
    assert isinstance(cat, Catalogue)
    facts = {}
    bound = {}
    for slot, digit in zip(cat.claims[0].slots, "abc", strict=True):
        fact = _fact(
            __import__("eii_product.assistant.catalogue", fromlist=["ReturnedFact"]),
            fact_id="f_" + digit * 32,
            metric_key=slot.metric_key,
            unit="qar",
            geography_kind="user_scenario",
            evidence_status="inferred",
        )
        facts[fact.fact_id] = fact
        bound[slot.name] = fact.fact_id
    assert match_slots(cat, "scenario_revenue_case", bound, facts) is None
    for provenance in ("synthetic", "simulated"):
        changed = dict(facts)
        identity = next(iter(changed))
        changed[identity] = replace(changed[identity], provenance=provenance)
        assert match_slots(cat, "scenario_revenue_case", bound, changed) == Refusal(
            "SUBJECT_PROVENANCE", "slots.scenario_low"
        )


@pytest.mark.parametrize("family", ["scenario", "estimate"])
def test_case_family_all_proper_nonempty_subsets_refuse(tmp_path, family):
    cases = [family + "_" + part for part in ("low", "middle", "high")]
    for size in (1, 2):
        for chosen in combinations(cases, size):
            _, result = _load(
                tmp_path,
                _claims(case_claim(family, "area", list(chosen))),
                name="_".join(chosen),
            )
            assert result == Refusal("CASE_FAMILY", "claims[0].slots")


def test_estimate_requires_driver(tmp_path):
    _, result = _load(
        tmp_path,
        _claims(
            case_claim(
                "estimate", "area", ["estimate_low", "estimate_middle", "estimate_high"]
            )
        ),
    )
    assert result == Refusal("ESTIMATE_DRIVER", "claims[0].slots")


@pytest.mark.parametrize("missing", ["your_inputs", "scenario_not_forecast"])
def test_scenario_requires_each_caveat(tmp_path, missing):
    text = case_claim().replace(
        "your_inputs, scenario_not_forecast",
        "scenario_not_forecast" if missing == "your_inputs" else "your_inputs",
    )
    _, result = _load(tmp_path, _claims(text))
    assert result == Refusal("SCENARIO_CAVEAT", "claims[0].required_caveat_keys")


def test_scenario_requires_inferred_section(tmp_path):
    _, result = _load(
        tmp_path,
        _claims(case_claim().replace("section: inferred", "section: observed")),
    )
    assert result == Refusal("SCENARIO_SECTION", "claims[0].section")


def test_still_to_test_accounting_and_writer(tmp_path):
    _, cat = _load(
        tmp_path,
        _claims(
            _claim(
                subject="national",
                section="inferred",
                slots=_slot(geo="national"),
                strengths="[strong]",
            )
        ),
    )
    assert isinstance(cat, Catalogue)
    bundle = invented_bundle()
    evidence = next(iter(bundle.facts.values()))
    evidence.fact = evidence.fact.model_copy(
        update={"evidence_status": "still_to_test"}
    )
    definition = load_playbook("site_check", cat)
    definition.still_to_test = ["invented_caveat"]
    definition.claims = [
        Selection(claim_key="area_note", slots={"reading": evidence.fact.fact_id})
    ]
    draft = compose(bundle, definition, cat)
    assert draft.brief["inferred"] and draft.brief["still_to_test"] == []
    assert all(account(draft, bundle, definition, cat).values())
    definition.still_to_test = []
    draft.still_to_test = []
    assert account(draft, bundle, definition, cat)["Limits stated"] is False
    definition.still_to_test = ["unrelated_caveat"]
    unrelated = compose(bundle, definition, cat)
    from eii_product.assistant.accounting import carried_test_refusal

    assert carried_test_refusal(unrelated, bundle) == Refusal(
        "STILL_TO_TEST_CAVEAT", "inferred[0]"
    )
    assert account(unrelated, bundle, definition, cat)["Limits stated"] is False


def test_observed_basis_mismatch_is_preserved(tmp_path):
    _, cat = _load(
        tmp_path,
        _claims(
            _claim(
                subject="national",
                section="inferred",
                slots=_slot(geo="national"),
                strengths="[strong]",
            )
        ),
    )
    bundle = invented_bundle()
    definition = load_playbook("site_check", cat)
    draft = compose(bundle, definition, cat)
    identity = next(iter(bundle.facts))
    draft.brief["inferred"] = [
        {"claim_key": "area_note", "slots": {"reading": identity}, "strength": "strong"}
    ]
    assert (
        match_slots(
            cat,
            "area_note",
            {"reading": identity},
            {identity: bundle.facts[identity].returned()},
        )
        is None
    )
    assert account(draft, bundle, definition, cat)["Assumptions"] is False


def company_fixture(tmp_path):
    import json
    from pathlib import Path

    import yaml

    from eii_product.assistant import catalogue as api

    raw = json.loads(
        (
            Path(__file__).resolve().parents[2]
            / "web/tests/fixtures/company-rank-claims.json"
        ).read_text()
    )
    _, cat = _load(tmp_path, yaml.safe_dump(raw, allow_unicode=True, sort_keys=False))
    assert isinstance(cat, Catalogue)
    facts = {
        "f_" + digit * 32: _fact(
            api,
            fact_id="f_" + digit * 32,
            metric_key=metric,
            unit=unit,
            geography_kind="public",
            evidence_status="inferred",
        )
        for digit, metric, unit in (
            ("a", "company_fit_rank", "rank"),
            ("b", "company_rank_best", "rank"),
            ("c", "company_rank_worst", "rank"),
            ("d", "establishment_nationality", "published_text"),
            ("e", "rank_criterion_weight", "ratio"),
        )
    }
    ids = list(facts)
    records = {
        "firm_fit_rank": {"rank": ids[0]},
        "rank_stability": {"best": ids[1], "worst": ids[2]},
    }
    return cat, facts, records, {ids[3]: ids[4]}


def test_company_records_are_public_and_isolated(tmp_path):
    from eii_product.assistant.catalogue import check_brief

    cat, facts, records, criteria = company_fixture(tmp_path)
    from eii_product.assistant.catalogue.records import match_company_record

    assert match_company_record(cat, records, criteria, facts) is None
    for key, slots in records.items():
        brief = _brief(cat.version)
        brief["inferred"] = [{"claim_key": key, "slots": slots, "strength": "strong"}]
        assert check_brief(cat, brief, facts) == Refusal(
            "REGISTER_COMPANY_ITEM", "inferred[0].claim_key"
        )
    identity = next(iter(facts))
    facts[identity] = replace(facts[identity], provenance="synthetic")
    assert match_company_record(cat, records, criteria, facts) == Refusal(
        "SUBJECT_PROVENANCE", "firm_fit_rank.slots.rank"
    )


@pytest.mark.parametrize(
    "plant,code,path",
    [
        ("stability", "COMPANION_MISSING", "rank_stability"),
        ("key", "RECORD_KEYS", "records"),
        ("template", "RECORD_TEMPLATE", "firm_fit_rank"),
        ("template_subject", "RECORD_TEMPLATE", "firm_fit_rank"),
        ("criteria", "RANK_CRITERIA", "criteria"),
        ("fact", "RANK_CRITERION_FACT", "criteria"),
        ("provenance", "RANK_CRITERION_PROVENANCE", "criteria"),
        ("weight", "RANK_WEIGHT_UNIT", "criteria"),
        ("weight_metric", "RANK_WEIGHT_METRIC", "criteria"),
        ("lineage", "LINEAGE_REF", "criteria.lineage_ref"),
    ],
)
def test_company_record_single_input_refusals(tmp_path, plant, code, path):
    cat, facts, records, criteria = company_fixture(tmp_path)
    from eii_product.assistant.catalogue.records import match_company_record

    assert match_company_record(cat, records, criteria, facts) is None
    value_id, weight_id = next(iter(criteria.items()))
    if plant == "stability":
        del records["rank_stability"]
    elif plant == "key":
        records["unexpected"] = {}
    elif plant == "template":
        cat = replace(cat, claims=cat.claims[1:])
    elif plant == "template_subject":
        cat = replace(
            cat, claims=(replace(cat.claims[0], subject="area"), cat.claims[1])
        )
    elif plant == "criteria":
        criteria = {}
    elif plant == "fact":
        del facts[value_id]
    elif plant == "provenance":
        facts[value_id] = replace(facts[value_id], provenance="synthetic")
    elif plant == "weight_metric":
        facts[weight_id] = replace(
            facts[weight_id], metric_key="forecast_backtest_error"
        )
    elif plant == "weight":
        facts[weight_id] = replace(facts[weight_id], unit="count")
    else:
        facts[value_id] = replace(facts[value_id], lineage_ref=None)
    assert match_company_record(cat, records, criteria, facts) == Refusal(code, path)


def test_carried_test_specific_refusal_and_template_fallback(tmp_path):
    import asyncio
    from copy import deepcopy

    from eii_product.api.answers import Answer

    _, cat = _load(
        tmp_path,
        _claims(
            _claim(
                subject="national",
                section="inferred",
                slots=_slot(geo="national"),
                strengths="[strong]",
            )
        ),
    )
    bundle = invented_bundle()
    evidence = next(iter(bundle.facts.values()))
    evidence.fact = evidence.fact.model_copy(
        update={"evidence_status": "still_to_test"}
    )
    definition = load_playbook("site_check", cat)
    definition.still_to_test = []
    fallback = compose(bundle, definition, cat)
    candidate = deepcopy(fallback)
    candidate.brief["inferred"] = [
        {
            "claim_key": "area_note",
            "slots": {"reading": evidence.fact.fact_id},
            "strength": "strong",
        }
    ]
    checks = account(candidate, bundle, definition, cat)
    assert checks == {
        "Sources": True,
        "Assumptions": True,
        "Nothing invented": True,
        "Scope": True,
        "Limits stated": False,
    }
    from eii_product.assistant.accounting import carried_test_refusal

    assert carried_test_refusal(candidate, bundle) == Refusal(
        "STILL_TO_TEST_CAVEAT", "inferred[0]"
    )

    async def run():
        answer = Answer(
            "INVENTED-box-five", bundle, definition, cat, candidate=candidate
        )
        events = [event async for event in answer.events()]
        assert events[-1].kind == "done"
        assert events[-1].data["brief"] == fallback.brief
        assert len(answer.failures) == 1

    asyncio.run(run())


def test_complete_area_estimate_keeps_driver(tmp_path):
    _, cat = _load(tmp_path, _claims(case_claim("estimate", "area")))
    assert isinstance(cat, Catalogue)
    assert {s.metric_key for s in cat.claims[0].slots} == {
        "estimate_low",
        "estimate_middle",
        "estimate_high",
        "estimate_driver_swing",
    }


def test_company_new_metrics_refused_in_questions_props_and_directives(tmp_path):
    from eii_product.assistant.catalogue import check_brief

    cat, facts, _, _ = company_fixture(tmp_path)
    identity = next(iter(facts))
    brief = _brief(cat.version)
    from eii_product.assistant.catalogue.schema import FieldSpec

    cat = replace(
        cat,
        components=(
            replace(cat.components[0], props=(FieldSpec("value", "fact_id"),)),
        ),
    )
    brief["layout"] = [
        {"component": cat.components[0].key, "props": {"value": identity}}
    ]
    assert check_brief(cat, brief, facts) == Refusal(
        "REGISTER_COMPANY_FACT", "layout[0].props.value"
    )


@pytest.mark.parametrize(
    "subject",
    [
        "municipality",
        "sector",
        "national",
        "district",
        "place_public",
        "fdi_project",
        "register_company",
    ],
)
def test_other_subjects_still_refuse_scenario_metrics(tmp_path, subject):
    _, result = _load(
        tmp_path,
        _claims(case_claim(subject=subject).replace("user_scenario", "public")),
    )
    if subject == "district":
        assert result == Refusal("UNKNOWN_SUBJECT", "claims[0].subject")
        result = subject_refusal(
            subject,
            "scenario_low",
            "qar",
            ("public",),
            metric_path="claims[0].slots[0].metric_key",
            unit_path="claims[0].slots[0].unit",
            provenance_path="claims[0].slots[0].allowed_provenance",
        )
    assert result == Refusal("SUBJECT_METRIC", "claims[0].slots[0].metric_key")


def test_scenario_and_company_subjects_are_closed_over_generated_provenances():
    from hypothesis import given
    from hypothesis import strategies as st

    @given(
        st.lists(
            st.sampled_from(["public", "synthetic", "simulated"]),
            min_size=1,
            max_size=4,
        )
    )
    def check(provenances):
        for subject, metric, unit in [
            ("scenario", "scenario_middle", "qar"),
            ("register_company", "company_fit_rank", "rank"),
        ]:
            refused = subject_refusal(
                subject,
                metric,
                unit,
                tuple(provenances),
                metric_path="metric",
                unit_path="unit",
                provenance_path="provenance",
            )
            if all(value == "public" for value in provenances):
                assert refused is None
            else:
                assert refused == Refusal("SUBJECT_PROVENANCE", "provenance")

    check()


def test_scenario_refuses_an_ordinary_public_metric(tmp_path):
    _, result = _load(
        tmp_path,
        _claims(
            _claim(
                subject="scenario",
                section="inferred",
                slots=_slot(),
                strengths="[indicative]",
                caveats="[your_inputs, scenario_not_forecast]",
            )
        ),
    )
    assert result == Refusal("SUBJECT_METRIC", "claims[0].slots[0].metric_key")


@pytest.mark.parametrize("channel", ["question", "directive"])
def test_company_rank_never_enters_brief_fact_channels(tmp_path, channel):
    from eii_product.assistant.catalogue import check_brief
    from eii_product.assistant.catalogue.schema import Alternative, Directive, FieldSpec

    cat, facts, _, _ = company_fixture(tmp_path)
    identity = next(iter(facts))
    brief = _brief(cat.version)
    if channel == "question":
        question = replace(cat.questions[0], slots=cat.claims[0].slots)
        cat = replace(cat, questions=(question, *cat.questions[1:]))
        brief["next_questions"][0]["slots"] = {"rank": identity}
        expected = Refusal("REGISTER_COMPANY_FACT", "next_questions[0].slots.rank")
    else:
        directive = Directive(
            "hour", (Alternative((FieldSpec("reading", "fact_id"),)),)
        )
        cat = replace(cat, directives=(directive,))
        brief["stage"] = [{"component": "hour", "props": {"reading": identity}}]
        expected = Refusal("REGISTER_COMPANY_FACT", "stage[0].props.reading")
    assert check_brief(cat, brief, facts) == expected


@pytest.mark.parametrize(
    "key,metric",
    [
        ("scenario_outlet_share", "catchment_share_outlet"),
        ("scenario_competitors_share", "catchment_share_competitors"),
    ],
)
def test_public_scenario_shares_are_capacity_only(tmp_path, key, metric):
    module, cat = _load(
        tmp_path,
        _claims(
            _claim(
                key=key,
                subject="scenario",
                section="inferred",
                strengths="[indicative]",
                slots=_slot(metric=metric, unit="percent", geo="user_scenario"),
                caveats="[your_inputs, scenario_not_forecast]",
            )
        ),
    )
    assert isinstance(cat, Catalogue)
    fact = _fact(
        module,
        metric_key=metric,
        unit="percent",
        geography_kind="user_scenario",
        evidence_status="inferred",
    )
    assert (
        match_slots(cat, key, {"reading": fact.fact_id}, {fact.fact_id: fact}) is None
    )


@pytest.mark.parametrize("index", [0, 1, 2])
@pytest.mark.parametrize("provenance", ["synthetic", "simulated"])
def test_company_record_one_input_provenance_parity(tmp_path, index, provenance):
    cat, facts, records, criteria = company_fixture(tmp_path)
    from eii_product.assistant.catalogue.records import match_company_record

    identity = list(facts)[index]
    facts[identity] = replace(facts[identity], provenance=provenance)
    key, name = [
        ("firm_fit_rank", "rank"),
        ("rank_stability", "best"),
        ("rank_stability", "worst"),
    ][index]
    assert match_company_record(cat, records, criteria, facts) == Refusal(
        "SUBJECT_PROVENANCE", f"{key}.slots.{name}"
    )


def test_generic_company_rank_subject_code_parity():
    assert subject_refusal(
        "register_company",
        "rank",
        "rank",
        ("public",),
        metric_path="metric",
        unit_path="unit",
        provenance_path="provenance",
    ) == Refusal("SUBJECT_UNIT", "unit")


@pytest.mark.parametrize(
    "field,value,code",
    [("period", "2024-03", "SLOT_PERIOD"), ("breakdown", "sex", "SLOT_BREAKDOWN")],
)
def test_company_rank_period_and_breakdown(tmp_path, field, value, code):
    cat, facts, records, criteria = company_fixture(tmp_path)
    from eii_product.assistant.catalogue.records import match_company_record

    assert match_company_record(cat, records, criteria, facts) is None
    identity = records["firm_fit_rank"]["rank"]
    facts[identity] = replace(facts[identity], **{field: value})
    assert match_company_record(cat, records, criteria, facts) == Refusal(
        code, "firm_fit_rank.slots.rank"
    )


def test_period_rule_shared_generated_cases():
    import json
    from pathlib import Path

    from eii_product.assistant.catalogue.schema import PERIOD_PATTERNS

    cases = json.loads(
        (
            Path(__file__).resolve().parents[2] / "web/tests/fixtures/period-rules.json"
        ).read_text()
    )
    assert set(PERIOD_PATTERNS) == set(cases["valid"])
    for rule, valid in cases["valid"].items():
        pattern = PERIOD_PATTERNS[rule]
        assert pattern.fullmatch(valid) is not None
        invalid = cases["invalid"] + [
            value for value in cases["valid"].values() if value != valid
        ]
        for value in invalid:
            assert not (isinstance(value, str) and pattern.fullmatch(value)), (
                rule,
                value,
            )


@pytest.mark.parametrize("index", [0, 3, 4])
def test_company_record_lineage_grammar(tmp_path, index):
    import json
    from pathlib import Path

    cases = json.loads(
        (
            Path(__file__).resolve().parents[2]
            / "web/tests/fixtures/lineage-identifiers.json"
        ).read_text()
    )
    cat, facts, records, criteria = company_fixture(tmp_path)
    from eii_product.assistant.catalogue.records import match_company_record

    identity = list(facts)[index]
    original = facts[identity]
    path = (
        "firm_fit_rank.slots.rank.lineage_ref" if index == 0 else "criteria.lineage_ref"
    )
    for identifiers, expected in (
        (cases["valid"], None),
        (cases["invalid"], Refusal("LINEAGE_REF", path)),
    ):
        for lineage in identifiers:
            facts[identity] = replace(original, lineage_ref=lineage)
            assert match_company_record(cat, records, criteria, facts) == expected, (
                lineage
            )


@pytest.mark.parametrize(
    "metric, unit",
    [
        ("company_fit_rank", "rank"),
        ("company_rank_best", "rank"),
        ("company_rank_worst", "rank"),
        ("establishment_nationality", "published_text"),
    ],
)
def test_company_slot_is_isolated_at_load(tmp_path, metric, unit):
    slot = _slot(metric=metric, unit=unit, geo="public")
    api, company = _load(
        tmp_path, _claims(_claim(subject="register_company", slots=slot))
    )
    assert isinstance(company, Catalogue)
    _, area = _load(tmp_path, _claims(_claim(slots=slot)), name="area")
    assert area == Refusal("SUBJECT_METRIC", "claims[0].slots[0].metric_key")
    question = (
        "version: 1\nquestions:\n  - question_key: ask_company\n"
        "    playbook: site_check\n    personas: [local]\n    slots:\n"
        + slot
        + '    template_en: "See {reading}."\n    template_ar: "انظر {reading}."\n'
    )
    folder = _copy(tmp_path, "question", **{"questions.yaml": question})
    assert api.load_catalogue(folder) == Refusal(
        "QUESTION_METRIC", "questions[0].slots[0].metric_key"
    )


def test_company_card_refuses_an_aggregate_as_a_public_field(tmp_path):
    _, result = _load(
        tmp_path,
        _claims(_claim(subject="register_company", slots=_slot(geo="public"))),
    )
    assert result == Refusal("SUBJECT_METRIC", "claims[0].slots[0].metric_key")


def test_incomplete_estimate_refused_even_with_driver(tmp_path):
    metrics = ["estimate_low", "estimate_middle", "estimate_driver_swing"]
    _, result = _load(tmp_path, _claims(case_claim("estimate", "area", metrics)))
    assert result == Refusal("CASE_FAMILY", "claims[0].slots")


def test_inferred_slot_still_refuses_unknown_evidence_status(tmp_path):
    api, cat = _load(
        tmp_path,
        _claims(_claim(section="inferred", slots=_slot(), strengths="[strong]")),
    )
    fact = _fact(api, evidence_status="inferred")
    bound = {"reading": fact.fact_id}
    assert match_slots(cat, "area_note", bound, {fact.fact_id: fact}) is None
    bad = replace(fact, evidence_status="unknown")
    assert match_slots(cat, "area_note", bound, {fact.fact_id: bad}) == Refusal(
        "FACT_FIELD", "slots.reading.evidence_status"
    )
