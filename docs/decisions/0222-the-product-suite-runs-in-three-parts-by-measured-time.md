# Decision 0222: The product suite runs in three parts by measured time

| | |
|---|---|
| Status | Ordered by lead 1 on 2026-12-24. It takes effect when this record merges after an independent read by a maker other than its writer |
| Date | 2026-12-24 |
| Owner | The owner |
| Decided by | Lead 1's order of 2026-12-24 for the product suite, following the design of [decision 0206](0206-the-guard-suite-runs-in-three-parts-by-measured-time.md) |
| Amends | The suite table of `scripts/run_tests.py` (sixteen suites become seventeen); the suite matrix of `.github/workflows/ci.yml` and its pinned hash; README.md's sentence on the suites; document 12 section 2.1; the product clause of [decision 0109](0109-the-product-suite-runs-in-two-named-parts.md); the last sentence of item 4 of [decision 0206](0206-the-guard-suite-runs-in-three-parts-by-measured-time.md) |
| Purpose | Give every product part the same measured work, so the longest product suite finishes sooner when the parts run beside each other. |
| Read first | AGENTS.md rules 12, 36, 37 and 44; decisions 0109, 0156, 0157 and 0206; document 12 section 2.1 |

## Amendment — decision 0267

[Decision 0267](0267-the-product-suite-runs-in-four-parts-by-measured-time.md) makes the three product parts of this record four and rebuilds the table from a new measurement. The table's form, the generator, the whole-module rule, the refusals and the limit of 600 seconds for each part are unchanged; the fallback is modulo 4. The text below remains historical.

## Context

The hosted check `suite (python-product-2)` met its limit of 600 seconds on the run of train twelve, in the second in which its last test ended. No test failed. The two product parts were cut by a hash of the file name, so one of them held far more work than the other. The guards and the custodian suite are already cut by measured time (decisions 0157 and 0206). This record makes the product suite the third suite of the same table form.

Lead 1's timing run of both present parts on this tree, 24 December from 04:13, ran both parts beside each other at low priority: 4,800 cases (4,799 passed, 1 skipped) in 175 modules, and 1,000.867 seconds of summed case times. The two packet junit files are reduced copies of that run: class, name and time of each case, nothing else. Their SHA-256 values are `0ca6ab4ec9ee23beb9404e6ff44baa1d08ae273d15a3d0a3a2608af76c930f25` and `113620207d1a58a3ece5aabf662c3cfef35d33f765462fc5de65a5b75bcd4985`. Greedy longest-first over exact decimal sums with three parts gives 54, 64 and 57 modules and 333.623, 333.622 and 333.622 seconds of summed testcase time. The largest module is `product/tests/test_mounted_browser.py` with 236.805 seconds. Each part stays at or below the largest module plus one third of the sum.

A stopped run is not a finished time. The hosted `python-product-2` check of train twelve stopped at its 600-second limit; that figure is not a completed duration of the suite.

## Decision

1. **The table.** `scripts/product_part_table.json` is one JSON object with exactly the keys `format` (the integer 1), `parts` (an integer), `inputs` (a list of objects with exactly `name` and `sha256`) and `modules` (repository-relative POSIX paths under `product/tests/`, each ending `.py`, to an integer part). The plugin reads it from its own folder, and only when `--product-part` is given. A missing file, invalid JSON, a repeated key at any object level, a wrong shape, a `format` other than 1, a `parts` value other than the plugin's product count, a part that is not an integer or is outside 1 to `parts`, or a module path outside `product/tests/` or not ending `.py`, is a `pytest.UsageError` with its own message. A boolean is not an integer. The same loader serves the custodian and guards tables, with each refusal naming its own file.
2. **The generator.** `uv run --locked python scripts/custodian_part_table.py --parts N --output FILE [--durations-output FILE] JUNIT [JUNIT ...]` builds that document. The generator is unchanged. A testcase belongs to the module whose `classname`, split on dots, runs up to and including the first component matching `test_*` or `*_test`, joined with `/` and suffixed `.py`. Times are summed as `decimal.Decimal` of each time string. Modules are sorted by summed time descending, then path ascending; each goes to the part with the smallest running total, and a tie goes to the lowest part number. The table is not edited by hand.
3. **Three parts.** The product suite is `python-product-1` through `python-product-3`. Each collects `product/tests` with `-p pytest_custodian_part --product-part N`. Whole modules stay together. Deselected items are still reported through pytest's own hook. An empty part is still a usage error. The committed table of this decision places 54, 64 and 57 modules in parts 1 to 3. Each part keeps the unchanged limit of 600 seconds.
4. **The fallback.** A module the table does not name is assigned by the SHA-256 of its repository-relative POSIX path modulo 3, plus one. The custodian parts keep their table and their SHA-256 fallback modulo 7. The guard parts keep their table and their SHA-256 fallback modulo 3.
5. **A rebuild.** Replacing the table is a documents-and-table change made by running the generator on a new green junit file. The table is not edited by hand. The optional `--durations-output FILE` on the generator command writes compact evidence: the input names and sha256 values, and each module's exact summed seconds as a string. `scripts/product_part_durations.json` is that evidence for the committed table; its test checks `inputs` against the table and regenerates the complete `modules` mapping from the seconds.
6. **What does not change.** Every suite limit stays as [decision 0156](0156-suite-limits-under-shared-load.md) sets it: 600 seconds for each product part, on every runner. No product test, assertion, bound, planted case or required check name changes. The hosted job cap stays 150 minutes. More hosted runners start beside each other. The exact-union guard and its plants stay, now for the three product parts.

## Tests

- **The table.** The committed table's `parts` equals the plugin's product count and the number of product suite rows, and every part from 1 to 3 holds at least one module.
- **The real collection.** The three parts are disjoint, their union equals the unsplit collection by test id and by count, and each collected module is in the part the table names, or in its SHA-256 part when the table lacks it.
- **The absent module.** An invented table that names some fixture modules and leaves one out still collects every test once; the left-out module's tests are in the part the SHA-256 rule gives it. A new module the table lacks still runs exactly once.
- **The refusals.** Each refusal of the loader has its own negative test and its own message.

The time of each part and the sum of the test counts are measured by lead 1 before the merge and stand in `PROGRESS.md`. This record does not claim those real runs.

## What would change this decision

A further decision record is required to change the part count, the fallback, or a limit. A new green junit file rebuilds the table by the generator under item 5; it does not by itself change this decision.

## Sources

- Lead 1's order of 2026-12-24 for the product suite.
- [Decision 0206](0206-the-guard-suite-runs-in-three-parts-by-measured-time.md), [decision 0157](0157-custodian-parts-balanced-by-measured-time.md) and [decision 0109](0109-the-product-suite-runs-in-two-named-parts.md).
- [Document 12](../12_TESTING_AND_QUALITY.md), section 2.1.
- [PROGRESS.md](../../PROGRESS.md), **S3-support, the product suite runs in three parts by measured time (decision 0222, 2026-12-24)**.
