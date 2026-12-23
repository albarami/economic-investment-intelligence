# Decision 0201: Three more carried rows leave S3-T11 for after go-live

| | |
|---|---|
| Status | Ordered by lead 1 in ruling L-7272 item 7, 2026-12-23. It takes effect when this record merges after an independent read by a maker other than its writer |
| Date | 2026-12-23 |
| Owner | Lead 1, who records the transfer and is accountable for reconciliation |
| Amends | For slice S3 only, and only for the three rows named below: [decision 0179](0179-s3-t11-keeps-120-carried-rows-and-names-54-conditional-exceptions.md), for the two of them that are among its 120 retained rows (OI-340 and the S2-T06 refusal row); and, for all three rows, the same routing, no-deferral and closure-counting clauses that decision 0179 item 1 names: TASKS.md S3-T11, [decision 0146](0146-slice-s2-open-items-carried-to-their-first-consumer.md) items 2 and 3, [decision 0175](0175-slice-s2-open-items-outside-decision-0146-carried-to-their-first-consumer.md) items 2 to 6, document 12 TST-168 and TST-280, and document 14 PLN-32 |
| Does not amend | The other 118 retained rows of decision 0179, the 54 conditional exceptions and their conditions; REV-41 and REV-42; any code, test, check, bound, pin, hosted job or release; AGENTS.md and CLAUDE.md |
| Purpose | Move three rows to the point where their work can be done, and keep them open there |
| Read first | Decision 0179 items 1 to 6; the entries of the three rows in `OPEN_ITEMS.md`; docs/gate/S2-T10-RECON-2026-12-04.md, the table of the third row |

## Context

Decision 0179 lets only its 54 named rows leave S3-T11. PO-S2-32-01 is in neither of its tables: it was one of the 60 closure and disposition candidates that the record left undecided, and it was then held for OI-412. A review of the last open rows on 2026-12-23 found three others whose need cannot be met before go-live. In each case the work waits for an event that nothing in slice S3 brings about.

## Decision

1. These three rows leave the slice S3 gate. Each stays open at its destination.

   | Row | Why it cannot be met now | Later use |
   |---|---|---|
   | OI-340 | Only the tender host can offer a forward-secret suite | Before the next tender acquisition |
   | PO-S2-32-01 | The check is due when the district crosswalk is regenerated under OI-412 | With that regeneration, before the new file is used |
   | S2-T06 refusal observability / S2-P56 / S2-RDP | The final release build kept no refusal reasons or counts, so there is nothing to compare | The assembly of the next release keeps its whole build log, with its REFUSED lines by stage and reason. The row is then closed from that log by one read. This run does not return the row to S3-T11 |

2. The destination is document 14, **ENHANCEMENT BACKLOG**, **S3-T11 rows moved by decision 0201**. Each entry in `OPEN_ITEMS.md` gains one dated line.
3. A row returns to S3-T11 at once if its later use becomes active before the slice S3 gate, or if a present check fails. One exception: the assembly of the next release does not return the third row, as its cell says.
4. This record closes and credits no row. No other row may leave S3-T11 on this record.

## What does not change

- The tender host keeps its narrow exception: verification, hostname check, TLS floor and refusal plants stay as they are.
- The committed district crosswalk and its use stay as they are.
- No comparison of refusal reasons is claimed for the first release. Entry E20 of the slice S2 gate record is cited only for what it covers.

## Alternatives

- **Keep the three rows in S3-T11.** Rejected: the slice would wait for an outside host, a regeneration and a data build that slice S3 does not include.
- **Close them under REV-42.** Rejected: decision 0179 forbids using REV-42 only to change timing, and the needs are real.

## Reversal

A later decision record that names the row returns it to the slice S3 gate, with its history kept.

## Sources

- Ruling L-7272 items 6 and 7, and lead 1's inputs of 2026-12-23.
- Ruling L-7275 item 6: the agreement of the two other seats, and the words of the third cell in item 1.
- Decision 0179; decisions 0146 and 0175; the three entries in `OPEN_ITEMS.md`; docs/gate/S2-T10-RECON-2026-12-04.md.
