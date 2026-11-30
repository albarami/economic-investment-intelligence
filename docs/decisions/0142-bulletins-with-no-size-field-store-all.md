# Decision 0142: Bulletins with no size field store all

| | |
|---|---|
| Status | Proposed, 2026-11-30; awaiting a different-maker review and the owner's acceptance |
| Date | 2026-11-30 |
| Owner | The owner |
| Amends | Decision 0122 item 1, **Activity names stay source-only**, only its final sentence on unconfirmed indicators and missing size classes |
| Purpose | Record the existing S2-ROWS22AB treatment of a bulletin with no declared size field. |
| Read first | Decision 0122 item 1; document 03 section 7.3, **Public table columns**, `pub_establishment_size`; `custodian/src/eii_custodian/publicdata/additions/industry.py`, `_establishment` |

## Decision

1. **Bounded amendment, dated 2026-11-30.** The sentence in decision 0122
   item 1 that begins "Unconfirmed indicators and missing size classes" and
   ends "or counted omission." does not hold for a bulletin with no declared
   `size_field`. Replace only that sentence's rule with: unconfirmed indicators
   keep their existing refusal or counted omission; a bulletin with no declared
   `size_field` stores `size_class` as `all` rather than counting
   `missing_size_class` and omitting the row.
2. **Existing implementation.** In
   `custodian/src/eii_custodian/publicdata/additions/industry.py`,
   `_establishment` assigns `all` when `spec.get("size_field")` is not a string.
   A declared string field still goes through `require_closed` against the
   bulletin's `size_classes`, refusing `unknown_size_class` for an unlisted
   value, followed by `_size_arabic` validation. No declared size is invented.
3. **Nothing else changes.** Decision 0122 item 3, **Closed country
   dispositions and certificate aliases**, including its regions and withheld
   labels, stays unchanged. Every other sentence of decision 0122 stays
   unchanged; its accepted text is preserved. No code, DDL type, test or gate
   changes in this documents-only amendment.

## Consequences

Document 03 section 7.3 names `all` for a bulletin without a declared
`size_field`. This records the producing code; it does not claim that a
published size label existed where the bulletin declares none.

## Sources and limits

- Decision 0122 item 1, **Activity names stay source-only**.
- `custodian/src/eii_custodian/publicdata/additions/industry.py`, `_establishment`.
- `custodian/publicdata/review/additions_industry.yaml`, `slugs.establishments-employees-and-compensation-of-employees-by-economic-activity-business-services`:
  the business-services bulletin declares no `size_field`.
- `custodian/tests/test_additions_rows22a.py`, the establishment-size cases.

The record awaits independent review and owner acceptance. It establishes no
live-source completeness claim.
