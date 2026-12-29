# Decision 0301: The source entry of a release names its publisher, its title and its licence basis

| | |
|---|---|
| Status | Proposed. Lead 1 chose eight fields over five on 2026-12-29, 08:16. A maker other than Anthropic reads the record with its build |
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
2. **The contract keeps its major version.** DAT-120 lets a revision add a nullable field and nothing else. The three names therefore come into the schema as nullable fields that it does not list as required. The comparison of two contract versions calls this change `minor`; three required fields would be `major`.
3. **The release check demands what the schema cannot.** Every one of the eight names stands in every entry. A missing name is refused, and so is a ninth.
4. **Null stands only for a source that nobody published.** The three new fields may be null for a source whose `kind` in `source_registry` is `synthetic_feed` or `simulation_output`. For every other source, null is refused. `url` stays text, as it is today.
5. **An empty text counts as missing for a Public source.** One exception stands in the source chain already and stays: `licence` or `licence_basis` may be empty when the other is not, because some publishers state no licence and the registry then records the basis of use.

## Consequences

- Releases that were written with eight fields need no change, and their identity does not move: the manifest bytes stay as they are.
- A test takes a release from the writer and finds nothing on its sources. One planted fault for each of the three names shows the refusal, and one more shows null for a Public source.
- A page that names a source goes on reading it from `source_registry`. Nothing on the open page changes.

## Alternatives

- **Five fields.** The writer, the loader and the source chain would lose the publisher and the title, and rule 5 would rest on one table alone.
- **A new major version.** It would name every release anew for a contract that no release of the writer could pass before.
- **Three required fields in the same version.** It would break DAT-120.

## Not checked

- No protected release has been written yet. Whether its producer can name the title of every synthetic source is shown by its first run.

## Sources

Document 03 and AGENTS.md as named above; `core/src/eii_core/source_chain.py`; `custodian/src/eii_custodian/release/public_only.py`; `custodian/src/eii_custodian/conformance/release_bind.py`; `product/src/eii_product/store/release_shape.py`. No external source is used.
