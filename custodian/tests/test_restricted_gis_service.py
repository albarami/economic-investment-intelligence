"""Service-bound replay contracts over invented cached payloads only."""

import json

import pytest
from custodian.tests.test_method_cache import _write_cached_source
from custodian.tests.test_restricted_expectation_guards import modules


def cached(cache, layers, case_id="GIS-ZONES"):
    local, inventory = modules()
    case = inventory.case_by_id(case_id)
    zones = inventory.case_by_id("GIS-ZONES")
    digest = _write_cached_source(
        cache,
        case.source_key,
        {
            "layers": [
                {
                    "layer_id": key,
                    "layer_name": "invented",
                    "geometry": "polygon",
                    "features": [{"attributes": {}} for _ in range(count)],
                }
                for key, count in layers
            ]
        },
        fetch_url=zones.selectors[0] + "/query?f=json",
    )
    (cache / "method_pins.json").write_text(json.dumps({case.source_key: digest}))
    return local, inventory, case


def test_g1_selected_layer(tmp_path):
    local, _, case = cached(tmp_path, [(1, 5), (0, 3)])
    assert local.replay(tmp_path, case).values == {"rows": "3"}


@pytest.mark.parametrize("case_id", ["GIS-MUNICIPALITIES", "GIS-DISTRICTS"])
def test_g2_service_swap(tmp_path, case_id):
    local, inventory, _ = cached(tmp_path, [(0, 3), (1, 5)], case_id)
    with pytest.raises(local.ExpectationError, match=f"^{case_id}:service_mismatch$"):
        local.replay(tmp_path, inventory.case_by_id(case_id))


def test_g3_missing_layer(tmp_path):
    local, _, case = cached(tmp_path, [(1, 5)])
    with pytest.raises(local.ExpectationError, match=r"^GIS-ZONES:layer_missing$"):
        local.replay(tmp_path, case)


def test_g4_duplicate_layer(tmp_path):
    local, _, case = cached(tmp_path, [(0, 3), (0, 5)])
    with pytest.raises(local.ExpectationError, match=r"^GIS-ZONES:duplicate_layer$"):
        local.replay(tmp_path, case)


@pytest.mark.parametrize("case_id", ["GIS-MUNICIPALITIES", "GIS-DISTRICTS"])
def test_g5_closed_report(tmp_path, monkeypatch, case_id):
    from dataclasses import replace

    local, inventory, _ = cached(tmp_path, [(0, 3), (1, 5)], case_id)
    case = replace(inventory.case_by_id(case_id), status="ready")
    monkeypatch.setattr(local, "load_expectation", lambda *args: {"rows": "5"})
    with pytest.raises(pytest.fail.Exception) as caught:
        local.check_case(tmp_path, case)
    assert str(caught.value) == f"{case_id}:service_mismatch"


def test_g6_existing_paths(tmp_path):
    from custodian.tests.test_restricted_expectation_guards import fixture

    local, inventory = modules()
    pub, _ = fixture(tmp_path)
    result = local.replay(tmp_path, pub)
    assert result.values["national_private"] == "80"
    assert result.values["national_1dp"] == "40.0"
    case = inventory.case_by_id("COUNT-census_zone_sector")
    assert local.replay(tmp_path, case).values == {"rows": "2"}


@pytest.mark.parametrize(
    "selectors",
    [
        (),
        ("",),
        ("invented",),
        ("/0",),
        ("invented/x",),
        ("invented/0", "invented/1"),
        (None,),
    ],
)
def test_selector_invalid(tmp_path, selectors):
    from dataclasses import replace

    local, _, case = cached(tmp_path, [(0, 3)])
    with pytest.raises(local.ExpectationError, match=r"^GIS-ZONES:selector_invalid$"):
        local.replay(tmp_path, replace(case, selectors=selectors))


def test_selected_layer_lineage(tmp_path):
    local, _, case = cached(tmp_path, [(0, 3), (1, 5)])
    _, chain = local.read_gis(tmp_path, case)
    result = local.replay(tmp_path, case)
    assert result.lineage == (chain,)


def test_generated_invalid_layer(tmp_path):
    from dataclasses import replace

    from hypothesis import given, settings
    from hypothesis import strategies as st

    local, _, case = cached(tmp_path, [(0, 3)])
    service = case.selectors[0].rsplit("/", 1)[0]

    @settings(max_examples=20, deadline=None)
    @given(st.text(alphabet="abc_-", min_size=1, max_size=20))
    def check(layer):
        with pytest.raises(
            local.ExpectationError, match=r"^GIS-ZONES:selector_invalid$"
        ):
            local.replay(tmp_path, replace(case, selectors=(service + "/" + layer,)))

    check()
