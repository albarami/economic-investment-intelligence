# Decision 0155: The selected-stage part of S2-T23's first box moves to slice S3, and the publisher's version is recorded as not stated

| | |
|---|---|
| Status | Accepted, 2026-12-05, option A-wide, by the owner in his own words ("A-wide: move to S3 (Recommended)", given at about 09:28 and relayed by the observer's signed paper of 09:28), which satisfies document 14 PLN-32 for a move between slices; the version item is the observer's concurrence of the same paper, under the authority the owner gave it on 2 December, widened 4 December; options A and B are not taken; this record ticks no box |
| Date | 2026-12-05 |
| Owner | The owner |
| Amends | [TASKS.md](../../TASKS.md): S2-T23 (one line after the acceptance criteria; the words of every box kept), S2-T10 (one exclusion line), S3-T11 (one new box), S3-T06 (one new box in its **public-source fact bindings** sub-step); document 12 TST-168, for slice S2 and one identity only, with no line of document 12 edited (item 8); [OPEN_ITEMS.md](../../OPEN_ITEMS.md): PO-S2-80 update; [docs/README.md](../README.md): decision 0155 index row |
| Does not amend | The words of any S2-T23 box; decisions 0146 (PO-S2-80 stays carried to S3-T11 under its item 4) and 0149; the [narrowing record of box 4](../gate/S2-T23-4-NARROWING.md); AGENTS.md and CLAUDE.md; any code, test, plant, bound or tolerance |
| Purpose | Let the slice S2 gate count S2-T23's first box on the stages that slice S2 has proved (the publisher pages and the held read), while the selected stage, which cannot exist until the trade selection is expanded and a Comtrade policy is activated, moves word for word to slice S3, so that the slice S3 gate (the portal launch) cannot pass without it |
| Read first | TASKS.md **S2-T23 — Comtrade registry and free-plan fetch**, **S3-T11 — Review follow-up for slice S3**, **S3-T06 — `sector_facts`** (sub-step **public-source fact bindings**); [the retained metadata evidence index](../gate/S2-T23-1-METADATA-INDEX.md), **Clause-by-clause inventory** and **Remaining full-box evidence obligation**; [decision 0146](0146-slice-s2-open-items-carried-to-their-first-consumer.md) item 4; [decision 0149](0149-comtrade-selection-completeness-test.md); [decision 0154](0154-s2-t21-visible-credit-moved-to-s3.md) items 6 to 8 (the pattern this record follows); document 14 PLN-32 |

## Context and evidence

1. **The box.** S2-T23's first box reads: "publisher, dataset/page, licence words, retrieval date, version, hash,
   schema, count bounds and release-table contracts are recorded". Its other eleven boxes are ticked.
2. **Two stages.** The box binds fields of two stages:
   - the **publisher and held-read stage**: the publisher's pages and the answers already held from the free read;
   - the **selected stage**: the first selected export, its manifest, its receipt-to-table binding and the
     ordinary build of the release table.

   The [evidence index](../gate/S2-T23-1-METADATA-INDEX.md) on main and the lead's reconciliation of
   2026-12-05 find:
   - publisher, licence words and the release-table contract text recorded;
   - dataset/page, retrieval date, hash and schema recorded for the held stage only;
   - version and the selected count bounds missing.
3. **Two code facts on main `fde3aec9`.** These are the lead's reading, and item 6 names their independent check.
   - `custodian/src/eii_custodian/publicdata/comtrade/partition.py`, `initial_partitions`, builds every fetch
     partition by iterating `policy.mirror_partner_keys`. The selected export therefore needs the partner
     expansion, which is PO-S2-80, already carried to S3-T11 by decision 0146 item 4.
   - `custodian/src/eii_custodian/publicdata/comtrade/policy.py`, `activation_check`, refuses with `reset_rule`
     unless the reset rule is `calendar_day`, and with `quota_scope` unless the scope is `keyed_slot`.
     Under the owner's narrowing of 2026-12-04 (box 4), both stay "not stated", so no policy activates as the code stands.
     The same check also reads the count bounds, the period bounds, the reviewed schema (`schema_reviewed`) and the
     chapter mapping. The selected count bounds and the reviewed native mapping are therefore inputs of activation.
4. **Who needs it.** S3-T06's **public-source fact bindings** sub-step names S2-T23 as an input. No screen in slice
   S2 shows a Comtrade figure. The portal launch at the slice S3 gate needs the selected stage, so it moves to slice
   S3, not to the enhancement backlog (PLN-32).

## Options

- **A.** Carry only the partner and product expansion. The box still cannot tick in slice S2 (item 3).
- **A-wide (accepted).** Carry the expansion and everything that depends on it: policy activation with its inputs,
  the first selected export and its ordinary build.
- **B.** Keep everything in slice S2. The S2 gate then waits for a reviewed policy change, a keyed fetch inside the
  free quota and an ordinary build. Decision 0146's carry of PO-S2-80 would also be reversed for this one identity.

## Decision (option A-wide, accepted)

1. **What moves.** These four steps move unticked and word for word to slice S3:
   - the partner and product expansion;
   - Comtrade policy activation, with its inputs: the reviewed native-to-policy mapping (periods, flow and frequency,
     units, valuation, precision and scale), the selected count bounds and the reset and quota fields as
     `activation_check` reads them;
   - the first selected export: its manifest, selected count and byte bounds, receipt-to-table binding and
     comparison input hashes;
   - its ordinary build.

   The expansion and activation go to S3-T11 (item 4). The selected export and its ordinary build go to S3-T06's
   **public-source fact bindings** sub-step (item 5). This record ticks nothing.
2. **The version.** The publisher's API or data version is recorded as **not stated on the publisher's public page**,
   with no inferred value. The evidence is three readings of `https://uncomtrade.org/docs/un-comtrade-api/`:

   | Reading | Date | SHA-256 |
   |---|---|---|
   | Tracked reading in `custodian/publicdata/review/trade_publisher_readings.yaml` | 2026-11-20 | `5ba69b23be248a928ceb2552832bf4e8e3e1343b13b86b5e17069203ab371692` |
   | First-read evidence digest in `custodian/publicdata/comtrade_first_read.yaml` | API-page retrieval date not separately recorded in the cited file. | `03d65817464f5fcd18266487d7a496eb3f512751c677ecbc8af5f3a062df1802` |
   | Held body, retrieved `2026-12-04T09:09:43Z`, status 200, 468494 bytes, unkeyed | 2026-12-04 | `87a106a072a56853f12e093da422213569443f19a2e21815384aa8997abfbbc4` |

   - The held body was found by the holdings lookup that the observer's terms require before any request. It is
     the publisher's page itself, read the day before, so no new request was made and no duplicate was acquired.
     The body stays in the lead's shell.
   - Its visible text states no API, data or release version. The only version-like tokens are endpoint path
     segments: `v1` in the example request addresses of `comtradeapi.un.org`, and `v2` in the site's own
     content-system address. A path segment is not a stated version, as the evidence index's **Version** row
     already holds.
   - A later publisher statement of a version reopens this field, with its own retained, dated and hashed reading.
3. **What stays in slice S2, and its evidence.** Every field of the publisher and held-read stage stays, with its
   evidence:
   - publisher and licence words: `trade_publisher_readings.yaml` and the registry row;
   - dataset/page, retrieval date, hash and schema of the held read: `comtrade_first_read.yaml` and its held answer
     identities;
   - count bounds as slice S2 holds them: the requested cap and the truncation basis "not stated" of `fed27a1c`;
   - the release-table contract: document 03 `pub_comtrade_trade` and the S2-T26 offline benchmark contract;
   - the version, as item 2 records it.

   The gate record entry ticks the box on these. It never records the moved stage as met.
4. **S3-T11 gains one box**, byte for byte. In TASKS.md the decision links of items 4, 5 and 7 read from the repository root (`docs/decisions/...`); every other byte is as quoted:
   "- Moved from S2-T23 by [decision 0155](0155-s2-t23-selected-comtrade-stage-moved-to-s3.md) item 4: [ ] S2-T23's first box, word for word: "publisher, dataset/page, licence words, retrieval date, version, hash, schema, count bounds and release-table contracts are recorded", here for the reviewed partner and product expansion of PO-S2-80 and the Comtrade policy activation it needs. `initial_partitions` runs over the expanded partner and chapter keys. `activation_check` returns no failed check for the confirmed policy with its reviewed native mapping, its selected count bounds and its reset and quota fields. A reset rule or quota scope that the publisher does not state is never activated as a value it does not state. Each existing refusal of `activation_check` keeps its planted case, and each new refusal gets its own."
5. **S3-T06 gains one box** in its **public-source fact bindings** sub-step, byte for byte:
   "- Moved from S2-T23 by [decision 0155](0155-s2-t23-selected-comtrade-stage-moved-to-s3.md) item 5: [ ] S2-T23's first box, word for word: "publisher, dataset/page, licence words, retrieval date, version, hash, schema, count bounds and release-table contracts are recorded", here for the first selected Comtrade export: its manifest, its selected count and byte bounds, its receipt-to-table binding into `pub_comtrade_trade`, its comparison input hashes and its ordinary build. Every pair is `consistent_below_cap` or names its first refusal in the order of decision 0149."
6. **The independent check.** One counted reader of a maker other than Anthropic returns CONFIRMED or REFUTED for
   each of the two code facts of item 3 at `fde3aec9`. If either is REFUTED, the basis of item 1 reopens before the
   S2 box is ticked.
7. **How TASKS.md shows it.**
   - S2-T23 gains one line after its acceptance criteria, byte for byte: "- Moved stage ([decision 0155](0155-s2-t23-selected-comtrade-stage-moved-to-s3.md) item 1): the selected stage of the first box (the partner and product expansion, policy activation with its inputs, the first selected export and its ordinary build) moved unticked and word for word to S3-T11 and to S3-T06's **public-source fact bindings** sub-step. The box's words stay here; the gate record ticks it on the publisher and held-read stage and its own evidence, with the version recorded as not stated on the publisher's public page, and never records the moved stage as met."
   - S2-T10 gains one line beside its sibling exclusions: "Exclusion under decision 0155 item 7: the selected stage of S2-T23's first box is outside this task's blanket dependency and its criteria 3 and 4; it is a criterion of S3-T11 and S3-T06. No other item leaves this task."
8. **How the slice S2 gate counts the move.** At slice S2, TST-168 counts the carries of decision 0098 and those
   that decisions 0146 item 4, 0151 item 4, 0153 item 8 and 0154 item 8 add. This record amends that counting for
   slice S2 and exactly one identity: the selected stage of S2-T23's first box.

## What does not change

Every S2-T23 box keeps its words. PO-S2-80 keeps its owner-confirmed selection and its retained gaps. Decision 0149's
eight ordered refusals and its `consistent_below_cap` label stay. The free budgets and the narrowing of box 4 stay
as recorded. No check, test, plant, bound or tolerance changes. A "not stated" field never becomes a value.
