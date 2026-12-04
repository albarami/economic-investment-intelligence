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

## The three fields

Tracked source: `trade_publisher_readings.yaml`, `un_comtrade.facts` and
`un_comtrade.pending`. New reading source: the exhibit's **Daily reset (and its time zone)**
and **Quota scope**, including its byte-locator table and binding limit.

| Field | What the tracked readings say | What the 2026-12-03 reading adds | State |
|---|---|---|---|
| Per-call tier binding | `per_call_limit_tier_unstated` and `per_call_scope_tier_unstated` quote the per-call sentence without an API-tier binding; `pending` says no keyed API or public preview cap is confirmed. | Byte 452794 places the sentence under row "Preview data API Quota"; its account-type column is not established by the exhibit. | unresolved |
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
