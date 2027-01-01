# Decision 0333: From person trips to vehicle trips, by three assumed values with a sweep

| | |
|---|---|
| Status | Proposed, 2026-12-31. Nothing is written into the manifest or document 05 before this record is accepted, after a read by a maker other than its writer |
| Date | 2026-12-31 |
| Owner | Lead 1 |
| Decided by | Open. No source stands behind the values of item 2; they are the writer's proposal and are put to the reader and the main advisor as such |
| Would amend | [Document 05](../05_SYNTHETIC_WORLD_AND_SIMULATION.md): question Q7, which closes; two new rows of its parameter table; the note of the row `mob.pt_share`; the indicator set of SYN-08 |
| Does not amend | The value, range and sweep of `mob.pt_share`; hold-out H3; SYN-89, whose splits count person trips; DAT-139; MTH-88; [decision 0021](0021-one-speed-for-a-link-and-an-hour.md); any tolerance; any box of TASKS.md |
| Purpose | Give the traffic step the ratio that it asks for, and say openly that it is assumed |
| Read first | Document 05 section 12.6, Q1 and Q7; decision 0021; OI-23 |

## Context

The simulation counts trips of people. The hourly flows for traffic count trips of vehicles. The code that turns one into the other is on the main branch. It takes one ratio, vehicle trips per person trip, and refuses the run when none is given. No document names the value.

The national transport surveys may hold a better one. Their source is not registered: host, terms and the date read are missing in document 04. This record therefore uses nothing from them and says nothing about what they contain.

## Decision

1. **The rule.** One ratio for every hour, day type and pair of places:

   ratio = (1 − share by public transport − share without a vehicle) ÷ people in a vehicle

2. **The values.** All three are ASSUMED.

| Manifest entry | Value | Range | Sweep | Ground |
|---|---|---|---|---|
| `mob.people_per_vehicle` (new), people in one vehicle on a trip, the driver counted | 1.5 | 1.0 to 2.5 | 1.0, 1.5, 2.5 | The lower end is a limit of arithmetic when the driver makes the trip too. The value and the upper end have no source |
| `mob.no_vehicle_share` (new), share of trips on foot or by bicycle | 10% | 0% to 25% | 0, 10, 25 | No source. The lower end is the case without such trips |
| `mob.pt_share` (stands already), share of trips by bus, metro or tram | 5% | 2% to 10% | 2, 5, 10 | Unchanged |

3. **What the rule gives.** With the three values the ratio is 17/30, about 0.57. Over all corners of the ranges it lies between 0.26 and 0.98. The code admits a ratio above 0 and not above 1, so no corner is refused. The ratio is held as a fraction.
4. **The program computes the ratio.** The manifest holds the three values and not the ratio. A missing value refuses the run, as today; no default stands in the code.
5. **The sweep must be able to show something.** SYN-08 reports a fixed set of indicators, and each of them counts people or release units. None moves when `mob.people_per_vehicle` or `mob.no_vehicle_share` changes. The set gets one more indicator: the vehicle trips of a weekday in the fixed test area.
6. **The values are not fitted to the congestion check.** The comparison of document 05 section 16 stays a plausibility check. If it fails, the failure is shown. None of the three values is changed to make it pass.
7. **When the surveys are registered.** Their figures then replace an assumed value through a record of their own. The figures themselves are read from the cache in the build and stand in no document, manifest or fixture (document 05 section 12.6).

## Tests, in the change that builds it

- By hand: the ratio of the three values is exactly 17/30; the two outer corners are 13/50 and 49/50.
- Each of the three values missing: refused.
- Shares that add up to one or more, and fewer than one person in a vehicle: refused.
- Planted: the ratio turned upside down; the public-transport share left out; a default put into the code. Each must be red.
- The sweep of each new entry moves the new indicator, and leaves the counts of people as they were.

## Limits, said wherever the vehicle flows are explained

- One ratio for all hours hides that buses for workers, school runs and taxis are used at their own hours and carry other numbers of people.
- The vehicles of public transport themselves, lorries, deliveries and empty return trips are not counted.
- The uncertainty is large: between the outer corners the vehicle flows differ by a factor of almost four.

## Consequences

- The traffic step can run in the first world build. Its flows stay Simulated, and the proof page shows how far the three assumptions move them.
- Box 13 of S4-T08 can be ticked when the three values stand in the manifest and the line under OI-23 is accepted. This record ticks nothing.

## Alternatives

- **Wait for the surveys.** The flows would then have no value in this release, and the traffic step would return `NO_DATA`. Possible at any time.
- **One assumed ratio in place of three values.** Shorter, but the box asks for the people in a vehicle and the shares of the means of transport, and a reader could not see which assumption matters.
- **A ratio for each hour or group.** Better in principle. Not chosen, because each further value would be one more assumption without a source.

## Sources

- Document 05 section 12.6, Q1, Q7 and the parameter table; decision 0021; OI-23.
- The conversion on the main branch: `custodian/src/eii_custodian/mobility/traffic.py`.
- For the values of item 2: none.
