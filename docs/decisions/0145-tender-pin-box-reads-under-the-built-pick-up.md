# Decision 0145: The tender pin box reads under the built pick-up

| | |
|---|---|
| Status | Accepted by the owner, 2026-12-01, option A ("Decision 0145 (S2-T13 #10): accept option A.", relayed by the advisor at 04:53 Qatar); option B is not taken; two documents readers of other makers approved the proposal on 2026-11-30; proposed 2026-11-30 |
| Date | 2026-11-30 |
| Owner | The owner |
| Amends | TASKS.md S2-T13, the S2-TSKIP gate-path update of 2026-11-21: only the third box, which begins "any tender pin in the main cache". It does not amend decision 0084, whose items 3 and 7 already hold both forms. |
| Purpose | Make the third S2-TSKIP box of S2-T13 test the lasting rule of decision 0084 item 3, because the refusal it names belonged to the stage before the pinned pick-up was built and was removed when the pick-up was built. |
| Read first | [Decision 0084](0084-public-tenders-in-a-separate-run.md) items 2, 3 and 7; TASKS.md S2-T13, the S2-TSKIP gate-path update and the S2-TSEP own-run update; the S2-TSEP round-2 re-cut section of TASKS.md; `custodian/tests/test_build_own_run.py`; `custodian/tests/test_assembly_tenders.py`; `custodian/tests/test_public_snapshots.py` |

## Context

The S2-TSKIP gate-path update of S2-T13 has four boxes. Three are ticked. The
third reads: "any tender pin in the main cache refuses with
`own_run_pickup_unbuilt` and never becomes pending".

Decision 0084 has two forms of this rule:

- Item 7 says what was built first for the slice S2 gate. Its list includes
  "any tender pin in the main cache refuses with `own_run_pickup_unbuilt`". It
  also says that the pinned pick-up of item 3 follows in the background lane.
- Item 3 is the lasting rule once the pick-up exists. Assembly reads the pinned
  identity only and verifies index, receipt and body. It applies the full
  decision-0083 binding and checks both awarded-language readings against the
  main intake. Item 3 states: "Missing, corrupt or mismatched pinned bytes never
  turn into pending."

The pick-up was built and merged in train S2-14 (pull request 116, task
S2-TSEP). The same change removed the `own_run_pickup_unbuilt` refusal: no file
on main outside the Markdown records holds that name. TASKS.md already records
this in the S2-TSEP round-2 re-cut section: "The S2-TSKIP status line is historical: S2-TSEP now tests
the pinned pick-up in the separate lane. Its earlier `own_run_pickup_unbuilt`
refusal applied only before that join." That note is a status line and changes
no box.

So the first half of the box can no longer be met without taking out the built
pick-up. Its second half, "never becomes pending", is the lasting rule of item 3.
These four tests on main cover it:

- `test_pinned_tender_missing_or_malformed_bytes_never_downgrades`: a pin whose
  index is missing refuses with `snapshot_index_invalid` and builds no table.
- `test_pinned_archive_never_falls_back_to_another_valid_archive`: a deleted
  index row or an emptied receipt of the named archive refuses, even when
  another valid archive is present.
- `test_pickup_refuses_archive_body_terms_mismatch`: a pinned archive whose
  body disagrees with its terms refuses with `assembly_tender_terms_incomplete`.
- `test_present_receipt_and_missing_other_pin_never_become_pending`: with a
  receipt map present the tender row is not pending, and a missing pin of
  another row refuses with `snapshot_selection_invalid`.

Two more tests cover the other checks of item 3 that the pick-up applies:

- `test_pickup_compares_both_awarded_readings_to_main_intake`: the pick-up
  compares both awarded-language readings with the main intake.
- `test_index_and_every_read_verify` in `custodian/tests/test_public_snapshots.py`:
  a changed or missing body, a changed receipt, an empty date or an index path
  outside the store refuses in the shared snapshot reader that the pick-up uses.

Two readers of other makers, Kimi K3 and Gemini 3.1 Pro preview
(`gemini-3.1-pro-preview`), each through Factory Droid, read the box on main.
The Kimi reader found the refusal limited to the first stage by item 7 and
removed with the pick-up, and found the lasting rule tested. The Gemini reader
found the refusal a temporary safeguard that applied only until the pinned
pick-up was built, removed in train S2-14, and found that the box's words now
contradict the built and tested behaviour. Both said the box needs a wording
amendment rather than code. A change to a box's
words is a material amendment (project rule 46).

## Options

1. **Option A (recommended): the box reads under item 3.** The third box
   becomes: "any tender pin in the main cache is read only through the pinned
   pick-up of decision 0084 item 3; missing, corrupt or mismatched pinned bytes
   refuse and never become pending". The box stays on the S2 path. It is ticked
   only on a gate record entry that two readers of other makers confirm against
   the tests above, after the owner accepts this record.
2. **Option B: keep the words.** The box stays as written. It cannot be ticked
   while the pick-up exists, so it would stay open in every later census.

## Recommendation

Option A. It drops no value: the lasting rule is stricter than the stage-one
refusal, because a pin is now verified byte by byte instead of refused whole.
The pending absence of item 2 is unchanged. Option B keeps a box that the built
system can never meet.

## Consequences

- Option A: one documents-only change rewords the box. A later gate record
  entry ticks it on two confirming readers. The census entry for S2-T13#10
  follows the new words in that entry.
- Option B: no change. The census keeps S2-T13#10 open, with this record as
  the reason.
- Either way, no code, refusal, test or tolerance changes in this
  documents-only record. Decision 0084 is not amended.

## Sources and limits

- Decision 0084 items 2, 3 and 7.
- TASKS.md S2-T13: the S2-TSKIP gate-path update, the S2-TSEP own-run update,
  and the status line on the earlier refusal.
- `custodian/tests/test_build_own_run.py`,
  `custodian/tests/test_assembly_tenders.py` and
  `custodian/tests/test_public_snapshots.py` on main, the six tests named
  above.

This record proposes a wording. It does not tick any box, it does not claim
a live tender fetch or a real archive, and it does not claim that a tender
answer is shown.
