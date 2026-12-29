# Decision 0268: The product suite runs in five parts, and each stays below four fifths of its limit

| | |
|---|---|
| Status | Proposed, 2026-12-26. It takes effect when this record merges after an independent read by a maker other than its writer |
| Date | 2026-12-26 |
| Owner | Lead 1 |
| Decided by | Lead 1's order of 2026-12-26 for a better division of the product parts, under the terms of [decision 0267](0267-the-product-suite-runs-in-four-parts-by-measured-time.md), which asks for a record before the part count changes |
| Amends | Decision 0267, items 1 to 3 and its tests (four parts become five); the suite table of `scripts/run_tests.py` (eighteen suites become nineteen); the suite matrix of `.github/workflows/ci.yml` and its pinned hash; README.md's sentence on the suites; document 12 section 2.1 |
| Purpose | Leave room between each product part and its unchanged limit, on the hosted runners and on the build machine alike. |
| Read first | AGENTS.md rules 12, 36, 37 and 44; decisions 0156, 0222 and 0267; document 12 section 2.1 |

## Amendment — decision 0300

[Decision 0300](0300-the-product-suite-runs-in-six-parts-shared-by-the-larger-time.md) makes the five product parts of this record six, weighs each file by the larger of its shares in one hosted and one local run, and lets the guard ask both machines. The whole-module rule, the refusals, the four fifths and the limit of 600 seconds for each part are unchanged; the fallback is modulo 6. The text below remains historical.

## Context

The four parts of decision 0267 are equal by the times of one run on the build machine. Two later measurements of 26 December show that this is not enough:

- On the hosted runners the four parts took 476.5, 567.7, 295.2 and 394.6 seconds. The second part used 95 per cent of its limit, because the browser tests that it holds take longer there.
- On the build machine, beside other work, they took 569.5, 560.2 and 565.7 seconds, and the fourth was cut at 600 seconds with no failed test shown; it ran on four processors. Repeated on the same commit and seed, alone and on eight processors, it passed in 531 seconds. Both things changed at once, so the gain is not divided between them.

Moving modules between four parts does not repair both. With the two modules `test_mounted_release_http.py` and `test_kept_layers.py` moved from the second part to the third, the second takes about 470 seconds on the hosted runners, but the third takes about 662 on the build machine beside other work. Divided by the hosted times, one part would take about 690 seconds on the build machine; divided by the larger of both times, two parts stay above four fifths of the limit on the hosted runners and all four near it on the build machine. The unchanged generator with five parts gives about 418 seconds for the longest part on the hosted runners and about 465 on the build machine. These are estimates: a module's time is scaled by the part in which it ran. The first measurement of the five parts on the build machine keeps the processors of each part fixed and writes them down, with the time spent waiting for a processor and for the disk.

**Brought onto the main branch of 28 December 2026.** On the head of pull request 532 the four hosted product jobs took 641, 553, 430 and 495 seconds, whole job, preparation included; these are not the seconds of the tests alone and are not used in the file of item 3. Eleven product test modules are new since the measurement: `test_address_search_off_the_loop`, `test_api_edition`, `test_kept_for_life`, `test_kept_growth`, `test_licence_method`, `test_make_area_same_answers`, `test_place_count_withheld`, `test_pressed_spot_speed`, `test_release_off_the_loop`, `test_store_not_on_the_loop` and `test_switch_interval`. No seconds of theirs are recorded, so the table does not name them and item 5 places them: one, five, one, two and two in parts one to five. The guard of item 4 does not see them until item 4's new file is written from the first hosted run of five parts; the second part is the one to look at then. On the hosted run of main `9a1af6827590`, the commit under this change, the second of the four parts was cut at its limit of 600 seconds with no failed test shown; the same part had passed on the head of pull request 533 (OI-571).

## Decision

1. **Five parts.** The product suite is `python-product-1` through `python-product-5`. Each collects `product/tests` with `-p pytest_custodian_part --product-part N`. Whole modules stay together.
2. **The table.** `scripts/product_part_table.json` is built by the unchanged rule of decision 0222 item 2 for five parts from the seconds that `scripts/product_part_durations.json` holds already. No time is measured again for it and no line is edited by hand.
3. **The hosted times.** `scripts/product_part_hosted.json` holds the seconds of each product part of one green hosted run, the commit of that run, and the modules that each part held in it. A module's hosted time is estimated from its committed seconds, scaled by the part in which it ran.
4. **Four fifths.** A guard test adds the estimated hosted times of each part of the committed table and fails when one stands above 480 of its 600 seconds. After the first hosted run of a new table the file is written anew from that run.
5. **The fallback.** A module the table does not name is assigned by the SHA-256 of its repository-relative POSIX path modulo 5, plus one.
6. **What does not change.** Every suite limit stays as [decision 0156](0156-suite-limits-under-shared-load.md) sets it: 600 seconds for each product part, on every runner. No product test, assertion, bound or required check name changes. The table's form, its refusals, the exact-union guard and its planted violations stay, now for the five product parts. The custodian, guard and web parts are untouched.

## Tests

- Everything that decision 0267 asks, for five parts (`scripts/tests/test_product_parts.py`).
- The table of decision 0267 is refused by the new guard, because its second part stands above four fifths; a file with a part, a module or a time missing, repeated or of another kind is refused by its own words.
- The required check `tests` fails when the fifth part is missing from the matrix, and when the matrix job ends other than with success, as it does when any part fails.

## What would change this decision

A further decision record is required to change the part count, the fallback, the share of four fifths or a limit.

## Sources

- [Decision 0267](0267-the-product-suite-runs-in-four-parts-by-measured-time.md), [decision 0222](0222-the-product-suite-runs-in-three-parts-by-measured-time.md) and [decision 0156](0156-suite-limits-under-shared-load.md).
- [Document 12](../12_TESTING_AND_QUALITY.md), section 2.1, and [OPEN_ITEMS.md](../../OPEN_ITEMS.md), OI-537.
- The two measurements stand in `PROGRESS.md` under the heading of this record.
