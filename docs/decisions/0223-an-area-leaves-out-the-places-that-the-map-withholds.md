# Decision 0223: An area leaves out the places that the map withholds

| | |
|---|---|
| Status | Ordered by lead 1 on 2026-12-24. It takes effect when this record merges after an independent read by a maker other than its writer |
| Date | 2026-12-24 |
| Owner | Lead 1 |
| Amends | [Decision 0187](0187-release-pub-49-display-context-on-pub-place.md) item 2, for the area only; [decision 0197](0197-projection-only-quarantine-of-four-published-text-fields.md) item 2, only its sentence "`public_point_snapshot` is unchanged"; [document 08](../08_BACKEND.md), its sentence on a broken point snapshot and its two places on the membership of an area |
| Does not amend | The display rule PUB-49 and `place_is_shown`, the points that the map shows, the four quarantined fields of decision 0197, any table, contract, playbook or page |
| Purpose | Let an area be made on a release whose places have no reviewed display context, and read what one release holds once |
| Read first | Decision 0187 items 1 and 2, decision 0197 item 2, and document 08, S3 re-cut exact membership integration |

## Context

On 24 December 2026 lead 1 tried to make an area on a local copy of the real release. Every attempt was refused with `release_point_refused`. The table `pub_place` holds 24,918 rows, and `display_context` is null in every one. Decision 0187 item 1 allows that null, and its item 2 refuses such a place for the map. The map therefore left the rows out and showed the 40,135 places of `places_fsq`. The area read the same layer, met the same rows and refused as a whole.

A null says that the showcase walks were not reviewed. It does not say that a source is broken.

With the refusal set aside in an experiment, an area was still too slow to use, because each request read the five point layers and the land outline again.

## Decision

1. **A null context has its own reason.** The layer withholds a `pub_place` row whose `display_context` is null with the closed reason `display_context_unproven`. The area leaves out the same rows and goes on. An area holds only points that the map shows.
2. **Everything else refuses the whole area, with the reason it had before.** This covers a row without the column, which is not a null; an unknown value; an unusable confidence; a missing or broken source; and a broken check. A null row beside such a row does not hide it. A row left out for its null context is not examined further, because `place_is_shown` also refuses the context before it looks at the confidence or the check.
3. **One read for one serving product.** One process serves one immutable release. The five point layers and the land outline are read at the first valid request that needs them and kept for the life of the process. Requests at the same moment wait for one read. A read that refuses is not kept, and the next request reads again. An invalid request reads nothing. Each application keeps its own, and a caller cannot change it. There is no setting, no time limit and no switch.

## Consequences

The 24,918 rows of `pub_place` are not shown on the map of the next release, and are in no area, until the walks are reviewed. The 40,135 places of `places_fsq` are shown. The count of withheld rows in the layer's answer stays the same; only their reason changes.

A repair of a table under a running product is not seen once its read has succeeded. A new release is served by a new process.

A new value of `display_context`, or another reason that an area may leave out, needs a new decision.
