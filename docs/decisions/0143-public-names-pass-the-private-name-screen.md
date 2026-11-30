# Decision 0143: Public names pass the private name screen

| | |
|---|---|
| Status | Accepted by the owner, 2026-11-30 (his instruction for the real-name filter and rule 15, given between 15:55 and 15:58 Qatar, with his clarification that original content without real names is fine) |
| Date | 2026-11-30 |
| Owner | albarami |
| Decided by | The owner. He asked for this record under AGENTS.md rule 46 and asked that it start no new review cycle beyond the review of the pull request that carries it. |
| Amends | AGENTS.md rule 15 and REV-25 of document 15, only for the four surfaces of item 1; [decision 0012](0012-neutral-source-labels-and-no-product-comparisons.md) item 3, only for the same four surfaces |
| Purpose | Record which names the private name screen stops flagging, which protections stay exactly as they were, and on which surfaces the change applies. |
| Read first | AGENTS.md rules 3, 8 to 12, 14 and 15; REV-25 of [document 15](../15_REVIEWER_CHECKLIST.md); [decision 0012](0012-neutral-source-labels-and-no-product-comparisons.md); [decision 0024](0024-one-private-name-in-two-places.md) |

## Context

- The project is for the owner's personal use. The only private material is what the pack already protects: the synthetic custodian-type records and the boundary around them (AGENTS.md rule 3), the owner's aggregate calibration tables and the company-level columns of his company workbook, read only by the world build (decisions 0022, 0036 and 0074), and secrets.
- A private patterns file, kept out of the files git tracks, screens notes, briefs and other text for names that must not appear (REV-25). It also flagged names of public organisations, existing product names, comparisons and the owner's own plans. Those flags could hold up slice S2 work without protecting any private record.
- The commerce ministry's licence datasets are public open data used with attribution. They are a different case from the labour and residence records, which are synthetic and modelled on what the labour and interior ministries hold; no real record from either ministry is ever read.
- Every human name and attribute in this project is synthetic, so there is no real person's data in it to protect.

## Decision

1. **Four surfaces.** On these four surfaces, and on no other, the private name screen no longer flags: names of organisations that come from public data, used in their public-data context; names of existing products and comparisons with them; and the owner's own plans. The four surfaces are:
   - notes between the project's agent sessions;
   - briefs given to workers;
   - test files;
   - `OPEN_ITEMS.md`.
2. **The screen.** The entries of the private patterns file that matched only public product names, comparison terms or the owner's plans move to a retired file in the same private folder. The lead's local check reads that file only for tracked files outside the four surfaces of item 1 (item 4). Every other entry is kept unchanged, including the owner's name and the name of the custodian-format reference file.
3. **Unchanged protections.** These stay exactly as they were:
   - AGENTS.md rules 3 and 8 to 12: no real custodian record, field, file, count or parameter; no access to `data/vault/`; synthetic identifiers that never imitate real registrations and that fail on a real-name collision; every privacy test, attack size and tolerance;
   - AGENTS.md rule 14 and the secret, local-path, e-mail and digit-run checks built into `scripts/check_docs.py`;
   - check 8 of `scripts/check_docs.py` and its digest configuration ([decision 0024](0024-one-private-name-in-two-places.md));
   - AGENTS.md rule 24 and the recorded human review for implied inferiority or endorsement before each release: the product never claims that another public service is inferior, and never presents a ministry as a supplier or endorser.
4. **Other surfaces.** Outside the four surfaces of item 1 (documents of the pack, code, screens, release files and commit or pull-request text), AGENTS.md rule 15, REV-25 and decision 0012 item 3 apply as before. The lead's local check keeps the retired entries forbidden in every tracked file that is not a test file or `OPEN_ITEMS.md`.
5. **Rules text.** This record does not change the text of AGENTS.md or CLAUDE.md. Their rule 15 is read with this record for the four surfaces of item 1.

## Evidence

The lead tested the changed screen on invented samples, recording only verdicts and counts:

- A product-name sample and an owner-plan sample were each refused by the old list and pass the new one.
- A public-organisation sample with attribution passes both.
- An owner-name sample and a custodian-format reference sample are still refused by the screen.
- A secret, a local path and a bare run of eight digits are still refused by the built-in checks of `scripts/check_docs.py`.
- The drift check of recent notes, run by the supervising session, passes with no protected pattern matched.
- A product-name sample placed in an invented pack document and in an invented screen file is refused by the local check of item 4. The same sample in `OPEN_ITEMS.md` and in a test file passes it. An owner-name sample in `OPEN_ITEMS.md` is still refused by the kept entries.
- The supervising session separately ran the screen on four invented samples, one for each surface: a note, a brief, a test file and `OPEN_ITEMS.md`. Each carried a public attribution, a product comparison and an owner plan. The screen passed all four.

## Consequences

- Notes, briefs, test files and `OPEN_ITEMS.md` may name public organisations in their public-data context, name existing products, compare with them and state the owner's plans, without being held by the private screen.
- The hosted continuous-integration checks do not change: no private file exists there.
- `scripts/check_docs.py` does not change. The lead's local run of it names the private patterns file through an environment variable and applies it to every tracked file. It now applies the kept entries to every tracked file, and the retired entries to every tracked file except test files and `OPEN_ITEMS.md`.

## What would change this decision

A new owner note that widens or narrows the four surfaces, or that changes what the private screen protects.
