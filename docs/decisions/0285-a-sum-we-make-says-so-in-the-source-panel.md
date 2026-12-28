# Decision 0285: A sum we make says so in the source panel

| | |
|---|---|
| Status | Proposed, 2026-12-28. It takes effect when it merges after an independent read by a maker other than its writer. It claims no passed check |
| Date | 2026-12-28 |
| Owner | Lead 1 |
| Amends | [Decision 0238](0238-what-the-release-holds-at-the-pressed-spot.md) item 8, the closed list of `method_key` only |
| Does not amend | Any figure, how it is calculated, the lineage, or any privacy or release rule |
| Purpose | Never call a figure published when the page has added published rows |
| Read first | Decision 0238 |

## Context

The card of a municipality shows its active licences over all activities. The publisher gives the certificates by municipality and activity; the point tool adds the rows of the newest snapshot. The chain of this figure carried `published_figure`, so the source panel said that its source publishes it. The figure is right; that sentence was not.

## Decision

1. The closed list of `method_key` gets one more key, `licences_added`. The list is now: `published_figure`, `straight_line_distance`, `places_in_reach`, `centres_in_radius`, `zone_electricity`, `licences_added`.
2. The metric `municipality_licences_active` carries `licences_added`, and no other metric does. Server and page refuse every key outside the list, as before.
3. The panel says in both languages that the page adds the active licences of all activities, and that one certificate can count more than once if it names several activities. The label says that the figure is added.
4. Whether one certificate can name several activities is not settled by the source's documentation held here. The sentence therefore says "can". An answer from the source would change the sentence, not this rule.

## Consequences

- A later figure that the page adds, counts or compares gets a key and a sentence of its own before it is shown.
- Undo: revert the one change. No data and no stored state depend on the key.
