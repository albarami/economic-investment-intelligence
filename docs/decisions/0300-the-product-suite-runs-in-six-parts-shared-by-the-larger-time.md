# Decision 0300: The product suite runs in six parts, shared by the larger of the hosted and the local time

| | |
|---|---|
| Status | Proposed, 2026-12-29. It takes effect when this record merges after an independent read by a maker other than its writer |
| Date | 2026-12-29 |
| Owner | Lead 1 |
| Decided by | Lead 1's order of 2026-12-29 to end the cuts of the product parts by a better division that holds on the hosted runners and on the build machine, under decision 0268, which asks for a record before the part count changes |
| Amends | [Decision 0268](0268-the-product-suite-runs-in-five-parts-and-each-stays-below-four-fifths.md), items 1 to 5 (five parts become six; the weight of a file; a second file of measured parts; the guard asks both machines; the modulus of the fallback); the suite table of `scripts/run_tests.py`; the suite matrix of `.github/workflows/ci.yml` and its pinned hash; README.md's sentence on the suites; document 12 section 2.1 |
| Amended by | [Decision 0340](0340-the-product-suite-runs-in-eight-parts.md), items 1 and 7 (eight parts and a modulo 8 fallback); the text below remains historical |
| Purpose | Leave room between each product part and its unchanged limit, on the hosted runners and on the build machine alike. |
| Read first | AGENTS.md rules 12, 36, 37 and 44; decisions 0156, 0222, 0267 and 0268; document 12 section 2.1 |

## Context

Decision 0268 shares the product test files by the seconds of one run on the build machine. The measured parts are not equal, on either machine:

| Run | 1 | 2 | 3 | 4 | 5 | Sum |
|---|---|---|---|---|---|---|
| hosted, pull request 541 | 341.2 | 504.1 | 259.2 | 265.0 | 428.9 | 1,798.4 |
| hosted, pull request 542 | 369.9 | 486.7 | 358.3 | 263.7 | 383.7 | 1,862.3 |
| build machine, quiet | 381.1 | 490.4 | 397.2 | 382.5 | 434.4 | 2,085.6 |
| build machine, busy | 442.0 | 593.5 | 472.6 | 474.8 | 554.8 | 2,537.7 |
| build machine, busiest | 512.7 | 548.9 | 542.2 | 487.0 | 574.3 | 2,665.1 |

All five hold the same number of tests in each part. In the busy run the second part is the time of its repeat, after it had been cut. In the busiest run one test of the third part failed; its time is taken as it was. On pull request 543 the second part was cut at 600 seconds on the hosted runners with no failed test shown, and passed on the repeat after 596.0 seconds. The same day the fifth part was cut on the build machine at 97 per cent of its tests. A cut part proves nothing about the tests it did not reach.

**Five parts cannot meet both machines.** The busiest run gives 533 seconds for each of five parts even when they are shared perfectly; four fifths of the limit are 480. A table made for the hosted runners alone brings the fullest hosted part to about 385 seconds and the fullest local one to about 609. These two numbers, and all in the next table, are estimates: a file's time is scaled by the part in which it ran.

| Parts, shared as in item 3 | hosted 541 | hosted 542 | quiet | busy | busiest |
|---|---|---|---|---|---|
| fullest of five | 376.9 | 387.0 | 433.1 | 534.1 | 577.8 |
| fullest of six | 325.2 | 341.8 | 355.8 | 444.1 | 473.7 |

The estimates do not hold the start of a sixth process. No run in six parts has been made yet; the first ones, on a hosted machine and on the build machine, are the proof.

## Decision

1. **Six parts.** The product suite is `python-product-1` through `python-product-6`. Each collects `product/tests` with `-p pytest_custodian_part --product-part N`. Whole files stay together.
2. **Two files of measured parts.** `scripts/product_part_hosted.json` holds one green hosted run and `scripts/product_part_local.json`, in the same form, one green run on the build machine: the seconds of each part, the commit, and the files that each part held.
3. **The weight and the table.** A file's time on a machine is estimated as decision 0268 item 3 defines it. Its share is that time divided by the sum over all files, and its weight is the larger of its two shares. So neither machine leads: a file counts by the machine on which it is dearer. The table is built from these weights by the unchanged rule of decision 0222 item 2, by the generator alone. No line is edited by hand.
4. **Four fifths on both.** The guard adds the estimated times of each part for each of the two files and fails when one stands above 480 of its 600 seconds, naming the machine and the part. After the first green run of a new table on a machine, the file of that machine is written anew from it, and the table with it.
5. **When a local part passes four fifths in a run,** the run stays valid as long as it is green and within its limit. The number is written down as open item, the local file is written anew from a green run, and the table is built again. No limit is raised. When six parts no longer hold, that takes a further record.
6. **The durations** hold every product test file of the tree they were made for, 202 of them. A file that joins later has no time: the guard warns, names the file and the command, and the fallback of item 7 places it until it is measured. Files measured later in a run of their own come from another state of the machine; only their size against each other counts, since the measured parts scale them.
7. **The fallback.** A file the table does not name is assigned by the SHA-256 of its repository-relative POSIX path modulo 6, plus one.
8. **What does not change.** Every suite limit stays as [decision 0156](0156-suite-limits-under-shared-load.md) sets it. No product test, assertion or bound changes, and the required check `tests` keeps its name. The custodian, guard and web parts are untouched.

## What stays open

The generator has a new form, `scripts/custodian_part_table.py --parts 6 --product-weights DURATIONS HOSTED LOCAL --output FILE [--durations-output FILE] [JUNIT ...]`. AGENTS.md rule 44 lists the commands of this repository and holds the older form alone. This record does not change that rule. Until the owner has the new form added there, it is run by the tests and by the lead who holds the task that rebuilds the table.

## The next repair

`product/tests/test_point_context_http.py` alone is estimated at 473.7 seconds in the busiest run. It stands alone in part one. Files stay whole, so no number of parts brings its part lower. Its own preparation is the next thing to repair, in a piece of its own.

## Tests

- Everything that decisions 0267 and 0268 ask, for six parts.
- The committed table is the one that the generator gives from the three committed files. A table from the plain seconds, a file moved by hand, exchanged seconds and the smaller share in place of the larger are each refused.
- Each machine's four fifths are asked, and the refusal names the machine.
- Without the new option the generator writes the same bytes as before, the custodian table included.

## What would change this decision

A further record is required to change the part count, the fallback, the four fifths, a limit or the weight of a file.

## Sources

- Decisions [0156](0156-suite-limits-under-shared-load.md), [0222](0222-the-product-suite-runs-in-three-parts-by-measured-time.md), [0267](0267-the-product-suite-runs-in-four-parts-by-measured-time.md) and [0268](0268-the-product-suite-runs-in-five-parts-and-each-stays-below-four-fifths.md).
- [Document 12](../12_TESTING_AND_QUALITY.md), section 2.1, and [OPEN_ITEMS.md](../../OPEN_ITEMS.md), OI-571.
- The five runs, with their commits, stand in `PROGRESS.md` under the heading of this record.
