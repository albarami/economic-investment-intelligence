# Decision 0152: Atlas finished files read as the publisher's plain CSV files

| | |
|---|---|
| Status | Accepted, 2026-12-04, option A, by the owner ("Accept option A (Recommended)", relayed by the advisor on 2026-12-04); option B is not taken; acceptance authorises only the later S2-T25 build and documents changes named in **Consequences**; this record does not activate Atlas or set `confirmed`; two readers of other makers approved the proposal on 2026-12-03, and their findings are folded in here; proposed 2026-12-03 |
| Date | 2026-12-03 |
| Owner | The owner |
| Amends | Nothing until accepted. Option A would amend `custodian/publicdata/atlas.yaml` `downloads`, the Atlas reader in `custodian/src/eii_custodian/publicdata/atlas/` (`config.py`, `fetch.py`, `parse.py`, `contracts.py`), document 03 section "Gravity and Atlas columns and source chain (S2-T25)" for the meaning of `member_sha256`, document 03 section "Gravity and Atlas table contracts (S2-T25)", document 04 section "Atlas pending identity and coverage (S2-T25)" for the row bound, document 04 section "Gravity and Atlas archive receipt (S2-T25)", and the configuration, acquisition and revalidation passages of the Atlas reader's `README.md`. The build replaces each archive statement there with one plain file per publisher file, an exact publisher byte size, the publisher MD5 and a `lead_counted` row bound, with per-file identities and host and checksum revalidation, and keeps the grain-specific dictionary and release semantics. |
| Purpose | Settle how the Atlas reader binds the two finished downloads of decision 0040 now that the publisher serves them as plain CSV files with a declared byte size and MD5, not as an archive with a SHA-256. |
| Read first | Decision 0064 item 22; decision 0040 and its `atlas_complexity` row; decision 0150; TASKS.md S2-T25; document 03 "Gravity and Atlas columns and source chain (S2-T25)"; document 04 "Atlas pending identity and coverage (S2-T25)"; `custodian/publicdata/atlas.yaml` (`first_read_datasets`, `first_read_files`, `downloads`) |

## Context

The closed Atlas configuration's `downloads` block describes each finished
download as an archive. Each download carries `url`, `archive_bytes`,
`raw_rows`, `member_count`, `publisher_sha256` and a `members` list.
`config.py` requires one country dictionary, one product dictionary and one
finished-grain file among the members. `fetch.py` stages each download as
`<grain>.zip`, and `parse.py` reads the archive members.

The publisher does not serve that shape. The lead's publisher metadata reading
of 2026-11-29, recorded in `first_read_datasets` and `first_read_files`, shows:

- the country-product-year grain is one plain CSV file;
- the country-partner-product-year grain is split into year-range plain CSV
  files;
- the country and product dictionaries are plain CSV files in the second
  dataset;
- every file has a publisher byte size and a publisher MD5;
- there is no archive and no publisher SHA-256;
- the publisher metadata states no row count (the comment at the head of
  `atlas.yaml`).

Document 04 already records that the pending-only first read admits these
declared byte counts and MD5 identities and measures the plain CSV files
offline. The gap is structural, not a records gap. Until the reader accepts
plain files, `downloads` cannot be filled truthfully, `confirmed` stays false,
and decision 0064 item 22 cannot be closed for Atlas.

## Options

### Option A (recommended): one plain-file download per publisher file, bound by the publisher's bytes and MD5

1. Each `downloads` entry names one publisher file. It holds the reviewed
   publisher URL, the grain or dictionary kind, the publisher byte size, and
   the publisher MD5, all taken from the publisher metadata reading.
   A grain that the publisher splits by year range has one entry per file, and
   their union is the grain.
2. The byte bound is the publisher's byte size, as an exact bound. The MD5 of
   the received bytes must equal the publisher MD5. The SHA-256 of the
   received bytes is recorded as the observed identity of the held copy. It is
   supplemental and is never called a publisher value.
3. The row bound of each file is counted by the lead from the verified file,
   that is, after the byte and MD5 checks have passed. It is recorded with the
   origin `lead_counted`, together with the file's observed SHA-256 and the
   date of the count. A `lead_counted` bound is never labelled or described as
   a publisher row count. The values `source_evidence` and `assumption` keep
   their present meaning. The row bound is an inclusive pair whose two
   endpoints both equal the lead's count of the verified file. A missing,
   mismatched or wrongly labelled count origin is refused.
4. These refusals, each with its own named reason and its own planted test, are
   kept or added:
   - **byte size:** the received byte count differs from the publisher byte
     size, above or below it, with a plant on each side;
   - **wrong MD5:** the MD5 of the received bytes differs from the publisher
     MD5;
   - **over-row:** a parsed row count lies outside the `lead_counted` bound;
   - **ZIP for CSV:** an archive is served where a plain CSV file is reviewed,
     detected from the bytes themselves and not from the name or the declared
     media type;
   - **download set:** `download_order` in `config.py` and `finished_grain` in
     `fetch.py` are rewritten so that the download entries are exactly the
     reviewed plain files and the set of their grains is the finished grains;
     a missing year-range file is refused under this reason, with its own plant.
   The existing host, terms, licence, registry-policy and version refusals are
   unchanged. The dictionary, per-file, per-grain and total raw-row checks
   are kept, the row checks taken across the union of a grain's split files.
5. In the Atlas release tables, `member_sha256` holds the observed SHA-256 of
   the plain file that supplied the row. Each file is its own member, and the
   column name is kept.
6. `bound_origin` is split by bound kind. The byte-bound origin keeps
   `source_evidence`. The row-bound origin admits `lead_counted`, which is
   allowed only on a row bound. A row bound stored as `source_evidence`, or
   copied into the registry's `row_count_min` and `row_count_max` fields, is
   refused, with a plant for each.

### Option B: keep the archive contract and leave Atlas pending

The `downloads` block, `fetch.py` and `parse.py` are unchanged. Atlas stays
unconfirmed, and decision 0064 item 22 stays open for Atlas. The S2 gate lists
it as an open element of S2-T25 box 1 under OI-309.

## Limits whichever option is chosen

- No byte, MD5, row count, URL or year range is restated in this record. They
  live in `atlas.yaml` with their reading dates.
- No new fetch, count or profile of the held files is authorised by this
  record. The `lead_counted` bounds of option A are taken in the lead's shell
  after acceptance, under the ordinary build-public rules.
- The measure binding stays decision 0150 option B. This record does not
  activate Atlas or set `confirmed`.
  `source_version`, `confirmed`, `period_last` and the code widths keep the
  conditions of the S2-T25 comparison. Nothing here confirms them.
- A reduction of any existing check needs the owner's decision. Option A
  reduces none: it replaces the archive checks with per-file checks, adds the
  over-row and ZIP-for-CSV refusals, rewrites `download_order` and
  `finished_grain` under item 4, and keeps every other refusal.

## Recommendation

Option A. It binds each file to the publisher's own declared identity (URL,
byte size and MD5) instead of an archive shape the publisher does not serve. It
keeps the lead's count apart from any publisher statement. It turns each
remaining gap into a named refusal with a planted test.

## Consequences

If option A is accepted:

- One S2-T25 build changes `config.py`, `fetch.py`, `parse.py` and
  `contracts.py` and the `downloads` block of `atlas.yaml`. In `contracts.py`,
  `read_selected` keeps equivalent selected-manifest, per-file hash, size,
  checksum, host and reparse checks, retargeted to the plain file's observed
  SHA-256 and the publisher byte size, with the MD5 as the publisher checksum.
  The build adds or rewrites the refusals of option A items 4 and 6 with a
  planted violation for each, and amends the document sections and the README
  passages named under **Amends**. A maker other than its builder reads it.
- The lead then counts the rows of each verified held file in the lead's
  shell and records the bounds with origin `lead_counted`.
- S2-T25 box 1 is ticked only after that build is merged and the lead's
  counts are recorded, and only when every other condition of box 1 is met.

If option B is chosen, OI-309 records Atlas as open at the S2 gate.

## Sources and limits

Decision 0064 item 22; decision 0040; decision 0150; `custodian/publicdata/atlas.yaml`,
`custodian/src/eii_custodian/publicdata/atlas/config.py`, `fetch.py`,
`parse.py`, `contracts.py` and `README.md` at the base commit of this record;
document 03 "Gravity and Atlas columns and source chain (S2-T25)" and "Gravity
and Atlas table contracts (S2-T25)"; document 04 "Atlas pending identity and
coverage (S2-T25)" and "Gravity and Atlas archive receipt (S2-T25)". The lead's publisher metadata reading of 2026-11-29 is
recorded in `atlas.yaml` and is not restated here.
