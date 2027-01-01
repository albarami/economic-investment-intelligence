"""The Arabic names of health centres and planned stations over HTTP (S3-T10).

Every row is invented. A feature of the two layers carries ``name_ar`` only
when its own row publishes an Arabic name that may be shown; no other layer
carries the field.
"""

import re
import unicodedata

import pytest
from hypothesis import HealthCheck, example, given, settings
from hypothesis import strategies as st
from product.tests.test_tools_http import service as service

from eii_product.api.public_layers import segments

# layer key -> (release table, an invented Arabic name of that kind of place)
ARABIC_NAMED = {
    "health_centres": ("pub_health_centre", "مركز مخترع"),
    "rail_plan": ("pub_rail_plan", "محطة مخترعة"),
}
# The other layers of the same builder whose rows also hold ``name_ar``.
NOT_NAMED = {
    "commercial_points": ("pub_poi_comm",),
    "public_places": ("pub_place", "pub_place_fsq"),
    "landmarks": ("gazetteer",),
}
# The white space a page trims from a name before it calls the name blank.
PAGE_BLANK = (
    "\t\n\x0b\x0c\r \u00a0\u1680"
    + "".join(chr(code) for code in range(0x2000, 0x200B))
    + "\u2028\u2029\u202f\u205f\u3000\ufeff"
)
ABSENT = {
    "null": None,
    "empty": "",
    "spaces": "   ",
    "no-break space and tab": "\u00a0\t",
    "byte order mark": "\ufeff",
    "every blank of a page": PAGE_BLANK,
    "not a text": 7,
}
# An Arabic name that holds a digit is published text (document 03, DAT-155).
ADMITTED = {
    "digit after": "{name} 7",
    "digit before": "7 {name}",
    "digit inside": "{name} 7 {name}",
    "seven digits": "{name} " + "7" * 7,
    "nine digits": "{name} " + "7" * 9,
    "twelve digits": "{name} " + "7" * 12,
    "longest chip": "م" * 199 + "7",
}
REFUSED = {
    "arabic-indic digit": "{name} \u0667",
    "persian digit": "{name} \u06f7",
    "western beside arabic-indic": "{name} 7\u0667",
    "direction mark": "{name}\u200f 7",
    "line break": "{name}\n7",
    "space after": "{name} 7 ",
    "space before": " {name} 7",
    "eight digits": "{name} " + "7" * 8,
    "eleven digits": "{name} " + "7" * 11,
    "longer than a chip": "م" * 200 + "7",
}


def _plant(store, table, names):
    """Invented rows of one table: (key letter, English name, Arabic name)."""
    first = store.tables[table][0]
    store.tables[table] = [
        {
            **first,
            "feature_key": "fea-" + letter * 16,
            "name_en": english,
            "name_ar": arabic,
        }
        for letter, english, arabic in names
    ]


def _payload(client, key):
    response = client.get("/api/layers/" + key)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "ok", body
    return body["payload"]


def _by_letter(client, key):
    payload = _payload(client, key)
    # An Arabic name withholds no row and raises no event of its own.
    assert "withheld" not in payload
    features = {}
    for feature in payload["layers"][0]["features"]:
        letter = feature["feature_id"].removeprefix(key + ":fea-")[0]
        features.setdefault(letter, []).append(feature)
    return features


def _same_but_for_the_name(named, unnamed):
    """The named row differs from the unnamed one by this one field at most."""
    for with_name, without in zip(named, unnamed, strict=True):
        assert set(with_name) - set(without) <= {"name_ar"}
        assert set(without) - set(with_name) == set()


@pytest.mark.parametrize("key", sorted(ARABIC_NAMED))
def test_the_arabic_name_is_the_one_of_the_same_row(service, key):
    client, _ledger, store, _calls = service
    table, arabic = ARABIC_NAMED[key]
    other = arabic + " أخرى"
    _plant(
        store,
        table,
        [("a", "INVENTED-Aster", arabic), ("b", "INVENTED-Birch", other)],
    )
    features = _by_letter(client, key)
    assert sorted(features) == ["a", "b"]
    for letter, english, published in (
        ("a", "INVENTED-Aster", arabic),
        ("b", "INVENTED-Birch", other),
    ):
        for feature in features[letter]:
            assert feature["name_segments"] == [{"kind": "plain", "text": english}]
            assert feature.get("name_ar") == [{"kind": "plain", "text": published}]


@pytest.mark.parametrize("key", sorted(ARABIC_NAMED))
@pytest.mark.parametrize("absent", sorted(ABSENT))
def test_a_row_without_an_arabic_name_carries_no_field(service, key, absent):
    client, _ledger, store, _calls = service
    table, arabic = ARABIC_NAMED[key]
    _plant(
        store,
        table,
        [("a", "INVENTED-Aster", arabic), ("b", "INVENTED-Birch", ABSENT[absent])],
    )
    features = _by_letter(client, key)
    assert sorted(features) == ["a", "b"]
    for feature in features["b"]:
        assert "name_ar" not in feature
        assert feature["name_segments"] == [{"kind": "plain", "text": "INVENTED-Birch"}]
    _same_but_for_the_name(features["a"], features["b"])


@pytest.mark.parametrize("key", sorted(ARABIC_NAMED))
@pytest.mark.parametrize("form", sorted(ADMITTED))
def test_an_arabic_name_with_a_digit_is_a_reference_of_the_same_record(
    service, key, form
):
    client, _ledger, store, _calls = service
    table, arabic = ARABIC_NAMED[key]
    published = ADMITTED[form].format(name=arabic)
    _plant(store, table, [("c", "INVENTED Cedar 7", published)])
    features = _by_letter(client, key)
    assert sorted(features) == ["c"]
    record = "fea-" + "c" * 16
    for feature in features["c"]:
        assert feature["feature_id"].startswith(key + ":" + record)
        assert feature["name_segments"] == [
            {
                "kind": "reference",
                "referenceKind": "published_text",
                "value": "INVENTED Cedar 7",
                "recordId": record,
            }
        ]
        assert feature.get("name_ar") == [
            {
                "kind": "reference",
                "referenceKind": "published_text",
                "value": published,
                "recordId": record,
            }
        ]


@pytest.mark.parametrize("key", sorted(ARABIC_NAMED))
@pytest.mark.parametrize("form", sorted(REFUSED))
def test_an_arabic_name_that_published_text_refuses_is_not_carried(service, key, form):
    client, _ledger, store, _calls = service
    table, arabic = ARABIC_NAMED[key]
    published = REFUSED[form].format(name=arabic)
    _plant(
        store,
        table,
        [("a", "INVENTED-Aster", arabic), ("b", "INVENTED-Birch", published)],
    )
    features = _by_letter(client, key)
    assert sorted(features) == ["a", "b"]
    for feature in features["b"]:
        assert "name_ar" not in feature
        assert feature["name_segments"] == [{"kind": "plain", "text": "INVENTED-Birch"}]
    _same_but_for_the_name(features["a"], features["b"])


@pytest.mark.parametrize("key", sorted(NOT_NAMED))
def test_another_layer_whose_rows_hold_an_arabic_name_carries_no_field(service, key):
    client, _ledger, store, _calls = service
    for table in NOT_NAMED[key]:
        rows = [{**row, "name_ar": "مكان مخترع"} for row in store.tables[table]]
        assert rows, table
        store.tables[table] = rows
    features = _payload(client, key)["layers"][0]["features"]
    assert features
    assert [feature["feature_id"] for feature in features if "name_ar" in feature] == []


def _may_be_shown(published):
    """Document 03, DAT-155, restated: the limits of a text that holds a digit."""
    if not any(c.isdecimal() for c in published):
        return True
    return (
        1 <= len(published) <= 200
        and published == published.strip()
        and any(c in "0123456789" for c in published)
        and not any(c.isdigit() and c not in "0123456789" for c in published)
        and not any(
            unicodedata.category(c) in {"Cc", "Cf", "Zl", "Zp"} for c in published
        )
        and not re.search(r"(?<![0-9])(?:[0-9]{8}|[0-9]{11})(?![0-9])", published)
    )


_PIECES = st.sampled_from([*"مركزaB70\u0667\u06f7²-\u200f\x1c", *PAGE_BLANK])


@settings(
    max_examples=150,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)
@given(
    key=st.sampled_from(sorted(ARABIC_NAMED)),
    published=st.one_of(
        st.text(alphabet=_PIECES, max_size=12),
        st.text(max_size=30),
        st.integers(min_value=195, max_value=205).map(lambda size: "م" * size + "7"),
    ),
)
@example(key="rail_plan", published="\x1c")
@example(key="rail_plan", published="\x85\u00a0")
@example(key="health_centres", published="\ufeffم")
@example(key="health_centres", published="²")
def test_any_published_text_is_carried_whole_or_not_at_all(service, key, published):
    client, _ledger, store, _calls = service
    table, _arabic = ARABIC_NAMED[key]
    _plant(store, table, [("d", "INVENTED-Dahlia", published)])
    features = _by_letter(client, key)["d"]
    assert features
    visible = any(not c.isspace() and c != "\ufeff" for c in published)
    for feature in features:
        assert feature["name_segments"] == [
            {"kind": "plain", "text": "INVENTED-Dahlia"}
        ]
        # A raised two is a numeral that no reference can carry.
        lone = any(c.isdigit() and not c.isdecimal() for c in published)
        if visible and not lone and _may_be_shown(published):
            # Never corrected: the segments hold the text as the row holds it.
            assert feature.get("name_ar") == segments(published, "fea-" + "d" * 16)
            # A name that is carried is never one the page would call blank.
            assert any(c not in PAGE_BLANK for c in published)
        else:
            assert "name_ar" not in feature
