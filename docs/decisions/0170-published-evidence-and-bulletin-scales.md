# Decision 0170: Published evidence and bulletin scales

| | |
|---|---|
| Status | Proposed; independent review pending |
| Date | 2026-12-10 |
| Owner | The owner |
| Amends | Decision 0122 item 2 for one evidence-only manufacturing field; document 03 section 7.3 and document 07 Residential unit sales and MTH-63 |
| Purpose | Read the supplied published field shapes exactly, without rounding or changing a release column |
| Read first | Decision 0122 items 2 and 3; document 03 section 7.3; document 07 MTH-63 |

## Context and source

The supplied value-free field-shape reading, dated 2026-12-10,
records the Ministry of Commerce and Industry manufacturing evidence field
`value_of_production_million_qatari_riyals` as a JSON float with at most eight
decimal places. It records the Ministry of Justice weekly residential units
sales bulletin's `price_per_square_meter` as a JSON float with at most twelve
places and `area_square_meters` as a JSON float with at most three places.
These are shapes supplied in the task's FACTS.md sections **(a) Manufacturing
industry family** and **(c) Weekly residential units sales bulletin**, with
the second bulletin reader covered by **(c) and (d): the two bulletin sources**.
This record carries no published value. No source export or real receipt is
read by this build, and invented fixtures establish reader behavior only.

## Proposed decision

1. Amend decision 0122 item 2 only for the evidence-only field
   `value_of_production_million_qatari_riyals`: declare eight decimal places
   in `_MANUFACTURING_EVIDENCE_SCALES`. A nonzero ninth place refuses
   `measure_precision`. The read result is discarded. Every other evidence
   field and every stored manufacturing measure keeps six places, with a
   nonzero seventh place refused. `pub_manufacturing.value` remains
   `decimal(18,6)`; no production-value measure or release column is added.
2. Both bulletin readers declare twelve places for `price_per_square_meter`
   and three for `area_square_meters`. A nonzero thirteenth price place or
   fourth area place refuses `measure_precision`. The additions reader keeps
   a whole price as a built-in integer and a fractional price as its exact
   Decimal; transaction agreement compares exact numbers. The singles
   reader holds area and price as exact Decimals. **Nothing is rounded** by
   either reader: no digit is truncated or converted to float. Existing
   missing, text and nonpositive behavior remains in each path. The shared
   measure reader is reused; an equality test guards the two small scale
   declarations at their respective reader boundaries.
3. Computed statistics retain their tested cent rounding, ROUND_HALF_UP,
   and existing contract scales. In particular the additions median is
   computed from the exact kept prices and `pub_property_resi.median_price`
   stays `decimal(14,2)`. `property/quarter.py`, all its computations and
   every release column remain unchanged. `property_value` and
   `area_square_feet` remain integral. The sales bulletin still derives
   price as value over area. ARC-56, BE-21 and every other family are unchanged.
4. Following decision 0122 item 3's reviewed alias pattern, keep exactly two
   `ages_population_aliases` pairs: `80 and Over` → `80 +` and
   `80 فأكثر` → `80 +`. The supplied value-free preflight facts, section 1
   **Additions probe**, identify the Arabic twin spelling; the supplied
   field-shape reading, section **(b) Population splits**, identifies the
   English spelling.
   Apply this map only to `ages_population`; its key must not itself be
   listed and its target must be listed. A malformed map refuses on load
   with `field_map_unreadable`. Resolve the twin to the same category before
   comparing. All other unlisted labels refuse `category_unlisted`.
   Resolve before key validation so two spellings of one key refuse
   `duplicate_key`, never sum into a category.

5. Review the property use map by effective key: one row per building label
   with usage `*`, and one row per exact land usage or `(none)` for an absent
   usage. Never put a wildcard beside an exact row of the same label. Use
   only the existing closed `USE_KEYS` and the `land` and `built` markers for
   the sales bulletin. Buildings take their use from the Arabic label;
   land takes its use from the exact usage. Preserve every existing line
   and every served spelling. Add 50 effective keys: 36 building wildcard
   rows and 14 exact land rows, covering all 57 pairs with no label left as
   a question. The last label names a building without naming its service;
   building usage is not read and cannot classify it. The existing
   `unspecified` class makes no claim, following similar building rows
   already in the map. A later reviewed row change may reclassify it when
   a public source names the service. These are review-row counts, with no
   published measure or source-row count. The supplied value-free preflight
   facts, section 2 **Property assembly path**, supply the category text.
6. The three edited review files are shared fetch-pass inputs of the fetch
   fingerprint:
   - `custodian/publicdata/review/additions_industry.yaml`;
   - `custodian/publicdata/review/additions_splits.yaml`;
   - `custodian/publicdata/review/property_use_map.csv`.
   A change to each voids reuse by design. `fetch/fingerprint.py` is unchanged.

## Evidence and limits

The invented tests `test_additions_published_industry.py`,
`test_additions_published_property.py`, `test_additions_published_splits.py`
and `test_property_published_scales.py` cover the supplied shapes, precise
boundaries, types, twin and duplicate rules. The invented cases in
`test_reviewed_public_labels.py` cover the Arabic twin and near spellings,
resolved duplicate keys, the complete pair census through lookup and
assembly, effective-key uniqueness, review metadata and closed refusals.
PROGRESS.md section **Reviewed Arabic age and property labels** records
real command exits and plant evidence. OI-442 remains open. No acquisition,
source completeness, acceptance box or slice gate is claimed. Independent
review and the lead's source diagnostics remain separate work.

The two C14 lines of this decision changed governed method-card text. The
record's governed-sections hash was recomputed with the validator's own
`_governed_spans`, `_BLOCK` and `GOVERNED_HEADINGS` after reproducing the
old value on main and proving these two lines were the only governed change.
The N7 reconstruction now asserts the exact item 4 alias entry and reverses
only that entry beside the compensation rename; the base pin stays.
PROGRESS.md section **Reviewed age aliases and governed method-card hash**
records the reproduction, re-pin and planted refusals.

## Rollback

Revert this change, including its decision-driven fractional test cases and
age alias. The manufacturing evidence reader again refuses eight-place
values under its six-place rule; both bulletin readers again refuse
fractional price and area; the population reader again refuses the alias.
No release migration is needed because no release column changed.

A revert of the Arabic pair and added use-map rows restores both the Arabic
twin refusal and the unmapped property refusals. No release migration is needed.
