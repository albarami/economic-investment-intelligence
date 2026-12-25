# SYN-74: version of the independent Part A streams.
PART_A_VERSION = "december.v1"
# SYN-12 and SYN-74: December 2025 stock month, used to mark a later issue date.
STOCK_YEAR = 2025
STOCK_MONTH = 12
# Document 05 section 9 F16: two central observations define an even median.
MEDIAN_DIVISOR = 2
# SYN-12 and SYN-74: December 2025 stock period.
STOCK_PERIOD = f"{STOCK_YEAR}-{STOCK_MONTH:02d}"
STOCK_DATE = f"{STOCK_PERIOD}-31"
# SYN-74: the twenty-four monthly stocks and the bounded redraw of one month.
WINDOW_MONTHS = 24
MONTH_ATTEMPTS = 100
MONTHS_PER_YEAR = 12
FIRST_GENERATED_MONTH = 2
HALVING_DIVISOR = 2
