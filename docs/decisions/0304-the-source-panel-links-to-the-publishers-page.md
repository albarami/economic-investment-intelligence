# Decision 0304: The source panel links to the publisher's page

| | |
|---|---|
| Status | Proposed, 2026-12-29. It takes effect when it merges after an independent read by a maker other than its writer. It claims no passed check |
| Date | 2026-12-29 |
| Owner | Lead 1 |
| Amends | [03_DATA_CONTRACTS.md](../03_DATA_CONTRACTS.md), the lineage projection, and [08_BACKEND.md](../08_BACKEND.md), the row of `GET /api/facts/{fact_id}/lineage`: each source gets one more field |
| Does not amend | Any figure, any lineage, the source registry of a release, any licence or terms text, or any privacy or release rule |
| Purpose | Let a visitor go from a figure to the page of its publisher |
| Read first | [Decision 0035](0035-what-the-audience-sees-names-no-data-origin-and-the-backend-marks-it.md) |

## Context

The source panel names the publisher, the dataset, the terms and the date, and gives no way to open the source. A visitor who wants to check a guide land price has to search for the publisher's record.

A release keeps for each source the address that was fetched. That is often a query or a file. The address of the publisher's page stands only in `custodian/publicdata/sources.yaml`, as `landing_url`. The product may not import from the custodian plane.

## Decision

1. The product holds a closed table: source to page address, or null where the source has no page to read. It names the source families that a release uses, and no other. A family whose sources all have one page has one row under its own name; a family with several pages has one row for each exact source key and none under its own name. The addresses are the `landing_url` values of the source list. A test compares every row with that list and fails on a changed address, on a null where a page exists, and on a page that item 2 keeps out. No new command is added.
2. An address enters the table only if it uses https, names a host, and opens a page to read. A data file, a query, an export, a programming interface and an empty address stay out.
3. The publisher's own description page of a map service is a page to read. The guide land prices have no other page. It enters only for the hosts that the test names.
4. Each source of the lineage answer gets the field `publisherPage`: the address, or null. After the chain is verified, the server looks for the exact source key and then for the row of the family. A family with several pages has no such row, so a page of a sibling is never shown. It takes part in no check of the chain, and a missing row refuses nothing: a source that a later release brings shows no link until the table names it.
5. The page shows the link only when the field holds an address, with the present words for a landing page in both languages. The page loads nothing from that address by itself; it opens only when the visitor presses it, and it receives no address of the page it was opened from.
   The scan of the built page for outside hosts is unchanged: the built files hold none of these addresses, as with the two links of this kind that the page has today.
6. Before the table first goes live, every address in it is opened once from the lead's own shell. One that does not open as a page to read is taken out, with its reason in the test's list of exceptions.

## Consequences

- A visitor can go from each such figure to its publisher in one step.
- A source without a page shows no link and no empty line.
- Recorded answers that hold a source change by this one field.
- A publisher can move a page. The date of retrieval in the panel still says when the figure was read.
- Undo: revert the one change. No data and no stored state depend on the field.
