"""Closed vocabularies and thresholds copied from the pack, not tuned."""

import re
from decimal import Decimal
from enum import IntEnum

# Document 03 section 4. Body length by synthetic kind.
BODY_LENGTH = {"E": 6, "L": 6, "G": 6, "P": 8, "F": 8}
CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
LETTER_MINIMUM = 2
DIGIT_RUN_MAXIMUM = 4

# Document 03 DAT-60 and SYN-57. The feed floor of the count tables.
# TST-32 says "active parameter set". Set B's 30 is applied by the privacy
# engine to released values (document 06, mobility feed row; PRV-134), not here.
PANEL_MINIMUM = 20

# Document 03 DAT-10. A feed fails when quarantined rows exceed this share.
QUARANTINE_LIMIT = Decimal("0.01")

# Document 03 section 5 boundaries, transcribed from that section.
# Publisher named there: Qatar Open Data Portal. Dataset named there:
# "Average Monthly Wage (Q.R.) for Workers in Private Sector in Qatar".
# Licence named there: CC BY. Retrieval date named there: 2026-11-11.
# This task does not claim the registry fetch of wage_bands_priv passed.
WAGE_FLOOR = 1000
FULL_MONTH_DAYS = 20
WAGE_TOTAL_TOLERANCE = Decimal("1")

# Document 03 DAT-24, DAT-34, DAT-47, DAT-54. Proposed acceptance thresholds.
ADDRESS_RESOLVED_MINIMUM = Decimal("0.98")
OCCUPATION_NULL_MAXIMUM = Decimal("0.05")
BASIC_BELOW_FLOOR_MAXIMUM = Decimal("0.01")
RESIDENCE_RESOLVED_MINIMUM = Decimal("0.97")
UNKNOWN_HOUSING_MAXIMUM = Decimal("0.02")

# Document 03 section 6.1, the May 2025 extract figures stated there.
ACTIVITY_TOTAL = 249622
ACTIVITY_BUCKETS = (
    ("isic_seven", 211277, Decimal("84.6"), 2035),
    ("other_seven", 11276, Decimal("4.5"), 1363),
    ("legacy_six", 26844, Decimal("10.8"), 1336),
    ("other_length", 225, Decimal("0.1"), 21),
)
MISLEADING_LEGACY_CODES = 138
MISLEADING_LEGACY_ACTIVITIES = 3163
LEGACY_SPARE_PARTS_CODE = "561000"

PRESENCE_SEGMENTS = ("resident", "worker", "visitor")
EVENT_DAY_TYPES = frozenset({"national_day", "ramadan_day", "match_day"})
ORDINARY_DAY_TYPES = frozenset({"weekday", "friday", "saturday"})

# Movement-only nationality token. Decision 0023 item 16 and DAT-169.
INTERNATIONAL_VISITORS = "international_visitors"

# Exact public-card row identity; kept separate from ordinary number normalisation.
ROW_KEY = re.compile(r"ROW-[a-p]{20}\Z")

PLACEHOLDERS = frozenset(
    {"", "0", "-", "—", "N/A", "NA", "NULL", "NONE", "UNKNOWN", "TBD"}
)

IDENTIFIER_COLUMNS = {
    "legal_entity_id": "L",
    "group_id": "G",
    "establishment_id": "E",
    "employer_establishment_id": "E",
    "person_id": "P",
    "file_id": "F",
}

# DAT-02. The fixed reason of the count of repaired identifier spellings, one for
# each table that holds an identifier. A count that is no refusal.
SPELLING_REPAIRED_REASONS = {
    "legal_entity": "SPELLING_REPAIRED_LEGAL_ENTITY",
    "establishment": "SPELLING_REPAIRED_ESTABLISHMENT",
    "establishment_activity": "SPELLING_REPAIRED_ESTABLISHMENT_ACTIVITY",
    "employment_spell": "SPELLING_REPAIRED_EMPLOYMENT_SPELL",
    "salary_file": "SPELLING_REPAIRED_SALARY_FILE",
    "salary_record": "SPELLING_REPAIRED_SALARY_RECORD",
    "residence": "SPELLING_REPAIRED_RESIDENCE",
}
# DAT-31. The reason of the count of titles that no reviewed list holds.
TITLE_NOT_LISTED = "TITLE_NOT_LISTED"
# The counts that say nothing about acceptance: one of them never costs a feed its report.
COUNT_REASONS = frozenset({*SPELLING_REPAIRED_REASONS.values(), TITLE_NOT_LISTED})

CONTRACT_TABLES = {
    "business_register.v1": ("legal_entity", "establishment", "establishment_activity"),
    "employment.v1": ("employment_spell",),
    "wages.v1": ("salary_file", "salary_record"),
    "residence.v1": ("residence",),
    "mobility.v1": (
        "presence_hourly",
        "od_hourly",
        "presence_split_hourly",
        "od_split_hourly",
    ),
}

# A table's report ordinal is always its position in its own contract.
TABLE_ORDINALS = {
    name: index
    for tables in CONTRACT_TABLES.values()
    for index, name in enumerate(tables)
}


PERIOD_FIELDS = {
    "legal_entity": ("as_of_date",),
    "establishment": ("as_of_date",),
    "establishment_activity": ("as_of_date",),
    "employment_spell": ("reference_month",),
    "salary_file": ("salary_month",),
    "salary_record": (),
    "residence": ("as_of_date",),
    "presence_hourly": ("observation_start", "observation_end"),
    "od_hourly": ("observation_start", "observation_end"),
    "presence_split_hourly": ("observation_start", "observation_end"),
    "od_split_hourly": ("observation_start", "observation_end"),
}

# Document 03 section 6: a feed holds one snapshot or record for every month of
# its reference period. The wage feed covers its months through coverage.json.
PERIOD_MONTH_CONTRACTS = frozenset(
    {"business_register.v1", "employment.v1", "residence.v1"}
)
# A column that came into a contract after its first version on main, by the name of
# its schema (DAT-120). A file from before it has no such column and stays valid.
ADDED_COLUMN = {
    "urn:eii:contract:business_register.v1:establishment_activity": "activity_basis",
}
AS_OF_DATE_CONTRACTS = frozenset({"business_register.v1", "residence.v1"})

# Document 03 section 6 table grains. One row per key; a repeated key is a
# duplicate row at the declared grain.
GRAIN_KEYS = {
    "legal_entity": ("legal_entity_id", "as_of_date"),
    "establishment": ("establishment_id", "as_of_date"),
    "establishment_activity": (
        "establishment_id",
        "as_of_date",
        "activity_code",
        "activity_text",
    ),
    "presence_hourly": (
        "observation_start",
        "observation_end",
        "cell",
        "day_type",
        "summer",
        "hour",
        "segment",
    ),
    "od_hourly": (
        "observation_start",
        "observation_end",
        "origin_cell",
        "destination_cell",
        "day_type",
        "summer",
        "hour",
    ),
    "presence_split_hourly": (
        "observation_start",
        "observation_end",
        "cell",
        "day_type",
        "summer",
        "hour",
        "split_kind",
        "split_value",
    ),
    "od_split_hourly": (
        "observation_start",
        "observation_end",
        "origin_cell",
        "destination_cell",
        "day_type",
        "summer",
        "hour",
        "split_kind",
        "split_value",
    ),
}
MOBILITY_GRAIN_TABLES = frozenset(
    {
        "presence_hourly",
        "od_hourly",
        "presence_split_hourly",
        "od_split_hourly",
    }
)

# DAT-141. Underscore-separated name parts, plus the exact column names.
SEX_GENDER_COLUMNS = frozenset(
    {
        "sex",
        "gender",
        "age",
        "nationality",
        "citizenship",
        "ethnicity",
        "religion",
        "language",
    }
)
ATTRIBUTE_SEX = frozenset({"sex", "gender", "age"})
ATTRIBUTE_NATIONALITY = SEX_GENDER_COLUMNS - ATTRIBUTE_SEX
PERSON_CONTRACTS = frozenset(
    {"business_register.v1", "employment.v1", "wages.v1", "residence.v1"}
)
ATTRIBUTE_EXCEPTIONS = frozenset(
    {
        ("employment_spell", "nationality_group"),
        ("employment_spell", "gender"),
        ("establishment", "establishment_nationality"),
    }
)

# DAT-169. One configuration value for the bands, each list admitting other.
AGE_BANDS = frozenset({"15-24", "25-34", "35-44", "45-54", "55-64", "65+", "other"})
GENDER_VALUES = frozenset({"male", "female", "other"})
SPLIT_KIND_VALUES = frozenset({"age_band", "gender", "nationality_group"})

# The one synthetic-adapter spelling the suite compares exactly (DAT-09, DAT-33).
SYNTHETIC_ADAPTER = "synthetic"
WAGE_DENY_COLUMNS = frozenset(
    {
        "worker_name",
        "worker_bank",
        "worker_account",
        "payer_establishment",
        "payer_identifier",
        "payer_bank",
        "payer_account",
        "notes",
        "reserved",
        "reserved_1",
        "reserved_2",
    }
)
RESIDENCE_DENY_COLUMNS = frozenset(
    {
        "address",
        "street",
        "building",
        "building_name",
        "unit",
        "latitude",
        "longitude",
        "lon",
        "lat",
        "coordinate",
    }
)
MOBILITY_DENY_COLUMNS = frozenset(
    {
        "device_id",
        "person_id",
        "trip_id",
        "sequence",
        "purpose",
        "trip_purpose",
    }
)
WORKSITE_COLUMNS = frozenset({"worksite", "worksite_cell", "worksite_id"})

# Document 03 DAT-130, the closed suppression-reason set.
SUPPRESSION_CODES = frozenset(
    {
        "SNAPPED_TO_WHOLE_UNITS",
        "PART_OF_AREA_POOLED",
        "BANDS_MERGED",
        "DEPLOYED_ELSEWHERE_NOT_MAPPED",
        "CARRIED_FORWARD",
        "POOLED_IN_REMAINDER",
        "REMAINDER_FAILED",
        "FAILED_THIS_PERIOD",
        "DETAIL_NEEDS_LARGER_GROUP",
        "SPLIT_NOT_PUBLISHABLE",
        "BANDS_NOT_SHARED",
        "BELOW_PANEL_MINIMUM",
        "NOT_MEASURED",
        "OUTSIDE_FRAME",
        "NO_FIRM_OR_PERSON_FACTS",
        "DIMENSION_NOT_OFFERED",
        "AREA_TYPE_NOT_OFFERED",
        "NO_TIME_SERIES",
        "EGRESS_BLOCKED",
        "BELOW_MIN_EARNERS",
        "BELOW_MIN_EMPLOYER_GROUPS",
        "EMPLOYER_DOMINANCE",
        "TOP_TWO_DOMINANCE",
        "PERSON_CONCENTRATION",
        "BAND_TOO_SMALL",
    }
)

PARAMETER_SET_RULES = frozenset(
    {
        "min_earners_count",
        "min_groups_count",
        "min_earners_money",
        "min_earners_quartile",
        "max_group_share",
        "max_top2_share",
        "max_person_share",
        "min_band_cell",
        "round_count",
        "round_money",
        "min_earners_trend",
        "min_panel_devices",
        "round_movement",
        "audit_headcount_width",
        "audit_wage_relative_width",
        "money_delta",
    }
)
SHARED_RULES = frozenset(
    {
        "export_parameter_set",
        "window_months",
        "min_full_month_days",
        "situation_windows",
        "feasibility_tolerance",
        "integrality_tolerance",
        "optimality_tolerance",
        "outward_bound",
    }
)
SITUATION_KEYS = frozenset(
    {"weekday_lunch", "weekday_evening", "friday_evening", "ramadan_iftar"}
)

REGISTRATION_TABLES = frozenset(
    {"register_company_list", "pub_register_company", "pub_register_snapshot"}
)
PUBLIC_SPLIT_TABLES = frozenset(
    {
        "pub_wage_table",
        "pub_labour_sex_municipality",
        "pub_population_age_sex",
        "pub_active_sex_age",
        "pub_active_nationality_occupation",
        "pub_compensation_nationality",
        "pub_students",
        "pub_visitor_markets",
        "pub_pop_agesex_grid",
    }
)
MOVEMENT_RELEASE_TABLES = frozenset({"presence_split", "flow_split"})
FORBIDDEN_RELEASE_COLUMNS = frozenset(
    {"person_id", "establishment_id", "legal_entity_id", "group_id", "file_id"}
)
SYNTHETIC_PREFIXES = ("SYN-E-", "SYN-L-", "SYN-G-", "SYN-P-", "SYN-F-")
# Decision 0137: invented zone, street and building tokens of a home address.
ADDRESS_TOKEN_PREFIXES = ("INVZ-", "INVS-", "INVB-")

# Document 03 section 7.2. A release table outside this set is unknown.
RELEASE_CATALOGUE = frozenset(
    {
        "grid_cell",
        "release_unit",
        "unit_member",
        "zone",
        "district",
        "municipality",
        "gazetteer",
        "road_link",
        "resident_pay",
        "worker_pay",
        "home_area_share",
        "outlet_register",
        "occupation_pay",
        "register_company_list",
        "month_change",
        "presence_count",
        "flow_hourly",
        "presence_split",
        "flow_split",
        "traffic_hourly",
        "access_score",
        "pub_licence_active",
        "pub_licence_cancelled",
        "pub_licence_issued",
        "pub_zone_utility",
        "pub_transit_monthly",
        "pub_sector_accounts",
        "pub_wage_table",
        "pub_customs_import",
        "pub_property_sale",
        "pub_census_zone",
        "pub_population_municipality",
        "pub_census_national",
        "pub_census_district",
        "pub_census_night_people",
        "pub_place",
        "pub_place_verification",
        "pub_register_company",
        "pub_register_snapshot",
        "pub_hotel_monthly",
        "pub_price_index",
        "pub_property_resi",
        "pub_property_quarter",
        "pub_land_price",
        "pub_bank_credit",
        "pub_rail_plan",
        "pub_accident_zone",
        "pub_health_centre",
        "pub_zoning",
        "pub_address_point",
        "pub_parcel",
        "pub_poi_comm",
        "pub_tender",
        "pub_district_cooling",
        "pub_completions_ext",
        "pub_coverage_ext",
        "pub_fdi_stats",
        "pub_hotel_ext",
        "pub_jobseekers",
        "pub_price_ext",
        "pub_survey_ext",
        "pub_talent_ext",
        "pub_trade_ext",
        "pub_utilities_ext",
        "pub_venue_visits",
        "pub_building_permits",
        "pub_establishment_size",
        "pub_manufacturing",
        "pub_trade_wr",
        "pub_population_age",
        "pub_hotels_municipality",
        "pub_trade_logistics",
        "pub_census_2015_municipality",
        "pub_labour_sex_municipality",
        "pub_population_age_sex",
        "pub_active_sex_age",
        "pub_active_nationality_occupation",
        "pub_compensation_nationality",
        "pub_students",
        "pub_visitor_markets",
        "fdi_projects",
        "pub_investqa_record",
        "pub_investqa_page",
        "pub_dated_event",
        "zone_type",
        "access_score_grid",
        "pub_venue_busyness",
        "pub_night_lights",
        "pub_place_fsq",
        "pub_comtrade_trade",
        "pub_baci_trade",
        "pub_baci_country",
        "pub_baci_product",
        "pub_gravity_bilateral",
        "pub_gravity_country",
        "pub_atlas_country_product_year",
        "pub_atlas_country_partner_product_year",
        "pub_atlas_cpy_country",
        "pub_atlas_cpy_product",
        "pub_atlas_cppy_country",
        "pub_atlas_cppy_product",
        "pub_wdi_benchmark",
        "pub_unctad_fdi_benchmark",
        "pub_weo_benchmark",
        "pub_ilostat_benchmark",
        "pub_pop_agesex_grid",
        "graph_node",
        "graph_edge",
        "fact_lineage",
        "source_registry",
        "rules_version",
        "suppression_reason",
        "survival_report",
    }
)
FRAME_TABLES = frozenset(
    {
        "grid_cell",
        "release_unit",
        "unit_member",
        "zone",
        "district",
        "municipality",
        "gazetteer",
        "road_link",
    }
)
CONTROL_TABLES = frozenset({"rules_version", "suppression_reason", "survival_report"})


class Step(IntEnum):
    """Report order: feed stages, each contract's walks, then row markers.

    SEMANTICS uses table ordinals twice: columns/rows at twice the ordinal,
    then grain at the next ordinal. Every other stage uses the contract ordinal.
    Rule walks include preparatory passes and the questions known only at end.
    """

    MANIFEST = 0
    FILE_LIST = 1
    FILES = 2
    EXTRA_FILES = 3
    COVERAGE = 4
    CATALOGUE = 5
    REGISTER_NUMBERS = 6
    SEMANTICS = 7
    PERIODS = 8
    PERIODS_END = 9

    REGISTER_REGISTRATION_ROWS = 100
    REGISTER_REGISTRATION_GROUPS = 101
    REGISTER_LINK_ENTITIES = 102
    REGISTER_LINK_ESTABLISHMENTS = 103
    REGISTER_LINK_GROUP_ENTITIES = 104
    REGISTER_LINK_GROUP_ESTABLISHMENTS = 105
    REGISTER_LINK_GROUPS = 106
    REGISTER_ACTIVITY_MAP = 107
    REGISTER_ACTIVITY_ROWS = 108
    REGISTER_ACTIVITY_ESTABLISHMENTS = 109
    REGISTER_ACTIVITY_SEEN = 110
    REGISTER_ACTIVITY_PRIMARY = 111
    REGISTER_ACTIVITY_ORPHANS = 112
    REGISTER_ACTIVITY_ALONE = 113
    REGISTER_CELL_ROWS = 114
    REGISTER_QUALITY_ACTIVE = 115
    REGISTER_QUALITY_RESOLVED = 116
    REGISTER_QUALITY_END = 117
    REGISTER_NATIONALITY_ROWS = 118
    REGISTER_NATIONALITY_VISITORS = 119
    REGISTER_NATIONALITY_PRESENT = 120
    REGISTER_NATIONALITY_LIST = 121
    REGISTER_NATIONALITY_ALLOWED = 122

    EMPLOYMENT_SECTOR = 200
    EMPLOYMENT_ESTABLISHMENTS = 201
    EMPLOYMENT_DATES = 202
    EMPLOYMENT_REGISTER_CHECK = 203
    EMPLOYMENT_REGISTER_ROWS = 204
    EMPLOYMENT_OCCUPATION_MAP = 205
    EMPLOYMENT_OCCUPATION_ROWS = 206
    EMPLOYMENT_OCCUPATION_TARGETS = 207
    EMPLOYMENT_OCCUPATION_PENDING = 208
    EMPLOYMENT_OCCUPATION_RELEASE = 209
    EMPLOYMENT_NATIONALITY_VISITORS = 210
    EMPLOYMENT_NATIONALITY_LIST = 211
    EMPLOYMENT_NATIONALITY_ROWS = 212
    EMPLOYMENT_QUALITY_ROWS = 213
    EMPLOYMENT_QUALITY_END = 214
    EMPLOYMENT_GENDER_STATUS = 215
    EMPLOYMENT_GENDER_ROWS = 216

    WAGES_FILE_IDENTITIES = 300
    WAGES_FILE_DUPLICATES = 301
    WAGES_FILE_RECORDS = 302
    WAGES_FILE_SUMS = 303
    WAGES_FILE_TOTALS = 304
    WAGES_RECORD_ROWS = 305
    WAGES_RECORD_SHARE = 306
    WAGES_BANDS = 307
    WAGES_REGISTER_CHECK = 308
    WAGES_REGISTER_ROWS = 309
    WAGES_WINDOW = 310
    WAGES_COVERED_PERIOD = 311
    WAGES_COVERED_ROWS = 312
    WAGES_NORMALISATION = 313

    RESIDENCE_ROWS = 400
    RESIDENCE_RESOLVED = 401
    RESIDENCE_UNKNOWN = 402
    RESIDENCE_RESOLVED_SHARE = 403
    RESIDENCE_UNKNOWN_SHARE = 404

    MOBILITY_PRESENCE_ROWS = 500
    MOBILITY_PRESENCE_GROUPS = 501
    MOBILITY_FLOW_ROWS = 502
    MOBILITY_FLOW_GROUPS = 503
    MOBILITY_CELL_PRESENCE = 504
    MOBILITY_CELL_FLOW = 505
    MOBILITY_CELL_CHECK = 506
    MOBILITY_CELL_DETAILS = 507
    MOBILITY_WINDOW_ROWS = 508
    MOBILITY_WINDOW_END = 509
    MOBILITY_RANGE_PRESENCE = 510
    MOBILITY_RANGE_FLOW = 511
    MOBILITY_PRESENCE_SPLIT_ROWS = 512
    MOBILITY_PRESENCE_SPLIT_LIST = 513
    MOBILITY_PRESENCE_SPLIT_TOTALS = 514
    MOBILITY_FLOW_SPLIT_ROWS = 515
    MOBILITY_FLOW_SPLIT_LIST = 516
    MOBILITY_FLOW_SPLIT_TOTALS = 517

    MARKERS = 600
    QUARANTINE = 601
