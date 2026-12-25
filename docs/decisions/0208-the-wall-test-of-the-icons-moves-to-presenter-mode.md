# Decision 0208: The wall test of the icons moves to the change that first builds presenter mode

| | |
|---|---|
| Status | Ordered by lead 1 in ruling L-7280, 2026-12-23. It takes effect when this record merges after an independent read by a maker other than its writer, with the icon delivery or before it |
| Date | 2026-12-23 |
| Owner | Lead 1 |
| Amends | [Decision 0193](0193-the-projects-own-outline-icon-set-in-place-of-the-carbon-assumption.md) item 7, the **Wall (N5)** test only: who delivers it. [TASKS.md](../../TASKS.md) S10-T03 |
| Does not amend | Every other part of decision 0193, item 5 with its 40 px and 3 px included; document 11 DES-01, DES-45 and DES-142; the text of any S3-T09 box |
| Purpose | Name the change that owes the wall test, because the page has no presenter mode on which the test could run |
| Read first | Decision 0193 items 5 and 7; document 10, section "9. Layouts, presenter mode and big-screen rules", FE-70; document 11, DES-01, DES-29, DES-45 and DES-142 |

## Context

Decision 0193 item 7 lists three groups of tests that the icon delivery owes. The third measures each glyph in presenter mode, at every room scale, against a box of 40 px and a stroke of 3 px.

At `d8fd7d71fd53` nothing under `web/src` or `web/tests` builds presenter mode or a room scale. One comment in `web/src/styles/tokens.css` names the mode, for the width rule of DES-01. Document 10 gives the presenter layout rule FE-70 to slice S10, and S10-T03 is the task whose text builds the presenter controls. A search of `TASKS.md` for "presenter" found no earlier task that builds the mode or the room scale.

The box of S3-T09 that waits for the icons asks for local fonts, local icons and aligned figures. It does not ask for the wall.

## Decision

1. **What the icon delivery still owes.** Every part of decision 0193 except the wall test: the set, its source record, the renderer, the computed fill of the four marks and the word comparison in both languages, each with its planted faults.
2. **What it must not do.** It writes no stand-in for presenter mode and no test against one. Its record says that the wall sizes were not measured.
3. **Who owes the wall test.** The change that first builds presenter mode, which is S10-T03 as the tasks stand. If another task builds the mode first, that task owes the test.
4. **The test, word for word from decision 0193 item 7.** "At every DES-142 room scale, check each glyph's computed box and stroke width in presenter mode against 40 px and 3 px. Plant the ordinary box and the ordinary stroke separately. If a scale multiplies the stroke, use a separate wall stroke and prove the same values at every scale."
5. **Where it is carried.** In an amendment of S10-T03 and in OI-534, until the test has run.

## Consequences

The S3-T09 box can close on the icon delivery without the wall test. No screen, size or stroke changes by this record. Presenter mode cannot be called complete while OI-534 is open.

## Sources

- L-7280 items 1 to 4 and L-7279 item 1, 2026-12-23.
- Decision 0193 items 5 and 7, and comment N5 of the design read S3L2-T09DESRD.rvD4 as that record cites it.
- `web/src` and `web/tests` at `d8fd7d71fd53`, searched for the mode, its setting and a room scale; `web/src/styles/tokens.css`.
- Document 10, FE-70; document 11, DES-01, DES-29, DES-45 and DES-142; `TASKS.md`, S3-T09 and S10-T03.
