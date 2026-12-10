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

The supplied value-free field-shape reading for S2-ADDP.b2, dated 2026-12-10,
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
4. Following decision 0122 item 3's reviewed alias pattern, add the sole
   `ages_population_aliases` pair `80 and Over` → `80 +`. The supplied
   FACTS.md section **(b) Population splits** identifies those two spellings.
   Apply this map only to `ages_population`; its key must not itself be
   listed and its target must be listed. A malformed map refuses on load
   with `field_map_unreadable`. Resolve the twin to the same category before
   comparing. All other unlisted labels refuse `category_unlisted`.
   Resolve before key validation so two spellings of one key refuse
   `duplicate_key`, never sum into a category.

## Evidence and limits

The invented tests `test_additions_published_industry.py`,
`test_additions_published_property.py`, `test_additions_published_splits.py`
and `test_property_published_scales.py` cover the supplied shapes, precise
boundaries, types, twin and duplicate rules. PROGRESS.md section
**S2-ADDP.b2 — exact published scales and one reviewed age label** records
real command exits and plant evidence. OI-442 remains open. No acquisition,
source completeness, acceptance box or slice gate is claimed. Independent
review and the lead's source diagnostics remain separate work.

## Rollback

Revert this change, including its decision-driven fractional test cases and
age alias. The manufacturing evidence reader again refuses eight-place
values under its six-place rule; both bulletin readers again refuse
fractional price and area; the population reader again refuses the alias.
No release migration is needed because no release column changed.
