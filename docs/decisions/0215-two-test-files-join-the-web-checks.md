# Decision 0215: Two test files join the web checks

| | |
|---|---|
| Status | Ordered by lead 1 on 2026-12-23. It takes effect when this record merges after an independent read by a maker other than its writer |
| Date | 2026-12-24 |
| Owner | The owner |
| Decided by | Lead 1's order of 2026-12-23 that the two files of `web/tests/node/` are run once and then join a part |
| Amends | [Decision 0213](0213-the-suite-web-checks-runs-in-two-parts.md) items 1, 2 and 6, and its sentence that `npm run test:checks` is unchanged; the suite table of `scripts/run_tests.py`; the script `test:checks` of `web/package.json`; document 12 section 2.1; the line on the two web parts in `web/README.md` |
| Purpose | Run the nine tests of `web/tests/node/` in a suite, so that a break in either file turns a check red. |
| Read first | AGENTS.md rules 12, 36, 37 and 44; decision 0213; document 12 section 2.1 |

## Context

Decision 0213 divided the suite `web-checks` into two parts by folder and left two Node test files outside every suite. `web/tests/node/opening-server.node-test.mjs` holds seven tests of the helper that starts and stops the server of the browser suite, so that no process stays behind. `web/tests/node/question-lab.node-test.mjs` holds two tests of the test lab: its picture gate refuses missing, local, unapproved, changed and escaping pictures, and its case list has 100 different questions in both languages. If either file broke, no check turned red. Lead 1 ordered on 23 December that the two files are run once and then join a part.

On this machine the two files alone took 5.468 seconds: nine tests, all passed, exit 0, command `node --test --test-concurrency=2 "tests/node/*.node-test.mjs"` from `web/`.

## Decision

1. **The two files join part 1.** The row `web-checks-1` names the glob `tests/node/*.node-test.mjs` after the glob of `tests/credit-place/`. `npm run test:checks` names the same glob. No other word, limit, order or row of the suite table changes. The two files stay as they are.
2. **The folder rule.** A test file belongs to the part that names its folder. `tests/node/` is a fifth folder of the web checks, and it belongs to part 1 only. A new file in that folder falls into part 1 by itself.
3. **Why part 1 takes them.** Part 1 is the shorter of the two parts. `PROGRESS.md` records 589 seconds and 586.8 seconds for part 1 against 754 seconds and 859.6 seconds for part 2, under the unchanged limit of 1,942 seconds. The nine tests of the two files took 5.468 seconds alone on this machine, so they add little to the shorter part.
4. **What the nine tests protect.** The seven tests of `opening-server.node-test.mjs` prove that the helper reaps a detached group when a worker exits without stop, when stop runs, when the leader ignores SIGTERM, and when the leader has already exited; that stop signals the group with SIGTERM before it escalates; and that stop settles on a child that never spawned and on a leader that already exited. The two tests of `question-lab.node-test.mjs` prove that the picture gate refuses a missing, local, unapproved, changed or escaping picture, and that the case list holds 100 different questions, each in both languages.
5. **What does not change.** No Node test file changes. No test, assertion, bound, plant or limit of the web checks changes. The suite kind, the hosted matrix names and the six required check names stay. The proof `scripts/tests/test_web_parts.py` now expects every Node test file of `web/` in the five folders, each in one part.
6. **Measured before the merge.** This record gives the time of the two files alone, measured on this machine, and no time of a part. Before it merges, lead 1 runs `./eii test --seed 2026111201 --suite web-checks-1` and measures the time of the part and its test count. The results stand in `PROGRESS.md`.

## Tests

- **The partition.** `scripts/tests/test_web_parts.py` lets Node list the files that each row selects and runs none of them. The two lists share no file. Together they are exactly the files that the words of `npm run test:checks` select, and exactly the `*.node-test.mjs` files in the five folders. A Node test file in any other folder fails.
- **A new file.** On an invented folder, one new file in each of the five folders falls into exactly one part of the real rows.

## What would change this decision

A further change of which files a web part runs needs a further decision record.

## Sources

- Lead 1's order of 2026-12-23 that the two files are run once and then join a part.
- The time of the two files alone: the run of this job on this machine, recorded in [PROGRESS.md](../../PROGRESS.md).
- The times of the two parts: [PROGRESS.md](../../PROGRESS.md), the measurements of `web-checks-1` and `web-checks-2`.
- [Decision 0213](0213-the-suite-web-checks-runs-in-two-parts.md).
- [Document 12](../12_TESTING_AND_QUALITY.md), section 2.1.
