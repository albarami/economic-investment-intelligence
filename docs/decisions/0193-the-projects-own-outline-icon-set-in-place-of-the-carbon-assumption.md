# Decision 0193: The project's own outline icon set in place of the Carbon assumption

| | |
|---|---|
| Status | Accepted, 2026-12-23: answer A to both questions. Decided jointly by the advisor and the observer under the owner's delegation, on the exact proposal at `1abeb5f7afa3`, which S3L2-T09B6RECRD.k1 (Moonshot) had read and returned APPROVED; recorded by lead 1 as ruling L-7262 |
| Date | 2026-12-21 |
| Scope | [Document 11](../11_DESIGN_DIRECTION.md), DES-45 and its two ASSUMPTION rows, [OI-89](../../OPEN_ITEMS.md) and the [TASKS.md](../../TASKS.md) S3-T09 amendment under decision 0064 item 42. |
| Amends | Four passages, amended in the change that accepts this record (N1). In document 11, the DES-45 design row in “Space, grid, elevation and icons”, the DES-45 row “The Carbon icon set, subject to a licence check at slice S0” in the assumptions list, and the Carbon Design System repository row in the Sources table. In OPEN_ITEMS.md, the recommendation under OPTIONS in OI-89. |
| Purpose | Choose a local outline set and a withholding symbol while keeping the grid, strokes, visible words and licence record required by DES-45. |
| Read first | [Decision 0042](0042-the-front-end-foundation.md) item 8, [decision 0064](0064-the-narrowing-rows-decided.md) item 42 and [OPEN_ITEMS.md](../../OPEN_ITEMS.md), OI-43 and OI-89. |

## Context and evidence

DES-45 names Carbon as an assumption. OI-89 records a licence check that left the grid and stroke open. The project never installed the set (L-7076 item 4). At `b4fbfff2f475041c7143a0b008510bb0447368ec`, `web/package.json` lists no Carbon package and `web/src` has no Carbon use. Replacing the assumption needs a decision under [AGENTS.md](../../AGENTS.md) rule 46.

The lead found filled paths in `@carbon/icons` 11.92.0. Resizing a silhouette gives no outline stroke to set. The corrected count covers all 2,882 SVGs. Only eight use a 24-unit box, and none of those eight is pause, play or lock (L-6356 item 2, corrected by L-6372).

The design input S3L1-T09DES.b1c, sections 1 to 4, used `d203641bfa14`. The same eight inline SVG sites were checked at the head above. Only the motion button moved. It now sits inside the `display-options` group in `display-controls`. Two sites need DES-45 icons.

| Site | File and element at this head | Role |
|---|---|---|
| Motion | `web/src/app/TopBar.tsx`, `TopBar` button `data-control="motion"`, `control-glyph` | Control icon for pause beside `motion.pause` or play beside `motion.resume`. |
| Area lines | `web/src/controls/AreaOutline.tsx`, `AreaOutline` SVG `area-lines` | Map overlay for the outline and drawing progress. |
| Context ring | `web/src/controls/ContextRing.tsx`, `ContextRing` group `data-part="context-ring"` | Dashed boundary of the wider area on the map. |
| Line sample | `web/src/controls/ContextRing.tsx`, `ContextRing` SVG `context-sample` | Legend sample beside `story.widerArea`. |
| Lock | `web/src/facts/ProvenanceMark.tsx`, `WithheldMark` and the `lock` path in `Glyph` | Withholding symbol only, beside `chip.refused` (DES-46). |
| Observed | `web/src/facts/ProvenanceMark.tsx`, `EvidenceMark` and the `disc` circle in `Glyph` | Filled disc in the DES-69 evidence key. |
| Inferred | `web/src/facts/ProvenanceMark.tsx`, `EvidenceMark` and the `ring` circle in `Glyph` | Open ring in that key. |
| Still to test | `web/src/facts/ProvenanceMark.tsx`, `EvidenceMark` and the final path in `Glyph` | DES-69 requires an open diamond. |

The motion button has the ordinary outline. The three drawing tools in `web/src/controls/DrawTools.tsx` currently render words alone. In `web/src/styles/answer.css`, `.mark-glyph` sets `fill: currentColor`. The lock and diamond paths inherit it. Only the ring overrides it. These are source observations. The wall sizes have yet to be measured (N2, N5). The design read S3L2-T09DESRD.rvD4 approved the input with seven non-blocking comments.

## Decision

The project's own set is selected. The following applies. Items 1 to 7 describe the delivery change, which has not been made: it comes after the first live release, as its own reviewed change (L-7262 item 3).

1. **The set.** The project will draw each icon once and reuse it. The set will start with pause, play and lock. That list covers the eight sites above and stays open. Each later glyph, including the polygon, radius and travel-time tools of DES-173 and further icons of DES-46, will follow the same box, stroke and source record and enter `SOURCE.md` (N4, OI-533). The map drawings, line sample and DES-69 evidence key will keep their own roles.

2. **Source.** The project is the author of the three outline paths (L-7076 item 4). The following locations identify the drawings at the head above.
   - Pause and play in `web/src/app/TopBar.tsx`, `TopBar` paths `MOTION_GLYPH.pause` and `MOTION_GLYPH.play`, blob `4ba2a7fbf84e76baa4866c18aeddee41c2136751`.
   - Lock shackle and body in `web/src/facts/ProvenanceMark.tsx`, the `lock` branch of `Glyph` used by `WithheldMark`, blob `477d1beed2885711b6304af7d266501bd3710de8`.

   At delivery, `SOURCE.md` will record the project authorship and the commit that introduced each path, including any change to the lock drawing (N7).

3. **Revision and licence.** The internal asset revision will be `1.0.0`, recorded with the source commit and file hashes at delivery. There is no published package or npm pin for the set. The root [LICENSE](../../LICENSE) applies. All rights are reserved. Use, copying, modification or distribution requires prior written permission from the copyright holder. Third-party data and software retain their own licences. If a library is ever imported, decision 0042 item 8 requires the first importing task to read the current official documentation and record an exact pin, retreat pin and reference note.

4. **Local delivery.** A later reviewed change will place one typed `paths.ts` holding exactly `pause`, `play` and `lock` beside `LICENSE` and `SOURCE.md` in `web/src/icons/eii-outline/`. One inline SVG renderer bundled by Vite will draw the paths locally, with no remote request, install or runtime SVG parsing.

5. **Rendering.** Each icon will sit beside its visible word in a fixed square, with `viewBox="0 0 24 24"`, `fill="none"`, `stroke="currentColor"`, round joins and caps and `vector-effect="non-scaling-stroke"` on each painted path. The ordinary box is 24 px with a 2 px stroke. Presenter mode alone uses 40 px with a 3 px stroke (DES-01, DES-45). The shared map stroke will stay unchanged.

6. **Arabic.** The icon and word will follow the reading order. Pause, play and lock will keep their orientation in both languages, including the right-facing play triangle. Only a navigation glyph explicitly marked as directional will mirror. The SVG layer as a whole will never mirror (DES-143, DES-144).

7. **Tests owed by the delivery change.** Each test must first fail at its own assertion for the stated violation and pass with the correct rendering.
   - **Computed fill (N2).** Set `fill="none"` on the lock and Still to test diamond. Check all four marks, with the ring also open and the disc filled. Plant a filled lock and a filled diamond separately, then an unfilled disc and a filled ring, one change at a time.
   - **Words (N3, OI-532).** In “gives every evidence status a word and a shape”, keep the shape checks and compare the `.mark-word` text for each status with the catalogue word for `drawer.status.${status}` in English and Arabic. Include `WithheldMark` with `chip.refused` in both languages. Remove one rendered word span once and require failure at the word comparison.
   - **Wall (N5).** At every DES-142 room scale, check each glyph's computed box and stroke width in presenter mode against 40 px and 3 px. Plant the ordinary box and the ordinary stroke separately. If a scale multiplies the stroke, use a separate wall stroke and prove the same values at every scale.

8. **Carbon.** Carbon is not adopted. Its filled paths lack the adjustable stroke, and its 24-unit glyphs omit all three required drawings (L-6356 item 2 and L-6372).

## The two questions and their answers

Both recommendations are the design input's (section 5). **Both answers are A** (2026-12-23, L-7262 item 1).

**Q1. Which disposition should be recorded for the Carbon assumption?**

- A — Select the project’s three-path outline set after review (recommended).
- B — Hold vendoring and request a separately documented external outline candidate meeting the same DES-45 requirements.

L-6356 item 2 also named a third route, keeping Carbon and amending DES-45's grid and stroke wording, which the design input was instructed not to propose (L-6362 item 3, N6).

**Q2 (only if Q1 is answered A). Which lock drawing should accompany the withholding sentence?**

- A — Keep the existing shackle and body geometry with the fill removed (recommended).
- B — Redraw the lock within the same set with a rounded body and a single shared top edge.

Both keep the same word, role, sizes and strokes.

## Consequences

The change that accepts this record amends all four passages in the header. DES-45 names the project set, the assumptions list drops the Carbon entry, the Sources table credits the project and its root licence in place of Carbon, and OI-89 recommends local delivery with the source and licence record in place of a package pin.

S3-T09 box 6 (decision 0064 item 42) stays open until the reviewed delivery change lands with its tests. The OI-43 font work and aligned figures in tables remain separate obligations of that box. S3-T09 stays off the release chain (L-7043 item 3 and L-7075 item 3).

## Sources

- L-7262 items 1 to 3, 2026-12-23: the answers, the delegation they rest on and the order of the delivery.
- The project, author of the pause, play and lock paths (L-7076 item 4). At the head cited above, `web/src/app/TopBar.tsx` and `web/src/facts/ProvenanceMark.tsx` hold the paths identified in item 2. The root `LICENSE` states the terms.
- At the same head, `web/package.json` and `web/src` for the Carbon check, `web/src/controls/AreaOutline.tsx` and `web/src/controls/ContextRing.tsx` for overlays and the sample, `web/src/controls/DrawTools.tsx` for the tool buttons, and `web/src/styles/answer.css` and `web/src/styles/tokens.css` for fills and ordinary sizes.
- `web/src/i18n/en.json` and `web/src/i18n/ar.json`, motion, withholding and evidence-status entries. `web/tests/component/chain.test.tsx`, “gives every evidence status a word and a shape”.
- `docs/11_DESIGN_DIRECTION.md`, DES-01, DES-45, DES-46, DES-69, DES-142, DES-143, DES-144, DES-173, the assumptions list and Sources. `docs/10_FRONTEND.md`, Icons asset row. `AGENTS.md`, rule 46.
- `docs/decisions/0042-the-front-end-foundation.md` item 8 and `docs/decisions/0064-the-narrowing-rows-decided.md` item 42. `TASKS.md`, S3-T09. `OPEN_ITEMS.md`, OI-43 and OI-89.
- S3L1-T09DES.b1c, `IN/design/T09DES-RETURN.md` sections 1 to 5 and `IN/design/ALERT.md` point (a). S3L2-T09DESRD.rvD4, `IN/read/T09DESRD-rvD4-verdict.md`, the site comparison and comments N1 to N7.
- L-6356 item 2 and L-6372, `IN/design/carbon-facts.md` and the corrected count in `IN/design/carbon-recount.out`. L-6362 item 3 sets the design scope. L-6368 item 3(a) records the test gap. L-7043 item 3 and L-7075 item 3 give the release scope. L-7076 items 1, 2 and 4 reserve this record, leave the choices open and establish the source chain.
