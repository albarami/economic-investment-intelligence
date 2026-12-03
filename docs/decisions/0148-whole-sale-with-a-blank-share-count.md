# Decision 0148: A whole-property sale whose share count the publisher left blank

| | |
|---|---|
| Status | Proposed by the lead on 2026-12-01 for slice S2 task S2-T17 (amendment A8, card C41) and task S2-T09 (card C14); the owner decides between options A and B; for review by two makers other than the lead, on the same revision |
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
`share_fields_inconsistent`. The published row counts stay of the same order in
every quarter, but the kept deals fall to none from 2024-Q2 to 2025-Q2 and to a
small remainder in 2024-Q1.

Two consequences follow:

- **C41.** The forecast-series entry of amendment A8 takes its window from the
  quarters that hold kept deals (`forecast_window` in the quarter module). With
  the present rule that window is 2025-Q3 to 2025-Q4, two past values, joined to
  the residential-units bulletin, which covers the same two quarters only.
- **C14.** The annual medians of 2024 and 2025 rest on a small part of the
  year's whole-property sales. Decision 0141's verified zero-kept 2024 for its
  worked example is one instance.

The lead's counts per quarter and per pattern are held in the lead's evidence
and are reported to the owner directly; this record carries none of them.

## Options

### Option A (recommended): a blank share count with a whole area and value is whole

1. A `prop_sales` row whose `number_of_shares_2400` is null is a
   **whole-property deal** when `share_area == area_square_meters` and
   `share_value == property_value`, exactly, both positive.
2. Such a row is a `partial_share_deal` when
   `0 < share_area < area_square_meters` and `0 < share_value < property_value`.
3. Every other row with a blank share count stays `share_fields_inconsistent`:
   one of the two fields equal and the other not, either field null, zero,
   negative or above its whole value.
4. Rows whose share count is present keep the present rule unchanged, and so
   does the row whose three share fields are all null.
5. Partial deals stay excluded and are never priced; OI-413 is unchanged.
   Prices still read only `property_value` and `area_square_meters`. No
   tolerance, minimum deal count, imputation or default share count is added.

Measured by the lead with this rule on the same receipt, shell only and with no
file changed: the C41 window becomes 2020-Q3 to 2025-Q4, twenty-two past values,
contiguous; the 2024 and 2025 kept deals rise to the order of the earlier years;
`share_fields_inconsistent` falls to a small remainder. The twenty-two quarters
come from `prop_sales`; the residential-units bulletin still covers 2025-Q3 and
2025-Q4 only and is unchanged, since `forecast_window` reads the quarters that
hold a kept deal from either bulletin.

Why it is not a loosening: the share count is the only blank field, and it adds
nothing when the share area and the share value both state the whole property.
The share count is never read by a price. A row that a whole area and a whole
value do not both support stays excluded.

### Option B: keep the present rule

The A8 entry is set from the present window, 2025-Q3 to 2025-Q4 with two past
values, and C41's forecast through C30 has two past values to work from. C14's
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
  is accepted, and its item 3 holds only if 2024 still keeps no deal.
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
