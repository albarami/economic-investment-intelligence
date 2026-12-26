# Decision 0261: A typed question decides what the map shows, in a first version without a model

| | |
|---|---|
| Status | Proposed, 2026-12-26. It takes effect when it merges after an independent read by a maker other than its writer. It claims no code, test or passed check |
| Date | 2026-12-26 |
| Owner | Lead 1 |
| Amends | For the Public opening only: document 10, FE-123, to the extent of item 3; [decision 0207](0207-the-lit-opening.md) item 2 and [decision 0218](0218-choose-a-place-and-read-its-evidence-beside-the-map.md) item 2, to the extent of item 8 and only when that part is built. Rule 44 of `AGENTS.md` and `CLAUDE.md`, by the second file of item 2, in the pull request of S3-T37. [TASKS.md](../../TASKS.md): the new tasks S3-T37 to S3-T39. [Document 14](../14_IMPLEMENTATION_PLAN.md) and the [decision index](../README.md) by one entry each |
| Does not amend | The four catalogue files of document 09 and their `catalogue_version`; the router, the playbooks, the brief and the speech route of slice S8; the three choices Place, Address and Activity; the clear opening of decision 0260; any privacy, source, screen or accounting rule; any released table |
| Purpose | A visitor types a question in English or Arabic, and the map and the answer show the subject of that question |
| Read first | Decisions 0207, 0218 and 0260; document 09, AI-02, AI-07 and AI-18; document 10, FE-123 |

## Context

The opening asks which decision the visitor is making. It offers six fixed questions and a field that finds names. A typed question finds nothing there today. The full route from a question to an answer is planned for slice S8 and depends on the playbooks of slice S7. The release already serves public evidence that answers a part of such questions, so a smaller step is possible earlier: a closed list of questions and a matcher made of tested code.

The research of November 2026 wrote 75 personas in 15 groups. Two turns of questions stand for each. They are invented examples, and how often a real visitor asks them is not known.

## Decision

1. **A closed list.** The questions that the page understands stand in one versioned file, `product/assistant/catalogue/map_questions.yaml`. A row holds a key, its text in English and in Arabic, its subject, the map view and the answer part that it opens, what it needs from the visitor (a place, a municipality, an activity or a period), its next keys, and its state: `served`, `not_yet` or `not_offered`. The loader refuses an unknown key, view, part, need or state, a subject that belongs to two keys, a missing language and a numeral in a text. A subject is one or more small sets of ideas, such as land and price; an idea is a closed list of plain words in both languages. A subject is named when every idea of one of its sets stands in the text, in any order and in any usual form of the word. No sentence of a test is a word of the list.
2. **Its own file.** The four catalogue files make up `catalogue_version`, which every brief stores. This version writes no brief, so its list does not change that version. The present export command, `scripts/export_web_catalogue.py`, writes it for the page into a second generated file, and its form with `--check` compares both. S8-T01 takes the list over and decides then whether it joins them.
3. **Matching happens in the page.** Tested code folds the text, finds the subject and the closed values in it and returns one key, up to three keys to choose from, or none, together with the closed values that it found. The typed text stays in the page: it enters no request, address, log or storage. This is the one place where a question does not pass through the pipeline of document 09, and it lasts until S8-T01 serves the opening. A text that the visitor hands to the search of places follows decision 0218 as before.
4. **No model and no guess about the visitor.** The matcher takes nothing from a persona, a profile or an earlier visit. A kind of business and a stage of its work (starting, growing, repairing or leaving) are closed values like a place or a period: they are taken only when the words name them, and a stage only when the words say it of the visitor's own business or plan, not of a sector, an area or other firms; they stand with the understanding of the question, the visitor corrects them there, and they are gone with the question. No trait of the visitor as a person is taken or asked. Words that leave two readings open lead to one short question or to both readings, never to a silent choice. Two visitors who type the same words from the same state see the same picture.
5. **Every key ends in one of three ways.** `served` opens its view and its figures. `not_yet` says in one reviewed sentence what is missing and offers one question that is served. `not_offered` says that the page gives no verdict and no guess, and offers the evidence that it holds. No state shows an invented value, an empty chart or a nought for a missing figure.
6. **Figures come from tested reads.** A key names a read function that the release has. The browser computes, ranks and rounds nothing. Each figure keeps its source chain. A subject with protected figures stays `not_yet` until a protected release serves it.
7. **What a next question keeps.** Place, period, activity and a chosen comparison stay when a next question is asked or the language changes. The subject stays when the text names no other one and holds nothing but closed values, words of continuing, words that ask about the answer itself (its order, a comparison, its weights, how sure it is, its method) and small connecting words, each from a closed list. It also stays when the words leave more than one reading open and the former subject is one of them. A text with another word that the list does not know ends in none: the page says that it did not understand, and does not answer the former question again. A layer that the new subject does not use leaves the map.
8. **The screen follows the design.** How the question, its understanding, the correction of it and the next questions look is decided by the design of S3-T35. The build starts beside the drawing, from the design paper and the pictures that exist, and takes each later picture in its next step. No picture is a condition of a start. The page changes for a visitor only with a merge that has its read, its tests and its checks.
9. **The test set.** The two turns of the 75 personas are test cases, each with its expected end: a key or one of the two sentences. A second set of wordings is written by a maker other than the matcher's builder and kept out of the builder's sight. The share that is understood is reported as counted, with every miss listed.
10. **Three tasks.** S3-T37 holds the list and the matcher, S3-T38 the reads behind the keys, S3-T39 the screen and the proof. All three are built beside the drawing. None holds the slice S3 gate.

## Consequences

- Until S3-T39 is built, a visitor sees no change.
- A question outside the list gets an honest end and not a near answer. The list grows by a reviewed change.
- The Arabic texts need the signature of a native reader before a visitor sees them.

## Sources

- Document 09, AI-02, AI-07, AI-18 and the paragraph on the shared catalogues; document 10, FE-123; decisions 0207, 0218 and 0260.
- `product/assistant/catalogue/questions.yaml` and `web/src/journeys/PublicOpening.tsx` at the head on which this record stands: three questions of one playbook, and six fixed questions with a search of names.
