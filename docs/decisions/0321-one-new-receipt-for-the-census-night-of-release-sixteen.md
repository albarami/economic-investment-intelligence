# Decision 0321: One new receipt for the census night, for release sixteen alone

| | |
|---|---|
| Status | Proposed, 2026-12-31. It takes effect with its merge, after an independent read by another maker |
| Date | 2026-12-31 |
| Owner | Lead 1, who runs it |
| Amends | [Decision 0257](0257-a-replay-assembly-for-each-public-release.md) items 2 and 3, and [decision 0204](0204-one-offline-replay-assembly-for-the-next-public-release.md) item 3, for release sixteen alone; AGENTS.md and CLAUDE.md rule 44 and their Status row; document 13, **S3-T28 Public assembly producer** |
| Does not amend | Any other item of decisions 0204 and 0257; any check of the receipts, the replay, the build, the release, privacy or accounting |
| Purpose | Let release sixteen be assembled from the held inputs with the table of the census night, without a new fetch and without a change to a receipt that is held |
| Read first | Decisions 0204 and 0257; document 13, **S3-T28 Public assembly producer** |

## Context

Request 553 gave the registered source `census_hh_type_2020` its table `pub_census_night_people`. The receipt that is held for this source was written before, when its list of release tables was empty. The last audit of an assembly compares each receipt with the list of sources and refuses a difference. An assembly of the present code would therefore stop at that audit with the reason `release_tables`.

The data are the same. Only the name of the table that they serve is new. Release sixteen changes code that the assembly uses, so it needs an assembly of its own.

It is the only difference. Between the commit of the assembly on hand, `3910cbf343c9`, and the candidate of release sixteen, one row of the list of sources differs in a field that a receipt carries: this one. One note that no receipt check compares changed, and one source is new that has no receipt of its own. This was shown with invented receipts, not with the held ones.

A receipt that is written beside the old one changes which receipt is selected. Decision 0257 item 2 allows no other selection. So it needs this record.

## Decision

1. **One case.** For the one assembly of release sixteen, lead 1's own shell may write one new receipt for the key `census_hh_type_2020`, from the same held bytes, with `scripts/registry_tables_reissue.py`. The field `release_tables` goes from the empty list to exactly `pub_census_night_people`. Every other field is the one of the old receipt: source, publisher, licence, address, time of retrieval, size and hash of the bytes.
2. **Nothing held is edited or removed.** The old receipt, its index line, its check line and the bytes stay as they are. The program adds a new receipt, an index line and a check line beside them.
3. **One change of the selection.** `select` of `scripts/release_replay.py` takes a new selection that differs from the held one in exactly this key, from the old identity that is recorded in the inputs file to the new one. Every other key keeps its identity.
4. **One pair.** The inputs file of this assembly names decision 0321 and ruling L-7333. This file has two fields more than the one of decision 0204: `release` with the value `sixteen`, and `previous_identity`, the old identity of the receipt. `select` compares both. This pair admits the key `census_hh_type_2020` and no other. The pair of decision 0204 and ruling L-7276 admits `bnd_hdx` as before and no other, with its inputs file as before. A decision with the ruling of the other is refused.
5. **On a copy.** The receipt is written and the assembly made in a copy of the held folder. The folder that release fifteen stands on is not touched. A joined view counts as such a copy when it lays a new, writable folder over the held one, holds the held one read-only, and every later step reads this same view; the hashes of the held folder are taken before and after and must be equal. The originals are kept until release sixteen has been public for a day.
6. **Before the run.** Lead 1 records: the full commit; the old and the new identity; the hash of the selection and of the inputs file; the list of expected changes. The list holds the table `pub_census_night_people` with its source row and coverage lines, and what the code of release sixteen changes. The check of the receipts runs first and must name this one key with the reason `release_tables` and nothing else. Any other line stops the work, and nothing is written.
7. **The end.** The authority ends when the assembly of release sixteen is complete. It is not used for another release, another key or another field. A run that refuses has made no assembly and may be started again on the same inputs file.
8. **What stays.** Merged code only, after an independent read by another maker, every network connection refused, no new capture, never a worker, a test, a gate or CI on a real cache.

## What the tests must show, on invented data

| Case | Result |
|---|---|
| The one case of this record | one new receipt; bytes, old receipt and every other field unchanged; the selection has the recorded hash |
| A receipt that is right already | `already`, nothing written |
| A second changed key, or none | `pins_change`, the selection unchanged |
| Another table, a second table, or a held list that is not empty | refused, nothing written |
| Another field of the receipt differs | refused with the name of the field, nothing written |
| Other bytes | refused, nothing written |
| Another release than sixteen; a wrong old or new identity, or a wrong hash of the selection | refused, the selection unchanged |
| A decision with the ruling of the other, an unknown decision, `bnd_hdx` under the new pair, this key under the old pair | refused, the selection unchanged |
| A write that fails half way | the folder is byte for byte as before |
| The old pair with `bnd_hdx` | as before this record |

## Rule 44

In AGENTS.md and CLAUDE.md two sentences change; both files stay byte-identical.

The sentence on the writer reads from now on:

> The writer admits only `release_tables` for `places_ovt`, `places_ovt/part-00014`, `bnd_geob` and `bnd_hdx`, and `columns` for `sec_hr_comp_occ`, `util_water` and `hotel_segment`, proved on held bytes by the fetch schema check, and, for the one assembly of release sixteen under decision 0321, `release_tables` for `census_hh_type_2020` from the empty list to exactly `pub_census_night_people`; it also reissues active citation rows through the fetch writer with their held retrieval time.

In the sentence on the replay, "under decisions 0204 and 0257" becomes "under decisions 0204 and 0257, and 0321 for release sixteen alone".

The Status row gets: "; amended by decision 0321 on 2026-12-31".

## Limits

- It is not known from the held rows whether the reader of the census rows accepts them. If it refuses, the run stops and the cause is written down; this record gives no authority to change a row.
- The date of the source stays the date of its capture.

## Authority

The main advisor accepted this one added case on 2026-12-31 and the observer agreed; both words stand in the run's notes of 01:23 and 01:24. The owner was not asked; both rest on his standing rule for such cases.
