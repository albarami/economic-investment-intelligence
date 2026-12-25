# Decision 0248: Lusail is found where the city is

| | |
|---|---|
| Status | Proposed, 2026-12-25. It takes effect when the owner's delegates accept it and it merges after an independent read by a maker other than its writer. It ticks no box |
| Date | 2026-12-25 |
| Owner | Lead 1 |
| Amends | [Decision 0115](0115-showcase-landmarks-are-reviewed-district-areas.md) item 2, the members of `landmark:0`, and item 3, for a row with a named point district; through them the extent that [decision 0116](0116-showcase-venue-selection-by-reviewed-district-union.md) item 1 takes for Lusail; the texts of [document 08](../08_BACKEND.md) and [document 03](../03_DATA_CONTRACTS.md) named under Consequences |
| Does not amend | The other three showcase areas, the twelve showcase keys and their form, the rule that no label of the search holds a digit (BE-49), the crosswalk, any released table |
| Purpose | A visitor who types Lusail reaches the city, now by the product and later by the data |
| Read first | Decision 0115 items 1 to 4; document 08, `resolve` and `make_area` |

## Context

The reviewed row `landmark:0`, Lusail, names four boundary districts: Lusail 69, Lusail 70, Wadi Lusail and Lusail West. They were taken because their names hold the word Lusail. Lusail West (`QAT003096699`) lies in the south-west of the country and does not touch the other three.

The gazetteer point of such a row is one point on the surface of all its districts together (decision 0115 item 3). For a shape of separate parts that point stands in one of the parts, and nothing in the rule says in which. Here it stood in Lusail West, 71.48 km from the nearest of the two districts that carry the name with a number. The search for Lusail led there, and the map drew a mark with that name there. Every number of that answer belonged to the wrong place.

Lead 1 found this on 2026-12-25 on the staged page of release `7701455f896f` and stopped that release (ruling L-7309). The first live release `2170c281a517` has the same mark.

Lead 1 then checked every named place of the stopped release:

| What was checked | Count | Failures |
|---|---|---|
| Named places | 8,092 | none without a point |
| Districts and zones: the point lies in the place's own area | 872 | 0 |
| Other places that carry exactly the name of a district: the point lies within 5 km of a district of that name | 8 | 1, Lusail |
| Showcase rows made of districts: the districts hang together | 4 | 1, Lusail |

Nine landmarks stand up to 70 m outside the land outline. They are small and near the shore, and no visitor is misled by them.

## Decision

1. **The product does not use the wrong row.** A closed list in the code names the withdrawn place and the district that answers for its name. It has one entry: `landmark:0`, answered by `district:QAT001069812`, Lusail 69.
   - The search for "Lusail" and for "لوسيل" gives one candidate, under these names without a number, with the key, the point, the cell and the source of the district row.
   - If a release does not hold that district, the name gives `NO_DATA`. The old point is never used instead.
   - An area asked with the old key is refused like a key that the release does not hold (`INVALID_ARGUMENT`), with the sentence that the page already has. The form of the key stays valid.
   - The layer of landmarks and the membership of an area leave the withdrawn row out. An announced project takes no point from it.
2. **Why one district is a true answer.** An area around a named place is a circle, a walk or a drive around one point, and the page shows that point. The point of Lusail 69 lies inside the district, about 1.2 km from its edge. Of the 22 other listed places whose English name holds the word Lusail, the nearest three stand 1.2 km from it and the farthest 13.4 km, and none stands in Lusail West.
   - **The name covers more than this district.** Lusail 70 and Wadi Lusail belong to it too. No text calls Lusail 69 the whole of Lusail, and no figure of the district is shown as a figure of the city.
   - Wadi Lusail is still found by its own name. Lusail 69 and Lusail 70 hold a number in their names, so the search does not offer them under those names (BE-49); that rule is not changed here.
3. **The row in the data has three members.** `landmark:0` names `QAT001069812`, `QAT001070813` and `QAT001070121`. Its `member_reason` says that Lusail West shares the word and not the place. A venue is no longer counted to the Lusail extent of decision 0116 because it stands in Lusail West.
4. **The row says which district carries the point.** Leaving one district out is not enough: the point on the surface of the remaining three stands in Wadi Lusail, west of the city. A row made of districts may therefore name one of its own members in a field `point_member`. The point is then the point on the surface of that district alone. For Lusail it is `QAT001069812`, so the data gives the same place as item 1. A row without the field keeps the rule of decision 0115 item 3.
5. **Two refusals guard the next assembly.** Each is closed, is registered in the refusal policy and has its planted case.
   - `landmark_members_apart`: the districts of a row do not hang together. Two districts are neighbours when at most 0.0001 degree, about 11 m, lies between them, and every district must be reached from every other through neighbours. The four rows of today: Lusail in its old form refuses; Lusail with three members, West Bay, Msheireb and The Pearl pass.
   - `landmark_point_member`: `point_member` is not text, is not one of the row's own members, or stands on a row that is not made of districts.
6. **The check of the names is repeated.** Before each release that carries a new gazetteer is signed, the check of the table above runs over every named place, and its counts and failures go into the release's record. A place that misleads is repaired or withdrawn first.
7. **When the entry of item 1 goes.** The data repair of items 3 to 5 is a change of its own. The entry stays until a release that holds the repaired row is live, and then goes in the next change of the product. Until then it does no harm, because both give the same place. A release that takes new code and old tables is safe only while the entry stands. A test holds the entry against the reviewed file: today it demands the wrong member, and the data repair changes it to demand that `point_member` is the district of the entry.

## Consequences

- Document 08 says at `resolve` and at `make_area` what a withdrawn place answers. Document 03 points from the rule for district rows to items 3 to 5. OI-568 holds the data repair and the end of the entry.
- While the entry stands, the map has one mark of a landmark less, and the count of that layer is one lower.
- No number of any other place changes.

## Sources

- The counts and distances: lead 1's reads of the tables of release `7701455f896f` on 2026-12-25, 13:49 to 13:57 (every named place; the three districts against each other; the district of the answer). The geometry is that of `bnd_hdx`, the public boundary source of decision 0115.
- The reviewed row: `custodian/publicdata/review/showcase_gazetteer.yaml`. The rule for the point: `custodian/src/eii_custodian/publicdata/places/stage.py`.
