# Decision 0187: Release PUB-49 display context on pub_place

| | |
|---|---|
| Status | Accepted, 2026-12-17 |
| Acceptance | Accepted jointly by the advisor and the observer under the owner's delegation of 14 December 2026, after an independent APPROVED read by another maker, and recorded by lead 1 as ruling L-6524; the acceptance carries three conditions, recorded in this record's "Evidence still required" as required evidence. |
| Date | 2026-12-17 |
| Owner | The lead |
| Scope | [TASKS.md](../../TASKS.md) S3-T12 box 1 (b), the `pub_place` points of the Public places layer |
| Amends | [Document 04](../04_PUBLIC_DATA_PACK.md) PUB-48; [document 03](../03_DATA_CONTRACTS.md) **7.2 Table catalogue**, **7.3 Columns** under DAT-120 and **Fixed Public route reads (S3-T22)**; [document 12](../12_TESTING_AND_QUALITY.md) beside TST-196; the [decision index](../README.md) row |
| Read first | [Document 04](../04_PUBLIC_DATA_PACK.md) PUB-48 to PUB-53, [document 03](../03_DATA_CONTRACTS.md) sections 7.2 and 7.3 and [AGENTS.md](../../AGENTS.md) rules 11, 16, 17 and 46 |

## Context

The S2-T06 places stage writes every kept row to `pub_place.jsonl` and the
shown IDs separately to `build_report.json` (`places/stage.py`, `run_places_stage`).
The fixed read `layer_public_places.sql` projects all rows. In
`product/src/eii_product/api/public_layers.py`, `ordinary` can therefore create a
listing fact and point without applying the stage's PUB-49 display rule.

The retained S3-T12 box 1 (b) test is
`product/tests/test_public_layers_http.py::test_s3_t12_box_1_b_ordinary_confidence_on_the_served_layer`
(held separately in `b2b/test_public_layers_http.py`). The served layer
`/api/layers/public_places` drew both outside points. The test found the
0.7000 point as expected, then failed to exclude 0.6999. The supplied
`b2b/run-product.log` records one failure, 42 passes and exit 1 on the plan's
base `fd33703c2b50`.

The release lacks the reviewed showcase walk polygons. A prepared-story place
can have a check outside every walk, and a place inside a walk can lack a check
(PUB-52 and document 03 section 7.3, verification population). Verification
history alone cannot establish membership.

## Decision

1. **Release the context.** Add `pub_place.display_context` to the Public row
   keyed by `place_id`. In document 03's column notation this is
   `display_context` string (Y), nullable text. The `publicdata` places stage
   combines the reviewed walk membership from `places/build.py` (`_inside`)
   with the PUB-51 absorption map in `places/display.py` (`resolve_duplicates`).
   Only three non-null values are allowed.
   - `absorbed` identifies the duplicate ID merged into another record.
   - `showcase` identifies an unabsorbed point covered by any reviewed PUB-52 ten-minute walk.
   - `outside` identifies an unabsorbed point proved outside all those walks.

   Leave unproven membership null and retain its pending or blocked coverage
   reason (DAT-07). Carry the context through `DuplicateOutcome` and
   `PlacesResult` to `run_places_stage`. Bind it through `Production.frame`
   and its versioned `record` in `assembly_adapters.py` and the reviewed release
   specification read by `release/producer.py` (`_candidate`). Only the verified
   release crosses planes ([document 02](../02_ARCHITECTURE.md) ARC-02).
   The product never reads the stage files or imports custodian code.

2. **Option (i) applies PUB-49 on the served path.** Have the stage's `_shown`
   and `ordinary` call one predicate, `eii_core.calc.scan_places.place_is_shown`.
   Move `_OPEN` and `CONFIDENCE_MIN` (0.7000) into that core module. Use the
   constant in `confidence_passes` in place of its literal and re-export it
   from `display.py`. In `ordinary`, guard each `pub_place` before creating
   a fact or feature.
   - Refuse missing, null or unknown context for map use. Never assume `outside`.
   - Exclude `absorbed` before testing status or confidence.
   - For `showcase`, show the point only if the latest check is `verified_open`,
     even below threshold. Hide it at any confidence if there is no check or
     the latest status is `closed_or_moved`, `not_found` or `duplicate`.
     A later closure supersedes an earlier opening.
   - For `outside`, ignore verification status. Use `confidence_passes` on the
     stored `decimal(5,4)` without further rounding. Show 0.7000 and above.
     Hide 0.6999 even with a `verified_open` check.

   Project the column in `layer_public_places.sql` and `layer_public_places.toml`.
   Use one batched `LayerRead.rows` read of `pub_place_verification` through
   `scan_places_verification`. Group by `place_id` and use `latest_verification`
   to select the latest `check_date`, matching `places/review.py` (`latest_status`).
   Check the governing verification's lineage with `LayerRead.checked` and
   retain the place source checks in `LayerRead.fact`. Refuse display on a
   broken chain. Silently skip valid hidden rows so `public_point_snapshot`
   follows the emitted IDs. Include the read in `public_layer_descriptors`
   and the two-store proof's `RESOLVE_ROUTE_QUERIES`.

3. **What this amends.** The [decision index](../README.md) holds its accepted
   row. This round makes the following amendments (ruling L-6495 item 4 and
   L-6504 item 3).
   - In document 04 PUB-48, extend the field list to allow `display_context`
     solely as derived display metadata from the reviewed walks and duplicate
     decisions. PUB-49 supplies the rule and stays unchanged.
   - In document 03 **7.2 Table catalogue**, add the map reader for `pub_place`
     and `pub_place_verification`. In **7.3 Columns**, add item 1's nullable
     text field under DAT-120. No existing consumer reads this new field.
     In **Fixed Public route reads (S3-T22)**, bind the projection and batched
     verification read of item 2.
   - In [document 12](../12_TESTING_AND_QUALITY.md) beside TST-196, require
     the column and its closed values, separate map refusals for a missing
     field, null and an unknown value, and the display cases in item 2.

4. **Effect on earlier work.** Only `pub_place` gains a column. Its key, rows,
   source fields and reviewed `merged_ids` stay intact. The new field records
   the result of testing the source point against reviewed walks and checking
   the ID against the duplicate decisions. These operations describe the
   build's treatment of a row and assert no new fact about the business.
   PUB-48's ban on synthetic or invented attributes still applies. Every other
   table keeps its schema. `pub_place_verification` retains every check.
   `pub_place_fsq` keeps its own source, attribution and release date (PUB-102).

   Keep the stage report's `shown` list. The same inputs must give the same
   selections and candidate checks. The approved S2-T06 results stand
   (TASKS.md, entries E20, E44 and E47). The guard would remove ineligible
   points and their facts from the served layer and their IDs from the area
   snapshot. The wire format, `scan_places` policy (`tools/scan_places.py`,
   `_places`) and PUB-50 caveat stay unchanged.
   Rebuild under a fresh `release_id`, verify the schema and reload both
   PostgreSQL and DuckDB (DAT-82, DAT-84, DAT-124). Earlier releases and the
   evidence tied to their IDs remain immutable.

## Rejected option (ii)

Writing a `shown` flag from `result.shown_ids` in `run_places_stage` would
save the verification read. The retained test clones one registered row twice,
changing only the ID and confidence. Both copies inherit the same flag, so
that flag alone cannot distinguish the points. `CardStore.fetch` in
`product/tests/test_tools_http.py` projects the columns without executing SQL
filters. Storing a verdict on the place would exceed the metadata allowed in
item 3 and need its own rule 46 amendment to PUB-48 and section 7.3.

## Evidence still required

The approved S3L1-T12B1BPLAN.p2 plan and its independent read
S3L2-T12B1BPLANRD.rv1 support option (i) (ruling L-6487 item 4). Approval of
the plan leaves this decision, implementation and box 1 (b) open.

Extend the expected row in `test_places_stage_survivors.py`
(`test_place_rows_have_one_exact_compact_unicode_line`) by this field alone.
Retain the existing checks for walk membership, selection, confidence and
source attribution.

- `test_places_display.py` — `test_showcase_override_uses_the_provider_polygon`
- `test_places_stage.py` — `test_file_areas_select_the_flagship_and_the_shown_points`
- `test_scan_places_calc.py` — `test_threshold_boundary`
- `test_public_layers_http.py` — `test_mixed_places_preserve_record_source_and_release`

Keep the failing b2b test unchanged. On invented data, vary only the walk
membership of a verified-open 0.6999 point. Require the point and fact inside
and neither outside. Compare the stage's shown `pub_place` IDs with those in
the HTTP layer and area snapshot for the same outline. Once the test passes,
bypass only the `ordinary` guard. Require the original 0.6999 assertion to
fail with 0.7000 still present. Restore the guard byte for byte and require
the retained test, mounted, area and scan tests and the lead's two-store
parity proof to pass ([document 14](../14_IMPLEMENTATION_PLAN.md), S3-T24).

The acceptance carries three conditions, recorded here as required evidence
and not as facts already shown. [Document 12](../12_TESTING_AND_QUALITY.md)
records the same three beside TST-196.

- Condition 1. The lineage of `display_context` names the method and its
  version for the reviewed walks, with the PUB-51 map.
- Condition 2. The paired 0.6999 and 0.7000 plant includes an `outside`
  point whose latest check is `closed_or_moved` at 0.7000, which is shown,
  matching the stage's `_shown`.
- Condition 3. The mounted test and both stores exclude an `absorbed`
  point whose latest check is `verified_open`, before its status is read.

## Change triggers and rollback

A change to membership, duplicate precedence, the display rule, the field's
values or its consumers requires a reviewed amendment under rule 46. Apply
DAT-121 to any incompatible contract change. To withdraw the accepted record,
revert this record and its index row together in one reviewed pull request.
Include the matching amendments in the rollback. If deployed,
restore the previous application and its matching verified release together.
Never rewrite an old release or default an absent column to `outside`.
