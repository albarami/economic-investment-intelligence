# Decision 0206: The guard suite runs in three parts by measured time

| | |
|---|---|
| Status | Ordered by lead 1 on 2026-12-23. It takes effect when this record merges after an independent read by a maker other than its writer |
| Date | 2026-12-23 |
| Owner | The owner |
| Decided by | Lead 1's order of 2026-12-23 for the guard suite, following the design of [decision 0157](0157-custodian-parts-balanced-by-measured-time.md) |
| Amends | The suite table of `scripts/run_tests.py` (thirteen suites become fifteen); the suite matrix of `.github/workflows/ci.yml` and its pinned hash; README.md's sentence on the suites; document 12 section 2.1 |
| Purpose | Give every guard part the same measured work, so the longest suite finishes sooner when the parts run beside each other. |
| Read first | AGENTS.md rules 12, 36, 37 and 44; decisions 0109, 0156 and 0157; document 12 section 2.1 |

## Amendment — decision 0222

[Decision 0222](0222-the-product-suite-runs-in-three-parts-by-measured-time.md) replaces the last sentence of item 4 below: the product parts no longer stay on the SHA-256 rule modulo 2. They are assigned by a committed module-to-part table, and a module the table lacks falls back to the SHA-256 rule modulo 3. The text below remains historical.

## Context

The suite `python-guards` was the longest suite of the whole test. One green run of that suite on this tree collected 3,802 test cases, failed none and skipped none, and took 3,559.593 seconds. The packet's junit file is a reduced copy of that run: class, name and time of each case, nothing else. Its SHA-256 is `9a0cb8473ad8e053e98a6be1ee0d4bdc5763419ed9fc234b3c6d36468763dd7a`. The summed testcase times of that copy are 3,553.194 seconds across 187 modules. Greedy longest-first over exact decimal sums with three parts gives 1,184.398 seconds of summed testcase time per part. The largest module is 568.910 seconds. Each part stays at or below the largest module plus one third of the sum (1,753.308 seconds).

## Decision

1. **The table.** `scripts/guards_part_table.json` is one JSON object with exactly the keys `format` (the integer 1), `parts` (an integer), `inputs` (a list of objects with exactly `name` and `sha256`) and `modules` (repository-relative POSIX paths under `scripts/tests/`, each ending `.py`, to an integer part). The plugin reads it from its own folder, and only when `--guards-part` is given. A missing file, invalid JSON, a repeated key at any object level, a wrong shape, a `format` other than 1, a `parts` value other than the plugin's guards count, a part that is not an integer or is outside 1 to `parts`, or a module path outside `scripts/tests/` or not ending `.py`, is a `pytest.UsageError` with its own message. A boolean is not an integer. The same loader serves the custodian table, with each refusal naming its own file.
2. **The generator.** `uv run --locked python scripts/custodian_part_table.py --parts N --output FILE [--durations-output FILE] JUNIT [JUNIT ...]` builds that document. The generator is unchanged. A testcase belongs to the module whose `classname`, split on dots, runs up to and including the first component matching `test_*` or `*_test`, joined with `/` and suffixed `.py`. Times are summed as `decimal.Decimal` of each time string. Modules are sorted by summed time descending, then path ascending; each goes to the part with the smallest running total, and a tie goes to the lowest part number. The table is not edited by hand.
3. **Three parts.** The guard suite is `python-guards-1` through `python-guards-3`. Each collects `scripts/tests` with `-p pytest_custodian_part --guards-part N`. Whole modules stay together. Deselected items are still reported through pytest's own hook. An empty part is still a usage error. The committed table of this decision places 62, 62 and 63 modules in parts 1 to 3.
4. **The fallback.** A module the table does not name is assigned by the SHA-256 of its repository-relative POSIX path modulo 3, plus one. The custodian parts keep their table and their SHA-256 fallback modulo 7. The product parts stay on that SHA-256 rule modulo 2.
5. **A rebuild.** Replacing the table is a documents-and-table change made by running the generator on a new green junit file. The table is not edited by hand. The optional `--durations-output FILE` on the generator command writes compact evidence: the input names and sha256 values, and each module's exact summed seconds as a string. `scripts/guards_part_durations.json` is that evidence for the committed table; its test checks `inputs` against the table and regenerates the complete `modules` mapping from the seconds.
6. **What does not change.** Every suite limit stays as [decision 0156](0156-suite-limits-under-shared-load.md) sets it: 7,200 seconds for each guard part, on every runner. No guard, assertion or required check name changes. The hosted job cap stays 150 minutes. Each guard part needs the full git history (`fetch-depth` 0), because the history tests may land in any part; every other suite keeps depth 1. More hosted runners start beside each other. The exact-union guard and its plants stay, now for the three guard parts.

## Tests

- **The table.** The committed table's `parts` equals the plugin's guards count and the number of guard suite rows, and every part from 1 to 3 holds at least one module.
- **The real collection.** The three parts are disjoint, their union equals the unsplit collection by test id and by count, and each collected module is in the part the table names, or in its SHA-256 part when the table lacks it.
- **The absent module.** An invented table that names some fixture modules and leaves one out still collects every test once; the left-out module's tests are in the part the SHA-256 rule gives it. A new module the table lacks still runs exactly once.
- **The refusals.** Each refusal of the loader has its own negative test and its own message.

## What would change this decision

A further decision record is required to change the part count, the fallback, or a limit. A new green junit file rebuilds the table by the generator under item 5; it does not by itself change this decision.

## Sources

- Lead 1's order of 2026-12-23 for the guard suite.
- [Decision 0157](0157-custodian-parts-balanced-by-measured-time.md) and [decision 0109](0109-the-product-suite-runs-in-two-named-parts.md).
- [Document 12](../12_TESTING_AND_QUALITY.md), section 2.1.
- [PROGRESS.md](../../PROGRESS.md), **S3-support — the guard suite runs in three parts by measured time (decision 0206)**.
