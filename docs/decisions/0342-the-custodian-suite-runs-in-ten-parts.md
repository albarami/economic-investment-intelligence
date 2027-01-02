# Decision 0342: The custodian suite runs in ten parts

| | |
|---|---|
| Status | Proposed |
| Date | 2027-01-01 |
| Owner | The owner |
| Amends | [Decision 0157](0157-custodian-parts-balanced-by-measured-time.md) items 3 and 4; document 12 section 2.1; the custodian suite rows and hosted matrix |
| Purpose | Split the custodian work further while retaining every limit and every case. |
| Read first | Decisions 0101, 0156 and 0157; document 12 section 2.1 |

## Context

The first hosted attempt of pull request 571 on 1 January 2027 used head
`e55afb1d81241b1ab1c1d25161ea6c7e22b506ec` and the even seven-part table.
The task brief supplies these observations; the unfinished part stays red,
although no case had failed when it stopped.

| Part | Hosted seconds | Local sum of recorded testcase seconds |
|---|---|---|
| 1 | 2,308 | 1,546 |
| 2 | 2,207 | 1,546 |
| 3 | 2,080 | 1,546 |
| 4 | stopped at 2,400; no case had failed; red | 1,546 |
| 5 | 2,246 | 1,546 |
| 6 | 1,874 | 1,546 |
| 7 | 1,757 | 1,546 |

The six finished parts took between 1.14 and 1.49 times their recorded local
seconds. Part four had completed about 92 percent of its cases; 2,600 seconds
and the resulting factor 1.69 are estimates, not a completed observation.
The brief's prospective set has 899 recorded modules and 10,922 seconds.
Longest-first assignment gives these estimates for its fullest part:

| Parts | Local seconds (estimate) | At 1.69 times (estimate) |
|---|---|---|
| 8 | 1,365 | 2,310 |
| 9 | 1,214 | 2,050 |
| 10 | 1,092 | 1,850 |

Ten is the smallest count in that estimate to reach the goal of four fifths
of the hosted limit, 1,920 seconds. These estimates do not prove a run time
for this candidate's collection or table.

## Decision

1. **Ten parts.** The custodian suite is `python-custodian-1` through
   `python-custodian-10`, in that order. The three added rows follow part seven.
   Whole modules stay together; deselection uses pytest's hook, and an empty
   part remains a usage error. The required check `tests` keeps its name and
   refuses a missing suite or a red, cancelled or skipped required job.
2. **The table and fallback.** The existing generator assigns exact recorded
   module seconds longest first to ten parts, with decision 0157's tie-breaks
   and canonical bytes. A module absent from the table falls back to SHA-256
   of its repository-relative POSIX path modulo 10, plus one. The additional
   `--durations-input FILE` form reuses the existing duration-evidence reader,
   preserving its input identities and exact seconds without product weighting.
   It may accompany new junit inputs under the existing duplicate-module refusal;
   it cannot accompany `--product-weights`. Existing command forms retain their
   behavior. The committed duration evidence is unchanged; the table is generated,
   never edited by hand. Future duration refreshes still require a green junit set
   under decision 0157 item 5.
3. **What stays.** Decision 0156's custodian limits stay 3,600 seconds locally
   and 2,400 seconds on a GitHub-hosted runner. The hosted job cap stays 150
   minutes. Decision 0101 item 6's watch of 1,680 seconds of green hosted time
   stays. No privacy, security, number or gate rule changes. The product, guard
   and web parts, their limits, whole-module ownership and exact coverage stay.
4. **Proof still needed.** No run of ten whole custodian parts has been made
   for this change. Collection proves case ownership only. Two hosted runs
   with every part at or below 1,920 seconds are the proof of the time goal.
   The open item on hosted part times stays open until those runs exist;
   the stopped seven-part attempt remains red.

## Tests

The guards read the runner, plugin, generated table, workflow matrix and document
12's sentence and require the same ten parts. The real unsplit collection is
unchanged, and the ten collections hold each case exactly once, by identifier
and count, with whole modules and no empty part. Invented fixtures retain the
fallback, out-of-range refusal and planted missing, duplicate and split-module
cases. The table regenerates from the unchanged source-bound seconds. Limits
and the required matrix verdict keep their existing guards.

## What would change this decision

A different count, fallback, limit, proof target or change to the other suite
parts needs a further decision record. New measured durations may regenerate
the table under decision 0157 item 5 without changing these rules. A green
hosted part above 1,680 seconds still triggers the split review of decision
0101 item 6; neither estimates nor a green local collection close that watch.

## Sources

- The task brief, **Why**, records the first hosted attempt of pull request 571
  on 1 January 2027 at the head above and the prospective longest-first estimates.
- [Decision 0157](0157-custodian-parts-balanced-by-measured-time.md), items 2 to 6.
- [Decision 0156](0156-suite-limits-under-shared-load.md), items 1 and 2.
- [Decision 0101](0101-custodian-part-hang-guard-and-suite-job-cap.md), items 4 and 6.
- [Document 12](../12_TESTING_AND_QUALITY.md), section 2.1.
