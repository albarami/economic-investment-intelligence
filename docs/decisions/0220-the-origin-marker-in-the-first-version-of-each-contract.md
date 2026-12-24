# Decision 0220: The origin marker stands in the first version of each contract, and what a feed's hash covers

| | |
|---|---|
| Status | Proposed. Lead 1 accepted its content as a proposal on 2026-12-24. It takes effect when this record merges after an independent read by a maker other than its writer. It claims no schema, code, test or passed check |
| Date | 2026-12-24 |
| Owner | Lead 1 |
| Amends | [Document 03](../03_DATA_CONTRACTS.md): the class `PROV` in section 1.3, one paragraph of section 3.1, the feed file hash of DAT-106 and the opening sentence of section 13. [Decision 0106](0106-c12-parameters-fixed-at-slice-s2.md) **Size** and item 8, in the name of the task only. [TASKS.md](../../TASKS.md): S4-T01, S5-T03, S5-T04, S5-T06, S5-T07, S5-T10, S6-T13, S8-T08 and S9-T01, and the new task S5-T14. [Document 14](../14_IMPLEMENTATION_PLAN.md): the same tasks where it names them. The [decision index](../README.md) by one row |
| Opens for S4-T01 | For items 1 to 3 only: "Explicit backend origin", sections 3.1 to 3.3, 6.2 to 6.5, 7.1 (DAT-70, DAT-71), 7.3 and 8, DAT-140 and DAT-153 of document 03; the example manifest and the sentence after ARC-141 in [document 02](../02_ARCHITECTURE.md); TST-207, the row "Register companies" and one new row for the marker tests, all in [document 12](../12_TESTING_AND_QUALITY.md). They change in the pull request that brings the schemas |
| Does not amend | Any privacy rule, minimum, treatment, scan, attack or tolerance; the formula of `window_key`, of `protected_sha256` or of `release_id`; the export register; the four provenance classes; AGENTS.md and CLAUDE.md |
| Purpose | Settle, before a contract file or a generator is merged, where the marker of decision 0035 stands, which bytes a feed's hash covers, from when the version rules bind a contract, and which task writes seven late outputs |
| Read first | [Decision 0035](0035-what-the-audience-sees-names-no-data-origin-and-the-backend-marks-it.md) items 3 and 7; document 03 sections 1.3, 3.1, 7.3, 8 and 13; decisions 0105, 0106 and 0123 |

## Context

Decision 0035 item 3 requires that every generated record, table, file and release says `synthetic` or `simulated` in an explicit backend field, with its generator's name and version. Item 7 gives that to the contract and manifest tasks of the slices S4 and S5. Document 03 leaves the exact place to them. Four things stand in the way:

- the column lists of the protected tables are closed (DAT-71, DAT-140, TST-207), so a protected row cannot hold a marker;
- `feed_sha256` enters `window_key`, and no document says which bytes it covers. `wages.v1` and `business_register.v1` have more than one file;
- the version rules DAT-120 to DAT-123 apply "from the first committed contract", which can be read as any commit on any branch;
- S5-T04 packs tables that by the task list are built only after it, or by no task.

## Decision

### 1. The place of the marker

The marker is three string keys: `origin`, `generator_name` and `generator_version`. Each level states its own and never leans on its parent:

- **a record:** three columns of its row, in the generated feeds and in the generated release tables;
- **a table:** three keys of its `tables[]` entry;
- **a file:** its Parquet footer or the root of its JSON body, inside the signed payload where there is one. A CSV has no footer, so its columns state it;
- **a feed bundle and a release:** three keys at the root of the manifest.

Labour and residence say `synthetic` and `worldgen`; movement says `simulated` and `mobility`. An output computed from both takes the whole marker of its least-real input (DAT-91). An output that is not generated carries no marker and is refused if it does; `business_register.v1` and every Public table are such outputs.

This opens the closed column lists of seven protected tables for these three columns and for nothing else: `resident_pay`, `worker_pay`, `home_area_share`, `outlet_register`, `occupation_pay`, `register_company_list` and `month_change`. In each of them the three values are the same in every row. They split no cell, and they are never a key, a filter, a dimension or a text on a screen.

### 2. The version is written in letters

`generator_version` is `v` and one to four small letters, `va` first. It is one constant for each generator, the same in every part of one bundle or release. It is raised when the output for the same inputs and seed would change.

It holds no digit on purpose. The register check reads `v1` as the number 1 and would refuse the row of a company whose own licence number is 1. With letters that check stays as it is, and its closed list of typed columns (decision 0105) needs no new entry.

### 3. The feed columns may be null, for a named adapter only

In the feed schemas the three columns are nullable. The suite accepts a null only from an adapter on a closed list, and gives the null its reason (DAT-07). **The list is empty in version 1,** so every null fails today. The go-live of a real source adds that adapter's name by its own decision record. The contract and the pipeline then stay as they are (decision 0036 item 2). In a release the columns of item 1 are never null.

### 4. The bytes that `feed_sha256` covers

`feed_sha256` is the lowercase hexadecimal SHA-256 of canonical UTF-8 JSON containing one object `{name, sha256}` for every table that the contract names, sorted by `name`. `sha256` is the SHA-256 of the whole table file as it lies in the bundle, the value that `tables[]` of `feed_manifest.json` records and DAT-09 checks. Keys are sorted, and there is no insignificant white space. This is the form that `protected_sha256` already has.

- **It is one rule for all five contracts,** also for a contract with one table. For `wages.v1` the hash input has this exact shape:
  `[{"name":"salary_file","sha256":"<lowercase hex>"},{"name":"salary_record","sha256":"<lowercase hex>"}]`.
- **Every table counts,** also one without a row. A missing file is refused before any hash is taken (DAT-09).
- **`feed_manifest.json` and `coverage.json` are not in it.** The first holds `produced_at`, a time that would give two equal builds two hashes. The second declares what the feed covers and holds no record. If a changed declaration changes a protected table, `protected_sha256` changes under the same `window_key`, and the export register refuses that.
- **`window_key` keeps its formula.** It reads the four values from `manifest.contracts` as before. "The feed file hash" of DAT-106 is this value.

An invented example: the file of `salary_file` holds the three letters `one`, the file of `salary_record` the three letters `two`, both without a line end. Then `feed_sha256` is `a66e22d719ecee047575f1893f3bbf84632e6b35ba46bd546febc01a79ff6a1f`.

### 5. From when the version rules bind a contract

DAT-120 to DAT-123 bind a contract from the merge of its own file into main, contract by contract. A file on a branch binds nobody yet. Today they bind the area schema, the only contract file on main. They bind no source contract and no release contract, and no protected release was ever built.

The marker therefore belongs to the first version of each contract. No `release.v2` follows, although DAT-122 makes a changed crossing class a new major version: there is no first version on main that could be changed. The columns that Public tables received "under DAT-120" stand (decision 0187 item 3). Public releases already carry the name `release.v1`. They hold no marker before or after this change, and one that holds it is refused.

### 6. The crossing class of the three source fields

The three feed columns carry the class `PROV`, whose words gain "origin, generator name and version". They do not cross as row values: a release states its own marker from the feed manifests. That is safe only while the three values are the same for one whole feed. A row whose value differs from its feed manifest is refused, and the build stops.

### 7. The late outputs get their tasks

- **`survival_report`** is the first step of S5-T04, for both parameter sets, before one of them is chosen, with the rows of the gender table of S5-T11. S5-T03 writes the function that computes these rows and uses it in its audits. S5-T04 calls the same function, writes the table and stops when a row differs from the one that the audits held. S5-T06 reads that table; its boxes stay.
- **`survival_detail_report.json`, `two_shapes.json`, `complement.json` and `injection.json`** are written by S5-T04 after that step and before the manifest, which must list them. S10-T01 serves the last three.
- **`access_score` and `travel_time_matrix.parquet`** are built by a new task, S5-T14, which waits for S5-T09. It is split from S6-T13 and takes over the C12 calculation, the example of MTH-46, the closed parameter object of decision 0106 item 8 and the measuring of the real row counts, where the build never narrows. S6-T13 keeps the component, the card, the wording rule and the box of the restricted cases.

## Reasons

- **A column and not one statement for all rows (1):** a row that is copied, filtered or joined loses what only its file said. The checker on main lets no level inherit.
- **The files and not the bundle (4):** two builds of one seed must give one `window_key`, or the register would refuse the second. A hash over the two wage files in one stream would not show where the first one ends.
- **Merge and not commit (5):** the contracts of S4-T01 were first committed on a branch in November. By the literal words the crossing-class change of item 6 would need `release.v2` under DAT-122, before a first version stands on main.
- **The order (7):** S5-T06 and S6-T13 wait for S5-T04 through S5-T05, S6-T07 and S6-T08, while S5-T04 needs their tables. No task could have been first.

## Consequences

- **S4-T01** builds the places, the refusals and the one function of item 4, each with its planted violation. It names four new refusal reasons under a new requirement in document 03, and DAT-70 gets by name the five tables that main already refuses in a `public_only` release.
- **The hashes of the three protected feeds that enter `window_key` change once,** with the values built on them. No window is frozen and no world is built, so nothing that exists is lost. After a freeze a changed generator needs a new `world_seed`, as before.
- **S5-T10** builds `register_company_list` with the three columns and widens the second closed list of that table in the register code.
- **The boxes 3 and 4 of S3-T18 and S3-T19 stay open.** Decision 0217 names their later tasks; this record closes none.
- **S6-T13** has two boxes less. What the records call its box 2 now stands first.

## Not decided here

- **The task that builds `access_score_grid`.** Document 03 names `publicdata` as its producer, and no task names the table. S5-T14 supplies the calculation.
- **How an output shows its producing pipeline and version** without a publisher field of its own. DAT-106 fixes the publisher of a generated source in the registry: the feed producer. S5-T04 settles the rest.
- **The column that keeps the marker of a stored ledger row.** S9-T01 settles it.
- **Whether `table_name` joins the key of `survival_report`.** PRV-80 asks for one row for each parameter set, table and partition; the engine key of document 03 names only the first and the last. S4-T01 settles it.
- **Whether earlier work holds the C12 calculation.** The project's log names a candidate of S6-T13 of November. S5-T14 searches for it before it builds.

## Rejected

- **A footer alone.** A record would have no marker of its own, and the feed hash would change all the same.
- **Never null in the feeds.** At go-live that would force a second major version (DAT-120 permits adding a nullable field or a new table that no existing consumer reads; it does not permit changing whether an existing field may be null).
- **`v1` as the version.** It needs the owner's word for one more typed column (decision 0105).
- **Coverage in the hash.** A corrected sentence in a declaration would give a frozen seed a second `window_key`, although no record changed.

## Change triggers and rollback

A real source at go-live, a second generator inside one feed, or a contract table that is not one file needs a new decision record. To roll back, revert this record and its amendments in one reviewed pull request. That is possible until the first contract file with the marker is merged.

## Sources

- The plan S4L2-T01ORIGFIX.p1, sections 2, 4 and 5, approved by S4L2-T01ORIGINPLANRD.rv2 on 2026-12-24 (project records held outside this repository), and lead 1's answers to its six questions of the same day.
- Decisions 0035, 0036, 0105, 0106, 0123, 0187 and 0217; document 03 as named above; `contracts/README.md`.
- On main: `product/src/eii_product/backend_origin.py`, the checker; `custodian/src/eii_custodian/publicdata/registers/validate.py`, the register check.
