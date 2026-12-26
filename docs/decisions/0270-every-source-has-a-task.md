# Decision 0270: Every source has a task and a first question

| | |
|---|---|
| Status | Proposed, 2026-12-27. It takes effect on merge after each piece has been read independently by a maker other than the author of that piece. It claims no code, test or passed check |
| Date | 2026-12-27 |
| Owner | Lead 1 |
| Amends | [TASKS.md](../../TASKS.md): source assignments in the named tasks, and one amendment of S3-T38 |
| Does not amend | Any source, privacy, licence, screen or accounting rule; any released table; the closed list of questions of [decision 0261](0261-a-typed-question-decides-what-the-map-shows.md); the content of any release; any box or gate that stands today |
| Purpose | No source of the project is left without a place in a slice, and the builders of the page and of the reads see what each source can tell, to whom, and what it cannot |
| Read first | [Decision 0261](0261-a-typed-question-decides-what-the-map-shows.md); [document 04](../04_PUBLIC_DATA_PACK.md) sections 2 and 12 |

## Context

The project registered many public sources, each for a reason. The list of 26 December holds 146 families of the registry and 17 further entries. The 41 placements below include assignments that decision 0254 made already. 50 of the entries are in the public release while no question leads to them; an entry that supports another needs no question of its own.

A designer then looked at the list of sources and wrote, for fifteen groups of visitors, when a figure helps, which question it answers and where it stops. These notes are proposals. They were made from the list and from no table.

## Decision

1. **Each source has its tasks.** [`0270/sources.tsv`](0270/sources.tsv) lists 163 sources with their state on 26 December, their tasks, their role and a first question. 41 of them are placed here, some of them as decision 0254 placed them already: the borders and the lists of streets go to S3-T12, the pages about single buildings to S3-T16, and a source that is still to be brought in keeps the task that looks for it, with the task that will use it where a tested way to a visitor exists.
2. **The task names the source.** Each task from slice S3 on that is to use a source names it. Where its text did not, a line "Sources" is added. The line adds no box and no condition to a gate.
3. **Three roles.** A source ends in an answer or a layer; or it is a rule behind a figure; or it serves a check or another source. The last two kinds never appear to a visitor as a figure of their own. The optional picture backup `satellite_cdse_backup` stays a reserve under S2-T41 and has no use on the page.
4. **What stands outside the table.** The table names the public registers and the imagery service. The picture files and the inputs of the owner, for calibration and for the company workbook, stay outside it under their own decisions ([0023](0023-ten-additions-and-the-data-rule.md) item 7, [0019](0019-forecasts-estimates-scenarios-and-self-serve-sources.md), [0022](0022-real-register-companies-with-a-synthetic-world.md), [0036](0036-generated-data-stands-for-the-future-real-data.md), [0074](0074-company-level-fields-of-the-owners-company-workbook.md) and [0079](0079-dated-gis-snapshot-and-structured-address-search.md)). Nothing changes for them.
5. **What each source can tell.** The fifteen groups of visitors stand in [`0270/groups.tsv`](0270/groups.tsv). [`0270/uses.tsv`](0270/uses.tsv) holds 713 notes: source, group of visitors, moment, what it tells, what may stand beside it, form, an English question and the honest limit. A note is input for a builder. It is no text of the page, no closed question and no promise. A question enters the closed list only by the way of decision 0261, with its own Arabic text and the review of that text.
6. **What may stand together.** [`0270/together.tsv`](0270/together.tsv) names 15 combined answers with what must not be joined in each. Every figure in such an answer keeps its own place, period, unit and source. No figure is worked out from two sources unless a method of [document 07](../07_ECONOMIC_METHODS.md) says how.
7. **The order.** The cards of S3-T38 come in this order. First: residents of a district and, apart from it, of a municipality; pay by occupation for the whole country; active and cancelled licences; monthly riders by kind of transport; the size of establishments; residents by age. Then: permitted use beside the guide price and the recorded sales; a health centre's area beside its visits; electricity beside water in one zone; hotel months beside visitor markets; announced projects beside recorded investment; an industry's published counts by licence type, labour and cumulative licensed investment beside the value of the imports mapped to that industry, as card C13 has them. A licence is no capacity. A card that waits for a fact, a unit or a build steps back and holds up no other.
8. **Known obstacles, said as they are.** The unit of the seven bulletins on the size of establishments is not confirmed in the reviewed map; until it is, only the survey of hotels and restaurants can be shown. The other obstacles stand in the last column of `sources.tsv`, with the later task or box and the decision that rules it. Four of them are named here. The terms of the weather source are recorded; S4-T09 waits for the verified handoff of the receipt. A timetable of public transport is an unverified lead: a look-up found no entry, which proves only that look-up, and S7-T28 needs a further record before it may show scheduled trips. The official outlines of zones and districts of the national centre are absent for slice S3; their delivery is carried after go-live under [decision 0182](0182-s3-t12-box-10-official-boundaries-absent-for-s3.md) items 3 and 4. The pages of companies wait for the open boxes of S2-T48 under [decision 0076](0076-company-web-pages-search-fetch-review-and-storage.md); until a further record says so, a view of a company shows the fields of the register alone.
9. **Held is not missing.** For a key that is `not_yet`, the reviewed sentence names what is missing and offers a question that is served. It says that figures are held only from verified evidence of the source, and "not held" only after the row of that source was read. A key that is `not_offered` keeps the refusal of decision 0261 item 5.
10. **Later changes.** A source leaves its task only by a decision record. A new source enters `sources.tsv` with its task in the change that registers it.

## Consequences

- Nothing changes for a visitor by this record alone.
- The states in `sources.tsv` are those of one evening and are not kept up to date here; the registry of document 04 leads.
- The notes hold no figure of the product. The years and months in them are taken from the list of sources and are checked against the table when a card is built.

## Alternatives

- **One new task for all sources that wait.** Rejected: nobody could finish it, and the reads belong beside the methods that use them.
- **Put the notes into the catalogue of questions at once.** Rejected: each question there needs a tested read, a sentence for its state and a signed Arabic text.

## Change triggers and rollback

For the local version 1 the terms of a publisher are recorded, readings that are still open included, and no source is taken out for its reuse terms alone ([decision 0059](0059-publisher-terms-are-a-record-not-a-gate.md)). PUB-12 and PUB-13 rule access and the checks of a source, and document 17 applies before real use. To roll back, revert this record, its folder, its line in the index and the lines in `TASKS.md`.

## Sources

- The first read of the record, 27 December 2026, held by the lead: seven findings on commit 80fa6be2f52e, all taken here.
- The read of the two tables, 27 December 2026, held by the lead: approved on the same commit with ten comments, all taken here.
- The source registry of document 04 and the tasks named in the tables, on the commit of 26 December 2026 named in the ledger of this change; decisions 0019, 0022, 0023, 0036, 0040, 0059, 0074, 0076, 0079, 0168, 0182, 0254 and 0261.
- The notes and combined answers: drafted by a model of OpenAI from the list of sources. The list, the tasks and this text: drafted by a model of Anthropic.
