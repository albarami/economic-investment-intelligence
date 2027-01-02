"""Closed-domain, canonical-form and registration plants."""

import csv
import json
from pathlib import Path

import pytest
from fix1_support import (
    DOMAINS,
    JOB_HEADER,
    RESIDENT_HEADER,
    TOKEN_COLUMNS,
    WORKER_NATIONALITIES,
    _arabic,
    _fullwidth,
    _job,
    _refuse,
    _set_column,
)
from linkage_fixtures import (
    E_A,
    INVENTED_LINK_KEY,
    L_ONE,
    P_STAYER,
    REG_A,
    link_work,
    one_establishment_world,
)

from eii_custodian.conformance.constants import INTERNATIONAL_VISITORS
from eii_custodian.conformance.identifiers import normalise
from eii_custodian.conformance.locate import repository_root
from eii_custodian.conformance.models import NationalityList
from eii_custodian.linkage import LinkageRefusal, guard, link
from eii_custodian.linkage.tokens import keyed_token


def test_every_non_token_column_has_a_closed_domain() -> None:
    """Every non-token column has a pattern, a list, an integer type, or the injected list."""
    root = repository_root() / "custodian" / "linkage"
    for table, domains in DOMAINS.items():
        schema = json.loads((root / f"{table}.schema.json").read_text(encoding="utf-8"))
        properties = schema["properties"]
        assert set(properties) == set(domains) | (TOKEN_COLUMNS & set(properties))
        for name, kind in domains.items():
            definition = properties[name]
            if kind == "pattern":
                assert (
                    isinstance(definition.get("pattern"), str) and definition["pattern"]
                )
            elif kind == "integer":
                assert "integer" in definition["type"]
            elif kind == "closed_list":
                assert isinstance(definition.get("enum"), list) and definition["enum"]
            else:
                assert kind == "injected_list"
                assert "enum" not in definition
                assert "pattern" not in definition
        for name in TOKEN_COLUMNS & set(properties):
            assert properties[name]["pattern"] == "^[0-9a-f]{64}$"
    with pytest.raises(LinkageRefusal) as caught:
        guard(
            JOB_HEADER,
            [_job(nationality_group="invented_free_name")],
            RESIDENT_HEADER,
            [],
            frozenset(),
            frozenset(),
            WORKER_NATIONALITIES,
        )
    assert caught.value.reason == "SCHEMA_REJECTED"


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("nationality_group", "invented_free_name"),
        ("nationality_group", "invented_unique_label"),
        ("nationality_group", INTERNATIONAL_VISITORS),
        ("occupation_code", "abc"),
    ],
)
def test_closed_domain_plants_refuse_at_link_and_at_the_guard(
    tmp_path: Path, column: str, value: str
) -> None:
    """An unlisted nationality, the visitors token, or a non-code occupation refuses."""
    bundles, structure = one_establishment_world(tmp_path / "in")
    feed = "employment.v1"
    _set_column(bundles[feed], "employment_spell.csv", column, value)
    groups = NationalityList(
        values=("invented_group_alpha", "invented_group_beta", INTERNATIONAL_VISITORS)
    )
    assert _refuse(tmp_path, bundles, structure, groups).reason == "SCHEMA_REJECTED"
    if column == "occupation_code":
        row = _job(occupation_code=value)
    else:
        row = _job(nationality_group=value)
    with pytest.raises(LinkageRefusal) as caught:
        guard(
            JOB_HEADER,
            [row],
            RESIDENT_HEADER,
            [],
            frozenset(),
            frozenset(),
            groups,
        )
    assert caught.value.reason == "SCHEMA_REJECTED"


def _obfuscated(kind: str) -> str:
    raw = P_STAYER
    if kind == "space":
        return raw.replace("-", "- ", 1)
    if kind == "nbsp":
        return raw.replace("-", "-\u00a0", 1)
    if kind == "tab":
        return raw.replace("-", "-\t", 1)
    if kind == "break":
        return raw.replace("-", "-\n", 1)
    if kind == "arabic":
        return _arabic(raw)
    if kind == "fullwidth":
        return _fullwidth(raw)
    if kind == "zero_width":
        return raw[:4] + "\u200b" + raw[4:]
    if kind == "lookalike":
        body = normalise(raw).split("-")[2]
        return "SYN" + "\u2010" + _fullwidth(body)
    return "xx" + REG_A + "yy"


@pytest.mark.parametrize(
    "kind",
    [
        "space",
        "nbsp",
        "tab",
        "break",
        "arabic",
        "fullwidth",
        "zero_width",
        "lookalike",
        "embedded",
    ],
)
def test_canonical_plants_refuse(tmp_path: Path, kind: str) -> None:
    """Whitespace, compatibility, and embedded plants refuse with the reason they meet."""
    planted = _obfuscated(kind)
    bundles, structure = one_establishment_world(tmp_path / "in")
    _set_column(
        bundles["employment.v1"], "employment_spell.csv", "nationality_group", planted
    )
    assert _refuse(tmp_path, bundles, structure).reason == "SCHEMA_REJECTED"
    seen = frozenset({P_STAYER}) if kind != "embedded" else frozenset({REG_A})
    with pytest.raises(LinkageRefusal) as caught:
        guard(
            JOB_HEADER,
            [_job(occupation_code=planted)],
            RESIDENT_HEADER,
            [],
            seen,
            frozenset(),
            WORKER_NATIONALITIES,
        )
    if kind == "embedded":
        assert caught.value.reason == "SCHEMA_REJECTED"
    else:
        assert caught.value.reason == "RAW_IDENTIFIER"


@pytest.mark.parametrize(
    ("number", "occupation"),
    [("20", "1111"), ("1234", "1234"), ("42", "1111"), ("3000.00", "1111")],
)
def test_registration_coincidence_links(
    tmp_path: Path, number: str, occupation: str
) -> None:
    """A registration equal to a marked day, code, cell, or amount still links."""
    bundles, structure = one_establishment_world(tmp_path / "in")
    _set_column(
        bundles["business_register.v1"],
        "establishment.csv",
        "registration_number",
        number,
    )
    if occupation != "1111":
        _set_column(
            bundles["employment.v1"],
            "employment_spell.csv",
            "occupation_code",
            occupation,
        )
    output = tmp_path / "out"
    link(
        bundles,
        structure,
        INVENTED_LINK_KEY,
        output,
        WORKER_NATIONALITIES,
        work_parent=link_work(output),
    )
    with (output / "linked_job_month.csv").open(encoding="utf-8", newline="") as handle:
        jobs = list(csv.DictReader(handle))
    with (output / "linked_resident_month.csv").open(
        encoding="utf-8", newline=""
    ) as handle:
        homes = list(csv.DictReader(handle))
    assert jobs == [
        {
            "month": "2026-01",
            "person_token": keyed_token(INVENTED_LINK_KEY, "person", P_STAYER),
            "group_token": keyed_token(INVENTED_LINK_KEY, "group", L_ONE),
            "legal_entity_token": keyed_token(INVENTED_LINK_KEY, "legal_entity", L_ONE),
            "establishment_token": keyed_token(INVENTED_LINK_KEY, "establishment", E_A),
            "registered_cell": "42",
            "occupation_code": occupation,
            "nationality_group": "invented_group_alpha",
            "net_salary": "3000.00",
            "basic_salary": "2500.00",
            "extra_income": "0.00",
            "deductions": "0.00",
            "working_days": "20",
            "wage_status": "linked",
        }
    ]
    assert homes == [
        {
            "month": "2026-01",
            "person_token": keyed_token(INVENTED_LINK_KEY, "person", P_STAYER),
            "residence_cell": "42",
            "cell_status": "resolved",
            "housing_class": "family_housing",
            "group_token": keyed_token(INVENTED_LINK_KEY, "group", L_ONE),
            "establishment_token": keyed_token(INVENTED_LINK_KEY, "establishment", E_A),
            "net_salary": "3000.00",
        }
    ]


@pytest.mark.parametrize(
    "planted",
    ["reg-alpha", "REG- ALPHA", None, "xxREG-ALPHAyy"],
)
def test_registration_text_in_nationality_refuses(
    tmp_path: Path, planted: str | None
) -> None:
    """Registration text in nationality refuses and writes nothing."""
    value = _fullwidth(REG_A) if planted is None else planted
    bundles, structure = one_establishment_world(tmp_path / "in")
    _set_column(
        bundles["employment.v1"], "employment_spell.csv", "nationality_group", value
    )
    assert _refuse(tmp_path, bundles, structure).reason == "SCHEMA_REJECTED"
