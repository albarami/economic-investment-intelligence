# Decision 0260: The opening shows no marks until a visitor asks

| | |
|---|---|
| Status | Proposed, 2026-12-26. It takes effect when it merges after an independent read by a maker other than its writer |
| Date | 2026-12-26 |
| Owner | Lead 1 |
| Amends | [Decision 0207](0207-the-lit-opening.md) items 3 and 4, its purpose and the words "matching drawn names" of its item 2; document 11, DES-05, DES-53, DES-61, DES-68 and DES-131; document 10, its paragraph on the first screen and its section "S3-T10 Public opening implementation" |
| Does not amend | Decision 0207 items 1 and 5; the six questions and their order; the area views and their layers, keys and credits; the source chain; any released table or server read |
| Purpose | The first view is a clear map with one question. A mark appears because a visitor asked for it |
| Read first | Decision 0207; document 11, DES-61 and DES-131 |

## Context

The opening draws every named health centre and the planned rail before a visitor has asked anything. Around Doha the marks cover each other, and the page does not say why these two topics stand there and no other. The same two topics are one press away: the questions "Where are the health centres?" and "Where is rail planned?" open their own views with marks, key, credit and source.

## Decision

1. **The first view.** The opening shows the base map, the question card and the map controls. It draws no health centre, no planned line and no planned station. With nothing drawn there is no key, no credit of the national GIS centre and no Sources button; the credit of the base map stays visible.
2. **A question shows its topic.** One press on the question of the health centres, or of the planned rail, opens the view of that topic as before, with its marks, its key, its credit, its source and its own sentence when its data is missing.
3. **A search asks for one place.** The search of the opening still finds a health centre or a planned station by either published name. Pressing a result draws that one place with its sign and its name and opens its card. While it is drawn, the key names its kind and the credit of its source stands below the map, whole. A second result replaces the first. Closing the card takes the place, its key and its credit away.
4. **Missing data is named when it matters.** The opening shows no sentence about a missing layer at the start. When a visitor has sent a search and one of the two lists could not be read, or is empty, the sentence for that list stands with the search, because the search could not look there. While a list is still loading, no sentence stands for it; the sentence comes when the read fails or returns nothing. It goes when the text is changed.
5. **Start over** returns to the clear map from every view, with no mark, no card and no text in the search.
6. **Every window and both languages** follow items 1 to 5 alike.

## Consequences

- The page follows this record when the build of S3-T36 lands. Until then it draws the marks at the start.
- No topic, name, source or figure leaves the page. Each stays one press or one search away.
- A test that expects marks, a key or a credit of the two layers at the start changes to the clear map, and the same demands are asked again where the marks now appear: in the views of the two topics and for a found place.
- Decision 0252, still proposed, and the second round of the map design describe the pair of topics on the opening. Where they do, this record goes first; their new signs, streets and price cases are not touched.
- The new design of the whole page (S3-T35) starts from this clear map.

## Sources

- `web/src/stage/layers/opening.ts`, `OpeningMarks.tsx`, `OpeningCredit.tsx` and `web/src/journeys/PublicOpening.tsx` at `1c95b67c6dfd`: what the opening reads, draws, names and searches.
- Decision 0207, items 2 to 5.
