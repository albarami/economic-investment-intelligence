# Decision 0210: On a classed map, a class cut moves to the nearest place where two values differ

| | |
|---|---|
| Status | Ordered by lead 1 in ruling L-7281, 2026-12-23. It takes effect when this record merges after an independent read by a maker other than its writers. The build merges with it, before the first live release with full activation (ruling L-7296, 2026-12-24) |
| Date | 2026-12-23 |
| Owner | Lead 1 |
| Amends | [Document 07](../07_ECONOMIC_METHODS.md), "Classes of a classed map layer": the **Formula**, the row a to j of the worked example, and MTH-126. [Decision 0061](0061-public-routes-of-slice-s3.md) item 4: the class method it names is the one amended here. The documents change in the build and not in this record |
| Does not amend | The class keys, `CLASS_COUNT`, the four refusals of the method, the wire form of decision 0061 item 11, the browser's checks, any rank, published value or release table, and the layer `fc_firms_per_tower` with its own copy of the rule |
| Purpose | Let a map show the differences that its values hold, when equal values stand at a class cut |
| Read first | Document 07, "Classes of a classed map layer"; `core/src/eii_core/calc/layer_classes.py`; document 11, DES-19 |

## Context

MTH-126 sorts the areas by value and cuts them into five groups of equal size. Equal values may not split, so a cut that falls between two equal values is deleted. The deletion also joins the different values on both sides of it. A layer whose values repeat only at the cuts is then drawn in one colour, as if all values were equal.

By hand, with invented values: 1, 1, 1, 1, 1, 2 has its four cuts between two ones each time. All four are deleted, and the 1s and the 2 share one class.

The plan S3L2-TIEPLAN.p1 compared the present method, the method below and a published quantile method on thirteen invented cases. Lead 1 then measured the three layers of the release `d2c69818aaa5`, which never went live, on 2026-12-24 with both methods, on the values as the page is served them:

| Layer | Present method | Method below |
|---|---|---|
| `zone_electricity_growth`, 88 zones, 0.9 to 6.5 | one class; the legend writes "lowest" beside 6.5, the highest value | five classes of 9, 34, 12, 18 and 15 zones |
| `land_prices`, 269 places, over all values | one class | five classes of 45, 48, 69, 35 and 72 places |
| `night_lights`, 39,019 cells | four classes; the word for the highest class is never used | five classes |

## Decision

1. **Boundaries and targets.** Order the items by value, then key. With `n` items and five classes, target `i` is the whole part of `i*n/5`, for `i` from one through four. A boundary is a position between two neighbours with different values.
2. **The move.** With no boundary there is one class. Otherwise each target moves to its nearest boundary, and to the higher of two equally near. The cuts are the distinct boundaries that the targets reach.
3. **The classes.** They are the runs between the cuts, named from `band_low` upward. The last item of a class is its boundary key. Nothing is rounded.
4. **What this guarantees.** Equal values never split. There are five classes at most and none is empty. One class occurs only when every input is equal. An input with no equal values at a target classifies as before, and no input gets fewer classes than before.
5. **The worked example** a to j of document 07 becomes five classes: 1 to 2 (boundary c), 3 (d), 5 (e), 8 (h) and 13 to 21 (j). Its other rows stand.
6. **A map of equal values says so.** A class group with exactly one class shows, in place of the class word: "Every value here is the same, so the map shows a single colour." This holds for the night legend too. The Arabic text gets its own native review. The legend of `fc_firms_per_tower` never shows the sentence while that layer keeps its present rule.
7. **The legend stays otherwise.** Class names keep their ascending order from `band_low`, also when fewer than five are present. Its native Arabic reading and its night form stay.
8. **No threshold.** The rule adds no threshold, weight or tuned value, and no extra clause for five values or fewer. The browser still chooses no class.
9. **The build.** One piece with its own independent read, before the first live release with full activation. Its tests come first and go red on the present code: the changed example row, the list by hand above, a list whose values repeat only at the cuts, and the property that one class means equal inputs. It plants at least these faults: a deleted cut, the lower boundary at equal distance, a target rounded up, equal values split, and the sentence shown by a layer of another rule.

## Not decided here

- **The firms per tower layer.** It follows the same rule by its own later record (L-7281 item 2). Until then the two rules differ, and document 07 says so.
- **The task and its box.** Lead 1 names them when the build is due.

## Consequences

Nothing changes on a map until the build merges. Then a layer with equal values at a cut gains classes: its areas keep their colour or move up the ramp, never down. A published value, a rank and a release do not change, because the classes are worked out for each request and stored nowhere.

## Sources

- L-7281 items 1 to 7, 2026-12-23.
- L-7296, 2026-12-24: the time of the build, and lead 1's measurement of the three layers.
- L-7289, 2026-12-23: the English words of item 6. The first words held a number word, which the check of the page text refuses (AI-38, FE-40).
- The plan S3L2-TIEPLAN.p1 (SHA-256 of its text begins with `7661da6ed9ac`), its sections 2 to 7, and lane 2's own check of it: twelve rows of its table by a second method and 60,000 invented lists, all in agreement.
- `core/src/eii_core/calc/layer_classes.py`, `equal_count_classes`; `product/src/eii_product/api/public_layers.py`, `class_group`; `core/src/eii_core/calc/firms_per_tower.py`, `_breaks`; `web/src/stage/layers/ClassLegend.tsx`.
- Document 07, "Classes of a classed map layer" and MTH-126; document 11, DES-19; decision 0061 items 4, 7 and 11.
