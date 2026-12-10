# Decision 0171: Quarter prices carry both source dates

| | |
|---|---|
| Status | Accepted by the owner; implementation requires a different-maker review and the usual merge checks |
| Date | 2026-12-10 |
| Scope | S2-T19; document 03 section 7.3 and DAT-167; the shared quarter price row |
| Authority | Owner's decision of 2026-12-10 on the S2-T19 proposed open item, review finding F5 |

## Decision

1. A `pub_property_quarter` row may combine kept deals from `prop_sales` and `prop_resi_units` whose selected snapshots have different retrieval dates. It carries both original dates, each tied to its own source and selected receipt. Different dates alone no longer refuse the row. No later or common date is inferred: either would obscure which snapshot supplied a contributing source.
2. Two flat nullable ISO-date columns follow `as_of`: `as_of_prop_sales` and `as_of_prop_resi_units`. Each is the UTC date of `retrieved_utc` on that source's own selected receipt. It is set exactly when that source contributes at least one kept deal to the row, including same-date rows, and is null otherwise. This applies to each unit type and the `all` row. No list, struct or encoded pair replaces these columns; they are provenance metadata, never numerical draw inputs.
3. `as_of` keeps the common date when a single source contributes or both contributing sources share one date. It is null only when contributing dates differ. A display of that mixed-date row reads the per-source dates and never presents a single date.
4. Before the quarter table is written, a contributing source without a date, a missing receipt, or a receipt without `retrieved_utc` refuses with `price_as_of_missing`. A contributing source's null or empty date column also refuses with that word. A date unequal to its own selected receipt's date, swapped source dates, or a date set for a non-contributing source refuses with `price_as_of_mismatch`. A non-null `as_of` on a mixed-date row refuses with `price_as_of_mismatch`; a null or unequal `as_of` on a single-date row retains the existing `price_as_of_missing` refusal. The two closed words remain in the assembly refusal policy.
5. The price calculation, counts, receipt hashes, original retrieval dates and per-source attribution are unchanged. `pub_property_sale` remains a single-source table under its existing rule. No store adapter or application schema changes here; the two flat columns preserve the contract for both stores. This amendment closes the S2-T19 proposed open item **`pub_property_quarter` row when bulletin snapshots differ by date**, raised as finding F5.

## Evidence and limits

Document 03 section 7.3 and DAT-167 declare this column contract. The invented cases in `custodian/tests/test_property_price_as_of.py` exercise mixed, same-date and single-source rows, unchanged non-date values and each named refusal before a quarter table is written. `custodian/tests/test_draw_contract_columns.py` checks both column declarations and their metadata classification. The regression that formerly refused different contributing dates is rewritten to require both dates. Each guard is exercised by a planted violation and restoration, recorded in PROGRESS.md under **Quarter price source dates**. These offline cases establish no real-source acquisition or live-store evidence. Further material changes need another decision record under rule 46.
