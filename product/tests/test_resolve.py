"""resolve: six named queries, order, cap, statuses and the closed payload."""

from __future__ import annotations

import dataclasses
from decimal import Decimal
from pathlib import Path
from time import perf_counter

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from product.tests.make_area_support import (
    INSIDE_RING,
    MUNICIPALITIES,
    ORIGIN,
    OUTSIDE,
    RELEASE_ID,
    _geometry_hex,
    _wkt,
    geometry_rows,
)
from product.tests.test_make_area_parity import JOINED_INVENTORY, every_registered_run

from eii_core.shapes import PreparedPolygon
from eii_product.store.embedded import EmbeddedStore
from eii_product.store.parity import run_parity
from eii_product.store.protocol import QueryResult, StoreHealth
from eii_product.store.registry import PACKAGED, packaged_sql_dir, require_query
from eii_product.tools.make_area import QUERY_NAMES as MAKE_AREA_QUERIES
from eii_product.tools.registry import (
    resolve_parity_cases,
    sector_facts_descriptor,
)
from eii_product.tools.resolve import (
    QUERY_NAMES,
    PayloadError,
    ResolveContext,
    ResolveResult,
    load_index,
    require_candidate,
    resolve,
)


class Rows:
    """Hand-made rows. The engine name is an argument so two stores can differ."""

    def __init__(self, rows: dict[str, tuple], engine: str = "embedded") -> None:
        self.engine = engine
        self.release_id = RELEASE_ID
        self.calls: list[str] = []
        self._rows = rows

    def fetch(self, query: object, params: object) -> QueryResult:
        spec = require_query(PACKAGED, query)
        self.calls.append(spec.name)
        rows = self._rows[spec.name]
        if spec.name == "make_area_gazetteer_point":
            key = params["place_key"]
            rows = tuple(row for row in rows if row[0] == key)
        return QueryResult(tuple(item.name for item in spec.returns), rows)

    def ping(self, timeout_s: float) -> StoreHealth:
        del timeout_s
        return StoreHealth(ok=True)

    def close(self) -> None:
        return None


def _land() -> tuple:
    return tuple(
        _border("resolve_municipality", row["code"], _TOWN, row)
        for row in MUNICIPALITIES
    )


def _empty() -> dict[str, tuple]:
    return {
        "resolve_gazetteer": (),
        "resolve_district": (
            (
                "SYN-d1",
                "SYN-district",
                "SYN-district",
                _geometry_hex(MUNICIPALITIES[4]),
                "src-d",
            ),
        ),
        "resolve_zone": (("SYN-z1", "SYN-zone", "SYN-zone"),),
        "resolve_municipality": _land(),
        "resolve_graph_node": (),
        "resolve_graph_edge": (),
    }


def _place(
    key: str,
    name_en: str,
    name_ar: str = "",
    aliases: str | None = None,
    lon: Decimal | None = ORIGIN[1],
    lat: Decimal | None = ORIGIN[0],
    cell: int | None = 1,
) -> tuple:
    return (key, "place", name_en, name_ar, aliases, lon, lat, cell, "src-invented")


def _request(text: str, lang: str = "en", kind: str = "place") -> dict[str, object]:
    return {"text": text, "lang": lang, "kind": kind}


def _run(rows: dict[str, tuple], request: dict[str, object]):
    store = Rows(rows)
    result = resolve(store, request, ResolveContext(PACKAGED))
    return store, result


def _keys(result) -> list[str]:
    assert result.payload is not None
    return [item["key"] for item in result.payload["candidates"]]


# Decision 0256: public names and keys, with entirely invented points.
SHOWCASE_NAMES = (
    ("landmark:0", "Lusail", "لوسيل"),
    ("landmark:1", "West Bay", "الخليج الغربي"),
    ("landmark:2", "Msheireb", "مشيرب"),
    ("landmark:3", "The Pearl", "اللؤلؤة"),
    ("building:0", "Manarat Lusail", "منارات لوسيل"),
    ("building:1", "Burj Al Fardan", "برج الفردان"),
    ("building:2", "Marina Twin Towers", "برجا المارينا"),
    ("building:3", "Place Vendôme", "بلاس فاندوم"),
    ("building:4", "Q Tower", "برج كيو"),
    ("building:5", "QiG Tower", "برج كيو آي جي"),
    ("building:6", "Sendian Tower", "برج سنديان"),
    ("building:7", "Doha Festival City", "دوحة فستيفال سيتي"),
)


def _named_row(key, en, ar="", source="bnd_hdx", **kwargs):
    return (*_place(key, en, ar, **kwargs)[:-1], source)


def _showcase_rows():
    rows = _empty()
    rows["resolve_gazetteer"] = (
        *(_named_row(*item) for item in SHOWCASE_NAMES),
        _named_row("district:QAT001069812", "INVENTED-District", "حي مخترع"),
        _named_row("district:QAT006066765", "The Pearl", "اللؤلؤة"),
        _named_row("lm-ae52-1acf-811e-f311", "The Pearl", "اللؤلؤة", "gis_landmarks"),
        _named_row(
            "lm-30bf-bfd0-0dc8-6b31", "INVENTED-Other", "مشيرب", "gis_landmarks"
        ),
        _named_row("lm-8ca0-c7ea-cb8a-759e", "Musheireb", "مشيرب", "gis_landmarks"),
        _named_row("lm-8864-45ff-6d95-e4b1", "Manarat Lusail", source="gis_landmarks"),
        _named_row("lm-17df-0324-d4a3-8b69", "QIG Tower", source="gis_landmarks"),
        _named_row("lm-0055-6136-49a6-9564", "Sendian Tower", source="gis_landmarks"),
        _named_row(
            "lm-649e-7624-c51e-2c87", "Doha Festival City", source="gis_landmarks"
        ),
    )
    return rows


@pytest.mark.parametrize("key,en,ar", SHOWCASE_NAMES)
@pytest.mark.parametrize("lang", ["en", "ar"])
def test_namesake_showcase_once(key, en, ar, lang):
    rows = _showcase_rows()
    store, result = _run(rows, _request(en if lang == "en" else ar, lang))
    expected = "district:QAT001069812" if key == "landmark:0" else key
    assert _keys(result) == [expected]
    assert store.calls == list(QUERY_NAMES)
    assert_plain_candidates(result.payload["candidates"], expected)


@pytest.mark.parametrize(
    "text,lang,expected",
    [
        ("حي مخترع", "ar", "district:INVENTED-last"),
        ("INVENTED Mosque", "en", "lm-INVENTED-mosque"),
    ],
)
def test_namesake_district_arabic_and_unique_mosque_english(text, lang, expected):
    rows = _empty()
    rows["resolve_gazetteer"] = (
        _named_row(
            "lm-INVENTED-mosque", "INVENTED Mosque", "حي مخترع", "gis_landmarks"
        ),
        _named_row(
            "district:INVENTED-last",
            "INVENTED District",
            "حي مخترع",
            lon=Decimal(".01"),
        ),
    )
    assert _keys(_run(rows, _request(text, lang))[1]) == [expected]


@pytest.mark.parametrize("count", [1, 2])
def test_namesake_landmarks_without_preferred_name_stay(count):
    rows = _empty()
    rows["resolve_gazetteer"] = tuple(
        _named_row(
            f"lm-INVENTED-{i}",
            "INVENTED Name",
            source="gis_landmarks",
            lon=Decimal(i) / 100,
        )
        for i in range(count)
    )
    assert _keys(_run(rows, _request("INVENTED Name"))[1]) == [
        row[0] for row in rows["resolve_gazetteer"]
    ]


def test_namesake_different_points_keep_reviewed_and_district():
    rows = _empty()
    rows["resolve_gazetteer"] = (
        _named_row("landmark:INVENTED-reviewed", "INVENTED Name"),
        _named_row("district:INVENTED-last", "INVENTED Name", lon=Decimal(".01")),
        _named_row("lm-INVENTED-a", "INVENTED Name", source="gis_landmarks"),
    )
    assert _keys(_run(rows, _request("INVENTED Name"))[1]) == [
        "district:INVENTED-last",
        "landmark:INVENTED-reviewed",
    ]


@pytest.mark.parametrize(
    "key", ["landmark:INVENTED-reviewed", "district:INVENTED-last"]
)
@pytest.mark.parametrize("point", ["outside", "missing"])
def test_namesake_unavailable_preferred_keeps_landmark(key, point):
    rows = _empty()
    rows["resolve_gazetteer"] = (
        _named_row(
            key,
            "INVENTED Name",
            lon=OUTSIDE[1] if point == "outside" else None,
            lat=OUTSIDE[0],
        ),
        _named_row("lm-INVENTED-a", "INVENTED Name", source="gis_landmarks"),
    )
    assert _keys(_run(rows, _request("INVENTED Name"))[1]) == ["lm-INVENTED-a"]


@pytest.mark.parametrize(
    "key", ["building:INVENTED-reviewed", "district:INVENTED-last"]
)
def test_namesake_alias_removes_nothing(key):
    rows = _empty()
    rows["resolve_gazetteer"] = (
        _named_row(key, "INVENTED Other", aliases="INVENTED Name"),
        _named_row("lm-INVENTED-a", "INVENTED Name", source="gis_landmarks"),
    )
    assert _keys(_run(rows, _request("INVENTED Name"))[1]) == sorted(
        [key, "lm-INVENTED-a"]
    )


def test_namesake_preference_before_cap():
    rows = _empty()
    rows["resolve_gazetteer"] = (
        *(
            _named_row(f"lm-INVENTED-{i}", "INVENTED Name", source="gis_landmarks")
            for i in range(6)
        ),
        _named_row("district:zz-INVENTED", "invented name"),
    )
    assert _keys(_run(rows, _request("INVENTED Name"))[1]) == ["district:zz-INVENTED"]


@pytest.mark.parametrize(
    "preferred,landmark",
    [("invented name", "INVENTED Name"), ("INVENTED Name", "invented name")],
)
def test_namesake_normalised_and_exact(preferred, landmark):
    rows = _empty()
    rows["resolve_gazetteer"] = (
        _named_row("building:INVENTED-reviewed", preferred),
        _named_row("lm-INVENTED-a", landmark, source="gis_landmarks"),
    )
    result = _run(rows, _request("INVENTED Name"))[1]
    assert _keys(result) == ["building:INVENTED-reviewed"]
    assert result.payload["candidates"][0]["match"] == (
        "exact" if preferred == "INVENTED Name" else "normalised"
    )


@pytest.mark.parametrize(
    "key", ["landmark:INVENTED-gis", "building:INVENTED-gis", "district:INVENTED-gis"]
)
def test_namesake_gis_source_cannot_prefer_itself(key):
    rows = _empty()
    rows["resolve_gazetteer"] = (
        _named_row(key, "INVENTED Name", source="gis_landmarks"),
    )
    assert _keys(_run(rows, _request("INVENTED Name"))[1]) == [key]


def _place_candidate(key: str = "SYN-p") -> dict[str, object]:
    return {
        "kind": "place",
        "place_kind": "place",
        "within": None,
        "key": key,
        "label_en": "SYN-label",
        "label_ar": "SYN-label",
        "source": "gazetteer",
        "match": "exact",
        "source_id": "src-invented",
    }


def _activity_candidate() -> dict[str, object]:
    return {
        "kind": "activity",
        "key": "activity:SYN-it",
        "label_en": "Italian restaurant",
        "label_ar": "Italian restaurant",
        "source": "activity_spine",
        "match": "exact",
        "commerce_code": "SYN-4",
        "isic_class": "SYN-isic",
        "place_category": "SYN-cat-a",
        "not_mappable": False,
        "source_id": "src-invented",
    }


def _spine(mapped: bool = True) -> tuple[tuple, tuple]:
    nodes = [
        (
            "activity:SYN-it",
            "activity",
            "SYN-it",
            "Italian restaurant",
            "Italian restaurant",
            "src-invented",
        ),
        (
            "activity_class:SYN-isic",
            "activity_class",
            "SYN-isic",
            "SYN-class-label-only",
            "SYN-class-label-only",
            "src-invented",
        ),
        (
            "place_category:SYN-cat-b",
            "place_category",
            "SYN-cat-b",
            "",
            "",
            "src-invented",
        ),
        (
            "place_category:SYN-cat-a",
            "place_category",
            "SYN-cat-a",
            "",
            "",
            "src-invented",
        ),
        (
            "activity_class:UNMAPPABLE",
            "activity_class",
            "UNMAPPABLE",
            "UNMAPPABLE",
            "",
            "src-invented",
        ),
    ]
    edges = [
        (
            "classified_as:SYN-it",
            "classified_as",
            "activity:SYN-it",
            "activity_class:SYN-isic",
        ),
        (
            "listed_as:SYN-b",
            "listed_as",
            "activity_class:SYN-isic",
            "place_category:SYN-cat-b",
        ),
        (
            "listed_as:SYN-a",
            "listed_as",
            "activity_class:SYN-isic",
            "place_category:SYN-cat-a",
        ),
    ]
    if not mapped:
        edges[0] = (
            "classified_as:SYN-it",
            "classified_as",
            "activity:SYN-it",
            "activity_class:UNMAPPABLE",
        )
    statuses = (
        "unreviewed",
        "not_mappable_legacy",
        "not_mappable_invalid_prefix",
        "not_mappable_rejected",
    )
    for status in statuses:
        nodes.append(
            (
                f"activity:SYN-{status}",
                "activity",
                f"SYN-{status}",
                status,
                status,
                "src-invented",
            )
        )
        edges.append(
            (
                f"classified_as:SYN-{status}",
                "classified_as",
                f"activity:SYN-{status}",
                "activity_class:UNMAPPABLE",
            )
        )
    return tuple(nodes), tuple(edges)


def test_six_queries_are_read_once_and_name_no_public_place() -> None:
    rows = _empty()
    rows["resolve_gazetteer"] = (_place("SYN-p", "SYN-label"),)
    store, result = _run(rows, _request("SYN-label"))
    assert store.calls == list(QUERY_NAMES)
    assert result.status == "OK"
    again = Rows(rows)
    context = ResolveContext(PACKAGED)
    resolve(again, _request("SYN-label"), context)
    resolve(again, _request("SYN-label"), context)
    assert again.calls == list(QUERY_NAMES)
    tables: set[str] = set()
    for name in QUERY_NAMES:
        spec = PACKAGED.get(name)
        assert spec is not None
        for table in spec.tables:
            tables.add(table.name)
            assert "pub_place" not in table.name
    assert tables == {
        "gazetteer",
        "district",
        "zone",
        "municipality",
        "graph_node",
        "graph_edge",
    }
    for path in packaged_sql_dir().glob("resolve_*"):
        assert "pub_place" not in path.read_text(encoding="utf-8")
    packaged = {query.name for query in PACKAGED.queries}
    assert sector_facts_descriptor().queries
    from eii_product.tools.registry import (
        public_card_descriptors,
        public_layer_descriptors,
        public_transport_queries,
    )

    public_reads = {
        query
        for descriptor in (*public_layer_descriptors(), *public_card_descriptors(None))
        for query in descriptor.queries
    }
    assert packaged == set(MAKE_AREA_QUERIES) | set(QUERY_NAMES) | set(
        sector_facts_descriptor().queries
    ) | {
        query.name
        for query in PACKAGED.queries
        if query.name.startswith("scan_places_")
    } | public_reads | set(public_transport_queries()) | {
        # S3-P10 (L-1509): the served register file's release-listed hash.
        "release_fc_register_sha256",
        # S3-T09 box 2 step 1 lists this read and does not mount it.
        "layer_fc_company_fields",
        # Decision 0238: the named reads of the part here of point_context.
        "layer_district_geometry",
        "point_here_municipalities",
        "point_here_land_prices",
        "point_here_sales",
        "point_here_census_district",
        "point_here_census_zone",
        "point_here_licences",
        "point_here_permits",
        "point_here_population",
        "point_here_places",
        "point_here_places_fsq",
        "point_here_parcels",
        "point_here_zoning",
    }


def test_order_cap_and_a_second_call_keep_the_same_rank() -> None:
    rows = _empty()
    nodes, edges = _spine()
    rows["resolve_graph_node"] = nodes
    rows["resolve_graph_edge"] = edges
    rows["resolve_gazetteer"] = (
        _place("SYN-z", "Lusail"),
        _place("SYN-a", "lusail", lon=Decimal(".01")),
    )
    _store, result = _run(rows, _request("Lusail", kind="both"))
    assert _keys(result)[:2] == ["SYN-z", "SYN-a"]
    assert result.payload["candidates"][0]["match"] == "exact"
    assert result.payload["candidates"][1]["match"] == "normalised"
    crowded = _empty()
    crowded["resolve_gazetteer"] = tuple(
        _place(f"SYN-{name}", "SYN-crowd", lon=Decimal(i) / 100)
        for i, name in enumerate(("f", "e", "d", "c", "b", "a"))
    )
    forward, first = _run(crowded, _request("SYN-crowd"))
    backward = _empty()
    backward["resolve_gazetteer"] = tuple(reversed(crowded["resolve_gazetteer"]))
    _store, second = _run(backward, _request("SYN-crowd"))
    assert _keys(first) == ["SYN-a", "SYN-b", "SYN-c", "SYN-d", "SYN-e"]
    assert _keys(second) == _keys(first)
    assert len(first.payload["candidates"]) == 5
    del forward


DIGIT_LABELS = [("en", "7"), ("ar", "\u0667"), ("ar", "\u06f7"), ("en", "\u00b2")]


def assert_plain_candidates(candidates, expected_key):
    for candidate in candidates:
        for field in ("label_en", "label_ar"):
            assert not any(ch.isdigit() for ch in candidate[field])
    assert [item["key"] for item in candidates] == [expected_key]


@pytest.mark.parametrize("kind", ["place", "activity"])
@pytest.mark.parametrize("lang,digit", DIGIT_LABELS)
@pytest.mark.parametrize("search_lang", ["en", "ar"])
def test_resolve_filters_digit_labels_before_cap(kind, lang, digit, search_lang):
    clean = {"en": "SYN-Craft", "ar": "حرفة مخترعة"}
    bad = {**clean, lang: clean[lang] + digit}
    # The five earlier keys would fill the cap on a match in the other language.
    labels = [bad] * 5 + [clean]
    rows = _empty()
    if kind == "place":
        rows["resolve_gazetteer"] = tuple(
            _place(f"SYN-{i}", pair["en"], pair["ar"]) for i, pair in enumerate(labels)
        )
        expected_key = "SYN-5"
    else:
        rows["resolve_graph_node"] = tuple(
            (
                f"activity:SYN-{i}",
                "activity",
                f"SYN-{i}",
                pair["en"],
                pair["ar"],
                "src-invented",
            )
            for i, pair in enumerate(labels)
        )
        expected_key = "activity:SYN-5"

    _, result = _run(rows, _request(bad[search_lang], search_lang, kind))
    if search_lang == lang:
        assert result.status == "NO_DATA"
        assert result.payload is None
    else:
        assert result.status == "OK"
        assert_plain_candidates(result.payload["candidates"], expected_key)


@pytest.mark.parametrize(
    "candidate",
    [
        _place_candidate("SYN-1"),
        {**_activity_candidate(), "isic_class": "SYN-2", "place_category": "SYN-3"},
    ],
)
@pytest.mark.parametrize("field", ["label_en", "label_ar"])
@pytest.mark.parametrize("digit", [digit for _, digit in DIGIT_LABELS])
def test_candidate_refuses_digit_in_either_label(candidate, field, digit):
    require_candidate(candidate)
    with pytest.raises(PayloadError, match=r"^INVALID_ARGUMENT$"):
        require_candidate({**candidate, field: f"{candidate[field]} {digit} x"})


def test_place_ranks_before_activity_at_the_same_match() -> None:
    rows = _empty()
    nodes, edges = _spine()
    rows["resolve_graph_node"] = (
        *nodes,
        (
            "activity:SYN-a",
            "activity",
            "SYN-a",
            "SYN-shared",
            "SYN-shared",
            "src-invented",
        ),
    )
    rows["resolve_graph_edge"] = (
        *edges,
        (
            "classified_as:SYN-a",
            "classified_as",
            "activity:SYN-a",
            "activity_class:SYN-isic",
        ),
    )
    rows["resolve_gazetteer"] = (_place("SYN-z", "SYN-shared"),)
    _store, result = _run(rows, _request("SYN-shared", kind="both"))
    assert result.payload["candidates"][0]["kind"] == "place"


def test_lang_does_not_filter_and_aliases_match() -> None:
    rows = _empty()
    rows["resolve_gazetteer"] = (
        _place("SYN-en", "SYN-en-only", "SYN-ar-only", "SYN-alias-one; SYN-alias-two"),
    )
    _store, english = _run(rows, _request("SYN-ar-only", lang="en"))
    _store, arabic = _run(rows, _request("SYN-en-only", lang="ar"))
    _store, alias = _run(rows, _request("SYN-alias-two", lang="ar"))
    assert _keys(english) == _keys(arabic) == _keys(alias) == ["SYN-en"]


def test_an_activity_matches_its_labels_and_not_its_class() -> None:
    rows = _empty()
    nodes, edges = _spine()
    rows["resolve_graph_node"] = nodes
    rows["resolve_graph_edge"] = edges
    _store, found = _run(rows, _request("Italian restaurant", kind="activity"))
    assert found.status == "OK"
    candidate = found.payload["candidates"][0]
    assert candidate["source"] == "activity_spine"
    assert candidate["commerce_code"] == "SYN-it"
    assert candidate["isic_class"] == "SYN-isic"
    assert candidate["place_category"] == "SYN-cat-a"
    assert candidate["not_mappable"] is False
    _store, missed = _run(rows, _request("SYN-class-label-only", kind="activity"))
    assert missed.status == "NO_DATA"


def test_each_unmapped_status_stays_visible() -> None:
    rows = _empty()
    nodes, edges = _spine()
    rows["resolve_graph_node"] = nodes
    rows["resolve_graph_edge"] = edges
    for status in (
        "unreviewed",
        "not_mappable_legacy",
        "not_mappable_invalid_prefix",
        "not_mappable_rejected",
    ):
        _store, result = _run(rows, _request(status, kind="activity"))
        assert result.status == "OK"
        candidate = result.payload["candidates"][0]
        assert candidate["not_mappable"] is True
        assert candidate["commerce_code"] == f"SYN-{status}"
        assert candidate["isic_class"] == ""
        assert candidate["place_category"] == ""


def test_outside_null_cell_and_missing_coordinates() -> None:
    inside = _empty()
    inside["resolve_gazetteer"] = (
        _place("SYN-in", "SYN-in", cell=None),
        _place("SYN-out", "SYN-out", lon=OUTSIDE[1], lat=OUTSIDE[0]),
    )
    _store, kept = _run(inside, _request("SYN-in"))
    assert kept.status == "OK"
    assert _keys(kept) == ["SYN-in"]
    outside = _empty()
    outside["resolve_gazetteer"] = (
        _place("SYN-out", "SYN-out", lon=OUTSIDE[1], lat=OUTSIDE[0]),
    )
    _store, scope = _run(outside, _request("SYN-out"))
    assert scope.status == "OUT_OF_SCOPE"
    assert scope.payload is None
    missing = _empty()
    missing["resolve_gazetteer"] = (
        _place("SYN-missing", "SYN-missing", lon=None, lat=None),
    )
    _store, nowhere = _run(missing, _request("SYN-missing"))
    assert nowhere.status == "NO_DATA"
    _store, absent = _run(_empty(), _request("SYN-absent"))
    assert absent.status == "NO_DATA"


def test_a_bad_request_reads_nothing_and_the_payload_is_closed() -> None:
    store = Rows(_empty())
    result = resolve(store, {"text": "SYN-label"}, ResolveContext(PACKAGED))
    assert result.status == "INVALID_ARGUMENT"
    assert result.payload is None
    assert store.calls == []
    assert (
        dataclasses.fields(ResolveResult)
        and "facts" not in ResolveResult.__dataclass_fields__
    )
    require_candidate(_activity_candidate())
    with pytest.raises(PayloadError):
        require_candidate({**_place_candidate(), "score": "1"})
    with pytest.raises(PayloadError):
        require_candidate({**_place_candidate(), "label_en": 1})
    with pytest.raises(PayloadError):
        require_candidate({**_place_candidate(), "label_en": Decimal("1.5")})
    with pytest.raises(PayloadError):
        require_candidate({**_place_candidate(), "source": "pub_place"})
    with pytest.raises(PayloadError):
        require_candidate({**_place_candidate(), "kind": "company"})
    with pytest.raises(PayloadError):
        require_candidate({**_place_candidate(), "key": "register:SYN-co"})
    with pytest.raises(PayloadError):
        require_candidate({**_place_candidate(), "key": "1" * 8})
    with pytest.raises(PayloadError):
        require_candidate({**_place_candidate(), "key": "2" * 11})
    rows = _empty()
    rows["resolve_gazetteer"] = (_place("register:SYN-co", "SYN-reg"),)
    _store, refused = _run(rows, _request("SYN-reg"))
    assert refused.status == "INVALID_ARGUMENT"
    assert refused.payload is None


def test_parity_strings_agree_on_two_memory_engines() -> None:
    rows = _empty()
    rows.update(geometry_rows())
    nodes, edges = _spine()
    rows["resolve_gazetteer"] = (_place("SYN-lusail", "Lusail", "Lusail"),)
    rows["resolve_graph_node"] = nodes
    rows["resolve_graph_edge"] = edges
    left = Rows(rows, "embedded")
    right = Rows(rows, "postgres")
    payloads: list[bytes] = []
    result = run_parity(
        (left, right),
        *every_registered_run([], payloads),
        JOINED_INVENTORY,
        unit_precision={},
        round_fact=_refuse_round,
    )
    assert result.coverage.passed is True
    assert len(payloads) == 8
    assert payloads[0::2] == payloads[1::2]
    names = {query.name for query in JOINED_INVENTORY.queries}
    assert set(result.traces["embedded"]) == names == set(result.traces["postgres"])
    texts = [item.decode("utf-8") for item in payloads]
    assert all('"Lusail"' in text or '"Italian restaurant"' in text for text in texts)
    cases = resolve_parity_cases()
    assert [case.inputs[0][1] for case in cases] == [
        "Lusail",
        "Lusail",
        "Italian restaurant",
        "Italian restaurant",
    ]
    assert [case.inputs[1][1] for case in cases] == ["en", "ar", "en", "ar"]


def test_named_sql_runs_on_the_embedded_store(tmp_path: Path) -> None:
    path = tmp_path / "resolve.duckdb"
    _write(path)
    store = EmbeddedStore(path, RELEASE_ID, PACKAGED)
    try:
        index = load_index(store, PACKAGED)
        result = resolve(
            store, _request("Lusail", kind="both"), ResolveContext(PACKAGED)
        )
        activity = resolve(
            store,
            _request("Italian restaurant", kind="activity"),
            ResolveContext(PACKAGED),
        )
    finally:
        store.close()
    assert index.districts[0].key == "SYN-d1"
    assert index.zones[0][0] == "SYN-z1"
    assert result.status == "OK"
    assert _keys(result) == ["SYN-lusail"]
    assert activity.status == "OK"
    assert activity.payload["candidates"][0]["commerce_code"] == "SYN-it"


def _refuse_round(value: object, places: int) -> object:
    del value, places
    raise AssertionError("round_fact called")


def _write(path: Path) -> None:
    import duckdb

    connection = duckdb.connect(str(path))
    connection.execute(
        "CREATE TABLE gazetteer ("
        "place_key VARCHAR, kind VARCHAR, name_en VARCHAR, name_ar VARCHAR, "
        "aliases VARCHAR, lon DECIMAL(9,6), lat DECIMAL(9,6), cell BIGINT, "
        "source_id VARCHAR)"
    )
    connection.execute(
        "CREATE TABLE district (district_key VARCHAR, name_en VARCHAR, name_ar VARCHAR, "
        "geometry GEOMETRY, source_id VARCHAR)"
    )
    connection.execute(
        "CREATE TABLE zone (zone_code VARCHAR, name_en VARCHAR, name_ar VARCHAR)"
    )
    connection.execute(
        "CREATE TABLE municipality (municipality_code VARCHAR, name_en VARCHAR, "
        "name_ar VARCHAR, geometry GEOMETRY, source_id VARCHAR)"
    )
    connection.execute(
        "CREATE TABLE graph_node ("
        "node_id VARCHAR, node_type VARCHAR, code VARCHAR, label_en VARCHAR, "
        "label_ar VARCHAR, source_id VARCHAR)"
    )
    connection.execute(
        "CREATE TABLE graph_edge ("
        "edge_id VARCHAR, edge_type VARCHAR, from_node_id VARCHAR, to_node_id VARCHAR)"
    )
    connection.execute(
        "INSERT INTO gazetteer VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            "SYN-lusail",
            "place",
            "Lusail",
            "Lusail",
            None,
            "0",
            "0",
            None,
            "src-invented",
        ],
    )
    connection.execute(
        "INSERT INTO district VALUES ('SYN-d1', 'SYN-district', 'SYN-district', "
        "?::GEOMETRY, 'src-d')",
        [_wkt(MUNICIPALITIES[4])],
    )
    connection.execute("INSERT INTO zone VALUES ('SYN-z1', 'SYN-zone', 'SYN-zone')")
    for row in MUNICIPALITIES:
        connection.execute(
            "INSERT INTO municipality VALUES (?, 'SYN-Town', '', ?::GEOMETRY, 'src-town')",
            [row["code"], _wkt(row)],
        )
    nodes, edges = _spine()
    connection.executemany(
        "INSERT INTO graph_node VALUES (?, ?, ?, ?, ?, ?)", list(nodes)
    )
    connection.executemany("INSERT INTO graph_edge VALUES (?, ?, ?, ?)", list(edges))
    connection.close()


# S3-T03 box 3: every returned numeral is a fact value. The resolver returns
# no fact, so no numeral may appear in a returned value except inside an
# identifier: a key, a register or classification code (commerce_code,
# isic_class, place_category) or the release identity. Labels are not identifiers.

_NUMERAL_CATEGORIES = frozenset({"Nd", "Nl", "No"})
_IDENTIFIER_LEAVES = {
    "place": frozenset({"key", "source_id"}),
    "activity": frozenset(
        {"key", "commerce_code", "isic_class", "place_category", "source_id"}
    ),
}


def _has_numeral(value: str) -> bool:
    import unicodedata

    return any(unicodedata.category(char) in _NUMERAL_CATEGORIES for char in value)


def _walk(value: object, path: tuple[str, ...], kind: str | None, seen: list) -> None:
    if isinstance(value, dict):
        own = value.get("kind") if isinstance(value.get("kind"), str) else kind
        for name, item in value.items():
            _walk(item, (*path, str(name)), own, seen)
        return
    if isinstance(value, list | tuple):
        for index, item in enumerate(value):
            _walk(item, (*path, str(index)), kind, seen)
        return
    seen.append((path, kind, value))


def _returned_values(result: ResolveResult) -> list:
    seen: list = []
    _walk(dataclasses.asdict(result), (), None, seen)
    return seen


def _assert_no_free_numeral(result: ResolveResult) -> int:
    walked = _returned_values(result)
    for path, kind, value in walked:
        leaf = path[-1]
        if value is None:
            continue
        if type(value) is bool:
            assert leaf == "not_mappable", path
            continue
        assert type(value) is str, (path, type(value))
        if not _has_numeral(value):
            continue
        if path == ("release_id",):
            continue
        assert kind is not None and leaf in _IDENTIFIER_LEAVES[kind], path
    return len(walked)


def _numbered_rows() -> dict[str, tuple]:
    rows = _empty()
    nodes, edges = _spine()
    rows["resolve_graph_node"] = (
        *nodes,
        (
            "activity:SYN-47",
            "activity",
            "SYN-4711",
            "SYN-shared",
            "SYN-shared",
            "src-invented",
        ),
    )
    rows["resolve_graph_edge"] = (
        *edges,
        (
            "classified_as:SYN-47",
            "classified_as",
            "activity:SYN-47",
            "activity_class:SYN-isic",
        ),
    )
    rows["resolve_gazetteer"] = (
        _place("SYN-p9", "SYN-shared", "SYN-shared"),
        _place("SYN-p10", "SYN-Street 9", "SYN-شارع ٩"),
    )
    return rows


def test_every_returned_value_is_walked_and_holds_no_free_numeral() -> None:
    rows = _numbered_rows()
    results = [
        _run(rows, _request("SYN-shared", kind="both"))[1],
        _run(rows, _request("SYN-Street 9"))[1],
        _run(rows, _request("SYN-شارع ٩", lang="ar"))[1],
        _run(rows, _request("Italian restaurant", kind="activity"))[1],
        _run(rows, _request("SYN-nothing", kind="both"))[1],
    ]
    assert [item.status for item in results] == [
        "OK",
        "NO_DATA",
        "NO_DATA",
        "OK",
        "NO_DATA",
    ]
    assert results[1].payload is None
    assert results[2].payload is None
    walked = sum(_assert_no_free_numeral(item) for item in results)
    leaves = {path[-1] for item in results for path, _k, _v in _returned_values(item)}
    assert {
        "tool",
        "status",
        "reason",
        "release_id",
        "kind",
        "key",
        "label_en",
        "label_ar",
        "source",
        "match",
        "commerce_code",
        "isic_class",
        "place_category",
        "not_mappable",
    } <= leaves
    assert walked > 40


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("commerce_code", 4711),
        ("isic_class", Decimal("47.11")),
        ("place_category", 2.5),
        ("label_en", 12),
        ("not_mappable", 0),
        ("key", 7),
    ],
)
def test_a_numeric_typed_field_is_refused(field: str, value: object) -> None:
    with pytest.raises(PayloadError):
        require_candidate({**_activity_candidate(), field: value})


@pytest.mark.parametrize(
    ("kind", "field", "value"),
    [
        ("activity", "label_en", "Italian restaurant 24"),
        ("activity", "label_ar", "مطعم ٢٤"),
        ("activity", "label_en", "Italian restaurant ½"),
        ("activity", "label_en", "Italian restaurant Ⅳ"),
        ("activity", "label_en", "Italian restaurant ۳"),
    ],
)
def test_a_non_fact_numeral_in_a_returned_value_is_refused(
    kind: str, field: str, value: str
) -> None:
    candidate = _activity_candidate() if kind == "activity" else _place_candidate()
    with pytest.raises(PayloadError):
        require_candidate({**candidate, field: value})


def test_identifier_digits_stay_allowed_only_in_their_named_fields() -> None:
    require_candidate({**_activity_candidate(), "commerce_code": "SYN-4711"})
    require_candidate({**_activity_candidate(), "isic_class": "SYN-5610"})
    require_candidate({**_activity_candidate(), "place_category": "SYN-cat-2"})
    require_candidate({**_activity_candidate(), "key": "activity:SYN-47"})
    with pytest.raises(PayloadError, match=r"^INVALID_ARGUMENT$"):
        require_candidate({**_place_candidate(), "label_en": "SYN-Street 9"})
    with pytest.raises(PayloadError, match=r"^INVALID_ARGUMENT$"):
        require_candidate({**_place_candidate(), "label_ar": "SYN-شارع ٩"})
    with pytest.raises(PayloadError, match=r"^INVALID_ARGUMENT$"):
        require_candidate({**_activity_candidate(), "label_en": "SYN-4711"})


def test_a_planted_numeral_label_refuses_the_whole_result() -> None:
    rows = _empty()
    nodes, edges = _spine()
    rows["resolve_graph_node"] = (
        *nodes,
        (
            "activity:SYN-n",
            "activity",
            "SYN-n",
            "SYN-shop 24",
            "SYN-shop 24",
            "src-invented",
        ),
    )
    rows["resolve_graph_edge"] = (
        *edges,
        (
            "classified_as:SYN-n",
            "classified_as",
            "activity:SYN-n",
            "activity_class:SYN-isic",
        ),
    )
    _store, result = _run(rows, _request("SYN-shop 24", kind="activity"))
    assert result.status == "NO_DATA"
    assert result.payload is None


# Decision 0262. Use the same invented outlines for both in-memory stores.
_WEST = dict(label_en="SYN-West", label_ar="غرب مبتكر", source_id="src-west")
_EAST = dict(label_en="SYN-East", label_ar="شرق مبتكر", source_id="src-east")
_TOWN = dict(label_en="SYN-Town", label_ar="بلدة مبتكرة", source_id="src-town")


def _border(query, key, label, shape):
    fields = {
        "district_key": key,
        "municipality_code": key,
        "name_en": label["label_en"],
        "name_ar": label["label_ar"],
        "source_id": label["source_id"],
        "geometry": _geometry_hex(shape),
    }
    return tuple(fields[column.name] for column in PACKAGED.get(query).returns)


def _branch(key, x, en="SYN-Arch", ar="", kind="landmark"):
    return (key, kind, en, ar, "SYN-Find", Decimal(x), 0, None, "src-arch")


def _tie_rows(*places, west=_WEST, town=_TOWN):
    rows = _empty()
    rows["resolve_gazetteer"] = places
    rows["resolve_district"] = (
        _border("resolve_district", "SYN-a", west, MUNICIPALITIES[3]),
        _border("resolve_district", "SYN-b", _EAST, MUNICIPALITIES[4]),
    )
    rows["resolve_municipality"] = tuple(
        _border("resolve_municipality", row["code"], town, row)
        for row in MUNICIPALITIES
    )
    return rows


def _tied(rows):
    results = []
    for engine in ("embedded", "postgres"):
        store = Rows(rows, engine)
        result = resolve(store, _request("SYN-Find"), ResolveContext(PACKAGED))
        assert store.calls == list(QUERY_NAMES)
        assert result.status == "OK"
        results.append(result)
    assert results[0] == results[1]
    return results[0].payload["candidates"]


def test_t1_shared_english_only_credits_each_district():
    candidates = _tied(
        _tie_rows(
            _branch("SYN-a", "-.05"),
            _branch("SYN-b", "0"),
            _branch("SYN-c", ".01", "SYN-Tree"),
        )
    )
    assert [item.get("within", "missing") for item in candidates] == [
        _WEST,
        _EAST,
        None,
    ]


@pytest.mark.parametrize(
    "left,right",
    [
        (("SYN-A", "أريج مبتكر"), ("SYN-B", "أريج مبتكر")),
        (("SYN-A", "أَرِيـج مبتكرة"), ("SYN-B", "اريج مبتكره")),
        (("SYN-ARCH", ""), ("syn-arch", "")),
    ],
)
def test_t2_shared_folded_names(left, right):
    candidates = _tied(
        _tie_rows(_branch("SYN-a", "-.05", *left), _branch("SYN-b", "0", *right))
    )
    assert [item.get("within") for item in candidates] == [_WEST, _EAST]


@pytest.mark.parametrize(
    "west",
    [
        {**_WEST, "label_en": "SYN-West 7"},
        {**_WEST, "label_ar": "غرب \u0667"},
        {**_WEST, "label_en": "SYN-West Ⅲ"},
        {**_WEST, "label_en": "syn-arch"},
        {**_WEST, "label_ar": "قـوس مبتكر"},
        {**_WEST, "label_en": " ", "label_ar": ""},
    ],
)
def test_t3_unusable_district_falls_back(west):
    rows = _tie_rows(
        _branch("SYN-a", "-.05", ar="قوس مبتكر"), _branch("SYN-b", "0"), west=west
    )
    assert [item.get("within") for item in _tied(rows)] == [_TOWN, _EAST]


@pytest.mark.parametrize(
    "town,expected",
    [
        (_TOWN, _TOWN),
        ({**_TOWN, "label_ar": "بلدة ٣"}, None),
        ({**_TOWN, "label_en": "SYN-Arch"}, None),
        ({**_TOWN, "label_en": "", "label_ar": " "}, None),
    ],
)
def test_t3_no_nearest_district(town, expected):
    rows = _tie_rows(_branch("SYN-a", ".05"), _branch("SYN-b", "0"), town=town)
    assert [item.get("within", "missing") for item in _tied(rows)] == [
        expected,
        _EAST,
    ]


def test_t4_first_key_on_border_and_hole_excluded():
    rows = _tie_rows(_branch("SYN-a", "-.03125"), _branch("SYN-b", "0"))
    # The shared edge is west of a hole around the origin.
    east = {**MUNICIPALITIES[4], "rings": (*MUNICIPALITIES[4]["rings"], INSIDE_RING)}
    rows["resolve_district"] = (
        rows["resolve_district"][0],
        _border("resolve_district", "SYN-b", _EAST, east),
    )
    assert [item.get("within") for item in _tied(rows)] == [_WEST, _TOWN]


def test_t5_administrative_places_keep_their_kind_only():
    kinds = ["municipality", "zone", "district", "landmark"]
    candidates = _tied(
        _tie_rows(*(_branch(f"SYN-{i}", "0", kind=k) for i, k in enumerate(kinds)))
    )
    assert [item.get("place_kind") for item in candidates] == kinds
    assert [item["within"] for item in candidates] == [None, None, None, _EAST]


def test_t6_distinct_points_stay_and_first_key_wins_before_cap():
    rows = _tie_rows(
        _branch("SYN-b", "0"),
        _branch("SYN-a", "0"),
        *(_branch(f"SYN-{key}", f".0{i}") for i, key in enumerate("cdefg", 1)),
    )
    candidates = _tied(rows)
    assert [item["key"] for item in candidates] == [
        "SYN-a",
        "SYN-c",
        "SYN-d",
        "SYN-e",
        "SYN-f",
    ]


def test_t6_equal_point_keeps_a_different_second_name():
    rows = _tie_rows(_branch("SYN-a", "0", ar="نجم"), _branch("SYN-b", "0", ar="قمر"))
    assert [item["key"] for item in _tied(rows)] == ["SYN-a", "SYN-b"]


def test_t8_unknown_or_absent_kind_withholds_the_row():
    for kind in ("locality", None, 7):
        rows = _tie_rows(_branch("SYN-a", "0", kind=kind))
        result = _run(rows, _request("SYN-Find"))[1]
        assert (result.status, result.reason, result.payload) == (
            "NO_DATA",
            "INVALID_ARGUMENT",
            None,
        )


def test_t8_unnamed_place_cannot_match_by_alias():
    rows = _tie_rows(_branch("SYN-a", "0", " ", ""))
    result = _run(rows, _request("SYN-Find"))[1]
    assert (result.status, result.payload) == ("NO_DATA", None)


def test_t8_closed_place_and_within():
    valid = {**_place_candidate(), "place_kind": "building", "within": _WEST}
    require_candidate(valid)
    for name in ("within", "place_kind"):
        with pytest.raises(PayloadError, match=r"^INVALID_ARGUMENT$"):
            require_candidate({k: v for k, v in valid.items() if k != name})
    for kind in ("market", 0, None):
        with pytest.raises(PayloadError, match=r"^INVALID_ARGUMENT$"):
            require_candidate({**valid, "place_kind": kind})
    with pytest.raises(PayloadError, match=r"^INVALID_ARGUMENT$"):
        require_candidate({**valid, "extra": "SYN"})
    for bad in (
        [],
        list(_WEST),
        {**_WEST, "extra": "SYN"},
        *({k: v for k, v in _WEST.items() if k != field} for field in _WEST),
        *({**_WEST, field: False} for field in _WEST),
        {**_WEST, "source_id": " "},
        {**_WEST, "label_en": " ", "label_ar": ""},
        *(
            {**_WEST, field: digit}
            for field in ("label_en", "label_ar")
            for digit in ("7", "\u0667", "\u06f7", "²", "½", "Ⅳ")
        ),
    ):
        with pytest.raises(PayloadError, match=r"^INVALID_ARGUMENT$"):
            require_candidate({**valid, "within": bad})


def test_t8_closed_kinds_and_one_published_name():
    for kind in (
        "municipality",
        "zone",
        "district",
        "landmark",
        "building",
        "station",
        "place",
        "gateway",
    ):
        candidate = {**_place_candidate(), "place_kind": kind, "within": None}
        require_candidate(candidate)
    for field in ("label_en", "label_ar"):
        require_candidate({**candidate, "within": {**_WEST, field: ""}})


def test_t10_six_reads_and_no_border_for_names_alone_after_cap(monkeypatch):
    places = tuple(
        _branch(f"SYN-{i}", f".0{i}", en=f"SYN-{letter}")
        for i, letter in enumerate("ABCDEA")
    )
    store = Rows(_tie_rows(*places))
    context = ResolveContext(PACKAGED)
    context.index_for(store)
    calls = 0
    original = PreparedPolygon.holds

    def counted(polygon, point):
        nonlocal calls
        calls += 1
        return original(polygon, point)

    monkeypatch.setattr(PreparedPolygon, "holds", counted)
    for _ in range(2):
        result = resolve(store, _request("SYN-Find"), context)
        assert _keys(result) == [row[0] for row in places[:5]]
        assert calls == 0
    assert store.calls == list(QUERY_NAMES)
    # The sixth place is a namesake only when both are offered.
    both = resolve(store, _request("SYN-A"), context)
    assert _keys(both) == ["SYN-0", "SYN-5"]
    assert calls > 0
    assert store.calls == list(QUERY_NAMES)


def test_t10_five_shared_names_under_fifty_ms():
    store = Rows(_tie_rows(*(_branch(f"SYN-{i}", f".0{i}") for i in range(5))))
    context = ResolveContext(PACKAGED)
    context.index_for(store)
    start = perf_counter()
    result = resolve(store, _request("SYN-Find"), context)
    elapsed = perf_counter() - start
    print(f"five shared names: {elapsed * 1000:.3f} ms")
    assert elapsed < 0.050
    assert [c.get("within") for c in result.payload["candidates"]] == [
        _EAST,
        _EAST,
        _EAST,
        _EAST,
        _TOWN,
    ]
    assert store.calls == list(QUERY_NAMES)


@settings(max_examples=24, derandomize=True)
@given(st.permutations(("a", "b", "c", "d")), st.integers(min_value=1, max_value=25))
def test_t6_folded_duplicate_is_independent_of_row_order(order, offset):
    places = {
        "a": _branch("SYN-a", "0", "syn-arch", "أَرِيـج"),
        "b": _branch("SYN-b", "0", "SYN-Arch", "اريج"),
        "c": _branch("SYN-c", Decimal(offset) / 1000, "SYN-Arch", "اريج"),
        "d": _branch("SYN-d", "0", "SYN-Arch", "اريج", kind="station"),
    }
    rows = _tie_rows(*(places[key] for key in order))
    assert [item["key"] for item in _tied(rows)] == ["SYN-a", "SYN-c", "SYN-d"]


@settings(max_examples=30, derandomize=True)
@given(
    st.characters(categories=("Nd", "Nl", "No")),
    st.sampled_from(["label_en", "label_ar"]),
)
def test_t8_within_refuses_any_unicode_numeral(numeral, field):
    valid = {**_place_candidate(), "place_kind": "landmark", "within": _WEST}
    require_candidate(valid)
    bad = {**_WEST, field: _WEST[field] + numeral}
    with pytest.raises(PayloadError, match=r"^INVALID_ARGUMENT$"):
        require_candidate({**valid, "within": bad})


@pytest.mark.parametrize(
    "geometry,reason", [(None, "geometry_refused"), ("BROKEN", "geometry text refused")]
)
def test_t8_district_geometry_is_checked_at_load(geometry, reason):
    rows = _tie_rows(_branch("SYN-a", "0"))
    columns = PACKAGED.get("resolve_district").returns
    rows["resolve_district"] = tuple(
        tuple(
            geometry if column.name == "geometry" else value
            for column, value in zip(columns, row, strict=True)
        )
        for row in rows["resolve_district"]
    )
    result = _run(rows, _request("SYN-Find"))[1]
    assert (result.status, result.reason, result.payload) == (
        "NO_DATA",
        reason,
        None,
    )


def test_t8_nonfinite_point_is_withheld():
    rows = _tie_rows(_branch("SYN-a", "NaN"))
    result = _run(rows, _request("SYN-Find"))[1]
    assert (result.status, result.reason, result.payload) == (
        "NO_DATA",
        "geometry text refused",
        None,
    )


# Decision 0316: invented municipality rows. Labels hold no digit.
_SHORT_EN = "SYN Harbor"
_SHORT_AR_HEH = "الميناءه"
_SHORT_AR_TEH = "الميناءة"
_MUNI_EN = "SYN Harbor Municipality"
_MUNI_AR_HEH = "بلدية الميناءه"
_MUNI_AR_TEH = "بلدية الميناءة"
_MUNI_KEY = "municipality:SYN-1"


def _kind_row(key, en, ar="", kind="municipality", **kwargs):
    row = _named_row(key, en, ar, **kwargs)
    return (row[0], kind, *row[2:])


def _muni_table(*places):
    rows = _empty()
    rows["resolve_gazetteer"] = places
    return rows


def _one_municipality(**kwargs):
    return _kind_row(_MUNI_KEY, _MUNI_EN, _MUNI_AR_HEH, **kwargs)


@pytest.mark.parametrize(
    "text,lang,name_en,name_ar",
    [
        (_SHORT_EN, "en", _MUNI_EN, _MUNI_AR_HEH),
        ("  SYN Harbor  ", "en", _MUNI_EN, _MUNI_AR_HEH),
        ("SYN  Harbor", "en", "SYN  Harbor  Municipality", _MUNI_AR_HEH),
        ("syn harbor", "en", _MUNI_EN, _MUNI_AR_HEH),
        (_SHORT_AR_HEH, "ar", _MUNI_EN, _MUNI_AR_HEH),
        (_SHORT_AR_TEH, "ar", _MUNI_EN, _MUNI_AR_TEH),
        (_SHORT_AR_TEH, "ar", _MUNI_EN, _MUNI_AR_HEH),
        ("  الميناءه  ", "ar", _MUNI_EN, _MUNI_AR_HEH),
        (_SHORT_AR_HEH, "ar", _MUNI_EN, "بلدية  الميناءه"),
        ("مرفا  الميناءه", "ar", _MUNI_EN, "بلدية  مرفا  الميناءه"),
    ],
)
def test_municipality_short_name_is_found(text, lang, name_en, name_ar):
    rows = _muni_table(_kind_row(_MUNI_KEY, name_en, name_ar))
    _store, result = _run(rows, _request(text, lang))
    assert result.status == "OK"
    assert _keys(result) == [_MUNI_KEY]
    candidate = result.payload["candidates"][0]
    assert candidate["label_en"] == name_en
    assert candidate["label_ar"] == name_ar
    assert candidate["match"] == "normalised"
    assert candidate["place_kind"] == "municipality"
    assert candidate["key"] == _MUNI_KEY
    assert candidate["source_id"] == "bnd_hdx"


@pytest.mark.parametrize(
    "text,lang,expected_match",
    [
        (_MUNI_EN, "en", "exact"),
        (_MUNI_AR_HEH, "ar", "exact"),
        ("syn harbor municipality", "en", "normalised"),
        (_MUNI_AR_TEH, "ar", "normalised"),
    ],
)
def test_municipality_full_name_stays(text, lang, expected_match):
    rows = _muni_table(_one_municipality())
    _store, result = _run(rows, _request(text, lang))
    assert result.status == "OK"
    assert _keys(result) == [_MUNI_KEY]
    candidate = result.payload["candidates"][0]
    assert candidate["label_en"] == _MUNI_EN
    assert candidate["label_ar"] == _MUNI_AR_HEH
    assert candidate["match"] == expected_match


@pytest.mark.parametrize(
    "text,lang,district_ar",
    [
        ("syn harbor", "en", _SHORT_AR_HEH),
        ("SYN Harbor", "en", _SHORT_AR_HEH),
        (_SHORT_AR_HEH, "ar", _SHORT_AR_HEH),
        (_SHORT_AR_TEH, "ar", _SHORT_AR_TEH),
        (_SHORT_AR_HEH, "ar", _SHORT_AR_TEH),
        (_SHORT_AR_TEH, "ar", _SHORT_AR_HEH),
    ],
)
def test_district_stands_before_municipality_of_the_same_short_name(
    text, lang, district_ar
):
    district_key = "district:SYN-1"
    rows = _muni_table(
        _kind_row(district_key, _SHORT_EN, district_ar, kind="district"),
        _one_municipality(),
    )
    _store, result = _run(rows, _request(text, lang))
    assert result.status == "OK"
    assert _keys(result) == [district_key, _MUNI_KEY]


@pytest.mark.parametrize("kind", ["station", "zone"])
@pytest.mark.parametrize(
    "lang,text,whole_ar",
    [("en", "syn harbor", _SHORT_AR_HEH), ("ar", _SHORT_AR_TEH, _SHORT_AR_HEH)],
)
def test_whole_normalised_name_stands_before_municipality_short_name(
    kind, lang, text, whole_ar
):
    whole_key = f"{kind}:SYN-1"
    rows = _muni_table(
        _kind_row(whole_key, _SHORT_EN, whole_ar, kind=kind),
        _one_municipality(),
    )
    _store, result = _run(rows, _request(text, lang))
    assert result.status == "OK"
    assert _keys(result)[0] == whole_key
    assert _MUNI_KEY in _keys(result)
    matches = {item["key"]: item["match"] for item in result.payload["candidates"]}
    assert matches[whole_key] == "normalised"
    assert matches[_MUNI_KEY] == "normalised"


@pytest.mark.parametrize("kind", ["district", "zone", "landmark"])
@pytest.mark.parametrize(
    "text,lang,name_en,name_ar",
    [
        (_SHORT_EN, "en", _MUNI_EN, _MUNI_AR_HEH),
        (_SHORT_AR_HEH, "ar", _MUNI_EN, _MUNI_AR_HEH),
    ],
)
def test_other_kinds_have_no_short_name(kind, text, lang, name_en, name_ar):
    rows = _muni_table(
        _kind_row(f"{kind}:SYN-1", name_en, name_ar, kind=kind),
    )
    _store, result = _run(rows, _request(text, lang))
    assert result.status == "NO_DATA"
    assert result.payload is None


@pytest.mark.parametrize(
    "name_en,name_ar,text,lang",
    [
        ("SYN Municipality Harbor", _MUNI_AR_HEH, "SYN Harbor", "en"),
        ("Municipality SYN Harbor", _MUNI_AR_HEH, "SYN Harbor", "en"),
        (_MUNI_EN, "الميناءه بلدية", _SHORT_AR_HEH, "ar"),
        (_MUNI_EN, "ميناء بلدية الميناءه", _SHORT_AR_HEH, "ar"),
    ],
)
def test_kind_word_elsewhere_gives_no_short_name(name_en, name_ar, text, lang):
    rows = _muni_table(_kind_row(_MUNI_KEY, name_en, name_ar))
    _store, result = _run(rows, _request(text, lang))
    assert result.status == "NO_DATA"
    assert result.payload is None


@pytest.mark.parametrize(
    "text,lang",
    [("Municipality", "en"), ("بلدية", "ar"), ("بلديه", "ar")],
)
def test_kind_word_alone_is_not_a_short_name(text, lang):
    rows = _muni_table(_one_municipality())
    _store, result = _run(rows, _request(text, lang))
    assert result.status == "NO_DATA"
    only = _muni_table(_kind_row(_MUNI_KEY, "Municipality", "بلدية"))
    _store, found = _run(only, _request(text, lang))
    assert found.status == "OK"
    assert _keys(found) == [_MUNI_KEY]
    candidate = found.payload["candidates"][0]
    assert candidate["label_en"] == "Municipality"
    assert candidate["label_ar"] == "بلدية"


def test_unknown_word_stays_no_data():
    rows = _muni_table(_one_municipality())
    _store, result = _run(rows, _request("SYN-unknown"))
    assert result.status == "NO_DATA"
    assert result.payload is None


def test_municipality_without_a_point_is_not_offered_by_short_name():
    rows = _muni_table(_one_municipality(lon=None, lat=None))
    _store, result = _run(rows, _request(_SHORT_EN))
    assert result.status == "NO_DATA"
    assert result.payload is None


@pytest.mark.parametrize(
    "text,lang",
    [(_SHORT_EN, "en"), (_SHORT_AR_HEH, "ar")],
)
def test_municipality_is_offered_when_districts_hold_the_short_name(text, lang):
    districts = tuple(
        _kind_row(
            f"district:SYN-{letter}",
            f"{_SHORT_EN} {letter.upper()}",
            f"{_SHORT_AR_HEH} {letter}",
            kind="district",
        )
        for letter in "abcdef"
    )
    rows = _muni_table(*districts, _one_municipality())
    _store, result = _run(rows, _request(text, lang))
    assert result.status == "OK"
    assert _MUNI_KEY in _keys(result)
    candidate = next(
        item for item in result.payload["candidates"] if item["key"] == _MUNI_KEY
    )
    assert candidate["label_en"] == _MUNI_EN
    assert candidate["label_ar"] == _MUNI_AR_HEH
    assert candidate["match"] == "normalised"


_SHORT_TEXTS = [
    (_SHORT_EN, "en", "exact"),
    ("syn harbor", "en", "normalised"),
    (_SHORT_AR_HEH, "ar", "exact"),
    (_SHORT_AR_TEH, "ar", "normalised"),
]


@pytest.mark.parametrize("count", [4, 5])
@pytest.mark.parametrize("text,lang,match", _SHORT_TEXTS)
def test_whole_names_at_different_points_fill_the_answer_first(
    text, lang, match, count
):
    """The answer holds five places; the short name takes only one left over."""
    zones = tuple(
        _kind_row(
            f"zone:zzz-{letter}",
            _SHORT_EN,
            _SHORT_AR_HEH,
            kind="zone",
            lon=Decimal(place) / 100,
        )
        for place, letter in enumerate("abcde"[:count], start=1)
    )
    # The rows stand in the wrong order, and the municipality's key sorts first.
    rows = _muni_table(_one_municipality(), *reversed(zones))
    _store, result = _run(rows, _request(text, lang))
    expected = [zone[0] for zone in zones] + [_MUNI_KEY] * (count == 4)
    assert result.status == "OK"
    assert _keys(result) == expected
    matches = [item["match"] for item in result.payload["candidates"]]
    assert matches == [match] * count + ["normalised"] * (count == 4)


@pytest.mark.parametrize("text,lang,match", _SHORT_TEXTS)
def test_activity_of_that_name_stands_before_municipality_short_name(text, lang, match):
    nodes, edges = _spine()
    rows = _muni_table(_one_municipality())
    rows["resolve_graph_node"] = (
        *nodes,
        (
            "activity:SYN-a",
            "activity",
            "SYN-a",
            _SHORT_EN,
            _SHORT_AR_HEH,
            "src-invented",
        ),
    )
    rows["resolve_graph_edge"] = (
        *edges,
        (
            "classified_as:SYN-a",
            "classified_as",
            "activity:SYN-a",
            "activity_class:SYN-isic",
        ),
    )
    _store, result = _run(rows, _request(text, lang, kind="both"))
    assert result.status == "OK"
    found = [(item["kind"], item["match"]) for item in result.payload["candidates"]]
    assert found == [("activity", match), ("place", "normalised")]
    assert _keys(result) == ["activity:SYN-a", _MUNI_KEY]


@pytest.mark.parametrize(
    "name_en,name_ar,text,lang",
    [
        ("SYN Intermunicipality", _MUNI_AR_HEH, "SYN", "en"),
        (_MUNI_EN, "وبلدية الميناءه", _SHORT_AR_HEH, "ar"),
    ],
)
def test_kind_word_inside_another_word_is_not_taken_off(name_en, name_ar, text, lang):
    rows = _muni_table(_kind_row(_MUNI_KEY, name_en, name_ar))
    _store, result = _run(rows, _request(text, lang))
    assert result.status == "NO_DATA"
    assert result.payload is None


# Repair of S3L2-DOHASEARCH.b1: a withdrawn place keeps its rank beside
# others of the same name. Keys come from the closed list of decision 0248.
_WITHDRAWN_KEY = "landmark:0"
_WITHDRAWN_DISTRICT = "district:QAT001069812"
_WITHDRAWN_EN = "INVENTED City"
_WITHDRAWN_AR = "مدينة مسحوبة"
_WITHDRAWN_ALIAS = "INVENTED Alias"
_WITHDRAWN_ALIAS_AR = "اسم ثان مسحوب"
_DISTRICT_EN = "INVENTED District"
_DISTRICT_AR = "حي مسحوب"
_OTHER_KEYS = (
    "zone:zzz-a",
    "zone:zzz-b",
    "zone:zzz-c",
    "zone:zzz-d",
    "zone:zzz-e",
)


def _withdrawn_row(**kwargs):
    return _kind_row(
        _WITHDRAWN_KEY,
        _WITHDRAWN_EN,
        _WITHDRAWN_AR,
        kind="landmark",
        aliases=f"{_WITHDRAWN_ALIAS}; {_WITHDRAWN_ALIAS_AR}",
        **kwargs,
    )


def _district_row():
    return _kind_row(
        _WITHDRAWN_DISTRICT,
        _DISTRICT_EN,
        _DISTRICT_AR,
        kind="district",
        lon=Decimal(".02"),
    )


def _same_name_zone(key, index, *, name_ar):
    return _kind_row(
        key,
        _WITHDRAWN_EN,
        name_ar,
        kind="zone",
        lon=Decimal(index) / 100,
    )


def _withdrawn_table(*others):
    # The district stands before the withdrawn row, as the closed list keeps it.
    return _muni_table(_district_row(), _withdrawn_row(), *others)


def test_withdrawn_place_stands_before_one_other_of_the_same_whole_name():
    other = _same_name_zone(_OTHER_KEYS[0], 3, name_ar="منطقة أخرى أ")
    _store, result = _run(_withdrawn_table(other), _request(_WITHDRAWN_EN))
    assert result.status == "OK"
    assert _keys(result) == [_WITHDRAWN_DISTRICT, _OTHER_KEYS[0]]


def test_withdrawn_place_stands_before_five_others_of_the_same_whole_name():
    others = tuple(
        _same_name_zone(key, index, name_ar=f"منطقة أخرى {letter}")
        for index, (key, letter) in enumerate(zip(_OTHER_KEYS, "أبتثج", strict=True), 3)
    )
    _store, result = _run(_withdrawn_table(*others), _request(_WITHDRAWN_EN))
    assert result.status == "OK"
    assert _keys(result) == [
        _WITHDRAWN_DISTRICT,
        _OTHER_KEYS[0],
        _OTHER_KEYS[1],
        _OTHER_KEYS[2],
        _OTHER_KEYS[3],
    ]


@pytest.mark.parametrize(
    "text,lang",
    [("invented city", "en"), (_WITHDRAWN_AR, "ar")],
)
def test_withdrawn_place_keeps_rank_in_other_case_and_in_arabic(text, lang):
    others = tuple(
        _same_name_zone(key, index, name_ar=_WITHDRAWN_AR)
        for index, key in enumerate(_OTHER_KEYS, 3)
    )
    _store, result = _run(_withdrawn_table(*others), _request(text, lang))
    assert result.status == "OK"
    assert _keys(result) == [
        _WITHDRAWN_DISTRICT,
        _OTHER_KEYS[0],
        _OTHER_KEYS[1],
        _OTHER_KEYS[2],
        _OTHER_KEYS[3],
    ]


def test_withdrawn_place_met_by_second_name_stands_before_one_other():
    other = _kind_row(
        _OTHER_KEYS[0],
        _WITHDRAWN_ALIAS,
        "منطقة الاسم الثاني",
        kind="zone",
        lon=Decimal(".03"),
    )
    _store, result = _run(_withdrawn_table(other), _request(_WITHDRAWN_ALIAS))
    assert result.status == "OK"
    assert _keys(result) == [_WITHDRAWN_DISTRICT, _OTHER_KEYS[0]]
    assert result.payload["candidates"][0]["label_en"] == _WITHDRAWN_EN


def test_withdrawn_place_stands_before_municipality_of_the_same_short_name():
    municipality = _kind_row(
        _MUNI_KEY,
        f"{_WITHDRAWN_EN} Municipality",
        f"بلدية {_WITHDRAWN_AR}",
    )
    _store, result = _run(_withdrawn_table(municipality), _request("invented city"))
    assert result.status == "OK"
    assert _keys(result) == [_WITHDRAWN_DISTRICT, _MUNI_KEY]
    matches = {item["key"]: item["match"] for item in result.payload["candidates"]}
    assert matches[_WITHDRAWN_DISTRICT] == "normalised"
    assert matches[_MUNI_KEY] == "normalised"


class _CountedPlaces(tuple):
    """Count each pass over the table of places."""

    def __new__(cls, rows):
        counted = super().__new__(cls, rows)
        counted.passes = 0
        return counted

    def __iter__(self):
        self.passes += 1
        return super().__iter__()


def _place_passes(rows, text):
    store = Rows(rows)
    context = ResolveContext(PACKAGED)
    index = context.index_for(store)
    counted = _CountedPlaces(index.places)
    context._indexes[id(store)] = dataclasses.replace(index, places=counted)
    result = resolve(store, _request(text), context)
    return counted.passes, result


def test_place_table_passes_do_not_grow_with_the_candidates():
    one = _muni_table(_place("SYN-one", "SYN-crowd"))
    many = _muni_table(
        *(
            _place(f"SYN-{index:02d}", "SYN-crowd", lon=Decimal(index) / 100)
            for index in range(40)
        )
    )
    one_passes, one_result = _place_passes(one, "SYN-crowd")
    many_passes, many_result = _place_passes(many, "SYN-crowd")
    assert one_result.status == "OK"
    assert many_result.status == "OK"
    assert len(_keys(one_result)) == 1
    assert len(_keys(many_result)) == 5
    assert many_passes == one_passes
