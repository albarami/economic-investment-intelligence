# Decision 0177: The one shared, doubly pinned tender chain file is the placement OI-274 asks for

| | |
|---|---|
| Status | Lead decision, 2026-12-12, on the route the second supervisor concurred with (written answer of 2026-12-12 08:56, under the owner's authority of 2026-12-04 that the second supervisor and the supervisor decide without waiting). It applies only when item 3's reader returns CONFIRMED for all four facts of item 2 |
| Date | 2026-12-12 |
| Owner | The lead |
| Amends | [OPEN_ITEMS.md](../../OPEN_ITEMS.md) **OI-274**: how its last NEEDED sentence ("The tender chain file must also be placed in the intake folder of both sources.") is met, and OI-274's closure; [docs/README.md](../README.md): one decision-index row |
| Does not amend | Any code, test, pin, registry row, certificate, check or refusal; OI-274's inspection condition (a)/(b); **OI-278**, including its condition b and its record 2 wording, carried to S3-T11 by [decision 0146](0146-slice-s2-open-items-carried-to-their-first-consumer.md); AGENTS.md and CLAUDE.md; TASKS.md |
| Purpose | Close OI-274 on the arrangement the code has used since PR 105, by a record and not by a silent reading (rule 46) |
| Read first | OPEN_ITEMS.md **OI-274** and its evidence line of 2026-12-12; `custodian/src/eii_custodian/publicdata/singles/tenders.py` (`CHAIN_PATH`, `chain_context`); `custodian/src/eii_custodian/publicdata/fetch/certificate_pins.py` (`load_pin`, `_shared_tender_der`) |

## Context and evidence

- OI-274 was raised by the S2-T29 second pin-security review, as condition i. Its NEEDED asks that the PEM be inspected before the `tenders_pub` digest is filled. It also says the tender chain file "must also be placed in the intake folder of both sources".
- When OI-274 was written, `chain_context` loaded its PEM whole. Since PR 105, the code reads one file for both sources: `data/public_chain/tenders_pub.intermediate.pem`.
  - The tender source reads it through `chain_context`, against the registry's `chain_intermediate_sha256`.
  - The awards source reads the same file through `load_pin` and `_shared_tender_der`, against its own reviewed pin in `custodian/publicdata/review/s2_t29_sources.yaml`.
  - No tracked code reads an intake-folder copy.
- The lead-shell evidence of 2026-12-12, read by Google Gemini 3.1 Pro through Factory Droid (APPROVED, no findings), shows three things:
  - The held PEM's SHA-256 equals the registry value.
  - Main's own single-certificate check and `inspect_intermediate` pass on it.
  - Its DER SHA-256 equals the reviewed awards pin.
- The second supervisor's view: decision 0159's standing words allow a part to be moved, not a clause to be counted as met by another arrangement. Rule 46 therefore needs a record. Because no control is weakened, the owner's own acceptance is not needed.

## Decision

1. **The placement.** For OI-274's clause "The tender chain file must also be placed in the intake folder of both sources", the one shared file `data/public_chain/tenders_pub.intermediate.pem` is the placement. Both callers read that file, each against its own pin. No copy is placed in either intake folder: no code would read one, and a second copy would be a second file to keep equal.
2. **The four facts this rests on.** Each is read at the head of this record's pull request:
   - (F1) The only path from which code reads the tender chain is `data/public_chain/tenders_pub.intermediate.pem`, in both callers.
   - (F2) Each source checks the file against its own pin. The tender source checks the registry's `chain_intermediate_sha256`. The awards source checks the registry value through `_shared_tender_der`, then the DER against its reviewed pin.
   - (F3) In both callers, a missing file or a file whose hash differs from the registry value refuses with `certificate_chain_incomplete`. The awards caller also refuses a symlinked chain path (`intake_path_refused`). Tests in `custodian/tests/test_tenders.py` and `custodian/tests/test_awards_incremental.py` assert the `certificate_chain_incomplete` refusals. The awards caller's `intake_file` call checks only the shape of the declared name. It does not require an intake copy to exist.
   - (F4) The held PEM's SHA-256 equals the registry value, and its DER SHA-256 equals the reviewed awards pin, as the lead-shell evidence records.
3. **The independent check.** One counted reader returns CONFIRMED or REFUTED for each of F1 to F4, with a security-review lens. The reader is of a maker other than Anthropic, the lead's maker. If any fact is REFUTED, item 1 does not apply and OI-274 stays open.
4. **OI-274.** On merge, with all four facts CONFIRMED, OI-274 closes by one dated line under its entry. That line names this record and the reader's verdict.
5. **What would undo this.** Item 1 stops applying in any of these cases, and the clause is then read as written again:
   - a change makes any code read an intake-folder copy;
   - a change gives either caller another chain path;
   - a change removes either pin check.

## What does not change

- No byte is copied, no certificate is made, nothing is fetched, and no trust setting, pin, check or refusal changes.
- OI-278 and its condition b stay as recorded and carried to S3-T11.
- OI-274's inspection condition and its evidence stay as recorded.

## Sources

- OPEN_ITEMS.md OI-274, OI-278 and the S2 hold table row of OI-274.
- Decision 0146 item 4 and its carry table.
- Decision 0159, Status and items 1 to 6.
- CLAUDE.md rule 46.
- The second supervisor's written answer of 2026-12-12 08:56, and lead rulings L-4937 to L-4939.
