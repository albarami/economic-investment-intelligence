# S2-T23 criterion 4 — narrowing record for the three unresolved budget fields

| | |
|---|---|
| Status | Records only; read by the train confirmation reader of another maker in the same pull request; ticks nothing by itself |
| Date | 2026-12-04 |
| Owner | lead |
| Purpose | Record per-call tier binding, daily reset and its time zone, and quota scope of the free Comtrade budgets as not stated on the publisher's public page, with the retained reading, its date and its hash, and no inferred value |
| Basis | The owner's decisions of 2026-12-04, about 14:20 Qatar, item 3: the owner left the choice to his observer, who chose NARROWING. There was no signed-in portal read on the owner's account |
| Box | TASKS.md, **S2-T23 — Comtrade registry and free-plan fetch**, criterion 4: "free daily/per-call budgets recorded without keys" |
| Closes | OPEN_ITEMS.md, **OI-440 — S2-T23 box 4: per-call tier binding, daily reset and quota scope of the free Comtrade budgets** |
| Read first | [the free Comtrade budgets record](S2-T23-4-FREE-BUDGETS.md), **Reading of 2026-12-03 UTC** and **The three fields** |

## Retained reading (the only evidence used)

As recorded in [the free Comtrade budgets record](S2-T23-4-FREE-BUDGETS.md),
**Reading of 2026-12-03 UTC**:

- Publisher: United Nations Statistics Division, UN Comtrade.
- Page: `GET https://uncomtrade.org/docs/subscriptions/`.
- Retrieved: `2026-12-04T02:00:37.899+0300`, which is 2026-12-03 UTC. Status 200, 472328 bytes.
- Body SHA-256: `b43a313f94d9b2c99d3e15184340910824c7e7f12a767a6bbb62d656f1823403`.
- The request was preceded by a `robots.txt` request at `2026-12-04T02:00:32+0300`, status 200. It was unkeyed, with no retry and no redirect.
- The body is held by the lead outside the repository and was not reopened for this record. No network request was made for it.

The earlier tracked body of the same page, read on 2026-11-20, is
`comtrade_subscriptions` in `trade_publisher_readings.yaml`, SHA-256 prefix
`65ec76f8` (the full hash is in `un_comtrade.pages`). It stays the page that
[decision 0149](../decisions/0149-comtrade-selection-completeness-test.md),
**Option A (recommended): the memo's completeness criterion**, cites for CAP.

## The three fields, narrowed

Each field is recorded as an explicit unknown. No value is inferred, and no
quota or rate-limit cell is bound to an account-type column by HTML order.

| Field | Recorded value | Evidence in the retained reading |
|---|---|---|
| Per-call tier binding | Not stated on the publisher's public page. | The sentence "Limited to 500 records and 1 single period and product per call" sits under the row "Preview data API Quota" (byte locator 452794). The reading establishes no account-type column for it, and none is inferred. |
| Daily reset and its time zone | Not stated on the publisher's public page. | The visible text has 0 occurrences of each of: reset, midnight, UTC, time zone, timezone, rolling, 24 hours. |
| Quota scope (per key, account, user or IP address) | Not stated on the publisher's public page. | Quotas are stated per account type only. "per key", "per account", "per user", "per subscription" and "per IP" each occur 0 times in the visible text. |

## What the box then records

The free budgets already recorded stay as written, with no tier binding added.
They are in `trade_publisher_readings.yaml`, `un_comtrade.facts`, and listed in
[the free Comtrade budgets record](S2-T23-4-FREE-BUDGETS.md), **Budgets already recorded**:

- registered download: 100K records per call;
- registered API: up to 500 calls/day;
- the untiered per-call sentence;
- keyed access through registration and a subscription key.

The three fields above are recorded as not stated, with this reading's date
and hash. No key was used or recorded.

Consequences that stay in force:

- Any rule that needs one of the three fields keeps refusing; nothing is activated by this record.
- Decision 0149, **What stays open whichever option is chosen**, keeps the reset rule and its time zone and the quota scope unproved. This record narrows how they are stated; it does not prove them.
- A later publisher statement of any field reopens that field with its own retained, dated, hashed reading.
