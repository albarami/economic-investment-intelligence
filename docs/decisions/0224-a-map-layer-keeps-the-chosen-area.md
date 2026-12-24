# Decision 0224: A map layer keeps the chosen area

| | |
|---|---|
| Status | Ordered by lead 1 on 2026-12-24. It takes effect when this record merges after an independent read by a maker other than its writer |
| Date | 2026-12-24 |
| Owner | Lead 1 |
| Amends | [Document 10](../10_FRONTEND.md), S3-T10 Public opening implementation, its sentence on a replaced or withdrawn layer payload; the clearing that the area state of task S3-T13 was built with |
| Does not amend | Which acts of the visitor clear the area; the building permits' payload for a drawn area; the point membership that the server gives with an area ([document 08](../08_BACKEND.md)) and `filterPublicToOutline`; any table, contract, playbook, credit or text |
| Purpose | Let the answer of the guided story appear whatever the order in which the map layer and the area arrive |
| Read first | Document 10, S3-T10 Public opening implementation; TASKS.md, S3-T13 and S3-T10 |

## Context

The guided story asks for a place, an area, an activity, a map layer and then the evidence. The area state of S3-T13 cleared the presented area, its filtered layers and its pin whenever the layer payload was replaced or withdrawn, so that no area state outlived the payload it was filtered from.

On 24 December 2026 lead 1 walked the story on a local copy of the real release. A layer payload that arrived after the visitor had used an area cleared that area: no call had failed, and the prepared answer never appeared. Choosing another map layer after the area, which is the order of the story itself, greyed out the last step. With the layer in place before the area was used, the answer came.

A page that gives no answer for the story's own order does not work for the visitor.

## Decision

1. **The chosen area belongs to the visitor.** A layer payload that arrives first, is replaced or is withdrawn keeps the presented area, its answer, its pin, its outline and a request that is on its way.
2. **No stale state.** After each payload the points shown for the area are chosen again from the new payload, by the point identifiers that the server gave with exactly this area, as if that payload had been held before the area was made. The browser never tests a coordinate for this. While no payload is held, no filtered layer is shown. An area that no answer named gets no point.
3. **What still clears an area.** The visitor's own act: another tool, another place or shape, escape, Reset. A refused answer for a new request. A layer payload of another release than the release of the area's answer: the identifiers of one release never choose the points of another. For the same reason an answer of another release than the held payload shows no filtered layer until a payload of its own release arrives.
4. **An answer that was overtaken stays away.** An answer to a request that the visitor has since left never comes back, whatever payload arrives.
5. **The building permits keep their own rule.** A payload of building permits for a drawn area already holds that drawing and its polygons, and stays as it was.

## Consequences

The shell names the release of each layer payload to the area state; a payload whose release is not named is compared with nothing and keeps the area.

Item 3 holds in full for the visitor's own acts. Another tool or another place takes the area, its outline, its cards and its request away together, so no figure stands under the name of another place and Next is never offered without an area. Before this piece another tool ended the request alone, and another place changed only the name. An area drawn on the map carries no place name. The drawing goes with its area too, also one whose request still runs. The last press counts, of a preset or of a drawing, also while an earlier request runs. The sentence that a story failed stands only for the area whose story failed.

When a layer of another release arrives, the open story of the old release goes in the same step, and the old request is closed: no page is drawn with facts of two releases.

The tests that asserted the clearing are turned and assert the kept area with the points of the new payload. The old form, planted, turns them red.

Another reason that clears a chosen area needs a new decision.
