# Decision 0130: A reviewed licence relabel is read through a closed table

| | |
|---|---|
| Status | Proposed, 2026-11-26; independent review and acceptance owed |
| Date | 2026-11-26 |
| Owner | The owner |
| Purpose | Read an immutable receipt written before a reviewed registry licence correction, preserving the original bytes and every other identity check. |
| Amends | The receipt-reading implementation of TASKS.md S2-T01 and S2-T27; no change to the archive identity, terms admission, source selection or privacy rules. |
| Read first | TASKS.md S2-T01 and S2-T27; decision 0045 item 2; AGENTS.md rules 5, 7, 19 and 36. |

## Context

The reviewed registry change `8c4ff6ea295225e9973cea5e81818d2aa36eb24d`
filled previously empty licence identifiers. The lead's R1-RCPT probe reports
selected receipts retaining those empty values and a frame-reader refusal.
`fetch/snapshots.py`, `publish_snapshot`, preserves the first receipt when the
content bytes are equal. Fetching equal bytes again therefore cannot replace
that receipt. This record claims no inspection of the real cache by the builder.

## Decision

1. **One closed table.** `custodian/publicdata/receipt_relabels.json` records
   exactly the reviewed changes supplied by the lead. Each row has only `key`,
   `source_id`, `field`, `before`, `after`, `commit` and `record`. The initial
   rows name the full reviewed commit above and this proposed record, `0130`.
   The only relabellable fields are `licence_id` and `licence_basis`.
   `source_id` and `key` can never be relabelled.
2. **One loader.** `fetch/relabels.py`, `load_receipt_relabels`, refuses
   unknown, duplicate or missing columns, malformed documents, non-text values,
   unknown fields or registry keys, source identity differences, an `after`
   value different from the current registry, duplicate key/field pairs,
   malformed commit hashes and malformed decision-record identifiers. Each
   failure has its own closed diagnostic. A later registry change must not
   leave an applicable stale relabel. Any later relabel requires a reviewed
   table row naming its own reviewed commit; corrections are never inferred
   from an empty value or a source-family match.
3. **One helper.** `fetch/relabels.py`, `relabel_receipt`, accepts an identity
   value only when it matches the supplied registry entry or exactly matches a
   validated row's key, source, field, before and after. It returns a copy with
   the registry value and a `receipt_relabels` note containing the full applied
   row. Identity fields without an exact matching row still refuse. No receipt
   file is rewritten; hashes, retrieval dates and source bytes are unchanged.
4. **Read boundaries.** The frame and series readers, assembly selection,
   native-manifest receipt binding, completeness checking, the release producer
   and the completed tender archive handoff share that helper.
   The frame and series refusal messages remain unchanged. Assembly binds the
   corrected receipt before a layer or source chain can consume it; its existing
   lineage refusal remains the assembly boundary's failure. Completeness retains
   its false result on a mismatch. Places and building readers are unchanged.
   The producer skips listing receipts and preserves its existing validation on
   a relabel mismatch; its file hash binds the original receipt bytes. The
   tender handoff retains `tender_handoff_refused` on an unreviewed mismatch.
   Consumers already fed by these boundaries do not implement another relabel.
5. **Evidence and review.** Acceptance requires invented-input tests, exact
   negative reasons, individual guard deletions and real command exits in
   PROGRESS.md. The focused tests establish only their exercised read contracts,
   not completion of a real release. Another maker reviews the change before
   the lead repeats offline assembly.

## Value and limits

Previously reviewed licence corrections can reach the release source chain
without a re-fetch or modification of an immutable receipt. The relabel note
stays in memory: the stored receipt keeps `''`, and the table row, including its
commit and record, is the source chain for the correction. The mechanism grants
no new licence or terms permission, changes no source identity, and applies no
unreviewed correction. Native child proofs and the dated GIS snapshot
receipt contract remain unchanged. Real cache coverage, served-layer recovery
and release assembly remain for the lead's post-review check. Acceptance of this
proposed decision is still owed.
