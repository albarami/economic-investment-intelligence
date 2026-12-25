# Decision 0138: Protected payroll between home and work areas

| | |
|---|---|
| Status | Accepted |
| Date | 2026-11-29 |
| Owner | The owner |
| Decided by | The owner, 2026-11-29 |
| Amends | Document 03 DAT-04/33/165/171; document 05 SYN-18; document 06 PRV-34/40/61/62/128 to PRV-131; document 07 MTH-55/56/113 and C39; document 10 FE-146; decisions 0023 items 1 and 12, 0036 item 1 and proposed 0033 item 6; TASKS.md S4-T02/T03/T14/T15, S5-T01 to S5-T07, S6-T02/T20; document 14 slices S4 to S6; document 12 income-geography acceptance; document index. |
| Purpose | Protected payroll between home and work areas. |

## Owner acceptance

The owner accepted this work for S4 to S6 at 09:18 Doha:

> I approve 0137 and 0138 for S4 to S6. Keep S2 and the audit first.

## Decision

Add a synthetic work cell on the custodian side, effective for the job and month and accompanied by its source, method and location basis. A registered site is eligible only when it is a reliable workplace under the rules. A separately supported deployed worksite can qualify under the amended rule. Keep unknown, ambiguous and unsupported jobs out of geographically assigned wages and report their coverage safely. A generated destination without a confirmed future source field is a modelled assignment with its own assumption and scenario label. Keep it separate from reliably located wage statistics. A future input needs a confirmed source and grain before its work cell can enter the reliable path.

Add a monthly protected origin–destination statistic giving covered payroll and covered earners for a whole home municipality and a supported snapped work area. Payroll follows the wages earned at the destination by covered earners living at the origin. It does not measure household expenditure or wages transferred between municipalities. Keep counts-only flows available on their existing terms, even where money is withheld. Begin at the already approved geography. A finer resolution needs its own evidence and approval under OI-147.

## Grains and calculation

Preserve DAT-04 and PRV-08. Resident pay counts one person per month under the highest-net-job attribution. Workplace pay counts one job per person, employer group and month. Existing area means remain the treated wage bill divided by its own treated count on the same released ALL rows, under MTH-55. Never allocate an area's mean across routes.

For a payroll pair, assign each eligible employer-group job-month wage once to its supported workplace and its earner's home municipality. Preserve basic and net as separate measures under document 03 section 6.3. Within a given origin and destination count each covered earner once for the people figure, including when two employers are in that destination. A person working in two destinations can enter both. Do not sum these counts and call the result unique people. For a broader catchment use a protected, deduplicated count for that supported catchment if the full attacker-view and finite-query audit allows it. Otherwise withhold the people total. Count and money require compatible coverage, separate treatment and explicit lineage. Do not display a pair mean or compute cross-family ratios under this decision. Include unknown and overlapping jobs in the coverage reconciliation without publishing unsafe residuals.

## Amendments

- Clarify 0023 item 12 and 0036 item 1 for the scope and evidence of a synthetic workplace assignment. An unconfirmed field cannot silently become an observed future ministry field. Preserve the swap discipline of 0036 item 2.
- Amend proposed 0033 item 6, DAT-33, SYN-18 and PRV-61/62 for the new custodian work-cell path, basis, effective period and exclusions. The prior Part A default was unknown. A flag alone cannot supply a destination.
- Extend 0023 item 1, DAT-165, PRV-34/40/128–131, MTH-113/C39 and their fact/table contracts to permit the protected payroll figure and both margin checks. Extend the closed lists only for this reviewed family, the exact supported queries and this eligibility definition. Retain the original 0023 item 1 ratio permission and count treatment. Register a new rules version and perform the full privacy re-audit before release.
- 0023 item 16 retains its ban on person-to-movement linkage. 0019 items 11–12, PRV-41/126, MTH-104 and C32 currently authorize an aggregate pay-band estimate only. Neither a home nor a job cell records attendance at an hour.

## Decision on the clock-time view

The two monthly cards can answer what covered jobs in an area pay and what covered residents earn. They cannot answer who is physically present at midday or at night. Retain that separate user question in S6-T16, as an explicitly simulated estimate of the average monthly pay of the workers and residents present. It is not an hourly wage rate. No per-person tracking or movement join. Give the method its own review, accounting for shifts, mixed resident/worker presence, multiple jobs, overlap, visitors with unknown pay and withheld inputs. Two pay bands with the same counts can contain different pay totals; a band midpoint, especially for the open top band, cannot supply the mean. Require an approved distribution or protected aggregate for weighted pay and its matching count. Show method, assumptions, coverage and evidence. A data-class badge on the map is unnecessary; the wording must say it is an estimate. Until validated, only the existing monthly-card and C32-band permissions apply. The owner separately authorized fixture validation under S6-T16; that authorization is not display approval. A new exception to PRV-41/126 or 0019 requires explicit approval before use.

## Delivery

Use existing S4 employment and wages tasks, S5 release/attack tasks and S6-T02/T16/T20. TASKS.md S4-T02/T03/T14/T15, S5-T01 to S5-T07 and S6-T02/T20 own the acceptance cases; document 12, Income-geography acceptance, holds the test matrix. Use one protected release boundary and independently reviewed changes. S2 is outside this dependency chain.
