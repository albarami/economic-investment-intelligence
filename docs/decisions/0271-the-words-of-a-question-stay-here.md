# Decision 0271: The words of a question stay here, and only closed keys go to the model

| | |
|---|---|
| Status | Proposed, 2026-12-27. It takes effect when it merges after an independent read by a maker other than its writer. It claims no code, test, measurement or passed check |
| Date | 2026-12-27, with items 7 to 11 added on the same day |
| Owner | Lead 1 |
| Decided by | Items 1 to 4: the advisor, 2026-12-27, after the first read of the look before sending found eight forms of an address that passed it. The measure and the condition at the end of item 5: lead 1. Items 7 to 11: the advisor, applied by lead 1. Whether the loss that item 5 names is accepted is the owner's to decide |
| Amends | [Decision 0263](0263-the-map-reads-any-question.md) item 2 (what the model gets), item 5 (what leaves the machine, and the notice) and item 15 (a place in the visitor's own words). [TASKS.md](../../TASKS.md): one amendment line in S3-T41 and one in S3-T42, in place of the parts of their boxes that name the typed text in a request, the piece of the text in an answer and the words of the notice. The [decision index](../README.md) by one entry |
| Does not amend | Every other item of decision 0263, the look of item 5, the scan of item 17, the limits and records of items 5 and 6, the test of item 8, the owner's setting of [decision 0041](0041-remote-mode-through-the-owners-own-host.md) item 3; [decision 0266](0266-nineteen-requirements-on-any-question.md); rules 16 to 32 of `AGENTS.md` and `CLAUDE.md`; any privacy, source or release rule |
| Purpose | No form of an address, a name or a private detail can leave in a question, because no word of the question leaves |
| Read first | Decision 0263, items 2, 5, 8, 15 and 17; TASKS.md, S3-T41 and S3-T42 |

## Context

Decision 0263 item 5 lets the typed text go to the provider when a look at it finds nothing private. The look works from lists of words and forms. The first build of its address rules passed its own tests, and an independent reader then found eight further ways to write an address that went through. A longer list would be true until the next way. No sender exists, so nothing has left.

## Decision

1. **No word of the question leaves.** Neither the typed text nor a piece of it, a number in it, or a name that no closed list holds is part of a request. This holds for both looks of the model and for every follow-up.
2. **What goes instead.** Our own code reads the text on our server and builds one small object from keys that stand in a closed file or in the lists of the release: the subjects, the trade and the kind of question that it found; the published municipalities and districts whose whole name stands in the text; the closed choices that a read or a move accepts and that stand for no amount; and, when the text names a place that no list holds, only the word that a place was named. With the object go the language, the fixed files, the keys of the reading before and those of what the map shows, as item 5 of decision 0263 has them, and nothing else.
   - **A key is selected only for an unambiguous match in its declared role.** No part of an unlisted place name selects another key. All unlisted names together contribute one fixed flag. Each selected key occurs once for each field, in the order of its file and not in the order of the text. An uncertain boundary keeps the question here.
   - **An amount stays here.** Our server binds the numbers of a question locally, whether they are written in digits or in words, even when they equal a closed value. Neither the choice, the repetition, the order nor the number of the keys may encode them. A distance, a walking or driving time, a year, a month, an hour, a price and a count go in no request, wherever they came from: not from the text, not from the reading before and not from what the map shows. The released figures of item 17 of decision 0263, with their own periods, are no such amounts. When the model chooses a read or a move that needs one, the amount that our server bound wins over any that the model gives; when the question names none, a closed value that the model chose stands, subject to the closed arguments and moves of items 2 and 13 of decision 0263. When an amount of the text has changed what the reads returned, no second request is made and the page arranges the answer by itself. Where that cannot be ensured, the question stays here.
3. **A place that no list holds.** The piece of the text that names it stays on our server. When the model chooses the move to a named place, our server gives that piece to the page that sent it. It stands in the question letter for letter, serves the page's own search on our server and nothing else, and is never shown. The rest of item 15 stays: one exact published name moves the map, several stand as a choice, none is said plainly, and the map never goes to a guess. The model returns no piece of a text.
4. **The look stays in front.** A question that it keeps stays here wholly, as item 5 of decision 0263 says, a typed address that it knows included. A question in which our code finds no subject is not sent: the matcher reads it.
5. **What this costs, and how it is judged.** The model no longer sees a wording that our lists do not know, and it cannot repair a spelling. So it can choose better among what was found, plan the steps and arrange the answer, and it cannot find a subject that our code missed. The test of item 8 of decision 0263 is made with this object, with the same bar: when the reader is not better than the matcher by itself, it stays off. The share of ordinary questions in which our code misses the right subject is counted for each language on questions that its builder has not seen, and reported beside the result. So is the share of questions that lose their answer against the open form of decision 0263. For each language the questions, their number and the meaning of a lost answer are fixed before the measure, and both forms are held against the same unseen invented questions; no text of a visitor is used or sent. Without that evidence the sender stays off. **Both numbers go to the owner before a sender is switched on, and until the owner has decided it stays off.** A later way to send more needs a record of its own.
6. **The notice says what is true now.** It replaces the notice of item 5: "To answer a question in your own words, this page can ask an outside AI model for help. Our server reads the words you type. They are not sent to the outside model. We send fixed instructions and lists, the language, and codes for the subjects, trade, kind of question, published places and choices we found. For a place outside our lists, we say only that a place was named. For a follow-up we also send codes for our previous reading and what the map shows. For a spot that you pressed we add only that a spot is chosen, with its district and municipality when both are clear. For an address that you picked we add only that a spot is chosen. A second request may include released figures and comparisons, their places, periods and sources, and reasons why information is unavailable. The provider keeps this for thirty days." Two buttons of equal weight stand there, as before: the first asks the model for help, the second lets this page answer by itself, and then nothing goes to the model. The choice for the visit stays as it is.

### Added after the first read, 2026-12-27: a second shape is measured beside the first

Items 1 to 6 stay the rule for every request until a further record says otherwise.

7. **Two shapes are measured, and one of them may be sent.** The object of item 2 stays the shape of a request, and it is also what our own server works with when nothing is sent. Beside it a second shape is built and joined to nothing: an ordered row of common words from a closed list in both languages, keys of published places, and one neutral mark for everything else. An unknown word, a name, every number and everything around an address become the mark.
8. **The list of common words is reviewed word by word** by a maker other than its writer. No word stands in it that is also a common name of a person, a title or a usual part of a firm's name.
9. **What is measured.** Both shapes run on the same questions: the ordinary ones that stand in the tests, new ones that were written before either shape ran, and new ones with a condition, a comparison, a reason or a follow-up, in both languages. For each shape the return counts the parts of the meaning that are kept, the quality of the answer that our own server gives, the questions that lose their answer, and the private pieces that get through. Streets that are called by ordinary words, and several ordinary words that together point to one person, household or firm, are part of the measure. Before either shape runs, the lists of both languages are sealed, with the harder questions, the expected meanings and the counting rules of all four measures. The output of each shape and the independent judgement of each question are kept, every count is worked out again from them, and every count that is not nought is reported with its questions. Every input is invented, and nothing is sent.
10. **Who judges and who decides.** A maker other than the builder judges what a row still says about a person, a firm or an address. The second shape is taken up only when no such piece gets through, by a record of its own. The owner decides with these counts whether a sender is switched on, and with which shape.

### Added after the second read, 2026-12-27: an amount leaves its kind and its place in the row

11. **In the second shape a clearly understood amount becomes a mark of its kind and its order,** such as the first walking time or the second budget. This widens the words "every number" of item 7 for the second shape only; item 2 stays as it is.
    - The kinds are a closed list: a walking time, a budget, an area, a year and a count. The order counts the amounts of one kind from the left.
    - The mark takes the place of the whole phrase, the word of the unit included. The form of a unit can tell the size: the Arabic word for minutes changes with the number, its dual means two, and "thousand", "million" or a smaller unit name a class of size. No value, no class of size and no form of a unit stands in the row.
    - The kind comes from the words beside the number and never from the number itself. A number that only looks like a year, one whose kind is unclear and every number in or beside an address or an unknown name become the general mark, or the question stays here.
    - Changing only the amount, in digits or in words, gives the same bytes.

| Item | Test |
|---|---|
| 7 | No module of the package imports the second shape; every sign of a row is a word of the list, a key of a place or the mark |
| 8 | The review of the list names the full commit and its reader's maker |
| 9 | The sums of the lists, meanings and counting rules are older than the first run; the counts are worked out again from the kept outputs and judgements and equal the table |
| 10 | The record that takes up a shape names the count of private pieces, and it is nought |
| 11 | In both languages one, two, five, ten, eleven and a million of each kind but the year, in digits and in words, give the same bytes, and so do five different years; a planted unit, value or class of size in a row fails |

## Consequences

- No box is ticked by this record, and nothing is sent by it. The sender stays off until this record is merged and the conditions of decision 0263 item 4 are met.
- The Arabic text of the notice needs a new signature.
- The passages of documents 08 and 09 that name the text in a request, or a piece of it in an answer, are written in the pull request of S3-T41, beside the code.
- Words inside a question that try to give the model orders no longer reach it.

## Sources

- The first read of the address rules, 26 December 2026, held by the lead: eight findings on commit 22190ce1f0e3.
- The first read of this record, 27 December 2026, held by the lead: three findings on commit 267daedfb4e6, on typed amounts, on published names inside unlisted ones and on the completeness of the notice.
- The second read of this record, 27 December 2026, held by the lead: approved on commit 99a07f5cd138, with three comments.
- Decisions 0263 and 0266 at the commit under this record.
