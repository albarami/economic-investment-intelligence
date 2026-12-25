# Decision 0256: The search offers a name once

| | |
|---|---|
| Status | Proposed, 2026-12-25. It takes effect when lead 1 accepts it and it merges with its code after an independent read by a maker other than its writer and its builder. It ticks no box |
| Date | 2026-12-25 |
| Owner | Lead 1 |
| Amends | The row Outputs of `resolve` in [document 08](../08_BACKEND.md) section 6.2 |
| Does not amend | Any released table, any key or its form, `make_area`, the marks and layers of the map, the rule that no label of the search holds a digit (BE-49), decision 0248 |
| Purpose | A visitor who types the name of a place that this project has reviewed, or of a published district, is led to that place and to no other |
| Read first | Document 08, `resolve` |

## Context

The gazetteer holds the reviewed showcase places, the published districts and the landmark list of the national GIS centre. The same name can stand in more than one of them. The search then offered every row under the same words, and a visitor could not tell them apart. Two of these rows lead elsewhere:

| Landmark row | Its names | Where its point lies |
|---|---|---|
| `lm-ae52-1acf-811e-f311` | The Pearl / اللؤلؤة | On the road at the western end of the district of that name, 2.77 km from the reviewed place |
| `lm-8ca0-c7ea-cb8a-759e` | Musheireb / مشيرب | In the next district, Fereej Abdel Aziz, 0.38 km outside the reviewed area |

Decision 0246 excepts these two for the second live release only, and asks for this repair right after the switch.

## Decision

1. **A landmark does not stand beside its better-known namesake.** When the typed text matches, by an English or an Arabic name, a reviewed showcase place or a published district that the search can offer, the rows of the source `gis_landmarks` are left out of that answer.
2. **One place, one entry.** When a reviewed showcase place and a published district match by name and have the same point, only the reviewed place is offered. With different points both stay.
3. **One row answers with the reviewed place.** `lm-8ca0-c7ea-cb8a-759e` is not offered by the search. Its English name "Musheireb" finds the reviewed place Msheireb, `landmark:2`. It is a closed list with this one entry; a further entry needs its own reviewed change.
4. **What stays.** A landmark whose name no reviewed place and no district has is found as before. A match by an alias removes nothing. Municipalities, zones and activities are not touched. The marks on the map stay, and an area can still be made from each of them.
5. **If the better-known row cannot be offered,** because its point is missing or lies outside the land, the landmark stays in the answer. Item 3 is the exception: its row is never offered.

## Consequences

- Fewer entries under some names; no figure of any place changes.
- Landmarks that share a name only with each other are still offered side by side. Telling them apart is the work of the next page update (OI-548).

## Sources

- The two points and their distances: lead 1's read of every source of release `c38e622474ad` that can place a point, 2026-12-25, 21:05.
- The code before this change: `product/src/eii_product/tools/resolve.py`, `_collect` and `_matched`.
