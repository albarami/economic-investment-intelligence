# Decision 0270: Every source has a task and a first question

| | |
|---|---|
| Status | Proposed, 2026-12-27. It takes effect when it merges after an independent read by a maker other than its writer and other than the maker of its tables. It claims no code, test or passed check |
| Date | 2026-12-27 |
| Owner | Lead 1 |
| Amends | [TASKS.md](../../TASKS.md): one line "Sources" in each of 47 tasks, and one amendment of S3-T38 |
| Does not amend | Any source, privacy, licence, screen or accounting rule; any released table; the closed list of questions of [decision 0261](0261-a-typed-question-decides-what-the-map-shows.md); the content of any release; any box or gate that stands today |
| Purpose | No source of the project is left without a place in a slice, and the builders of the page and of the reads see what each source can tell, to whom, and what it cannot |
| Read first | [Decision 0261](0261-a-typed-question-decides-what-the-map-shows.md); [document 04](../04_PUBLIC_DATA_PACK.md) sections 2 and 12 |

## Context

The project registered many public sources, each for a reason. A count of 26 December found two gaps. For 92 of 146 source families the text of their tasks did not name them, so a builder could miss them. And 52 of the 163 sources listed here are in the public release while no question leads to them.

A designer then looked at the list of sources and wrote, for fifteen groups of visitors, when a figure helps, which question it answers and where it stops. These notes are proposals. They were made from the list and from no table.

## Decision

1. **Each source has its tasks.** [`0270/sources.tsv`](0270/sources.tsv) lists 163 sources with their state on 26 December, their tasks, their role and a first question. 41 of them had no open task that fits, or none at all, and get one here: the borders and the lists of streets go to S3-T12, the pages about single buildings to S3-T16, and each source that is still to be brought in keeps its fetching task and gets the task that will use it.
2. **The task names the source.** Each task from slice S3 on that is to use a source names it. Where its text did not, a line "Sources" is added. The line adds no box and no condition to a gate.
3. **Three roles.** A source ends in an answer or a layer; or it is a rule behind a figure; or it serves a check or another source. The last two kinds never appear to a visitor as a figure of their own. The optional picture backup `satellite_cdse_backup` stays a reserve under S2-T41 and has no use on the page.
4. **What stands outside the table.** The pictures of the imagery provider and the inputs that the owner handed in for the invented records and for the company registers have their own decisions ([0019](0019-forecasts-estimates-scenarios-and-self-serve-sources.md), [0022](0022-real-register-companies-with-a-synthetic-world.md), [0036](0036-generated-data-stands-for-the-future-real-data.md), [0074](0074-company-level-fields-of-the-owners-company-workbook.md) and [0079](0079-dated-gis-snapshot-and-structured-address-search.md)). Nothing changes for them.
5. **What each source can tell.** [`0270/uses.tsv`](0270/uses.tsv) holds 713 notes: source, group of visitors, moment, what it tells, what may stand beside it, form, an English question and the honest limit. A note is input for a builder. It is no text of the page, no closed question and no promise. A question enters the closed list only by the way of decision 0261, with its own Arabic text and the review of that text.
6. **What may stand together.** [`0270/together.tsv`](0270/together.tsv) names 15 combined answers with what must not be joined in each. Every figure in such an answer keeps its own place, period, unit and source. No figure is worked out from two sources unless a method of [document 07](../07_ECONOMIC_METHODS.md) says how.
7. **The order.** The cards of S3-T38 come in this order. First: residents of a district and, apart from it, of a municipality; pay by occupation for the whole country; active and cancelled licences; monthly riders by kind of transport; the size of establishments; residents by age. Then: permitted use beside the guide price and the recorded sales; a health centre's area beside its visits; electricity beside water in one zone; hotel months beside visitor markets; announced projects beside recorded investment; a product's reported capacity beside its imports. A card that waits for a fact, a unit or a build steps back and holds up no other.
8. **Known obstacles, said as they are.** The unit of the seven bulletins on the size of establishments is not confirmed in the reviewed map; until it is, only the survey of hotels and restaurants can be shown. The table of weather waits until its terms are read. A timetable of public transport is not verified: a look-up found no entry, which proves only that look-up.
9. **Held is not missing.** While a source is held and its answer is not built, the page says that the figures are held and come later. It says "not held" only after the row of that source was read.
10. **Later changes.** A source leaves its task only by a decision record. A new source enters `sources.tsv` with its task in the change that registers it.

## Consequences

- Nothing changes for a visitor by this record alone.
- The states in `sources.tsv` are those of one evening and are not kept up to date here; the registry of document 04 leads.
- The notes hold no figure of the product. The years and months in them are taken from the list of sources and are checked against the table when a card is built.

## Alternatives

- **One new task for all sources that wait.** Rejected: nobody could finish it, and the reads belong beside the methods that use them.
- **Put the notes into the catalogue of questions at once.** Rejected: each question there needs a tested read, a sentence for its state and a signed Arabic text.

## Change triggers and rollback

A source whose terms forbid its use leaves the order at once by the rules of document 04. To roll back, revert this record, its folder, its line in the index and the lines in `TASKS.md`.

## Sources

- The source registry of document 04 and the tasks named in the tables, on the commit of 26 December 2026 named in the ledger of this change; decisions 0019, 0022, 0036, 0074, 0079 and 0261.
- The notes and combined answers: drafted by a model of OpenAI from the list of sources. The list, the tasks and this text: drafted by a model of Anthropic.
