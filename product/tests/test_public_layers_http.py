"""Public layer HTTP contracts and class-boundary/source-chain plants."""

import hashlib
import json
from decimal import Decimal
from pathlib import Path

import pytest
from hypothesis import HealthCheck, example, given, settings
from hypothesis import strategies as st
from product.tests.public_layer_render_fixture import seed_contract_rows
from product.tests.test_public_layers_arabic_names import (
    _PIECES,
    ABSENT,
    ADMITTED,
    PAGE_BLANK,
    REFUSED,
    _may_be_shown,
)
from product.tests.test_tools_http import service as service
from pydantic import ValidationError

from eii_core.facts import Fact, fact_id, validate_chain
from eii_core.layer_text import _key_published_text_refusal
from eii_product.api.public_layers import LayerRead, land, segments
from h3 import get_resolution, int_to_str

PUBLIC_KEYS = (
    "public_places",
    "land_prices",
    "rail_plan",
    "health_centres",
    "zoning",
    "commercial_points",
    "address_points",
    "parcels",
    "landmarks",
    "fdi_projects",
    "property_prices",
    "night_lights",
    "zone_electricity_growth",
    "accidents",
)


@pytest.mark.parametrize("key", PUBLIC_KEYS)
def test_all_public_layers_and_lineage(service, key):
    client, ledger, store, _calls = service
    response = client.get(
        "/api/layers/" + key + ("?month_key=2026-03" if key == "night_lights" else "")
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok" and body["payload"]["layers"][0]["features"]
    for item in body["facts"]:
        fact = Fact.model_validate_json(json.dumps(item))
        assert (
            validate_chain(
                fact.lineage_ref,
                store.tables["fact_lineage"],
                store.tables["source_registry"],
            )
            is None
        )
    assert ledger.rows() == []


@pytest.mark.parametrize(
    "query",
    [
        "month_key=bad",
        "month_key=2026-13",
        "month_key=2026-03&month_key=2026-03",
        "other=x",
    ],
)
def test_layer_closed_queries(service, query):
    client, *_ = service
    assert client.get("/api/layers/night_lights?" + query).status_code == 422
    assert client.get("/api/layers/land_prices?" + query).status_code == 422


def test_unknown_unserved_and_month_no_data(service):
    client, *_ = service
    assert client.get("/api/layers/unknown").status_code == 404
    assert client.get("/api/layers/presence").status_code == 501
    assert (
        client.get("/api/layers/night_lights?month_key=2030-01").json()["status"]
        == "NO_DATA"
    )


def check_extra_guide_use(body):
    """Check the fixture's new range and gaps before comparing the old view verbatim."""
    layer = body["payload"]["layers"][0]
    # The original fixture publishes the same invented text in both columns.
    # Check the added field before comparing the complete historical response.
    for row in [*layer["features"], *layer["not_ranked"]]:
        assert row.pop("name_ar", None) == row["name_segments"]
    use = "invented_range"
    assert layer["class_breaks"].pop() == {"group_key": use, "breaks": []}
    zones = layer["not_ranked"]
    assert len(zones) == 10
    singles = {
        f["feature_id"].rsplit(":", 1)[1]: f
        for f in layer["features"]
        if f["class_group"] == "invented_commercial"
    }
    remaining = []
    for letter, zone in zip("abcdefghij", zones, strict=True):
        code = "district:INVENTED-district-" + letter
        assert zone["district_code"] == code
        assert zone["ring"] == singles[letter]["ring"]
        state = zone["use_states"].pop()
        if letter == "a":
            assert state["reason_key"] == "range_published"
            assert state["use_category"] == use
            assert state["low_position"] == state["high_position"] == "unscaled"
            new = [state[slot] for slot in _RANGE_SLOTS]
            assert len(set(new)) == 4
            facts = _facts_by_id(body)
            assert [facts[key]["value"] for key in new] == [3229, 4306, 300, 400]
            body["facts"] = [f for f in body["facts"] if f["fact_id"] not in new]
        else:
            assert state == {"use_category": use, "reason_key": "no_price_for_this_use"}
        if zone["use_states"]:
            remaining.append(zone)
        else:
            assert zone["feature_id"] == code + ":" + use
            assert zone["available_uses"] == [_COMMERCIAL, _RESIDENTIAL]
    layer["not_ranked"] = remaining


def test_hero_and_land_integration_fixtures(service):
    client, *_ = service
    for key, fixture in [
        ("zone_electricity_growth", "hero-layer"),
        ("land_prices", "land-price-layer"),
    ]:
        body = client.get("/api/layers/" + key).json()
        expected = json.loads(
            Path("web/tests/fixtures/" + fixture + ".json").read_text()
        )
        if key == "land_prices":
            check_extra_guide_use(body)
        assert body == expected
    hero = client.get("/api/layers/zone_electricity_growth").json()["payload"][
        "layers"
    ][0]
    assert len(hero["features"]) == 5
    assert {r["reason_key"] for r in hero["not_ranked"]} == {
        "below_ranking_floor",
        "no_denominator",
        "missing_input",
    }
    assert all(
        set(r) == {"feature_id", "ring", "reason_key", "name_segments"}
        for r in hero["not_ranked"]
    )
    land = client.get("/api/layers/land_prices").json()["payload"]["layers"][0]
    assert [g["group_key"] for g in land["class_breaks"]] == [
        "invented_commercial",
        "invented_residential",
        "invented_range",
    ]
    by = {f["feature_id"]: f for f in land["features"]}
    commercial = [f for f in by.values() if f["class_group"] == "invented_commercial"]
    assert [
        next(f for f in commercial if f["fact_id"] == b["fact_id"])[
            "feature_id"
        ].rsplit(":", 1)[-1]
        for b in land["class_breaks"][0]["breaks"]
    ] == list("cdehj")
    assert [b["class_id"] for b in land["class_breaks"][0]["breaks"]] == [
        "band_low",
        "band_mid_low",
        "band_mid",
        "band_mid_high",
        "band_high",
    ]
    for g in land["class_breaks"]:
        assert all(set(b) == {"class_id", "fact_id"} for b in g["breaks"])


def _land_answer(service, *prices):
    client, _, store, _ = service
    store.tables["pub_land_price"] = [
        {**row, "guide_price": Decimal(price), "price_basis": basis}
        for row, (price, basis) in zip(
            store.tables["pub_land_price"][: len(prices)], prices, strict=True
        )
    ]
    response = client.get("/api/layers/land_prices")
    assert response.status_code == 200
    return response.json()


def test_land_price_pair_has_distinct_metrics_and_the_published_chain(service):
    body = _land_answer(service, ("100.25", "per_ft2"))
    (feature,) = _features(body)
    facts = _facts_by_id(body)
    assert len(facts) == 2
    assert feature["metric_key"] == "guide_price_class"
    assert feature["price_basis"] == "per_ft2"
    assert feature["price_divisor"] == "0.09290304"
    assert feature["fact_id"] != feature["published_price_fact_id"]
    for slot, metric, value, unit, caveats in (
        ("fact_id", "guide_price_class", 1079, "qar_per_m2", ["calculated"]),
        ("published_price_fact_id", "guide_price_published", 100.25, "qar_per_ft2", []),
    ):
        price = facts[feature[slot]]
        assert (price["value"], price["unit"], price["caveat_keys"]) == (
            value,
            unit,
            caveats,
        )
        assert price["geography"] == {
            "kind": "public",
            "public_code": "district:INVENTED-district-a",
        }
        assert price["period"] == "2025"
        assert price["lineage_ref"] == "lin_pub_land_price"
        assert price["fact_id"] == fact_id(
            release_id=service[2].release_id,
            metric_key=metric,
            geography=price["geography"],
            period="2025",
            qualifiers={
                "price_basis": "per_ft2",
                "use_category": "invented_commercial",
            },
        )


def test_land_price_published_per_metre_is_not_converted(service):
    body = _land_answer(service, ("100.25", "per_m2"))
    (price,) = body["facts"]
    assert (price["value"], price["unit"], price["caveat_keys"]) == (
        100.25,
        "qar_per_m2",
        [],
    )
    (feature,) = _features(body)
    assert feature["fact_id"] == price["fact_id"]
    assert feature["price_basis"] == "per_m2"
    assert "published_price_fact_id" not in feature and "price_divisor" not in feature
    assert price["lineage_ref"] == "lin_pub_land_price"
    assert price["fact_id"] == fact_id(
        release_id=service[2].release_id,
        metric_key="guide_price_class",
        geography=price["geography"],
        period="2025",
        qualifiers={"price_basis": "per_m2", "use_category": "invented_commercial"},
    )


def test_land_price_unknown_basis_is_withheld_alone(service):
    body = _land_answer(service, ("100", "per_unit"), ("90", "per_m2"))
    assert body["payload"].get("withheld") == [{"reason_key": "price_basis_unknown"}]
    assert [f["feature_id"] for f in _features(body)] == ["land:invented_commercial:b"]
    assert [f["value"] for f in body["facts"]] == [90]


@pytest.mark.parametrize("collection", ["features", "not_ranked"])
def test_land_district_names_follow_the_source_key(service, collection):
    client, _, store, _ = service
    names = {"a": "حي مخترع ألف", "b": "حي مخترع باء"}
    for district in store.tables["district"]:
        district["name_ar"] = names.get(district["district_key"].rsplit("-", 1)[1])
    layer = client.get("/api/layers/land_prices").json()["payload"]["layers"][0]
    seen = set()
    for row in layer[collection]:
        letter = (
            row["district_code"].rsplit("-", 1)[1]
            if "district_code" in row
            else row["feature_id"].rsplit(":", 1)[1]
        )
        seen.add(letter)
        if letter in names:
            assert row.get("name_ar") == [{"kind": "plain", "text": names[letter]}]
        else:
            assert "name_ar" not in row
    assert seen == set("abcdefghij")


def test_land_response_without_arabic_names_is_unchanged(service):
    """The complete HTTP bytes captured before adding the district names."""
    client, *_ = service
    body = client.get("/api/layers/land_prices").json()
    layer = body["payload"]["layers"][0]
    for row in [*layer["features"], *layer["not_ranked"]]:
        row.pop("name_ar", None)
    raw = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()
    assert hashlib.sha256(raw).hexdigest() == (
        "ed855a28b24ff38a09b64cfe28cca3c7460cfd2a30b54797b6074eb7cb41872b"
    )


@pytest.mark.parametrize("invalid", ["حي مخترع \u0667", "   "])
def test_land_omits_unusable_arabic_names_and_keeps_english(service, invalid):
    store = service[2]
    for district in store.tables["district"]:
        district.update(name_en="INVENTED-Aster", name_ar=invalid)
    body = _guide_answer(
        service, [store.tables["pub_land_price"][0], _range_row(store)]
    )
    layer = body["payload"]["layers"][0]
    assert layer["features"] and layer["not_ranked"]
    for row in [*layer["features"], *layer["not_ranked"]]:
        assert "name_ar" not in row
        assert row["name_segments"] == [{"kind": "plain", "text": "INVENTED-Aster"}]


# An invented Arabic name for each district of the fixture, none with a digit.
_DISTRICT_NAMES = {
    letter: "حي مخترع " + word
    for letter, word in zip(
        "abcdefghij", "ألف باء جيم دال هاء واو زاي حاء طاء ياء".split(), strict=True
    )
}
# A district's Arabic name that holds a digit and may travel (document 03, DAT-155).
_NUMBERED = {**ADMITTED, "digits in two places": "7 {name} 12"}
# The code of the present rule for each text that it does not let travel.
_RULE_REFUSES = {
    "arabic-indic digit": "published_text_form",
    "persian digit": "published_text_form",
    "space after": "published_text_form",
    "space before": "published_text_form",
    "eight digits": "published_text_identifier",
    "eleven digits": "published_text_identifier",
    "longer than a chip": "published_text_length",
    "western beside arabic-indic": "published_text_character",
    "direction mark": "published_text_character",
    "line break": "published_text_character",
}


def _reference(value, record):
    """A published text that holds a digit, as one reference of its record."""
    return [
        {
            "kind": "reference",
            "referenceKind": "published_text",
            "value": value,
            "recordId": record,
        }
    ]


def _named_rows(layer, collection):
    """Each row of one list: its district letter, the record of its names, the row."""
    for row in layer[collection]:
        record = row["district_code" if collection == "not_ranked" else "feature_id"]
        letter = record.rsplit("-" if collection == "not_ranked" else ":", 1)[1]
        yield letter, record, row


def _rule_code(published):
    """The code of the present rule for a text, or None where it has none."""
    try:
        return _key_published_text_refusal(published)
    except ValidationError as error:
        # The rule raises what it does not withhold; this is its own code, unprojected.
        (detail,) = error.errors(include_input=False)
        return str(detail["ctx"]["error"])


def test_land_sends_an_arabic_name_with_a_western_digit_and_keeps_english(service):
    """The Western digit case of the test above, with its demand turned."""
    store = service[2]
    for district in store.tables["district"]:
        district.update(name_en="INVENTED-Aster", name_ar="حي مخترع 7")
    body = _guide_answer(
        service, [store.tables["pub_land_price"][0], _range_row(store)]
    )
    layer = body["payload"]["layers"][0]
    assert layer["features"] and layer["not_ranked"]
    for collection in ("features", "not_ranked"):
        for _letter, record, row in _named_rows(layer, collection):
            assert row["name_segments"] == [{"kind": "plain", "text": "INVENTED-Aster"}]
            assert row.get("name_ar") == _reference("حي مخترع 7", record)


@pytest.mark.parametrize("collection", ["features", "not_ranked"])
@pytest.mark.parametrize("form", sorted(_NUMBERED))
def test_land_arabic_name_with_a_digit_is_a_reference_of_the_same_record(
    service, collection, form
):
    client, _, store, _ = service
    english, published = {}, {}
    for district in store.tables["district"]:
        letter = district["district_key"].rsplit("-", 1)[1]
        english[letter] = "INVENTED " + letter.upper() + " 7"
        published[letter] = _NUMBERED[form].format(name=_DISTRICT_NAMES[letter])
        district.update(name_en=english[letter], name_ar=published[letter])
    layer = client.get("/api/layers/land_prices").json()["payload"]["layers"][0]
    seen = set()
    for letter, record, row in _named_rows(layer, collection):
        seen.add(letter)
        assert row["name_segments"] == _reference(english[letter], record)
        # The published name to the letter, on the record of the English name.
        assert row.get("name_ar") == _reference(published[letter], record)
    assert seen == set(_DISTRICT_NAMES)


def _guide_where_b_publishes(service, published):
    """The guide's answer where district b alone publishes this Arabic name."""
    client, _, store, _ = service
    for district in store.tables["district"]:
        letter = district["district_key"].rsplit("-", 1)[1]
        district["name_ar"] = published if letter == "b" else _DISTRICT_NAMES[letter]
    response = client.get("/api/layers/land_prices")
    assert response.status_code == 200
    return response.json()


def _check_b_keeps_its_english_name_alone(service, published):
    body = _guide_where_b_publishes(service, published)
    layer = body["payload"]["layers"][0]
    for collection in ("features", "not_ranked"):
        seen = set()
        for letter, _record, row in _named_rows(layer, collection):
            seen.add(letter)
            if letter == "b":
                # The field names alone: a failure here prints no refused text.
                fields = sorted(row)
                assert "name_ar" not in fields
                assert row["name_segments"] == [
                    {"kind": "plain", "text": "INVENTED-district-b"}
                ]
            else:
                assert row.get("name_ar") == [
                    {"kind": "plain", "text": _DISTRICT_NAMES[letter]}
                ]
        # The layer is there, with every district in both lists.
        assert seen == set(_DISTRICT_NAMES)
    # Nothing else moves: it is the answer of a district that publishes no name.
    assert body == _guide_where_b_publishes(service, None)


@pytest.mark.parametrize("absent", sorted(ABSENT))
def test_land_district_without_an_arabic_name_keeps_its_english_name(service, absent):
    published = ABSENT[absent]
    # No rule holds a blank back: it is left out because it is no name.
    assert not isinstance(published, str) or _rule_code(published) is None
    _check_b_keeps_its_english_name_alone(service, published)


@pytest.mark.parametrize("form", sorted(_RULE_REFUSES))
def test_land_arabic_name_that_the_rule_refuses_is_left_out(service, form):
    assert _RULE_REFUSES.keys() == REFUSED.keys()
    published = REFUSED[form].format(name=_DISTRICT_NAMES["b"])
    assert _rule_code(published) == _RULE_REFUSES[form]
    _check_b_keeps_its_english_name_alone(service, published)


@settings(
    max_examples=150,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)
@given(
    published=st.lists(
        st.one_of(
            st.none(),
            st.text(alphabet=_PIECES, max_size=12),
            st.text(max_size=30),
            st.integers(min_value=195, max_value=205).map(lambda n: "م" * n + "7"),
        ),
        min_size=10,
        max_size=10,
    )
)
@example(published=["حي مخترع 7"] * 10)
@example(
    published=[
        "²",
        "\x1c",
        "\x85\u00a0",
        "\ufeffم",
        None,
        "7",
        "\u0667",
        "7\u0667",
        " 7",
        "م" * 200 + "7",
    ]
)
def test_land_any_published_arabic_name_is_carried_whole_or_not_at_all(
    service, published
):
    client, _, store, _ = service
    names = {}
    for district, name in zip(store.tables["district"], published, strict=True):
        district["name_ar"] = name
        names[district["district_key"].rsplit("-", 1)[1]] = name
    layer = client.get("/api/layers/land_prices").json()["payload"]["layers"][0]
    for collection in ("features", "not_ranked"):
        seen = set()
        for letter, record, row in _named_rows(layer, collection):
            seen.add(letter)
            name = names[letter]
            if (
                isinstance(name, str)
                and any(not c.isspace() and c != "\ufeff" for c in name)
                and _may_be_shown(name)
                # A raised two is a numeral that no reference can carry.
                and not any(c.isdigit() and not c.isdecimal() for c in name)
            ):
                # Never corrected, cut or taken from another district.
                assert row.get("name_ar") == segments(name, record)
                # A name that is carried is never one the page would call blank.
                assert any(c not in PAGE_BLANK for c in name)
            else:
                assert "name_ar" not in row
        assert seen == set(names)


def test_land_price_classes_use_unrounded_published_values(service):
    body = _land_answer(service, ("100.01", "per_ft2"), ("100.00", "per_ft2"))
    layer = body["payload"]["layers"][0]
    higher, lower = _features(body)
    facts = _facts_by_id(body)
    assert [facts[f["fact_id"]]["value"] for f in (higher, lower)] == [1076, 1076]
    assert (higher["class_id"], lower["class_id"]) == ("band_mid_low", "band_low")
    assert layer["class_breaks"] == [
        {
            "group_key": "invented_commercial",
            "breaks": [
                {"class_id": "band_low", "fact_id": lower["fact_id"]},
                {"class_id": "band_mid_low", "fact_id": higher["fact_id"]},
            ],
        }
    ]


def test_land_price_mixed_bases_are_ordered_in_like_units(service):
    body = _land_answer(service, ("100.00", "per_ft2"), ("1076.00", "per_m2"))
    foot, metre = _features(body)
    # The exact first quotient exceeds the second, despite matching on screen.
    assert [foot["class_id"], metre["class_id"]] == ["band_mid_low", "band_low"]
    assert _facts_by_id(body)[metre["fact_id"]]["value"] == 1076


@pytest.mark.parametrize("refused", ["guide_price_class", "guide_price_published"])
def test_land_price_drops_the_row_if_either_source_is_missing(
    service, monkeypatch, refused
):
    original = LayerRead.fact

    def missing_source(self, table, metric, *args, **kwargs):
        if metric == refused:
            kwargs["source_id"] = "INVENTED-unregistered-source"
        return original(self, table, metric, *args, **kwargs)

    monkeypatch.setattr(LayerRead, "fact", missing_source)
    body = _land_answer(service, ("100", "per_ft2"))
    assert body["payload"].get("withheld") == [{"reason_key": "source_missing"}]
    assert body["status"] == "NO_DATA"
    assert body["facts"] == []
    assert _features(body) == []


_COMMERCIAL = "invented_commercial"
_RESIDENTIAL = "invented_residential"
_RANGE_SLOTS = {
    "low_fact_id": "guide_price_low",
    "high_fact_id": "guide_price_high",
    "published_low_fact_id": "guide_price_low_published",
    "published_high_fact_id": "guide_price_high_published",
}


def _range_row(store, key="b", basis="per_ft2", low="300.00", high="400.00"):
    return {
        **store.tables["pub_land_price"][0],
        "district_key": "INVENTED-district-" + key,
        "use_category": _COMMERCIAL,
        "guide_price": None,
        "guide_price_low": Decimal(low),
        "guide_price_high": Decimal(high),
        "price_basis": basis,
    }


@pytest.mark.parametrize(
    "low,high,expected",
    [
        ("10", "30", ("band_low", "band_mid")),
        ("21", "29", ("band_mid", "band_mid")),
        ("20", "20.01", ("band_mid_low", "band_mid")),
        ("50", "51", ("band_high", "above")),
        ("1", "9", ("below", "below")),
        ("55", "65", ("above", "above")),
    ],
)
def test_bound_positions_use_only_the_single_scale(service, low, high, expected):
    store = service[2]
    singles = [
        dict(row, guide_price=Decimal(price))
        for row, price in zip(
            store.tables["pub_land_price"][:5], range(10, 60, 10), strict=True
        )
    ]
    store.tables["pub_land_price"] = singles
    original = land(LayerRead(store, "land_prices"))["payload"]["layers"][0]
    row = _range_row(store, "h", low=low, high=high)
    body = _guide_answer(service, [*singles, row])
    layer = body["payload"]["layers"][0]
    assert layer["class_breaks"] == original["class_breaks"]
    assert layer["features"] == original["features"]
    (state,) = _guide_district(body, "h")["use_states"]
    assert (state.get("low_position"), state.get("high_position")) == expected
    assert len(body["facts"]) == 14
    assert "class_id" not in state


def test_bound_positions_compare_exact_like_units(service):
    store = service[2]
    single = dict(store.tables["pub_land_price"][0], guide_price=Decimal("100"))
    bounds = _range_row(store, "b", "per_m2", "1076.20", "1076.50")
    body = _guide_answer(service, [single, bounds])
    (state,) = _guide_district(body, "b")["use_states"]
    assert (state.get("low_position"), state.get("high_position")) == ("below", "above")


def _guide_answer(service, rows):
    client, _, store, _ = service
    store.tables["pub_land_price"] = rows
    response = client.get("/api/layers/land_prices")
    assert response.status_code == 200
    return response.json()


def _guide_district(body, key):
    matches = [
        z
        for z in body["payload"]["layers"][0]["not_ranked"]
        if z.get("district_code") == "district:INVENTED-district-" + key
    ]
    assert len(matches) == 1
    return matches[0]


@pytest.mark.parametrize(
    "basis,low,high,shown",
    [
        ("per_ft2", "300.00", "400.00", [3229, 4306, 300, 400]),
        ("per_ft2", "100.00", "100.01", [1076, 1076, 100, 100.01]),
        ("per_m2", "812.75", "990.00", [812.75, 990]),
    ],
)
def test_guide_range_bound_facts(service, basis, low, high, shown):
    store = service[2]
    row = _range_row(store, "b", basis, low, high)
    body = _guide_answer(service, [store.tables["pub_land_price"][0], row])
    district = _guide_district(body, "b")
    assert district.get("use_states")
    (state,) = district["use_states"]
    assert state["reason_key"] == "range_published"
    assert state["price_basis"] == basis
    slots = list(_RANGE_SLOTS)[: len(shown)]
    extra = {"price_divisor"} if basis == "per_ft2" else set()
    assert set(state) == {
        "use_category",
        "reason_key",
        "price_basis",
        *slots,
        *extra,
        "low_position",
        "high_position",
    }
    if extra:
        assert state["price_divisor"] == "0.09290304"
    assert len({state[s] for s in slots}) == len(shown)
    facts = _facts_by_id(body)
    assert len(facts) == len(shown) + 2 == len(body["facts"])
    for slot, value in zip(slots, shown, strict=True):
        fact = facts[state[slot]]
        published = slot.startswith("published_")
        assert fact["value"] == value
        assert fact["unit"] == ("qar_per_ft2" if published else "qar_per_m2")
        assert fact["caveat_keys"] == (
            ["calculated"] if not published and basis == "per_ft2" else []
        )
        assert fact["geography"] == {
            "kind": "public",
            "public_code": district["district_code"],
        }
        assert fact["period"] == "2025"
        assert fact["release_id"] == store.release_id
        assert fact["lineage_ref"] == "lin_pub_land_price"
        assert fact["fact_id"] == fact_id(
            release_id=store.release_id,
            metric_key=_RANGE_SLOTS[slot],
            geography=fact["geography"],
            period="2025",
            qualifiers={"use_category": _COMMERCIAL, "price_basis": basis},
        )


@pytest.mark.parametrize("refused", _RANGE_SLOTS.values())
def test_guide_range_atomic_withholding(service, monkeypatch, refused):
    original = LayerRead.fact

    def refuse_bound(self, table, metric, *args, **kwargs):
        if metric == refused:
            kwargs["source_id"] = "INVENTED-unregistered-bound"
        return original(self, table, metric, *args, **kwargs)

    monkeypatch.setattr(LayerRead, "fact", refuse_bound)
    store = service[2]
    rows = [store.tables["pub_land_price"][0], _range_row(store)]
    _assert_range_rollback(store, rows)
    body = _guide_answer(service, rows)
    assert body["payload"].get("withheld") == [{"reason_key": "source_missing"}]
    assert _guide_district(body, "b")["use_states"] == [
        {"use_category": _COMMERCIAL, "reason_key": "price_withheld"}
    ]
    assert len(body["facts"]) == 2
    assert all(f["geography"]["public_code"].endswith("-a") for f in body["facts"])


def test_guide_range_cases_preserve_single_classes(service):
    store = service[2]
    single = store.tables["pub_land_price"][0]
    homes = dict(single, use_category=_RESIDENTIAL, district_key="INVENTED-district-b")
    store.tables["pub_land_price"] = [single, homes]
    before = land(LayerRead(store, "land_prices"))["payload"]["layers"][0]
    body = _guide_answer(
        service,
        [
            single,
            homes,
            _range_row(store),
            _range_row(store, "c", "per_m2"),
            _range_row(store, "d", "per_unit"),
            dict(single, district_key="INVENTED-district-f", price_basis="unknown"),
        ],
    )
    payload = body["payload"]
    layer = payload["layers"][0]
    assert layer["class_breaks"] == before["class_breaks"]
    assert layer["features"] == before["features"]
    assert payload.get("withheld") == [{"reason_key": "price_basis_unknown"}] * 2
    assert all(not z["district_code"].endswith("-e") for z in layer["not_ranked"])
    for key, available, reasons in (
        ("a", [_COMMERCIAL], ["no_price_for_this_use"]),
        ("b", [_RESIDENTIAL], ["range_published"]),
        ("c", [], ["range_published", "no_price_for_this_use"]),
        ("d", [], ["price_withheld", "no_price_for_this_use"]),
        ("f", [], ["price_withheld", "no_price_for_this_use"]),
    ):
        district = _guide_district(body, key)
        assert district["reason_key"] == "no_single_price_here"
        assert district["available_uses"] == available
        states = district.get("use_states", [])
        assert [s["reason_key"] for s in states] == reasons, key
        assert [s["use_category"] for s in states] == [
            use for use in (_COMMERCIAL, _RESIDENTIAL) if use not in available
        ]
        for state in states:
            if state["reason_key"] != "range_published":
                assert set(state) == {"reason_key", "use_category"}


@pytest.mark.parametrize("with_class", [True, False])
def test_guide_range_only_use_is_reported_once(service, with_class):
    store = service[2]
    rows = [_range_row(store), _range_row(store, "c")]
    if with_class:
        rows.append(dict(store.tables["pub_land_price"][0], use_category=_RESIDENTIAL))
    body = _guide_answer(service, rows)
    assert body["payload"].get("withheld") == [{"reason_key": "no_class_for_use"}]
    layer = body["payload"]["layers"][0]
    assert layer.get("class_breaks", [])[-1:] == [
        {"group_key": _COMMERCIAL, "breaks": []}
    ]
    assert all(f["class_group"] != _COMMERCIAL for f in layer["features"])
    assert len(body["facts"]) == (10 if with_class else 8)
    assert body["status"] == "ok"
    for key in "bc":
        state = _guide_district(body, key)["use_states"][-1]
        assert state["reason_key"] == "range_published"
        assert state["low_position"] == state["high_position"] == "unscaled"


def test_unverified_pair_alone_does_not_offer_a_use_or_a_scale(service):
    store = service[2]
    body = _guide_answer(service, [_range_row(store, basis="per_unit")])
    assert body["payload"].get("withheld") == [{"reason_key": "price_basis_unknown"}]
    assert body["status"] == "NO_DATA"
    assert body["facts"] == []
    assert "class_breaks" not in body["payload"]["layers"][0]


def test_land_missing_uses_once_per_district(service):
    client, *_ = service
    body = client.get("/api/layers/land_prices").json()
    layer = body["payload"]["layers"][0]
    check_extra_guide_use(body)
    missing = layer.pop("not_ranked", [])
    assert body["payload"].pop("withheld", []) == [{"reason_key": "no_class_for_use"}]
    # Rebuild the old single-slot view from the actual published facts. Keep
    # its original hash over prices, IDs, classifications and credits.
    facts = _facts_by_id(body)
    assert len(facts) == 2 * len(layer["features"])
    published = []
    for feature in layer["features"]:
        assert feature.pop("price_basis") == "per_ft2"
        assert feature.pop("price_divisor") == "0.09290304"
        original = facts[feature.pop("published_price_fact_id")]
        assert original["fact_id"] != feature["fact_id"]
        published.append({**original, "fact_id": feature["fact_id"]})
    body["facts"] = published
    assert hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest() == (
        "38650d9f1586f46423a8196c6d1558d1927f9bd7b562b2ee57af64a0dd5d9fba"
    )
    assert missing == [
        {
            "feature_id": "district:INVENTED-district-" + key + ":" + _RESIDENTIAL,
            "district_code": "district:INVENTED-district-" + key,
            "name_segments": [{"kind": "plain", "text": "INVENTED-district-" + key}],
            "ring": feature["ring"],
            "reason_key": "no_single_price_here",
            "available_uses": ["invented_commercial"],
            "use_states": [
                {
                    "use_category": "invented_residential",
                    "reason_key": "no_price_for_this_use",
                }
            ],
        }
        for key, feature in zip("bcdefghi", layer["features"][2:10], strict=True)
    ]


def test_land_without_any_use_has_no_outline(service):
    client, _ledger, store, _calls = service
    store.tables["pub_land_price"] = [
        r
        for r in store.tables["pub_land_price"]
        if r["district_key"] != "INVENTED-district-b"
    ]
    layer = client.get("/api/layers/land_prices").json()["payload"]["layers"][0]
    assert [row["district_code"] for row in layer["not_ranked"]] == [
        "district:INVENTED-district-" + key for key in "acdefghij"
    ]
    assert [
        (row.get("district_code"), row["available_uses"])
        for row in layer.get("not_ranked", [])
        if _RESIDENTIAL not in row["available_uses"]
    ] == [
        *(
            ("district:INVENTED-district-" + k, ["invented_commercial"])
            for k in "cdefghi"
        ),
    ]


def test_land_missing_geometry_is_left_out(service):
    client, _ledger, store, _calls = service
    store.tables["district"][2]["geometry"] = None
    response = client.get("/api/layers/land_prices")
    assert response.status_code == 200
    layer = response.json()["payload"]["layers"][0]
    assert all(not row["feature_id"].endswith(":c") for row in layer["features"])
    assert all(
        row["district_code"] != "district:INVENTED-district-c"
        for row in layer["not_ranked"]
    )


def test_land_no_prices_keeps_no_data(service):
    client, _ledger, store, _calls = service
    store.tables["pub_land_price"] = []
    body = client.get("/api/layers/land_prices").json()
    assert body["status"] == "NO_DATA"
    assert body["facts"] == []
    assert "not_ranked" not in body["payload"]["layers"][0]


def test_broken_chain_never_emits_feature(service):
    client, _ledger, store, _calls = service
    store.tables["fact_lineage"] = []
    assert client.get("/api/layers/land_prices").json()["facts"] == []


def test_classless_feature_refused_before_emission(service):
    from unittest.mock import patch

    client, *_ = service
    with patch(
        "eii_product.api.public_layers.class_group",
        return_value={"group_key": None, "breaks": []},
    ):
        response = client.get("/api/layers/land_prices")
    assert response.status_code == 500
    assert set(response.json()) == {"error"}


@pytest.mark.parametrize(
    "key,table",
    [
        ("land_prices", "pub_land_price"),
        ("public_places", "pub_place"),
        ("night_lights", "pub_night_lights"),
        ("fdi_projects", "fdi_projects"),
    ],
)
def test_row_source_must_belong_to_its_chain(service, key, table):
    client, _ledger, store, _calls = service
    store.tables[table] = [
        {**row, "source_id": "INVENTED-unregistered-source"}
        for row in store.tables[table]
    ]
    body = client.get(
        "/api/layers/" + key + ("?month_key=2026-03" if key == "night_lights" else "")
    ).json()
    assert not any(f["lineage_ref"] == "lin_" + table for f in body["facts"])


def test_hero_without_rankable_values_is_no_data(service):
    client, _ledger, store, _calls = service
    store.tables["pub_zone_utility"] = [
        {**r, "value": Decimal(100)} for r in store.tables["pub_zone_utility"]
    ]
    body = client.get("/api/layers/zone_electricity_growth").json()
    assert body["status"] == "NO_DATA" and body["facts"] == []


@pytest.mark.parametrize(
    "announced,kind",
    [
        ("2025", "calendar_year"),
        ("2025-03", "calendar_month"),
        ("2025-03-04", "calendar_date"),
    ],
)
def test_fdi_preserves_published_date_precision(service, announced, kind):
    client, _ledger, store, _calls = service
    store.tables["fdi_projects"] = [
        {**r, "announced": announced} for r in store.tables["fdi_projects"]
    ]
    body = client.get("/api/layers/fdi_projects").json()
    feature = body["payload"]["layers"][0]["features"][0]
    assert feature["announced"]["referenceKind"] == kind
    assert feature["announced"]["value"] == announced


def test_fdi_gatherer_copies_registered_credit_not_publisher(service):
    client, *_ = service
    body = client.get("/api/layers/fdi_projects").json()
    assert (
        body["payload"]["credits"]["gatherer"]
        == body["payload"]["sources"][0]["attribution"]
    )


def test_fdi_published_fields_fact_slots_filters_and_placement(service):
    client, _ledger, store, _calls = service
    seed_contract_rows(store)
    body = client.get("/api/layers/fdi_projects").json()
    features = body["payload"]["layers"][0]["features"]
    assert len(features) == 4
    feature = features[0]
    assert feature["place_key"] == "INVENTED-landmark-a"
    assert body["payload"]["gazetteer_points"] == ["INVENTED-landmark-a"]
    assert set(body["payload"]["filter_options"]) == {
        "sector",
        "source_country",
        "period",
        "stated_location",
    }
    facts = {fact["fact_id"]: fact for fact in body["facts"]}
    slots = [
        feature[key]
        for key in ("capex_fact_id", "jobs_fact_id", "lon_fact_id", "lat_fact_id")
    ]
    assert len(set(slots)) == 4
    assert [(facts[key]["value"], facts[key]["unit"]) for key in slots] == [
        (12.5, "usd_million"),
        (12.5, "announced_jobs"),
        (1.5, "decimal_degree"),
        (1.25, "decimal_degree"),
    ]
    for name, value in store.tables["fdi_projects"][0].items():
        if name in {"source_id", "capex_value", "jobs", "lng", "lat", "announced"}:
            continue
        segments = feature["field_segments"][name]
        assert "".join(s.get("text", s.get("value", "")) for s in segments) == str(
            value
        )
        for segment in segments:
            if segment["kind"] == "reference":
                assert facts[segment["recordId"]]["value"] == str(value)
    assert "position" not in features[1]
    assert features[2]["position"] == [1, 1]


def test_mixed_places_preserve_record_source_and_release(service):
    client, _ledger, store, _calls = service
    seed_contract_rows(store)
    body = client.get("/api/layers/public_places").json()
    features = body["payload"]["layers"][0]["features"]
    assert {feature["source_id"] for feature in features} == {
        store.tables["pub_place"][0]["source_id"],
        "INVENTED-fsq-source",
    }
    sources = {source["sourceId"]: source for source in body["payload"]["sources"]}
    assert sources["INVENTED-fsq-source"]["sourceRelease"]["value"] == "2025-01-10"
    assert (
        sources["INVENTED-fsq-source"]["sourceRelease"]["referenceKind"]
        == "calendar_date"
    )


@pytest.mark.parametrize("release", [None, "2025-02-29", "2025-01"])
def test_fsq_release_reference_refuses_missing_or_invalid_date(service, release):
    client, _ledger, store, _calls = service
    seed_contract_rows(store)
    store.tables["pub_place_fsq"] = [
        {**row, "source_release": release} for row in store.tables["pub_place_fsq"]
    ]
    response = client.get("/api/layers/public_places")
    assert response.status_code == 500 and set(response.json()) == {"error"}


def test_fsq_source_cannot_claim_two_release_dates(service):
    client, _ledger, store, _calls = service
    seed_contract_rows(store)
    first = store.tables["pub_place_fsq"][0]
    store.tables["pub_place_fsq"] = [
        first,
        {
            **first,
            "fsq_place_id": "INVENTED-fsq-second",
            "source_release": "2025-02-06",
        },
    ]
    response = client.get("/api/layers/public_places")
    assert response.status_code == 500 and set(response.json()) == {"error"}


def test_fdi_capex_unit_is_never_assumed(service):
    client, _ledger, store, _calls = service
    seed_contract_rows(store)
    store.tables["fdi_projects"] = [
        {**store.tables["fdi_projects"][0], "capex_unit": "INVENTED-unsupported"}
    ]
    assert client.get("/api/layers/fdi_projects").status_code == 500


def test_fdi_null_fields_and_published_zero_are_not_filled_or_dropped(service):
    client, _ledger, store, _calls = service
    seed_contract_rows(store)
    first = store.tables["fdi_projects"][0]
    store.tables["fdi_projects"] = [
        {
            **first,
            "capex_value": Decimal(0),
            "jobs": Decimal(0),
            "sub_sector": None,
            "place_key": None,
            "lat": None,
            "lng": None,
        }
    ]
    body = client.get("/api/layers/fdi_projects").json()
    feature = body["payload"]["layers"][0]["features"][0]
    facts = {fact["fact_id"]: fact for fact in body["facts"]}
    assert facts[feature["capex_fact_id"]]["value"] == 0
    assert facts[feature["jobs_fact_id"]]["value"] == 0
    assert "sub_sector" not in feature["field_segments"]
    assert "position" not in feature
    assert body["payload"]["gazetteer_points"] == []


def test_fdi_field_verification_failure_refuses_the_complete_route(service):
    """Plant a failed field-chain verification after the primary binding passed."""
    from unittest.mock import patch

    from eii_product.api.public_layers import LayerRead

    client, _ledger, store, _calls = service
    seed_contract_rows(store)
    original = LayerRead.fact

    def fail_field(ctx, table, metric, *args, **kwargs):
        return (
            None
            if metric == "fdi_field"
            else original(ctx, table, metric, *args, **kwargs)
        )

    with patch.object(LayerRead, "fact", fail_field):
        response = client.get("/api/layers/fdi_projects")
    assert response.status_code == 500 and set(response.json()) == {"error"}


ACCIDENT_FEATURE_KEYS = {
    "caveat_keys",
    "evidence_status",
    "fact_id",
    "feature_id",
    "geography_code",
    "geometry_kind",
    "label_key",
    "metric_key",
    "name_segments",
    "provenance",
    "ring",
    "source_id",
    "source_zone",
    "source_zone_fact_id",
    "subject",
    "year",
}
CORRUPT_ACCIDENT_CASES = (
    ("empty", "accident_table_empty"),
    ("unknown_coverage", "accident_coverage_invalid"),
    ("counted_null_count", "accident_coverage_invalid"),
    ("counted_null_zone", "accident_coverage_invalid"),
    ("non_counted_with_count", "accident_coverage_invalid"),
    ("geography_missing_with_zone", "accident_coverage_invalid"),
    ("negative_count", "accident_count_invalid"),
    ("non_integer_count", "accident_count_invalid"),
    ("boolean_count", "accident_count_invalid"),
    ("period_not_year", "accident_period_invalid"),
    ("source_zone_not_digits", "accident_zone_invalid"),
    ("duplicate_source_period", "accident_row_duplicate"),
    ("mixed_confirmation", "accident_coverage_invalid"),
)


def _features(body):
    return body["payload"]["layers"][0]["features"]


def _facts_by_id(body):
    return {item["fact_id"]: item for item in body["facts"]}


def _assert_error_only(response, message_key):
    assert response.status_code == 500
    body = response.json()
    assert set(body) == {"error"}
    assert body["error"]["code"] == "INTERNAL"
    assert body["error"]["message_key"] == message_key


def _night_cells(store):
    existing = store.tables["pub_night_lights"]
    template = existing[0]
    cell_a = template["cell"]
    cell_b = next(row["cell"] for row in existing if row["cell"] != cell_a)
    return template, cell_a, cell_b


def _night_row(template, cell, period, radiance):
    return {
        **template,
        "cell": cell,
        "period": period,
        "radiance": Decimal(radiance),
        "source_id": template["source_id"],
    }


def _plant_night(store, rows):
    store.tables["pub_night_lights"] = rows


def _accident_row(**overrides):
    row = {
        "source_id": "INVENTED-accident-source",
        "coverage_key": "counted",
        "accident_count": 3,
        "period": "2025",
        "source_zone": "12",
        "zone_code": "INVENTED-zone-a",
    }
    row.update(overrides)
    return row


def _bind_accident_source(store):
    for line in store.tables["fact_lineage"]:
        if line["table_name"] == "pub_accident_zone":
            line["source_id"] = "INVENTED-accident-source"
    registry = store.tables["source_registry"]
    if any(row["source_id"] == "INVENTED-accident-source" for row in registry):
        return
    template = next(row for row in registry if row["source_id"] == "src-invented")
    store.tables["source_registry"] = [
        *registry,
        {**template, "source_id": "INVENTED-accident-source"},
    ]


def _plant_accidents(store, rows):
    _bind_accident_source(store)
    store.tables["pub_accident_zone"] = [dict(row) for row in rows]


def _corrupt_rows(case):
    base = _accident_row()
    unconfirmed = _accident_row(
        period="2024",
        source_zone="11",
        coverage_key="measure_unconfirmed",
        accident_count=None,
        zone_code=None,
    )
    rows = {
        "empty": [],
        "unknown_coverage": [{**base, "coverage_key": "INVENTED"}],
        "counted_null_count": [{**base, "accident_count": None}],
        "counted_null_zone": [{**base, "zone_code": None}],
        "non_counted_with_count": [
            {
                **base,
                "coverage_key": "geography_missing",
                "accident_count": 3,
                "zone_code": None,
            }
        ],
        "geography_missing_with_zone": [
            {
                **base,
                "coverage_key": "geography_missing",
                "accident_count": None,
                "zone_code": "INVENTED-zone-a",
            }
        ],
        "negative_count": [{**base, "accident_count": -1}],
        "non_integer_count": [{**base, "accident_count": 1.5}],
        "boolean_count": [{**base, "accident_count": True}],
        "period_not_year": [{**base, "period": "2025-01"}],
        "source_zone_not_digits": [{**base, "source_zone": "A"}],
        "duplicate_source_period": [base, {**base, "accident_count": 4}],
        "mixed_confirmation": [base, unconfirmed],
    }
    return rows[case]


def _track_queries(monkeypatch, store):
    queries = []
    original = store.fetch

    def tracked(query, params):
        queries.append(query.name)
        return original(query, params)

    monkeypatch.setattr(store, "fetch", tracked)
    return queries


def test_night_lights_default_uses_last_release_month(service, monkeypatch):
    client, _ledger, store, _calls = service
    template, cell_a, cell_b = _night_cells(store)
    _plant_night(
        store,
        [
            _night_row(template, cell_a, "2026-02", "3.0000"),
            _night_row(template, cell_a, "2026-03", "4.0000"),
            _night_row(template, cell_b, "2026-03", "7.0000"),
        ],
    )
    seen = []
    original = LayerRead.rows

    def spy(self, table, query, **params):
        seen.append((query, dict(params)))
        return original(self, table, query, **params)

    monkeypatch.setattr(LayerRead, "rows", spy)
    response = client.get("/api/layers/night_lights")
    assert response.status_code == 200
    body = response.json()
    months_at = next(
        index
        for index, (query, _params) in enumerate(seen)
        if query == "layer_night_lights_months"
    )
    values_at = next(
        index
        for index, (query, _params) in enumerate(seen)
        if query == "layer_night_lights"
    )
    assert months_at < values_at
    assert seen[values_at][1]["month_key"] == "2026-03"
    assert body["payload"]["night"]["month"] == "2026-03"
    facts = _facts_by_id(body)
    assert facts
    assert {fact["period"] for fact in facts.values()} == {"2026-03"}
    for feature in _features(body):
        assert facts[feature["fact_id"]]["period"] == "2026-03"


def test_night_lights_explicit_month_overrides_default(service):
    client, _ledger, store, _calls = service
    template, cell_a, cell_b = _night_cells(store)
    _plant_night(
        store,
        [
            _night_row(template, cell_a, "2026-02", "3.0000"),
            _night_row(template, cell_a, "2026-03", "4.0000"),
            _night_row(template, cell_b, "2026-03", "7.0000"),
        ],
    )
    response = client.get("/api/layers/night_lights?month_key=2026-02")
    assert response.status_code == 200
    body = response.json()
    features = _features(body)
    facts = _facts_by_id(body)
    assert body["payload"]["night"]["month"] == "2026-02"
    assert {fact["period"] for fact in facts.values()} == {"2026-02"}
    assert len(features) == 1
    assert Decimal(str(facts[features[0]["fact_id"]]["value"])) == Decimal("3.0000")


def test_night_lights_area_payload_binds_cell_value_and_night_metadata(service):
    client, _ledger, store, _calls = service
    template, cell, _cell_b = _night_cells(store)
    _plant_night(store, [_night_row(template, cell, "2026-03", "4.0000")])
    response = client.get("/api/layers/night_lights?month_key=2026-03")
    assert response.status_code == 200
    body = response.json()
    features = _features(body)
    assert len(features) == 1
    feature = features[0]
    h3_cell = int_to_str(cell)
    assert feature["feature_id"] == "night:" + str(cell)
    assert feature["cell"] == h3_cell
    assert feature["resolution"] == get_resolution(h3_cell)
    assert feature["geometry_kind"] == "hex"
    assert feature["provenance"] == "public"
    assert feature["subject"] == "statistic"
    assert feature["metric_key"] == "radiance_class"
    fact = _facts_by_id(body)[feature["fact_id"]]
    assert Decimal(str(fact["value"])) == Decimal("4.0000")
    assert fact["unit"] == "radiance_nw_cm2_sr"
    assert fact["period"] == "2026-03"
    assert fact["geography"]["public_code"] == "cell:" + str(cell)
    night = body["payload"]["night"]
    assert set(night) == {"month", "direction", "class_id", "unit", "caveat_key"}
    assert night["month"] == "2026-03"
    assert night["direction"] == "higher"
    assert night["class_id"] == feature["class_id"]
    assert night["unit"] == "radiance_nw_cm2_sr"
    assert night["caveat_key"] == "night_lights_not_activity"


def test_night_lights_absent_month_has_empty_no_data_payload(service):
    client, _ledger, store, _calls = service
    template, cell_a, cell_b = _night_cells(store)
    _plant_night(
        store,
        [
            _night_row(template, cell_a, "2026-02", "3.0000"),
            _night_row(template, cell_b, "2026-03", "7.0000"),
        ],
    )
    response = client.get("/api/layers/night_lights?month_key=2030-01")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "NO_DATA"
    assert body["facts"] == []
    layer = body["payload"]["layers"][0]
    assert layer["key"] == "night_lights"
    assert layer["features"] == []
    assert "night" not in body["payload"]


def test_night_lights_every_value_keeps_month_and_not_activity_wording(service):
    client, _ledger, store, _calls = service
    template, cell_a, cell_b = _night_cells(store)
    _plant_night(
        store,
        [
            _night_row(template, cell_a, "2026-02", "3.0000"),
            _night_row(template, cell_a, "2026-03", "4.0000"),
            _night_row(template, cell_b, "2026-03", "7.0000"),
        ],
    )
    response = client.get("/api/layers/night_lights?month_key=2026-03")
    assert response.status_code == 200
    body = response.json()
    facts = _facts_by_id(body)
    features = _features(body)
    assert len(features) == 2
    assert body["payload"]["night"]["month"] == "2026-03"
    assert body["payload"]["night"]["caveat_key"] == "night_lights_not_activity"
    for feature in features:
        fact = facts[feature["fact_id"]]
        assert fact["period"] == "2026-03"
        assert fact["caveat_keys"] == ["night_lights_not_activity"]
        assert fact["label_en"] == "Published layer value"
        assert fact["label_ar"] == "قيمة الطبقة المنشورة"


def test_accidents_latest_year_rows_facts_and_feature_contract(service):
    client, _ledger, store, _calls = service
    _plant_accidents(
        store,
        [
            _accident_row(
                period="2024",
                source_zone="11",
                zone_code="INVENTED-zone-b",
                accident_count=1,
            ),
            _accident_row(),
        ],
    )
    response = client.get("/api/layers/accidents")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    features = _features(body)
    assert len(features) == 1
    feature = features[0]
    assert feature["feature_id"] == "accidents:12:2025"
    assert feature["geometry_kind"] == "outline"
    assert "position" not in feature
    assert feature["metric_key"] == "accident_count"
    assert feature["subject"] == "statistic"
    assert feature["geography_code"] == "zone:INVENTED-zone-a"
    assert feature["source_zone"] == "12"
    assert feature["year"] == "2025"
    assert feature["label_key"] == "accident_count_context"
    assert feature["evidence_status"] == "inferred"
    assert feature["caveat_keys"] == ["accidents_recorded_not_risk"]
    assert set(feature) == ACCIDENT_FEATURE_KEYS
    assert "safety_verdict" not in feature
    facts = _facts_by_id(body)
    count_fact = facts[feature["fact_id"]]
    zone_fact = facts[feature["source_zone_fact_id"]]
    assert count_fact["value"] == 3
    assert count_fact["unit"] == "count"
    assert count_fact["period"] == "2025"
    assert count_fact["evidence_status"] == "inferred"
    assert count_fact["caveat_keys"] == ["accidents_recorded_not_risk"]
    assert zone_fact["value"] == "12"
    assert zone_fact["unit"] == "published_text"
    for item in body["facts"]:
        fact = Fact.model_validate_json(json.dumps(item))
        assert (
            validate_chain(
                fact.lineage_ref,
                store.tables["fact_lineage"],
                store.tables["source_registry"],
            )
            is None
        )
    assert body["coverage_report"] == {"counts": {"counted": 1, "geography_missing": 0}}


@pytest.mark.parametrize("case,message_key", CORRUPT_ACCIDENT_CASES)
def test_accidents_rejects_corrupt_dated_rows(service, case, message_key):
    client, _ledger, store, _calls = service
    _plant_accidents(store, _corrupt_rows(case))
    response = client.get("/api/layers/accidents")
    _assert_error_only(response, message_key)
    if case == "empty":
        assert response.json().get("status") != "NO_DATA"


def test_accidents_row_source_must_belong_to_its_chain(service):
    client, _ledger, store, _calls = service
    _plant_accidents(store, [_accident_row(source_id="INVENTED-unregistered-source")])
    response = client.get("/api/layers/accidents")
    _assert_error_only(response, "accident_lineage_broken")
    assert "facts" not in response.json()
    assert "payload" not in response.json()


def test_accidents_absent_table_is_closed_no_data(service, monkeypatch):
    client, _ledger, store, _calls = service
    store.tables["release_manifest"] = [
        row
        for row in store.tables["release_manifest"]
        if row["table_name"] != "pub_accident_zone"
    ]
    queries = _track_queries(monkeypatch, store)
    response = client.get("/api/layers/accidents")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "NO_DATA"
    assert body.get("reason") == "accident_source_missing"
    assert body["facts"] == []
    assert _features(body) == []
    assert body["coverage_report"] == {"counts": {}}
    assert "layer_accidents" not in queries


def test_accidents_measure_unconfirmed_is_closed_no_data(service):
    client, _ledger, store, _calls = service
    _plant_accidents(
        store,
        [
            _accident_row(
                coverage_key="measure_unconfirmed",
                accident_count=None,
                zone_code=None,
            )
        ],
    )
    response = client.get("/api/layers/accidents")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "NO_DATA"
    assert body.get("reason") == "accident_measure_unconfirmed"
    assert body["facts"] == []
    assert _features(body) == []
    assert body["coverage_report"] == {"counts": {"measure_unconfirmed": 1}}


@pytest.mark.parametrize("kind", ["unplaced_zone", "geography_missing_row"])
def test_accidents_missing_supported_geography_is_closed_no_data(service, kind):
    client, _ledger, store, _calls = service
    if kind == "unplaced_zone":
        rows = [_accident_row(zone_code="INVENTED-zone-unplaced")]
    else:
        rows = [
            _accident_row(
                coverage_key="geography_missing",
                accident_count=None,
                zone_code=None,
            )
        ]
    _plant_accidents(store, rows)
    response = client.get("/api/layers/accidents")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "NO_DATA"
    assert body.get("reason") == "accident_geography_missing"
    assert body["facts"] == []
    assert _features(body) == []
    assert body["coverage_report"] == {"counts": {"counted": 0, "geography_missing": 1}}


def test_accidents_partial_geography_coverage_is_reported(service):
    client, _ledger, store, _calls = service
    _plant_accidents(
        store,
        [
            _accident_row(source_zone="12", zone_code="INVENTED-zone-a"),
            _accident_row(
                source_zone="13",
                zone_code="INVENTED-zone-unplaced",
                accident_count=4,
            ),
        ],
    )
    response = client.get("/api/layers/accidents")
    assert response.status_code == 200
    body = response.json()
    features = _features(body)
    assert len(features) == 1
    assert features[0]["source_zone"] == "12"
    assert features[0]["geography_code"] == "zone:INVENTED-zone-a"
    assert all(
        "INVENTED-zone-unplaced" not in feature["geography_code"]
        for feature in features
    )
    assert body["coverage_report"] == {"counts": {"counted": 1, "geography_missing": 1}}


def test_accidents_rejects_unsupported_period_and_geography_selectors(service):
    client, _ledger, store, _calls = service
    _plant_accidents(store, [_accident_row()])
    for path in (
        "/api/layers/accidents?period=2030",
        "/api/layers/accidents?zone_code=INVENTED-zone-b",
    ):
        response = client.get(path)
        assert response.status_code == 422
        assert response.json() == {"error": {"code": "INVALID_ARGUMENT"}}


def test_accidents_point_geometry_is_refused(service):
    client, _ledger, store, _calls = service
    point = store.tables["pub_rail_plan"][0]["geometry"]
    for zone in store.tables["zone"]:
        if zone["zone_code"] == "INVENTED-zone-a":
            zone["geometry"] = point
    _plant_accidents(store, [_accident_row()])
    response = client.get("/api/layers/accidents")
    _assert_error_only(response, "source_geometry_invalid")


def test_accidents_cross_geography_allocation_is_refused(service):
    client, _ledger, store, _calls = service
    _plant_accidents(
        store,
        [
            _accident_row(source_zone="12", zone_code="INVENTED-zone-a"),
            _accident_row(
                source_zone="13",
                zone_code="INVENTED-zone-a",
                accident_count=4,
            ),
        ],
    )
    response = client.get("/api/layers/accidents")
    _assert_error_only(response, "accident_geography_allocation")


def test_rail_point_cannot_be_labelled_operating(service):
    client, _ledger, store, _calls = service
    planted = dict(store.tables["pub_rail_plan"][0])
    planted["status_key"] = "operating"
    store.tables["pub_rail_plan"] = [planted]
    response = client.get("/api/layers/rail_plan")
    assert response.status_code == 200
    features = _features(response.json())
    points = [feature for feature in features if feature["geometry_kind"] == "point"]
    assert points
    assert all(feature.get("status_key") == "planned" for feature in points)
    assert all(feature.get("status_key") != "operating" for feature in features)
    assert store.tables["pub_rail_plan"][0]["status_key"] == "operating"


def test_accidents_unsourced_safety_verdict_is_refused(service, monkeypatch):
    client, _ledger, store, _calls = service
    _plant_accidents(store, [_accident_row()])
    original = LayerRead.feature

    def plant_verdict(self, identifier, fact, metric, **fields):
        feature = original(self, identifier, fact, metric, **fields)
        if self.key == "accidents":
            feature["safety_verdict"] = "INVENTED"
        return feature

    monkeypatch.setattr(LayerRead, "feature", plant_verdict)
    response = client.get("/api/layers/accidents")
    _assert_error_only(response, "fields_refused")


def _assert_range_rollback(store, rows):
    """A failed read must leave no partial bound even before HTTP projection."""
    store.tables["pub_land_price"] = rows
    ctx = LayerRead(store, "land_prices")
    try:
        land(ctx)
    finally:
        assert ctx.withheld == [{"reason_key": "source_missing"}]
        assert len(ctx.facts) == 2  # Only the unchanged single and its companion.


@pytest.mark.parametrize("case", ["single", "range", "absent", "sales"])
def test_price_ground_map(service, case):
    from shapely.geometry import Polygon, box

    client, _, store, _ = service
    single = dict(
        store.tables["pub_land_price"][0],
        geometry=box(0, 0, 1, 1).wkb,
        outline_meets_district=True,
    )
    ranged = dict(
        _range_row(store), geometry=box(4, 4, 5, 5).wkb, outline_meets_district=False
    )
    store.tables["pub_land_price"] = [single, ranged]
    if case == "sales":
        answer = client.get("/api/layers/property_prices").json()
        assert {"reason_key": "district_outlines_disagree"} in answer["payload"].get(
            "withheld", []
        )
        assert answer["facts"]
        assert all(
            not f["geography"]["public_code"].endswith("-b") for f in answer["facts"]
        )
        return
    body = _guide_answer(service, [single, ranged])
    layer = body["payload"]["layers"][0]
    if case == "absent":
        assert [r.get("district_code") for r in layer["not_ranked"]] == [
            "district:INVENTED-district-b"
        ]
    elif case == "range":
        item = _guide_district(body, "b")
        assert item["use_states"][0]["reason_key"] == "range_published"
        assert Polygon(item["ring"]).wkb == ranged["geometry"]
    else:
        assert Polygon(layer["features"][0]["ring"]).wkb == single["geometry"]


def test_sales_without_price_table(service):
    client, _, store, _ = service
    del store.tables["pub_land_price"]
    store.tables["release_manifest"] = [
        r
        for r in store.tables["release_manifest"]
        if r["table_name"] != "pub_land_price"
    ]
    body = client.get("/api/layers/property_prices").json()
    assert {r["series"] for r in _features(body)} == {
        "property_sales",
        "residential_unit_sales",
    }
    assert {"reason_key": "district_outlines_disagree"} not in body["payload"].get(
        "withheld", []
    )


def test_range_has_its_own_ground_beside_a_different_use(service):
    from shapely.geometry import Polygon, box

    store = service[2]
    single = store.tables["pub_land_price"][0]
    homes = dict(single, district_key="INVENTED-district-b", use_category="aaa_home")
    ranged = dict(_range_row(store), geometry=box(1, 1, 2, 2).wkb)
    body = _guide_answer(service, [single, homes, ranged])
    assert Polygon(_guide_district(body, "b")["ring"]).wkb == ranged["geometry"]


def _guide_outlines(service, *, shared=False, absent=False):
    from shapely.geometry import box

    store = service[2]
    single = store.tables["pub_land_price"][0]
    first = dict(_range_row(store, basis="per_m2"), geometry=box(1, 1, 2, 2).wkb)
    second = dict(
        _range_row(store, basis="per_m2", low="500.00", high="600.00"),
        use_category=_RESIDENTIAL,
        geometry=first["geometry"] if shared else box(4, 4, 5, 5).wkb,
    )
    singles = [single, dict(single, use_category=_RESIDENTIAL)]
    if absent:
        singles.append(dict(single, use_category="invented_other"))
    # Encounter the residential row first to distinguish row order from use order.
    return _guide_answer(service, [*singles, second, first]), (first, second)


def test_two_ranges_on_disjoint_outlines(service):
    from shapely.geometry import Polygon

    body, rows = _guide_outlines(service)
    entries = body["payload"]["layers"][0]["not_ranked"]
    assert len(entries) == 2
    facts = _facts_by_id(body)
    for entry, row in zip(entries, rows, strict=True):
        assert Polygon(entry["ring"]).wkb == row["geometry"]
        code = "district:" + row["district_key"]
        use = row["use_category"]
        assert entry["district_code"] == code
        assert entry["feature_id"] == code + ":" + use
        assert entry["available_uses"] == []
        (state,) = entry["use_states"]
        assert state["use_category"] == use
        assert state["reason_key"] == "range_published"
        for slot in ("low_fact_id", "high_fact_id"):
            fact = facts[state[slot]]
            metric = _RANGE_SLOTS[slot]
            assert fact["value"] == row[metric]
            assert fact["geography"]["public_code"] == code
            assert fact["lineage_ref"] == "lin_pub_land_price"
            assert fact["fact_id"] == fact_id(
                release_id=service[2].release_id,
                metric_key=metric,
                geography=fact["geography"],
                period=row["period"],
                qualifiers={"use_category": use, "price_basis": row["price_basis"]},
            )


def test_shared_range_outline(service):
    body, _ = _guide_outlines(service, shared=True)
    (entry,) = body["payload"]["layers"][0]["not_ranked"]
    assert [s["use_category"] for s in entry["use_states"]] == [
        _COMMERCIAL,
        _RESIDENTIAL,
    ]
    assert entry["feature_id"] == "district:INVENTED-district-b:" + _COMMERCIAL


def test_missing_use_once_on_first_range(service):
    from shapely.geometry import Polygon

    body, rows = _guide_outlines(service, absent=True)
    entries = body["payload"]["layers"][0]["not_ranked"]
    assert [[s["use_category"] for s in e["use_states"]] for e in entries] == [
        [_COMMERCIAL, "invented_other"],
        [_RESIDENTIAL],
    ]
    assert entries[0]["use_states"][1]["reason_key"] == "no_price_for_this_use"
    assert Polygon(entries[0]["ring"]).wkb == rows[0]["geometry"]


def test_withheld_use_keeps_its_own_outline(service):
    from shapely.geometry import Polygon, box

    store = service[2]
    single = store.tables["pub_land_price"][0]
    ranged = dict(_range_row(store), geometry=box(1, 1, 2, 2).wkb)
    withheld = dict(
        single,
        district_key=ranged["district_key"],
        use_category=_RESIDENTIAL,
        price_basis="unknown",
        geometry=box(4, 4, 5, 5).wkb,
    )
    body = _guide_answer(
        service, [single, dict(single, use_category=_RESIDENTIAL), ranged, withheld]
    )
    entries = body["payload"]["layers"][0]["not_ranked"]
    assert len(entries) == 2
    assert Polygon(entries[1]["ring"]).wkb == withheld["geometry"]
    assert entries[1]["use_states"] == [
        {"use_category": _RESIDENTIAL, "reason_key": "price_withheld"}
    ]
