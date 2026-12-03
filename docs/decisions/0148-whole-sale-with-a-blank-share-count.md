# Decision 0148: A whole-property sale whose share count the publisher left blank

| | |
|---|---|
| Status | Accepted, 2026-12-03, option A, on exactly the reviewed text of this record at 7d9f19cb, by the advisor under the owner's delegation of 2026-12-02 to decide and approve, with the observer's written conditional concurrence (dispositions of 2026-12-03, 05:35, 07:54, 09:04 and 12:25 Doha), whose three conditions are met; option B is not taken. Proposed by the lead on 2026-12-01 for slice S2 task S2-T17 (amendment A8, card C41) and task S2-T09 (card C14). The whole-deal and partial-deal limits of items 1 to 5 stand as written. Decision 0149 is not changed by this acceptance. This is the decision's disposition: it is not a merge and ticks no acceptance box. The acceptance is recorded through a documents-only change that reuses the classifier, its tests and the document 07 restatement of the reviewed code head 82e22610 unchanged. |
| Date | 2026-12-01 |
| Owner | The owner |
| Amends | On option A only: document 07, the whole-deal paragraphs of **C14 Sale price per square metre** and **C41 Property price measures**; the `prop_sales` share classifier and its tests. On option B: nothing. |
| Purpose | Decide whether a `prop_sales` row whose share count is blank, while its share area and share value both equal the whole property's, counts as a whole-property deal. |
| Read first | Document 07, **C14 Sale price per square metre** and **C41 Property price measures** (their whole-deal paragraphs); TASKS.md S2-T17 amendment A8; [decision 0141](0141-c14-example-counts-published-rows-and-kept-deals.md); `OPEN_ITEMS.md` OI-413 |

## Context

The whole-deal paragraph of C14, repeated for C41, admits a `prop_sales` row as
a whole-property deal only when all three share fields are null, or when
`share_value == property_value`, `share_area == area_square_meters` and
`number_of_shares_2400 == 2400`, exactly. Every other row is a counted
exclusion: `partial_share_deal` when all three share fields lie strictly between
zero and their whole values, `share_fields_inconsistent` otherwise.

The lead parsed the selected `prop_sales` receipt (sha256 as in decision 0141
item 1) with the merged parser, the reviewed property-use map and the reviewed
district crosswalk, and counted the share-field pattern of every row by quarter.
From 2023-Q4 to 2025-Q3 the publisher leaves `number_of_shares_2400` blank on
the rows of whole properties, while `share_area` equals `area_square_meters` and
`share_value` equals `property_value`. The classifier counts those rows as
`share_fields_inconsistent`. The present rule excludes these rows and
interrupts the kept-deal history.

Two consequences follow:

- **C41.** The forecast-series entry of amendment A8 takes its window from the
  quarters that hold kept deals (`forecast_window` in the quarter module). With
  the present rule the trailing contiguous window is 2025-Q3 to 2025-Q4, joined
  to the residential-units bulletin, which covers the quarters of that window
  only.
- **C14.** The annual medians of 2024 and 2025 rest on a small part of the
  year's whole-property sales. Decision 0141 records the effect on its worked
  example.

The lead's counts per quarter and per pattern are held in the lead's evidence
and are reported to the owner directly; this record carries none of them.

## Options

### Option A (recommended): a blank share count with a whole area and value is whole

A row whose three share fields are all null is classified first and keeps the
present rule: it is a whole-property deal. Items 1 to 3 apply only to a row
whose `number_of_shares_2400` is null and at least one of `share_area` and
`share_value` is not null.

1. A `prop_sales` row whose `number_of_shares_2400` is null is a
   **whole-property deal** when `share_area == area_square_meters` and
   `share_value == property_value`, exactly, both positive.
2. Such a row is a `partial_share_deal` when
   `0 < share_area < area_square_meters` and `0 < share_value < property_value`.
3. Every other row with a blank share count stays `share_fields_inconsistent`:
   one of the two fields equal and the other not, either field null, zero,
   negative or above its whole value.
4. Rows whose share count is present keep the present rule unchanged, and so
   does the row whose three share fields are all null (classified before items 1
   to 3, as stated above).
5. Partial deals stay excluded and are never priced; OI-413 is unchanged.
   Prices still read only `property_value` and `area_square_meters`. No
   tolerance, minimum deal count, imputation or default share count is added.

Measured by the lead with this rule on the same receipt, shell only and with no
file changed: the C41 trailing contiguous window becomes 2020-Q3 to 2025-Q4; the
2024 and 2025 kept deals rise to the order of the earlier years;
`share_fields_inconsistent` falls to a small remainder. The quarters of that
window come from `prop_sales`; the residential-units bulletin still covers 2025-Q3 and
2025-Q4 only and is unchanged, since `forecast_window` reads the quarters that
hold a kept deal from either bulletin.

What it changes: admission expands for blank-count rows only when both share
measures exactly equal their positive wholes. The share count is never read by a
price; prices continue to use only the whole price and area. The existing
all-three-null rule and every classification of a row whose share count is
present remain unchanged.

### Option B: keep the present rule

The A8 entry is set from the present trailing contiguous window, 2025-Q3 to
2025-Q4, and C41's forecast through C30 works from the quarters of that window. C14's
2024 and 2025 medians stay on the present kept deals.

## Decision

The owner chooses option A or option B. Until then the A8 entry stays open with
its present reason, so that it is not set twice.

## Consequences

On option A:

- The share classifier of the `prop_sales` export changes by the five items
  above, built by a builder and reviewed by a maker other than the builder.
  Tests are written first and fail before the change: a blank share count with a
  whole area and value is kept; with both strictly lower it is a partial deal;
  with one equal and one lower, with either field null, zero, negative or above
  its whole value, it stays inconsistent. Every existing case keeps its
  expected result, and the property-test oracle of the export takes the same
  five items.
- Document 07 restates the whole-deal paragraphs of C14 and C41 with item 1.
- Decision 0141 is still proposed; its 2024 and 2025 table for the worked
  example is recomputed by an independent replay of the same receipt before it
  is accepted, and its item 3 holds only if that replay confirms it.
- The lead sets the A8 entry (period, frequency `quarter`, number of past
  values) from its own recomputed window on the merged classifier.

On option B: the lead sets the A8 entry from the present window; nothing else
changes.

No test, tolerance or gate is weakened under either option.

## Sources

- Document 07, **C14 Sale price per square metre** and **C41 Property price
  measures**.
- TASKS.md S2-T17, amendment A8; document 04, PUB-103 and PUB-107; document 03,
  DAT-167.
- `prop_sales`, Ministry of Justice weekly real-estate sales bulletin, Qatar
  Open Data Portal, CC BY; selected receipt sha256 as in decision 0141 item 1.
