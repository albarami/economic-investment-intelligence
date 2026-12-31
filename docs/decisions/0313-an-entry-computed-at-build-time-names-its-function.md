# Decision 0313: An entry that the build computes names its function and its public source keys

| | |
|---|---|
| Status | Accepted by the main advisor on 2026-12-31 as the design of the declaration, on the text of `3cd2789aae6e`. It takes effect when this change is on the base branch. Each function and each row that follows from it needs its own build and its own read by another maker, with an invented recomputation. The acceptance does not say that arrivals are people present, and it settles neither the open source nor the choices of denominator. It claims no code, test, value or passed check |
| Date | 2026-12-30 |
| Owner | The owner |
| Decided by | The main advisor, 2026-12-31. Drafted on lead 1's order of 2026-12-30 and on the conditions of the owner's advisor of the same day, under AGENTS.md rule 46. Lead 1 decided item 10 on 2026-12-31, as part of this proposal |
| Would amend | [Document 05](../05_SYNTHETIC_WORLD_AND_SIMULATION.md) sections 3 and 12.4, requirements SYN-06, SYN-69 and SYN-86, in the words of items 6, 7 and 11. The [decision index](../README.md) by one entry |
| Does not amend | SYN-02, SYN-03, SYN-07, SYN-08, SYN-09, SYN-83 and SYN-89; the table of document 05 section 3.1; [decision 0023](0023-ten-additions-and-the-data-rule.md); [decision 0062](0062-the-tolerances-of-the-calibration-fit.md) and its open points; any tolerance, privacy rule or box of TASKS.md |
| Purpose | Give nine entries of the calibration manifest a closed form that the check before every generator can accept, without writing a computed number into the file; and let every ANCHORED entry name its registry sources |
| Read first | Document 05 sections 3, 3.1 and 12.8; decisions 0023 (items 12 and 16), 0031 (item 6), 0062 (open points 1, 2, 6 and 13) and 0314; TASKS.md S4-T04, S4-T07 and S4-T09 |

## Context

Nine entries of `custodian/worldgen/calibration_manifest.yaml` are ANCHORED, have a `rule` and have no `value`. The build is to compute them from hashed public files. Two approved parts of the project disagree about them.

- SYN-06 and SYN-69 ask for exactly one scalar parameter or one enumerated choice in every entry. `validate_manifest` therefore refuses each of the nine with `MANIFEST_DERIVED_DECLARATION_REQUIRED`. No document says what that declaration is.
- `custodian/tests/test_mobility_settings_named.py`, `test_t2_sourced_and_pinned`, asks for the opposite: these entries have a rule and no value ("build-time value must not be pinned").

So the whole manifest cannot pass before a generator starts, and a builder cannot repair it without choosing between the two. The results are also not scalars in most cases: a month shape has twelve shares.

A second gap was found while this record was written. The entries cite the pack's source marks, such as `S39`. The check compares those marks with the anchors, and `anchor_from_cache` names an anchor by the `source_id` of the source registry, such as `hotels_muni`. For a mark the two never match; two of the other entries already cite a registry name. One mark can also stand for two sources: document 05 uses S37 for `visits_museum` and for `visitors_markets`.

## Decision, if accepted

1. **The form.** A *computed entry* is an ANCHORED entry with these fields and no others, except `affects`, which keeps its present meaning:
   - `status: ANCHORED`;
   - `computed_by`: the closed name of one build function;
   - `computed_version`: the version of its method;
   - `source_keys`: the `source_id` of each registry source that the function reads, each once;
   - `source_ids`: the pack's source marks, as today;
   - `unit`: the unit of the result;
   - `rule`: the method in words, as today;
   - `complete_years`: only where the row of item 2 asks for it.

   The form and a literal exclude each other: the entry has no `value`, `range`, `sweep`, `pinned_to` or `kind`. Nothing stands in for the missing number: no zero, no null, no word such as "computed", and no source mark used as a value.
2. **The closed table.** One table in the code has one row for each computed entry: the entry's key, the name for `computed_by`, the version, the function that the name stands for, the `source_keys`, the pack's marks, the unit, the kind of result (one number, or a shape over a named closed index) and whether complete years are needed. A name in the manifest is only looked up in this table. It is never used as a path to import. A new row needs a function that exists and is tested. A change of the method raises the version in the row and in the entry together.
3. **What the function may read.** Only the hashed files of its `source_keys`, the `complete_years` of its own entry where its row asks for them, a reviewed public list in the repository that its row names (today only `custodian/worldgen/visitor_years.yaml` of decision 0314), and other ANCHORED entries that its row names. It reads no ASSUMED entry (SYN-83). An unknown category or unit, and a missing file, field, month or year, each refuses with a closed word; nothing is filled in. The function is deterministic: the same files give the same exact result, with no clock, no random draw and no network.
4. **What refuses the entry.** The closed list of refusals does not grow. The first and the fifth row hold for every ANCHORED entry, the last row as today, the others for an entry with a `computed_by` or a `complete_years`. An ASSUMED entry without these fields is checked as today.

   | Fault | Refusal |
   |---|---|
   | An ANCHORED entry with no `value` and no `computed_by` | `MANIFEST_DERIVED_DECLARATION_REQUIRED`, as today |
   | `computed_by` together with a `value`, `range`, `sweep`, `pinned_to` or `kind`; an ASSUMED status; an empty or missing `rule` or `unit`; an unknown field | `MANIFEST_SHAPE` |
   | A name outside the closed table, a name of another entry, or a version or unit that differs from the row | `MANIFEST_SHAPE` |
   | `complete_years` missing, empty, repeated or not whole years where the row needs them; or present where it does not | `MANIFEST_SHAPE` |
   | `source_keys` or `source_ids` that differ from the row; a source key without a verified anchor | `MANIFEST_SOURCE_CHAIN` |
   | A `rule` that names an ASSUMED key | `MANIFEST_ASSUMED_DEPENDENCY`, as today |

   The function keeps its own closed refusals for its payload. They stop the build in the same way.
5. **What the check returns.** `validate_manifest` reads the declaration and computes nothing. It returns the computed entries in a list of their own, beside the parameters. Asking for one of them as a scalar parameter refuses with `MANIFEST_MISSING_KEY`. The build calls the function after the check and before the first generator that needs the result. The signed input record of SYN-03 then also names, for each computed entry, the key, the function and its version, the unit, each source with publisher, dataset, licence, retrieval date and file hash as its verified anchor holds them, the hash of any reviewed list it read, and the hash of the result. The result is never written into the manifest.
6. **SYN-06, one sentence added** after the sentence on entries pinned to the release contract: "An ANCHORED entry whose result the build computes from public files carries no value: it names its build function and version, its registry source keys, its unit and its rule in the closed form of decision 0313, and its result may be a shape over a closed index. Every ANCHORED entry names the registry keys of its sources in `source_keys`."
7. **SYN-69, one sentence added** before its last sentence: "For a computed entry the test checks the closed form of decision 0313 in place of a value, and it computes nothing; for every ANCHORED entry it checks that each of its `source_keys` has a verified anchor."
8. **Independent review.** Each new row of the closed table, with its function and tests, is read by a maker other than its builder before the entry counts as declared. The read recomputes one invented case by hand.
9. **What stays unchanged.** Every other entry keeps exactly one scalar or one choice. ASSUMED entries keep value, range and sweep, and the sweep of SYN-08 covers them alone. A result that combines an ASSUMED entry stays a derived calculation and never becomes an entry (SYN-83). An entry without a complete declaration still stops the whole build, so a missing method below cannot pass unnoticed.
10. **Every ANCHORED entry names its registry sources.** The 31 ANCHORED entries that hold a value gain `source_keys` too, and nothing else about them changes: value, rule, unit and marks stay. The check compares `source_keys`, and no longer the marks, with the verified anchors; a key without a verified anchor, an empty list or a key named twice refuses with `MANIFEST_SOURCE_CHAIN`. The marks stay for the reader. Some of these entries hold a source mark as their `value`, by the present convention of the manifest; that stays, for item 1 forbids it to a computed entry alone. Each source stands in the registry already:

    | Mark or name today | Entries | `source_keys` |
    |---|---|---|
    | S1 | `pop.municipal_total` | `pop_muni` |
    | S5 | `pop.housing_split` | `census_hh_type_2020` |
    | S6 | `pop.occupation_by_zone` | `census_zone_occ` |
    | S6 | `pop.labour_zone_weight` | `census_zone_lab` |
    | S8 | `pop.coverage_exclusions` | `ref_wps_report` |
    | S10 | `wage.minimum` | `ref_min_wage` |
    | S17 | `mob.expansion_cap` | `ref_expansion_method` |
    | S22 | `sched.government_work`, `sched.government_arrival` | `ref_gov_hours` |
    | S23 | `sched.friday_closure_minutes` | `ref_friday_closure` |
    | S24 | `sched.metro`, `sched.metro_friday`, `sched.tram`, `sched.tram_friday` | `ref_transit_hours` |
    | S25 | `sched.summer_start`, `sched.summer_end`, `sched.outdoor_ban` | `ref_summer_work` |
    | S26 | `sched.doha_bus_passengers_over`, `sched.doha_morning`, `sched.doha_midday`, `sched.doha_evening` | `ref_truck_hours` |
    | S27 | `sched.ramadan_government` | `ref_ramadan_public_hours` |
    | S28 | `sched.ramadan_private_daily_hours`, `sched.ramadan_private_weekly_hours` | `ref_ramadan_private_hours` |
    | S27 and S28 | `sched.ramadan_work_year` | `ref_ramadan_public_hours`, `ref_ramadan_private_hours` |
    | S29 | `sched.ramadan_rail_year`, `sched.ramadan_metro`, `sched.ramadan_metro_friday_start`, `sched.ramadan_tram_friday` | `ref_ramadan_transit_hours` |
    | `lic_active` | `emp.input_activity_mix` | `lic_active` |
    | `worldpop_qat_agesex` | `pop.within_zone_weight_agesex` | `worldpop_qat_agesex` |

    A key says where an entry comes from. It does not say that the unit or the mapping of that source is proved: the zone layer `census_zone_lab` states no unit for its counts, and what may be read from it stays as other records leave it.
11. **SYN-86 is amended: reading the file and applying the smallest number of venues become two steps.** Today SYN-86 asks one function for both. The reason for the change is SYN-83: `mob.hourly_shape_min_venues` is ASSUMED, so a shape that this number has touched cannot stand in an ANCHORED entry. One sentence is added after the sentence on a group with fewer venues: "This is done in two steps (decision 0313): the function that reads the file returns the pooled shape of each group with its number of venues and does not read `mob.hourly_shape_min_venues`; a derived calculation then applies that number and gives a group below it the flat shape." The method of the pooled shape, the number and the flat shape below it do not change.

## How the code and the tests would follow

- `validate_manifest` gains the branch of items 1, 4 and 5 before its present refusal. `_FIELDS` gains four names. `REFUSALS` keeps its eight words. The comparison of the marks with the anchors becomes the comparison of item 10, in the same change that writes `source_keys` into the 31 entries.
- `test_mobility_settings_named.py` keeps "no value" and "rule missing" as they are. It gains one check: each declared entry equals its row of the closed table.
- `custodian/tests/worldgen/test_calibration_manifest_gate.py` marks nine entries as refused today. Each one moves to accepted in the change that declares it, and not before. Every line of the table in item 4 gets a planted case, and so does each refusal of item 10.
- One test shows that each name of the closed table stands for a function that exists.
- The three sentences of items 6, 7 and 11 enter document 05 in the first change that builds this form.

## The nine entries

"Form only" means that no choice of the owner or the lead is missing. It does not mean that no code is missing.

| Entry | Source key | What exists | What else it needs |
|---|---|---|---|
| `mob.visitor_share_by_municipality` | `hotels_muni` | `project_hotels` and the count by municipality inside `visitors.py` | Form only. One public function that returns the shares of the latest year |
| `mob.hotel_occupancy` | `hotel_segment` | A reader of one typed number; the parser of the series writes supply and demand to `pub_hotel_monthly` | Form only. A function for summed demand divided by summed supply, over the twelve complete months ending at the latest month and all star classes (document 05 section 3.1). The entry's rule still says that no parser exists and would take the words of document 05 |
| `mob.split_anchor.population_age_sex` | `pop_muni_age_sex` | `admit_anchor` | Form only for the entry. The registered tables are of December 2020, and `declare_movement_age_split` and `declare_movement_gender_split` refuse a movement of another period with `MISMATCHED_PERIOD`; that is a matter of the fit, not of this form |
| `mob.hourly_shape_by_category` | `busy_besttime` | `pool_hourly_shape`, `read_hourly_calibration` | The form, and the two steps of answer B |
| `mob.visitor_month_shape` | `visits_museum` | `month_shape`, `read_complete_years`, `check_manifest_years` | The form, and the run of decision 0314 that gives the years (answer C) |
| `weather.hourly_profile_by_season` | `weather_openmeteo` | `typical_weather_profiles`, `read_weather_calibration` | Form only. The history years are the registered ones, 2024 and 2025 (answer C) |
| `mob.weekly_hours_by_activity` | `work_hours_act` | Nothing found that computes it | The form and a build function: 2023, combined across the source's sex categories before a generator reads it |
| `mob.summer_discretionary_proxy` | `transit_monthly` | Nothing found that computes it; the generator takes a typed number | The form and a build function: mean of July and August 2025 metro riders divided by the 2025 monthly mean |
| `mob.split_anchor.visitor_arrivals` | `visitors_markets` | `admit_arrivals_anchor`, `declare_international_visitors` | The form, and the five missing points of the next section |

## The arrivals anchor of SYN-89

The anchor stays. SYN-89, decision 0023 item 16 and the box of S4-T04 are not changed. The entry holds one thing only: the total of public arrivals in one confirmed table and period. Arrivals are a flow, and they are never fed in as people present. The share of `international_visitors` is a derived calculation from that total, because it also rests on ASSUMED entries (SYN-83).

The method exists on main as `declare_international_visitors` in `custodian/src/eii_custodian/mobility/declarations.py`, and it is reused:

1. take the arrivals of the confirmed table and period, summed over the source's own categories;
2. give a cell its part by a stated area assumption;
3. for presence, multiply by the assumed length of stay in days and divide by the days of the period, which gives the average number present; for flows, multiply by the assumed person trips for each arrival;
4. return two counts for the cell and divide neither: the international visitors, and the rest. The rest is the matching full count before the panel draw, less the international visitors; the full count is all persons of the three segments, or all person trips of the cell.

Four things in the code show what is not proved yet. `admit_anchor` refuses arrivals as a stock with `arrivals_not_a_stock`, and that refusal stays. `splits.py` counts every simulated visitor as an international one and reads no arrivals; this has to end. `movement_outcome` in `fit.py` answers `MISSING_METHOD` for this family even with a complete declaration. The roster of the fit still names `owner.source_choice` and `owner.fit_method` as required.

**What decision 0062 already decides.** Item 11 and open point 6 leave the denominator and the mechanism to the declaration of S4-T09 Part B, and say that the owner confirms the source. The rule of the fit then follows from the table of that record: a deterministic allocation is compared exactly (rule A). The lead's answers to the plan of S4-T09 Part B, 2026-11-19, say the same: the source stays the owner's own choice and is kept as an open item. No record found confirms the source, and no such open item was found in OPEN_ITEMS.md.

**What is missing.** Until all five are there, the family stays `MISSING_METHOD`, the entry stays undeclared, and nobody takes credit for it.

| | Missing | Who closes it |
|---|---|---|
| M1 | The source, the table and the period (question A) | The owner |
| M2 | The unit. The reader of the arrival tables marks it as unconfirmed, and `admit_arrivals_anchor` accepts only `arrivals` | The lead, from the publisher's own words |
| M3 | The area assumption, the length of stay and the trips for each arrival, each an ASSUMED entry with value, range and sweep. No source for them was found in the pack | A further record |
| M4 | The rule that joins the two halves: how international visitors and the groups of the simulated people add up to one split, which group a visitor who is not international has, and what happens where the converted arrivals exceed the simulated visitors of a cell | The declaration of S4-T09 Part B, read by another maker |
| M5 | The wiring into the presence and the flow split, and the fit for each value of the sweeps of M3 | S4-T04, S4-T08 and S4-T12 |

## Open questions

**A. The question to the owner.** "Do you confirm this source for the share of international visitors: *Visitor arrivals trends by mode of transport (air, land, sea)*, publisher Qatar Tourism, with the year 2025?"

| Table, as document 04 records it | What choosing it would mean |
|---|---|
| Arrival trends by mode of transport, 2019 to 2025 | It is the only one of the three arrival tables that reaches 2025, the year in which the reference period of the invented world ends (SYN-12). It is recorded with 20 rows for seven years and three modes, so a row may be missing. The lead first checks that 2025 is complete |
| Arrivals by mode of entry, or by region, June to November 2024 | Six months of 2024 only. The declaration demands the same period for arrivals and movement, so the movement compared would have to be those six months |
| None of them | The family stays a named gap. The manifest is still refused as a whole until a further record takes the entry out |

**B, still open in one point: the range and the sweep of the smallest number of venues.** Document 05 calls the hourly shape ANCHORED and `mob.hourly_shape_min_venues` ASSUMED. Under SYN-83 a value that depends on an ASSUMED entry is not ANCHORED.

- **The form: two steps.** The declared function pools every group and returns the shape with its number of venues. A later derived calculation applies the smallest number and gives a group below it the flat shape; its lineage names both entries. SYN-86 asks one function for both, and `pool_hourly_shape` does both at once today; item 11 amends SYN-86 for this and gives the reason. The other way, a sentence in SYN-83 that lets the smallest number admit without changing a shape, is not proposed: it would loosen a rule for one entry.
- **The number: 3.** Decision 0031 item 6, accepted, sets it. It is also the least number with which the tolerance of F21 can be worked out: decision 0062 section 8 says that it equals the leave-one-out rule's own minimum.
- **What no document holds: the range and the sweep.** Document 05 leaves them to the slice S1 gate, and the calibration manifest has no entry of this name yet. SYN-08 needs both. The reason above holds for the lower end: it is 3. For the upper end no reason was found. The main advisor is asked for it.

This point does not hold up the form. The entry `mob.hourly_shape_by_category` can be declared without it, because the first step does not read the number.

## Answered since the first draft

**C. Which years?**

- For `mob.visitor_month_shape`: decision 0314 gives the rule, fixed before any run. Only complete years count; 2022 and each year with a documented closure stay out. Code picks the years, and `complete_years` of the entry must equal its answer, or `check_manifest_years` refuses. At least three years are required. With fewer it refuses with `UNSUPPORTED_COVERAGE`, and by item 4 the build stops.
- For `weather.hourly_profile_by_season`: decision 0314 says nothing about it. The source is decision 0062, open point 2, whose accepted default is the pack's source as registered. The registered period and the present reader hold 2024 and 2025, so nothing is open here but to state it with the entry, as question Q8 of document 05 asks.

**D. Do the other ANCHORED entries name their registry sources as well?** Yes; lead 1, 2026-12-31. Item 10 holds it.

## What would change this decision

A result that cannot be given by one function from public files and ANCHORED entries does not fit this form. It needs a derived calculation or a further decision record.

## Sources

- Document 05 sections 3, 3.1, 12.8 and 12.9, requirements SYN-12, SYN-83, SYN-86 and SYN-89, and question Q8; document 12, TST-225.
- Decision 0023 items 12 and 16; decision 0031 item 6; decision 0062 item 11, section 8 and open points 1, 2, 6 and 13; decision 0314; document 04 section on `visitors_markets`.
- `custodian/src/eii_custodian/worldgen/calibration/manifest.py`; `calibration/fit.py`; `custodian/worldgen/calibration_fit_roster.yaml`; `custodian/src/eii_custodian/publicdata/additions/splits.py`; `visitors.py`, `hourly.py`, `inputs.py`, `declarations.py`, `splits.py` and `cache_admission.py` in `custodian/src/eii_custodian/mobility/`; `custodian/publicdata/sources.yaml`. All were read on 2026-12-30 at commit `51f9a8b04943`. The update of 2026-12-31 read the manifest, its check, `calibration/visitor_years.py`, `hourly.py`, the registry and decisions 0031, 0062 and 0314 at commit `9d7fe9194a78`. No test was run, and no public or private data file was opened.
