# Decision 0213: The suite web-checks runs in two parts

| | |
|---|---|
| Status | Ordered by lead 1 on 2026-12-23. It takes effect when this record merges after an independent read by a maker other than its writer |
| Date | 2026-12-23 |
| Owner | The owner |
| Decided by | Lead 1's order of 2026-12-23 for the web checks, in the form of [decision 0206](0206-the-guard-suite-runs-in-three-parts-by-measured-time.md) |
| Amends | The suite table of `scripts/run_tests.py` (fifteen suites become sixteen); the suite matrix of `.github/workflows/ci.yml` and its pinned hash; [decision 0156](0156-suite-limits-under-shared-load.md) where it names the suite `web-checks`; README.md's sentence on the suites; document 12 section 2.1 |
| Purpose | Run the web checks in two parts beside each other, so that each part has more room inside its limit on a slow machine and a pull request waits less. |
| Read first | AGENTS.md rules 12, 36, 37 and 44; decisions 0156 and 0206; document 12 section 2.1 |

## Amendment — decision 0312

[Decision 0312](0312-the-opening-browser-run-is-a-web-part-of-its-own.md) moves the opening browser run `web/scripts/tests/opening-browser.node-test.mjs` out of `web-checks-2` into `web-checks-3`. The contract file `opening-browser-contract.node-test.mjs` stays in `web-checks-2`. It amends items 1 and 2 below. The text below remains historical.

## Amendment — decision 0215

[Decision 0215](0215-two-test-files-join-the-web-checks.md) puts the two files of `web/tests/node/` into `web-checks-1` and into `npm run test:checks`. It amends items 1, 2 and 6 below, and the sentence of item 5 that `npm run test:checks` is unchanged. The text below remains historical.

## Context

The suite `web-checks` ran all Node test files of the web checks in one row: 69 files at commit `c20c65a3769a`, the base of this record. It was the longest wait of a pull request.

The hosted check `suite (web-checks)` was stopped at its limit of 1,942 seconds twice, on a machine that ran at half speed. No test failed. A stopped run is not a finished time. Finished runs took 1,406.9 seconds (train eight), 1,434.6 seconds (pull request 493) and 1,356.8 seconds (commit `a1f177db6b70`).

Lead 1 also measured single files in local runs. One local run of the whole suite took 1,276.7 seconds. Three files are long; the other 66 are small.

| File under `web/` | Time (s) | Measured in |
|---|---:|---|
| `spikes/performance/tests/run.node-test.mjs` | 541.9 | that whole local run |
| `scripts/tests/remote-check-browser.node-test.mjs` | 492.2 | that whole local run |
| `scripts/tests/opening-browser.node-test.mjs` | 421.3 | a local run of another working copy |

## Decision

1. **Two parts.** The suite `web-checks` becomes `web-checks-1` and `web-checks-2`, in its place in the suite table. Each part is of kind `node`, runs in `web/`, keeps at most two test files beside each other (`--test-concurrency=2`) and has the limit of 1,942 seconds that the suite had. The hosted matrix holds both names, so each part has a hosted machine of its own.

   | Part | Folders under `web/` and their files at the base | Files |
   |---|---|---:|
   | `web-checks-1` | `spikes/performance/tests/` (23), `spikes/glyphs/tests/` (6), `tests/credit-place/` (2) | 31 |
   | `web-checks-2` | `scripts/tests/` (38) | 38 |

2. **The folder rule.** A test file belongs to the part that names its folder. This puts the performance browser run in part 1 and the two other long files in part 2. Each of the four folders is in one part only, so a new file in one of them falls into exactly one part by itself. For this reason no table of files is needed, and none has to be kept up to date. The guard parts of decision 0206 need their table because all their modules lie in one folder.
3. **The file named first.** Each row names its longest browser run first. Node sorts the files that it selects, so this word does not decide which file starts first.
4. **Moving a small file.** A small file can move to the other part by a change of the two rows only: one row names the file, and the other leaves it out of its glob. The proof below reads the rows, so it needs no change.
5. **What does not change.** No Node test file changes and none is divided, so every test, assertion, bound and planted case of the web checks stays, and so do the suite kind and the limit. `npm run test:checks` is unchanged and still runs all the files. The setup steps, the hosted job cap of 150 minutes and the six required check names stay. The required check `tests` still needs every suite of the table, so it cannot pass while one part did not run. The guard tests that named the one row now name the two parts.
6. **Two files outside the parts.** `web/tests/node/opening-server.node-test.mjs` and `web/tests/node/question-lab.node-test.mjs` run in no suite. That was so before this record, and this record does not change it. The proof names these two and refuses any other Node test file outside the four folders.
7. **Measured before the merge.** The writer of this record did not run the parts, so it gives no time for a part. Before it merges, lead 1 runs `./eii test --seed 2026111201 --suite web-checks-1` and `./eii test --seed 2026111201 --suite web-checks-2` and measures the time of each part and the sum of their test counts. The suite held 1,065 tests at the base. The results stand in `PROGRESS.md`.

## Tests

- **The partition.** `scripts/tests/test_web_parts.py` lets Node list the files that each row selects, with the glob and the exclusion of Node's own test runner, and runs none of them. The two lists share no file. Together they are exactly the files that the words of `npm run test:checks` select, and exactly the `*.node-test.mjs` files in the four folders. A part without a file is refused.
- **The rows.** Both parts have the same kind, folder, flag and limit. A flag that hides tests in one part is refused.
- **The workflow.** It holds both names once, in the order of the table. `scripts/ci_aggregate.py` refuses a workflow that lacks one of them.
- **A new file.** On an invented folder, one new file in each of the four folders falls into exactly one part of the real rows.
- **The planted cases.** On an invented folder, each of these is refused with its own message: a file that no part selects, a file that both parts select, a part without a file, and a test file deeper in one of the four folders that no word reaches.

## What would change this decision

A further division of the web checks needs a further decision record.

## Sources

- Lead 1's order of 2026-12-23 for the web checks, with lead 1's measurement of the stopped, finished and local runs and the count of 1,065 tests.
- The file counts: the list that Node's own glob gives at the base.
- [Decision 0206](0206-the-guard-suite-runs-in-three-parts-by-measured-time.md), and [decision 0156](0156-suite-limits-under-shared-load.md) for the limit of 1,942 seconds.
- [Document 12](../12_TESTING_AND_QUALITY.md), section 2.1.
- [PROGRESS.md](../../PROGRESS.md), **S3-support, the suite web-checks runs in two parts (decision 0213, 2026-12-23)**.
