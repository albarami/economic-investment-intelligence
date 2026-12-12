# Decision 0175: Slice S2 open items outside decision 0146's table are carried to their first consumer by the same rule

| | |
|---|---|
| Status | Lead decision, 2026-12-12, under decision 0146 as the owner accepted it and, for the rows PLN-32 reserves to the owner, under the owner's own words of 2026-12-05 ("dont ask me s2 must all pass today anything slowing it can go to after go live if no other silces needs it and if other slice needs it it goes to the backgrownd"), the words decision 0159 was accepted under; a reader of a maker other than the route readers' and the lead's checks every row before merge |
| Date | 2026-12-12 |
| Owner | The lead, under the standing direction recorded in L-4794 and the owner's words of 2026-12-12 07:10 |
| Amends | TASKS.md S3-T11 (one line: its goal also takes the identities this record carries to it); TASKS.md S2-T10 acceptance boxes 1 to 4, document 12 TST-168 and TST-280 and document 14 PLN-32, for slice S2 only and only as decision 0146 already amends them: an identity this record carries counts as an item a decision record names as carried; `OPEN_ITEMS.md` (one dated line per carried identity); [docs/README.md](../README.md) (one decision-index row) |
| Does not amend | Decision 0146 and its table; REV-41 and REV-42; decisions 0055 and 0098; the words or state of any box; any code, test, pin or source record; AGENTS.md and CLAUDE.md |
| Purpose | Apply decision 0146 items 2 to 5, unchanged, to the slice S2 identities still owed that are not in its table, so that the slice S2 gate is decided by the same rule for every item still owed |
| Read first | [decision 0146](0146-slice-s2-open-items-carried-to-their-first-consumer.md) items 1 to 5; TASKS.md S2-T10 and S3-T11; document 12 TST-168 and TST-280; document 14 PLN-32; document 15 REV-41 and REV-42; `OPEN_ITEMS.md` |

## Context and evidence

- Decision 0146 carried the slice S2 items its census of 2026-12-01 found still owed. Its table does not hold every row still owed: some were raised or reopened after that census, and some are older entries the census did not list (for example the FRAMEMEM.rv5b F1 entry of 2026-11-28 and the FDICONTRACT entries of 2026-11-27). This record does not claim that decision 0146 resolved any of them; each is still owed and is routed here for the first time.
- A census of OPEN_ITEMS.md, the S2-T10 reconciliation and PROGRESS.md on main d55ae711 listed 181 slice S2 rows still OPEN for S2-T10 box 4. Eight readers of OpenAI's GPT-6 Astra, one batch each (S2-EVT10O1.rv1 to S2-EVT10O8.rv1), sorted them; 126 still owed work.
- For those 126, eight readers (S2-EVT10D1.rv1 to S2-EVT10D8.rv1) proposed one route each. A second pass over the rows they left as slice S2 work (S2-EVT10E1.rv1, S2-EVT10E2B.rv1 and S2-EVT10E3.rv1 to S2-EVT10E8.rv1) separated existing proof, new work no bar keeps in slice S2, and new work a bar does keep there. S2-EVT10E2.rv1 is void on its echo line and is not used (L-4928).
- The lead routed every row (L-4929): 21 closed and 3 closed under REV-42 by dated lines in OPEN_ITEMS.md; 2 carried by decision 0098 item 7; 91 carried by this record; 9 kept in slice S2, each by an accepted decision (0098 items 5 and 6, 0131 item 1, 0154 item 10) or an unticked box (S2-T06 boxes 5 and 9, S2-T21 box 1, S2-T26 box 3). The T19 individual-licence guard row was kept for S2-T19 box 1; entry E45 has since ticked that box, and the row's own close condition (a test) is still owed, so its only bar is PLN-32 and it is carried.

## Decision

1. **What this record carries.** Only the 91 identities in the carry table, each still owed. None is in decision 0146's table; a script confirms it on the merged head.
2. **Where each goes, and on what authority.** Each row's first consumer is read from its own entry.
   - Most rows record unfinished work of a slice S2 task, train or work item that their identity or anchors name, and that task is their first consumer.
   - The others name no task. Their first consumer is their own small records, test or diagnostic change.
   - Both are the category of decision 0146 item 2's first bullet. These rows therefore go to S3-T11, the task that consumes them, and are closed there before the slice S3 gate. The gate is not the consumer: PLN-32 says a gate row is not a dependent.
   - One row, `TRADECREDIT conditional plants/producer`, names a first consumer in slice S7: S7-T12, before which decision 0134 item 4 already places the trade producer. By decision 0146 item 2's third bullet it runs in the background before S7-T12 starts, and it is not sent to S3-T11.
   - Where a row's entry places one constituent with a later task, that constituent stays there. The accident spans of OI-275 stay owed before S3-T12 box 11 under decision 0098. The keyed acquisition of OI-485 stays with S3-T14 under decision 0169.
   - The 28 rows whose route reads found no PLN-32 bar go to their destination by decision 0146 item 2 unchanged.
   - The 63 rows whose only bar is PLN-32's (each touches scope, spend, anything public, privacy or security) go to their destination on the owner's own words of 2026-12-05 quoted in the Status line, as PLN-32 requires for such a move. Those words send what another slice needs to the background, never after go-live. S3-T11 is a task of slice S3 and runs before its gate; the one row of the third bullet runs in the background before its slice S7 task.
   - Any condition a row's own entry sets before a named start, or any owner boundary it records as still open, stays with the row and is not decided here.
   A row that an accepted decision keeps in slice S2, or that an unticked S2 box outside S2-T10 needs, is not in the table.
3. **S3-T11 takes them.** The goal of S3-T11 also covers the 90 identities this record sends to it, as decision 0146 item 3 states for its own. Its criteria apply unchanged: each is closed by a fix or by one REV-42 line, the reviewer checks every closure, and none is deferred out of the task. Insert this line immediately after the S3-T11 Goal line:
   `- Also carried here by [decision 0175](docs/decisions/0175-slice-s2-open-items-outside-decision-0146-carried-to-their-first-consumer.md) item 3: the slice S2 identities of its carry table whose destination is S3-T11, under the same criteria as those of decision 0146 item 3.`
4. **How the slice S2 gate counts them.** As decision 0146 item 4 states: a carried identity is excluded from TST-168's open-item closure condition for slice S2 only; the S2 gate record lists it with its destination and lane; it is never recorded as closed; its `OPEN_ITEMS.md` entry gains one dated line: "**CARRIED — <identity>, 2026-12-12.** Decision 0175 item 4 carries this item to S3-T11 (before the slice S3 gate).", or, for the one row of the third bullet, "... carries this item to the background before S7-T12 starts (decision 0146 item 2, third bullet)."
5. **Nothing is weakened.** As decision 0146 item 5. A carried row keeps its full text, its owner role, its proof and every check it asks for; no privacy, security, accuracy or spend control is loosened. This record changes no release, including the one the site serves now; it moves no row into a release, enlarges no scope and moves no row after go-live.
6. **Reserved to the owner and not proposed.** Moving any row after go-live or to the enhancement backlog; any change to decision 0146 or its table.

## What does not change

- Decision 0146, its 146 carried identities and their dated lines.
- Every item not in the carry table: it is closed in slice S2 by its fix or its REV-42 line, or it stays open and holds the gate.

## Consequences

- The slice S2 gate no longer waits for the identities in the carry table; S3-T11 grows by 90 of them, and one runs in the background before S7-T12.
- Each keeps its full text, evidence and the proof it asks for in `OPEN_ITEMS.md`.

## Sources and limits

The route reads are listed in each row; their returns and the lead's compilation are kept in the lead's run folder. A route is a reader's proposal checked by the lead against OPEN_ITEMS.md, TASKS.md and the decision records on main; a reader of a maker other than OpenAI and Anthropic checks every row of this record, and every closure line, before merge. Nothing here ticks a box.

## Carry table

Counts: 126 open rows of S2-T10 box 4 routed; 91 carried by this record (28 with no bar the route reads found; 63 whose only bar is PLN-32's owner-words bar, moved on the owner's words of 2026-12-05). Not changed by this record: 21 closed and 3 closed under REV-42 by their own dated lines, 2 carried by decision 0098 item 7, and 9 kept in slice S2.

| Identity | Route read | Authority | Destination and category | Receiving criterion and time |
|---|---|---|---|---|
| OI-443 | S2-EVT10D1.rv1 | decision 0146 item 2 rule; no PLN-32 bar found (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| OI-467 | S2-EVT10D2.rv1 | decision 0146 item 2 rule; no PLN-32 bar found (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| OI-470 | S2-EVT10D2.rv1 | decision 0146 item 2 rule; no PLN-32 bar found (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| OI-474 | S2-EVT10D2.rv1 | decision 0146 item 2 rule; no PLN-32 bar found (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| OI-480 | S2-EVT10D2.rv1 | decision 0146 item 2 rule; no PLN-32 bar found (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| OI-484 | S2-EVT10D2.rv1 | decision 0146 item 2 rule; no PLN-32 bar found (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| PO-S2-T51-01 | S2-EVT10D3.rv1 | decision 0146 item 2 rule; no PLN-32 bar found (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| PO-S2-P39-02 | S2-EVT10D3.rv1 | decision 0146 item 2 rule; no PLN-32 bar found (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| PO-S2-P39-04 | S2-EVT10D3.rv1 | decision 0146 item 2 rule; no PLN-32 bar found (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| PO-S2-P39-05 | S2-EVT10D3.rv1 | decision 0146 item 2 rule; no PLN-32 bar found (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| PO-S2-P39-09 | S2-EVT10D3.rv1 | decision 0146 item 2 rule; no PLN-32 bar found (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| PO-S2-P67-01 | S2-EVT10D4.rv1 | decision 0146 item 2 rule; no PLN-32 bar found (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| PO-S2-P69-01 | S2-EVT10D4.rv1 | decision 0146 item 2 rule; no PLN-32 bar found (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| PO-S2-P82-rv1-c | S2-EVT10D5.rv1 | decision 0146 item 2 rule; no PLN-32 bar found (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| PO-S2-33-01 | S2-EVT10D5.rv1 | decision 0146 item 2 rule; no PLN-32 bar found (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| PO-S2-REGC1-02 | S2-EVT10D5.rv1 | decision 0146 item 2 rule; no PLN-32 bar found (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| PO-S2-T29N16-02 | S2-EVT10D5.rv1 | decision 0146 item 2 rule; no PLN-32 bar found (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| S2-T20L whole-suite failures | S2-EVT10D6.rv1 | decision 0146 item 2 rule; no PLN-32 bar found (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| S2-P53.cit3 unexplained SIGTERM | S2-EVT10D6.rv1 | decision 0146 item 2 rule; no PLN-32 bar found (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| DRAWCLS contract/classification and fieldless diagnostic | S2-EVT10D7.rv1 | decision 0146 item 2 rule; no PLN-32 bar found (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| FRAMEMEM.b6 R4 child PYTHONPATH | S2-EVT10D8.rv1 | decision 0146 item 2 rule; no PLN-32 bar found (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| FRAMEMEM.b6 R5 encoding-error position | S2-EVT10D8.rv1 | decision 0146 item 2 rule; no PLN-32 bar found (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| FRAMEMEM.rv5b F2 fdopen-failure descriptor | S2-EVT10D8.rv1 | decision 0146 item 2 rule; no PLN-32 bar found (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| OI-275 | S2-EVT10E1.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| OI-399 | S2-EVT10E1.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| OI-442 | S2-EVT10E1.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| PO-S2-P38-01 | S2-EVT10E3.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| PO-S2-P39-03 | S2-EVT10E3.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| PO-S2-P51-01 | S2-EVT10E4.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| PO-S2-RDP-01 | S2-EVT10E4.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| PO-S2-19-04 | S2-EVT10E4.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| PO-S2-CI-01 | S2-EVT10E4.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| PO-S2-CI-03 | S2-EVT10E4.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| PO-S2-P56-01 | S2-EVT10E4.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| PO-S2-20-PICK1-01 | S2-EVT10E4.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| PO-S2-20-PICK1-02 | S2-EVT10E4.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| PO-S2-P66-01 | S2-EVT10E4.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| PO-S2-R8D-01 | S2-EVT10E4.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| PO-S2-P71-03 | S2-EVT10E5.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| PO-S2-P71-06 | S2-EVT10E5.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| PO-S2-P82-1 | S2-EVT10E5.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| PO-S2-P82-rv1-a | S2-EVT10E5.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| PO-S2-32-01 | S2-EVT10E5.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| PO-S2-33-02 | S2-EVT10E5.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| PO-S2-33-03 | S2-EVT10E5.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| PO-S2-P97-NO-CELL | S2-EVT10E5.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| PO-S2-REGM1-04 | S2-EVT10E5.rv1 | decision 0146 item 2 rule; no PLN-32 bar found (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| PO-S2-REGM1-b4-01 | S2-EVT10E5.rv1 | decision 0146 item 2 rule; no PLN-32 bar found (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| S2-T06 refusal observability / S2-P56 / S2-RDP | S2-EVT10E6.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| S2-T49 TST-142 capital wording | S2-EVT10E6.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| S2-T49 published-tower basis | S2-EVT10E6.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| S2-T49 sole-proprietor trade-name assumption | S2-EVT10E6.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| S2-T50 C22/C30/C31 bulk months | S2-EVT10E6.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| S2-P47 part A real STAC pins/source shape | S2-EVT10E6.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| S2-P52 first answering host | S2-EVT10E6.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| ADDF real replay/review/dispositions and README wording | S2-EVT10E7.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| R1PORT10 retained port questions | S2-EVT10E7.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| DRAWMEM review/replay | S2-EVT10E7.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| PLACESMEM review/parity/LC3 scope | S2-EVT10E7.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| FRAMEMEM review/matched-scale/full audit | S2-EVT10E7.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| CITERD reference12/GIS-locator live proof | S2-EVT10E7.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| OUTFIX D1/B/C and D2 lineage | S2-EVT10E7.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| TRADECREDIT conditional plants/producer | S2-EVT10E7.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | background before S7-T12 starts; decision 0146 item 2, third bullet (decision 0134 item 4 places the trade producer there) | closed before S7-T12 starts |
| AGENCYPROJ activity crosswalk | S2-EVT10E7.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| AGENCYPROJ `title_ar` nullability | S2-EVT10E7.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| FDICONTRACT fifteen-column contract | S2-EVT10E7.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| GLFILL full-suite/split review | S2-EVT10E7.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| RCPTDRIFT equal-bytes receipt-amendment policy | S2-EVT10E7.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| S2-46fx1 forced-oracle difference confirmation | S2-EVT10E7.rv1 | decision 0146 item 2 rule; no PLN-32 bar found (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| AGENCYPARAM token boundaries | S2-EVT10E7.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| AGENCYPARAM vocabulary backlog | S2-EVT10E7.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| AGENCYPARAM signing recovery | S2-EVT10E7.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| AGENCYPARAM negation lookback | S2-EVT10E8.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| FRAMEMEM.b6 R3 row backstop | S2-EVT10E8.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| FRAMEMEM.rv5b F1 mode/umask matrix | S2-EVT10E8.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| PRIVUSE real reissue/replay/admission review | S2-EVT10E8.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| PRIVUSE dedicated selected-receipt admission | S2-EVT10E8.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| T27 long manufacturing live/review proof | S2-EVT10E8.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| PROPTYPE scales | S2-EVT10E8.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| T24CENSUSPIN second historical-guard review | S2-EVT10E8.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| T29CAPPIN final merged-head/intake receipt | S2-EVT10E8.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| PORTALSHAPE compensation-field rename review/live proof | S2-EVT10E8.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| OI-471 | S2-EVT10E2B.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| OI-472 | S2-EVT10E2B.rv1 | decision 0146 item 2 rule; no PLN-32 bar found (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| OI-481 | S2-EVT10E2B.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| OI-485 | S2-EVT10E2B.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| OI-486 | S2-EVT10E2B.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| OI-490 | S2-EVT10E2B.rv1 | decision 0146 item 2 rule; no PLN-32 bar found (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| OI-491 | S2-EVT10E2B.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| OI-492 | S2-EVT10E2B.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
| T19 individual-licence guard coverage | S2-EVT10E7.rv1 | PLN-32 bar; the owner's words of 2026-12-05 (item 2) | S3-T11; decision 0146 item 2, first bullet | S3-T11 boxes 1 to 4, before the slice S3 gate |
