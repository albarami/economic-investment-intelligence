# Decision 0312: The opening browser run is a web part of its own

| | |
|---|---|
| Status | Proposed, 2026-12-30. It takes effect when this record merges after an independent read by a maker other than its writer |
| Date | 2026-12-30 |
| Owner | The owner |
| Decided by | Lead 1's order of 2026-12-30 for the web checks, in the form of [decision 0213](0213-the-suite-web-checks-runs-in-two-parts.md) |
| Amends | [Decision 0213](0213-the-suite-web-checks-runs-in-two-parts.md) items 1 and 2; the suite table of `scripts/run_tests.py` (twenty suites become twenty-one); the suite matrix of `.github/workflows/ci.yml` and its pinned hash; README.md's sentence on the suites; `web/README.md`; document 12 section 2.1 |
| Purpose | Give the opening browser run a suite, and so a hosted machine, of its own, without raising a limit and without leaving a test out. |
| Read first | AGENTS.md rules 12, 36, 37 and 44; decisions 0156, 0213 and 0215; document 12 section 2.1 |

## Context

The hosted check `suite (web-checks-2)` was stopped at its 1,942 seconds on 30 December. No test in it had failed; the browser part had not ended. The same suite took 1,513, 1,876 and 1,932 seconds on hosted machines in the three requests before, and 1,517.5 seconds on the build machine with 822 tests. It has grown too long for a slow machine. The limit is not raised and no test is left out.

A stopped run is not a finished time. No run in three parts has been made yet.

## Decision

1. **Three parts.** The suite `web-checks` runs as `web-checks-1`, `web-checks-2` and `web-checks-3`, in that place in the suite table. Each part is of kind `node`, runs in `web/`, keeps at most two test files beside each other (`--test-concurrency=2`) and has the limit of 1,942 seconds. The hosted matrix holds the three names, in the order of the table, so each part has a hosted machine of its own.
2. **The opening browser run.** `web-checks-3` selects `scripts/tests/opening-browser.node-test.mjs` and nothing else. The pattern of `web-checks-2` leaves out exactly that file. `web/scripts/tests/opening-browser-contract.node-test.mjs` is another file: it starts no browser and stays in `web-checks-2`. Everything else of the two earlier rows stays.
3. **What does not change.** No Node test file changes and none is divided, so every test, assertion, bound and planted case of the web checks stays, and so do the suite kind and the limit. `npm run test:checks` is unchanged and still runs all the files. The setup steps, the hosted job cap of 150 minutes and the six required check names stay. The required check `tests` still needs every suite of the table, so it cannot pass while one part did not run.
4. **The proof.** `scripts/tests/test_web_parts.py` lets Node list the files that each row selects and runs none of them. The three lists share no file. Together they are exactly the files that the words of `npm run test:checks` select, and exactly the `*.node-test.mjs` files in the five folders. A part list of three is asked; two or four parts are refused. When a file is in no part or in two, the shared proof keeps its words of today and then names each such file, sorted.
5. **Measured before the merge.** The writer of this record did not run the parts, so it gives no time for a part. Before it merges, lead 1 measures each part and compares the sum of their tests with the 822 and the first part. The results stand in `PROGRESS.md`.

## Tests

- **The partition.** The three real rows are an exact partition of Node's own list, in the order of the table and of the matrix, and differ in their files only.
- **The opening run.** `web-checks-3` selects exactly the opening browser run; `web-checks-2` selects `opening-browser-contract` and not the opening browser run.
- **The planted cases.** On an invented folder, with three parts: a file in no part is refused and its name stands in the refusal; the same for a file in two parts; with two such files both names stand there, sorted. An empty part and a list of two parts are refused.

## What would change this decision

A further division of the web checks needs a further decision record.

## Sources

- Lead 1's order of 2026-12-30 for the web checks, with the five times named under Context.
- [Decision 0213](0213-the-suite-web-checks-runs-in-two-parts.md), [decision 0215](0215-two-test-files-join-the-web-checks.md) and [decision 0156](0156-suite-limits-under-shared-load.md) for the limit of 1,942 seconds.
- [Document 12](../12_TESTING_AND_QUALITY.md), section 2.1.
