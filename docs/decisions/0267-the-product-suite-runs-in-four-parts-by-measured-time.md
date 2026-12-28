# Decision 0267: The product suite runs in four parts by measured time

| | |
|---|---|
| Status | Ordered by lead 1 on 2026-12-26. It takes effect when this record merges after an independent read by a maker other than its writer |
| Date | 2026-12-26 |
| Owner | The owner |
| Decided by | Lead 1's order of 2026-12-26 for the product suite, under the terms of [decision 0222](0222-the-product-suite-runs-in-three-parts-by-measured-time.md), which asks for a record before the part count changes |
| Amends | Decision 0222, items 1 to 4 and its tests (three parts become four); the suite table of `scripts/run_tests.py` (seventeen suites become eighteen); the suite matrix of `.github/workflows/ci.yml` and its pinned hash; README.md's sentence on the suites; document 12 section 2.1 |
| Purpose | Keep every product test running once under its unchanged limit now that the page of answers on the map adds its tests. |
| Read first | AGENTS.md rules 12, 36, 37 and 44; decisions 0156 and 0222; document 12 section 2.1 |

## Amendment — decision 0268

[Decision 0268](0268-the-product-suite-runs-in-five-parts-and-each-stays-below-four-fifths.md) makes the four product parts of this record five, rebuilds the table from the same committed seconds and adds a hosted-time guard at four fifths of each suite limit. The table form, generator, whole-module rule, refusals and limit of 600 seconds for each part are unchanged; the fallback is modulo 5. The text below remains historical.

## Context

The committed table was measured on 24 December. Since then sixteen test files joined `product/tests` that the table does not name, so a hash placed them, not their time. The heaviest of them, `product/tests/test_point_context_http.py`, now takes longer than any other product file.

Three things were measured on 26 December:

- On the build machine, in a whole test beside other work, the third product part was cut at its limit of 600 seconds. No test of it had failed.
- On the build machine, run beside each other on three processors each, the three parts took 571, 443 and 788 seconds, and every test passed. That is longer than the limit for one of them.
- On the hosted runners the three parts of the last merged change took 417, 284 and 315 seconds, without the tests of the page. Two hosted runs of the same day differ by about 15 per cent.

Three balanced parts would hold on the hosted runners with little room and would not hold safely on a shared build machine. Four parts hold on both.

## Decision

1. **Four parts.** The product suite is `python-product-1` through `python-product-4`. Each collects `product/tests` with `-p pytest_custodian_part --product-part N`. Whole modules stay together.
2. **The table.** `scripts/product_part_table.json` and `scripts/product_part_durations.json` are rebuilt by the unchanged generator of decision 0222 item 2 with `--parts 4`, on the junit files of one green run of every product test: 5,875 cases, 5,874 passed and one skipped for the standing reason OI-10. That run was made on the tree before this change, whose files under `product/` are the same. The table places 44, 54, 46 and 47 modules in parts 1 to 4, 1,789.997 seconds of summed case times in all, 447.5 seconds in each part on the build machine under load.
3. **The fallback.** A module the table does not name is assigned by the SHA-256 of its repository-relative POSIX path modulo 4, plus one.
4. **What does not change.** Every suite limit stays as [decision 0156](0156-suite-limits-under-shared-load.md) sets it: 600 seconds for each product part, on every runner. No product test, assertion, bound or required check name changes. The table's form, its refusals, the exact-union guard and its planted violations stay, now for the four product parts. The custodian and guard parts are untouched.

## Tests

- The four parts are disjoint, their union equals the unsplit collection by test id and by count, and each collected module is in the part the table names, or in its SHA-256 part when the table lacks it (`scripts/tests/test_product_parts.py`).
- Each planted violation is refused by its own clause: an overlap, a missing part of the whole, a wrong count, an empty part, a missing part, one part too many, a module in two parts and a test file that no part collects.
- The table lists every product test file of this tree, and the durations reproduce the table.

The measured times stand in `PROGRESS.md`. The first hosted times of the four parts are read before the merge.

## What would change this decision

A further decision record is required to change the part count, the fallback or a limit. A new green junit file rebuilds the table by the generator under decision 0222 item 5.

## Sources

- [Decision 0222](0222-the-product-suite-runs-in-three-parts-by-measured-time.md) and [decision 0156](0156-suite-limits-under-shared-load.md).
- [Document 12](../12_TESTING_AND_QUALITY.md), section 2.1.
- [PROGRESS.md](../../PROGRESS.md), **The product suite runs in four parts by measured time (decision 0267, 2026-12-26)**.
