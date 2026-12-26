# Decision 0265: What the release of the new design may carry

| | |
|---|---|
| Status | Proposed, 2026-12-26. It takes effect with the word of lead 1 and of the advisor, after an independent read by another maker. It ticks no box and approves neither the gate nor a release |
| Date | 2026-12-26 |
| Owner | Lead 1, who is accountable for every point |
| Scope | The first live release whose page is the new design (S3-T35, S3-T38, S3-T39), its retries on the same commit included. A build that is stopped before it goes live uses nothing up |
| Amends | For that release only: the clause "the design audit has no Blocker or Major finding" of the slice S3 gate in [TASKS.md](../../TASKS.md) and [document 14](../14_IMPLEMENTATION_PLAN.md), DES-160 of [document 11](../11_DESIGN_DIRECTION.md), the design-audit clause of document 12 and REV-06 of document 15, each read with items 1 to 4; [decision 0216](0216-two-gate-clauses-the-next-public-release-cannot-show.md) item 3, third point, by item 9. **For this release and every later one of the new design:** the way back of [decision 0071](0071-after-go-live-operations-and-continuous-promotion.md) items 3 and 4 and of [decision 0228](0228-closing-the-guarded-forwarder-is-the-stop-of-decision-0205.md) item 3, by item 10 |
| Does not amend | Decisions [0229](0229-the-points-of-the-closing-design-audit-accepted-for-the-first-live-release.md) and [0246](0246-what-the-second-live-release-still-carries.md), the records of the two live releases before; any design rule, token or severity; any acceptance criterion of a task; the other clauses of the gate; any code, test or pin |
| Purpose | Say how the new page is audited, what its staged copy must show, what may stay open, and what stops it |
| Read first | Decision 0246; the slice S3 gate; document 11, DES-160 to DES-162 |

## Context

The page that visitors reach today is that of release `c38e622474ad`, built from commit `07f122a64808`. Decision 0246 item 7 says that nothing it accepts carries over to a later release. The new design replaces the opening, the layout, the answer page, the layer browser, the key, the card of a place and the way from a question to its answer. Most of the points that decision 0246 carries were found on parts of the page that no longer look the same. Whether a point is gone can only be seen on the new page.

The data of the new page come from tables that the live release holds already, with one difference: the published ranges of guide land prices are stored with both of their ends (decision 0239).

The five failures that stop a release are those of ruling L-7307 item 1: a broken page or layer; a wrong number or one without a source; a breach of privacy or security; a failing required test or hosted check; no proven way back.

## Decision

1. **Nothing is carried over.** No point of decision 0246 is accepted again by this record, and none is called repaired.
2. **The new page has its own audit.** Two readers of two makers, neither of them the maker that drew and built the page, read the whole page at its closing commit: one the way of each visitor, the figures and the sentences; one the presses, the states, the keyboard and the Arabic page. Together they are the design audit of this release.
3. **The staged copy is looked at once more, against table A.** The look uses pictures of the staged page of this release with its real data, in both languages, on a large window, a smaller one and a phone. The reader is of another maker than the builder of the page. Beside each point the reader writes *gone*, *met* or *still there*.
4. **What may stay open.** A Major of item 2 or 3, a point of table A that is *still there* included, stays open only when three things hold: it stands in the reader's own words in table B; lead 1 and the advisor both accept it by name before the signature, with its reason, place and owner; and it is none of the five failures. A Blocker is repaired first. An empty table B grants no acceptance. The signature needs both completed reads of item 2, an answer of the reader of item 3 for every point of table A, and the evidence and the severity counts of DES-161 and DES-162, which stay as they are written. A maker other than the builder audits each repair of a Blocker, and each repair of a Major that is not accepted, again before any work on a Minor, before the slice is merged and before the signature. Each Minor is recorded with an owner and a target slice.
5. **A part that comes later is no fault.** A screen whose figures are not joined yet says in both languages what it will show and leads to a question that has an answer today. It shows no example figure, no zero and no dead button. A screen that breaks this rule is a broken page.
6. **No slow layer and no slow press is accepted.** After each start of a copy that visitors are to reach, and before they reach it, each public layer is asked once and then once more, and the second answer begins in under 5 seconds, as decision 0246 item 5 asks. The same is done with a pressed place at three spots: in the town, on an empty plot and at sea. OI-541 stays open.
7. **S3-T10 box 4 stays open**, and so does every box of S3-T35, S3-T38 and S3-T39 that the evidence of this release does not meet as it is written.
8. **The next live release needs its own decision.** Nothing here carries over to it, table C included; item 10 alone stays in force.
9. **The sentence of the tower layer is one named deviation, for this release only.** Decision 0216 item 3 asks that the tower layer says that there is no data. On a window of at least 1440 by 900 the chooser of layers in the area view does not offer firms by tower while the release holds no rows for them. On a smaller window it does, and the page says "This map layer is unavailable." and "طبقة الخريطة هذه غير متاحة." It shows no figure, no zero and no point. Its row in table B alone does not lift decision 0216 item 3. This item lifts it for that one sentence, once a reader of another maker has approved this item and lead 1 and the advisor have accepted it by name, both before the signature. The gate table then says: **not met word for word, accepted by name for this release.** Without both, the message is repaired first, in both languages, and the page gets a new closing commit. The repair stays OI-547. No other layer and no other screen may rest on this item.
10. **The earlier page never comes back.** The first public service of the new design is the moment at which a visitor can first be given its page through the public address; the tool that moves the door writes it down before it moves.
   - **Until that moment** the present page keeps serving, and a step that fails leaves it in place.
   - **From that moment** the way back is, in this order: another running copy of the same release and the same commit; then the notice in the new design, which says in both languages that the map is being put right; then a repair. No tool, no saved command, no restart and no hand step may lead visitors to a release of the earlier design. When a later release of the new design is public, the release of the new design before it may serve as its way back.
   - **Before that moment** a second copy of the same release and commit runs and answers on its own, the notice answers, and lead 1 has tried on spare ports that the door goes from the first copy to the second and from there to the notice. This is the proven way back of ruling L-7307 item 1 (e).
   - `./eii up` with `rollback` in the live home can still name the release before. After that moment nobody gives this command while it names a release of the earlier design. The code does not refuse it yet; the refusal is a task of its own.
   - What is kept of the earlier releases stays as decision 0071 asks until the new page serves from its permanent home. What is taken away afterwards follows a list that is read by another maker and approved by the owner; data, databases, checks on numbers, sources and privacy, records and the history of the code stay.

### Table A: the points of the page before, to be looked at on the new one

The findings are those of decision 0246, by ID; the labels are summaries. The third column is a place to look, not a finding.

| Point | What was seen | Where to look on the new page |
|---|---|---|
| A4 | Two layers without entries do not say so on the map | Map layers: company points and firms by tower, on a small window |
| A5 | The credit of the active layer is not always in sight | Each layer on a large window; the night lights and the credited heights |
| A6, A7 | The planned rail is not called planned before its evidence is opened; key, count and caveat of the announced projects stand behind the evidence | The key of both layers, and their answers |
| A8, A12 | Dense points run together at a far zoom; the square of the chosen point hides a small area | Listed places over the capital; a small drawn area |
| A9, A10, A11, A13, A14, A19 | Tablets and phones: a note over the controls, a small free map, a cut button, a key without a sign that it goes on, Close out of view | A phone and a tablet in Arabic: opening, drawing, an answer, a long list of sources |
| A15, A17, A18 | The guided story scrolls its step away; an empty population card gives no reason; a long list of monthly sources stands first | The guided story on a phone, with a place that has no census figure and one that has night lights |
| A16 | The Arabic button that starts a search says that one is running | Both search fields, before and while they search |
| A20 | The wall layout is not proved | No wall showing is claimed |
| A27 | The note on heights lies over part of the open evidence | A drawn area with heights and an open source |
| A28 | The neutral districts of sales and permits have no key on a small window | Both layers on a small window |
| A29 | On an Arabic phone the loading sentence is out of view | A layer chosen on a phone, while it loads |
| A60, A61 | Entries of one name cannot be told apart; a second credit narrows the search field | For A60 the rules of decision 0262 on kind, locality and publisher, entries that still look the same included. For A61 the width of the search field, a long English text in it, and an Arabic credit beside a second one |

The Minor points A21 to A23, A30, A32 to A34, A36 and A37 are recorded, as DES-160 asks, and stop nothing.

### Table B: what stays open by name

| Point | Reader and words | Why it is none of the five failures | Place and owner | Accepted by |
|---|---|---|---|---|
| The tower layer on a small window (OI-547) | The reader of this record: "The tower's empty response still fails the browser's shape check." The page then says that the layer is unavailable, where decision 0216 item 3 asks that it says that there is no data | It shows no figure, no zero and no point | The first page change after this release; lead 1; the deviation from decision 0216 item 3 needs item 9 as well | Not yet accepted |

### Table C: what the staged copy must show, and what stands beside the release

| Item | What holds for this release |
|---|---|
| Names lead to their places | "The Pearl" and "اللؤلؤة" lead to the island; "Msheireb", "Musheireb" and "مشيرب" to the reviewed place; "Lusail" to its district. Each of the twelve showcase places gives an area at the place that its name says. A name that leads elsewhere is a wrong place, one of the five failures |
| Each question that opens an answer | All of them, in both languages, on the staged copy with real data: for every answer its evidence and a way on, and for each figure its unit, its period and its source. An answer that leads to a place or to the planned rail may hold no figure |
| Prices of land | The price per square metre and, beside it, the price as published with its unit. A published range is shown with both of its ends, the lower one first, each in its unit and, where it applies, converted, and never as one price or a middle. A press names no single price for a use that is published as a range, and keeps each valid single price of the newest year for the other uses in that district. A district without a single price for the chosen use is told apart from the cheapest class |
| Shares of hotel rooms in use above one hundred | Shown as published. The figure is not cut, and the page does not explain it. The bar beside it is looked at apart, because its scale ends at one hundred |
| A pressed place | It says what is held there and what is not; the wording for permitted use says that it is no permit; no name of a person appears. A press on the sea or outside the country gives a sentence and no figure |
| The new words | Every text that is new or changed since `07f122a64808`, in both languages, each Arabic one with the recorded independent review that decision 0140 asks for, before the release. Only a later reading by a person may still be to come; the list of those texts goes to the owner with the release |
| A page that stays open while the server changes to this release (rulings L-7299 item 2 and L-7315 item 3) | The page that is open at that moment is the live page of today, which does not notice an update of the data. **To be accepted by name, for this switch only, are these temporary interruptions of an old page and nothing else:** (1) **a new search for a place by name answers that nothing was found,** because the new answer says two things more about each entry and the old page takes only the shape that it knows; places that the page knows by itself, and the search for an address, still answer; (2) the layer of land prices is refused with "This layer is not shown"; (3) the first heights that an old page asks for after the switch are refused, with or without credits, so an area raises no buildings; heights that it had read before stay; (4) a new answer with night lights can stop the page when it still holds a layer of the old release, and in the other order the old answer is withdrawn; (5) a drawing submitted before the switch is refused, also when the month of the permits is changed for it; one submitted after the switch is taken. A layer of another release clears the earlier chosen area under decision 0224 item 3, and that is no interruption; a layer of the same release keeps it. **A sixth case needs a word of its own.** An old page can still list, from a search before the switch, the third entry for The Pearl, `lm-ae52-1acf-811e-f311`, and the third Arabic entry for مشيرب, `lm-8ca0-c7ea-cb8a-759e`. Pressing one of them and then a size gives an area at the publisher's point, away from the place that the name says. That is the same answer as before the switch, because `tools/make_area.py` is the same in both commits; but it is a wrong place, and decision 0246 excepted the two entries for release `c38e622474ad` only. For the pages that are open at this switch the exception holds again only by the word of the observer with the advisor concurring, on the authority that decision 0246 records. The word was given on 2026-12-26, by the observer with the advisor concurring, on the conditions that stand here: for pages that are open at this switch, until one new loading, and for these two entries only. A condition that fails takes it back, and without it this release is not switched on. The trial must show the same point for each entry before and after the switch, and after one new loading a search that offers the reviewed place and neither of the two. After the switch both searches are made again on the public page, in English and in Arabic: each reviewed place is reached, and neither old entry is offered. **The browser trial of 25 December is repeated on this release before the signature,** in English and in Arabic: in the old page before it is loaded again, after one new loading, and in a page opened anew. It holds the six cases, both orders in which an answer and a layer can arrive, heights read before the switch, a drawing submitted after it and the area that a new layer takes away. It records each figure that is shown against its answer and the release of that answer; for heights, the identity in their manifest. **The switch stops** at any other broken action or unusable page; at a misleading value, place, unit or source; at a figure without its source; at figures of two releases on one screen; at a page that is not whole after one new loading; and at any fault in a page opened anew. All five failures of ruling L-7307 item 1 stay stops; the sixth case, once it has its word, is the only exception. The new page offers a new loading when it notices answers of two releases |
| OI-568 and OI-569 | The wrong row of Lusail is in the data and reaches no visitor (decision 0248). The staged page shows whether buildings with a height from the second source are drawn; none is drawn without its complete credit |
| OI-538, OI-539; the relative busyness of named venues | Decisions 0216 and 0183 item 5 still hold. The tower layer on a small window: item 9 and table B |
| OI-05, the name | "Qatar Atlas" and "أطلس قطر" are working labels (DES-47). They confer no approval for a public identity |
| A stored start page | The start page of the new release asks browsers to look for the present page before they show a stored one. The earlier page went out without this, so a browser that has stored it may show it for a while after the switch, until it is loaded again; that cannot be changed from the server any more and is told to the owner |
| The way back | Until the first public service: the present page stays as it is, and is checked to answer before the switch. From then on: item 10, with both copies and the notice checked by name, release and commit |

## Alternatives

- **Carry the list of decision 0246 once more.** Rejected: it describes a page that is no longer served, and an acceptance without a look would hide a point that survived.
- **Let the server answer an older page in the older shape.** Possible for the search by name. Rejected for this switch: it changes the closing commit for the few pages that are open at that moment, and one new loading repairs them. The new page has the notice for the switch after this one.
- **Keep the earlier page as the way back.** That is what decision 0071 asks. Rejected for the new design by the owner's order of 26 December 2026: two equal copies and a notice take its place.
- **Wait until every later part has its figures.** Rejected: a part that says plainly what is still to come is none of the five failures.

## Change triggers and rollback

A point of table B that turns out to be one of the five failures leaves the table at once and stops the release. To roll back, revert this record with its line in the index; the clause on the design audit then applies as written. Item 10 follows an order of the owner and is taken back only by another one.

## Sources

- Decisions 0071, 0140, 0183, 0216, 0224, 0228, 0229, 0239, 0246, 0248, 0256, 0259, 0261 and 0262; rulings L-7299, L-7307 and L-7315.
- The difference between `07f122a64808` and the closing commit in `web/src` and `product/src`: `readCandidate` in `web/src/api/areas.ts` and the answer of `/api/tools/resolve`; the reader of the land-price layer; the credits of the heights; the figures of the night lights; the drawings held in memory.
