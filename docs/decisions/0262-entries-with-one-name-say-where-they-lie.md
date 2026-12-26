# Decision 0262: Entries with one name say where they lie

| | |
|---|---|
| Status | Proposed on 2026-12-26. It takes effect when lead 1 accepts it after an independent read by another maker, together with its code. It ticks no box |
| Date | 2026-12-26 |
| Owner | Lead 1 |
| Amends | The rows Outputs and Reads of `resolve` in [document 08](../08_BACKEND.md) section 6.2; the repair of point A60 as [OI-548](../../OPEN_ITEMS.md) words it |
| Does not amend | [Decision 0256](0256-the-search-offers-a-name-once.md), any released table, any key, the order and the number of the entries, the rule that no label of the search holds a digit (BE-49) |
| Purpose | A visitor who finds the same name more than once can tell the entries apart before pressing one |
| Read first | Decision 0256; document 08, `resolve` |

## Context

Since decision 0256 the search offers a reviewed place or a published district without the landmarks of the same name. Three cases are left in which an answer shows one name more than once: landmarks that share a name only with each other, a reviewed place and a district at different points, and a municipality, zone or district beside another place of its name. The buttons are the same to the eye and to a screen reader.

The release holds what is needed: every place has a point and a kind, and every district and municipality has its published name and border.

## Decision

1. **Only a shared name gets a second line.** When two or more entries of one answer have the same English or the same Arabic name after the folding of document 08 section 2.1, each of them carries one line that says where it lies. An entry whose names stand alone carries none.
2. **What the line says.** For a municipality, a zone or a district: that word. For every other place: the published name of the district that holds its point, or of the municipality when there is no such district, when the district's name holds a digit, or when it is the entry's own name. When neither fits, there is no line; nothing is guessed and no nearest district is taken.
3. **The border decides, by the exact test that the search already uses for the land.** A point on the border of two districts takes the one whose key comes first.
4. **The source of that name is credited** with the sources of the entries. The publisher of an entry stands in its line only when the entries of that name come from different publishers.
5. **One place, one entry.** Two entries with the same names, the same kind and the same point are offered once, under the key that comes first.
6. **What stays the same is not hidden.** Entries that still read alike after this, two branches in one district for example, stay in the answer, side by side.

## Consequences

- The answer of `resolve` gains two closed fields for each place, `place_kind` and `within`; the page reads both and shows the line only where item 1 asks for it.
- OI-548 asked for the publisher at every repeated entry. After decision 0256 almost all such entries come from one publisher, and its name would not tell them apart; item 4 keeps it for the case in which it does.
- An answer still holds at most five entries. A name with more than five places shows the first five; saying so is not part of this record.

## Sources

- The count of lead 1 of 2026-12-25 over the landmark list of release `c38e622474ad`: 209 names stand more than once, 135 of them with points more than 1 km from their common middle.
- The code before this change: `product/src/eii_product/tools/resolve.py`, `_matched`, `_prefer_named_places` and `_land`.
