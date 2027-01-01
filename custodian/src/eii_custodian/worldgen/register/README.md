# December register month

Decisions 0244 and 0245 hold the rules of this folder.

The month holds every December-eligible company of both registers. Each company keeps its own key as the legal
entity. An empty cell stays empty and the address is unresolved. Its reason,
`no_point` or `outside_frame`, travels with the company. If either occurs,
coverage states both counts, including zero, for all companies of the stock
month and for its DAT-24 active base, each with its denominator and month
(decision 0240 item 4). The single-month and window writers share these counts
and sentences; an inconsistent cell and reason refuses without input values.

The month does not invent an activity, a status, a licence date or a
nationality. A published status or nationality becomes a contract value
only through a reviewed row of `register_words.csv`. Such a row names the
public source of its word. A status row is `mapped` or `no_value`, a
nationality row is `mapped` or `unsettled`. A word with no reviewed row
stops the build: the refusal names the field and shows no word.

A company without an activity text stays with one primary activity row, no code
or text, and `activity_basis` set to `not_published`; every other row is marked
`register`. Neither a web text nor any other substitute enters the feed. A null
value in the reviewed activity map means the word is known but review is pending:
it gives no section and counts under `pending_activity`, apart from missing and
unmapped activities. None of these companies has attached jobs.
A later issue is counted apart and is no gap. An empty licence status
counts as active in DAT-24. The month therefore counts, for each
register, the companies in that base whose licence word has no contract
value, apart from those for which the register shows no licence status.

A missing first licence date of the commerce register is not recorded and
a missing second one is open-ended. The financial centre's register
publishes no licence date, so both are named as not published there.

`known_gaps` holds these counts as sentences. The counts stay in the
vault with the feed: the text form of the result shows none. The month is
complete only when it holds exactly the companies that exist in that month,
each marked consistently with its register, and no nationality is unsettled.
Counts of both activity marks, separately by register, stay in the vault.

`months.py` writes the 24 months of the window as one feed. A company stands from
the month of its registration on; one without a date stands in every month and is
counted; no company leaves, because the file shows no closing date. The state of a
registration and of a licence is known at the date of the file alone: December
holds both, the months before leave them empty and the coverage says so. The name,
the place, the activity and the nationality are those of the one file in every
month, because nothing but its own dates changes a company in this world (document
05 section 7.1); the coverage says that the file does not show whether they were
the same in an earlier month. December is the same as the December month. The rows
are written month by month, but the lists of the companies of all months are made
first, and the check of the feed reads all months at once. No step of the build
calls this writer yet.

The committed words table holds its header alone. A real build therefore
refuses at the first word until a reviewed table is there. That table
holds public vocabulary only, prepared without sight of a register file.

The label door in `labels.py` refuses the committed parameter file with
`missing_calibration` until `name.min_edit_distance` is ruled and recorded.
No caller uses the door yet; the first full world build calls it in S4-T05.

Before its first full build the world build asks
`worldgen/start_conditions.py` for a closed list: decisions 0030 and 0033
accepted and decision 0245 in force, the reviewed map of activity texts
with valid codes, at least one reviewed row of words for the nationality
and for each of the two statuses, and a whole kept copy of every source
that the build names. The first full build calls this check in S4-T05
before anything else, and it is refused with the name of the first
condition that is missing.

`company_extract.py` is an unconnected door for a future company-level UTF-8 CSV
extract: no product or world build calls it yet. Decision 0074 item 1 fixes the
world-build columns, and item 6 adds activity, activity group and sector for
counting alone. It admits an exact, nonempty, unrepeated header before reading
any row byte, refuses the whole extract on an unknown column or malformed row,
and returns unchanged text with value-free refusals and result representations.
The first world still opens no workbook extract (decision 0240 item 5). No
comparison was run; S4-T12's comparison with real counts remains wholly unproved,
and its box stays open with its words unchanged.
