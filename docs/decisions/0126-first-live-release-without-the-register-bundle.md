# Decision 0126: One closed first-release assembly profile

| | |
|---|---|
| Status | Proposed |
| Date | 2026-11-25 |
| Owner | The owner |
| Purpose | Let the first public-only release (R1) be assembled while a closed list of units that do not block the first sight of the map are still open, with each omission recorded, visible and closed after launch, and nothing removed from a gate. |
| Amends | Document 03, the `register_tables` assembly handoff (S2-T49, S2-P64); document 13, the register bundle paragraph. It does not change decision 0102, decision 0119, decision 0094, the register projection, the bundle reader or the S2 gate. |
| Read first | Document 03, the assembly handoff paragraph after the register release tables; `custodian/src/eii_custodian/publicdata/release_profile.py`; decision 0084 for the shape of a recorded pending source; the S2-NOREG rows in PROGRESS.md. |

## Context

The owner's standing rule is to go live as soon as possible: the first live state may leave out what does not block the first sight of the map, each omission is written down and closed after launch, and nothing is deleted from the gates. Today several units stop every assembly or keep it from completing: the register projection of decision 0102 still refuses while two of the owner's register choices are open, and the venue busyness provider, the FSQ places copy, the local PUB-71 expectations record and the S2-T09 method pins are not yet in place. This record makes no claim that a live assembly has run or that the release builder exists.

## Decision

1. **One closed profile, chosen before any stage.** The public assembly has exactly two profiles: `full`, the default and the assembly as it was, and `first-release`. The setting `EII_PUBLIC_ASSEMBLY_PROFILE` is read once by the seeded build, before the run journal opens; unset selects `full`, and any other value refuses `assembly_profile_invalid` before the journal or any stage. A `first-release` journal records `assembly_profile`; a resume under another profile refuses `resume_profile_mismatch`, and a journal without the key is `full`. The assembly binds the profile into `assembly/build.json` and checks the record and the plan of omitted units again at the final audit (`assembly_profile_mismatch`). Under `full` neither record changes. A unit is never omitted by catching its refusal.
2. **The closed list, and nothing else.** Under `first-release` these units are omitted, and only these:
   - (a) register tables and cards: `biz_register` and `fc_register/file` (`pub_register_company`, `pub_register_snapshot`);
   - (b) FSQ places: `places_fsq` and `places_fsq/copy` (`pub_place_fsq`), never fetched; the S2-T15 confirmation takes the omission form;
   - (c) the PUB-71 regression record, only when its local expectations record is absent before the first stage: the figure is computed and validated but not written, so the final audit names it missing;
   - (d) busyness: `busy_besttime` (`pub_venue_busyness`), with no provider request;
   - (e) the social-and-personal-services industry-additions slug (`est_size_act/…-social-and-personal-services-two-digits`) only, only while its reviewed indicator mapping in `additions_industry.yaml` is `to_be_confirmed` before the first stage: its export, when selected, is still validated against the published shape (own fields, period, activity, indicator text and its Arabic twin, value) without indicator labels, it is never parsed onto `pub_establishment_size`, and its sibling producers of that table are unchanged;
   - (f) S2-T09 method pins, only when the phase declares no outputs before the first stage (its planned pending form); the S2-T09 confirmation takes the omission form.
3. **The omission form.** Each omission is `NO_DATA` with its own closed reason `<unit>_deferred_first_release` (`register_tables`, `fsq`, `pub71`, `busyness`, `industry_additions`, `method_pins`) and the coverage key `not_measured`, which the product renders as "Not measured" (document 03, DAT-95). An omitted phase writes its own phase record with that form and no tables; its log line is `NO_DATA <unit> <reason>`. No table, receipt, count or field of an omitted unit enters the release.
4. **Hard refusals stay in both profiles.** A staged register bundle or a pinned FSQ copy is still verified in full, and a corrupt bundle, a half pair, a pin mismatch, a path refusal, a lineage mismatch, a secret in the output, an omitted unit that has a receipt or an output, and an omitted table that appears at the final audit each refuse.
5. **Two decisions that differ only by the list.** `release_may_be_built(audit, profile)` decides whether a build-release input is complete; `require_complete(audit)` decides whether the S2 gate passed. Both call one check with an allowed set of units: the profile's list for the first, the empty set for the second, and under `full` the two are the same. A first-release audit carries its `release_scope` (profile and the omitted units in their omission form); the gate report writes it into `s2_t08_coverage.json` with `s2_gate` `not_passed`. An unlisted unit's absence, an omission row of another form or key, a generic pending S2-T09 row, or a PUB-71 miss without its omission still refuses under `first-release`. Only `full` can pass S2.
6. **First live release only.** The profile applies to the first live release only. It is not a standing absence of any source and no later release may rely on it.
7. **The check that closes each omission.** Each omission closes when a `full` assembly records that unit in use: the register rows after the owner's register choices and a staged bundle (decision 0102); the FSQ copy after S2-T15; the PUB-71 record after its local expectations are written (S2-T35); busyness after its provider read; the social-services slug after its indicator mapping is confirmed; the S2-T09 pins after their inputs are bound. Slice S2 passes only on that `full` assembly.
8. **No command form yet.** Adding the setting to rule 44 waits for the owner's acceptance of this record.

## Value and limits

No unit is dropped from scope; each omitted layer is shown as not measured until item 7 holds. The build under this record is a prebuild: it is not used before the owner accepts this record. A live assembly, the closing full assembly, the release builder and any release loading are not proved by this record or its invented-input tests.
