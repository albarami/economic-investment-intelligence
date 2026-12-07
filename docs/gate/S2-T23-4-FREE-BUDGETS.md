# S2-T23 criterion 4 — free daily and per-call budgets

| | |
|---|---|
| Status | NOT MET; records only; independent review pending; the box stays unticked |
| Date | 2026-12-04 |
| Base | `46aebfd88caab7b291472c585f534213e0c05174` |
| Builder persona | Senior data-provenance engineer, applying project rule 19 |
| Self-review persona | Strict evidence and criterion reviewer; no independent approval claimed |
| Purpose | Record the retained free-budget statements and the three unresolved fields without keys or activation |
| Read first | TASKS.md, S2-T23; OPEN_ITEMS.md, **S2-P18 review corrections — 2026-11-20**; `trade_publisher_readings.yaml`, `un_comtrade`; **Remaining full-box evidence obligation** of `S2-T23-1-METADATA-INDEX.md` |

## The box

TASKS.md, **S2-T23 — Comtrade registry and free-plan fetch**, criterion 4,
as supplied verbatim in the brief:

```text
[ ] free daily/per-call budgets recorded without keys
```

[OPEN_ITEMS.md](../../OPEN_ITEMS.md), **S2-P18 review corrections — 2026-11-20**,
F1 gives the three outstanding conditions:

> F1 withdraws the S2-T23 criterion 4 tick: the recorded subscription statements do not bind per-call limits to API tiers, and reset rule and quota scope are unverified.

The scope is the budgets record only. The [metadata index](S2-T23-1-METADATA-INDEX.md),
**Reconcile the dated status records** and **Remaining full-box evidence obligation**,
keeps these fields open. [Decision 0149](../decisions/0149-comtrade-selection-completeness-test.md),
**Option A (recommended): the memo's completeness criterion**, defines CAP using
the key's stated tier limit on the held subscriptions page; it sets no numeric
cap and refuses an unestablished cap. Its **What stays open whichever option is chosen**
retains the reset, time zone, quota scope and keyed-tier period/product limits.
This record closes none of those obligations.

## Budgets already recorded

Source: `custodian/publicdata/review/trade_publisher_readings.yaml`,
`un_comtrade.facts`, the five keys below. Values and sentences are reproduced
as written (YAML continuation whitespace joined); no tier binding is added.
The publisher is United Nations Statistics Division. The named pages were
read on 2026-11-20; their identities and body hashes remain in
`un_comtrade.pages`. These are access statements, not a grant of an open licence;
`comtrade_terms` retains the publisher's licence-agreement words.

| Key | Value as written | Page id | Sentence |
|---|---|---|---|
| `registered_download_records_per_call` | `100K` | `comtrade_subscriptions` | Registration is free, and users can unlock a range of features with a registered UN Comtrade account. These features include data preview, data download of 100K records per call, and data API access for up to 500 calls/day. |
| `registered_api_calls_per_day` | `'500'` | `comtrade_subscriptions` | Registration is free, and users can unlock a range of features with a registered UN Comtrade account. These features include data preview, data download of 100K records per call, and data API access for up to 500 calls/day. |
| `per_call_limit_tier_unstated` | `'500'` | `comtrade_subscriptions` | Limited to 500 records and 1 single period and product per call |
| `per_call_scope_tier_unstated` | `one period and one product per call` | `comtrade_subscriptions` | Limited to 500 records and 1 single period and product per call |
| `keyed_access` | `registration and subscription key` | `comtrade_keys` | You must be a registered UN Comtrade user before requesting an API subscription key. |

## Reading of 2026-12-03 UTC

Source for this section only: the lead's exhibit
(value-free, retained by the lead outside the repository),
**S2-T23 #4: Comtrade subscriptions page, daily reset and quota scope (lead 1 shell, value-free exhibit)**,
opening acquisition record and **Quota scope**. The underlying body is lead-only
and was not read here. No network request was made for this record.

The exhibit records two requests, robots-first, unkeyed, with no retry or redirect:

- `robots.txt` of `uncomtrade.org`, at `2026-12-04T02:00:32+0300`: status 200.
  No byte length or body hash for this request is supplied by the exhibit.
  The User-agent `*` group disallows only `/wp-admin/`; the citation client's
  user agent is not in the named AI-crawler group.
- `GET https://uncomtrade.org/docs/subscriptions/`, at
  `2026-12-04T02:00:37.899+0300`: status 200, 472328 bytes,
  body sha256 `b43a313f94d9b2c99d3e15184340910824c7e7f12a767a6bbb62d656f1823403`.

The new body differs from the tracked `comtrade_subscriptions` body sha256
`65ec76f8be19aeea2cdb465e88bc65373c900785bc97f92717381c12d1a701f3`,
read on 2026-11-20. The tracked registration sentence is present unchanged at
byte 428695. The exhibit uses visible text with script and style removed;
each locator is a text-node byte offset in the new body only.

| Byte locator, as given in the exhibit | Publisher words, as given in the exhibit |
|---|---|
| 428695 | "Registration is free, and users can unlock a range of features with a registered UN Comtrade account. These features include data preview, data download of 100K records per call, and data API access for up to 500 calls/day." |
| 430130 (first of 2 occurrences) | Table "Account Types", columns: "Public", "Basic Individual", "Premium Individual", "Premium Institutional"; rows "Number of Users": "Registration not required", "Single", "Single", "Multiple"; "Type of Access": "Anonymous", "Individual", "Individual", "Institution-wide"; "Authentication": "Non-authenticated", "Registered email", "Registered email", "Registered email domain" |
| 452794 | row "Preview data API Quota": "Limited to 500 records and 1 single period and product per call" |
| 453724, 454169, 454615 | the cells "500 calls/day", "5000 calls/day", "Unlimited calls per day", in that order, followed by the row labels "Data API Quota" (454656), "Bulk API Quota" (455093) and "Async API Quota" (455935) |
| 457604 | "API Key": "Keys may be periodically regenerated." |
| 458660, 458745, 458833 | row "API Rate Limit": "1 call per second", "5 calls per second" |

The exhibit's binding limit, verbatim:

> This exhibit does not map the three quota cells or the two rate-limit cells to account-type columns: the HTML order alone does not bind each cell to a column. A reader of the rendered table may do so, and must cite the cell.

No quota or rate-limit cell is bound to an account-type column here.

## Table reading of 2026-12-07

Source: United Nations Statistics Division, UN Comtrade,
https://uncomtrade.org/docs/subscriptions/. The lead's dated receipt records
one unkeyed request on 2026-12-07: status 200, 472328 bytes, body SHA-256
`b43a313f94d9b2c99d3e15184340910824c7e7f12a767a6bbb62d656f1823403`.
That hash equals the body hash of the request of 2026-12-04 recorded in
**Reading of 2026-12-03 UTC** above, so the page read is the same body.
The body is held by the lead outside the repository.
The cell-and-header parse of this round ran on a copy of that body in which
one bare run of eight digits in a style block outside the table is written
as a mask token for project rule 9, the line that holds the whole table
being byte-identical in both.
The original body hash rests on the lead's receipt, the mask record and
the record in the section above; it was not recomputed from the masked copy.
These access statements do not change the licence-agreement words retained
under `comtrade_terms` or the registry's recorded terms and basis of use.

The reading method is a cell-and-header parse: the page's one table is
resolved into a grid that honours `colspan` and `rowspan`. A cell's column
is the text of the header cell of the first header row at the same grid
column; its row is the text of the first cell of its table row. HTML order
alone is never used to bind a cell. An image is never part of the text:
its alt text as written is the cell's mark. Two independent parses agreed
on each of the following cells. This is the reading the earlier exhibit's
binding limit asked for: "A reader of the rendered table may do so, and
must cite the cell."

The dated entry is `comtrade_subscriptions_table` in
`trade_publisher_readings.yaml`, `un_comtrade.pages`; the fact keys below
are in `un_comtrade.facts` and cite that entry by row and column.

| Row | Column | Mark | Cell text | Fact key |
|---|---|---|---|---|
| Data API | Public | `(error)` (the publisher's cross) | no words | none |
| Data API | Basic Individual | `(tick)` | max 100K records per call | `data_api_records_per_call_basic_individual` |
| Data API | Premium Individual | `(tick)` | max of 250k records per call | `data_api_records_per_call_premium_individual` |
| Data API | Premium Institutional | `(tick)` | max of 250k records per call | `data_api_records_per_call_premium_institutional` |
| Preview data API Quota | Public | `(tick)` | Limited to 500 records and 1 single period and product per call | `preview_api_per_call_limit_public` |

None of these cells spans a second row or column. Cell words are
whitespace-joined, with line breaks and no-break spaces counted as whitespace;
the no-break space between "product" and "per call" in the last cell therefore
leaves the sentence equal to the one first recorded on 2026-11-20.
The Public Data API cell holds one image and no words; each of the other
four holds one image, a line break, then the words.
The quota rows other than that one Public preview cell and the row "API Rate
Limit" are not entered by this round: several of their cells span rows or
columns, and no binding beyond the five cells above is recorded.

The reading does not say which account type the subscription key holds,
the reset rule and its time zone, or the quota scope. No account type is
assumed for the key.
`test_comtrade_keyed_data_api_limits_cover_the_requested_maximum` shows by
code that every keyed account type's stated Data API per-call limit is at
least the `maxRecords` requested by `comtrade_first_read.yaml`, and that
the least of them equals it. That tracked file writes `record_cap: 100000`.
No cap is set by this reading.

The registry row's policy stays unconfirmed, and its note still carries
the words `tier binding, reset rule and quota scope remain unverified`,
which now describe the policy's activation and no longer the publisher's
page. No policy field, replay code or runner changes.
The narrowing record `S2-T23-4-NARROWING.md`, **The three fields, narrowed**,
and this file's **Result** were written before this reading and still say
the per-call tier binding is not stated on the page; they are not changed
here, their correction is open item OI-491, and the state of the box in
TASKS.md is the lead's gate question.

## The three fields

Tracked source: `trade_publisher_readings.yaml`, `un_comtrade.facts` and
`un_comtrade.pending`. New reading source: the exhibit's **Daily reset (and its time zone)**
and **Quota scope**, including its byte-locator table and binding limit.

| Field | What the tracked readings say | What the 2026-12-03 reading adds | State |
|---|---|---|---|
| Per-call tier binding | `per_call_limit_tier_unstated` and `per_call_scope_tier_unstated` are kept as first recorded; `data_api_records_per_call_basic_individual`, `data_api_records_per_call_premium_individual`, `data_api_records_per_call_premium_institutional` and `preview_api_per_call_limit_public` cite the table cells by row and column; `pending` leaves the reset rule, quota scope and key's account type unverified and activates no cap. | Byte 452794 places the sentence under row "Preview data API Quota"; its account-type column is not established by the exhibit. | stated for the Data API per-call limit of each keyed account type and for the Public preview line; see **Table reading of 2026-12-07** |
| Daily reset and its time zone | `pending` says the reset rule remains unverified. | Absent on this page: visible text holds 0 occurrences of each of reset, midnight, UTC, time zone, timezone, rolling, 24 hours. No other page was read for it in the exhibit. | unresolved |
| Quota scope | `pending` says quota scope remains unverified. | Quotas are stated per account type only. The page does not say whether a quota counts per key, per account, per user or per IP address; "per key", "per account", "per user", "per subscription" and "per IP" each occur 0 times in the visible text. | unresolved |

## Result

NOT MET — per-call tier binding, daily reset and its time zone, and quota scope
are missing. The box stays unticked. [OPEN_ITEMS.md](../../OPEN_ITEMS.md),
**OI-440 — S2-T23 box 4: per-call tier binding, daily reset and quota scope of the free Comtrade budgets**,
holds the required publisher evidence. No policy is activated and no other
held-input obligation of the metadata index closes from this reading.

## Tests run

Mechanical records change: no guard or behaviour is added, so red-first does
not apply. Actual command exits and last lines are recorded below after execution.

| Command | Exit | Last line |
|---|---|---|
| `python3 scripts/check_docs.py` | 0 | `checked 1491 text files, 195 Markdown files: OK` |
| `python3 scripts/check_tree.py` | 0 | `checked 8 rules: OK` |
| `git diff --stat 46aebfd88caab7b291472c585f534213e0c05174` | 0 | `2 files changed, 137 insertions(+)` |

The diff command uses a temporary index and object directory under
a temporary directory outside the repository, with the repository objects as read-only alternates, so the
new file is included without writing repository Git metadata. An initial
intent-to-add failed on the read-only object database; an initial relative
alternate-object path also failed. Both are disclosed in the task return.
