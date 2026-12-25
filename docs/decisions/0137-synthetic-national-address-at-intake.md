# Decision 0137: Synthetic national address at intake

| | |
|---|---|
| Status | Accepted |
| Date | 2026-11-29 |
| Owner | The owner |
| Decided by | The owner, 2026-11-29 |
| Amends | Document 03 section 6.4, DAT-50 to DAT-54 and DAT-171; document 05 SYN-93; decision 0023 item 12 and decision 0050 item 4; TASKS.md S4-T03/T05/T16; document 14 slice S4; document 12 TST-17/266; document index. |
| Purpose | Synthetic national address at intake. |

## Owner acceptance

The owner accepted this work for S4 to S6 at 09:18 Doha:

> I approve 0137 and 0138 for S4 to S6. Keep S2 and the audit first.

## Decision

Restore the source shape for invented home addresses. In S4 the custodian generator may produce an invented zone, street and building for an invented person. The source adapter resolves that tuple to the existing base cell before writing residence.v1. Only the cell, housing class and existing contract fields go onward. A national-format address supplies a source fixture and a repeatable test of the future handover. The map needs only the cell.

Use a deterministic, versioned reference mapping available on the custodian side. Keep a source/version/hash receipt and aggregate counts of matched, ambiguous and unresolved records. Do not assume that naming a street and building locates them. Use reserved invented fixtures, check collisions and keep any unresolvable or ambiguous home unlocated. Put no raw tuple, precise home, person identifier or household linkage into an export, product, log, model input or reviewer packet. In a future separately authorized custodian intake the custodian adapter applies the same reduction before the feed. This decision authorizes no contact with a custodian, no use of real records and no real-address fixture.

## Authority and scope

Decision 0023 item 12 already lists residence addresses. Add the upstream representation and normalization boundary by reference to this new record. Clarify document 03 section 6.4, DAT-50 through DAT-54, and the reading of 0050 item 4. The address prohibition still applies to every normalized residence row. Keep 0022 items 2 and 4, 0036 items 1 and 2, and AGENTS rules 3, 8 to 12 and 15. This changes the upstream invented source representation, not the normalized cell-only feed contract.

## Acceptance and existing work

S4-T03 owns the generator and resolver; S4-T16 exercises the source swap on invented inputs; S4-T05 checks reproducibility. The existing adapter's stand-in text and preassigned region do not prove zone/street/building resolution. Prove same input plus map version yields the same cell, boundary assignments are deterministic, swapped or ambiguous tuple is rejected or counted unresolved, and equivalent synthetic and future-shaped inputs give byte-identical normalized rows. Plant a raw street/building or precise coordinate in the normalized feed and in an outbound artifact; both must fail. Exercise the unknown housing class and gender/nationality exclusions. Keep every pre-existing swap, collision, schema and privacy test. No product precision depends on retaining a raw address after normalization.

Owner acceptance authorizes the S4 to S6 work; different-maker documents review precedes installation. S2 has no dependency on this record.
