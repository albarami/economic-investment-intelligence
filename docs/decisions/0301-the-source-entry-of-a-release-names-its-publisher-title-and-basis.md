# Decision 0301: The source entry of a release names its publisher, its title and its licence basis

| | |
|---|---|
| Status | Proposed. Lead 1 chose eight fields over five on 2026-12-29, 08:16. A maker other than Anthropic reads the record with its build. The change of the contract's text is classified as minor (ruling L-7329) |
| Date | 2026-12-29 |
| Owner | Lead 1 |
| Scope | The entries of `sources` in the manifest of a release, their contract and their check |
| Amends | Document 03, section 8, the list of the fields of `sources`; the manifest schema of `release.v1`, by three added fields |
| Does not amend | The five fields that stand there today; the writer of a release; the loader; the table `source_registry`; the rule for the release identity (DAT-80); any page |
| Purpose | Let the contract, the check, the writer and the loader say the same about a source |
| Read first | Document 03, sections 7.3 (`source_registry`), 8 (DAT-80) and DAT-120; AGENTS.md rules 5 and 7 |

## Context

Document 03 and the manifest schema list five fields for each source: `source_id`, `url`, `licence`, `retrieved_on` and `sha256`. The release check refuses an entry with any other field. The source chain in `core` needs eight: these five and `publisher`, `title` and `licence_basis`. The writer of a release writes the eight, and the loader of the product refuses fewer.

So no release that our own writer makes can pass the whole release check. It was found on an invented release on 2026-12-29. The open page is not touched by it: the loader and the files that it loads agree with each other.

## Decision

1. **A source entry has eight fields.** The five of today and `publisher`, `title` and `licence_basis`. AGENTS.md rule 5 asks for the publisher and the dataset beside the licence and the date, and five fields cannot say them.
2. **The contract keeps its major version.** DAT-120 lets a revision add a nullable field or a new table that no existing consumer reads. The three names therefore come into the schema as nullable fields that it does not list as required. The comparison of the two schemas alone calls this change `minor`; three required fields would be `major`.
3. **The release check demands what the schema cannot.** It takes two whole forms and no other: the eight names, or exactly the five of before. A list with six or seven names in an entry, with a ninth name or with both forms is refused. The old form stays because version 1 called it valid: a release that was right under this version stays right under it, for both kinds of release. **Writing and loading ask for the eight,** so no source without a publisher and a title is written by our writer or reaches a page.
4. **In the new form, null stands only for a source that nobody published.** The three new fields may be null only in a `protected` release, and only for a source that has rows in `source_registry` whose every `kind` is `synthetic_feed` or `simulation_output`. In every other case null is refused. `url` stays text, as it is today.
5. **In the new form, an empty text counts as missing for a Public source.** One exception stands in the source chain already and stays: `licence` or `licence_basis` may be empty when the other is not, because some publishers state no licence and the registry then records the basis of use.

## Consequences

- Releases that were written with eight fields need no change, and their identity does not move: the manifest bytes stay as they are.
- A test takes a release from the writer and finds nothing on its sources. One planted fault for each of the three names shows the refusal, and one more shows null for a Public source.
- A page that names a source goes on reading it from `source_registry`. Nothing on the open page changes.

## Left open by the build

1. **The changed text of the contract is classified by a person as minor.** The comparison of two contract versions classifies the three schema fields as `minor` by itself. For the text file `contracts/release.v1/SEMANTICS.md` it says `unclassified` until a person states the kind, bound to both digests. That statement was given on 2026-12-29 (ruling L-7329), for these two digests and for no other form of the file. Kind: `minor`. Reason: the text now states the check of items 3 to 5. Every entry that was valid before is still valid, in the schema and in the check, and the only thing added is a second form with three more names. Before: `192fd9faad6f0fb6c9aebadf995355ecb70b1e012d1fc20f3f991aa3c08ff552`. After: `664d4c290586ce2c3588580e6457056afc02f5555dc0b8e237bf84dee8c42325`. A later change of the file makes the second digest void and needs a new statement.
2. **Two rules read the date of a source.** The source chain asks for the form of four, two and two digits. The check asks for that same form and for a day that the calendar has. So 30 February passes the chain and fails the check. Of 19 written forms tried, the check accepted none that the chain refused. Proposed: the stricter rule stands in `core` and both use it. It is a piece of its own, with its own failing tests.
3. **A small test release names an invented code version.** The writer's tests write `invented-code` where the schema asks for a commit hash, so the whole release check has one finding there that has nothing to do with sources. Proposed: the fixture takes a visibly invented hash of the right form, in the same piece as point 2.

## Alternatives

- **Only the eight in version 1.** The first form of this record chose it and called it a minor change. An old valid entry, held against the new contract, showed that it was not: the schema took the entry and the check refused it. A check that refuses what the same version allowed is a tightened rule, and DAT-121 asks for a new major version for that.
- **Five fields.** The writer, the loader and the source chain would lose the publisher and the title, and rule 5 would rest on one table alone.
- **A new major version.** It would name every release anew for a contract that no release of the writer could pass before.
- **Three required fields in the same version.** It would break DAT-120.

## Not checked

- No protected release has been written yet. Whether its producer can name the title of every synthetic source is shown by its first run.

## Sources

Document 03 and AGENTS.md as named above; `core/src/eii_core/source_chain.py`; `custodian/src/eii_custodian/release/public_only.py`; `custodian/src/eii_custodian/conformance/release_bind.py`; `product/src/eii_product/store/release_shape.py`. No external source is used.
