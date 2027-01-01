# Decision 0332: The tolerance of the month shape, and the three years it rests on

| | |
|---|---|
| Status | Proposed, 2026-12-31. Both advisors have said yes to the number. A reader of another maker than the writer (OpenAI) approved the record on 2027-01-01. With that, item 5 is met, and the number is written as item 6 says. The record is accepted when it comes to main |
| Date | 2026-12-31 |
| Owner | Lead 1 |
| Decided by | The observer and the main advisor said yes to the number and the years on 2026-12-31. The observer set two conditions, items 3 and 4. The main advisor's yes covers the number for exactly this file and nothing more |
| Would amend | [Document 05](../05_SYNTHETIC_WORLD_AND_SIMULATION.md) section 9, row F19, where the number stays open; the open number of [decision 0062](0062-the-tolerances-of-the-calibration-fit.md) item 7 for F19 |
| Does not amend | [Decision 0314](0314-the-years-of-the-museum-shape-follow-one-rule.md), whose rule chose the years; the method of the tolerance; the number of check F21; any box of TASKS.md |
| Purpose | Say which number the rule gives, how weak its ground is, and what must be true before it is used |
| Read first | Decision 0314; decision 0062 item 7; document 05 section 9 |

## Context

Check F19 compares the simulated visitors of each month of 2025 with the shape of the year that the published museum visits show. Decision 0062 gave the method and left the number open. Decision 0314 fixed the rule for the years before anybody had seen a result. Lead 1 then ran the tested functions of the main branch once over the held public file, on 2026-12-31 at 21:08 Qatar time.

## The result

- **Source:** National Planning Council, visitors of museums and exhibitions by month and museum, CC BY 4.0, the file with SHA-256 `8a89835ea0587994cdaff627395e66935ae1dabf8caceae8e20640be77d8a040`. The receipt of the copy used in the run says retrieved on 2026-12-05, 01:31:55 UTC, 345,541 bytes, CC BY 4.0; the SHA-256 of the receipt begins with `b00d7acf9809`. The run itself did not print the date; it was read from the receipt afterwards. The same bytes were held before: document 04 names 2026-11-19, and another receipt names 2026-11-23, 10:51:38 UTC.
- **Program:** the functions of commit `ffa9e02a6fe9`, unchanged. The list of closures is `custodian/worldgen/visitor_years.yaml` of that commit.
- **Rows:** 1,372, of which 95 have no count. Document 04 counts the same 95.
- **Years that the rule admits:** 2015, 2023 and 2024.

| Year that is out | Reasons that the program gives |
|---|---|
| 2013, 2014, 2017, 2018, 2020, 2021 | not complete, and a documented closure |
| 2016, 2019 | not complete |
| 2022 | not complete, a documented closure, and the excluded year |

- **Tolerance:** 891549565257038/25922592791532855, about 0.0344 as a share of the year.
- **The guard:** a flat year, each month one twelfth, misses the shape by about 0.0526. That is more than the tolerance, so a flat year fails the check, as decision 0062 asks.

## Decision

1. **The number.** The tolerance of F19 is the fraction above, exactly as the program gives it. It is held as a fraction and not as a rounded decimal.
2. **The years.** The list is 2015, 2023, 2024. Nobody chose it by hand.
3. **The weakness is said wherever the number is explained.** Three is the least number of years that decision 0314 item 5 allows. With any one of the three left out there is no tolerance at all, so the number cannot be tried by leaving a year out. No complete year stands among those left out, so none can be added to try it. One more complete year, or one closure found later, can move the number or take it away. The file also prints a nought in 86 months of twelve venue-years among the three: 15 months in 2015, 69 in 2023 and 2 in 2024, as lead 1 counted on 2027-01-01 from the same file. Some of these venues seem to open only within the year. By decision 0314 item 1 a published nought is a count, so the years stand, and the rule is not changed after its result is known.
4. **The program holds the years.** The list in the calibration manifest equals the answer of the tested function on the same file, or the check refuses (decision 0314 item 7). Planted: one year too many, and one year too few. Both must be refused.
5. **When it may be written.** Three things come first:
   - the yes of both advisors to the number: given on 2026-12-31;
   - the authority for it. Decision 0314 says that the owner approves the number as before. The owner gave a direction on 2026-12-30, 19:29 Qatar time. Its words are not repeated here: they stand in the main advisor's signed note of that hour, SHA-256 beginning `4df6b5060a47`, and ruling L-7387 records their use for this number. The main advisor takes that direction to cover this number, and no more than this number;
   - the read of this record by a maker other than its writer: approved on 2027-01-01.
6. **How it is written.** In one change inside S4-T12: the field for the years in the manifest with its gate, the number in the scorecard, the row of document 05 and the test of item 4. The gate over the manifest is not loosened for anything else.
7. **If the file changes.** The number belongs to the hash above. Another file needs another run and another record.

## Consequences

- Until item 5 was met, F19 stayed the gap `MISSING_TOLERANCE`, and box 8 of S4-T07 stayed open.
- Now the number stands. F19 stays a gap under other words until a full build hands over the year of its simulated visitors: `MISSING_DECLARATIONS` without the written declaration, `MISSING_INPUT` with it. Then it can pass or fail. A pass says that the simulated year has the published shape within this tolerance, and no more. It is a calibration fit and no proof from data that was held back.
- No individual museum's count enters the generator. The function that reads the file gives the shape of all museums together, and nothing else leaves it.

## Alternatives

- **Take back a year that is out, to rest on four.** Refused: decision 0314 item 5 forbids it, and the choice would follow the result.
- **A rounded number, such as 0.034 or 0.035.** Not chosen: a rounding would be a second choice without a source.
- **No number, F19 as a stated gap.** Possible at any time, and the right answer if one of the three years falls.

## Sources

- Lead 1's run of 2026-12-31, 21:08: the program that calls the functions, SHA-256 beginning `f4c78b0b822d`, and its result, SHA-256 beginning `00e6e3d4bb0a`. Both are kept with the evidence of the run and not in this repository. They hold public data only.
- Document 04, the entry of `visits_museum`.
- Decisions 0062 and 0314.
