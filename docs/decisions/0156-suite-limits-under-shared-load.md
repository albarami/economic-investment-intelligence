# Decision 0156: Suite limits under shared-machine load

| | |
|---|---|
| Status | Accepted, 2026-12-04 |
| Date | 2026-12-04 |
| Owner | The owner |
| Decided by | The owner's standing words quoted below, applied by the lead on the observer's request of 2026-12-04 18:06 |
| Amends | [Decision 0101](0101-custodian-part-hang-guard-and-suite-job-cap.md) items 2 and 3, and through it [decision 0086](0086-custodian-part-limit-and-watch.md) and [decision 0027](0027-hosted-web-checks-time-limit.md) item 4 as applied to the build machine; document 12 section 2.1; the `scripts/run_tests.py` suite table. Item 7 of decision 0101 stays in force and is restated below. |
| Purpose | Stop a loaded but healthy whole test on the build machine from failing a suite limit, while a hung suite is still killed. |
| Read first | AGENTS.md rules 12, 33, 36 and 37; decisions 0027, 0086 and 0101; document 12 section 2.1 |

## Amendment — decision 0213

[Decision 0213](0213-the-suite-web-checks-runs-in-two-parts.md) divides the suite `web-checks` into the parts `web-checks-1` and `web-checks-2`. Where items 1 and 3 below give the limit of `web-checks`, each of the two parts now has that limit, 1,942 seconds on every runner. The text below remains historical.

## Context

The owner's standing words, quoted exactly. On 2026-11-23 08:22: “i say tihs again those ime limtis we chose if it is affecting my develpmented enhance them.” On 2026-12-04 17:57: “why our limit is holding us back alothugh i told you our made up rules if they are affecting us we can adjust”. The choice of method and of the values below is the lead's, applying those words. It is not a choice attributed to the owner.

On 2026-12-04 the build machine ran up to seven whole tests at once on 32 cores. Six whole-test runs recorded a custodian-part timeout at the 1,800-second limit: `python-custodian-2` twice and `python-custodian-5` four times. Two of those runs also recorded failures in finished suites. The reported timeout durations were 1,800.0 or 1,800.1 seconds; they are censored observations, not finished-run durations. The slowest run that finished that day:

| Suite | Slowest finished run (s) | Twice that run (s) |
|---|---:|---:|
| `python-guards` | 2,124.9 | 4,249.8 |
| `python-core` | 6.7 | 13.4 |
| `python-custodian-1` | 816.6 | 1,633.2 |
| `python-custodian-2` | 1,794.1 | 3,588.2 |
| `python-custodian-3` | 1,383.2 | 2,766.4 |
| `python-custodian-4` | 1,224.5 | 2,449.0 |
| `python-custodian-5` | 1,753.4 | 3,506.8 |
| `python-product-1` | 82.0 | 164.0 |
| `python-product-2` | 15.0 | 30.0 |
| `web-checks` | 970.9 | 1,941.8 |
| `web-unit` | 0.9 | 1.8 |

## Decision

The limit stays a wall-clock limit on the existing `suite_timeout` path. `launch` still waits with `communicate` and then kills the process group. A second limit, counted in CPU time, is not added: an idle hang would need its own backstop, and this record does not add a second timeout path. Each off-hosted table value is at least twice that row's slowest finished run in the table above. A row already at least twice its slowest finished run keeps its value.

1. **Off-hosted table.** On every runner that is not a GitHub-hosted runner, and on every runner for a row with no separate hosted value, the suite table is:

   | Suite | New limit (s) | Why |
   |---|---:|---|
   | `python-guards` | 7,200 | Above twice 2,124.9 seconds (4,249.8). Twice the previous 3,600-second limit. |
   | `python-core` | 600 | Unchanged. Already above twice 6.7 seconds. |
   | `python-custodian-1` to `python-custodian-5` | 3,600 | One shared table value. Twice the slowest finished custodian part, `python-custodian-2` at 1,794.1 seconds, is 3,588.2 seconds. 3,600 is the next multiple of 600 at or above that floor, and it is above twice each other part's own finished run. |
   | `python-product-1` and `python-product-2` | 600 | Unchanged. Already above twice 82.0 and 15.0 seconds. |
   | `web-checks` | 1,942 | The smallest whole second at or above twice 970.9 seconds (1,941.8). |
   | `web-unit` | 600 | Unchanged. Already above twice 0.9 seconds. |

2. **What stays.** Decision 0101 items 1, 4, 5 and 6 stay. On a GitHub-hosted runner each custodian part still has its 2,400-second `hosted_timeout`. The hosted job `suite` stays capped at 150 minutes. The runner still prints each suite's elapsed time as a share of the limit that applied. A custodian part whose green hosted time passes 1,680 seconds is still the split watch, not a reason to raise a limit again. `.github/workflows/ci.yml` is unchanged. The six required check names are unchanged.
3. **One value where there is no hosted value.** `python-guards` and `web-checks` have no `hosted_timeout`, so 7,200 and 1,942 seconds apply on every runner, including a GitHub-hosted runner. That amends decision 0101 item 3. It does not add a hosted value.
4. **Rules kept.** Decision 0101 item 7 stays in force. A longer hang guard is not a skip, a retry or a weakened check:
   - every test, assertion, bound, planted case and suite still runs, once;
   - a suite over its limit still fails with `FAIL timeout`, and its process group is still killed;
   - the dedicated kill test keeps its own small limit.

   An idle hang, a child and a grandchild blocked in the same process group, is still killed inside its limit. The five-part custodian split of decision 0097 stays.

## Tests

- **The limit test.** `test_real_table` pins 7,200 s for `python-guards`, 600 s for `python-core`, 3,600 s for each of `python-custodian-1` to `python-custodian-5` and 600 s for each of `python-product-1` and `python-product-2`; `test_web_checks_limit_on_a_hosted_runner` pins 1,942 s for `web-checks`. A hosted-runner test checks six environment rows for the custodian parts. Only both hosted variables, with their exact values, select 2,400 seconds; every other row gives 3,600. The same six rows give `web-checks` 1,942 seconds, on a hosted runner and off it.
- **The launch test.** A real custodian part launches with the limit of its runner, 2,400 seconds on a hosted runner and 3,600 elsewhere, and its `FAIL timeout` line and printed share name that limit.
- **The idle hang.** One fixture suite, through the real suite path and the real `launch`, starts a grandchild in the same process group. Both then sleep. With a 10-second table limit the suite ends with `FAIL timeout` naming 10 seconds, the run counts as failed, and both process ids are gone within that limit plus a 30-second margin.
- **The dedicated kill test.** It keeps its 10-second limit. The hosted planted case keeps its 3-second table limit and its 90-second hosted limit.
- **Red without the change.** On the previous table the pin tests fail: the custodian rows still show 1,800 seconds, `python-guards` still shows 3,600, and `web-checks` still shows 1,800. The idle-hang test passes on that tree, because the kill is already there, and fails when the kill or the limit is removed.

## What would change this decision

A green hosted custodian part above 1,680 seconds calls for a split record, as decision 0101 item 6 already says. Local times taken under machine load are not that trigger. Any other limit change needs a further decision record.

## Sources

- The owner's words of 2026-11-23 08:22 and of 2026-12-04 17:57, quoted above.
- [Decision 0101](0101-custodian-part-hang-guard-and-suite-job-cap.md), [decision 0086](0086-custodian-part-limit-and-watch.md) and [decision 0027](0027-hosted-web-checks-time-limit.md) item 4.
- [Document 12](../12_TESTING_AND_QUALITY.md), section 2.1.
- The suite table in `scripts/run_tests.py`.
