# Decision 0157: Custodian parts are balanced by measured module time

| | |
|---|---|
| Status | Accepted, 2026-12-04 |
| Amended by | [Decision 0342](0342-the-custodian-suite-runs-in-ten-parts.md) items 1 and 2 amend items 3 and 4 below. |
| Date | 2026-12-04 |
| Owner | The owner |
| Decided by | The observer's decision of 2026-12-04 20:02 for the owner. Item 2 is quoted exactly below this table |
| Amends | [Decision 0097](0097-custodian-shard-headroom.md) item 1 (the SHA-256 modulo 5 assignment becomes the fallback for a module the table lacks, modulo 7); the sentence of [decision 0109](0109-the-product-suite-runs-in-two-named-parts.md) that the split is by path and not by duration, for the custodian parts only; document 12 section 2.1 |
| Purpose | Give every custodian part the same measured work, so a quiet run stays inside the existing limit. |
| Read first | AGENTS.md rules 12, 36, 37 and 44; decisions 0097, 0101 and 0109; document 12 section 2.1 |

The observer's item 2, quoted exactly:

    2. Balance the parts by measured time.
       - A small PATH task, S2-PARTBAL.b1: replace the hash assignment with a committed module-to-part table built from per-module durations of one green run (greedy longest-first). Unknown or new modules fall back to the hash.
       - Target: every part at most 60% of its limit on a quiet machine, which means about 7 custodian parts, or 5 well-balanced ones if the numbers allow.
       - Unchanged: the exact-union guard (scripts/tests/test_custodian_parts.py: union equals collection, no overlap, equal count) and its plants for dropped, duplicated and empty parts. Add one plant: a module missing from the table still runs.

## Context

On a quiet machine the five hash parts were uneven. Custodian part 5 took 1,544.0, 1,544.9, 1,611.9 and 1,744.6 seconds (86 to 97 percent of the 1,800-second limit). Custodian part 2 took 1,476.9 seconds, custodian part 1 took 793.5 seconds and custodian part 4 took 897 seconds.

One green measured run of the five hash parts on this base, seed 2473469109, passed 22,419 tests, failed none and skipped none, across 450 modules. The summed testcase times were 684.7, 1,476.3, 1,095.5, 923.7 and 1,499.4 seconds (5,679.5 seconds in all), taken under shared-machine load; only the proportions are used. Greedy longest-first over exact decimal sums with seven parts gives 811.36 seconds of summed testcase time per part. The quiet prediction is 857 seconds per part, 47.6 percent of the 1,800-second limit. Six parts would sit near 63 percent once the observed rerun spread and the fixed overhead of about 20 to 24 seconds per part are allowed; seven parts stay near 55 percent with the same allowances.

## Decision

1. **The table.** `scripts/custodian_part_table.json` is one JSON object with exactly the keys `format` (the integer 1), `parts` (an integer), `inputs` (a list of objects with exactly `name` and `sha256`) and `modules` (repository-relative POSIX paths under `custodian/tests/`, each ending `.py`, to an integer part). The plugin reads it from its own folder, and only when `--custodian-part` is given. A missing file, invalid JSON, a repeated key at any object level, a wrong shape, a `format` other than 1, a `parts` value other than the plugin's custodian count, a part that is not an integer or is outside 1 to `parts`, or a module path outside `custodian/tests/` or not ending `.py`, is a `pytest.UsageError` with its own message. A boolean is not an integer.
2. **The generator.** `uv run --locked python scripts/custodian_part_table.py --parts N --output FILE JUNIT [JUNIT ...]` builds that document. A testcase belongs to the module whose `classname`, split on dots, runs up to and including the first component matching `test_*` or `*_test`, joined with `/` and suffixed `.py`. A classname with no such component is refused. Times are summed as `decimal.Decimal` of each time string, never as a float; summation and assignment share a local context whose precision spans the smallest input exponent through the largest adjusted exponent plus a term-count carry allowance, with sufficient exponent limits and traps for `Inexact` and `Rounded`, independently of the ambient context; a span beyond the platform Decimal context limits refuses with `testcase times exceed exact decimal context limits`, and sorting uses exact comparisons without unary negation. A missing, negative, non-finite or unparsable time is refused, as is a module that appears in more than one input file, an input with no testcase, `--parts` below 1, more parts than modules, and a result that leaves a part empty. Modules are sorted by summed time descending, then path ascending; each goes to the part with the smallest running total, and a tie goes to the lowest part number. The output uses `ensure_ascii`, indent 2 and a final newline, with `modules` sorted by path. The same inputs give the same bytes.
3. **Seven parts.** The custodian suite is `python-custodian-1` through `python-custodian-7`. Whole modules stay together. Deselected items are still reported through pytest's own hook. An empty part is still a usage error. The committed table of this decision places 62, 76, 61, 62, 63, 63 and 63 modules in parts 1 to 7.
4. **The fallback.** A module the table does not name is assigned by the SHA-256 of its repository-relative POSIX path modulo 7, plus one. The product parts stay on that SHA-256 rule modulo 2.
5. **A rebuild.** Replacing the table is a documents-and-table change made by running the generator on a new green junit set. The table is not edited by hand. The optional `--durations-output FILE` on the generator command writes compact evidence: the input names and sha256 values, and each module's exact summed seconds as a string. `scripts/custodian_part_durations.json` is that evidence for the committed table; its test checks `inputs` against the table and regenerates the complete `modules` mapping from the seconds.
6. **What does not change.** Every suite limit stays as [decision 0156](0156-suite-limits-under-shared-load.md) sets it: 3,600 seconds for each custodian part, now each of the seven, and 2,400 seconds on a GitHub-hosted runner. The hosted job cap stays 150 minutes. The product split, its two parts and its 600-second limit stay. The exact-union guard and its plants stay.

## Tests

- **The table.** The committed table's `parts` equals the plugin's custodian count and the number of custodian suite rows, and every part from 1 to 7 holds at least one module.
- **The real collection.** The seven parts are disjoint, their union equals the unsplit collection by test id and by count, and each collected module is in the part the table names, or in its SHA-256 part when the table lacks it.
- **The absent module.** An invented table that names some fixture modules and leaves one out still collects every test once; the left-out module's tests are in the part the SHA-256 rule gives it. Deselecting a module the table lacks fails the coverage check. Keeping that module in every part fails the overlap check.
- **The generator.** Invented junit fixtures prove the classname rule, the exact sum, the greedy order, both tie-breaks and byte-identical output. One property test keeps zero durations and checks that every successfully generated table fills every part, names every module once, and keeps the largest part at or below the largest module plus the average part; exactly when the greedy result leaves a part empty, `build_table` raises `assignment has an empty part`.
- **The refusals.** Each refusal of the loader and of the generator has its own negative test and its own message.

## What would change this decision

A further decision record is required to change the part count, the fallback, a limit, or the product split. A new green junit set rebuilds the table by the generator under item 5; it does not by itself change this decision.

## Sources

- The observer's decision of 2026-12-04 20:02 for the owner, item 2, quoted above.
- [Decision 0097](0097-custodian-shard-headroom.md) item 1, [decision 0101](0101-custodian-part-hang-guard-and-suite-job-cap.md) and [decision 0109](0109-the-product-suite-runs-in-two-named-parts.md).
- [Document 12](../12_TESTING_AND_QUALITY.md), section 2.1.
- [PROGRESS.md](../../PROGRESS.md), **S2-PARTBAL — custodian parts balanced by measured time (decision 0157)**.
