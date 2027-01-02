from fractions import Fraction

# Decision 0241 item 3: group sums may differ by at most two percent of the whole.
GROUP_FIT_MAX_TOLERANCE = Fraction(1, 50)
# SYN-74: version of the independent Part A streams.
PART_A_VERSION = "december.v1"
# SYN-12 and SYN-74: December 2025 stock month, used to mark a later issue date.
STOCK_YEAR = 2025
STOCK_MONTH = 12
# Document 05 section 9 F16: two central observations define an even median.
MEDIAN_DIVISOR = 2
# Decision 0219 items 2 and 3: percentage points to dimensionless housing share.
HOUSING_POINTS_SCALE = 100
# ISIC Rev.4: a division is two digits; a class is four digits.
ISIC_DIVISION_LENGTH = 2
ISIC_CLASS_LENGTH = 4
# S4-T02: a whole number of the first table has at most this many digits.
WHOLE_NUMBER_DIGITS = 18
# S4-T02: an amount has at most this many digits before the decimal point.
AMOUNT_INTEGER_DIGITS = 18
# S4-T02: an amount has at most this many digits after the decimal point.
AMOUNT_FRACTION_DIGITS = 6
# Document 03 section 6.4 residence_cell: a signed int64 has at most this many digits.
CELL_TEXT_DIGITS = 19
FIELD_PAIR = 2  # the name and the value of one further column
# SHA-256 written as small hexadecimal digits.
SHA256_HEX_LENGTH = 64
# Declared further-table file names: one leading character plus this many more.
FILE_STEM_MAX = 40
# SYN-12 and SYN-74: December 2025 stock period.
STOCK_PERIOD = f"{STOCK_YEAR}-{STOCK_MONTH:02d}"
STOCK_DATE = f"{STOCK_PERIOD}-31"
# SYN-74: the twenty-four monthly stocks and the bounded redraw of one month.
WINDOW_MONTHS = 24
MONTH_ATTEMPTS = 100
MONTHS_PER_YEAR = 12
FIRST_GENERATED_MONTH = 2
HALVING_DIVISOR = 2
# S4-T02: a January without a proved limit is looked for in windows, each this
# many times as wide as the one before.
JANUARY_WINDOW_GROWTH = 2
# SYN-46: the first of the extended Arabic-Indic digits in Unicode.
EXTENDED_ARABIC_INDIC_FIRST = 0x06F0
# Decision 0051 item 2: complete-stock headcount boundaries for spread groups.
PAY_SMALL_MIN = 10
# Decision 0051 item 2: medium employers start at this employee count.
PAY_MEDIUM_MIN = 50
# Decision 0051 item 2: large employers start at this employee count.
PAY_LARGE_MIN = 100
# Document 03 section 6.3 salary_record: decimal money has two fractional digits.
PAY_CENTS_PER_QAR = 100
# SHA-256 digest space: a month draw is the digest as a whole number over 2^256.
DIGEST_SPACE = 2**256
# Document 03 section 6.3 salary_record: decimal(18,2) bound in integer cents.
PAY_CENTS_LIMIT = 10**18
# Document 03 section 4.2 pub_property_sale: decimal(12,2) bound in integer cents.
PRICE_CENTS_LIMIT = 10**12
# Document 03 section 2 types: a stored whole number or cell is a 64-bit integer.
STORED_WHOLE_LIMIT = 2**63
# Decision 0051 item 2: the four complete-stock spread size classes.
PAY_SIZE_CLASSES = frozenset({"micro", "small", "medium", "large"})
# Decision 0051 items 2 and 3: percentile labels use the p10-to-p90 endpoints.
PAY_LOWER_PERCENTILE = "p10"
# Decision 0051 items 2 and 3: upper declared spread endpoint.
PAY_UPPER_PERCENTILE = "p90"
# ASSUMPTION: percentile integers express hundredths of the unit rank interval.
PAY_PERCENTILE_SCALE = 100
# SYN-12: first year of the wage window.
WAGE_FIRST_YEAR = 2024
# Document 05 wage.heap_at_minimum: basics below this QAR amount may heap.
WAGE_HEAP_BELOW = 1300
# Document 05 wage.heap_at_minimum: a drawn heap sets basic to this QAR amount.
WAGE_HEAP_AMOUNT = 1000
# No rule and no plan gives this number; it is the default precision of
# Python's decimal module, written down as a fixed value so that the context
# of a caller moves no cent.
WAGE_LEVEL_PRECISION = 28
# S4-T05: nested repositories are judged to this depth; a deeper one is refused.
NESTED_REPOSITORY_LIMIT = 8
# S4-T05 / SYN-37: all four reviewed showcase areas, at either frame resolution.
OPEN_GROUND_LANDMARKS = tuple(f"landmark:{i}" for i in range(4))
OPEN_GROUND_RESOLUTIONS = frozenset({8, 9})
# SYN-37: spherical outline distance in metres; conservative uncertainty cap.
OPEN_GROUND_DISTANCE_M = 1000
OPEN_GROUND_ERROR_M = 0.5
# Floating-point cushion in metres, included in the conservative error cap.
OPEN_GROUND_ROUNDOFF_M = 0.000001
# SYN-45: common size, median separation and low-pay share separation.
OPEN_PAIR_MIN_PEOPLE = 1000
OPEN_PAIR_MEDIAN_DIVISOR = 4
OPEN_PAIR_SHARE_DIVISOR = 5
OPEN_PAIR_AMOUNT_PLACES = 2
# AGENTS.md rule 9: a bare digit run of exactly eight or
# eleven digits imitates a real identifier and is refused (residence swap test).
BARE_EIGHT_LENGTH = 8
BARE_ELEVEN_LENGTH = 11
# ASSUMPTION: no residence volume envelope is declared in docs/03 section 6.4.
# This bound is the invented fixture's own ceiling, not a population figure.
FIXTURE_VOLUME_ENVELOPE = 4

# S4-T05 unsigned input record: a named value and an opened file are pairs, and a
# file place has a root and at least one part below it.
RECORD_PAIR = 2
RECORD_FILE_PLACE_PARTS = 2

# S4-T12 structural arithmetic and accepted fit rules; no input cell values.
# Decision 0062 binding condition 5: pairs, half ranks and percentage conversion.

FIT_PAIR = 2
FIT_HALF = Fraction(1, FIT_PAIR)
FIT_PERCENT_SCALE = 100
# Decision 0062 rule B: fixed fit-wide alpha, divided equally over two tails.
FIT_ALPHA_DENOMINATOR = 20
# Decision 0062 values 7 and 8: the source-row minimum of the LOO method.
FIT_MIN_SHAPE_ROWS = 3
# Decision 0062 value 1: source classes, coverage floor and fixed point band.
FIT_PUBLIC_CLASS_COUNT = 7
FIT_SIZE_FLOOR = 1000
FIT_SIZE_POINTS = 2
# Document 05 F12 and SYN-28: the original occupation groups, without unmapped.
FIT_OCCUPATION_GROUPS = 9
# Document 05 F7/F8, F11, F13 and F15; decision 0062 values 5 and 6.
FIT_ZONE_SHARE_BAND = Fraction(2, FIT_PERCENT_SCALE)
FIT_MEAN_BAND = Fraction(1, 10)
FIT_RESTAURANT_BAND = Fraction(15, FIT_PERCENT_SCALE)
FIT_F15_BAND = Fraction(1, 10)
# Document 05 section 16: unchanged hold-out limits, independent of fit K.
FIT_H1_THRESHOLD = Fraction(8, 10)
FIT_H2_THRESHOLD = Fraction(6, 10)
FIT_H3_BAND = Fraction(3, 10)
# Decision 0050 items 1 to 3: unchanged residence-quality limits.
FIT_RESOLVED_MIN = Fraction(97, FIT_PERCENT_SCALE)
FIT_UNKNOWN_LIMIT = Fraction(2, FIT_PERCENT_SCALE)

# Decision 0137: three invented reference points for each base cell.
HOMES_ADDRESS_POINTS = 3
# Decision 0137: six capital letters after each invented address prefix.
HOMES_TOKEN_LETTERS = 6
# Halfway from a fine-part centre to one of its corners uses two equal parts.
HOMES_HALFWAY_PARTS = 2
# Result 5: a colliding invented token is drawn again this many times, then refused.
HOMES_TOKEN_REDRAW_LIMIT = 64
# The number of a map version, after its closed prefix, has at most three digits.
HOMES_RECEIPT_VERSION_DIGITS = 3
# Document 03, section 1.1: a stored base cell has one of these two resolutions.
HOMES_CELL_RESOLUTIONS = frozenset({8, 9})

# S4-T05 trace of opened files: proposed ceilings, in bytes, of one handed trace
# and of one line in it. A larger one is refused and never cut.
TRACE_MAX_BYTES = 16 * 1024 * 1024
TRACE_MAX_LINE_BYTES = 64 * 1024
# C string escapes in a trace: x and two hexadecimal digits, or octal digits.
TRACE_HEX_TOKEN_LENGTH = 3
TRACE_HEX_BASE = 16
TRACE_OCTAL_BASE = 8
TRACE_BYTE_MAX = 255

# S4-T03 table of all residents: proposed decimal places of the growth factor,
# the working precision of its division and power, the steps of the balancing
# and the largest denominator of its working scale.
PEOPLE_POWER_PLACES = 28
PEOPLE_WORKING_PLACES = 2 * PEOPLE_POWER_PLACES
PEOPLE_BALANCING_STEPS = 32
PEOPLE_SCALE_DENOMINATOR = 10**12

# S4-T04 counts by zone: an activity is looked up by occupation and section.
STOCK_ACTIVITY_KEY_LENGTH = 2

# Document 05 section 16, hold-outs H2 and H3: the year of the accident counts,
# the half-hours of a day, a profile as day type and season, the grid of the flow
# cells and of the presence cells, years of four digits and the last day of one.
# A calendar year is written with four digits.
WRITTEN_YEAR_FIRST = 1000
WRITTEN_YEAR_LAST = 9999
HOLDOUT_ACCIDENT_YEAR = 2024
HOLDOUT_HALF_HOURS = 48
HOLDOUT_PROFILE_PARTS = 2
HOLDOUT_FLOW_RESOLUTION = 7
HOLDOUT_PRESENCE_RESOLUTIONS = (8, 9)
HOLDOUT_FIRST_YEAR = 1000
HOLDOUT_LAST_YEAR = 9999
HOLDOUT_YEAR_END = (12, 31)

# Linux /proc status labels kB as kibibytes: convert the process high-water mark to bytes.
RUN_KIB_BYTES = 1024

# After its exact VmHWM label, the process-status line has an integer and a unit.
RUN_MEMORY_FIELDS = 2

# Handed fixed-home keys contain zone, housing kind and cell; census reference year.
RESIDENT_HOME_PARTS = 3
HOLDOUT_CENSUS_YEAR = 2020

# Decision 0325 item 1: no individual venue's own hourly shape may leave pooling.
VENUE_SHAPE_MIN_VENUES = 2
