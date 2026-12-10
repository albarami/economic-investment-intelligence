# Decision 0158: Offline reading of retained Comtrade pair responses

| | |
|---|---|
| Status | Accepted, 2026-12-10, on today's concurrence (lead ruling L-4625 item 1) and the actual receipts: the counted reads S2L2-CT0158.r3 (Google) and S2L2-CT0158.r4 (MiniMax), both APPROVED on `08455bfe7634f3e344ba391f0a97c74eb126c070`, and the train confirmation TRAIN-S2-84.cf2, APPROVED; merged by pull request 268 as `50d9e2fe179cfd26f705c3b3f1fc25fc433bfd4e`; numbered under lead ruling L-3971; S2-T24 box 4 rests on gate entry E37 under lead rulings L-3971 item 2 and L-3991 item 1; this row gives no checkbox credit |
| Date | 2026-12-05 |
| Owner | The owner |
| Amends | Nothing. It adds a scoped authority beside decision 0149 and changes no active policy |
| Purpose | Allow the twelve retained Comtrade pair responses of one named run folder to be read offline for the 0149 pair check, with no new request. |
| Read first | Decision 0149 (**Acceptance**, **Option A**, **What stays open whichever option is chosen**); TASKS.md S2-T24 and S2-T26; `custodian/src/eii_custodian/publicdata/comtrade/` (`assemble.py`, `policy.py`: `parse_policy`, `activation_check`, `policy_sha256`, `selection_sha256`) |

## Context

Decision 0149 accepted option A: eight ordered refusals are required checks before a Comtrade answer is used, a
passing pair is `consistent_below_cap`, and the replay reuses held answers with no duplicate acquisition. The existing
`selection_completeness` emits `consistent_below_cap`, but no code reads the retained answers for it (lead ruling
L-3972 item 2). The registry policy for the source is unconfirmed, so `assemble()` refuses and no
assembled Comtrade manifest exists. The retained answers sit in the lead's staging area in a layout that
`verify_child` does not read.

## Decision

1. Scope. The lead's own shell may read, offline and read-only, the twelve pairs (six annual periods, reporter and
   mirror roles) of the second ("live2") run folder, `pairs/2026-12-03T16-49-54.722831Z-2fbc0afd3dc21a9b`. The first run
   folder (13:34, `04f1f05f`) and the two top-level refused receipts are not read under this authority. It makes no request, uses no key and no quota slot, and reads
   no other folder. Counts stay in the lead's shell; workers receive no held answer, count, period or key.
2. Active policy unchanged. The registry row stays `confirmed: false`. No replay output is written to the public
   cache or the registry, and none is reachable from `build_public` or the release assembly. A replay-scoped policy,
   if one is needed, exists only inside the replay, carries its own hashes and is marked replay.
3. Required refusals kept, in 0149 order: `cap_unknown`, `count_missing`, `count_ambiguous`, `selector_mismatch`,
   `vintage_mismatch`, `count_at_cap`, `data_capped`, `record_count_mismatch`. Every existing refusal of
   `assemble()`, `verify_child` and `parse_body` is kept unchanged, including `policy_changed`,
   `selection_changed`, `coverage_gap` and `manifest_missing`; none is loosened for replay.
4. Label kept. A passing pair is `consistent_below_cap`, never complete. Where the tier limit is not established the
   outcome is `cap_unknown`, not a pass.
5. Lineage kept. Each result names its staged receipt and object hashes, run folder, original retrieval time and
   host as recorded, and states "read offline, no request". No original fact is regenerated.
6. Refused years. Responses already recorded as refused stay refused and counted; they are not dropped or relabelled.
7. Review. The pair check is the existing `selection_completeness` of decision 0149, unchanged. Any new code that computes, compares or gates a number here (the offline replay reader) is built
   test-first with invented fixtures for each refusal and the control, each guard removed alone, and needs two
   counted readers from different makers than the builder before use.

## What this does not do

- It does not close S2-T24 #4 criteria or tick any S2-T24 or S2-T26 box. Reset rule, quota scope, keyed-tier period
  and product limits, exhaustion signal, redirect hosts and proof of completeness stay open.
- It does not activate Comtrade, confirm the policy, or build a release table.
- It does not relabel the absence of an assembled Comtrade manifest as either of the two unknowns of 0149; the
  absence stays its own recorded state until a reviewed manifest exists.
- It authorises no live request, no new acquisition and no second read of the provider.

## Consequences

The lead can state, for the named run folder only, per pair, `consistent_below_cap` or the first refusal that
applies. Whether to also build a manifest for `assemble()` is a separate, later choice that needs its own review.

## Sources and limits

Decision 0149 and its anchors above; the code anchors named in **Read first**. The staged files were listed by name
only for this draft; their fields are unverified here. The reader validates them rather than assumes them.
