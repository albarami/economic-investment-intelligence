"""The closed map-question list, its loader refusals, and the unchanged version."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
import yaml

from eii_product.assistant.catalogue.load import catalogue_version
from eii_product.assistant.catalogue.schema import FILE_NAMES, Refusal

SHIPPED = Path(__file__).resolve().parents[1] / "assistant" / "catalogue"
ROOT = Path(__file__).resolve().parents[2]
GENERATED = ROOT / "web" / "src" / "brief" / "catalogue.generated.json"
BASE_VERSION = "57a9e42d8748a9ea93b4837d40b66fdb81eb50109e29993820ca151f2e948368"
BASE_GENERATED = "1d1e58b55c47ecc8038810154009d8f1bbf5948ef18fc1b5c2f7778aad0196a2"

KEYS = (
    (
        "people_by_hour",
        "not_yet",
        "people_by_hour",
        "ring",
        "hours",
        ("place",),
        ("places_nearby", "pay_and_homes", "planned_rail"),
    ),
    (
        "site_check",
        "not_yet",
        "people_by_hour",
        "ring",
        "place",
        ("place",),
        ("places_nearby", "people_by_hour", "land_prices"),
    ),
    (
        "reach_drive",
        "not_yet",
        "residents_in_drive",
        "drive",
        "hours",
        ("place",),
        ("places_nearby", "residents_by_age", "planned_rail"),
    ),
    (
        "route_time",
        "not_yet",
        "drive_time",
        "route",
        "hours",
        ("place",),
        ("places_nearby", "planned_rail"),
    ),
    (
        "pay_and_homes",
        "not_yet",
        "pay_and_homes",
        "municipalities",
        "bands",
        (),
        ("national_pay", "activity_profile", "land_prices"),
    ),
    (
        "place_ranking",
        "not_yet",
        "pay_and_homes",
        "candidates",
        "ranking",
        (),
        ("places_nearby", "land_prices"),
    ),
    (
        "area_change",
        "not_yet",
        "pay_and_homes",
        "ring",
        "signals",
        ("place",),
        ("growth_signals", "building_permits"),
    ),
    (
        "residents_by_age",
        "not_yet",
        "age_by_area",
        "district",
        "ages",
        ("place",),
        ("municipality_ages", "places_nearby", "land_prices"),
    ),
    (
        "municipality_ages",
        "served",
        "tool:residents_sheet",
        "municipalities",
        "ages",
        (),
        ("national_pay", "health_centres", "places_nearby"),
    ),
    (
        "site_choice",
        "not_yet",
        "age_by_area",
        "candidates",
        "criteria",
        (),
        ("places_nearby", "land_prices"),
    ),
    (
        "companies",
        "not_yet",
        "company_register",
        "municipalities",
        "list",
        (),
        ("activity_profile", "licences", "building_permits"),
    ),
    (
        "own_file",
        "not_yet",
        "own_file",
        "calm",
        "ownfile",
        (),
        ("places_nearby", "growth_signals", "land_prices"),
    ),
    (
        "tenders",
        "not_yet",
        "tenders",
        "calm",
        "tenders",
        (),
        ("setup_steps", "activity_profile", "foreign_projects"),
    ),
    (
        "awards",
        "not_yet",
        "awards",
        "calm",
        "ranking",
        (),
        ("activity_profile", "foreign_projects"),
    ),
    (
        "events",
        "not_yet",
        "events",
        "places",
        "events",
        (),
        ("hotel_season", "visitor_markets", "foreign_projects"),
    ),
    (
        "health_centres",
        "served",
        "layer:health_centres",
        "places",
        "list",
        (),
        ("places_nearby", "planned_rail"),
    ),
    (
        "planned_rail",
        "served",
        "layer:rail_plan",
        "places",
        "list",
        (),
        ("health_centres", "transit_users", "land_prices"),
    ),
    (
        "venue_visits",
        "served",
        "tool:visits_sheet",
        "calm",
        "years",
        (),
        ("health_centres", "transit_users"),
    ),
    (
        "transit_users",
        "served",
        "tool:transit_sheet",
        "calm",
        "months",
        (),
        ("planned_rail", "people_by_hour"),
    ),
    (
        "land_prices",
        "served",
        "layer:land_prices",
        "districts",
        "prices",
        (),
        ("sale_prices", "planned_rail"),
    ),
    (
        "sale_prices",
        "served",
        "layer:property_prices",
        "districts",
        "quarters",
        (),
        ("land_prices", "building_permits"),
    ),
    (
        "building_permits",
        "served",
        "layer:construction_pipeline",
        "municipalities",
        "months",
        (),
        ("electricity_growth", "land_prices"),
    ),
    (
        "foreign_projects",
        "served",
        "layer:fdi_projects",
        "calm",
        "list",
        (),
        ("setup_steps", "activity_profile"),
    ),
    (
        "electricity_growth",
        "served",
        "layer:zone_electricity_growth",
        "zones",
        "signals",
        (),
        ("building_permits", "growth_signals"),
    ),
    (
        "growth_signals",
        "not_yet",
        "not_connected",
        "signals",
        "signals",
        ("place",),
        ("electricity_growth", "building_permits"),
    ),
    (
        "places_nearby",
        "served",
        "tool:listed_near",
        "ring",
        "list",
        ("place",),
        ("residents_by_age", "site_check", "land_prices"),
    ),
    (
        "residents_per_place",
        "not_yet",
        "not_connected",
        "districts",
        "ratio",
        ("activity",),
        ("places_nearby", "health_centres"),
    ),
    (
        "licences",
        "served",
        "tool:licence_table",
        "municipalities",
        "years",
        ("activity",),
        (
            "licences_issued_cancelled",
            "licence_density",
            "places_nearby",
            "building_permits",
        ),
    ),
    (
        "licences_issued_cancelled",
        "served",
        "tool:licence_changes",
        "municipalities",
        "years",
        ("activity",),
        ("licences", "licence_density", "building_permits"),
    ),
    (
        "licence_density",
        "not_yet",
        "not_connected",
        "municipalities",
        "density",
        ("activity",),
        ("licences", "building_permits"),
    ),
    (
        "activity_profile",
        "served",
        "tool:business_size_sheet",
        "country",
        "profile",
        ("activity",),
        ("licences", "setup_steps", "building_permits"),
    ),
    (
        "setup_steps",
        "not_yet",
        "not_connected",
        "calm",
        "steps",
        (),
        ("activity_profile", "foreign_projects"),
    ),
    (
        "national_pay",
        "served",
        "tool:pay_sheet",
        "calm",
        "pay",
        (),
        ("citizens_by_sector", "activity_profile", "land_prices"),
    ),
    (
        "citizens_by_sector",
        "not_yet",
        "not_connected",
        "calm",
        "parts",
        (),
        ("national_pay", "foreign_projects"),
    ),
    (
        "hotel_season",
        "served",
        "tool:hotel_sheet",
        "calm",
        "months",
        (),
        ("visitor_markets", "foreign_projects"),
    ),
    (
        "visitor_markets",
        "not_yet",
        "not_connected",
        "world",
        "origins",
        (),
        ("hotel_season", "foreign_projects"),
    ),
    (
        "imports_by_origin",
        "served",
        "tool:imports_sheet",
        "world",
        "origins",
        (),
        ("activity_profile", "foreign_projects"),
    ),
    (
        "cost_shares",
        "not_yet",
        "not_connected",
        "calm",
        "shares",
        (),
        ("national_pay", "building_permits"),
    ),
    (
        "bank_credit",
        "not_yet",
        "not_connected",
        "calm",
        "years",
        (),
        ("sector_growth", "foreign_projects"),
    ),
    (
        "sector_growth",
        "not_yet",
        "not_connected",
        "calm",
        "table",
        (),
        ("activity_profile", "foreign_projects"),
    ),
    (
        "shared_reach",
        "not_yet",
        "not_connected",
        "twoplaces",
        "overlap",
        ("place",),
        ("places_nearby", "land_prices"),
    ),
    (
        "empty_plots",
        "not_yet",
        "not_connected",
        "parcels",
        "list",
        ("place",),
        ("land_prices",),
    ),
    (
        "next_test",
        "not_yet",
        "needs_subject",
        "calm",
        "nexttest",
        (),
        ("places_nearby", "land_prices"),
    ),
    (
        "export_page",
        "not_yet",
        "needs_answer",
        "asbefore",
        "export",
        (),
        ("land_prices",),
    ),
    (
        "sources_shown",
        "not_yet",
        "needs_answer",
        "asbefore",
        "sources",
        (),
        ("land_prices",),
    ),
    (
        "industrial_site",
        "not_yet",
        "method",
        "candidates",
        "criteria",
        (),
        ("land_prices", "electricity_growth"),
    ),
    (
        "import_gap",
        "not_yet",
        "method",
        "calm",
        "screen",
        (),
        ("imports_by_origin", "activity_profile", "foreign_projects"),
    ),
    (
        "trade_advantage",
        "not_yet",
        "method",
        "calm",
        "screen",
        (),
        ("imports_by_origin", "foreign_projects"),
    ),
    (
        "outlook",
        "not_yet",
        "method",
        "calm",
        "forecast",
        (),
        ("hotel_season", "growth_signals", "building_permits"),
    ),
    (
        "growth_split",
        "not_yet",
        "method",
        "municipalities",
        "parts",
        (),
        ("sector_growth", "building_permits"),
    ),
    (
        "break_even",
        "not_yet",
        "method",
        "asbefore",
        "scenario",
        (),
        ("cost_shares", "land_prices"),
    ),
    (
        "revenue_range",
        "not_yet",
        "method",
        "ring",
        "scenario",
        ("place",),
        ("cost_shares", "licences", "land_prices"),
    ),
    (
        "training_gap",
        "not_yet",
        "method",
        "calm",
        "table",
        (),
        ("citizens_by_sector", "foreign_projects"),
    ),
    (
        "utility_capacity",
        "not_yet",
        "not_held",
        "zones",
        "missing",
        (),
        ("electricity_growth",),
    ),
    (
        "household_purchases",
        "not_yet",
        "not_joined",
        "districts",
        "missing",
        (),
        ("places_nearby", "land_prices"),
    ),
    (
        "company_revenue",
        "not_yet",
        "not_held",
        "calm",
        "missing",
        (),
        ("activity_profile", "building_permits"),
    ),
    (
        "health_cover",
        "not_yet",
        "not_held",
        "municipalities",
        "missing",
        (),
        ("health_centres", "venue_visits"),
    ),
    (
        "school_seats",
        "not_yet",
        "not_held",
        "ring",
        "missing",
        ("place",),
        ("residents_by_age", "health_centres"),
    ),
    (
        "hiring",
        "not_yet",
        "not_held",
        "country",
        "missing",
        (),
        ("national_pay", "foreign_projects"),
    ),
    (
        "plots_for_sale",
        "not_yet",
        "not_held",
        "asbefore",
        "missing",
        (),
        ("empty_plots", "land_prices"),
    ),
    (
        "rents",
        "not_yet",
        "not_joined",
        "districts",
        "missing",
        (),
        ("land_prices", "sale_prices"),
    ),
    (
        "verdict",
        "not_offered",
        "verdict",
        "asbefore",
        "refuse",
        (),
        ("next_test", "sources_shown", "land_prices"),
    ),
    (
        "withheld_figure",
        "not_offered",
        "withheld",
        "asbefore",
        "refuse",
        (),
        ("sources_shown", "land_prices"),
    ),
    (
        "trips_by_origin",
        "not_yet",
        "trips_by_origin",
        "district",
        "origins",
        ("place",),
        ("places_nearby", "people_by_hour", "planned_rail"),
    ),
    (
        "activity_fit",
        "not_yet",
        "pay_and_homes",
        "ring",
        "ranking",
        ("place",),
        ("site_check", "places_nearby", "land_prices"),
    ),
)

SENTENCES = {
    "people_by_hour": (
        "There are no figures yet for the number of people here by hour.",
        "لا توجد بعد أرقام لعدد الناس هنا بحسب الساعة.",
    ),
    "drive_time": (
        "There are no figures yet for the drive time between two places.",
        "لا توجد بعد أرقام لزمن القيادة بين مكانين.",
    ),
    "residents_in_drive": (
        "There are no figures yet for the residents within a drive of this place.",
        "لا توجد بعد أرقام لعدد السكان ضمن مسافة قيادة من هذا المكان.",
    ),
    "trips_by_origin": (
        "There are no figures yet for where trips into this district start.",
        "لا توجد بعد أرقام للأماكن التي تبدأ منها الرحلات إلى هذا الحيّ.",
    ),
    "pay_and_homes": (
        "There are no figures yet for what people who live or work here earn.",
        "لا توجد بعد أرقام لأجور من يسكنون هنا أو يعملون هنا.",
    ),
    "age_by_area": (
        "There are no figures yet for residents by age in an area that you choose.",
        "لا توجد بعد أرقام للسكان بحسب العمر في منطقة تختارها.",
    ),
    "company_register": (
        "There is no list yet of the companies here with their activity and size.",
        "لا توجد بعد قائمة بالشركات هنا مع نشاطها وحجمها.",
    ),
    "own_file": (
        "This page cannot read your own file yet.",
        "لا تستطيع هذه الصفحة قراءة ملفك بعد.",
    ),
    "tenders": (
        "There is no list of public tenders on this page yet.",
        "لا توجد بعد قائمة بالمناقصات العامة في هذه الصفحة.",
    ),
    "awards": (
        "There are no figures yet for contracts that were awarded.",
        "لا توجد بعد أرقام للعقود التي أُرسيت.",
    ),
    "events": (
        "There is no list of dated events on this page yet.",
        "لا توجد بعد قائمة بالفعاليات وتواريخها في هذه الصفحة.",
    ),
    "method": (
        "The figures are here. This calculation is not ready yet.",
        "الأرقام موجودة هنا. هذا الحساب غير جاهز بعد.",
    ),
    "not_connected": (
        "The figures for this are here. This page cannot answer with them yet.",
        "الأرقام الخاصة بهذا موجودة هنا. لا تستطيع هذه الصفحة الإجابة بها بعد.",
    ),
    "not_held": (
        "This page does not hold these figures yet.",
        "لا توجد هذه الأرقام في هذه الصفحة بعد.",
    ),
    "not_joined": (
        "These figures are not joined to this page yet.",
        "لم تُربط هذه الأرقام بهذه الصفحة بعد.",
    ),
    "verdict": (
        "This page gives no verdict and no guess. It shows the evidence.",
        "لا تعطي هذه الصفحة حكماً ولا تخميناً. إنها تعرض الأدلة.",
    ),
    "withheld": (
        "A withheld figure stays withheld. This page gives no guess in its place.",
        "الرقم المحجوب يبقى محجوباً. لا تعطي هذه الصفحة تخميناً بدلاً منه.",
    ),
    "needs_answer": (
        "There is no answer on the page yet. Ask a question first.",
        "لا توجد إجابة في الصفحة بعد. يجب طرح سؤال أولاً.",
    ),
    "needs_subject": (
        "Name a place or an activity first. A test can then be proposed.",
        "يجب ذكر مكان أو نشاط أولاً. عندها يمكن اقتراح اختبار.",
    ),
}


def _load():
    import importlib.util

    spec = importlib.util.find_spec("eii_product.assistant.catalogue.map_questions")
    assert spec is not None, "map_questions loader is missing"
    from eii_product.assistant.catalogue.map_questions import load_map_questions

    return load_map_questions


def _row(**overrides: object) -> dict[str, object]:
    row: dict[str, object] = {
        "question_key": "land_prices",
        "state": "served",
        "read": "layer:land_prices",
        "view": "districts",
        "part": "prices",
        "needs": [],
        "next_keys": ["health_centres"],
        "text_en": "What is the land price in this district?",
        "text_ar": "ما سعر الأرض في هذه المنطقة؟",
        "wordings_en": ["land price"],
        "wordings_ar": ["سعر الأرض"],
    }
    row.update(overrides)
    return row


def _health() -> dict[str, object]:
    return _row(
        question_key="health_centres",
        read="layer:health_centres",
        view="places",
        part="list",
        next_keys=["land_prices"],
        text_en="Where are the health centres?",
        text_ar="أين المراكز الصحية؟",
        wordings_en=["health centres"],
        wordings_ar=["المراكز الصحية"],
    )


def _pending(**overrides: object) -> dict[str, object]:
    row = _row(
        question_key="growth_signals",
        state="not_yet",
        read="not_connected",
        view="signals",
        part="signals",
        needs=["place"],
        next_keys=["land_prices"],
        text_en="Have growth signals risen here?",
        text_ar="هل ارتفعت مؤشرات النمو هنا؟",
        wordings_en=["growth signals"],
        wordings_ar=["مؤشرات النمو"],
    )
    row.update(overrides)
    return row


def _document(*rows: dict[str, object], **top: object) -> dict[str, object]:
    document: dict[str, object] = {
        "version": 1,
        "sentences": {
            "not_connected": {
                "sentence_en": "The figures for this are here. This page cannot answer with them yet.",
                "sentence_ar": "الأرقام الخاصة بهذا موجودة هنا. لا تستطيع هذه الصفحة الإجابة بها بعد.",
            }
        },
        "values": {
            "business": {
                "cafe": {"words_en": ["cafe"], "words_ar": ["مقهى"]},
            },
            "stage": {
                "starting": {"words_en": ["starting"], "words_ar": ["تأسيس"]},
                "growing": {"words_en": ["growing"], "words_ar": ["نمو"]},
                "repairing": {"words_en": ["repairing"], "words_ar": ["إصلاح"]},
                "leaving": {"words_en": ["leaving"], "words_ar": ["مغادرة"]},
            },
            "municipality": {
                "doha": {"words_en": ["Doha"], "words_ar": ["الدوحة"]},
            },
            "when": {
                "friday": {"words_en": ["Friday"], "words_ar": ["الجمعة"]},
            },
            "place": {
                "here": {"words_en": ["this pin"], "words_ar": ["هذا الموقع"]},
            },
        },
        "questions": list(rows) if rows else [_row(), _health(), _pending()],
        "openings": [],
    }
    document.update(top)
    return document


def _write(folder: Path, document: dict[str, object]) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "map_questions.yaml").write_text(
        yaml.safe_dump(document, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    return folder


def _refuse(folder: Path, code: str) -> Refusal:
    loaded = _load()(folder)
    assert isinstance(loaded, Refusal), loaded
    assert loaded.rule_code == code
    return loaded


def test_both_national_reads_are_admitted() -> None:
    from eii_product.assistant.catalogue.map_questions import TOOL_READS

    assert {
        "tool:transit_sheet",
        "tool:business_size_sheet",
        "tool:visits_sheet",
    } <= TOOL_READS


def test_shipped_list_matches_the_decided_table() -> None:
    path = SHIPPED / "map_questions.yaml"
    assert path.is_file(), "map_questions.yaml is missing"
    loaded = _load()(SHIPPED)
    assert not isinstance(loaded, Refusal)
    assert loaded.version == 1
    got = tuple(
        (
            row.question_key,
            row.state,
            row.read,
            row.view,
            row.part,
            row.needs,
            row.next_keys,
        )
        for row in loaded.questions
    )
    assert got == KEYS
    sentences = {
        key: (item.sentence_en, item.sentence_ar)
        for key, item in loaded.sentences.items()
    }
    assert sentences == SENTENCES
    assert len(loaded.values.business) >= 20
    assert {item.key for item in loaded.values.stage} == {
        "starting",
        "growing",
        "repairing",
        "leaving",
    }
    assert len(loaded.values.municipality) == 8
    named = {item.key: (item.words_en, item.words_ar) for item in loaded.values.place}
    assert set(named) == {"here", "lusail", "west_bay", "msheireb", "the_pearl"}
    gazetteer = yaml.safe_load(
        (ROOT / "custodian/publicdata/review/showcase_gazetteer.yaml").read_text(
            encoding="utf-8"
        )
    )
    reviewed = {((row["name_en"],), (row["name_ar"],)) for row in gazetteer}
    assert {words for key, words in named.items() if key != "here"} == reviewed


def test_no_price_follows_a_question_about_travel_or_presence() -> None:
    """A price is no answer to a journey; the places near the spot come first."""
    loaded = _load()(SHIPPED)
    assert not isinstance(loaded, Refusal)
    rows = {row.question_key: row for row in loaded.questions}
    asked = ("people_by_hour", "reach_drive", "route_time", "trips_by_origin")
    for key in asked:
        assert rows[key].next_keys[0] == "places_nearby", key
        assert not {"land_prices", "sale_prices", "rents"} & {*rows[key].next_keys}, key
    assert len({rows[key].read for key in asked}) == len(asked)


def test_active_licences_and_issued_or_cancelled_ones_are_two_questions() -> None:
    """The served count is of active licences, so its question names those alone."""
    loaded = _load()(SHIPPED)
    assert not isinstance(loaded, Refusal)
    rows = {row.question_key: row for row in loaded.questions}
    active, moved = rows["licences"], rows["licences_issued_cancelled"]
    assert active.text_en == (
        "How many active licences does a trade have in each municipality?"
    )
    assert active.text_ar == "كم رخصة سارية للنشاط في كل بلدية؟"
    assert moved.text_en == ("How many licences were issued or cancelled in my sector?")
    assert moved.text_ar == "كم رخصة صدرت أو أُلغيت في مجال عملي؟"


def test_every_question_of_the_opening_is_served_today() -> None:
    """A question on the first screen opens an answer, never a missing one."""
    loaded = _load()(SHIPPED)
    assert not isinstance(loaded, Refusal)
    rows = {row.question_key: row for row in loaded.questions}
    assert [(row.group, row.question_key) for row in loaded.openings] == [
        ("factory", "electricity_growth"),
        ("hotels", "planned_rail"),
        ("shop", "land_prices"),
        ("selling", "foreign_projects"),
    ]
    assert all(rows[row.question_key].state == "served" for row in loaded.openings)


def _opening(**overrides: object) -> dict[str, object]:
    row: dict[str, object] = {
        "group": "shop",
        "question_key": "land_prices",
        "text_en": "Land for a shop. What does it cost?",
        "text_ar": "أبحث عن أرض لمتجر. كم سعرها؟",
    }
    row.update(overrides)
    return row


@pytest.mark.parametrize(
    ("rows", "code"),
    [
        ([_opening(question_key="growth_signals")], "OPENING_UNSERVED"),
        ([_opening(question_key="elsewhere")], "OPENING_UNSERVED"),
        ([_opening(group="somebody")], "UNKNOWN_GROUP"),
        ([_opening(), _opening()], "DUPLICATE_KEY"),
        ([_opening(text_ar="")], "MISSING_LANGUAGE"),
        ([_opening(text_en="Land for 3 shops")], "TEMPLATE_NUMERAL"),
        ([_opening(note="x")], "UNKNOWN_PROPERTY"),
        ({}, "NOT_MAPPING"),
    ],
)
def test_an_opening_outside_the_rule_is_refused(
    tmp_path: Path, rows: object, code: str
) -> None:
    _refuse(_write(tmp_path, _document(openings=rows)), code)


def test_a_lawful_opening_loads(tmp_path: Path) -> None:
    loaded = _load()(_write(tmp_path, _document(openings=[_opening()])))
    assert not isinstance(loaded, Refusal)
    assert [row.question_key for row in loaded.openings] == ["land_prices"]


def test_no_sentence_says_that_no_source_is_known() -> None:
    """What the page lacks today may still have a source."""
    loaded = _load()(SHIPPED)
    assert not isinstance(loaded, Refusal)
    for key, item in loaded.sentences.items():
        assert "source" not in item.sentence_en, key
        assert "مصدر" not in item.sentence_ar, key


def test_catalogue_version_and_first_export_stay_at_the_base() -> None:
    assert FILE_NAMES == (
        "claims.yaml",
        "components.yaml",
        "fragments.yaml",
        "questions.yaml",
    )
    assert catalogue_version(SHIPPED) == BASE_VERSION
    digest = hashlib.sha256(GENERATED.read_bytes()).hexdigest()
    assert digest == BASE_GENERATED


def test_unknown_property_is_refused(tmp_path: Path) -> None:
    document = _document()
    document["extra"] = True
    _refuse(_write(tmp_path, document), "UNKNOWN_PROPERTY")


def test_missing_property_is_refused(tmp_path: Path) -> None:
    document = _document()
    del document["questions"]
    _refuse(_write(tmp_path, document), "MISSING_PROPERTY")


def test_second_row_of_a_key_is_refused(tmp_path: Path) -> None:
    _refuse(
        _write(tmp_path, _document(_row(), _row(), _health(), _pending())),
        "DUPLICATE_KEY",
    )


def test_unknown_state_is_refused(tmp_path: Path) -> None:
    _refuse(
        _write(tmp_path, _document(_row(state="later"), _health(), _pending())),
        "UNKNOWN_STATE",
    )


def test_unknown_view_is_refused(tmp_path: Path) -> None:
    _refuse(
        _write(tmp_path, _document(_row(view="sky"), _health(), _pending())),
        "UNKNOWN_VIEW",
    )


def test_unknown_part_is_refused(tmp_path: Path) -> None:
    _refuse(
        _write(tmp_path, _document(_row(part="chart"), _health(), _pending())),
        "UNKNOWN_PART",
    )


def test_unknown_need_is_refused(tmp_path: Path) -> None:
    _refuse(
        _write(tmp_path, _document(_row(needs=["weather"]), _health(), _pending())),
        "UNKNOWN_NEED",
    )


def test_unknown_read_is_refused(tmp_path: Path) -> None:
    _refuse(
        _write(tmp_path, _document(_pending(read="invented_read"), _row(), _health())),
        "UNKNOWN_READ",
    )


def test_layer_outside_the_closed_set_is_refused(tmp_path: Path) -> None:
    _refuse(
        _write(
            tmp_path, _document(_row(read="layer:not_a_layer"), _health(), _pending())
        ),
        "UNKNOWN_LAYER",
    )


def test_served_row_whose_read_is_no_layer_is_refused(tmp_path: Path) -> None:
    _refuse(
        _write(tmp_path, _document(_row(read="not_connected"), _health(), _pending())),
        "SERVED_READ",
    )


def test_a_tool_outside_the_closed_set_is_refused(tmp_path: Path) -> None:
    _refuse(
        _write(
            tmp_path, _document(_row(read="tool:not_a_tool"), _health(), _pending())
        ),
        "UNKNOWN_READ",
    )


def test_a_question_of_a_tool_that_is_not_served_is_refused(tmp_path: Path) -> None:
    _refuse(
        _write(
            tmp_path, _document(_row(), _health(), _pending(read="tool:hotel_sheet"))
        ),
        "SERVED_READ",
    )


def test_unserved_row_without_a_served_next_key_is_refused(tmp_path: Path) -> None:
    pending = _pending(next_keys=["places_nearby"])
    other = _pending(
        question_key="places_nearby",
        view="ring",
        part="list",
        next_keys=["growth_signals"],
        text_en="Which places sit nearby?",
        text_ar="ما الأماكن القريبة؟",
        wordings_en=["places nearby"],
        wordings_ar=["أماكن قريبة"],
    )
    _refuse(
        _write(tmp_path, _document(_row(), _health(), pending, other)), "NEXT_UNSERVED"
    )


def test_unknown_next_key_is_refused(tmp_path: Path) -> None:
    _refuse(
        _write(
            tmp_path, _document(_row(next_keys=["missing_key"]), _health(), _pending())
        ),
        "UNKNOWN_NEXT",
    )


def test_next_key_that_is_the_row_itself_is_refused(tmp_path: Path) -> None:
    _refuse(
        _write(
            tmp_path, _document(_row(next_keys=["land_prices"]), _health(), _pending())
        ),
        "NEXT_SELF",
    )


def test_read_without_its_sentence_is_refused(tmp_path: Path) -> None:
    document = _document()
    document["sentences"] = {}
    _refuse(_write(tmp_path, document), "READ_SENTENCE")


def test_missing_language_is_refused(tmp_path: Path) -> None:
    _refuse(
        _write(tmp_path, _document(_row(text_ar=""), _health(), _pending())),
        "MISSING_LANGUAGE",
    )


def test_numeral_in_an_english_text_is_refused(tmp_path: Path) -> None:
    _refuse(
        _write(
            tmp_path,
            _document(
                _row(text_en="What is the land price in 2020?"), _health(), _pending()
            ),
        ),
        "TEMPLATE_NUMERAL",
    )


def test_numeral_in_an_arabic_text_is_refused(tmp_path: Path) -> None:
    _refuse(
        _write(
            tmp_path,
            _document(_row(text_ar="ما سعر الأرض في ٢٠٢٠؟"), _health(), _pending()),
        ),
        "TEMPLATE_NUMERAL",
    )


def test_wording_over_five_words_is_refused(tmp_path: Path) -> None:
    _refuse(
        _write(
            tmp_path,
            _document(
                _row(wordings_en=["what is the land price here today"]),
                _health(),
                _pending(),
            ),
        ),
        "WORDING_LENGTH",
    )


def test_wording_shared_by_two_keys_is_refused(tmp_path: Path) -> None:
    _refuse(
        _write(
            tmp_path,
            _document(
                _row(wordings_en=["shared wording"]),
                _health(),
                _pending(wordings_en=["shared wording"]),
            ),
        ),
        "WORDING_SHARED",
    )


def test_wording_shared_by_two_values_is_refused(tmp_path: Path) -> None:
    document = _document()
    values = document["values"]
    assert isinstance(values, dict)
    business = values["business"]
    assert isinstance(business, dict)
    business["hotel"] = {"words_en": ["cafe"], "words_ar": ["فندق"]}
    _refuse(_write(tmp_path, document), "WORDING_SHARED")


def test_a_small_valid_list_loads(tmp_path: Path) -> None:
    loaded = _load()(_write(tmp_path, _document()))
    assert not isinstance(loaded, Refusal)
    assert tuple(row.question_key for row in loaded.questions) == (
        "land_prices",
        "health_centres",
        "growth_signals",
    )
