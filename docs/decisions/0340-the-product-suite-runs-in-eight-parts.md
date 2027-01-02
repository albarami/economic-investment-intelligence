# Decision 0340: The product suite runs in eight parts

| | |
|---|---|
| Status | Proposed, 2027-01-01. It takes effect when this record merges after an independent read by a maker other than its writer |
| Date | 2027-01-01 |
| Owner | Lead 2 |
| Decided by | Lead 2's task brief of 2027-01-01, under decision 0300 item 5, which asks for a further record when six parts no longer hold |
| Amends | [Decision 0300](0300-the-product-suite-runs-in-six-parts-shared-by-the-larger-time.md), items 1 and 7 (six parts become eight; the fallback modulus becomes eight); the suite table of `scripts/run_tests.py`; the suite matrix of `.github/workflows/ci.yml`; README.md's suite sentence and document 12 section 2.1 (twenty-one suites become twenty-three) |
| Purpose | Divide the same product cases into eight whole-file parts while keeping every limit, bound and required check. |
| Read first | AGENTS.md rules 12, 36, 37 and 44; decision 0300; document 12 section 2.1 |

## Context

The lead's task brief reports that product part six reached its 600-second limit twice under load on the build machine; its hosted run took 405 seconds. No case was reported to hang: the sum of the work has grown.

The same brief gives these estimates, sharing files by the recorded seconds and scaling to a quiet run on the build machine:

| Number of parts | Fullest part, estimated seconds |
|---|---|
| Six | 445 |
| Seven | 382 |
| Eight | 355 |
| Nine | 355 |

These are estimates, not runs of those divisions. At eight parts the longest single file alone is the fullest part, so a ninth part brings no estimated improvement. They do not prove that eight parts hold the limit. No run of eight whole parts has been made; the lead's first green runs on both machines are the proof.

## Decision

1. **Eight parts.** Amend decision 0300 item 1: the product suite is `python-product-1` through `python-product-8`. Each collects `product/tests` with `-p pytest_custodian_part --product-part N`. Whole files stay together. Parts seven and eight follow part six in the sequential runner and the hosted matrix.
2. **The fallback.** Amend decision 0300 item 7: a file the table does not name is assigned by the SHA-256 of its repository-relative POSIX path modulo 8, plus one.
3. **The table comes from the generator alone.** Run `scripts/custodian_part_table.py --parts 8 --product-weights scripts/product_part_durations.json scripts/product_part_hosted.json scripts/product_part_local.json --output scripts/product_part_table.json`. The three committed evidence files remain byte for byte unchanged for this division. They describe six-part runs; their original part numbers scale each file's seconds independently of the eight output parts. No table line is edited by hand.
4. **What stays.** Decision 0300 items 2 to 6 and 8 remain unchanged: both machine files, the larger dimensionless share as weight, deterministic whole-file placement, the four-fifths bound on both machines, durations and untimed-file warnings, every limit and every case. Each product part still has a 600-second limit and a 480-second estimated budget. The required check `tests` keeps its name and refuses missing, failed, cancelled or skipped parts. The custodian, guard and web divisions are untouched.
5. **New measurements.** The first green run of eight parts on each machine writes that machine's measured-parts file anew, with its commit, seconds and modules, and rebuilds the table with it, as decision 0300 item 4 requires. This change claims neither a completed eight-part run nor measured compliance with the limit.

## Tests

- The runner, plugin, committed table, workflow matrix and document 12 agree on eight parts, and all product limits remain 600 seconds.
- Six-part timing evidence builds an eight-part table without changing any file's seconds or the measured totals of its original part. The committed bytes reproduce through the existing generator.
- The unsplit product collection is unchanged. The eight disjoint, nonempty parts hold every case exactly once, with no uncollected module, no split module, the same balance bound and four-fifths check on both machines.
- The modulo-eight fallback and rejection of out-of-range parts hold. A forgotten matrix part fails the required check even if the remaining jobs succeed.

## What would change this decision

A further record is required to change the part count, fallback, four-fifths bound, any limit, whole-file rule or weight. A measured over-budget part is handled under decision 0300 item 5; a green run stays valid within its unchanged limit, and no limit is raised.

## Sources

- The lead's eight-part task brief, 2027-01-01, for the two local cuts, the hosted 405 seconds and the explicitly estimated comparison of six through nine parts.
- [Decision 0300](0300-the-product-suite-runs-in-six-parts-shared-by-the-larger-time.md), items 1 to 8, for the unchanged evidence, weights, budgets and limits.
- [Document 12](../12_TESTING_AND_QUALITY.md), section 2.1; `scripts/product_part_durations.json`, `scripts/product_part_hosted.json` and `scripts/product_part_local.json`, for the generator inputs.
