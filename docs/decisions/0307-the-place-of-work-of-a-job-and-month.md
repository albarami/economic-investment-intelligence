# Decision 0307: The place of work of a job stands in a table of its own, with its basis

| | |
|---|---|
| Status | Accepted by the main advisor on 2026-12-30, the wording alone, on the text of `e3b7ed6488cb`, after an independent read by a maker other than its writer. It carries out decision 0138, which the owner accepted. It takes effect when this change is on the base branch. The new wording of SYN-18 and DAT-33 comes with it; that of PRV-61 waits for the new version of the privacy rules. The class of the change, Q20, the three boxes, the version and the full privacy re-audit stay open. No release and no code is approved here |
| Date | 2026-12-29 |
| Owner | Lead 1 |
| Scope | The custodian side of slices S4 and S5: where the place of work of a job and a month is written, what it must state, and which places wages may use |
| Amends | Document 05: SYN-11, SYN-18, sections 12.3 and 12.5 and the default of Q20, in wording; document 03: DAT-33 and section 6.2; document 06: PRV-61 and PRV-62, as decision 0138 already names them |
| Does not amend | Decision 0138, which it carries out; every refusal that stands today; the linking of persons; the counts and thresholds of document 06; decisions 0023 item 16 and 0036 item 2 |
| Purpose | Bring the text of the pack into line with decision 0138, and give its work cell one closed form |
| Read first | Decision 0138; document 05, SYN-18 and Q20; document 03, DAT-33; document 06, section 9.3 |

## Context

The owner accepted decision 0138 on 2026-11-29. It adds a dated place of work for a job, with source, method and basis. SYN-18 and DAT-33 were never changed after it and still say that no worksite is generated for any job. Three open boxes of S4-T02, S4-T14 and S4-T15 ask for what that text forbids.

## Decision

1. **A table of its own, on the custodian side alone.** One row for one job in one month, keyed by the job and the month. It is no part of `employment_spell`, and it never crosses to the product.
2. **Each row states** the month, the basis, the source, the method with its version, and the work cell where the basis allows one. A second row for the same job and month refuses the table.
3. **The basis is one of six closed words:**

| Basis | A work cell | May enter wages by place |
|---|---|---|
| `registered_reliable` | the employer's registered cell | yes |
| `deployed_supported` | the cell that a source of its own supports for this job and month | yes |
| `modelled` | a generated cell, with its assumption and its scenario label | never |
| `unknown` | none | never |
| `ambiguous` | none | never |
| `unsupported` | none | never |

4. **A registration or a pay site alone is not enough.** `registered_reliable` asks that the job is recorded as working at the registered address and that the employer has a registered cell. A job that is recorded as deployed never gets the employer's cell. A job without a recorded basis is `unknown`.
5. **A flag names no place.** `deployed_elsewhere` alone gives `unsupported`, and the job counts only in `deployed_elsewhere_count` at the registered unit (PRV-62).
6. **Every job and month is accounted for.** The rows of the six words together equal the job-months of the employment feed exactly. The coverage gives the count of each word to the custodian; what of it may be shown is for document 06 to say.
7. **The first world makes no `modelled` place.** The word, its refusals and its separation from wages are built and proved on invented cases. A world that contains one refuses until a later decision allows it.
8. **Q20 stays open.** Whether the real records carry the deployed flag is not known. While it is open, a feed without the flag gives `unknown`, and no field of a future source is assumed.
9. **What stands stays.** A planted worksite column in `employment_spell` is refused as today. A place of work is never a key that joins persons, homes or movement, and no person is tied to a movement record.
10. **Nothing is released on this record.** The wage statistics by place need the amended PRV-61 and PRV-62 in a new version of the privacy rules and the full privacy re-audit that decision 0138 asks for.

## The new wording

- SYN-18: "Changed by decisions 0138 and 0307. A job has for each month one row that states the basis of its place of work, one of six closed words, with source and method. Only a reliable registered site or a separately supported deployed site carries a place that wages may use. No place is filled in for a job that has none, and the first world makes no modelled place. Deployed staff never appear in the register. In the movement simulation their work trips end in the zone of their employer's registered cell (section 12.3), a stated limit. An employer without a registered cell supplies no workplace and no trip destination (decision 0240 item 4)."
- DAT-33: "A deployed job counts at a place of work only where a source of its own supports that place for that month. Otherwise it counts only in `deployed_elsewhere_count` at the registered unit. No worksite column stands in `employment_spell`; the place stands in the table of decision 0307."
- PRV-61, the first sentence: "`worker_pay` counts located jobs only: jobs whose place of work for the month has the basis `registered_reliable` or `deployed_supported`." It takes effect with the new version of the privacy rules, not before.

## The class of the change

A new table that no present reader takes is a minor change by DAT-120. The changed meaning of DAT-33 is a change of its own under DAT-121. A reader who wrote none of it classifies both on the exact old and new files, with the comparison program's answer beside it, before the build is joined.

## What the tests must show

- Each of the six words with a right row, and each with a wrong one: a cell under `unknown`, no cell under `registered_reliable`, no source, no method, a month outside the job, a second row, a missing row.
- The employer's cell given to a deployed job; a `modelled` row in the wages by place and in the first world; a flag alone that yields a place.
- The present tests on SYN-18, DAT-33 and TST-188 stay, and each one whose wording has to follow is shown by name.
- The same table comes out for equivalent invented sources of generated and handed-in records (S4-T14).

## Alternatives

- New fields in `employment_spell`. Not chosen: a spell runs over many months and a place is dated by month, and the refusal of a worksite column there would have to fall.
- Make modelled places in the first world. Not chosen: they could be taken for located jobs, and nothing measured would stand behind them.
