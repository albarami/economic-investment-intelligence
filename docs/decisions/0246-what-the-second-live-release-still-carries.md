# Decision 0246: What the second live release still carries

| | |
|---|---|
| Status | Proposed, 2026-12-25. It takes effect when lead 1 and the advisor have each given their word and it merges after an independent read by a maker other than its writer. It ticks no box and approves neither the gate nor a release |
| Date | 2026-12-25 |
| Owner | Lead 1, who is accountable for every point |
| Scope | The second live release only, whichever build becomes it, its retries included. A build that is stopped before it goes live is not a live release and uses nothing up |
| Amends | For that release only: the clause "the design audit has no Blocker or Major finding" of the slice S3 gate in [TASKS.md](../../TASKS.md) and [document 14](../14_IMPLEMENTATION_PLAN.md), and DES-160 of [document 11](../11_DESIGN_DIRECTION.md), each read with items 1 to 3; [decision 0216](0216-two-gate-clauses-the-next-public-release-cannot-show.md) item 3, third point, by item 4. For the second live release only, items 1 to 3 also qualify the design-audit clause of document 12, the sentence on open findings under **In brief** in document 11 and REV-06 of document 15 for Table A Majors; item 6 places S3-T10 box 4 in decision 0217 table D. Items 1, 2, 4 and 5 and tables A and B update the timing of OI-541, OI-545, OI-547 and OI-548 under [decision 0231](0231-the-rows-that-decision-0217-did-not-name-and-two-carries-of-slice-s2.md) item 2, and of OI-554 under its own entry |
| Does not amend | [Decision 0229](0229-the-points-of-the-closing-design-audit-accepted-for-the-first-live-release.md), which stays the record of the first live release; any design rule, token or severity; any acceptance criterion of a task; the other points of decision 0216; the other clauses of the gate; any code, test or pin |
| Purpose | Name what this release still carries, what it must show repaired, and what stops it |
| Read first | Decision 0229; the slice S3 gate; document 11 DES-160 to DES-162 |

## Context

Decision 0229 item 6 says that the second live release needs its own decision and that nothing carries over to it. The first live release, `2170c281a517`, was built from commit `7482ea4e537c`. Pull request 506 (commit `73ba796e6297`) changed the page after it: a name and a key for each drawn layer on a large window (decision 0234), marks above the roofs, the twelve showcase places, and kept answers of the server (decisions 0226, 0227 and 0230). A first build of that page was stopped on 25 December before it went live: the name Lusail led to a point far from the city. Pull request 512 (commit `07f122a64808`) repairs it, and this release is built from that commit. The merges between the two bring records and code of slice S4 that this release neither serves nor uses.

The five failures that stop a release are those of ruling L-7307 item 1: a broken page or layer; a wrong number or one without a source; a breach of privacy or security; a failing required test or hosted check; no proven way back.

## Decision

1. **The points of table A are carried as unmet, for this release only.** The risk is accepted. No point is called wrong, repaired or met by this record. The clause on the design audit is satisfied when no Blocker is open and no Major is open outside table A, as item 3 extends it.
2. **The points of table B are not carried.** Each was accepted for the first live release only, and its repair is in the code. The staged page of this release must show each of them repaired, in both languages. A point that is not repaired there stops the release until it is, or until a new decision names it.
3. **Another maker looks at the changed page.** The look covers every difference of the page since `7482ea4e537c`, on pictures of the staged page of this release, in both languages, on a large window, a smaller one and a phone.
   - A point of table A leaves the table when that reader calls it met. No other statement does that, this record included.
   - A new Blocker is repaired first.
   - A new Major joins table A only on the three conditions of decision 0229 item 3: it stands in the reader's own words; lead 1 and the advisor both accept it by name before the signature, with its reason, place and owner; and it is none of the five failures.
4. **The sentence of the tower layer stays a named deviation.** On a window of at least 1440 by 900 the list no longer offers company points and firms by tower while the release holds no rows for them (decision 0234 item 5). On a smaller window it does. There, firms by tower still says "This map layer is unavailable." and "طبقة الخريطة هذه غير متاحة.", where decision 0216 item 3 asks for "no data". It shows no figure, no zero and no point. The gate table says: **not met word for word, accepted by the signer for this release.** The repair is OI-547.
5. **No slow layer is accepted.** The limits of ruling L-7301 were for the first live release and end with it. The first successful unfiltered making is kept for the process; concurrent requests can wait for it and refusals are not kept (decision 0226). The entry allows 120 seconds per wait for bytes. For OI-541's five layers the first byte of the second answer on staging must arrive in under five seconds; the recorded cause and the scripted comparison of features, facts and sources are still required by that item, which stays open.
   - After each start of a copy that visitors are to reach, and before they reach it, the operator's side asks each of the sixteen public layers once, one after the other. Verify the expected release ID at `/api/release` on the same running copy before and after the serial sweep of `PUBLIC_LAYER_KEYS`; require HTTP 200 within a separate 120-second operator limit per layer, the expected release ID on every returned fact, features where the release holds rows and the expected `NO_DATA` response otherwise.
   - Then each is asked once more. That answer begins in under 5 seconds, for every layer. If an answer takes 5 seconds or longer to begin, ask that layer again alone. If it again takes 5 seconds or longer, visitors are not sent to that copy and the figures go to lead 1.
   - After a restart nobody planned, a visitor can meet the long wait until this has been done again. That is accepted, and the report of the release says so.
   - An answer for a chosen month or area is not kept. It is asked once for each layer that has one, and the same 5 seconds hold.
6. **S3-T10 box 4 stays open.** It is ticked when the points of table A are repaired and audited again (OI-548).
7. **The third live release needs its own decision.** Nothing here carries over to it.

### Table A: the points that are carried

The findings of A4 to A20 in decision 0229 table A and A27 to A29 in OI-554 are incorporated unchanged by ID; the labels below are summaries. Every point is a Major in its reader's words, and that reader named none of the five failures for it. The owner of every row is lead 1.

Decision 0229 placed A4 to A7 in the first page change after the first live release, and rulings L-7303 and OI-554 placed A27 to A29 there. That change came and did not finish them. Their place is now one piece of its own, **the active layer on the map**, and it is the next page piece that is prepared after this record.

| Point | What this release's code changes | Why it can still be carried | Place |
|---|---|---|---|
| A4, two layers do not say on the map that they are empty | Not offered on a large window; as before on a smaller one | No figure and no zero is shown; a sentence stands below the chooser | The active layer on the map (OI-547, OI-548) |
| A5, the credit of the active layer is not always in sight on a large window | On a large window only the announced-projects key offers a closed Credits disclosure; smaller windows are unchanged. | The open evidence names publisher, dataset and date | The active layer on the map (OI-545) |
| A6, the area view does not call the rail planned until its evidence is opened | On a large window the key says "Rail plans" beside a sample of the line | The opening and the evidence say it | The active layer on the map (OI-548) |
| A7, key, count and caveat of the announced projects stand behind the evidence | On a large window the new key offers the credits and both caveats through that disclosure; the count stays in the evidence. Smaller windows are unchanged. | They are on the page, behind one or two actions | The active layer on the map (OI-548) |
| A27, the note on heights lies over part of the open evidence | Nothing | The panel scrolls, and every choice can be brought out from under the note. On a large window the last credit of the night lights, that of the month in view, stays partly under it at the end of the scroll; the same source can be read as the 2025-12 line of "More source lines" | The active layer on the map (OI-554) |
| A28, the neutral districts of sales and permits have no key | On a large window a name and a sample, so DES-68 as amended is met there; no period and no use. On a smaller window nothing, and the point is carried | The fill claims no rank and no value; use, period and source stand in the evidence | The active layer on the map (OI-554) |
| A29, on an Arabic phone the loading sentence is out of view | A loading line on large windows only, stationary under paused or reduced motion. | The layer and its key come, and kept layers shorten the wait (item 5) | The active layer on the map (OI-554) |
| A8, dense points run together over Doha at a far zoom | On large windows below zoom 13, address points, parcels, zoning and listed places ask the visitor to come closer; smaller windows are unchanged. | No point is wrong or missing | Marks on the map (OI-548) |
| A12, the square of the chosen point hides a small area | Nothing | The area is named beside the map | Marks on the map (OI-548) |
| A9, A10, A11, A13, A14, A19, on tablets and phones | Nothing | As in decision 0229: each control can be reached | Phone and tablet, A13 first (OI-548) |
| A15, A17, A18, in the guided story and its cards | Nothing | As in decision 0229: no figure is wrong, and every source is there. The early reader counted 22 monthly sources; the first live release listed 24. | The story card, with S3-T32 (OI-548) |
| A16, the Arabic button that starts a search says that one is running | Nothing | The word on the button is wrong; no figure is | With the Arabic captions and their signer (OI-548) |
| A20, the wall layout is not proved | Nothing | No wall showing is claimed | A piece of its own (OI-548) |
| A60, repeated names in the list of the opening cannot be told apart | New in this release: the opening offers every listed entry of a name. The side panel of the first live release already offers the same three entries for The Pearl | Every offered entry recorded for the eleven showcase names in the supplied comparison returned an area, which the map draws with its ring. The separate bilingual Lusail check remains required by table B. Only repeated names whose choices lead to the named place may be carried here, with two exceptions by name, for this release only: the third entry for The Pearl and the third Arabic entry for مشيرب. Where each doubtful choice leads, and who excepted the two, stand below the table | A small release right after the switch offers such a name once; the rest in the next page update, line L7 (OI-548) |
| A61, the second credit narrows the search field of the opening | New in this release | No text is lost, and the buttons show the whole name | The next page update, line L8 (OI-548) |

A60 and A61 are the two new Majors of the look of item 3 (S3L2-CLOSEAUDRD4.rv1, 2026-12-25), in that reader's words:

- **A60.** "Three buttons repeat the same place name. Two publisher disclosures follow the set without identifying which button belongs to which source. A first-time visitor cannot distinguish the choices by sight or their button names." The reader found none of the five failures on the choices examined and wrote that "the unpressed alternatives are not evidence of a wrong location". Lead 1 pressed those alternatives afterwards; the list below says where they lead.
- **A61.** "The second credit occupies the search form's automatic button column. Find expands, the field contracts, the Arabic HDX publisher takes four lines instead of the DES-35 maximum of three, and the English field conceals the end of Doha Festival City." The reader found none of the five failures because "the publisher remains readable and the complete result names remain selectable".
- **Acceptance by name, for release `c38e622474ad` only.** A60 and A61 are accepted by lead 1 and by the owner: A61 on 2026-12-25 at 20:54, A60 at 20:59, after the owner had been told where the third entry for The Pearl leads. A first yes to A60 at 20:54 does not count, because it was given without that fact.
- **The third entry for The Pearl, overruled by the owner.** The second read of this record (S3L2-DECSECONDFIX.rv1, 2026-12-25) returned REJECTED: its finding B1 says that this entry, `lm-ae52-1acf-811e-f311`, leads to a wrong place under the third row of table B. By that rule the finding was right, and neither lead 1 nor the advisor could lift it. The owner, told where the entry leads and that only the owner could lift the finding, overruled it on 2026-12-25 at 21:03. That lifts this one finding, for this entry and this release only. It lifts no other finding, no other entry, no check and no read. The entry is repaired in a small release right after the switch.
- **The third Arabic entry for مشيرب, accepted by the observer, with the advisor concurring.** This entry, `lm-8ca0-c7ea-cb8a-759e`, leads outside the area of its name, so it falls under the same row of table B. On 2026-12-25 at 21:07 the owner gave the advisor and the observer the authority for release decisions of this kind. That authority does not reach privacy, security, a required test or a hosted check. On it the observer accepted the entry at 21:07, and the advisor concurred at 21:08, for this entry and this release only. It is repaired in the same small release.
- **These two entries are the only exceptions to the third row of table B.** The row keeps its words, and no third entry is excepted. Both repairs are checked in English and in Arabic on the staged copy before that small release, and again on the public page after it.

**Where the doubtful entries of A60 lead.** Read on 2026-12-25 from every source of the release that can place a point. An earlier form of this record said that the third entry for The Pearl lies on the approach and not on the island. That rested on the distance to the middle of the island alone; nobody had asked in which district the point lies.

- **The Pearl / اللؤلؤة, third entry, `lm-ae52-1acf-811e-f311`: lifted by the owner, as above.** The point lies inside the published district named The Pearl, 87 metres from its border and 2.77 km west of the point that the first two entries give. The sources put it in that district or beside its parts, on the road at its western end, and not on the main island.
- **مشيرب, third entry in Arabic, `lm-8ca0-c7ea-cb8a-759e`, English name "Musheireb": it leads outside its area; accepted as above.** The reviewed area of that name is the districts Mushaireb 3, 4 and 13. The point lies outside it, 0.38 km from its nearest border, in the published district Fereej Abdel Aziz. The zone, the nearest address at 12 metres and the base map say the same. For it speaks that the publisher gives this point under this name, unchanged, and that one lodging 25 metres away carries "Musherib" in its name. The entry gives an area 0.74 km from the middle of the reviewed one. The first live release returns the same entry in its search. The acceptance changes no published figure.
- **مشيرب, second entry in Arabic, `lm-30bf-bfd0-0dc8-6b31`.** Inside the district Mushaireb 13, so inside the reviewed area.
- The second entries of Manarat Lusail, QiG Tower, Sendian Tower and Doha Festival City lie 20 to 40 metres from the building.

Every one of these points is the publisher's own, unchanged and with its source. No button tells the visitor which entry is which before it is pressed.

The Minor points A21 to A23 and A32 to A34 are recorded, as DES-160 asks, and stop nothing.

### Table B: what this release must show repaired

| Point | What the staged page must show | Row |
|---|---|---|
| A30, two words of the night lights without a space | The two words apart, in both languages, on a large window. On a smaller window they are as before: a Minor point, carried | OI-554 |
| A31, address marks hidden by roofs | The third, sixth and eighth address of the third look, each with a mark that can be told from the roof, in both languages; a press on it gives the same address as before | OI-548 |
| The twelve showcase places, found by name and then refused | Each of the twelve gives an area in both languages, and the area lies at the place that its name says. Lusail is found once, in both languages, and leads to its district; no mark of it stands at the old point. A name that leads to another place is a wrong place, one of the five failures, and nobody can accept it | OI-560 |

### Table C: what stands beside the release

| Item | What holds for this release |
|---|---|
| A page that stays open while the server changes to this release (ruling L-7299 item 2) | The page that is open at that moment is the page of the release before, so no repair in this release reaches it. Lead 1 tried it in a browser on 25 December, from the live release to the stopped build, with the opening and with an open answer, in both languages: no blank page; a new question, the layers and an area work; the old answer stays readable; loading again works. The trial is repeated on this release before the signature. When it ends the same, the condition of the ruling counts as met for this switch. When it does not, the switch waits |
| OI-561, an error without a message in some Arabic openings | OI-561 remains open with lead 1; the recorded light-theme openings at 1920 by 1080 showed no visible fault, and the plug-in repair and test remain due. |
| OI-562, the statistics script that the way to the public page adds | After the switch, list every request through the public address in both languages; if the statistics script remains, only the owner decides the provider setting. |
| OI-542, OI-544 and OI-546, two random failures of tests and the word "down" in the health answer | OI-542 and OI-544 remain open with lead 1 at the deadlines of decision 0231 item 2; the required tests must pass on the release commit and a green repeat closes neither. OI-546 remains open; the operator asks again before acting on "down". |
| OI-538 and OI-539, population by age and sex, and firms per tower | Decision 0216 still holds; only its sentence for the tower layer needs item 4 |
| The relative busyness of named venues | Decision 0183 item 5 still holds |

## Alternatives

- **Let decision 0229 stand for every later release.** Rejected: it says itself that it does not.
- **Repair all points first.** Rejected: none of them is one of the five failures, and this release brings the repairs of table B and the shorter waits to visitors.
- **Call the changed points of table A repaired.** Rejected: the code shows a change on large windows only, and no reader has seen it yet.
- **Keep the limits of up to 75 seconds.** Rejected: kept layers make them needless.

## Change triggers and rollback

A point of table A that turns out to be one of the five failures leaves the table at once and stops the release. To roll back, revert this record with its lines in TASKS.md, documents 11 and 14, the open items and the index; the clause on the design audit then applies as written.

## Sources

- Decisions 0216, 0226, 0229, 0231 and 0234; rulings L-7299, L-7301 to L-7305 and L-7307.
- The returns of S3L2-CLOSEAUDRD.rv2, S3L2-CLOSEAUDRD2.rv2 and S3L2-CLOSEAUDRD3.rv1.
- The difference between `7482ea4e537c` and `07f122a64808`: for the names and keys, thirteen files: `web/src/stage/layers/MarkLegend.tsx`, `SourceLines.tsx`, `PublicLayers.tsx`, `ClassLegend.tsx`, `large-map.ts`, `overlay.ts` and `ramp.ts`, `web/src/stage/Stage.tsx`, `web/src/app/MountedPublicShell.tsx`, `web/src/cards/PublicContextCard.tsx`, `web/src/i18n/en.json` and `ar.json`, and `web/src/styles/answer.css`; for Lusail `product/src/eii_product/tools/withdrawn_places.py`, `resolve.py`, `make_area.py` and `api/public_layers.py`.
