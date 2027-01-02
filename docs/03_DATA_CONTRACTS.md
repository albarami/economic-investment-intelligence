# 03 — Data Contracts

| | |
|---|---|
| Status | Draft v0.3, amended by decisions 0016, 0017 and 0019 on 2026-11-12, and by decisions 0021, 0022 and 0023 on 2026-11-13, and by decision 0026 on 2026-11-14; amended by decision 0030 on 2026-11-14 (proposed); amended by decision 0035 on 2026-11-15; amended by decision 0187 on 2026-12-17 |
| Date | 2026-11-14 |
| Owner | albarami |
| Purpose | Define every schema that crosses a boundary: the five source feeds, the release, the manifest, the fact object with its subjects and the area record, the graph and the application schema, each with tests that fail loudly. |
| Read first | [01_PROJECT_BRIEF.md](01_PROJECT_BRIEF.md), [02_ARCHITECTURE.md](02_ARCHITECTURE.md), [decision 0016](decisions/0016-version-1-covers-the-whole-initiative.md), [decision 0017](decisions/0017-public-data-additions-and-public-splits.md), [decision 0019](decisions/0019-forecasts-estimates-scenarios-and-self-serve-sources.md), [decision 0022](decisions/0022-real-register-companies-with-a-synthetic-world.md), [decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) |

## Explicit backend origin — decision 0035

[Decision 0035](decisions/0035-what-the-audience-sees-names-no-data-origin-and-the-backend-marks-it.md) item 3 requires every generated record, table, file and release to carry an explicit origin field whose value is `synthetic` or `simulated`, together with the generator's name and version. The contracts, database and ledgers retain this metadata; the four provenance classes and least-real calculation remain unchanged. Origin is not inferred from a filename or from a source's publisher. A generated output's lineage identifies its producing pipeline and version, and links actual Public inputs as inputs, never as the publisher of the generated output.

Audience projections of these contracts omit origin words from text, URLs, exported filenames and headings (decision 0035 items 1 and 4). Backend markers remain inspectable without becoming audience labels. Method, pipeline name and version, actual Public attribution, release linkage and method limitations remain visible. An Observed evidence-status value is not a claim of measurement from a real register. No schema work in this amendment changes a disclosure rule, protected key, `window_key`, treatment, export uniqueness rule or security control. The implementing tasks settle the exact field placement within the existing closed schemas and prove missing-marker failures; this document-only amendment does not claim the fields already exist.

## In brief

- Five source contracts (`business_register.v1`, `employment.v1`, `wages.v1`, `residence.v1`,
  `mobility.v1`) describe custodian-type feeds. Here every feed is synthetic or simulated, except
  that the establishments of `business_register.v1` are the real companies of the public business
  register, to which synthetic employment, wage and residence records are attached by registration
  number ([decision 0022](decisions/0022-real-register-companies-with-a-synthetic-world.md)); a real feed would have to pass the same conformance suite. Each protected feed holds every month of the one
  protected window. Every model of [decision 0019](decisions/0019-forecasts-estimates-scenarios-and-self-serve-sources.md)
  item 15 reads the release tables built from these contracts, by their contract names only; nothing
  says that real records are used.
- Every field states what may leave the custodian plane and in what form. Person names, bank fields,
  addresses and record identifiers never leave it. Of a register company's attached records only its
  employee count leaves it, beside the company's registration number, as a row of the register-company
  list; its card fields are Public and come from the register. The named synthetic firms and their
  firm list are retired ([decision 0022](decisions/0022-real-register-companies-with-a-synthetic-world.md)).
- One wage-band scheme (twelve bands from a published Qatar Open Data Portal table) is used everywhere.
- The release is Parquet tables plus a manifest; the loader accepts only tables the manifest names;
  protected tables hold additive primitives only (the register-company list holds one employee count
  per company), and the one fixed-composition wage index of `month_change`.
- Protected rows carry monthly periods inside one protected window. `window_key`, one `window_key`
  per `world_seed` and the freeze rules are unchanged.
- Simulated presence is released as estimated counts with a range, by release unit, day type, hour,
  summer switch and segment. Hourly flows and road-link traffic are released beside it. All three
  are marked Simulated. No table holds presence by pay band: that figure is computed from published
  rows (DAT-160).
- An area is a drawn polygon, a radius from a point, or a walk or drive time from a point. Only
  figures from the protected record types snap to whole release units. The area record keeps the
  requested shape and, for protected figures, the snapped units with the snap report.
- Public tables add the 77 portal datasets, the FDI projects and the agency's pages of
  [decision 0017](decisions/0017-public-data-additions-and-public-splits.md), and four Public tables
  of [decision 0019](decisions/0019-forecasts-estimates-scenarios-and-self-serve-sources.md) (DAT-157).
  Only a Public table whose registry entry declares it carries a sex or nationality-group dimension.
  Synthetic and protected contracts for the worker, residence and company records carry no sex or
  gender, and carry nationality only as the worker's nationality group and the register's
  establishment nationality (decision 0022, DAT-141). Movement aggregates retain their separate exception
  ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 16, DAT-169).
- Every number on screen is a fact object (section 9). Its subject limits which facts a claim
  accepts. Provenance and evidence status stay separate. A field of a Public source whose published
  value is a date or a text that holds a digit is a fact too, in a closed unit (DAT-155). A forecast,
  a base rate, a site estimate and a scenario range are sets of facts from tested code, each with the
  typed companion facts that its rule names (DAT-158 to DAT-162).
- A headerless, undated or unscoped feed fails. Rows with placeholder identifiers are quarantined and
  counted, and too many of them fail the feed.
- Synthetic records exist only for the confirmed sources of [decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 12: the
  employment of private-sector individuals, wages and residence attached to the register companies,
  and movement. No legal entity, group, address type, opening or closing month, worksite, trip
  purpose, spend range or ledger history is generated; openings and closures of register companies
  are Public counts from the register's own dates and monthly snapshots (DAT-164).
- Decision 0023 also adds Public tables for property prices by quarter, guide land prices, bank
  credit, the national GIS centre's layers, tenders and district cooling (7.2, DAT-167, DAT-168).
  "Talent available near this site" shows the talent pool and the competing demand as two released
  figures side by side, and the talent ratio of those two released figures, and shows group statistics only (DAT-165). The best three
  sites state "how sure" as counts of runs, never as a probability (DAT-166).
- The application schema serves the two company seats only. The oversight seat, its read functions
  and its demand view leave version 1; the ledger stays as the internal question log, with no
  screen, and starts empty ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md)
  item 15; DAT-114).

## 1. Conventions

### 1.1 Terms

- **Custodian plane**: the offline build (`custodian/`), the only place record-level (synthetic) data
  exists ([02_ARCHITECTURE.md](02_ARCHITECTURE.md)). **Vault**: its ephemeral store, deleted after
  each build.
- **Feed**: one delivery of one source contract for one reference period (a feed bundle, section 3),
  produced by an adapter; v1 has only the synthetic adapter. For a protected contract the reference
  period is the span of the window's months, and the feed holds every month of it (section 7.1).
  **Conformance suite**: the tests in this document for one contract; a feed that fails any of them
  never enters the vault.
- **Release**: the immutable, content-addressed output of one build (Parquet tables plus
  `manifest.json`). **Release unit**: a whole-cell unit, a municipality remainder, a terminal
  `ha_home` municipality unit, a municipality unit of the `money` and `quartile` pay partitions
  (`rp_all_money`, `rp_all_quartile`, `wp_all_money`, `wp_all_quartile`) or the national unit
  ([06_PRIVACY_AND_DISCLOSURE_CONTROL.md](06_PRIVACY_AND_DISCLOSURE_CONTROL.md) PRV-16).
- **Window**: the one protected span of consecutive complete months that a version 1 release
  exports. Its rows carry the months as their periods (DAT-136).
- **Area record**: the requested shape of an area and, for protected figures, its snapped release
  units with the snap report (section 9.2).
- **Register company**: a real company of the public business register or of the financial centre's
  public register. Its card fields are Public (`pub_register_company`); the synthetic employment,
  wage and residence records attached to it by its registration number are its attached records
  ([decision 0022](decisions/0022-real-register-companies-with-a-synthetic-world.md)).
- **Register-company list**: the Protected table `register_company_list`, which gives each register
  company's employee count from its attached records (section 7.3, DAT-140). It replaces the firm
  list of named synthetic firms, which decision 0022 retires.
- **Public source access**: read as a visitor under document 04, PUB-12: no sign-in, paywall, robot check passed or back-end call with a key or token found in a page, and at a visitor's pace, from a host on the allow-list of PUB-03 ([decision 0026](decisions/0026-public-sources-used-in-full-locally.md)).
- **Public split table**: a Public table with a `sex` or `nationality_group` dimension that the
  registry entries of its sources declare (DAT-141). It is never used to segment worker, residence
  or company records. The movement generator may use its figures, summed over the source's own
  categories, as cited anchors of its splits
  ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 16).
- **Base cell**: a row of `grid_cell`, the fixed grid of the frame (master design section 6;
  [decision 0030](decisions/0030-frame-grid-by-index-ownership-and-two-nullable-keys.md)). The
  mapped land area is the union of the eight municipality polygons.
  - *Selection*: consider every H3 resolution-8 parent that has its own centre or a resolution-9
    child's centre in the mapped land area. The parent is split exactly when at least one child's
    centre lies in a Greater Doha municipality. A split parent is never stored, and its children are
    stored when their own centre lies in the mapped land area. Any other parent is stored exactly
    when its own centre lies in the mapped land area. Split parents are found from their children,
    whether or not their own centre is in the mapped land area.
  - A stored cell's municipality, zone, district and `in_greater_doha` are those of its own centre.
    The centre is the one H3 gives the cell's index, never a centroid of its stored outline.
  - *Ownership*: the base cell of a point is the stored cell that is the point's resolution-9 cell,
    or that cell's resolution-8 parent. At most one exists. A point with none has no base cell, and
    none is substituted. Such a point of the mapped land area is not outside it.
  - *Shape*: a resolution-9 base cell is its hexagon. A resolution-8 base cell is the union of the
    hexagons of its seven resolution-9 children, traced from the indexes, never its own hexagon.
  - A reader takes a cell's resolution from `grid_cell.resolution`, never from `in_greater_doha` or
    the municipality.

  Greater Doha means the five whole municipalities of the frame's review file
  (S2-T02); wherever the name appears on a screen or card, those five municipalities are named with it
  ([decision 0026](decisions/0026-public-sources-used-in-full-locally.md)). **Primitive**: an additive released count or wage bill (section 7.3).
- **ADDITIVE FAMILY**: one release table, one partition, one measure where that table has measures,
  and one breakdown. Its leaves are mutually exclusive. Every stored total is the exact sum of the
  leaves of its own family; no equality is required between families (PRV-29, PRV-71).

### 1.2 Logical types

| Type | Meaning | Parquet | DuckDB | PostgreSQL |
|---|---|---|---|---|
| `string` | UTF-8 text | BYTE_ARRAY (UTF8) | VARCHAR | text |
| `int` | 64-bit integer | INT64 | BIGINT | bigint |
| `decimal(p,s)` | exact decimal; money is QAR | DECIMAL(p,s) | DECIMAL(p,s) | numeric(p,s) |
| `bool` | true or false | BOOLEAN | BOOLEAN | boolean |
| `date` | calendar date | DATE | DATE | date |
| `month` | `YYYY-MM` | BYTE_ARRAY (UTF8) | VARCHAR | text |
| `timestamp` | UTC instant, microseconds | TIMESTAMP (UTC) | TIMESTAMPTZ | timestamptz |
| `cell` | H3 cell index as a 64-bit integer | INT64 | BIGINT | bigint |
| `geometry` | WKB, EPSG:4326, GeoParquet 1.1 encoding | BYTE_ARRAY (WKB) | GEOMETRY | geometry(Geometry,4326) |

- `cell` is an integer: the H3 index keeps its top bit reserved at zero (H3 documentation), and
  PostgreSQL holds no `h3` extension (master design section 3.3). H3 arithmetic runs only in DuckDB
  and Python.
- DuckDB 2.0, PostGIS 3.6 and GeoParquet are newer than most model training data: read their current
  documentation first. The public-data research (2026-11-11) notes DuckDB 2.x needs
  `SET geometry_always_xy=true`; confirm at the spike (slice S1).
- Null column: `N` never null; `Y` nullable, and the row names the status or reason that explains a
  null (DAT-07).

### 1.3 Crossing classes (the "what may cross" vocabulary)

Every source field carries exactly one class, and `LIST` may be added to it. `LIST` is the only
class that combines with another. The release builder and the loader enforce them.

| Class | What may leave the custodian plane |
|---|---|
| `NEVER` | Nothing. The field stays in the vault and is deleted with it. |
| `LINK` | Nothing. Used only by linkage to join feeds inside the vault. |
| `GEO` | Only as membership of a release unit (`unit_member`); never as a per-record location. |
| `DIM` | Only as a value of a closed, coarse code list used as a dimension of a released table. |
| `AGG` | Only as a contribution to treated additive primitives in a protected or simulated table. |
| `QC` | Only as aggregate counts in the conformance report and the coverage declaration. |
| `PROV` | Only as provenance: reference period, hashes, contract version, origin, generator name and version in the manifest ([decision 0220](decisions/0220-the-origin-marker-in-the-first-version-of-each-contract.md) item 6). |
| `LIST` | Only as a column of `register_company_list` (DAT-140), for a register company with attached records: its `registration_number`, the key to its Public card fields, and its employee count, which is derived inside the vault from the attached employment records (DAT-04). Never beside a wage, wage bill, pay band, occupation, nationality group, residence or opening or closing month, and never a vault identifier ([decision 0022](decisions/0022-real-register-companies-with-a-synthetic-world.md)). |

## 2. The eight contract design requirements

These are general lessons about administrative data. They apply to every source contract.

| ID | Requirement | Conformance test |
|---|---|---|
| DAT-01 | One legal registration can cover several establishments. Feeds join on `establishment_id`. A join on `legal_entity_id` alone is allowed only when that legal entity has exactly one establishment in the register for the same reference period; otherwise the join fails. For register companies, a legal entity is a main registration with the branches the register shows under it, otherwise one registration alone; no legal entity or group is generated to link real companies ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 12). | Fixture: a legal entity with two establishments and wage records keyed by legal entity only. Linkage must raise `AMBIGUOUS_REGISTRATION` and attach no record. |
| DAT-02 | Identifiers are normalised (trim, upper-case, remove inner spaces and non-breaking spaces, convert Arabic-Indic digits to ASCII), then validated against their pattern (section 4); a register company's `registration_number` is normalised the same way and validated against the register file (DAT-12, [decision 0022](decisions/0022-real-register-companies-with-a-synthetic-world.md)). Placeholders are rejected: empty, `0`, `-`, an em dash, `N/A`, `NA`, `NULL`, `NONE`, `UNKNOWN`, `TBD`, and any body made of one repeated character. One exception ([decision 0240](decisions/0240-the-companies-of-the-invented-world.md) item 2): an exact commerce row identity `ROW-[a-p]{20}` of the pinned public card table keeps its case through the validation and attachment of the world feed, and any other spelling refuses. No other check changes. | Fixture rows with each placeholder and with noisy but valid identifiers, registration numbers of the invented stand-in register included. Placeholders land in the quarantine count; noisy valid identifiers normalise to the canonical form. |
| DAT-03 | Occupation and activity free text is mapped only through a reviewed map (`contracts/maps/occupation_map.csv`, `contracts/maps/activity_map.csv`; columns `raw_normalised`, `target_code`, `status` in `mapped`, `unmappable`, `pending`, `reviewed_on`). Unmapped values stay visible as `unmapped` and are never counted in any group. | A fixture with an unmapped title must appear under `unmapped` in `occupation_pay` and in no other group; the group totals plus `unmapped` equal the overall total. |
| DAT-04 | The same person can appear in several feeds and several times in one feed. Records are deduplicated by person within employer group and month. Workplace tables count one job per (person, employer group, month). Residence tables count one person per month, attached to the job with the highest net pay that month (ASSUMPTION: simplest rule that never counts a resident twice). | Fixture: one person with two records in one group and one in another group. `worker_pay` counts two jobs; `resident_pay` counts one person. |
| DAT-05 | A feed without an internal reference period is not accepted. File dates, creation times and file names are provenance only and never set a period. | A feed whose rows lack the contract's period field fails with `NO_REFERENCE_PERIOD`, whatever its file date. |
| DAT-06 | Coverage is always partial. Every feed ships a coverage declaration (section 3.2) that lists what it does not cover. | A feed bundle without `coverage.json`, or with an empty `exclusions` list and no `exclusions_none_reason`, fails. |
| DAT-07 | Unknown stays blank with a reason. Missing coverage is never turned into zero. Every nullable field has a companion status or a reason code. | Fixture with unresolved cells, missing occupations and an incomplete month: each appears as a null with its reason or in a named count (`unmapped`, `irregular_count`, coverage report); a test fails if any of them becomes 0 or enters a band. |
| DAT-08 | Every feed has headers and a schema. Parquet carries its schema. A CSV file is accepted only when its first row equals the contract's field names in contract order; a headerless file fails. One former header is accepted too: `establishment_activity` without its last column `activity_basis` ([decision 0339](decisions/0339-a-register-feed-from-before-the-activity-mark-stays-valid.md)). | A CSV fixture whose first row is data fails with `HEADER_MISSING`; a CSV with fields out of order fails with `HEADER_MISMATCH`. |

## 3. Feed bundles

### 3.1 Bundle layout

A feed bundle is one directory, `<feeds>/<contract>/<reference_period>/`, holding
`feed_manifest.json`, `coverage.json` and one file per table (Parquet preferred; CSV per RFC 4180,
UTF-8, comma-separated, header row first). A reference period that spans months is written
`YYYY-MM/YYYY-MM` in the manifest and `YYYY-MM_YYYY-MM` in the directory name. Each of the four
protected contracts delivers one feed for the whole window, so `window_key` keeps exactly four
inputs (section 8). `feed_manifest.json` fields: `contract` (for example
`wages.v1`), `contract_revision`, `reference_period`, `adapter`, `produced_at` (provenance only,
DAT-05), `seed` (synthetic feeds only) and `tables` (list of `{name, file, format, row_count, sha256}`).

Each generated bundle must state `origin`, `generator_name` and `generator_version` at the root of
`feed_manifest.json` and in each `tables[]` entry. Each Parquet file states the same three keys in
its footer; a CSV states them in its three columns, with one value per column across all rows.
A CSV with only a header states no file marker. Every record states its own three columns.
Labour and residence use `synthetic` and `worldgen`; movement uses `simulated` and `mobility`.
The version is `v` followed by one to four lowercase letters, initially `va`. Every nonblank
text origin or generator name in an entry, footer or coverage root is compared with the bundle
root, including unknown words; well-formed versions are also compared. Row comparisons cover
known words and well-formed versions, including rows already set aside by the schema. Unknown
row words fail the schema alone. No level inherits a missing key from another.
`business_register.v1` carries none of the three keys (DAT-173).


The hash of a feed, `feed_sha256` in `manifest.contracts` (section 8), is the lowercase hexadecimal
SHA-256 of canonical UTF-8 JSON containing one object `{name, sha256}` for every table that the
contract names, sorted by `name`, with sorted keys and no insignificant white space. `sha256` is the
value of `tables` above: the hash of the whole table file as it lies in the bundle (DAT-09). The rule
is the same for every contract, so both files of `wages.v1` and all three of `business_register.v1`
are covered. `feed_manifest.json` and `coverage.json` are not in the hash
([decision 0220](decisions/0220-the-origin-marker-in-the-first-version-of-each-contract.md)
item 4).

### 3.2 Coverage declaration

`coverage.json` fields: `contract`, `reference_period`, `in_scope` (one sentence),
`exclusions` (list of `{code, description, estimated_share}` with `estimated_share` null when not
known), `exclusions_none_reason` (null unless `exclusions` is empty), `known_gaps` (list of
sentences), `months` (list of `{month, status}` with status `complete` or `incomplete`).
For a generated contract the root also states `origin`, `generator_name` and `generator_version`,
with the values of section 3.1. When coverage is checked without a manifest, its origin and
generator name are compared with the contract instead. The register coverage carries none.

### 3.3 Feed rules

| ID | Requirement | Conformance test |
|---|---|---|
| DAT-09 | A feed bundle holds `feed_manifest.json`, `coverage.json` and exactly the tables its contract names; every file's SHA-256 and row count match the bundle manifest. | Extra file, missing file, hash mismatch and row-count mismatch fixtures each fail. |
| DAT-10 | Conformance runs before any record enters the vault. One failed test stops the build. A row-level failure quarantines the row; a feed whose quarantined rows exceed 1% of any table fails (ASSUMPTION: a proposed acceptance threshold). Reports print rule names and row counts only, never record values or identifiers. | A failing fixture stops `./eii build-world`; a 2% placeholder fixture fails the feed; a log scan finds no `SYN-` token and no field value in the report. |
| DAT-11 | A field whose crossing class is `NEVER`, `LINK` or `QC` never appears as a column, or as a value, in any release table. | The loader check DAT-83 runs over every release; the release builder test also scans every string column for the identifier pattern of section 4, with no exception since [decision 0022](decisions/0022-real-register-companies-with-a-synthetic-world.md) retired `firm_list.firm_key`, and checks that a `registration_number` appears only in `register_company_list`, `pub_register_company` and `pub_register_snapshot` (DAT-83, DAT-140, DAT-164). |
| DAT-173 | Every generated feed states the three markers of section 3.1 at each level, and all nonblank text origins and generator names and well-formed versions at metadata levels agree with the bundle root; its origin and name agree with the contract. An absent, non-text, blank or malformed version in a manifest root or entry is `DAT-09 MANIFEST_INVALID`, and in coverage is `DAT-06 COVERAGE_INVALID`. Absent, non-text or blank Parquet marker values, a malformed footer version, non-UTF-8 metadata, or a header-only CSV produce `MARKER_MISSING`. Beside each of these refusals, and beside a header that lacks marker columns alone, one refusal of this requirement names the level where the marker is missing: `MARKER_MISSING_RECORD`, `_TABLE`, `_FILE`, `_BUNDLE` or `_COVERAGE`. A null record marker is `MARKER_BLANK`, once per bad row, which is quarantined; the named-adapter exception list is empty. A differing metadata marker, including an unknown origin or generator name, is `MARKER_DIFFERS`, once outside records. A differing known row marker is `MARKER_DIFFERS` once per differing row, including schema-rejected rows; unknown row words fail the schema alone. Row comparisons run before the quarantine threshold is checked. CSV blanks, unknown words and nonuniform column disagreements are refused at their rows without a second file refusal; a uniform known column value also supplies the CSV file marker. A marker on a register manifest, entry, footer or coverage is `MARKER_ON_PUBLIC`; a register marker column fails the existing header check. Missing generated columns fail the header, and unknown record words or malformed record values fail the schema. | Separate controls and plants remove, blank or change each key at each level; every generated contract and both wage files are covered. A planted null fails for an unknown adapter; the empty closed adapter list and a temporarily named invented adapter prove the exception. Inventory-based evidence preserves missing keys for the independent backend checker. |


## 4. Identifiers for synthetic entities

Pattern: `SYN-<kind>-<body>`. The body uses the Crockford base-32 alphabet
(`0123456789ABCDEFGHJKMNPQRSTVWXYZ`), contains at least two letters and no run of more than four
digits. These two constraints are an ASSUMPTION chosen so that no body can read as a real numeric
identifier.

| Kind | Entity | Body length | Example (illustrative) |
|---|---|---|---|
| `E` | Establishment | 6 | `SYN-E-7F3K2Q` |
| `L` | Legal entity (the registration) | 6 | `SYN-L-Q4W8NB` |
| `G` | Employer group | 6 | `SYN-G-H2MX7R` |
| `P` | Person | 8 | `SYN-P-K7Q2M9XD` |
| `F` | Salary file | 8 | `SYN-F-3ZT8KQ4W` |

No release holds a value of these forms. The firm list and its released `firm_key` are retired by
[decision 0022](decisions/0022-real-register-companies-with-a-synthetic-world.md); a register company is keyed in the release by the register's own registration
number, which is not a synthetic identifier (DAT-15, DAT-140).

| ID | Requirement | Conformance test |
|---|---|---|
| DAT-12 | Every synthetic identifier matches `^SYN-[ELGPF]-[0-9A-HJKMNP-TV-Z]{6,8}$` with the body length of its kind and the letter and digit-run constraints above. The register company's `registration_number` (section 6.1) is not a synthetic identifier: it is the register's own number, and it must equal a registration number of the business register's file read through `EII_REGISTER_FILE` or, for a company of the financial centre's public register, of that register's own file read through `EII_FC_REGISTER_FILE` ([decision 0022](decisions/0022-real-register-companies-with-a-synthetic-world.md) item 1). For the world feed the same slot may hold the row identity of [decision 0240](decisions/0240-the-companies-of-the-invented-world.md) item 2 for a commerce row without a usable number, compared letter for letter with the pinned public card table; it is no registration number and no text calls it one. The world feed is checked against that table in the checked bundle, and neither register file is opened for it. One registration number, or one row identity, stands at one establishment of a month ([decision 0240](decisions/0240-the-companies-of-the-invented-world.md) item 3). | Regex and constraint check over every identifier column of every feed except `registration_number`, which is checked against the two register files; the fixtures use an invented stand-in of each file, of the same shape: a company present only in the stand-in of the financial centre's file passes through `EII_FC_REGISTER_FILE`, and a `registration_number` absent from both stand-ins fails. For the world feed, every `registration_number` is compared exactly with the pinned public card table in the checked bundle, the row identities of the commerce register included, and neither register file is opened. Two establishments of one month with one registration number or row identity both fail with `REGISTRATION_REPEATED`; one company in two months passes. |
| DAT-13 | Collision rule: identifiers are generated from a seeded, collision-free sequence (a keyed permutation of a counter), never by random draw. Any duplicate within a kind fails the build. | Uniqueness check per kind; two builds from one seed produce identical identifiers. |
| DAT-14 | Companies carry no synthetic name: a register company keeps the name the register publishes ([decision 0022](decisions/0022-real-register-companies-with-a-synthetic-world.md) items 1 and 5). The synthetic names that remain, the display names of the fictional organisations of the seats (`app.organisation.display_name`) and the depot and branch labels of the case sample files (section 12.2), come from a visibly synthetic lexicon. A name whose normalised form (case-folded, diacritics and tatweel removed, spaces collapsed), with or without its visible `SYN` token, equals any real name in `pub_register_company`, `pub_place`, `pub_place_fsq`, `pub_poi_comm`, `gazetteer`, `pub_venue_visits` or `fdi_projects.company` fails the build ([decision 0016](decisions/0016-version-1-covers-the-whole-initiative.md) item 12, [decision 0019](decisions/0019-forecasts-estimates-scenarios-and-self-serve-sources.md) item 21, decision 0022 item 5, [decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 3). Synthetic persons are located to a base cell, never to a named building or an address point. | Collision test against all seven tables; a fixture name equal to a company of the invented stand-in register, a gazetteer entry, a venue, an investing company or a name of `pub_place_fsq`, with or without the token, fails. |
| DAT-15 | No synthetic identifier, in any contract, mimics a real registration, establishment or personal identifier: no all-digit synthetic identifier, and no run of exactly eight or eleven digits anywhere in the repository. The one real identifier a contract holds is the register company's `registration_number` (section 6.1). Its values exist only outside the repository, in the register file and its kept monthly snapshots ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 12), the vault, the release and the serving stores, and never in a brief, a fixture, a log, a ledger row, an egress record or a model request ([decision 0022](decisions/0022-real-register-companies-with-a-synthetic-world.md) item 8). The tests use an invented stand-in register whose numbers obey this rule. | The CI identifier-pattern scan and DAT-12; the invented stand-in register passes the scan. |

## 5. The wage-band scheme

The scheme is the twelve-band structure of the Qatar Open Data Portal dataset "Average Monthly Wage
(Q.R.) for Workers in Private Sector in Qatar" (CC BY, 2020 to 2025, retrieved 2026-11-11). That table
counts occupations by average monthly wage; this project applies the same boundaries to person-month
pay. That reuse is an ASSUMPTION: it keeps every band comparable with a published table.

| Band | Monthly amount (whole QAR) | Band | Monthly amount (whole QAR) |
|---|---|---|---|
| B01 | 1,000 or less | B07 | 25,000 to 29,999 |
| B02 | 1,001 to 4,999 | B08 | 30,000 to 34,999 |
| B03 | 5,000 to 9,999 | B09 | 35,000 to 39,999 |
| B04 | 10,000 to 14,999 | B10 | 40,000 to 44,999 |
| B05 | 15,000 to 19,999 | B11 | 45,000 to 49,999 |
| B06 | 20,000 to 24,999 | B12 | 50,000 and more (open top band) |

The published labels read "1000 Riyals", "1001 - 4999", "5000 - 9999", then steps of 5,000 up to
"45000 - 49999", and "50000 and More".

| ID | Requirement | Conformance test |
|---|---|---|
| DAT-16 | Bands B01 to B12 above are the only wage bands in the repository: release, tools, cards, assistant and public pay comparison. The published B01 is exactly QAR 1,000; this scheme extends it to "1,000 or less" so that net pay below the basic minimum still has a band (ASSUMPTION). | A test loads the band table from `contracts/` and fails if any other band boundary appears in code or release. |
| DAT-17 | An amount is rounded half-up to whole QAR before banding. Both measures (`net`, `basic`) use the same scheme and are never pooled. | Boundary fixtures: 4,999.49 is B02; 4,999.50 is B03; 50,000 is B12. |
| DAT-18 | Merging adjacent bands (fewer than five earners) yields a range `band_from`..`band_to` of existing bands; it never creates a new boundary. | Every `band_from` and `band_to` value in the release is one of B01..B12 or `ALL`. |

The statutory floor for synthetic basic pay is QAR 1,000 a month under Law No. 17 of 2020 (ILO news
release, retrieved 2026-11-11).

## 6. Source contracts

Each contract lives in `contracts/<name>/` as JSON Schema per table plus a semantics note. The tables
below are binding. "Public layout field" points to the public specification that a field mirrors.

### 6.1 `business_register.v1`

**Purpose.** Where activity is licensed: establishment identity, legal entity, employer group,
activity and registered location. Under [decision 0022](decisions/0022-real-register-companies-with-a-synthetic-world.md) the establishments are the real
companies of the public business register and of the financial centre's public register. The register
projection reads the two files through their own settings, `EII_REGISTER_FILE` and
`EII_FC_REGISTER_FILE`, in the lead's own shell. The world build takes a company's name, activity and
registered location, the register's published fields, only from the checked bundle bound to its pin and frame. Where the register publishes no activity, the feed says so and takes none from anywhere else ([decision 0245](decisions/0245-companies-whose-register-publishes-no-activity.md)). Only the employment, wage and
residence records attached to a company (sections 6.2 to 6.4) are generated, with the employee
count, size class and deployed share of staff derived from them (decision 0022 item 2). No other
attribute of a real company is generated ([05_SYNTHETIC_WORLD_AND_SIMULATION.md](05_SYNTHETIC_WORLD_AND_SIMULATION.md)
SYN-16): a field of this feed that the register does not publish for a company, such as
`registration_status`, `address_type` or `licence_status`, is taken only from the register files
where a register shows it, and is otherwise absent for that company. [Decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 12 settles
what decision 0022 left open (document 05 Q12 to Q14): the address type is the register's own where
a register file shows it and is otherwise null; a legal entity is a main registration with the
branches the register shows under it, otherwise one registration alone, and it is its own employer
group (`group_id` null); a company's opening and closing months are the register's own dates and,
once kept, its monthly snapshots (DAT-164); none of these is generated. Planted legal entities with
several establishments and planted groups of several legal entities exist only in the invented
stand-in register that the tests use, so that the join rule of DAT-01 and the dominance tests of
document 06 keep their planted cases. Each establishment carries the
company's registration number, which attaches the synthetic employment, wage and residence records
to it (decision 0022 item 2). Under [decision 0240](decisions/0240-the-companies-of-the-invented-world.md) the world build takes these companies from the checked register bundle and opens neither register file (item 1); each row is one establishment, one legal entity and one group (item 3).
**Reference period.** `as_of_date`: the snapshot date, the last day of its month. A feed holds one
snapshot for every month of its reference period (section 7.1).
**Coverage declaration.** In scope: establishments licensed in the commercial register, and the
companies of the financial centre's public register (decision 0022 item 1). The feed declares as
exclusions entities registered in neither (government entities, entities licensed by a free-zone
authority). ASSUMPTION: the simplest honest scope for a
commercial register; a real custodian states its own.

Table `legal_entity` (grain: one row per legal entity per `as_of_date`).

| Field | Type | Null | Meaning and allowed values | Crosses as |
|---|---|---|---|---|
| `as_of_date` | date | N | snapshot date | PROV |
| `legal_entity_id` | string | N | `SYN-L-…` | LINK |
| `group_id` | string | Y | `SYN-G-…`; null means the entity is its own group; null for every register company, because the register shows no group above a main registration ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 12); a non-null value exists only in the invented stand-in register of the tests | LINK |
| `registration_status` | string | Y | `active`, `suspended`, `cancelled`, the register's own status where a register file shows it for the company; null when no register file shows it; never generated ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 12); the register's word reaches the field only through the reviewed table of proposed [decision 0244](decisions/0244-what-the-register-shows-of-a-companys-state-dates-and-nationality.md) items 1 and 2, and a reviewed word without a value here gives null and is counted | QC |

Table `establishment` (grain: one row per establishment per `as_of_date`).

| Field | Type | Null | Meaning and allowed values | Crosses as |
|---|---|---|---|---|
| `as_of_date` | date | N | snapshot date | PROV |
| `establishment_id` | string | N | `SYN-E-…` | LINK |
| `legal_entity_id` | string | N | parent legal entity | LINK |
| `registration_number` | string | N | the register company's registration number, read with the register file through `EII_REGISTER_FILE`, or with the financial centre's file through `EII_FC_REGISTER_FILE`; it attaches the synthetic employment, wage and residence records to the real company (decision 0022 item 2); not a synthetic identifier, and never in the repository (DAT-12, DAT-15) For the world build it comes from the checked register bundle, and for a commerce row without a usable number it is the row identity of [decision 0240](decisions/0240-the-companies-of-the-invented-world.md) items 1 and 2. | LIST (as the key of `register_company_list`) |
| `trade_name` | string | N | the register company's name as the register publishes it (decision 0022 item 1); the release takes the name from `pub_register_company`, never from the vault | NEVER |
| `registered_cell` | cell | Y | base cell of the registered location that the register publishes; null when `address_status` is `unresolved` | GEO |
| `address_status` | string | N | `resolved`, `unresolved` `unresolved` with an empty cell where the register publishes no point, and where the point has no cell of the grid; the two cases are counted apart ([decision 0240](decisions/0240-the-companies-of-the-invented-world.md) item 4) | QC |
| `address_type` | string | Y | `own_premises`, `office_tower`, `shared_business_centre`, `unknown`, mapped by a reviewed table from what a register file shows for the company; null when no register file shows it; never generated ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 12) | QC |
| `licence_status` | string | Y | `active`, `suspended`, `cancelled`, the register's own status where a register file shows it for the company; null when no register file shows it; never generated ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 12); the register's word reaches the field only through the reviewed table of proposed [decision 0244](decisions/0244-what-the-register-shows-of-a-companys-state-dates-and-nationality.md) items 1 and 2, and a reviewed word without a value here gives null and is counted | AGG |
| `licence_valid_from` | date | Y | null when not recorded; the register's own licence issue date; empty for the financial centre, which publishes none (proposed [decision 0244](decisions/0244-what-the-register-shows-of-a-companys-state-dates-and-nationality.md) item 4) | NEVER |
| `licence_valid_to` | date | Y | null when open-ended; the register's own licence expiry date; for the financial centre an empty date means "not published" and never "open-ended" (proposed [decision 0244](decisions/0244-what-the-register-shows-of-a-companys-state-dates-and-nationality.md) item 4) | NEVER |
| `establishment_nationality` | string | Y | the register's establishment nationality, a company attribute (decision 0022 item 6); null when the register shows none; the register's word reaches the field only through the reviewed table, and an unsettled word gives null, is counted and keeps the month unfinished (proposed [decision 0244](decisions/0244-what-the-register-shows-of-a-companys-state-dates-and-nationality.md) items 1 and 6) | DIM, only as a dimension that document 06 releases |

Table `establishment_activity` (grain: one row per establishment, activity and `as_of_date`).

| Field | Type | Null | Meaning and allowed values | Crosses as |
|---|---|---|---|---|
| `as_of_date` | date | N | snapshot date | PROV |
| `establishment_id` | string | N | establishment | LINK |
| `activity_code` | string | Y | commerce activity code as published (7-digit commerce code or 6-digit legacy); null when only text exists | DIM, after mapping to an `activity_class` node |
| `activity_text` | string | Y | activity as registered, free text | NEVER |
| `is_primary` | bool | N | exactly one primary row per establishment | AGG |
| `activity_basis` | string | Y | `register` or `not_published`: whether the register publishes the activity ([decision 0245](decisions/0245-companies-whose-register-publishes-no-activity.md) items 1 to 4); null only when it is null in every row, and such a feed is read under the older rule ([decision 0339](decisions/0339-a-register-feed-from-before-the-activity-mark-stays-valid.md)) | NEVER |

The May 2025 active licence-activity extract holds 249,622 activities across 4,755 codes (master
design section 9): 84.6% of the count (211,277; 2,035 codes) is under 7-digit codes whose first
four digits are an ISIC class, 4.5% (11,276; 1,363 codes) under other 7-digit codes, 10.8%
(26,844; 1,336 codes) under 6-digit legacy codes, and 0.1% (225) under 13 five-digit codes
(169) and 8 eight-digit codes (56). The four groups sum to the total. Of the legacy codes, 138
(3,163 activities) have a misleading class-like prefix. Every 7-digit commerce code mapping
requires a valid four-digit ISIC class, a meaning check and recorded human approval; a 6-digit
legacy code is never mapped by prefix.

| ID | Requirement | Conformance test |
|---|---|---|
| DAT-20 | Every `establishment.legal_entity_id` exists in `legal_entity` for the same `as_of_date`, and every non-null `group_id` names at least one legal entity. | Referential-integrity check. |
| DAT-21 | `activity_code` and `activity_text` are not both null. Under [decision 0245](decisions/0245-companies-whose-register-publishes-no-activity.md) item 4 both may be null only in a row marked `not_published`. A feed marks all of its activity rows or none ([decision 0339](decisions/0339-a-register-feed-from-before-the-activity-mark-stays-valid.md)). | Row-level check; failing rows are quarantined and counted. A feed with some marks is refused as `ACTIVITY_BASIS_MISSING`. |
| DAT-22 | Activity codes reach the spine only through the reviewed `activity_map` (DAT-03); a 6-digit legacy code without a reviewed row maps to the `UNMAPPABLE` node. | A fixture with code 561000 must not land under any restaurant class. |
| DAT-23 | Exactly one `is_primary = true` row per establishment and `as_of_date`. A `not_published` row is that primary row and the only row of its establishment ([decision 0245](decisions/0245-companies-whose-register-publishes-no-activity.md) item 4). | Count check. |
| DAT-24 | Quality: at least 98% of active establishments have `address_status = resolved`; an establishment whose `licence_status` is null, because no register file shows a status for it, counts as active here, so the null of [decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 12 never shrinks the base. The activity distribution is the recomputed four-group split above: 84.6% / 4.5% / 10.8% / 0.1%, including 138 legacy codes with misleading class-like prefixes. Every 7-digit commerce code mapping requires a valid four-digit ISIC class and recorded human approval. Six-digit legacy codes are never mapped by prefix, because 561000 is spare-parts trade, not restaurants (master design section 9). Thresholds here and in DAT-34, DAT-47, DAT-54 and DAT-64 are proposed acceptance thresholds (ASSUMPTION). | Bucket counts, all four groups, their displayed percentages and their sum match the master design; prefix-mapping fixtures, including 561000, fail; a mapping without human approval fails. |

### 6.2 `employment.v1`

**Purpose.** Who works where: person-to-establishment spells, occupation, employer sector and
whether the job is deployed away from the registered address. It sizes employers and gives
occupation groups.
**Reference period.** `reference_month`: the month the snapshot describes (state at month end). A
feed holds every month of its reference period (section 7.1).
**Coverage declaration.** In scope: employment relationships the custodian records. The feed declares
the employer sectors it holds. Persons whose sector is outside covered private-sector work are
"not measured" for pay (master design section 8). Under [decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 12 the synthetic feed
holds the employment of private-sector individuals only, the confirmed source: no spell of another
employer sector is generated, and the feed declares every other sector as an exclusion. A spell
names its employer and no worksite; the place of work of a job stands in the table of
[decision 0307](decisions/0307-the-place-of-work-of-a-job-and-month.md), and the first world makes no modelled place.

Table `employment_spell` (grain: one row per person, establishment and spell, valid in the month).

| Field | Type | Null | Meaning and allowed values | Crosses as |
|---|---|---|---|---|
| `reference_month` | month | N | reference month | PROV |
| `person_id` | string | N | `SYN-P-…` | LINK |
| `establishment_id` | string | N | `SYN-E-…` | LINK |
| `spell_start` | date | N | start of the spell | LINK |
| `spell_end` | date | Y | null while the spell is open | LINK |
| `occupation_text` | string | Y | job title as recorded, free text | NEVER |
| `occupation_code` | string | Y | ISCO-08 unit group if recorded; null when only text exists | DIM, as ISCO-08 major group after mapping |
| `employer_sector` | string | N | `private`, `government_department`, `government_company`, `mixed`, `diplomatic`, `non_profit`, `domestic`; the synthetic feed holds `private` only, and any other value in it fails conformance ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 12); the full list stays for a real custodian's feed | AGG (sets the coverage class) |
| `worksite_basis` | string | N | `registered_address`, `deployed_elsewhere`, `unknown`; a flag only, never a worksite location ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 12); whether the real records carry the flag is confirmed with the custodian, and if they do not, the synthetic feed holds `unknown` only | AGG (`deployed_elsewhere_count`) |
| `gender` | string | Y | real-record format; drawn from the owner’s gender mix by occupation group and activity, null while that table is absent; release coverage reports "not drawn" (decision 0037; DAT-170) | DIM, only under document 06; never a joining key |
| `nationality_group` | string | N | the worker's nationality group, coded as the real records code it (decision 0022 item 2); its closed list comes from the checked mix of the calibration set and is not committed ([decision 0241](decisions/0241-what-the-world-build-may-read-of-the-owners-calibration-set.md) items 3, 4 and 6) | DIM, only as a dimension that document 06 releases |
| `origin` | string | Y | `synthetic`; null only for a named adapter of DAT-173 | PROV |
| `generator_name` | string | Y | `worldgen`; null only for a named adapter of DAT-173 | PROV |
| `generator_version` | string | Y | `v` and one to four lowercase letters; initially `va`; null only for a named adapter of DAT-173 | PROV |

There is no sex, age or person-name field on the worker records, and no sex, gender or age field on residence or company records. Employment gender is permitted only by decision 0037 (DAT-141, DAT-170). Movement aggregates retain their separate exception ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 16), and they are not these tables.
The one nationality field of this contract is `nationality_group`, in the format of the real records
(decision 0022 item 2; rule 10 of AGENTS.md); the other field of decision 0022 item 6 is
`establishment_nationality` of `business_register.v1` (section 6.1; DAT-141). The closed list of `nationality_group` is that of [decision 0241](decisions/0241-what-the-world-build-may-read-of-the-owners-calibration-set.md) item 6. Movement aggregates
use the same group names and one more group, `international_visitors`, and only on the split tables of
DAT-169.
The sector list follows the public Labour Force Survey categories cited in the claims research.

| ID | Requirement | Conformance test |
|---|---|---|
| DAT-30 | `establishment_id` exists in the register snapshot of the same month. | Referential-integrity check. |
| DAT-31 | Occupation reaches the release only as an ISCO-08 major group through the reviewed `occupation_map`, or as `unmapped` (DAT-03). | A fixture title absent from the map appears only under `unmapped`. |
| DAT-32 | `spell_end` is null or not earlier than `spell_start`; overlapping spells of one person at one establishment are merged before linkage. | Fixture with reversed dates fails; overlapping fixture yields one spell. |
| DAT-33 | A deployed job counts at a place of work only where a source of its own supports that place for that month. Otherwise it counts only in `deployed_elsewhere_count` at the registered unit. No worksite column stands in `employment_spell`; the place stands in the table of [decision 0307](decisions/0307-the-place-of-work-of-a-job-and-month.md). | Fixture contractor: zero earners placed at any cell other than its registered cell; a planted worksite column in `employment_spell`, and a planted spell with an employer sector other than `private` in the synthetic feed, each fail. |
| DAT-34 | Quality: at most 5% of active spells have both occupation fields null. | Share check. |

### 6.3 `wages.v1`

**Purpose.** What covered jobs pay, basic and net, by month.
**Model.** The layout mirrors the public "Wage Protection System File Format Specifications" of the
Salary Information File (a header of employer fields and one record per worker per file; CSV per
RFC 4180), retrieved 2026-11-11 from a Qatari bank's published copy. The ILO's November 2025 regional
report describes the same file content. This contract keeps the pay fields and drops every bank field,
every payer field, worker names, notes and the reserved fields.
**Reference period.** `salary_month` (the public layout's "Salary Year and Month").
**Coverage declaration.** In scope: payrolls of employers under the wage protection system. The
exclusions the ILO lists are declared with these codes: `government_entities`, `oil_and_derivatives`,
`armed_forces_police`, `financial_centre_employers`, `casual_workers`, `domestic_workers`,
`employer_family_members`, `agriculture`. Each month is marked `complete` or `incomplete`.

Table `salary_file` (grain: one row per employer establishment per file).

| Field | Type | Null | Meaning and allowed values | Public layout field | Crosses as |
|---|---|---|---|---|---|
| `file_id` | string | N | `SYN-F-…` | (file name) | LINK |
| `employer_establishment_id` | string | N | `SYN-E-…` | Employer establishment identifier | LINK |
| `salary_month` | month | N | reference month | Salary Year and Month | PROV |
| `file_created_at` | timestamp | N | provenance only | File Creation Date and Time | PROV |
| `total_salaries` | decimal(18,2) | N | stated total, QAR | Total Salaries | QC |
| `record_count` | int | N | stated number of records | Number of Records | QC |
| `sif_version` | string | N | missing source value normalised to `0` by the adapter, as the public layout states; the normalisation is counted in conformance output | SIF Version | QC |
| `origin` | string | Y | `synthetic`; null only for a named adapter of DAT-173 | — | PROV |
| `generator_name` | string | Y | `worldgen`; null only for a named adapter of DAT-173 | — | PROV |
| `generator_version` | string | Y | `v` and one to four lowercase letters; initially `va`; null only for a named adapter of DAT-173 | — | PROV |

Table `salary_record` (grain: one row per person per file).

| Field | Type | Null | Meaning and allowed values | Public layout field | Crosses as |
|---|---|---|---|---|---|
| `file_id` | string | N | parent file | (file) | LINK |
| `record_sequence` | int | N | unique within the file | Record Sequence | QC |
| `person_id` | string | N | `SYN-P-…`, replaces the personal or visa number | Employee identity or visa number | LINK |
| `payment_frequency` | string | N | `M` monthly, `B` bi-weekly | Salary Frequency | QC |
| `working_days` | int | N | 0 to 99; 0 means leave all month | Number of Working days | AGG (eligibility) |
| `net_salary` | decimal(18,2) | N | amount paid for the month, QAR | Net Salary | AGG |
| `basic_salary` | decimal(18,2) | N | contractual monthly basic, QAR, greater than 0 | Basic Salary | AGG |
| `extra_hours` | decimal(5,2) | N | overtime hours, up to 999.99 | Extra hours | NEVER |
| `extra_income` | decimal(18,2) | N | additions, QAR | Extra income | NEVER |
| `deductions` | decimal(18,2) | N | deductions, QAR | Deductions | NEVER |
| `payment_type` | string | N | `normal`, `settlement`, `partial`, `delayed`, `final_settlement`; a missing source value is normalised to `normal` by the adapter and counted in conformance output | Payment Type | QC |
| `housing_allowance` | decimal(18,2) | Y | not validated at source | Housing Allowance | NEVER |
| `food_allowance` | decimal(18,2) | Y | not validated at source | Food Allowance | NEVER |
| `transport_allowance` | decimal(18,2) | Y | not validated at source | Transportation Allowance | NEVER |
| `overtime_allowance` | decimal(18,2) | Y | not validated at source | Over Time Allowance | NEVER |
| `deduction_reason_code` | string | Y | `01`, `02`, `03`, `04`, `99`; required when `deductions` is not 0 | Deduction Reason Code | NEVER |
| `origin` | string | Y | `synthetic`; null only for a named adapter of DAT-173 | — | PROV |
| `generator_name` | string | Y | `worldgen`; null only for a named adapter of DAT-173 | — | PROV |
| `generator_version` | string | Y | `v` and one to four lowercase letters; initially `va`; null only for a named adapter of DAT-173 | — | PROV |

Excluded on purpose: worker name, worker bank, worker account, payer establishment, payer personal
identifier, payer bank, payer account, notes, the two reserved fields. The public layout's
"DECIMAL(X,Y)" counts X digits before the point, so its "Decimal (3,2)" equals SQL decimal(5,2);
types in this document use SQL meaning.

**Eligible person-month (the wage primitive).** A person-month within one employer group enters
earner counts, bands and wage bill only when: every record has the adapter-normalised `normal`
payment type; the working days sum to at least `min_full_month_days` (a `rules_version` parameter, proposed 20,
ASSUMPTION); and the net sum is greater than zero. Measure `net` is the sum of `net_salary` over the
month's records; measure `basic` is the `basic_salary` of the latest record that month (it is a
monthly rate). Ineligible person-months are counted in `irregular_count`, never as zero pay
(ASSUMPTION: avoids arrears and partial months distorting monthly pay).

| ID | Requirement | Conformance test |
|---|---|---|
| DAT-40 | No bank, account, payer, name, notes or reserved field exists in any `wages.v1` table. | Schema check against an explicit deny-list. |
| DAT-41 | `record_count` equals the number of `salary_record` rows of the file. | Count check per file. |
| DAT-42 | One record per person per file (as the public layout requires). | Uniqueness of (`file_id`, `person_id`). |
| DAT-43 | `basic_salary > 0`; `deduction_reason_code` present whenever `deductions <> 0`. Before these row checks, the adapter normalises missing `sif_version` to `0` and missing `payment_type` to `normal`, writes both as non-null and records each normalisation count in conformance output. | Row checks; failures quarantined and counted; fixtures with missing source values prove non-null normalised output and an explicit normalisation count. |
| DAT-44 | Bi-weekly records are combined into the month before any statistic; the band applies to the month total. | Fixture: two bi-weekly records of QAR 2,600 band as B03, not B02. |
| DAT-45 | A month marked `incomplete` in the coverage declaration is excluded from every release window. | Fixture with an incomplete latest month: no release period includes it. |
| DAT-46 | Every `employer_establishment_id` exists in the register for the same month (DAT-01 governs joins). | Referential-integrity check. |
| DAT-47 | Quality: `total_salaries` is within QAR 1 of the sum of `net_salary`; under 1% of full-month records have `basic_salary` below QAR 1,000, each counted and reported. | Per-file and share checks. |

### 6.4 `residence.v1`

**Purpose.** Where covered earners live, reduced to a base cell and a housing class before the feed
is written. The address itself is never in the contract.
**Reference period.** `as_of_date`: snapshot at the last day of its month. A feed holds one snapshot
for every month of its reference period (section 7.1).
**Coverage declaration.** In scope: persons with a registered address. Declared gaps: addresses not
updated after a move (staleness), and labour-accommodation addresses arranged by employers.

Table `residence` (grain: one row per person per `as_of_date`).

| Field | Type | Null | Meaning and allowed values | Crosses as |
|---|---|---|---|---|
| `as_of_date` | date | N | snapshot date | PROV |
| `person_id` | string | N | `SYN-P-…` | LINK |
| `residence_cell` | cell | Y | base cell; null when `cell_status` is `unresolved` | GEO |
| `cell_status` | string | N | `resolved`, `unresolved` | QC |
| `housing_class` | string | N | `family_housing`, `labour_accommodation`, `institution`, `unknown` | DIM |
| `address_updated_on` | date | Y | last address update; null when not recorded | QC |
| `origin` | string | Y | `synthetic`; null only for a named adapter of DAT-173 | PROV |
| `generator_name` | string | Y | `worldgen`; null only for a named adapter of DAT-173 | PROV |
| `generator_version` | string | Y | `v` and one to four lowercase letters; initially `va`; null only for a named adapter of DAT-173 | PROV |

| ID | Requirement | Conformance test |
|---|---|---|
| DAT-50 | No field holds an address, street, building, unit or coordinate; location exists only as `residence_cell`. | Schema deny-list check. |
| DAT-51 | Every non-null `residence_cell` is a base cell selected under section 1.1 and is present in `grid_cell`. | Every non-null value joins `grid_cell`. |
| DAT-52 | One row per person per `as_of_date`. | Uniqueness check. |
| DAT-53 | Residents with `unresolved` cells are counted in the coverage report and never placed in a cell. | Fixture: unresolved residents absent from every unit. |
| DAT-54 | Quality: at least 97% of rows `resolved`; `unknown` housing class under 2%. The generator's `unknown` share is the manifest entry `pop.residence_not_measured`, whose default is the lowest value of its own sweep, so a feed built at the default conforms here ([decision 0050](decisions/0050-the-homes-of-the-generated-workers.md) item 1); a sweep run at a value at or above this threshold is refused and recorded as refused, and this threshold moves only through a decision record, never to pass a run. | Share checks. |

### 6.5 `mobility.v1`

**Purpose.** How many people are present, by place and time, as aggregates only. The tables are
shaped like telecom footfall products: panel device counts with an expansion factor, by fixed cell
and hour. The feed's time block is one clock hour. There are no trajectories, no device identifiers
and no per-place counts. The mobility simulator writes this feed (master design section 8); no
operator is contacted.
**Reference period.** `observation_start` and `observation_end` (dates) on every row.
**Coverage declaration.** In scope: devices of one simulated operator panel. Declared gaps: devices
are not people; expansion carries panel bias; visitors without a local subscription are modelled, not
observed.

Table `presence_hourly` (grain: base cell × day type × summer switch × hour × segment).

| Field | Type | Null | Meaning and allowed values | Crosses as |
|---|---|---|---|---|
| `observation_start`, `observation_end` | date | N | window the feed summarises | PROV |
| `cell` | cell | N | base cell | GEO |
| `day_type` | string | N | `weekday`, `friday`, `saturday`, `national_day`, `ramadan_day`, `match_day` | DIM |
| `summer` | bool | N | true for the summer season of document 05; true only with `weekday`, `friday` or `saturday` | DIM |
| `hour` | int | N | 0 to 23, local time | DIM |
| `segment` | string | N | `resident`, `worker`, `visitor` | DIM |
| `panel_devices` | int | N | distinct panel devices; at least the active parameter set minimum, 20 under set A and 30 under set B | QC |
| `expansion_factor` | decimal(9,4) | N | panel-to-population factor | QC |
| `expanded_presence` | decimal(14,2) | N | expanded average presence | AGG (to `presence_count`) |
| `origin` | string | Y | `simulated`; null only for a named adapter of DAT-173 | PROV |
| `generator_name` | string | Y | `mobility`; null only for a named adapter of DAT-173 | PROV |
| `generator_version` | string | Y | `v` and one to four lowercase letters; initially `va`; null only for a named adapter of DAT-173 | PROV |

`weekday` is Sunday to Thursday. `national_day`, `ramadan_day` and `match_day` are the three
simulated event day types of [decision 0016](decisions/0016-version-1-covers-the-whole-initiative.md)
(National Day, a day in Ramadan and a major match at a stadium), each with its own hour-by-hour
profile ([05_SYNTHETIC_WORLD_AND_SIMULATION.md](05_SYNTHETIC_WORLD_AND_SIMULATION.md)). Ramadan is
this one day type; it is no longer a season.

Table `od_hourly` (grain: origin × destination × day type × summer switch × hour). Same period, day
type, summer, hour, `panel_devices` and `expansion_factor` fields, plus `origin_cell` and
`destination_cell` (cell, N, H3 resolution 7, ASSUMPTION: coarse enough for flows) and
`expanded_trips` (decimal(14,2), N, AGG to `flow_hourly`).

Tables `presence_split_hourly` and `od_split_hourly` (DAT-169). Each holds the one-way splits of one cell of `presence_hourly` or of `od_hourly`. A presence-split row keeps the area and time keys, excluding `segment`; an OD-split row keeps the origin, destination and time keys. Each row adds `split_kind` (`age_band`, `gender` or `nationality_group`), `split_value` (a value of that kind's closed list or `other`), `count` and `panel_devices` (the panel basis of that value, kept when it is below the count tables' active parameter set minimum, 20 under set A and 30 under set B, DAT-60, DAT-169). The presence split counts everyone present in the cell, the three segments together: presence is aggregated across segments before each one-way split, and its `count` is on the expanded basis of `expanded_presence`. The age rows of one cell cover every visitor of the cell, everyone present in it, the three segments together. For `od_split_hourly` the count is the person trips of the origin-destination cell in that value, on the basis of `expanded_trips` of `od_hourly` (the feed's expanded trips before any conversion to vehicles); only the presence split counts people present. Neither table carries a person, device or trip identifier (DAT-61). No two kinds are crossed, and neither is crossed with `segment`.

The following columns also end each row of `od_hourly`, `presence_split_hourly` and
`od_split_hourly`; they are provenance, never split dimensions or joining keys.

| Field | Type | Null | Meaning and allowed values | Crosses as |
|---|---|---|---|---|
| `origin` | string | Y | `simulated`; null only for a named adapter of DAT-173 | PROV |
| `generator_name` | string | Y | `mobility`; null only for a named adapter of DAT-173 | PROV |
| `generator_version` | string | Y | `v` and one to four lowercase letters; initially `va`; null only for a named adapter of DAT-173 | PROV |

The feed has no speed table. Road traffic is computed in the release build from released hourly
flows (`traffic_hourly`, DAT-139), never from an untreated feed row. The optional live traffic
provider of [decision 0019](decisions/0019-forecasts-estimates-scenarios-and-self-serve-sources.md)
item 17 is not a feed and adds no table (DAT-163).

| ID | Requirement | Conformance test |
|---|---|---|
| DAT-60 | No row of the count tables `presence_hourly` and `od_hourly` has `panel_devices` below the minimum of the active parameter set, 20 under set A and 30 under set B ([decision 0026](decisions/0026-public-sources-used-in-full-locally.md)). The simulator omits rows of these two count tables under that minimum before conformance ([05_SYNTHETIC_WORLD_AND_SIMULATION.md](05_SYNTHETIC_WORLD_AND_SIMULATION.md) SYN-57). | Minimum check over both count tables using the active parameter set; planted rows below 20 under set A or below 30 under set B fail. |
| DAT-61 | No table has a device, person, trip or sequence identifier, and no table is finer than one hour. No table carries a trip purpose: the movement records are not known to hold one, so none is generated ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 12). | Schema deny-list and grain check; a planted purpose column in `od_hourly` or `flow_hourly` fails. |
| DAT-62 | `presence_hourly` and `od_hourly` cells are valid H3 cells of the stated resolution inside the Qatar frame. | Join to `grid_cell` or its resolution-7 parents. |
| DAT-63 | `expanded_presence` and `expanded_trips` cross only as the treated, rounded estimates of `presence_count`, with their low and high bounds, and of `flow_hourly` (DAT-138, DAT-139, PRV-59); this replaces the unitless scores of the earlier pack ([decision 0016](decisions/0016-version-1-covers-the-whole-initiative.md) item 7). `panel_devices` and `expansion_factor` never cross. A feed split count crosses only as the treated, rounded `count` of `presence_split` or `flow_split`, and the split rows' `panel_devices` never cross (DAT-169). | No release column holds an untreated feed value under any name; `panel_devices` and `expansion_factor` occur in no release table; every released estimate and bound is a treated value; a split row's `panel_devices` in a release table fails, and an untreated split count in a release fails. |
| DAT-64 | Quality: `expansion_factor` is at least 1; `summer` is true only with `weekday`, `friday` or `saturday`. | Range and combination checks. |

## 7. The release contract

### 7.1 Rules

| ID | Requirement | Conformance test |
|---|---|---|
| DAT-70 | A `protected` release holds exactly the Parquet tables listed in section 7.2, one file each, at `data/releases/<release_id>/tables/<table>.parquet`. A `public_only` release holds only the listed Frame, Public, Graph, Lineage and applicable Control tables; it contains no Protected or Simulated table and no table that section 7.2 names as written by `privacy`, whatever its class: `release_unit`, `unit_member`, `rules_version`, `suppression_reason` and `survival_report`. The Public table `access_score_grid` is held by both kinds once the registry entry of its grid names it, and by neither before (DAT-154). The four Public tables of decision 0019 are held by both kinds once built (DAT-157). `release_manifest` is excluded from both kinds because the loader materialises it. | Directory listing equals the manifest table list for each release kind; a Protected or Simulated table in `public_only`, each of `release_unit`, `unit_member`, `rules_version`, `suppression_reason` and `survival_report` in `public_only`, and a `release_manifest.parquet` fixture fail; each of those five absent from `protected` fails; an `access_score_grid` held by one kind and not the other from the same registry, or held while the registry entry of `worldpop_qat_2020` does not name it, fails. |
| DAT-71 | Protected tables hold additive primitives only: the count and wage-bill columns named in 7.3, beside their key columns and, in `month_change`, its `status` and its one fixed-composition index, `stayer_wage_index` (PRV-55). No other index and no mean, median, quantile, share, minimum or maximum column exists in them. `register_company_list` is the one Protected table keyed by company rather than by release unit: it holds only the columns 7.3 names for it, one `employee_count` per register company, and no wage, wage bill or other count (DAT-140, [decision 0022](decisions/0022-real-register-companies-with-a-synthetic-world.md)). | Column allowlist per protected table; a wage, wage-bill, pay-band or other count column planted in `register_company_list`, and a stayer wage bill column planted in `month_change`, fail. |
| DAT-72 | Every row of a protected table other than `register_company_list`, which is keyed by registration number (DAT-140), of `presence_count`, of `flow_hourly` and of `access_score` references a `release_unit` whose `status` is `published`; withheld units carry no rows. | Referential and status check. |
| DAT-73 | A whole-cell release unit is one base grid cell or a union of whole base cells inside one root; each root is the intersection of one resolution-7 parent with one municipality. The only cross-root unions are a remainder made from failed roots of one municipality, the terminal `ha_home` unit made from every `op_res_quartile` whole-cell unit and remainder of one municipality, and the municipality unit of `rp_all_money`, `rp_all_quartile`, `wp_all_money` or `wp_all_quartile` made from every whole-cell unit and remainder of that partition in one municipality, which lies above that partition's units and holds exact sums of its published units' treated leaves, apart from the two unreleased stayer wage bills behind its stayer index (PRV-13, PRV-16, PRV-55). Each contributor universe has one parent-linked partition family: a coarser partition is made only by merging units of the finer one, and independent merges never cross. Closure and exact sums are required only within one additive family; cross-family routes are checked by the consistency audit of PRV-71 and are not required to be equal. Complement tests run across tables, dimensions and the months of the window. Cross-month fixtures and the mover case are part of version 1 for the months of the one window ([decision 0016](decisions/0016-version-1-covers-the-whole-initiative.md) item 10); a second protected window is not. In every `./eii build-release`, closure is proved, for every month of the window, by exhaustive structural checks for candidate A, candidate B and again for the selected export. After each proof, at least 10,000 seeded fuzz pairs run for that candidate or selected export. | `unit_member` proves exact coverage within each partition by the units that cover the frame and containment or disjointness across every partition and breakdown dimension of one contributor universe; in each of the four pay partitions every municipality has exactly one municipality unit whose members are exactly the union of that partition's units in its municipality, and a planted municipality unit that is not that union, or a planted unit of that partition that lies in no municipality unit, fails; exhaustive checks enumerate every treated leaf, supported derivation, within-family route and finite `make_area` input required by PRV-111, check sums only within each family, and send every cross-family route pair to PRV-71 without asserting equality. The custodian build report records at least 10,000 pairs for candidate A, at least 10,000 for candidate B and a repeated run of at least 10,000 for the selected export; the exported closure report carries only the selected-export proof and repeated run. A mutation after candidate validation fails the selected-export gate. No version 1 fixture contains a second protected window; the cross-month fixtures include a mover between two units across one pair of adjacent months. |
| DAT-74 | Public tables never share a row, unit or column with a protected table; Public figures stay on their official geographies. A Public figure reaches a drawn area only as an apportioned, Inferred fact computed at run time (DAT-147), never as a stored row; a row of a Public split table never reaches one, except that whole cells of `pub_pop_agesex_grid` may be summed over an area, which is not an apportionment (DAT-141). | No public table has `unit_id`; no protected table has `zone_code`; apportioning fixtures run under DAT-147. |
| DAT-75 | Every table has a declared primary key with no null key parts; total rows use the literal `ALL` for bands and for a `breakdown_key` without a breakdown, and `all` for `housing_class` and for the total of any other category dimension, never null. | Key uniqueness and not-null check on both engines. |
| DAT-76 | Situation keys are exactly `weekday_lunch`, `weekday_evening`, `friday_evening`, `ramadan_iftar`. They select hours of the hourly Simulated tables through `situation_windows`; `ramadan_iftar` uses the day type `ramadan_day` and only `summer = false`. In every Simulated table, rows with `summer = true` use only the day types `weekday`, `friday` and `saturday` (ASSUMPTION: the three event day types are released with `summer = false` only). | Enumeration check on the rule value and on the simulated tables; a `summer = true` row with an event day type fails. |

**Situation windows (ASSUMPTION, stored in `rules_version` so they change without code).** The
four dial situations select hours of the hourly Simulated tables. The shared rule
`situation_windows` has unit `canonical_json` and this exact value:
`{"friday_evening":{"day_type":"friday","hours":[19,20,21],"summer_values":[false,true]},"ramadan_iftar":{"day_type":"ramadan_day","hours":[17,18,19],"summer_values":[false]},"weekday_evening":{"day_type":"weekday","hours":[19,20,21],"summer_values":[false,true]},"weekday_lunch":{"day_type":"weekday","hours":[12,13],"summer_values":[false,true]}}`.
Hours are inclusive. The rule value names each situation's day type, hours and allowed `summer`
values without another configuration. The hour windows are those of the earlier pack; the value no
longer maps a season, because Ramadan is now the day type `ramadan_day` and the summer switch is a
column of the Simulated tables. `weekday` means Sunday to Thursday, the working week the simulator
assumes ([05_SYNTHETIC_WORLD_AND_SIMULATION.md](05_SYNTHETIC_WORLD_AND_SIMULATION.md)).

**Periods.** Protected tables carry one month, `YYYY-MM`, as `period`: a month of the one protected
window that a version 1 release exports. The window's span, `YYYY-MM/YYYY-MM` from its first to its
last month, is the protected `period`: the manifest records it as `window_period`, and it is the
`period` of `window_key` ([decision 0016](decisions/0016-version-1-covers-the-whole-initiative.md)
item 10, DAT-136).
`month_change` names two adjacent months, `YYYY-MM/YYYY-MM`. Each monthly row holds the primitives
of its own month, which stay additive across units of their own additive family; a figure over
several months is computed by `eii_core.calc` from the monthly rows of one family (ASSUMPTION). A
version 1 release holds no second protected window. Simulated tables carry no period column: they
describe typical days of the `mobility.v1` observation window, and a Simulated fact's `period` is
that window, `YYYY-MM-DD/YYYY-MM-DD`. Public tables keep the source period: `YYYY`, `YYYY-MM`,
`YYYY-Qn`, `YYYY-YYYY` for a school year, `YYYY/YYYY` for a change between two years, or, in
`fdi_projects`, the announcement date at the precision the page gives.

### 7.2 Table catalogue

Writers are modules of `custodian/`; readers are modules of `product/` (`store` loads every table).

The four Atlas dictionary keys list `member_sha256` to identify the plain file
supplying the dictionary: its hash is constant for that source version and grain,
and the dictionary code remains unique, as specified under
**Gravity and Atlas columns and source chain (S2-T25)** and decision 0152 item 5.

| Table | Class | Grain | Key | Written by | Read by (tools) |
|---|---|---|---|---|---|
| `grid_cell` | Frame | base cell | `cell` | `publicdata` | `make_area`, `area_evidence`, `compare_areas` |
| `release_unit` | Frame | unit | `unit_id` | `privacy` | `make_area`, `area_evidence`, `compare_areas` |
| `unit_member` | Frame | unit × cell | `unit_id`, `cell` | `privacy` | `make_area` |
| `zone` | Frame (Public geometry) | zone | `zone_code` | `publicdata` | `area_evidence`, `sector_facts`, `stage`, `resolve` |
| `district` | Frame (Public geometry) | district | `district_key` | `publicdata` | `resolve`, `area_evidence`, `stage` |
| `municipality` | Frame (Public geometry) | municipality | `municipality_code` | `publicdata` | `area_evidence`, `sector_facts`, `make_area`, `resolve` |
| `gazetteer` | Frame (Public) | named place | `place_key` | `publicdata` | `resolve`, `make_area` |
| `road_link` | Frame (Public geometry) | road link | `link_id` | `publicdata` | `make_area`; traffic layer |
| `resident_pay` | Protected | unit × period × measure × housing class × band range | `unit_id`, `period`, `measure`, `housing_class`, `band_from`, `band_to` | `privacy` | `area_evidence`, `compare_areas` |
| `worker_pay` | Protected | unit × period × measure × band range | `unit_id`, `period`, `measure`, `band_from` | `privacy` | `area_evidence`, `compare_areas` |
| `home_area_share` | Protected | work unit × home unit × period | `work_unit_id`, `home_unit_id`, `period` | `privacy` | `area_evidence` |
| `outlet_register` | Protected | unit × period × activity class × size band | `unit_id`, `period`, `activity_node_id`, `size_band` | `privacy` | `area_evidence` |
| `occupation_pay` | Protected | unit × period × measure × basis × group × band range | `unit_id`, `period`, `measure`, `basis`, `occupation_group`, `band_from` | `privacy` | `pay_benchmark` |
| `register_company_list` | Protected | register company × last month | `registration_number`, `period` | `privacy` | company card; prospect, partner and supplier lists (D3, D4, S3) |
| `month_change` | Protected | unit × adjacent months × table × measure | `unit_id`, `period`, `table_name`, `measure` | `privacy` | D5, D6 |
| `presence_count` | Simulated | unit × day type × hour × summer × segment | `unit_id`, `day_type`, `hour`, `summer`, `segment` | `privacy` (from the `mobility` feed) | `area_evidence`, `compare_areas`; presence and crowd-density layers; D1, D2, D3, D6 |
| `flow_hourly` | Simulated | origin unit × destination unit × day type × hour × summer | `origin_unit_id`, `destination_unit_id`, `day_type`, `hour`, `summer` | `privacy` (from the `mobility` feed) | flow layer; input of `traffic_hourly` |
| `presence_split` | Simulated | unit × day type × hour × summer × split kind × split value | `unit_id`, `day_type`, `hour`, `summer`, `split_kind`, `split_value` | `privacy` (from `presence_split_hourly`, DAT-169) | presence card C15 |
| `flow_split` | Simulated | origin unit × destination unit × day type × hour × summer × split kind × split value | `origin_unit_id`, `destination_unit_id`, `day_type`, `hour`, `summer`, `split_kind`, `split_value` | `privacy` (from `od_split_hourly`, DAT-169) | released and reachable through the back end; no claim, card or screen shows them in this decision's sweep, C15 included |
| `traffic_hourly` | Simulated | road link × day type × hour × summer | `link_id`, `day_type`, `hour`, `summer` | `mobility` (from released `flow_hourly`) | `make_area` (drive by hour); traffic layer; D2, D7 |
| `access_score` | Simulated | unit × supply layer × mode × cut-off × day type × hour × summer × traffic | `unit_id`, `activity_key`, `mode`, `cutoff`, `day_type`, `hour`, `summer`, `traffic` | `mobility` (after the privacy engine, from released `presence_count` and the `travel_time_matrix` artefact, DAT-151) | `reachable_access`; D2 |
| `pub_licence_active` | Public | municipality × activity code × snapshot | `municipality_code`, `activity_code`, `period` | `publicdata` | `sector_facts`, `area_evidence` |
| `pub_licence_cancelled` | Public | municipality × activity code × month | `municipality_code`, `activity_code`, `period` | `publicdata` | `sector_facts` |
| `pub_licence_issued` | Public | municipality × activity code × period | `municipality_code`, `activity_code`, `period` | `publicdata` | D6, openings over time (PUB-94) |
| `pub_zone_utility` | Public | zone × year × utility | `zone_code`, `period`, `utility` | `publicdata` | `sector_facts`, `area_evidence` |
| `pub_transit_monthly` | Public | month × mode | `period`, `mode` | `publicdata` | `area_evidence`, `sector_facts` |
| `pub_sector_accounts` | Public | activity × year × indicator | `activity_code`, `period`, `indicator` | `publicdata` | `sector_facts` |
| `pub_wage_table` | Public (split) | table × period × breakdown | `table_code`, `period`, `breakdown_key`, `indicator` | `publicdata` | `pay_benchmark`, `sector_facts` |
| `pub_customs_import` | Public | tariff line × origin × month | `tariff_code`, `origin_iso3`, `period` | `publicdata` | `supplier_lens` |
| `pub_property_sale` | Public | district × year × property type | `district_key`, `period`, `property_type` | `publicdata` | `area_evidence` |
| `pub_census_zone` | Public | zone × census year × indicator | `zone_code`, `period`, `indicator` | `publicdata` | `area_evidence` |
| `pub_population_municipality` | Public | municipality × period × indicator | `municipality_code`, `period`, `indicator` | `publicdata` | `sector_facts`, `area_evidence` |
| `pub_census_national` | Public | period × indicator | `period`, `indicator` | `publicdata` | `sector_facts`, `area_evidence` |
| `pub_census_district` | Public | district × period × indicator | `district_key`, `period`, `indicator` | `publicdata` | `area_evidence` |
| `pub_census_night_people` | Public | municipality × census night year × household type | `municipality_code`, `period`, `household_type` | `publicdata` (from `census_hh_type_2020`; people counted on the census night) | housing-class calibration; no visitor card |
| `pub_place` | Public | place | `place_id` | `publicdata` | `scan_places`, `resolve`; the map reader (the Public places layer, [decision 0187](decisions/0187-release-pub-49-display-context-on-pub-place.md) item 3) |
| `pub_place_verification` | Public | place × check date | `place_id`, `check_date` | `publicdata` | `scan_places`, `resolve`; the map reader (the Public places layer, [decision 0187](decisions/0187-release-pub-49-display-context-on-pub-place.md) item 3) |
| `pub_register_company` | Public | register company | `registration_number` | `publicdata` (from the register file read through `EII_REGISTER_FILE` and the financial centre's file read through `EII_FC_REGISTER_FILE`; no fetcher for the business register's site is in the repository; S2-T36 separately fetches financial-centre company-only snapshots for the name inventory, without changing these table inputs, decision 0022 item 1) | company card; the map's establishment points; firm counts and density; prospect, partner and supplier lists (D3, D4, S3); name-collision test (DAT-14) |
| `pub_register_snapshot` | Public | register company × snapshot month | `registration_number`, `period` | `publicdata` (from the monthly snapshots of the register files, kept each month from 2026-11 beside each register file, outside the repository, and read through the same settings as `pub_register_company`; [decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) items 12 and 13) | openings and closures of register companies (DAT-164, card C22); the "what changed this month" card |
| `pub_hotel_monthly` | Public | month × star class × indicator | `period`, `star_class`, `indicator` | `publicdata` | `sector_facts` |
| `pub_price_index` | Public | month × group | `period`, `group_code` | `publicdata` | `sector_facts` |
| `pub_property_resi` | Public | district × month × unit type | `district_key`, `period`, `unit_type` | `publicdata` | D2, D6, reverse location view |
| `pub_property_quarter` | Public | district × quarter × use × unit type | `district_key`, `period`, `use_key`, `unit_type` | `publicdata` (the build-time medians of card C41 over the deals that C14 keeps, inside `./eii build-public`; [decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 8) | card C41; the quarterly price series of card C30; card C40 for a missing rent, labelled a price; D2, D5 |
| `pub_land_price` | Public | district × use category × year | `district_key`, `use_category`, `period` | `publicdata` (from the source `gis_land_price`; decision 0023 items 3 and 8) | card C41; card C40 for a missing rent, labelled a price; D2, D5, the map |
| `pub_bank_credit` | Public | economic activity × period | `activity_key`, `period` | `publicdata` (from the source `bank_credit_act`; decision 0023 item 8) | card C41; D1 |
| `pub_rail_plan` | Public | rail feature: a line, a planned station or a protection zone | `feature_key` | `publicdata` (from the source `gis_rail`, inside `./eii build-public`; decision 0023 item 3) | how near a planned station or a protection zone is: D2, D5, the map |
| `pub_accident_zone` | Public | source zone × source year | `source_zone`, `period` | `publicdata` (from the source `accident`, inside `./eii build-public`, only after the live partition, measure, zone-vintage and coverage proofs of S3-T12; decision 0047) | the recorded-accident context of a source zone beside planned rail: the map; never a risk or safety verdict |
| `pub_health_centre` | Public | health centre or its catchment | `feature_key` | `publicdata` (the centres from the source `gis_phcc`, the catchments from the source `gis_phcc_areas`, held in the body of `gis_phcc`; decision 0023 item 3) | the site context of D2 and D5; the map |
| `pub_zoning` | Public | zoning polygon | `feature_key` | `publicdata` (from the source `gis_zoning`; decision 0023 item 3) | site fit (the reverse of D2) and a ranking criterion; the plot label (DAT-168); the map |
| `pub_address_point` | Public | official address point | `feature_key` | `publicdata` (from the source `gis_address`; decision 0023 item 3) | the map; the plot label (DAT-168) |
| `pub_parcel` | Public | published land parcel outline | `feature_key` | `publicdata` (from the source `gis_parcels`; decision 0023 item 3) | site fit; the plot label (DAT-168); the map |
| `pub_poi_comm` | Public | commercial point | `feature_key` | `publicdata` (from the source `gis_poi_comm`, once the reviewed registry change of PUB-92 names it; decision 0023 item 3) | competitors as counts and distances; the map |
| `pub_tender` | Public | tender | `tender_key` | `publicdata` (from the source `tenders_pub`, read as a visitor and shown in full in version 1 regardless of its terms, PUB-108; [decision 0026](decisions/0026-public-sources-used-in-full-locally.md)) | the demand signal for business suppliers (D4, PUB-93) |
| `pub_district_cooling` | Public | municipality × sector × period × indicator | `municipality_code`, `sector_key`, `period`, `indicator` | `publicdata` (from the source `dcool_capacity`; decision 0023 item 10) | D1, D6, beside the utility series |
| `pub_completions_ext` | Public | registry slug × row × declared field | `source_key`, `slug`, `row_index`, `field_name` | `publicdata` (from the family `completions_ext`; decision 0023 item A10; [decision 0064](decisions/0064-the-narrowing-rows-decided.md) item 29) | construction pipeline in D6 |
| `pub_coverage_ext` | Public | registry slug × row × declared field | `source_key`, `slug`, `row_index`, `field_name` | `publicdata` (from the family `coverage_ext`; decision 0023 item A10; decision 0064 item 29) | coverage context in D2 |
| `pub_fdi_stats` | Public | registry slug × row × declared field | `source_key`, `slug`, `row_index`, `field_name` | `publicdata` (from the family `fdi_stats`; decision 0023 item A10; decision 0064 item 29) | national FDI inflows in D1 |
| `pub_hotel_ext` | Public | registry slug × row × declared field | `source_key`, `slug`, `row_index`, `field_name` | `publicdata` (from the family `hotel_ext`; decision 0023 item A10; decision 0064 item 29) | hotel supply and demand in D1 and D3 |
| `pub_jobseekers` | Public | registry slug × row × declared field | `source_key`, `slug`, `row_index`, `field_name` | `publicdata` (from the family `jobseekers`; decision 0023 item A10; decision 0064 item 29) | Public context in D5 |
| `pub_price_ext` | Public | registry slug × row × declared field | `source_key`, `slug`, `row_index`, `field_name` | `publicdata` (from the family `price_ext`; decision 0023 item A10; decision 0064 item 29) | price context in D1 |
| `pub_survey_ext` | Public | registry slug × row × declared field | `source_key`, `slug`, `row_index`, `field_name` | `publicdata` (from the family `survey_ext`; decision 0023 item A10; decision 0064 item 29) | sector context in D1 |
| `pub_talent_ext` | Public | registry slug × row × declared field | `source_key`, `slug`, `row_index`, `field_name` | `publicdata` (from the family `talent_ext`; decision 0023 item A10; decision 0064 item 29) | Public context in D5 |
| `pub_trade_ext` | Public | registry slug × row × declared field | `source_key`, `slug`, `row_index`, `field_name` | `publicdata` (from the family `trade_ext`; decision 0023 item A10; decision 0064 item 29) | trade context in D1 and D7 |
| `pub_utilities_ext` | Public | registry slug × row × declared field | `source_key`, `slug`, `row_index`, `field_name` | `publicdata` (from the family `utilities_ext`; decision 0023 item A10; decision 0064 item 29) | utility context in D6 |
| `pub_venue_visits` | Public | venue × period × indicator | `venue_key`, `period`, `indicator` | `publicdata` | named public places (`place_public`) |
| `pub_building_permits` | Public | municipality × period × document × permit type × building type | `municipality_code`, `period`, `document_type`, `permit_type`, `building_type` | `publicdata` | D6, reverse location view |
| `pub_establishment_size` | Public | bulletin × activity × size class × year × indicator | `table_code`, `activity_key`, `size_class`, `period`, `indicator` | `publicdata` | D1, D3, S1, cases C1 and C2 |
| `pub_manufacturing` | Public | table × year × breakdown × indicator | `table_code`, `period`, `breakdown_key`, `indicator` | `publicdata` | D4, D7, S3, case C1 |
| `pub_trade_wr` | Public | trade type × year × indicator | `trade_type`, `period`, `indicator` | `publicdata` | D1, S1 |
| `pub_population_age` | Public | municipality × year × age group × indicator | `municipality_code`, `period`, `age_group`, `indicator` | `publicdata` | D3 |
| `pub_hotels_municipality` | Public | municipality × year × facility type | `municipality_code`, `period`, `facility_type` | `publicdata` | D1 |
| `pub_trade_logistics` | Public | table × year × breakdown × indicator | `table_code`, `period`, `breakdown_key`, `indicator` | `publicdata` | D7 |
| `pub_census_2015_municipality` | Public | municipality × indicator | `municipality_code`, `period`, `indicator` | `publicdata` | fidelity report by municipality (firm counts and density come from the register, decision 0022) |
| `pub_labour_sex_municipality` | Public (split) | municipality × year × sex × indicator | `municipality_code`, `period`, `sex`, `indicator` | `publicdata` | D5 |
| `pub_population_age_sex` | Public (split) | municipality × year × age group × sex × indicator | `municipality_code`, `period`, `age_group`, `sex`, `indicator` | `publicdata` | D3 |
| `pub_active_sex_age` | Public (split) | year × sex × age group × activity × indicator | `period`, `sex`, `age_group`, `activity_key`, `indicator` | `publicdata` | D5 |
| `pub_active_nationality_occupation` | Public (split) | year × nationality group × sex × occupation × activity × indicator | `period`, `nationality_group`, `sex`, `occupation_key`, `activity_key`, `indicator` | `publicdata` | D5 |
| `pub_compensation_nationality` | Public (split) | bulletin × year × activity × nationality group × indicator | `table_code`, `period`, `activity_key`, `nationality_group`, `indicator` | `publicdata` | D5, D1 |
| `pub_students` | Public (split) | municipality × school year × level × type × sex × nationality group × indicator | `municipality_code`, `period`, `education_level`, `education_type`, `sex`, `nationality_group`, `indicator` | `publicdata` | D3, D5 |
| `pub_visitor_markets` | Public (split) | table × period × nationality group × breakdown × indicator | `table_code`, `period`, `nationality_group`, `breakdown_key`, `indicator` | `publicdata` | D1, D3 |
| `fdi_projects` | Public | announced project | `project_key` | `publicdata` | map layer; D1, D4, D6, D7, S1, S2 |
| `pub_investqa_record` | Public | agency page record | `record_type`, `record_key` | `publicdata` | sector context, the market entry pack (D1, S1), set-up steps, break-even calculator (optional inputs) |
| `pub_investqa_page` | Public | agency page × language | `page_key`, `page_language` | `publicdata` | `investment_context`: the verbatim quotation of the agency's pages (decision 0029): sector context, the market entry pack (D1, S1), set-up steps, incentive packages and laws in the agency's own words |
| `pub_dated_event` | Public | listing in a selected calendar snapshot | `source_key`, `start`, `title` | `publicdata` (only the active calendar sources, `events_visit_qatar` before `events_qncc`, through `dated_event_rows@v1`; one calendar may stand alone under decision 0255 item 6) | dated event context with no complete-events claim |
| `zone_type` | Public | zone | `zone_code` | `publicdata` (the build-time area types of C17, DAT-152) | `similar_areas`; D2 |
| `access_score_grid` | Public | population-grid cell × supply layer × mode × cut-off × traffic | `grid_key`, `activity_key`, `mode`, `cutoff`, `traffic` | `publicdata` (the build-time scores of the population-grid layer of C12 at free flow, from Public inputs only, DAT-154) | `reachable_access`; D2 |
| `pub_venue_busyness` | Public | named venue × day of week × hour | `place_id`, `day_of_week`, `hour` | `publicdata` (from the source `busy_besttime`, inside `./eii build-public` only, DAT-157) | named public places (`place_public`); card C37; the pooled hourly anchor of the simulation |
| `pub_night_lights` | Public | frame cell × month | `cell`, `period` | `publicdata` (from the source `ntl_blackmarble`, aggregated to the frame) | night-time radiance map layer; card C36 |
| `pub_place_fsq` | Public | place | `fsq_place_id` | `publicdata` (from the source `places_fsq`, fetched from the public copy on Source Cooperative and read without an account, DAT-157) | `scan_places`, `resolve`, `listed_near`, `district_compare`; competitors and typical neighbours |
| `pub_comtrade_trade` | Public | reporter or mirror trade cell | `series_role`, `reporter_code`, `partner_code`, `partner2_code`, `frequency`, `period`, `flow_code`, `classification`, `classification_revision`, `product_code`, `aggregation_level`, `customs_code`, `transport_mode_code`, `valuation_basis`, `measure` | `publicdata` (from the source `un_comtrade`, inside `./eii build-public` only; S2-T26 reads the rows, S2-T08 reads the manifest) | trade comparison input for S2-T26; not a customs-import value |
| `pub_baci_trade` | Public | source version × HS revision × year × exporter × importer × HS code | `source_version`, `hs_revision`, `year`, `exporter_code`, `importer_code`, `hs_code` | `publicdata` (S2-T08 assembly; no live source activated, decision 0040 items 3 and 4) | S2-T26 receives the separate series |
| `pub_baci_country` | Public | source version × country | `source_version`, `country_code` | `publicdata` (S2-T08 assembly; no live source activated, decision 0040 items 3 and 4) | S2-T25 receives the dictionaries |
| `pub_baci_product` | Public | source version × HS revision × HS code | `source_version`, `hs_revision`, `hs_code` | `publicdata` (S2-T08 assembly; no live source activated, decision 0040 items 3 and 4) | S2-T25 receives the dictionaries |
| `pub_gravity_bilateral` | Public | source version × HS revision × year × origin × destination | `source_version`, `hs_revision`, `year`, `origin_code`, `destination_code` | `publicdata` (no live source activated, decision 0040 items 3 and 4) | S2-T26 receives the separate series |
| `pub_gravity_country` | Public | source version × country | `source_version`, `country_code` | `publicdata` (publisher country mapping pending; no live source activated, decision 0040 items 3 and 4) | S2-T26 receives the separate series |
| `pub_atlas_country_product_year` | Public | source version × HS revision × year × country × product × measure | `source_version`, `hs_revision`, `year`, `country_code`, `product_code`, `measure_key` | `publicdata` (finished download only; `publisher_mapping` stays pending; registry row activated under decision 0064 item 22; lead live read still to come) | S2-T26 receives the separate series |
| `pub_atlas_country_partner_product_year` | Public | source version × HS revision × year × reporter × partner × product × measure | `source_version`, `hs_revision`, `year`, `reporter_code`, `partner_code`, `product_code`, `measure_key` | `publicdata` (finished download only; `publisher_mapping` stays pending; registry row activated under decision 0064 item 22; lead live read still to come) | S2-T26 receives the separate series |
| `pub_atlas_cpy_country` | Public | source version × country-product-year grain × country | `source_version`, `grain`, `country_code`, `member_sha256` | `publicdata` (the country dictionary of the finished country-product-year download; `publisher_mapping` stays pending; registry row activated under decision 0064 item 22; lead live read still to come) | S2-T26 receives the separate series |
| `pub_atlas_cpy_product` | Public | source version × country-product-year grain × HS revision × product | `source_version`, `grain`, `hs_revision`, `product_code`, `member_sha256` | `publicdata` (the product dictionary of the finished country-product-year download; `publisher_mapping` stays pending; registry row activated under decision 0064 item 22; lead live read still to come) | S2-T26 receives the separate series |
| `pub_atlas_cppy_country` | Public | source version × country-partner-product-year grain × country | `source_version`, `grain`, `country_code`, `member_sha256` | `publicdata` (the country dictionary of the finished country-partner-product-year download; `publisher_mapping` stays pending; registry row activated under decision 0064 item 22; lead live read still to come) | S2-T26 receives the separate series |
| `pub_atlas_cppy_product` | Public | source version × country-partner-product-year grain × HS revision × product | `source_version`, `grain`, `hs_revision`, `product_code`, `member_sha256` | `publicdata` (the product dictionary of the finished country-partner-product-year download; `publisher_mapping` stays pending; registry row activated under decision 0064 item 22; lead live read still to come) | S2-T26 receives the separate series |
| `pub_wdi_benchmark` | Public | source version × country × indicator × native dimension × frequency × period × publisher status × unit × currency × scale × price basis | `source_id`, `source_version`, `country_code`, `indicator_code`, `dimension_key`, `frequency`, `period`, `publisher_status`, `unit`, `currency`, `scale`, `price_basis` | `publicdata` (S2-T26 offline contract adapter, not a confirmed native publisher schema; mappings inactive) | source-geography Public context only; historical reads exclude publisher forecast and unclassified rows |
| `pub_unctad_fdi_benchmark` | Public | source version × country × indicator × native dimension × frequency × period × publisher status × unit × currency × scale × price basis | `source_id`, `source_version`, `country_code`, `indicator_code`, `dimension_key`, `frequency`, `period`, `publisher_status`, `unit`, `currency`, `scale`, `price_basis` | `publicdata` (S2-T26 offline contract adapter, not a confirmed native publisher schema; mappings inactive) | source-geography Public context only; historical reads exclude publisher forecast and unclassified rows; no join or sum with announced projects |
| `pub_weo_benchmark` | Public | source version × country × indicator × native dimension × frequency × period × publisher status × unit × currency × scale × price basis | `source_id`, `source_version`, `country_code`, `indicator_code`, `dimension_key`, `frequency`, `period`, `publisher_status`, `unit`, `currency`, `scale`, `price_basis` | `publicdata` (S2-T26 offline contract adapter, not a confirmed native publisher schema; mappings inactive) | source-geography Public context only; historical reads exclude publisher forecast and unclassified rows |
| `pub_ilostat_benchmark` | Public | source version × country × indicator × native dimension × frequency × period × publisher status × unit × currency × scale × price basis | `source_id`, `source_version`, `country_code`, `indicator_code`, `dimension_key`, `frequency`, `period`, `publisher_status`, `unit`, `currency`, `scale`, `price_basis` | `publicdata` (S2-T26 offline contract adapter, not a confirmed native publisher schema; mappings inactive) | source-geography Public context only; historical reads exclude publisher forecast and unclassified rows |
| `pub_pop_agesex_grid` | Public (split) | grid cell × age band × sex × year | `grid_key`, `age_band`, `sex`, `period` | `publicdata` (from the source `worldpop_qat_agesex`) | card C38 |
| `graph_node` | Graph | node | `node_id` | `publicdata`, `release` (lineage nodes) | `resolve`, `supplier_lens`, `scan_places`, `sector_facts` |
| `graph_edge` | Graph | edge | `edge_id` | `publicdata`, `release` (lineage edges) | same as `graph_node` |
| `fact_lineage` | Lineage | lineage id × source | `lineage_id`, `source_id` | `release` | evidence drawer API (all tools set `lineage_ref`) |
| `source_registry` | Lineage | source | `source_id` | `publicdata`, `release` | evidence drawer API, Trust centre |
| `rules_version` | Control | rule × parameter set | `rules_version_id`, `parameter_set`, `rule_code` | `privacy` | all tools, Trust centre |
| `suppression_reason` | Control | reason code | `code` | `privacy` | all tools ("Why can't I see this?") |
| `survival_report` | Control | parameter set × partition | `parameter_set`, `partition_id` | `privacy` | Proof room |

[Decision 0016](decisions/0016-version-1-covers-the-whole-initiative.md) replaces `presence_index`,
`flow_od` and `speed_factor` with `presence_count`, `flow_hourly` and `traffic_hourly`. No release
holds the old three, and the loader refuses them (DAT-83). For the rows added by decisions 0016,
0017, 0019 and 0023, the last column names the journeys (D1 to D7), services (S1 to S3), cases, method
cards and map layers that read the table; [08_BACKEND.md](08_BACKEND.md) names the tools. Beside
the readers named in the column, the method cards of decision 0019 read existing tables: card C30
reads the Public series tables that hold a series of its closed list (`pub_licence_issued`,
`pub_licence_cancelled`, `pub_property_sale`, `pub_property_resi`, `pub_property_quarter`,
`pub_hotel_monthly`, `pub_price_index`, `pub_customs_import`, `fdi_projects` and
`pub_building_permits`, each only where it holds the series); card C31 reads `pub_licence_active`,
`pub_licence_issued` and `pub_licence_cancelled`; cards C33 to C35 read `pub_establishment_size`,
`pub_place`, `pub_place_fsq` and `presence_count` (card C32 reads `presence_count` and the pay
tables, DAT-160). The method cards of [decision 0023](decisions/0023-ten-additions-and-the-data-rule.md)
read existing tables too: card C22 reads `pub_register_company` and `pub_register_snapshot`
(DAT-164); card C39 reads `occupation_pay` on the residence and the workplace basis and, for its
commute totals, `home_area_share` (DAT-165); card C40 reads the demand layers of C12, `resident_pay`
for the wage level, and `pub_property_quarter` and `pub_land_price` for a missing rent (DAT-166);
and card C41 reads `pub_wage_table` for its Public mean wage (DAT-167). Its sources without a table
are named in [04_PUBLIC_DATA_PACK.md](04_PUBLIC_DATA_PACK.md) section 2.2: the address locator is
called only inside the build, the imagery history gives picture files under `data/`, and the
building heights feed the asset pipeline; none of them is a release table.
Building outputs are hash-bound manifest artefacts in both release kinds under
proposed decision 0088, DAT-172; their Fact chain uses the artefact link. The optional 3D
view (decision 0019 item 14, family `view_3d`) adds no table: it extrudes whole release units, with
the `release_unit` geometry and the released values of the flat view, by one protected area statistic
or by the crowd density of DAT-138, never on a cell, a building footprint or a drawn shape; it is off
by default and every extruded value is also a Fact chip in the flat view. "Public (split)" marks a Public
split table (DAT-141); its manifest class is `public`. The travel times behind `access_score` are not
a table: they are the manifest artefact `artefacts/travel_time_matrix.parquet` (section 8, DAT-153).
`access_score_grid` holds the scores of the population-grid layer of C12 at free flow, in both
release kinds; the times behind it are not stored (DAT-154).

`release_manifest` is deliberately absent from this Parquet catalogue and from `manifest.tables`.
The loader materialises it in each store from the verified `manifest.json`, as specified in section
8. It has no Parquet file and is never an input to its own release hash.

#### BACI table contracts (S2-T24)

`pub_baci_trade` is Public, keyed by `source_version`, `hs_revision`, `year`,
`exporter_code`, `importer_code`, `hs_code`. `pub_baci_country` is Public, keyed
by `source_version`, `country_code`. `pub_baci_product` is Public, keyed by
`source_version`, `hs_revision`, `hs_code`. S2-T08 owns assembly; S2-T25 receives
the dictionaries and S2-T26 receives the separate series. No live source is
activated by these contracts (decision 0040 items 3 and 4).

#### Gravity and Atlas table contracts (S2-T25)

Selected manifests bind each archive's actual final host to that source's
reviewed addresses. Gravity records `archive_host`; Atlas records `host` and the reviewed `url`
for each plain file in `files`, keyed by file name. Atlas binds the publisher's
exact byte size and MD5 and the observed SHA-256 of each held copy. Readers reconstruct the receipt with the recorded
final host and recheck every configured publisher checksum. The initial
registry host still matches the initial download address.

`pub_gravity_bilateral` is Public, keyed by `source_version`, `hs_revision`,
`year`, `origin_code`, `destination_code`. `pub_gravity_country` is Public,
keyed by `source_version`, `country_code`. `pub_atlas_country_product_year` is
Public, keyed by `source_version`, `hs_revision`, `year`, `country_code`,
`product_code`, `measure_key`. `pub_atlas_country_partner_product_year` is Public, keyed by
`source_version`, `hs_revision`, `year`, `reporter_code`, `partner_code`,
`product_code`, `measure_key`. Each finished Atlas grain has its own released country dictionary
(`pub_atlas_cpy_country`, `pub_atlas_cppy_country`) and product dictionary
(`pub_atlas_cpy_product`, `pub_atlas_cppy_product`), keyed with `grain` so the
two grains are not merged. Both grains read the same reviewed country and
product files; the partner grain is the union of its reviewed split files.
Under decision 0064 item 22, the Atlas registry row is activated and
`publisher_mapping` stays `pending`; the lead's ordinary live read is still to come. S2-T26 receives the separate series. Gravity inventory-only members are hashed and sized without CSV parsing, with their recorded row counts fixed by the pinned checksum; country keys admit the configured widths of three and five characters.

#### Open-data family table contracts (S2-T19, decision 0064 item 29)

The ten families of [decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item A10 each
have one release table `pub_<source_id>`. Every registry slug in the family unpivots to one row per
declared column; only registry-declared columns are read (PUB-105, PUB-108). The fetch receipt names
the table and binds the file hash; `./eii build-public` accumulates every slug of the family into
that table. No method card or screen reads these tables until document 07 names a series.

### 7.3 Columns

Decision 0220 items 1 to 3 opens only the seven Protected column lists below for
`origin`, `generator_name` and `generator_version`. Their values are uniform in
one table, agree with its own `tables[]` entry and Parquet footer, and are never
a key, split, additive family, filter or dimension. Each generated entry and
footer states its own marker, including empty tables: Protected tables say
`synthetic` and `worldgen`; Simulated tables say `simulated` and `mobility`.
The Simulated row column lists stay unchanged. The manifest root states the
whole marker of its least-real input (DAT-91), with one version per generator
throughout a release. The version is `v` and one to four lowercase letters,
initially `va`. Public tables and a `public_only` release carry no marker.
An undecodable release footer is also refused as `DAT-82 PARQUET_UNREADABLE`.
Its own key presence is retained for the Public-marker check, with empty
values only; no undecodable file can pass or borrow a marker.

| ID | Requirement | Test |
|---|---|---|
| DAT-174 | Every generated release level independently states the three marker keys: each row of the seven Protected tables, each generated `tables[]` entry, each generated Parquet footer and the manifest root. No level borrows a key from another. An absent, null or blank marker, non-text metadata or malformed version is `MARKER_MISSING`, beside one refusal that names its level, `MARKER_MISSING_RECORD`, `_TABLE`, `_FILE` or `_RELEASE`; a differing row, entry, footer or root, wrong origin/generator pair or disagreement between tables of one generator is `MARKER_DIFFERS`; a marker on a Public row, entry or footer or anywhere in a `public_only` release is `MARKER_ON_PUBLIC`. Each refusal belongs to this requirement. Only the three stated columns are added; privacy rules, keys, dimensions, additive totals and withheld-cell rules remain unchanged. | `custodian/tests/conformance/test_origin_marker_release.py`: independent-level removals, malformed values, differing rows and levels, Public markers, least-real root, closed-column and key/split/total/withheld controls and planted violations. |

Types follow section 1.2; a column without a stated type is `string`. Every Public table also has
`source_id` (N), which joins `source_registry`. "Cnt" means a treated, rounded `int` primitive.

Proposed [decision 0122](decisions/0122-additions-read-the-published-shapes.md)
items 1 to 3 keeps the seven establishment bulletins' declared activity-name
columns in their source snapshots only; the release contract has no name slot.
Manufacturing stored measures keep six decimal places. Proposed
[decision 0170](decisions/0170-published-evidence-and-bulletin-scales.md) admits
only the evidence-only field `value_of_production_million_qatari_riyals` at eight
places; it is not stored. Finer nonzero digits are refused rather than rounded. Certificate types resolve through a closed alias map before
duplicate-key validation. Listed previous-port regions in the reviewed
`region_of_previous_port` map store under that dimension with lowercase region
keys; the regions named in decision 0122 item 3 retain the counted
`region_not_country` outcome. Other reviewed, withheld country labels produce
`country_label_withheld` and no row.
Unknown country labels still refuse `country_unreviewed`.

| Table | Columns |
|---|---|
| `grid_cell` | `cell` cell; `resolution` int (8 or 9: the cell's own resolution under section 1.1; a reader takes it from here, never from `in_greater_doha` or the municipality); `parent_r7` cell; `in_greater_doha` bool (of the cell's centre: true when the centre lies inside the five whole municipalities of the frame's review file, S2-T02; section 1.1); `zone_code` string; `district_key` string (Y: null only when the cell centre is in a reviewed district-free zone, that is, when the row's `zone_code` is listed in `zones_without_districts.csv`; the reason is then `zone_without_district`, and the build report counts these nulls, which meets DAT-07); `municipality_code` string; `geometry` geometry (a resolution-9 cell's hexagon; for a resolution-8 cell, the union of the hexagons of its seven resolution-9 children, traced from the indexes, never its own hexagon) |
| `release_unit` | `unit_id` string; `partition_id` string; `unit_kind` string (`cell`, `merged`, `remainder`, `municipality`, `national`), where `municipality` is the terminal `ha_home` unit or a unit of the municipality level that `rp_all_money`, `rp_all_quartile`, `wp_all_money` and `wp_all_quartile` hold above their units, one per municipality in each of those four partitions ([06_PRIVACY_AND_DISCLOSURE_CONTROL.md](06_PRIVACY_AND_DISCLOSURE_CONTROL.md) PRV-16); `resolution` int (Y, null for `remainder`, `municipality` and `national`); `municipality_code` string (Y, null for `national`); `rule_tier` string (`count`, `money`, `quartile`); `status` string (`published`, `withheld`); `suppression_reason_code` string (Y, null when published); `geometry` geometry |
| `unit_member` | `unit_id` string; `cell` cell |
| `zone` | `zone_code` string; `name_en` string; `name_ar` string; `municipality_code` string; `geometry` geometry; `source_id` |
| `district` | `district_key` string; `name_en` string; `name_ar` string; `municipality_code` string; `geometry` geometry; `source_id` |
| `municipality` | `municipality_code` string; `name_en` string; `name_ar` string; `geometry` geometry; `source_id` |
| `gazetteer` | `place_key` string; `kind` string (`municipality`, `zone`, `district`, `landmark`, `building`, `station`, `place`, `gateway`), where `gateway` marks a port, the airport, a free zone or a land crossing that journey D7 measures travel times to; `name_en` string; `name_ar` string; `aliases` string (semicolon-separated, Y); `lon`, `lat` decimal(9,6); `cell` cell (Y only for `municipality`, `zone` and `district`: null when the unchanged point has no base cell; the reason is always `point_without_base_cell`, and the build report counts these nulls by kind, which meets DAT-07); `showcase_verified` bool; `source_id` |
| `road_link` | `link_id` string (`rl:` followed by a seven-digit sequence that the release build assigns in the order of the routing graph's edges; never an OpenStreetMap identifier); `road_class` (`motorway`, `trunk`, `primary`, `secondary`, `tertiary`, `residential`); `length_m` integer (whole metres: the length that the routing graph of the release holds for the link's edge; a length that is not whole is refused, [decision 0021](decisions/0021-one-speed-for-a-link-and-an-hour.md) item 4); `geometry` geometry (line); `source_id` |
| `resident_pay` | `unit_id`; `period`; `measure` (`net`, `basic`); `housing_class` (`family_housing`, `labour_accommodation`, `institution`, `unknown`, `other`, `all`); `band_from`, `band_to` (B01..B12 or `ALL`); `earner_count` Cnt; `wage_bill` decimal(16,0) (Y: only on `ALL` rows of `money` or `quartile` tier units); `not_measured_count` Cnt (Y: only on `ALL` rows whose unit belongs to `rp_housing_count`); `irregular_count` Cnt (Y: only on those same rows); on a `municipality` unit of `rp_all_money` or `rp_all_quartile`, every primitive is the exact sum of the treated leaves of its published units, on the band boundaries all of them kept (PRV-16); `origin` string (fixed `synthetic`, never null); `generator_name` string (fixed `worldgen`, never null); `generator_version` string (never null, full-match `v[a-z]{1,4}`) |
| `worker_pay` | `unit_id`; `period`; `measure`; `band_from`, `band_to`; `earner_count` Cnt; `wage_bill` (as above); `deployed_elsewhere_count` Cnt (Y: only on `ALL` rows whose unit belongs to `wp_site_count`); `irregular_count` Cnt (Y: only on those same rows); on a `municipality` unit of `wp_all_money` or `wp_all_quartile`, as for `resident_pay`; `origin` string (fixed `synthetic`, never null); `generator_name` string (fixed `worldgen`, never null); `generator_version` string (never null, full-match `v[a-z]{1,4}`) |
| `home_area_share` | `work_unit_id`; `home_unit_id` (the terminal municipality unit of `ha_home`, formed as the union of every `op_res_quartile` whole-cell unit and remainder of the governing residence family in that municipality); `period`; `earner_count` Cnt; `origin` string (fixed `synthetic`, never null); `generator_name` string (fixed `worldgen`, never null); `generator_version` string (never null, full-match `v[a-z]{1,4}`) |
| `outlet_register` | `unit_id`; `period`; `activity_node_id` (an `activity_class` node); `size_band` (`no_payroll`, `s01_09`, `s10_49`, `s50_plus`; ASSUMPTION); `outlet_count` Cnt; `origin` string (fixed `synthetic`, never null); `generator_name` string (fixed `worldgen`, never null); `generator_version` string (never null, full-match `v[a-z]{1,4}`) |
| `occupation_pay` | `unit_id`; `period`; `measure`; `basis` (`residence`, `workplace`); `occupation_group` (ISCO-08 major group `0`..`9`, `unmapped`, `other`); `band_from`, `band_to`; `earner_count` Cnt; `wage_bill` (as above); `origin` string (fixed `synthetic`, never null); `generator_name` string (fixed `worldgen`, never null); `generator_version` string (never null, full-match `v[a-z]{1,4}`) |
| `register_company_list` | `registration_number` string (the register company's registration number, the key of `pub_register_company`; never a `SYN-` value, and held only in the release and the serving stores, DAT-140); `period` (the last month of the window only); `employee_count` int (Y: null when withheld; the company's number of employees in that month from its attached records, DAT-140); `suppression_reason_code` (Y: `CARRIED_FORWARD` when PRV-125 withholds the count, null when the count is published); `origin` string (fixed `synthetic`, never null); `generator_name` string (fixed `worldgen`, never null); `generator_version` string (never null, full-match `v[a-z]{1,4}`) |
| `pub_register_company` | `registration_number` string (the register's own key, as in `register_company_list`; never in the repository, a brief, a fixture, a log, a ledger row, an egress record or a model payload, [decision 0022](decisions/0022-real-register-companies-with-a-synthetic-world.md) item 8); the fields of the register's public card as the register publishes them, person names excluded (decision 0022 item 1); `registered_cell` cell (Y: the base cell of the registered location; null when it does not resolve); `establishment_nationality` (Y: the register's establishment nationality, a company attribute, decision 0022 item 6); `source_id` (the public business register or the financial centre's public register). The full column list is set with the register's registry row in [04_PUBLIC_DATA_PACK.md](04_PUBLIC_DATA_PACK.md); for a company of the financial centre's register it keeps the tower or building that the card publishes, where it gives one, from which firms per tower are counted ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 6; DAT-168) |
| `pub_register_snapshot` | `registration_number` string (as in `pub_register_company`, under the same rules); `period` (`YYYY-MM`, the month of the snapshot); `source_id`; `registered_cell` cell (source-derived). The snapshot of a register file keeps `registered_cell` beside `registration_number`, `period` and `source_id`; it may be null where the location is unresolved. One row for each register company present in that month's snapshot ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 12) |
| `month_change` | `unit_id` (for `home_area_share`, the work unit); `period` (two adjacent months, `YYYY-MM/YYYY-MM`); `table_name` (`resident_pay`, `worker_pay`, `occupation_pay`, `home_area_share`, `outlet_register`); `measure` (`net`, `basic`; `none` for `home_area_share` and `outlet_register`); `status` (`published`, `carried_forward`: the month mark of PRV-123); `stayers`, `joiners`, `leavers` Cnt (Y: only on published `resident_pay` and `worker_pay` rows, never for an empty cohort, which carries its row forward, DAT-137; on a `municipality` or `national` unit, the exact sums of the treated cohort leaves of its published units that cover the frame, which are `cell`, `merged` and `remainder` units and never a municipality unit, [06_PRIVACY_AND_DISCLOSURE_CONTROL.md](06_PRIVACY_AND_DISCLOSURE_CONTROL.md) PRV-16); `stayer_wage_index` decimal(7,1) (Y: the fixed-composition index of PRV-55, 100 times the stayers' wage bill in the later month over their wage bill in the earlier month, computed in the release build by `eii_core.calc` from the two treated stayer wage bills and rounded half-up to half a point; only on published rows of `money` or `quartile` tier units of those two tables at municipality level or coarser (`unit_kind` `municipality`, the municipality level of `rp_all_money`, `rp_all_quartile`, `wp_all_money` and `wp_all_quartile`, so available per municipality; or `national`) whose stayers exceed `min_earners_trend` and pass every atom test, and whose non-empty joiner and leaver cohorts each have at least `min_earners_money` earners; never by sector, because wage trends by sector come from the Public series `wage_act` of `pub_wage_table` (DAT-137); otherwise null, on every `cell`, `merged` and `remainder` unit included, and a tool returns a null index on a published row as `SUPPRESSED` with `DETAIL_NEEDS_LARGER_GROUP`; the two stayer wage bills are never released); `openings`, `closures`: withdrawn by [decision 0023](decisions/0023-ten-additions-and-the-data-rule.md), because the openings and closures of register companies are the register's own dates and monthly snapshots, Public counts of DAT-164; every component is null when `carried_forward`; `origin` string (fixed `synthetic`, never null); `generator_name` string (fixed `worldgen`, never null); `generator_version` string (never null, full-match `v[a-z]{1,4}`) |
| `presence_count` | `unit_id`; `day_type` (`weekday`, `friday`, `saturday`, `national_day`, `ramadan_day`, `match_day`); `hour` int (0 to 23, local time); `summer` bool; `segment` (`resident`, `worker`, `visitor`); `status` (`published`, `withheld`); `estimate`, `low`, `high` Cnt (Y: null when `withheld`), estimated people present in the hour, never a count of devices; `suppression_reason_code` (Y: `BELOW_PANEL_MINIMUM` when `withheld`, null otherwise) |
| `flow_hourly` | `origin_unit_id`; `destination_unit_id`; `day_type`; `hour`; `summer`; `estimate` Cnt, estimated vehicle trips in the hour (PRV-59, MTH-88); published leaves only (DAT-139) |
| `presence_split` | the area and time keys of `presence_count` (`unit_id`, `day_type`, `hour`, `summer`); `split_kind` (`age_band`, `gender`, `nationality_group`); `split_value` (a value of that kind's closed list or `other`, DAT-169); `status` (`published`, `withheld`: the same for every value of one kind in one cell, as DAT-138 says of the three segments); `count` Cnt (Y: null when `withheld`), a treated count rounded on `round_movement`; `suppression_reason_code` (Y: `BELOW_PANEL_MINIMUM` when `withheld`, null otherwise). The age rows of one cell cover every visitor of the cell. No low and no high. No person, device or trip identifier (DAT-61). A share is not stored |
| `flow_split` | the keys of `flow_hourly` (`origin_unit_id`, `destination_unit_id`, `day_type`, `hour`, `summer`); the row shares the keys of `flow_hourly` without being a split of its `estimate`; `split_kind`; `split_value` (a value of that kind's closed list or `other`); `status` (the same for every value of one kind in one cell); `count` Cnt (Y: null when `withheld`), estimated person trips in the hour (expanded trips before conversion to vehicles), not vehicle trips, a treated count rounded on `round_movement`; `suppression_reason_code`, as on `presence_split`. The age rows of one cell cover every visitor of the cell. No low and no high. No person, device or trip identifier (DAT-61). A share is not stored |
| `traffic_hourly` | `link_id`; `day_type`; `hour`; `summer`; `speed_ratio` decimal(5,3) (the link's whole speed at that hour over the free-flow speed of its road class, rounded half-up to three decimals, above 0 and at most 1.000, MTH-89; the product reads the whole speed back as round_half_up(speed_ratio × free-flow speed), [decision 0021](decisions/0021-one-speed-for-a-link-and-an-hour.md)); `volume_band` (an ordered key `vb1`, `vb2` and so on, from the closed list that [07_ECONOMIC_METHODS.md](07_ECONOMIC_METHODS.md) fixes with the volume-delay rule) |
| `access_score` | `unit_id` (a published `px_base` unit: the demand location); `activity_key` (the supply layer of C12: an activity spine key whose Public places of the mapped category are the supply points, or the key of a reviewed list of gazetteer points); `mode` (`walk`, `drive`); `cutoff` int (minutes: one of the cut-offs fixed for the mode by [decision 0106](decisions/0106-c12-parameters-fixed-at-slice-s2.md) item 2: walk 5, 10 and 15 minutes and drive 5, 10 and 15 minutes); `day_type`, `hour` int, `summer` bool (the `presence_count` key of the residents present who form the demand, DAT-76); `traffic` (`free_flow`; or `hourly`, for `drive` only, timed by `traffic_hourly` at the same `day_type`, `hour` and `summer`); `provenance` (`simulated`: the least-real class of the row's inputs, DAT-91); `status` (`published`, `withheld`); `score` decimal(12,4) (Y: null when `withheld`; supply points per 10,000 people present within reach, C12 step 2); `suppression_reason_code` (Y: `BELOW_PANEL_MINIMUM` when `withheld`, null otherwise) |
| `pub_licence_active` | `municipality_code`; `activity_code` string; `activity_name_ar` string; `period` (snapshot month); `active_count` int |
| `pub_licence_cancelled` | `municipality_code`; `activity_code`; `period` (`YYYY-MM`, or `UNDATED` where the source has no date); `cancelled_count` int; `bulk_month` bool (flagged administrative bulk month: the month's national dated total, before any split by municipality or activity, passes the rule of card C2, `C2-v2`; the same flag on every row of a month, and false on an undated row; the producer and the release build refuse a table without the column, with a null, or with a flag that its own rows do not give) |
| `pub_licence_issued` | `municipality_code`; `activity_code`; `period` (the source's own period); `issued_count` int; only the codes the issued series covers, each fact with the note that the series is incomplete (PUB-69, PUB-94) |
| `pub_zone_utility` | `zone_code`; `period` (`YYYY`); `utility` (`electricity`, `water`); `value` decimal(18,2) (water values are copied as published integers, without quantization); `unit` (`kWh`, `m3`); `partial_year` bool |
| `pub_transit_monthly` | `period`; `mode` (`bus`, `metro`, `tram`); `riders` int; `anomaly_flag` bool |
| `pub_sector_accounts` | `activity_code` (ISIC Rev.4); `period`; `indicator` string; `value` decimal(18,2); `unit` string |
| `pub_wage_table` | `table_code` (names the public table, so conflicting tables are never mixed; master OI-03); `period`; `breakdown_key` string (canonical `dimension=value` pairs or `ALL`); `indicator`; `value` decimal(33,17) (`share_of_occupations` keeps the published decimal places, unquantized, in `percent`); `unit` |
| `pub_customs_import` | `tariff_code` string (as published, 12 digits for 2025 onwards); `description_en`, `description_ar` string; `origin_iso3` string; `period`; `value_qar` decimal(18,2); `weight_kg` decimal(18,2) (Y); `quantity` decimal(18,2) (Y); `quantity_unit` string (Y) |
| `pub_property_sale` | `district_key`; `municipality_code`; `period` (`YYYY`); `property_type` (from the Arabic source field); `deal_count` int; `median_price_per_m2` decimal(12,2) (Y, null when `deal_count` is 0); `as_of` date (Y, null when `deal_count` is 0; retrieval date of the contributing selected snapshot) |
| `pub_census_zone` | `zone_code`; `period` (`2020`); `indicator`; `value` decimal(18,4); `unit`; `source_id` |
| `pub_population_municipality` | `municipality_code`; `period`; `indicator` (`residents`, `employed`); `value` decimal(18,4); `unit` (`persons`); `source_id` |
| `pub_census_national` | `period`; `indicator` (the audit pairs of DAT-128 plus the two C8 pairs below); `value` decimal(18,4); `unit`; `source_id` |
| `pub_census_district` | `district_key`; `period`; `indicator`; `value` decimal(18,4); `unit`; `source_id` |
| `pub_census_night_people` | `municipality_code`; `period` (`2015`, `2020`); `household_type` (`households`, `labour_camps`, `public_housing`); `value` decimal(18,4); `unit` (`persons`); `source_id`. Census night people of `census_hh_type_2020`, summed over the source's two splits before any reader; never named residents |
| `pub_place` | `place_id` string (source identifier); `name` string; `name_ar` string (Y); `category` string (`basic_category`); `lon`, `lat` decimal(9,6); `cell` cell; `source_release` string; `source_provider` string; `licence` string; `confidence` decimal(5,4) (source range checked before conversion; round half to even to four decimal places); `merged_ids` string (Y, semicolon-separated reviewed source identifiers); `display_context` string (Y, nullable text with closed values `absorbed`, `showcase` and `outside`). Null means unproven membership (decision 0187 item 1). DAT-120 admits this added nullable field within the major version. Decision 0187 item 3 states that no existing consumer reads this new field. Required evidence, not a fact already shown: the field's method and version name the reviewed walks it is tested against, and the PUB-51 duplicate map that gives `absorbed` (condition 1) |
| `pub_place_verification` | `place_id` string; `check_date` date; `reviewer_role` string; `verification_link` string; `status` (`verified_open`, `closed_or_moved`, `not_found`, `duplicate`); `source_id` string (release key `verified_places`, kind `reviewed_config`) |
| `pub_hotel_monthly` | `period`; `star_class` string; `indicator` (`occupancy`, `adr`, `revpar`, `supply`, `demand`); `value` decimal(14,2) (`occupancy`, `adr` and `revpar` are copied unquantized; occupancy is in `percent`, the two rates in `QAR`; `supply` means available room nights of the month in `room_nights`, not a room stock at a date); `unit` |
| `pub_price_index` | `period`; `group_code` string; `index_value` decimal(10,2) (copied unquantized); `base_period` string (`2018` through period `2026-06`; later periods refuse `price_index_base_unconfirmed`) |
| `pub_property_resi` | `district_key`; `municipality_code`; `period` (`YYYY-MM`: the weekly bulletins aggregated by month); `unit_type` (published key); `deal_count` int; `median_price` decimal(14,2) (Y, null when `deal_count` is 0); `price_basis` (`per_m2` when `median_price` is per square metre of floor area, where the bulletin rows carry one; `per_unit` when it is per unit sold; one basis for all the sales of a row, and the fact unit is `qar_per_m2` or `qar` accordingly, as C14 names it); transaction and parcel identifiers are dropped before the release (PUB-14) |
| `pub_property_quarter` | `district_key`; `municipality_code`; `period` (`YYYY-Qn`); `use_key` (a key of the reviewed use mapping of PUB-107); `unit_type` (`all` on the row of the use as a whole; otherwise a published unit-type key of `prop_resi_units`, card C41); `deal_count` int (the kept deals of the row); `deal_value` decimal(16,2) (the sum of their prices, fact unit `qar`); on an `all` row: `median_price_per_ft2` decimal(12,2) (Y, null when no kept deal has a positive floor area; areas converted by the exact factor of C41; fact unit `qar_per_ft2`), `land_deal_count` int (the kept deals whose reviewed property type is land without a building) and `land_median_price_per_ft2` decimal(12,2) (Y: the same median over those deals only, null when `land_deal_count` is 0); on a unit-type row: `median_price` decimal(14,2) (Y, null when `deal_count` is 0) and `price_basis` (`per_unit` or `per_m2`, one basis for all the sales of a row, as in `pub_property_resi`); a column of the other kind of row is null; no transaction or parcel identifier enters it (PUB-14); `as_of` (nullable ISO date: the common UTC retrieval date of all contributing sources, null only when their dates differ); `as_of_prop_sales` (nullable ISO date: the UTC date of `retrieved_utc` on the receipt of the selected `prop_sales` snapshot, set exactly when that source contributes a kept deal); `as_of_prop_resi_units` (nullable ISO date: the same rule for its own selected `prop_resi_units` receipt, including same-date rows; [decision 0171](decisions/0171-quarter-prices-carry-both-source-dates.md) items 1 to 3). The closed marker `built` means a sale of a building or holding whose published label is neither bare land nor a published unit type; it enters use medians only, never the guide-against-deal comparison or a unit-type median, and its mapping has null `unit_type`. |
| `pub_land_price` | `district_key` (the licensed key of `district`); `period` (`YYYY`: the one four-digit year of the service's own name; a service name without exactly one year is refused); `use_category` (published key); `guide_price` decimal(12,2) (Y: one published price, null on a range row); `guide_price_low` decimal(12,2) (Y: the published lower bound, null on a single-price row); `guide_price_high` decimal(12,2) (Y: the published upper bound, null on a single-price row); `price_basis` (`per_ft2`, confirmed by the layer alias in S2-T19; fact unit `qar_per_ft2`); `geometry` geometry (the outline published with the price); `outline_meets_district` bool (true when that outline shares a point with the released district of this key); a guide price, never a deal price or a rent; `as_of` (ISO date: the UTC date of `retrieved_utc` on the receipt of the selected snapshot whose hash the row's source names; [decision 0045](decisions/0045-eiis-own-capabilities-and-the-snapshot-archive.md) item 4). The source number finds a unique district in the 2020 GIS layer and the English name confirms the match. The build omits and counts each district without a unique number match, a confirming name or a licensed key. |
| `pub_bank_credit` | `activity_key` (published key, matched to a sector only through the reviewed sector crosswalk of C41); `period` (as published); `value` decimal(18,2) (outstanding credit as published); `unit`; national, no area figure |
| `pub_rail_plan` | `feature_key` string (a key the release build assigns to each feature, never the layer's own object identifier, PUB-14; its form is the `fea-` key of the S2-T19 note of the open-questions list, the same for every table of the GIS centre below); `feature_kind` (`line`, `planned_station`, `protection_zone`); `name_en`, `name_ar` string (Y: as published); `geometry` geometry (line, point or polygon); every row is a plan, and no column says that a line or station operates |
| `pub_accident_zone` | `source_zone` string (the source's own `zone` number as text, never reassigned); `period` (`YYYY`: the year of `accident_year` at its published precision, a longer date kept to its year and never refined); `zone_code` string (Y: null unless the lead-reviewed crosswalk names exactly one `zone.zone_code` for the source zone; two source zones on one zone are refused, never allocated); `accident_count` int (Y: the sum of the published `total` field over the rows of one source zone and year, only when the lead has confirmed that `total` counts accidents and rows are disjoint; never a row count, never zero for an absent row); `coverage_key` (`counted`, `measure_unconfirmed`, `geography_missing`); `as_of` date (the selected snapshot's receipt date); `source_id`. No street, time, person, vehicle, nationality, coordinate or severity field crosses (DAT-07, rule 10) |
| `pub_health_centre` | `feature_key`; `feature_kind` (`centre`, `catchment`); `name_en`, `name_ar` string (Y: as published); `period` (Y: null; the layers publish no period and the coverage note `period_not_published` counts the rows); `geometry` geometry (point for a centre, polygon for a catchment) |
| `pub_zoning` | `feature_key`; `zoning_code` string (the published zoning designation); `source_layer` string (published layer name); `permitted_uses` string (Y: canonical JSON text of the published use fields, nulls kept; null where that layer publishes none); `height_rule`, `setback_rule` string (Y: canonical JSON text of the published height and setback fields, nulls kept; null where that layer publishes none); `geometry` geometry (polygon); a row states what zoning permits, never an approval, a permit or availability |
| `pub_address_point` | `feature_key`; `zone_number`, `street_number`, `building_number` string (as published); `building_subtype` string (Y: as published); `survey_date` date (Y); `lon`, `lat` decimal(9,6); `cell` cell; nothing else: the utility account numbers and the internal editing fields are never taken, and the parcel number is a join key inside the build only, dropped before the release (PUB-105, PUB-14) |
| `pub_parcel` | `feature_key` (never the parcel number, which is a join key inside the build only, PUB-14); `area_m2` decimal(14,2) (as published); `start_date`, `end_date` date (Y: from the published `STARTDATE` and `ENDDATE`; `area_m2` comes from `SHAPE.AREA`, not `PDAREA`); `geometry` geometry (polygon) |
| `pub_poi_comm` | `feature_key`; `name` string (as published); `name_ar` string (Y: only where the source gives one); `category` string (Y: null on `POIs_COMM`, which publishes no category; `POI_KEY` is not mapped to it; any later mapping needs a reviewed configuration); `lon`, `lat` decimal(9,6); `cell` cell; source-given fields only, so that no attribute is invented for a real named business |
| `pub_tender` | `tender_key` string (assigned from release columns as below, never a portal reference, PUB-14; the release check matches `tnd_` plus sixteen hexadecimal characters and an optional `_n`, and exempts that column from the contact scan; every other string column keeps the contact scan); `buying_entity` string (the card's Ministry in the English read, as published, never looked up), `buying_entity_ar` string (Y); `category`, `category_ar` string (Y: Requested Sector Type, as published); `tender_type`, `tender_type_ar` string (Y: Type, as published); `title`, `title_ar` string (Y: cleaned title-link text); `text_cleaned` boolean; `period` (`YYYY-MM-DD`, Y: Publish date only); `closing_date`, `award_date`, `cancel_date` date (Y); `cancel_reason`, `cancel_reason_ar` string (Y: cleaned); `bond_qar`, `documents_value_qar` decimal(18,2) (Y); `company_size` string (Y: non-empty page-order size words from the English card joined by a vertical bar, blank slots dropped and all-empty slots null; Arabic words only when no English card carries any; a difference within one language is refused); `lists` string (the list memberships in the order available, closed, technically_opened, financially_opened, awarded, cancelled, joined by a vertical bar); no derived state, award value, supplier or source reference number |
| `pub_district_cooling` | `municipality_code` (through the municipality name map of PUB-27); `sector_key` (published key); `period` (as published); `indicator` (published key; capacity, never consumption); `value` decimal(18,2); `unit`; on the source's own geography |
| `pub_completions_ext`, `pub_coverage_ext`, `pub_fdi_stats`, `pub_hotel_ext`, `pub_jobseekers`, `pub_price_ext`, `pub_survey_ext`, `pub_talent_ext`, `pub_trade_ext`, `pub_utilities_ext` | `source_key` (registry key `<source_id>/<slug>`); `slug`; `row_index` int (read order in the cached export); `period_label` string (Y: the published period field when the registry names one for that slug; otherwise null); `field_name` (a declared registry column name only); `field_value` (canonical JSON text of the published cell); `source_id` (the family id); `publisher`; `licence_id`; `licence_basis`; `retrieved_utc` (from the slug's receipt); `sha256` (from the slug's receipt); undeclared keys in the export are refused at build time |
| `pub_venue_visits` | `venue_key` (the key of the committed, reviewed venue crosswalk, PUB-89; full-match `venue:[a-z0-9_]+:[1-9][0-9]{0,5}`, with no bare digit run of exactly eight or eleven digits; refusals `venue_key_form` and `venue_key_digit_run`); `venue_kind` (`museum_or_exhibition`, `health_centre`); `name_en` string; `name_ar` string (Y: null when no public Arabic name exists); `region` string (Y: the health region as published; null for museums and exhibitions); `place_id` (Y: the `pub_place` record that the crosswalk links; null otherwise, and the venue then has no map point); `period` (`YYYY-MM` for museums and exhibitions, `YYYY` for health centres); `indicator` (`visitors`, `patient_visits`); `value` int; `unit` (`visits`) |
| `pub_building_permits` | `municipality_code`; `period` (`YYYY` or `YYYY-MM`, as published); `document_type` (`building_permit`, `completion_certificate`); `permit_type` (published key, or `all`); `building_type` (published key, or `all`); `document_count` int |
| `pub_establishment_size` | `table_code` (names the survey bulletin, so the size classes of different bulletins are never mixed: one code for each bulletin of `est_size_act`, and one for the hotels and restaurants size table `sec_hr_size`, whose rows give restaurants (ISIC 561) and the other hotel and restaurant activities by size class, as C24 needs); `activity_key` (published activity, with its ISIC Rev.4 code where the bulletin gives one); `size_class` (as that bulletin publishes it; `all` when no `size_field` is declared, as proposed decision 0142 amends decision 0122 item 1; `sec_hr_size` uses `under_10` and `10_or_more`); `period` (`YYYY`); `indicator` (`establishments`, `employees`, `compensation`; no survey benchmark is shown by cards C33 or C35 under [decision 0026](decisions/0026-public-sources-used-in-full-locally.md) item 12); `value` decimal(18,2); `unit` |
| `pub_manufacturing` | `table_code` (one per source dataset, because field names differ between industries); `period` (`YYYY`); `breakdown_key` (canonical `dimension=value` pairs, for example licence type or product, or `ALL`); `indicator` (lower snake case, through a committed field map); `value` decimal(18,6); `unit` (as published; investment in `qar_million` is cumulative licensed investment, and licence-type rows are not plants) |
| `pub_trade_wr` | `trade_type` (published key); `period` (`YYYY`); `indicator` (purchases, sales or stocks, lower snake case through a committed field map); `value` decimal(18,2); `unit`; context only, never a forecast |
| `pub_population_age` | `municipality_code`; `period` (`YYYY`); `age_group` (published key); `indicator` (`residents`); `value` decimal(18,4); `unit` (`persons`) |
| `pub_hotels_municipality` | `municipality_code`; `period` (`YYYY`); `facility_type` (published key, for example hotels and hotel apartments); `facility_count` int (facilities, not rooms or guests) |
| `pub_trade_logistics` | `table_code`; `period` (`YYYY`); `breakdown_key` (canonical `dimension=value` pairs: certificate type and importing country, or vessel type and country of previous port or of registration, each country as an ISO 3166-1 alpha-3 code through a committed crosswalk; previous-port regions use the `region_of_previous_port` dimension with lowercase keys from the reviewed map; or `ALL`); `indicator` (for example `certificates`, `gross_tonnage`, `net_tonnage`); `value` decimal(18,2); `unit` |
| `pub_census_2015_municipality` | `municipality_code`; `period` (`2015`); `indicator` (`establishments`, `employees`); `value` decimal(18,4); `unit` (`establishments`, `persons`); every use states the year |
| `pub_labour_sex_municipality` | `municipality_code`; `period` (`YYYY`); `sex` (`female`, `male`); `indicator` (`population`, `population_15_plus`, `labour_force`, `economically_inactive`, `employed`, `unemployed`); `value` decimal(18,4); `unit` (`persons`); survey estimates |
| `pub_population_age_sex` | `municipality_code`; `period` (`YYYY`); `age_group`; `sex` (`female`, `male`); `indicator` (`residents`); `value` decimal(18,4); `unit` (`persons`) |
| `pub_active_sex_age` | `period` (`YYYY`); `sex` (`female`, `male`); `age_group`; `activity_key`; `indicator` (`economically_active`); `value` decimal(18,4); `unit` (`persons`); national |
| `pub_active_nationality_occupation` | `period` (`YYYY`); `nationality_group` (`qatari`, `non_qatari`); `sex` (`female`, `male`, `all`); `occupation_key` (published key); `activity_key`; `indicator` (`economically_active`); `value` decimal(18,4); `unit` (`persons`); national |
| `pub_compensation_nationality` | `table_code` (one per survey bulletin); `period` (`YYYY`); `activity_key`; `nationality_group` (`qatari`, `non_qatari`, or `all` where the bulletin publishes a total); `indicator` (`employees`, `compensation`); `value` decimal(18,2); `unit` (compensation is annual); national |
| `pub_students` | `municipality_code`; `period` (school year, `YYYY-YYYY`); `education_level` (published key); `education_type` (published key); `sex` (`female`, `male`); `nationality_group` (`qatari`, `non_qatari`); `indicator` (`students`); `value` int; `unit` (`persons`) |
| `pub_visitor_markets` | `table_code`; `period` (`YYYY` or `YYYY-MM`; a table that holds months as columns is unpivoted to one row per month); `nationality_group` (the published nationality or origin-region group of the visitors, or `all`); `breakdown_key` (other published dimensions, for example hotel rating or mode of entry, or `ALL`); `indicator` (for example `guests`, `arrivals`); `value` decimal(18,2); `unit` (The unit of the three arrival tables is `arrivals` (decision 0324); the hotel table keeps `to_be_confirmed`.) |
| `fdi_projects` | `project_key` string (`fdi_` followed by the first 16 lowercase hexadecimal characters of the SHA-256 of the canonical JSON of the project's published fields); `company` string (Y: the investing company, as published; null when the page leaves it empty); `source_country` string (Y: as published; null when the page leaves it empty); `source_country_iso3` string (Y: through a lead-reviewed crosswalk kept in the uncommitted cache review folder (decision 0108), keyed on source-issued identifiers and the selected source snapshot; null when unmapped); `sector`, `sub_sector`, `business_function` (the page's function field) and `project_type` string (each Y: as published; null when the page leaves it empty); `capex_value` decimal(18,2) (Y: null when the page gives none); `capex_unit` string (Y: `Mn USD` when `capex_currency` is `USD`, including a published zero; null when the currency is empty and capex is zero); `jobs` decimal(18,2) (Y: null when the page gives none; some records give a fraction digit, so the value is not an int); `announced` string (Y: the page gives the day, so the fact's unit is the calendar date, `YYYY-MM-DD`; null when the page leaves the date empty; on a dated record `project_year` equals the date's year and `project_month` equals the date's month minus one, because the page counts months from zero); `location_text` string (Y: as published; null when the page leaves it empty); `municipality_code` and `place_key` (each Y: through the same lead-reviewed identifier-and-snapshot crosswalk in the uncommitted cache review folder, with target membership and the pinned target-resource hash checked; null when unmapped; PUB-27's name map does not serve `fdi_projects`; no name matching or name-derived key; each mapping's lead role, review date and review reference cover both sides, and shared target-resource review flags are not changed); `project_id` int (the page's own identifier, and an input of the release key); `project_year` int (Y: null when the date is empty); `project_month` int (Y: null when the date is empty; the page counts months from zero); `capex_currency` string (Y: null when empty); `lat` and `lng` decimal(15,12) (Y: both null when the page gives 0 and 0); `tags` string (Y: the list as canonical JSON; null when the list is empty); and the other page fields under their own names (DAT-142): the remaining `_id` fields `tech_level_id`, `city_id`, `world_region_id`, `src_country_id`, `fdi_sector_id`, `src_world_region_id`, `src_state_id`, `function_id`, `src_city_id`, `sector_id`, `state_id`, `country_id`, `parent_company_id` and `project_type_id` as non-null int, and the text fields `src_state_name`, `freezone_name`, `city_name`, `state_name`, `src_world_region_name`, `country_name`, `description`, `parent_company_name`, `naics_sub_sector_name`, `src_city_name`, `state_abbr`, `world_region_name`, `parent_company_website`, `fdi_sector_name` and `province` as nullable string, an empty text on any text field loading as null. No field is dropped at loading; every field may appear on the card, in lists and on the map, with the credits, caveat and announced-estimate labels of DAT-142; `caveat_keys` list of strings (required: announced-estimate caveat keys); `provenance` string (required: Public provenance); `publisher` string (required: source publisher); `page_url` string (required: source page URL); `licence_id` string (required: licence identifier); `licence_basis` string (required: basis of use); `decision_record` string (required: lineage decision reference); `terms_sha256` string (Y: null or empty while the terms reading is pending (L-1001); terms reading hash); `terms_url` string (Y: null or empty while the terms reading is pending (L-1001); terms page URL); `retrieved_utc` string (required: source retrieval UTC); `page_sha256` string (required: source page hash); `method` string (required: parser method); `method_version` string (required: parser version); `mapping_coverage` object of string values (required: reviewed or not mapped for each mapped column); `crosswalk_sha256` string (optional: reviewed crosswalk hash, absent when no crosswalk is supplied). These declarations describe existing emitted columns under proposed [decision 0133](decisions/0133-fdi-projects-lineage-and-coverage-columns-in-the-contract.md); every required field other than `terms_sha256` and `terms_url` is not nullable. S2-T12 revised the column list |
| `pub_investqa_record` | The reader writes into the uncommitted cache page records and heading-led block records with their text items, links, order and parent. In this task the release table `pub_investqa_record` still keeps the rule of DAT-143 (no paragraph column). This record does not change the typed record columns, which the release build fills from those cache records. The release table `pub_investqa_record` holds the typed records of the agency's pages under DAT-143; the verbatim text of a page is held by `pub_investqa_page` ([decision 0029](decisions/0029-the-agencys-pages-as-verbatim-quotations.md)), never by this table. Release columns: `record_type` (`sector`, `opportunity`, `incentive`, `incentive_parameter`, `setup_step`, `law`); `record_key` string (lower snake case from the page's path; for an `incentive_parameter`, the package key and the parameter kind joined by a colon); `parent_key` (Y: the sector of an opportunity or the package of a parameter; null otherwise); `sequence` int (Y: the order of a set-up step on its page; null otherwise); `title_en` string; `title_ar` string (Y: null when the page has no Arabic version); `reference` string (Y: a law's number and year as the page states it; null otherwise); `link_url` string (Y: the link a law page gives; null otherwise); `activity_keys` string (Y: semicolon-separated activity spine keys of a sector or opportunity, through a committed, reviewed crosswalk; null otherwise); `parameter_key` (Y: on `incentive_parameter` rows only, one of the four parameter kinds of the break-even card of [07_ECONOMIC_METHODS.md](07_ECONOMIC_METHODS.md), or `other` for a parameter that the calculator does not use); `value` decimal(18,4) (Y: on `incentive_parameter` rows only; null when the page states no number); `unit` (Y: `ratio` for a share from 0 to 1, `qar_per_month` for a monthly amount, or as the page states it for `other`); `duration_months` int (Y: the duration the page states; null when it states none); `as_stated` string (Y: the page's own wording of a parameter, kept for the reviewer's check; screens render template text); `period` (Y: the period the page states for a figure; null when it states none, and the fact then takes the retrieval date); `page_url` string (the page's own address; it joins `pub_investqa_page.page_url`) |
| `pub_investqa_page` | `page_key` string (lower snake case from the page's path, as `record_key` forms it); `page_language` (`en`, `ar`: the language of the fetched page as the page itself states it); `sequence` int (Y: the page's order in the site's own page list; null where the list gives none); `page_title` string (Y: the page's own title as published; null where the page gives none); `page_url` string (the page's own address, shared with `pub_investqa_record.page_url`); `retrieved_on` date (the retrieval date of the fetched snapshot the row is built from, which the explicitly selected manifest of the fetch path names); `page_sha256` string (the SHA-256 of the original fetched page bytes, 64 lowercase hexadecimal characters); `extractor` string (`investqa_page_text@2`, the version of the deterministic extraction that produced `page_text`); `page_text` string (the page's own text, extracted from the archived bytes the hash names and never edited, summarized, translated, cleaned or re-parsed; the release check reads `page_text` with TST-142's text-token scan, the contact scan of decision 0029 item 5 and PRV-72's scan; a page whose text fails one has no row, and the build report names the page key, the check and the reason). The Arabic and English rows of one page carry the same `page_key`, taken from the English page's path; the pairing is the one the page itself declares (its alternate-language link) or, where it declares none, the reviewed page list of OI-181; a page with no declared or listed counterpart is shown in its own language with the missing-page state for the other. A page that states no language, or one that differs from its list entry, is refused per page as in item 5 of decision 0029. |
| `pub_dated_event` | `source_key` string (the admitted registry key); `title`, `location` string (Y: reviewed text, opaque even when numeric; null where the reviewed scalar parser returns null); `start`, `end` string (required reviewed as published; full-match `[0-9]{4}-[0-9]{2}-[0-9]{2}(T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]+)?(Z(?![+-]))?([+-][0-9]{2}:[0-9]{2})?)?`, so `Z`, or an offset, or neither, never both; the strict check of a real date, of one kind and of the order stays); `page_sha256` string (SHA-256 of the verified archived calendar HTML); `as_of` date (the selected v2 observation date); `retrieved_utc` string (the selected v2 observation timestamp); `source_period_first`, `source_period_last` string (Y: exact label of the stored page; null only where the receipt itself holds none). Method `dated_event_rows@v1`, from the selected observation receipt and its replayed archived calendar page; lineage names only calendars used, including when one stands alone. No complete-events claim; titles stay inside the organisation under decision 0255 item 2. |
| `zone_type` | `zone_code` (a zone of `zone`); `area_type` int (Y: 1, 2 or 3, numbered as C17 numbers its types; null unless `type_status` is `typed`); `type_status` (`typed`; `feature_missing` for a zone that lacks a feature and that C17 lists and leaves out; `types_unstable` on every row when the two stability figures do not reach the thresholds of C17); `features_version` string (the version of the reviewed C17 feature list the types were built from); `period` (the reference period of those features, as that list states it); `mean_silhouette`, `mean_adjusted_rand` decimal(5,4) (the release's two stability figures of C17, equal on every row); `source_id` (the `source_registry` row of the reviewed feature list) |
| `access_score_grid` | `grid_key` string (`wp_` followed by the cell's row and column in the grid file `worldpop_qat_2020`, each written as five digits and joined by `_`: one of the grid's own 100 m cells, never a frame cell or a release unit); `lon`, `lat` decimal(9,6) (the cell's centre); `activity_key` (the supply layer of C12, as in `access_score`); `mode` (`walk`, `drive`); `cutoff` int (minutes: one of the cut-offs fixed for the mode by [decision 0106](decisions/0106-c12-parameters-fixed-at-slice-s2.md) item 2: walk 5, 10 and 15 minutes and drive 5, 10 and 15 minutes); `traffic` (`free_flow` only: an hourly time is Simulated); `provenance` (`public` on every row: every input is Public, DAT-91); `demand_weight` decimal(12,4) (`P_i` of C12: the people that the grid file gives the cell for 2020; a weight only, never shown as a population figure; the population by age and sex that is shown is the separate table `pub_pop_agesex_grid`); `status` (`published` on every row, because no row of this Public table is withheld); `score` decimal(12,4) (supply points per 10,000 people within reach, C12 step 2; 0 for a cell from which no supply point of the layer lies within the cut-off, as `access_score` stores for a unit); `suppression_reason_code` (Y: null on every row, because no row is withheld); `period` (`2020`, the year of the grid; the supply points and the routing graph keep their own retrieval dates in `source_registry`); `source_id` (the `source_registry` row of the grid, as on every Public table); `source_ids` string (semicolon-separated and sorted: the `source_registry` rows of every input of the row, that is the grid, its supply layer and the routing graph) |
| `pub_venue_busyness` | `place_id` string (the `pub_place` record of a venue on the build-time list of the source `busy_besttime`); `day_of_week` (`sunday`, `monday`, `tuesday`, `wednesday`, `thursday`, `friday`, `saturday`); `hour` int (0 to 23, local time); `busyness_index` int (0 to 100: the relative busyness of that hour as the source publishes it, never a count of people); `retrieved_on` date (the retrieval date, which a fact from the table takes as its `period` and shows beside the label "BestTime relative busyness"); `provider_updated_on` date or null (the provider's update date of the venue's figures, read by the one stored-forecast query of the run and shown with each figure; null shows "update date not stated", [decision 0031](decisions/0031-venue-busyness-from-a-provider-interface.md) items 4 and 5); `source_id` |
| `pub_night_lights` | `cell` cell (a base cell of `grid_cell`: the public-data build aggregates the monthly product to the frame from whole pixels, none split, and the table is never keyed by release unit); `period` (`YYYY-MM`); `radiance` decimal(14,4) (night-time radiance in nW per cm² per sr, fact unit `radiance_nw_cm2_sr`); `source_id` |
| `pub_place_fsq` | `fsq_place_id` string (the source's own identifier); `name` string; `name_ar` string (Y: null on every row, because the source has no Arabic or other-language name); `category_ids` string (the source's category identifiers in the source's order, joined by a semicolon; empty when the source gives none); `category_labels` string (the source's labels the same way); the reviewed mapping to the `place_category` nodes of section 10 reads the identifiers and is a committed, reviewed configuration, not a column. For `listed_near` and `district_compare`, `place-reads-v2` uses the approved identifiers for the nine kinds from `fsq-map-1`. The product packages this subset and the SHA-256 of the complete reviewed mapping in `eii_product/tools/place_categories.json`. The first matching identifier in source order supplies the category for the requested kind. A place counts once for that kind. At build time, every non-empty source category identifier requires a reviewed mapping, and an unmapped or partly mapped list refuses the build; `lon`, `lat` decimal(9,6); `cell` cell; `source_release` string (the actual date of the newest dated release selected from the root listing at each refresh; runtime registry evidence records that release and every earlier dated snapshot is retained); `licence` string; `date_created`, `date_refreshed`, `date_closed` date (Y: as published, parsed from the file's text; null when the source leaves the field empty); source-given fields only, so that no attribute is invented for a real named place. There is no confidence field and no unresolved flag |
| `pub_comtrade_trade` | One row is one published measure at one complete dimensional key. `source_id` string; `series_role` string (`reporter` or `mirror`); `reporter_code`, `partner_code` and `partner2_code` string (partner2 empty when the source gives none); `frequency` string (`annual` or `monthly`); `period` string (`YYYY` or `YYYY-MM`); `flow_code`, `classification`, `classification_revision` and `product_code` string; `aggregation_level` integer; `customs_code`, `transport_mode_code` and `valuation_basis` string; `measure` and `unit` string, a closed pair from the reviewed mapping; `value` number (exact decimal, null when the source measure is null, never a substituted zero, and never converted); `source_flags` string; `source_version` string; `receipt_sha256` string. Reporter rows keep Qatar as reporter. Mirror rows keep the selected partner as reporter and Qatar as partner. Totals and chapters stay separate aggregation levels. Each row retains its own `classification_revision` from the policy's non-empty, duplicate-free admitted `classification_revisions` set; revisions remain separate in the dimensional key and are never converted, merged or summed together. S2-T26 reads these rows and does not merge them. The precision and scale stay those recorded on the activated policy; an overflow is refused. |
| `pub_pop_agesex_grid` | `grid_key` string (the cell's row and column in the grid files of `worldpop_qat_agesex`, written as for `access_score_grid` with the prefix `wa_`, so that the keys of the two grids never collide: one of the grid's own 100 m cells, never a frame cell or a release unit); `lon`, `lat` decimal(9,6) (the cell's centre, which decides whether the cell lies inside an area, DAT-141); `age_band` string (the grid's own band key); `sex` (`female`, `male`); `people` decimal(18,4) (people in the cell, as the grid gives them); `period` (`YYYY`, the year of the grid); `source_id` |
| `graph_node`, `graph_edge` | section 10 |
| `fact_lineage` | `lineage_id` string (`lin_` plus the table name, with a suffix when one table has several transforms); `table_name` string; `partition_id` string (Y: required for a protected-table home family, null otherwise); `measure` string (Y: `net` or `basic` where the protected table has that dimension, null otherwise); `breakdown` string (Y: required for a protected-table home family and one of `none`, `band`, `housing_class`, `occupation_group_by_band`, `home_municipality`, `side_count_type`, `activity_class_by_size_band`, `cohort` (a `month_change` component), `company_row` (a `register_company_list` row, decision 0022); null otherwise); `family_role` (`single`, `numerator`, `denominator`; Y for a protected-table home family, null otherwise); `source_id` string; `input_class` (`public`, `synthetic`, `simulated`); `transform` string (`module.function@version`); `rules_version_id` string (Y, null for Public tables) |
| `source_registry` | `source_id` string; `kind` (`public_dataset`, `public_document`, `reviewed_config`, `synthetic_feed`, `simulation_output`); `title`; `publisher`; `url` (Y for synthetic and simulated); `licence` string; `licence_basis` string (Y: the basis of use that the registry entry records, [04_PUBLIC_DATA_PACK.md](04_PUBLIC_DATA_PACK.md) section 3.1, `dataset` for a stated open dataset licence, `portal_terms` where only portal terms exist, `provider_terms` for the provider interfaces of PUB-95 and PUB-97 and for the Comtrade keyed interface `un_comtrade` (decision 0040 item 2), and the interface of the relative-busyness source of PUB-101 ([decision 0031](decisions/0031-venue-busyness-from-a-provider-interface.md)), and `owner_decision` for every other source with no open licence covering the use, meaning the owner's decision for a personal, local project ([decision 0026](decisions/0026-public-sources-used-in-full-locally.md)); `licence` records what the publisher states, with the publisher's words and date read also held in document 04; null for synthetic and simulated sources); `terms_words` string (Y for Synthetic and Simulated sources; for Public sources, recorded publisher words or literal `terms to be read`); `terms_read_on` string (Y for Synthetic and Simulated sources; for Public sources, the recorded YYYY-MM-DD calendar date, meaning read on or checked on while unread, or literal `pending`; never derived from `retrieved_on`); `retrieved_on` date; `sha256` string; `commit_allowed` bool; `attribution` string; `public_splits` string (Y: semicolon-separated subset of `sex` and `nationality` that the registry entry declares in `public_splits`, DAT-141; null when it declares none). For a figure from a decision-0017 slug, this `source_id` is the registry key `<source_id>/<slug>` (PUB-85); the fetch metadata keeps the family `source_id` |
| `release_manifest` (loader-materialised store table only) | One row per entry of verified `manifest.tables`: `release_id`; `table_name`; `provenance_class` (`frame`, `protected`, `simulated`, `public`, `graph`, `lineage`, `control`); `file`; `sha256`; `row_count` int; `schema_sha256`; plus the scalar fields of section 8 repeated on every row; and `fc_register_sha256`, nullable, the hash of the `fc_register` entry of `manifest.listed_inputs` repeated on every row, or null when the release lists none (lead ruling L-1509). It has no row for itself. |
| `rules_version` | `rules_version_id`; `parameter_set` (`A`, `B`, `shared`); `rule_code`; `value` string; `unit` string; `description_en` string |
| `suppression_reason` | `code` (upper snake case, for example `BELOW_MIN_EARNERS`, `EMPLOYER_DOMINANCE`, `TOP_TWO_DOMINANCE`, `PERSON_CONCENTRATION`, `REMAINDER_FAILED`); `label_en`; `label_ar` (pending native review); `explanation_en`; `explanation_ar` |
| `survival_report` | `parameter_set`; `table_name`; `partition_id`; `units_total`, `units_published`, `units_pooled`, `units_withheld` int; `earners_published_share` decimal(5,2) (rounded to whole percent) |
| `pub_baci_trade` | `source_version` string (N; configured `source_version: 202601`); `hs_revision` string (N; configured `hs_revision: HS17`); `year` int (N: an integer from the data; configured source selection bounds `period_first: 2017` and `period_last: 2024`; source selection input must match the member year as text; released year is taken from that matching member); `exporter_code` string (N: 1 to `country_width` characters; configured `country_width: 3`; source selection requires exporter and importer in the country dictionary and either equal to configured `qatar_key`); `importer_code` string (N: 1 to `country_width` characters; configured `country_width: 3`; source selection requires exporter and importer in the country dictionary and either equal to configured `qatar_key`); `hs_code` string (N: exactly `product_width` characters; configured `product_width: 6`; must occur in the product dictionary); `value` string (N: non-null decimal string; `total_digits: 19` and `fractional_digits: 18`; unsigned ASCII fixed-point text); `quantity` string (Y: nullable decimal string; `total_digits: 19` and `fractional_digits: 18`; a declared missing quantity is null and a written zero stays present; unsigned ASCII fixed-point text; configured `missing_quantity: ['']`); `value_unit` string (N: configured `thousand USD`); `quantity_unit` string (N: configured `metric tons`); `currency` string (N: configured `USD`); `valuation_basis` string (N: explicit `unknown` when unpublished); `quantity_status` string (`present`, `source_missing`) (N; `source_missing` iff quantity is null, otherwise `present`); `source_id` string (N; fixed `cepii_baci`); `member_sha256` string (N; computed hash of the archive member supplying the row) |
| `pub_baci_country` | `source_id` string (N; fixed `cepii_baci`); `source_version` string (N; configured `source_version: 202601`); `country_code` string (N: 1 to `country_width` characters; configured `country_width: 3`); `source_name` string (N: nonempty after strip); `iso3` string (Y: nullable, only where published; three capital letters, or exactly the group code that the reviewed configuration's closed `iso3_groups` list binds to that country key; configured `iso3_groups` maps `490` to `S19`, `697` to `R20` and `711` to `ZA1`) |
| `pub_baci_product` | `source_id` string (N; fixed `cepii_baci`); `source_version` string (N; configured `source_version: 202601`); `hs_revision` string (N; configured `hs_revision: HS17`); `hs_code` string (N: exactly `product_width` characters; configured `product_width: 6`); `source_description` string (N: nonempty after strip) |
| `pub_gravity_bilateral` | `source_version` string (N; configured `source_version: 202211`); `hs_revision` string (N: the configured marker; configured `hs_revision: not_applicable`); `hs_detail` string (N: records that no revision was inferred; fixed `recorded marker; no revision inferred`); `year` int (N; configured source selection bounds `period_first: 1948` and `period_last: 2021`; source selection input is four ASCII digits and round-trips through the integer representation); `origin_code` string (N: 3 or 5 characters; configured `country_widths: [3, 5]`; source selection requires origin and destination in the country dictionary and either equal to configured `qatar_key`); `destination_code` string (N: 3 or 5 characters; configured `country_widths: [3, 5]`; source selection requires origin and destination in the country dictionary and either equal to configured `qatar_key`); `distance` string (Y: nullable decimal string; `total_digits: 5` and `fractional_digits: 0`, in km; unsigned ASCII decimal text; no exponent form; configured missing input token is the empty string (`missing: ['']`)); `distance_unit` string (`km`) (N); `distance_status` string (`present`, `source_missing`) (N; `source_missing` for a declared missing input, otherwise `present`); `contig` string (Y: configured tokens `0` and `1`; disagreement D1, open (OI-556); configured missing input token is the empty string (`flag_missing: ['']`)); `common_language` string (Y: configured tokens `0` and `1`; disagreement D1, open (OI-556); configured missing input token is the empty string (`flag_missing: ['']`)); `colonial_link` string (Y: configured tokens `0` and `1`; disagreement D1, open (OI-556); configured missing input token is the empty string (`flag_missing: ['']`)); `trade_agreement` string (Y: configured tokens `0` and `1`; disagreement D1, open (OI-556); configured missing input token is the empty string (`flag_missing: ['']`)); `gdp_origin` string (Y: nullable decimal string; `total_digits: 14` and `fractional_digits: 3`, in current thousands US$; unsigned ASCII decimal text; non-negative exponents expand exactly; negative exponents refuse; configured missing input token is the empty string (`missing: ['']`)); `gdp_origin_unit` string (N: current thousands US$); `gdp_origin_status` string (`present`, `source_missing`) (N; `source_missing` for a declared missing input, otherwise `present`); `gdp_destination` string (Y: nullable decimal string; `total_digits: 14` and `fractional_digits: 3`, in current thousands US$; unsigned ASCII decimal text; non-negative exponents expand exactly; negative exponents refuse; configured missing input token is the empty string (`missing: ['']`)); `gdp_destination_unit` string (N: current thousands US$); `gdp_destination_status` string (`present`, `source_missing`) (N; `source_missing` for a declared missing input, otherwise `present`); `source_id` string (N; fixed `cepii_gravity`); `member_sha256` string (N; computed hash of the bilateral archive member supplying the row) |
| `pub_gravity_country` | `source_id` string (N; fixed `cepii_gravity`); `source_version` string (N; configured `source_version: 202211`); `country_code` string (N: 3 or 5 characters; configured `country_widths: [3, 5]`); `source_name` string (N: nonempty after strip) |
| `pub_atlas_country_product_year` | `source_id` string (N; fixed `atlas_complexity`); `source_version` string (N; configured `source_version: 18`); `grain` string (N: `country_product_year`); `hs_revision` string (N: the configured marker; configured `hs_revision: HS92`); `hs_detail` string (N: records that no revision was inferred; fixed `configured revision only; no concordance inferred`); `year` int (N; configured source selection bounds `period_first: 1995` and `period_last: 2023`; source selection input is four ASCII digits and round-trips through the integer representation); `country_code` string (N: exactly `country_width` characters; configured `country_width: 3`; must occur in the country dictionary); `product_code` string (N: exactly `product_width` characters; configured `product_width: 6`; must occur in the product dictionary at configured `product_width`); `measure_key` string (`export_value`, `import_value`, `global_market_share`) (N; configured measures are `export_value` and `import_value`; `global_market_share` is withheld); `finished_measure` string (Y: `total_digits: 12` and `fractional_digits: 6`, and it may be signed with an optional leading minus; signed ASCII fixed-point text; decision 0200 item 4 names the stage that each bound governs; publisher input, 12/0: the committed measure configuration states `total_digits: 12`, `fractional_digits: 0`, `signed: true`, `missing: []` and `unit: current USD`, and these are configured bounds on the publisher files; finished representation, 12/6: the Atlas finished measure retains `total_digits: 12` and `fractional_digits: 6`, where six is the maximum fractional digit count within the twelve total digits of that representation, and it grants no extra fractional places at input and requires no zero padding); `measure_unit` string (N: current USD); `measure_status` string (`present`, `source_missing`) (N; `source_missing` for a declared missing input, otherwise `present`); `member_sha256` string (N: the observed SHA-256 of the plain file supplying the row; never a publisher SHA-256) |
| `pub_atlas_country_partner_product_year` | `source_id` string (N; fixed `atlas_complexity`); `source_version` string (N; configured `source_version: 18`); `grain` string (N: `country_partner_product_year`); `hs_revision` string (N: the configured marker; configured `hs_revision: HS92`); `hs_detail` string (N: records that no revision was inferred; fixed `configured revision only; no concordance inferred`); `year` int (N; configured source selection bounds `period_first: 1995` and `period_last: 2023`; source selection input is four ASCII digits and round-trips through the integer representation); `reporter_code` string (N: exactly `country_width` characters; configured `country_width: 3`; must occur in the country dictionary); `partner_code` string (N: exactly `country_width` characters; configured `country_width: 3`; must occur in the country dictionary); `product_code` string (N: exactly `product_width` characters; configured `product_width: 6`; must occur in the product dictionary at configured `product_width`); `measure_key` string (`export_value`, `import_value`) (N; configured measures are `export_value` and `import_value`; `global_market_share` is withheld); `finished_measure` string (Y: `total_digits: 12` and `fractional_digits: 6`, and it may be signed with an optional leading minus; signed ASCII fixed-point text; decision 0200 item 4 names the stage that each bound governs; publisher input, 12/0: the committed measure configuration states `total_digits: 12`, `fractional_digits: 0`, `signed: true`, `missing: []` and `unit: current USD`, and these are configured bounds on the publisher files; finished representation, 12/6: the Atlas finished measure retains `total_digits: 12` and `fractional_digits: 6`, where six is the maximum fractional digit count within the twelve total digits of that representation, and it grants no extra fractional places at input and requires no zero padding); `measure_unit` string (N: current USD); `measure_status` string (`present`, `source_missing`) (N; `source_missing` for a declared missing input, otherwise `present`); `member_sha256` string (N: the observed SHA-256 of the plain file supplying the row; never a publisher SHA-256) |
| `pub_atlas_cpy_country` | `source_id` string (N; fixed `atlas_complexity`); `source_version` string (N; configured `source_version: 18`); `grain` string (N: `country_product_year`); `country_code` string (N: exactly `country_width` characters; configured `country_width: 3`); `source_name` string (N: nonempty after strip); `member_sha256` string (N: the observed SHA-256 of the plain file supplying the row; never a publisher SHA-256) |
| `pub_atlas_cpy_product` | `source_id` string (N; fixed `atlas_complexity`); `source_version` string (N; configured `source_version: 18`); `grain` string (N: `country_product_year`); `hs_revision` string (N: the configured marker; configured `hs_revision: HS92`); `product_code` string (N: as wide as its declared level; configured `product_width: 6`; with a declared level, length equals that level, from 1 through configured `product_width` 6; without a level column, length equals `product_width`); `source_description` string (N: nonempty after strip); `member_sha256` string (N: the observed SHA-256 of the plain file supplying the row; never a publisher SHA-256) |
| `pub_atlas_cppy_country` | `source_id` string (N; fixed `atlas_complexity`); `source_version` string (N; configured `source_version: 18`); `grain` string (N: `country_partner_product_year`); `country_code` string (N: exactly `country_width` characters; configured `country_width: 3`); `source_name` string (N: nonempty after strip); `member_sha256` string (N: the observed SHA-256 of the plain file supplying the row; never a publisher SHA-256) |
| `pub_atlas_cppy_product` | `source_id` string (N; fixed `atlas_complexity`); `source_version` string (N; configured `source_version: 18`); `grain` string (N: `country_partner_product_year`); `hs_revision` string (N: the configured marker; configured `hs_revision: HS92`); `product_code` string (N: as wide as its declared level; configured `product_width: 6`; with a declared level, length equals that level, from 1 through configured `product_width` 6; without a level column, length equals `product_width`); `source_description` string (N: nonempty after strip); `member_sha256` string (N: the observed SHA-256 of the plain file supplying the row; never a publisher SHA-256) |
| `pub_wdi_benchmark` | `source_id` string (`wb_wdi`) (N: nonempty); `source_version` string (N: nonempty; source selection requires equality to configured `policy.source_version`; inactive source configuration `source_version: WDI Update: November 2026`); `country_code` string (N: nonempty; source selection requires equality to configured `policy.country`; inactive configured selection `country: QAT`, mapped from `Country Code`); `indicator_code` string (N: nonempty; source selection requires membership in configured `policy.indicators`; inactive configured selection `NY.GDP.MKTP.CD`, `NY.GDP.PCAP.CD`, `IC.BUS.NDNS.ZS`); `dimension_key` string (N: nonempty; source selection requires membership in configured `policy.dimensions`; inactive configured selection and constant `total`); `frequency` string (N: nonempty; inactive configured constant `Annual`); `period` string (N: nonempty; source selection requires membership in configured `policy.periods`; inactive configured source selection lists `periods` and `period_columns` explicitly from `1960` through `2025`, mapped from `year_column`); `unit` string (N: nonempty; source selection requires membership in configured `policy.units`; inactive configured selection `current US$` and `Share (proportion) [SHARE]`, bound by indicator in `series_metadata`); `currency` string (Y: nonempty when present; disagreement D3, open (OI-557); inactive configured constant is null); `scale` string (N: nonempty; inactive configured constant `as_published`); `price_basis` string (Y: nonempty when present; disagreement D3, open (OI-557); inactive configured constant is null); `publisher_status` string (`historical`, `publisher_estimate`, `publisher_forecast`, `unclassified`) (N: nonempty; source selection requires membership in configured `policy.statuses`; inactive configured selection `unclassified`, with each selected indicator and period mapped to it); `historical_value` string (Y: exact decimal text, `total_digits: 1000` and `fractional_digits: 1000`, signed; nonempty signed ASCII fixed-point text when present; populated iff `value_status` is `present` and `publisher_status` selects this field; all four value fields are null for `source_missing`; source selection also applies configured `policy.total_digits`, `policy.fractional_digits` and `policy.signed`; inactive source configuration `total_digits: 34`, `fractional_digits: 33`, `signed: true`, `missing: ['']`); `publisher_estimate_value` string (Y: exact decimal text, `total_digits: 1000` and `fractional_digits: 1000`, signed; nonempty signed ASCII fixed-point text when present; populated iff `value_status` is `present` and `publisher_status` selects this field; all four value fields are null for `source_missing`; source selection also applies configured `policy.total_digits`, `policy.fractional_digits` and `policy.signed`; inactive source configuration `total_digits: 34`, `fractional_digits: 33`, `signed: true`, `missing: ['']`); `publisher_forecast_value` string (Y: exact decimal text, `total_digits: 1000` and `fractional_digits: 1000`, signed; nonempty signed ASCII fixed-point text when present; populated iff `value_status` is `present` and `publisher_status` selects this field; all four value fields are null for `source_missing`; source selection also applies configured `policy.total_digits`, `policy.fractional_digits` and `policy.signed`; inactive source configuration `total_digits: 34`, `fractional_digits: 33`, `signed: true`, `missing: ['']`); `unclassified_value` string (Y: exact decimal text, `total_digits: 1000` and `fractional_digits: 1000`, signed; nonempty signed ASCII fixed-point text when present; populated iff `value_status` is `present` and `publisher_status` selects this field; all four value fields are null for `source_missing`; source selection also applies configured `policy.total_digits`, `policy.fractional_digits` and `policy.signed`; inactive source configuration `total_digits: 34`, `fractional_digits: 33`, `signed: true`, `missing: ['']`); `value_status` string (`present`, `source_missing`) (N: nonempty); `source_flags` string (N: empty permitted; inactive configured constant is the empty string); `receipt_sha256` string (N: nonempty; 64 characters, each from 0123456789abcdef; the selected row receives the supplied `receipt_hash`); `source_row_key` string (N: nonempty; the native input adapter sets `native-row-{index}`) |
| `pub_unctad_fdi_benchmark` | `source_id` string (`unctad_fdi`) (N: nonempty); `source_version` string (N: nonempty; source selection requires equality to configured `policy.source_version`); `country_code` string (N: nonempty; source selection requires equality to configured `policy.country`); `indicator_code` string (N: nonempty; source selection requires membership in configured `policy.indicators`); `dimension_key` string (N: nonempty; source selection requires membership in configured `policy.dimensions`); `frequency` string (N: nonempty); `period` string (N: nonempty; source selection requires membership in configured `policy.periods`); `unit` string (N: nonempty; source selection requires membership in configured `policy.units`); `currency` string (Y: nonempty when present; disagreement D3, open (OI-557)); `scale` string (N: nonempty); `price_basis` string (Y: nonempty when present; disagreement D3, open (OI-557)); `publisher_status` string (`historical`, `publisher_estimate`, `publisher_forecast`, `unclassified`) (N: nonempty; source selection requires membership in configured `policy.statuses`); `historical_value` string (Y: exact decimal text, `total_digits: 1000` and `fractional_digits: 1000`, signed; nonempty signed ASCII fixed-point text when present; populated iff `value_status` is `present` and `publisher_status` selects this field; all four value fields are null for `source_missing`; source selection also applies configured `policy.total_digits`, `policy.fractional_digits` and `policy.signed`); `publisher_estimate_value` string (Y: exact decimal text, `total_digits: 1000` and `fractional_digits: 1000`, signed; nonempty signed ASCII fixed-point text when present; populated iff `value_status` is `present` and `publisher_status` selects this field; all four value fields are null for `source_missing`; source selection also applies configured `policy.total_digits`, `policy.fractional_digits` and `policy.signed`); `publisher_forecast_value` string (Y: exact decimal text, `total_digits: 1000` and `fractional_digits: 1000`, signed; nonempty signed ASCII fixed-point text when present; populated iff `value_status` is `present` and `publisher_status` selects this field; all four value fields are null for `source_missing`; source selection also applies configured `policy.total_digits`, `policy.fractional_digits` and `policy.signed`); `unclassified_value` string (Y: exact decimal text, `total_digits: 1000` and `fractional_digits: 1000`, signed; nonempty signed ASCII fixed-point text when present; populated iff `value_status` is `present` and `publisher_status` selects this field; all four value fields are null for `source_missing`; source selection also applies configured `policy.total_digits`, `policy.fractional_digits` and `policy.signed`); `value_status` string (`present`, `source_missing`) (N: nonempty); `source_flags` string (N: empty permitted); `receipt_sha256` string (N: nonempty; 64 characters, each from 0123456789abcdef; the selected row receives the supplied `receipt_hash`); `source_row_key` string (N: nonempty; the native input adapter sets `native-row-{index}`) |
| `pub_weo_benchmark` | `source_id` string (`imf_weo`) (N: nonempty); `source_version` string (N: nonempty; source selection requires equality to configured `policy.source_version`); `country_code` string (N: nonempty; source selection requires equality to configured `policy.country`); `indicator_code` string (N: nonempty; source selection requires membership in configured `policy.indicators`); `dimension_key` string (N: nonempty; source selection requires membership in configured `policy.dimensions`); `frequency` string (N: nonempty); `period` string (N: nonempty; source selection requires membership in configured `policy.periods`); `unit` string (N: nonempty; source selection requires membership in configured `policy.units`); `currency` string (Y: nonempty when present; disagreement D3, open (OI-557)); `scale` string (N: nonempty); `price_basis` string (Y: nonempty when present; disagreement D3, open (OI-557)); `publisher_status` string (`historical`, `publisher_estimate`, `publisher_forecast`, `unclassified`) (N: nonempty; source selection requires membership in configured `policy.statuses`); `historical_value` string (Y: exact decimal text, `total_digits: 1000` and `fractional_digits: 1000`, signed; nonempty signed ASCII fixed-point text when present; populated iff `value_status` is `present` and `publisher_status` selects this field; all four value fields are null for `source_missing`; source selection also applies configured `policy.total_digits`, `policy.fractional_digits` and `policy.signed`); `publisher_estimate_value` string (Y: exact decimal text, `total_digits: 1000` and `fractional_digits: 1000`, signed; nonempty signed ASCII fixed-point text when present; populated iff `value_status` is `present` and `publisher_status` selects this field; all four value fields are null for `source_missing`; source selection also applies configured `policy.total_digits`, `policy.fractional_digits` and `policy.signed`); `publisher_forecast_value` string (Y: exact decimal text, `total_digits: 1000` and `fractional_digits: 1000`, signed; nonempty signed ASCII fixed-point text when present; populated iff `value_status` is `present` and `publisher_status` selects this field; all four value fields are null for `source_missing`; source selection also applies configured `policy.total_digits`, `policy.fractional_digits` and `policy.signed`); `unclassified_value` string (Y: exact decimal text, `total_digits: 1000` and `fractional_digits: 1000`, signed; nonempty signed ASCII fixed-point text when present; populated iff `value_status` is `present` and `publisher_status` selects this field; all four value fields are null for `source_missing`; source selection also applies configured `policy.total_digits`, `policy.fractional_digits` and `policy.signed`); `value_status` string (`present`, `source_missing`) (N: nonempty); `source_flags` string (N: empty permitted); `receipt_sha256` string (N: nonempty; 64 characters, each from 0123456789abcdef; the selected row receives the supplied `receipt_hash`); `source_row_key` string (N: nonempty; the native input adapter sets `native-row-{index}`) |
| `pub_ilostat_benchmark` | `source_id` string (`ilostat_qat`) (N: nonempty); `source_version` string (N: nonempty; source selection requires equality to configured `policy.source_version`); `country_code` string (N: nonempty; source selection requires equality to configured `policy.country`); `indicator_code` string (N: nonempty; source selection requires membership in configured `policy.indicators`); `dimension_key` string (N: nonempty; source selection requires membership in configured `policy.dimensions`); `frequency` string (N: nonempty); `period` string (N: nonempty; source selection requires membership in configured `policy.periods`); `unit` string (N: nonempty; source selection requires membership in configured `policy.units`); `currency` string (Y: nonempty when present; disagreement D3, open (OI-557)); `scale` string (N: nonempty); `price_basis` string (Y: nonempty when present; disagreement D3, open (OI-557)); `publisher_status` string (`historical`, `publisher_estimate`, `publisher_forecast`, `unclassified`) (N: nonempty; source selection requires membership in configured `policy.statuses`); `historical_value` string (Y: exact decimal text, `total_digits: 1000` and `fractional_digits: 1000`, signed; nonempty signed ASCII fixed-point text when present; populated iff `value_status` is `present` and `publisher_status` selects this field; all four value fields are null for `source_missing`; source selection also applies configured `policy.total_digits`, `policy.fractional_digits` and `policy.signed`); `publisher_estimate_value` string (Y: exact decimal text, `total_digits: 1000` and `fractional_digits: 1000`, signed; nonempty signed ASCII fixed-point text when present; populated iff `value_status` is `present` and `publisher_status` selects this field; all four value fields are null for `source_missing`; source selection also applies configured `policy.total_digits`, `policy.fractional_digits` and `policy.signed`); `publisher_forecast_value` string (Y: exact decimal text, `total_digits: 1000` and `fractional_digits: 1000`, signed; nonempty signed ASCII fixed-point text when present; populated iff `value_status` is `present` and `publisher_status` selects this field; all four value fields are null for `source_missing`; source selection also applies configured `policy.total_digits`, `policy.fractional_digits` and `policy.signed`); `unclassified_value` string (Y: exact decimal text, `total_digits: 1000` and `fractional_digits: 1000`, signed; nonempty signed ASCII fixed-point text when present; populated iff `value_status` is `present` and `publisher_status` selects this field; all four value fields are null for `source_missing`; source selection also applies configured `policy.total_digits`, `policy.fractional_digits` and `policy.signed`); `value_status` string (`present`, `source_missing`) (N: nonempty); `source_flags` string (N: empty permitted); `receipt_sha256` string (N: nonempty; 64 characters, each from 0123456789abcdef; the selected row receives the supplied `receipt_hash`); `source_row_key` string (N: nonempty; the native input adapter sets `native-row-{index}`) |

**Guide land prices (DAT-167, DAT-07).** Every `pub_land_price` row has exactly
one form: a non-null `guide_price` with both bounds null, or a null `guide_price`
with both bounds non-null and `guide_price_low` strictly below `guide_price_high`.
The writer refuses every other form with `guide_price_form_invalid`. The key
remains district, use and year. Bounds use the single-price decimal grammar and
scale in QAR per square foot, separated only by one ASCII hyphen, without
whitespace; malformed text retains the reader's field-and-pattern refusal.
The publisher writes the higher price first. The reader takes either order: after
rounding each to the nearest hundredth, the smaller is the lower bound and the
larger the upper bound. It refuses two equal bounds with `guide_price_range_order`
([decision 0259](decisions/0259-the-publisher-writes-the-higher-price-first.md)).
No midpoint, mean or range class is computed.
Each row carries in `geometry` the outline that the source publishes with the
price; a released row without a readable outline stops the build.
`outline_meets_district` is true when that outline shares a point with the
released district of the same key. A pressed point takes a price only from the
outlines that hold it; where two different outlines hold the point, no price is
returned. Where the column is false, the recorded sales of that district, which
are published without an outline, are assigned to neither ground on the map
([decision 0286](decisions/0286-a-guide-land-price-stands-on-its-own-outline.md)).

The source entry's `bulletin_coverage` in `assembly/gis_property_singles.json`
holds counts only, with these closed reasons; they are coverage, never prices.
Every use has a `price_not_published` count, including zero, over distinct source
district numbers, before the licensed-district join. Frame districts absent from
the source are counted separately, never added to a missing-price use count.
Each of the three district-join reasons is written only when its count is nonzero.
The two counts below for districts read and price rows omitted are always
written, even when zero. Released rows plus `price_rows_omitted` plus the five
`price_not_published` counts equal five times `source_districts_read`.

| Guide land price coverage reason | Count |
|---|---|
| `district_number_unmatched` | Source districts without a unique number match in the district map. |
| `district_name_unconfirmed` | Source districts whose English name does not confirm the number match. |
| `district_without_licensed_key` | Source districts with a confirmed number and name but no licensed district key. |
| `price_not_published` | Source districts with an explicit null in the named `use_category`, one count per use. |
| `district_not_in_source` | Licensed frame district keys not represented by a source district number. |
| `source_districts_read` | Distinct source district numbers read before the join. |
| `price_rows_omitted` | Published price rows left out with their district by the join, counting a range as one row and excluding nulls. |

The accident phase record `assembly/accident_zones.json` carries `zone_missing`, a DAT-07 named count by selected year of source records whose `zone` is JSON null: `read`, `passed` and `null` reconcile every record read, and the null count is never allocated to a zone, never a map value and never an accident count.

| Accident phase reason code | Refusal |
|---|---|
| `accident_zone_reconciliation` | The records passed to `pub_accident_zone` plus the explicit-null records counted in `zone_missing` do not reconcile with the records read. |

Places review loaders refuse a repeated `basic_category` in `places_ovt_categories.csv`
with `duplicate_category`, including identical rows. `showcase_areas.yaml` may be empty;
otherwise each `place_key` is unique (`showcase_area_duplicate`), its `source_id` is
`places_ovt` (`showcase_area_source`), and, when supplied, its gazetteer must hold the
same `(place_key, source_id, record_ref)` (`showcase_area_gazetteer_mismatch`). Both the
stage and area-request producer supply `showcase_gazetteer.yaml` for that check.

A flagship candidate may carry `use`, `use_link`, `use_check_date`, `use_reviewer_role` and `use_source_id`; the loader refuses an empty, non-lower-case or unsourced `use` with `use_unsourced`, a `use_link` that is not https with a host with `use_link_form`, a `use_check_date` outside its date form with `use_check_date`, a refused `use_source_id` with `use_source_refused`, an unknown `use_source_id` with `use_source_unknown`, and a `use_` key without `use` with `use_without_value`.

The committed `custodian/publicdata/review/verified_places.csv` names its
verification basis `verification_source`. The loader reads it into the
`source_id` column of the staged `pub_place_verification`. The release producer
checks each basis against `ACCEPTED_SOURCES` (PUB-54) and compares all six
staged fields with the pinned review. In the release, `source_id` names
`verified_places`, the review's Public source in `source_registry` (DAT-107).
Place ID, check date, reviewer role, link and status are unchanged. The basis
remains in the staged input and has no separate release column.

Under PUB-38 and PUB-57, a kept place takes `italian_restaurant` only when its reviewed `basic_category` class is `restaurant` or `italian_restaurant` and its release `taxonomy.primary` is `italian_restaurant`, otherwise retaining its reviewed class, and a place file without `taxonomy` refuses with `taxonomy_missing`.

A `showcase_gazetteer.yaml` row of kind `landmark` may resolve as a reviewed
boundary-district area ([decision 0115](decisions/0115-showcase-landmarks-are-reviewed-district-areas.md)):
its `source_id` is then `bnd_hdx.district`, its `record_ref` stays null, and it
carries a non-empty `members` list of distinct district keys of the licensed
boundary archive with a `member_reason` sentence; the internal record key is
the sorted members joined by `|`, and the row's gazetteer point is the point
on surface of the member polygons' union. The loader refuses an empty,
non-list or duplicated member list (`landmark_members_empty`,
`landmark_member_duplicate`), a missing or blank reason
(`landmark_reason_missing`), a non-null `record_ref` (`landmark_record_ref`),
a non-null `members` or `member_reason` on a row of another source, and a `landmark`
row on a source other than `places_ovt` or `bnd_hdx.district`
(`landmark_source_refused`). At the stage, a member that names no archive
district (`landmark_member_unknown`), one whose polygon is not inside the
frame boundary (`landmark_member_outside`), a repeated archive district key
(`landmark_member_duplicate`) and a stored six-decimal point the member union
or the frame boundary does not cover (`landmark_point_outside`) each refuse
the build. Proposed [decision 0248](decisions/0248-lusail-is-found-where-the-city-is.md)
items 3 to 5 correct the members of Lusail, let a row name the district that carries
its point, and add two refusals; its data repair brings them into the code (OI-568).
For `pub_place_verification` (PUB-52), the required population is the sorted unique
kept food-service ids (`restaurant`, `italian_restaurant` or `food_service`) inside
any showcase walk polygon, plus the explicitly supplied prepared-story ids (empty
pending OI-397). The `food_service` class covers food or beverage service places
outside the PUB-57 restaurant count classes; see proposed decision 0118 items 1 and 2.
The places `build_report.json` adds only `required_verification.by_area` counts keyed
by area `place_key`, and the deduplicated `required_verification.total`, not the ids.
Counts refer to kept records before the verification-dependent display selection;
missing polygons retain pending/blocked coverage and contribute no membership.

For decision 0029 item 2, `investqa_page_text@2` takes text nodes from the one
`main` content region in document order. Its structural exclusion tags are `header`,
`nav`, `footer`, `aside`, `script`, `style`, `svg`, `form`, `input`, `select`,
`option`, `textarea`, `label`, `noscript` and `template`; it also excludes
subtrees marked `hidden` or `aria-hidden="true"`, classes `cookie`, `cookies`,
`consent`, `cookie-banner` and `side-menu` on any element, and the record reader's
reviewed furniture classes on a `section` only, as the record reader applies them.
A `button` inside a heading and outside any `form` is text; a button elsewhere is
not. Block boundaries are `main`, `article`, `section`, `div`, `p`, `h1`
through `h6`, `ul`, `ol`, `li`, `dl`, `dt`, `dd`, `blockquote`, `pre`, `table`,
`thead`, `tbody`, `tfoot`, `tr`, `td`, `th`, `figure`, `figcaption`, `br` and `hr`.
Other elements retain their visible text nodes, including anchors; comments and
link addresses contribute no text. Nodes are NFC-normalized and joined raw in
document order, then a line's whitespace runs collapse to a space and its ends
are trimmed; a line empty after trimming is dropped and a block boundary becomes
one newline.
The column named `extractor` records the extractor version; the record schema
remains `pub_investqa_record.v1` under L-1157. Snapshot inventory order is not
asserted to be the site's own page-list order, so `sequence` is null unless that
source order is recorded. An English alternate-language link supplies the paired
English path key; an unpaired page keeps its own path and language. No pairing is
guessed from a translated title or path.

### District crosswalk review file

`custodian/publicdata/review/district_crosswalk.csv` is the reviewed district-name
contract for `prop_sales` and `prop_resi_units` under ruling L-1725. Its exact header is
`name,municipality_code,district_keys,basis`. `district_keys` is a semicolon-separated
list of frame district keys, each of the form `[A-Z]{3}[0-9]{9}`; a property deal is kept
only when its selected list has one key. `basis` is `two_language_exact` (M1) or
`one_language_exact` (M2).

The reader applies only `normalise_name` whitespace collapsing to both names, then matches
the normalised name and exact `municipality_code`. M1 requires both source languages to
identify the same single key inside that municipality and writes both language rows. M2
requires one language to identify one key and the other to identify none, and writes only
the matching language row. One matching language is therefore sufficient at lookup; when
both match, they must agree. Every key in the file, including keys on rows unused by the
current input, is checked against the actual frame's `district` table before property
assembly or the C14 pin read.

Everything else is unmapped under exactly one of `ambiguous_in_municipality`,
`municipality_conflict`, `unreviewed_variant` or `name_missing`. An unmapped source row
is counted as `unmatched_district` and excluded. A duplicate mapping selected by lookup
and every foreign frame key refuse the build. There is no spelling, article, zone-number, fuzzy, tolerance or
cross-municipality name-only match; such evidence is a review proposal only.

### C8 national census indicator vocabulary

[Decision 0089](decisions/0089-c8-national-census-release-indicators.md)
items 1 to 3 name two additional pairs in `pub_census_national` only:
`private_employed_residents`/`persons` (Private) and
`employed_residents`/`persons` (Total). Both are unaltered Census 2020 Table 76
counts on the uniquely labelled Both Sexes row in column B, with period `2020`
and `source_id` `census_2020_workbook`. They coexist with `est_census` establishment
rows under the existing period-by-indicator key and carry the selected snapshot's
receipt and the versioned producer method. Unknown indicators or wrong units
refuse. Missing sheet, labels, cells or cached formula values refuse; counts must
be finite nonnegative integers and Total must be positive.

These pairs do not amend DAT-128's audit-count list or enable an audit selector.
DAT-128 and PRV-115 still require review and refusal of an applicable unlisted
count; no privacy applicability is decided by this vocabulary.

The following closed lists and placement rules are part of the release schema, not application
conventions.

| ID | Requirement | Conformance test |
|---|---|---|
| DAT-127 | Protected category rows accept exactly these values: `resident_pay.housing_class` is `family_housing`, `labour_accommodation`, `institution`, `unknown`, `other` or `all`; `occupation_pay.occupation_group` is `0` to `9`, `unmapped` or `other`. `other` is a treated leaf and exists only where pooling occurred. This `other` rule is a rule of the labour splits this row names and does not apply to the movement splits (DAT-169). For a primitive in a family with a breakdown, its `all` or band `ALL` row is the derived exact sum of the treated leaves of that family and is not treated again. For a primitive in a family with no breakdown, the applicable `all` or band `ALL` row is itself the one treated leaf. Side counts exist only on band `ALL` rows whose `resident_pay` unit belongs to `rp_housing_count` or whose `worker_pay` unit belongs to `wp_site_count`. | Closed-enum fixtures reject every other value; a second treatment of a derived `all` or `ALL` row fails; a no-breakdown `all` or `ALL` leaf passes and its absence fails; an `other` row of those labour splits without pooled source categories fails, and that test does not apply to the movement splits (DAT-169); side-count rows on any other partition or band fail. |
| DAT-128 | The audit-count indicator and unit pairs in `pub_census_zone`, `pub_population_municipality`, `pub_census_national` and `pub_census_district` are exactly `residents`/`persons`, `households`/`households`, `establishments`/`establishments` and `employees`/`persons`. Indicator names are lower snake case. Any other indicator is not a count and must have status `not_applicable` in `artefacts/attacker_view_public_totals.json` until a release-contract revision adds it to this list. The indicator `employed`/`persons` in `pub_population_municipality`, the source's count of employed people by municipality, is a Public count kept on its source's own geography with its source and year ([decision 0064](decisions/0064-the-narrowing-rows-decided.md) item 15); it is not an audit selector until a release-contract revision adds it to this list, and its status under PRV-115 is set by the privacy design of slice S5 (OI-170), where a count found applicable fails the privacy build as below. The rows of the Public tables that [decision 0017](decisions/0017-public-data-additions-and-public-splits.md), [decision 0019](decisions/0019-forecasts-estimates-scenarios-and-self-serve-sources.md) and [decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) add (`pub_pop_agesex_grid` holds people counts, and `pub_register_snapshot` the register companies present in each month) are reviewed for applicability as [06_PRIVACY_AND_DISCLOSURE_CONTROL.md](06_PRIVACY_AND_DISCLOSURE_CONTROL.md) section 10.4 requires: one found inapplicable is `not_applicable` with its closed reason (PRV-115), and one found applicable fails the privacy build until a release-contract revision lists its count indicator so that it can be enabled (OI-24). Every applicable count row must be representable and enabled under PRV-115; an applicable municipality, district, zone or national row that is absent, unconfigured or cannot be mapped safely fails the privacy build. `pub_census_zone` and `pub_census_district` carry the rows of the census map layers used under PUB-12 and PUB-13 ([decision 0026](decisions/0026-public-sources-used-in-full-locally.md)); nothing fetched from them is committed (DAT-85). | One fixture for each allowed pair passes; a wrong unit, mixed-case indicator, enabled unlisted indicator, absent applicable row, unconfigured applicable row or unsafe mapping fails; a fixture with census-layer rows proves both tables load in both stores with every applicable count row enabled; a row of an added Public table marked `enabled` before a revision lists its indicator fails, and so does one that the review finds applicable. |
| DAT-129 | `rules_version.parameter_set` is exactly `A`, `B` or `shared`. The A and B rule-code allowlist is `min_earners_count`, `min_groups_count`, `min_earners_money`, `min_earners_quartile`, `max_group_share`, `max_top2_share`, `max_person_share`, `min_band_cell`, `round_count`, `round_money`, `min_earners_trend`, `min_panel_devices`, `round_movement`, `audit_headcount_width`, `audit_wage_relative_width` and `money_delta`. `round_movement`, the rounding base of every released presence and flow value, is fixed at the slice S1 gate, with B's base no smaller than A's (PRV-59). The shared rule-code allowlist is `export_parameter_set`, `window_months`, `min_full_month_days`, `situation_windows`, `feasibility_tolerance`, `integrality_tolerance`, `optimality_tolerance` and `outward_bound`. `min_full_month_days` has value `20` and unit `days`; `window_months` has unit `months` and the value fixed at the slice S1 gate (decision 0016 assumes the 24 months of SYN-12); `situation_windows` has the exact unit and value defined in section 7.1. `presence_scale` and `flow_scale` left the list with the presence index (DAT-63). Every listed code occurs exactly once for each applicable parameter set; no other code is accepted. | Exact-set comparison by parameter set; complete shared-rule fixture passes; missing, duplicate, misplaced, unknown, altered-window and wrong-unit fixtures fail. |
| DAT-130 | `suppression_reason.code` is exactly one of `SNAPPED_TO_WHOLE_UNITS`, `PART_OF_AREA_POOLED`, `BANDS_MERGED`, `DEPLOYED_ELSEWHERE_NOT_MAPPED`, `CARRIED_FORWARD`, `POOLED_IN_REMAINDER`, `REMAINDER_FAILED`, `FAILED_THIS_PERIOD`, `DETAIL_NEEDS_LARGER_GROUP`, `SPLIT_NOT_PUBLISHABLE`, `BANDS_NOT_SHARED`, `BELOW_PANEL_MINIMUM`, `NOT_MEASURED`, `OUTSIDE_FRAME`, `NO_FIRM_OR_PERSON_FACTS`, `DIMENSION_NOT_OFFERED`, `AREA_TYPE_NOT_OFFERED`, `NO_TIME_SERIES`, `EGRESS_BLOCKED`, `BELOW_MIN_EARNERS`, `BELOW_MIN_EMPLOYER_GROUPS`, `EMPLOYER_DOMINANCE`, `TOP_TWO_DOMINANCE`, `PERSON_CONCENTRATION` or `BAND_TOO_SMALL`. The release contains one row for each code and no other row. | Exact-set comparison; unknown, missing and duplicate code fixtures fail. Scene fixtures prove `NO_FIRM_OR_PERSON_FACTS`, `AREA_TYPE_NOT_OFFERED` and `BELOW_PANEL_MINIMUM` are representable; a `month_change` fixture proves `CARRIED_FORWARD` is (PRV-123). |

The tables added by decisions 0016, 0017, 0019 and 0023 follow these rules.

| ID | Requirement | Conformance test |
|---|---|---|
| DAT-136 | Every Protected-table row carries one month of the window, `YYYY-MM`, as its `period`, except `month_change`, whose `period` names two adjacent months of the window. The window is `window_months` consecutive months that the `wages.v1` coverage declaration marks complete (DAT-45). Its span is the manifest's `window_period` and the protected `period` of `window_key` (section 8); the monthly periods of the rows are not `window_key` inputs. Partitions are frozen for the whole window and one treatment holds for every month ([decision 0007](decisions/0007-disclosure-control-by-pooling-and-stable-treatment.md)); each month passes every control that a single period passes (PRV-24). A Simulated fact takes the `mobility.v1` observation window as its `period`. No second protected window is built. | Period-format checks per table; a protected row outside the span fails; a `window_period` that differs from the first and last monthly `period` of the protected tables fails; the `window_key` of a monthly release equals the section 8 computation from `window_period` and the four feeds; a second window fails; the differencing attacks across months of [decision 0016](decisions/0016-version-1-covers-the-whole-initiative.md) recover nothing with the controls on. |
| DAT-137 | `month_change` holds one row for each published unit of each protected table (for `home_area_share`, each work unit), each pair of adjacent months and each measure. Cohort counts exist only on the rows of `resident_pay` and `worker_pay` (stayers, joiners and leavers); the rows of `occupation_pay`, `home_area_share` and `outlet_register` are status-only month marks that hold no component and form no additive family, while their changed cohorts are tested under PRV-56 all the same. The openings and closures of register companies are the register's own dates and monthly snapshots, Public counts of DAT-164, never a synthetic cohort ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 12) ([06_PRIVACY_AND_DISCLOSURE_CONTROL.md](06_PRIVACY_AND_DISCLOSURE_CONTROL.md) section 6.1). Its `status` is `published` only when every changed cohort of that unit, table and pair (joiners, leavers and movers at origin and destination, stayers, and the companies entering or leaving a cell of `outlet_register`) passes the cohort tests of PRV-56 and the row is not carried forward with another unit under the rule below; its components are then treated, rounded leaves, so a change is released only where it passes. Otherwise `status` is `carried_forward`; so is, for the same pair of months, the row of every unit of every later partition of the same contributor universe that contains a carried-forward unit, and of the municipality unit and the national unit of the pay partition of the carried-forward unit ([06_PRIVACY_AND_DISCLOSURE_CONTROL.md](06_PRIVACY_AND_DISCLOSURE_CONTROL.md) PRV-16, PRV-55), with all its dependent totals (for a municipality unit of PRV-16 or a national unit, the exact sums of the atoms shown for its units, PRV-55), as PRV-56 requires (for a carried-forward `ha_home` unit, the `home_area_share` row of every work unit with a leaf in it). On a carried-forward row every component is null, and the later month's treated atoms of that unit and tier repeat the earlier month's (PRV-56); the row is the month mark of PRV-123, shown with `CARRIED_FORWARD`. A carried-forward change is never shown as zero or as no change. An empty cohort of a component (stayers, joiners or leavers) is a count of zero, which is below every count threshold: it fails exactly like a non-empty cohort below its threshold, and the row and its containing units are carried forward as above. A published row therefore never holds an empty cohort: an empty cohort is never shown as zero, and never as a withheld component on a published row. A changed cohort that no component releases on its own (movers, contributors whose employer group, band or category changed, and every changed cohort behind a status-only row of `occupation_pay`, `home_area_share` or `outlet_register`) is tested when it is not empty, as PRV-113 item 11 does ([06_PRIVACY_AND_DISCLOSURE_CONTROL.md](06_PRIVACY_AND_DISCLOSURE_CONTROL.md) section 6.1, ASSUMPTION 35). The fixed-composition wage trend of PRV-55 is released as `stayer_wage_index`, only on a `money` or `quartile` tier unit at municipality level or coarser (`unit_kind` `municipality` or `national`): a municipality unit of `rp_all_money`, `rp_all_quartile`, `wp_all_money` or `wp_all_quartile`, so the index is available per municipality, or a national unit of one of those partitions ([06_PRIVACY_AND_DISCLOSURE_CONTROL.md](06_PRIVACY_AND_DISCLOSURE_CONTROL.md) PRV-16). Such a unit holds no cohort leaf: its `stayers`, `joiners` and `leavers` are the exact sums of its published units' treated cohort leaves, and its row is `carried_forward` whenever the row of any of those units is for that pair of months, its pay figures then staying the exact sums of the atoms that the release shows for its units (PRV-55). On every finer unit (`cell`, `merged` or `remainder`) the index is null. No index exists by sector: wage trends by sector come from the public portal's wage series by economic activity, `wage_act` in `pub_wage_table` ([04_PUBLIC_DATA_PACK.md](04_PUBLIC_DATA_PACK.md) section 2.1), never from a protected split, and national by sector is the finest sector view in version 1. No stayer wage bill is released. | Cohort fixtures: a component on an `occupation_pay`, `home_area_share` or `outlet_register` row fails, an `openings` or `closures` column planted in `month_change` among them; a failing joiner cohort gives `carried_forward`, null components and identical treated atoms in both months; an empty joiner, leaver or stayer cohort gives `carried_forward` for its row and the containing units, exactly as a failing one does; a published row that holds an empty cohort, as a zero or as a null component, fails; an empty mover cohort alone gives no `carried_forward` row; a failing cohort in a count-tier unit gives `carried_forward` rows for every containing unit of the later partitions of its universe; a passing fixture gives published components; a `stayer_wage_index` on a `cell`, `merged` or `remainder` unit, on a `count` tier unit or a carried-forward row, where the stayers do not exceed `min_earners_trend`, or where a non-empty joiner or leaver cohort has fewer than `min_earners_money` earners fails, and so does a stayer wage bill column; a published `stayer_wage_index` on a municipality unit of `rp_all_money` whose conditions hold passes; a municipality unit's row published while the row of a unit inside it is carried forward fails, and so does a municipality unit's cohort count that differs from the sum of its published units' cohort leaves; a zero or "no change" rendered for a carried-forward pair fails. |
| DAT-138 | `presence_count` holds one row for every published unit of its partition and every allowed combination of `day_type`, `hour`, `summer` and `segment` (DAT-76). A `published` row has `estimate`, `low` and `high` with `low` ≤ `estimate` ≤ `high`, treated under document 06: panel minimum, complementary suppression and rounding ([decision 0016](decisions/0016-version-1-covers-the-whole-initiative.md) item 7). A `withheld` row has all three null and the reason `BELOW_PANEL_MINIMUM`, whether its feed rows were missing, below the panel minimum or withheld by complementary suppression; the release does not say which. The three segments of one (`unit_id`, `day_type`, `hour`, `summer`) group are published or withheld together. A presence fact is a Simulated count of estimated people; its range is shown by two further facts from the same row, `low` and `high`. Its label reads as estimated people around the location and never names a building, business or place. The table has no pay-band dimension; people present by pay band are the computed figure of DAT-160. Crowd density (unit `people_per_km2`) is computed by `eii_core.calc` from released estimates and unit or shape areas. | Dense-key check; a published row with `low` above `estimate` or `estimate` above `high` fails; a group with mixed segment status fails; a withheld row with a value fails; a label fixture that names a gazetteer place fails. |
| DAT-139 | `flow_hourly` holds published leaves only: an estimate of vehicle trips in one hour from an origin unit to a destination unit, under the panel minimum, complementary suppression by complete origin group and rounding of document 06 (PRV-58, PRV-59). An absent pair has no published flow and is never shown as zero. `traffic_hourly` is computed in the custodian plane by one tested function that assigns released `flow_hourly` estimates to `road_link` under the one volume-delay rule of [07_ECONOMIC_METHODS.md](07_ECONOMIC_METHODS.md) ([decision 0016](decisions/0016-version-1-covers-the-whole-initiative.md) item 8). It reads no protected table and no untreated feed row. A row exists only where the assigned volume is above zero, with `speed_ratio` above 0 and at most 1.000, and the speed it gives back is a whole number of km/h of at least the speed floor of C25; any other link and hour keeps its free-flow time ([decision 0021](decisions/0021-one-speed-for-a-link-and-an-hour.md)). With the default provider (`EII_TRAFFIC_PROVIDER` `simulated`), every flow and traffic fact, and every fact computed for an outline built with `traffic_hourly`, has provenance Simulated through the least-real rule (DAT-91, SYN-54). The optional live provider adds no row to `traffic_hourly` or any other table: its tiles are picture layers from which no numeral is read, and a traffic-aware area is session geometry (DAT-163, ARC-135). | The lineage of `traffic_hourly` names only `flow_hourly`, `road_link` and the method; a fixture that reads a protected table or a feed row fails; a ratio above 1.000 or at 0 fails; a ratio that gives back a speed below the floor, or that is not the rounded ratio of a whole speed, fails; the regression fixture of MTH-89 fixes the assignment; an absent pair rendered as zero fails; a release table, row or artefact built from a provider response fails. |
| DAT-140 | `register_company_list` follows PRV-125 and holds only the columns of 7.3: one row for each register company of `pub_register_company` that has attached records, for the last month of the window only, with its `registration_number`, its `employee_count`, the company's number of employees in that month counted from the attached employment records under DAT-04 ([decision 0022](decisions/0022-real-register-companies-with-a-synthetic-world.md) items 4 and 5), and its `suppression_reason_code`. Where PRV-125 withholds a company's count because its unit's last-month atoms are carried forward, the row stays, with a null `employee_count` and the reason `CARRIED_FORWARD`; a published count has a null reason. It replaces the firm list of named synthetic firms, which decision 0022 retires. Nothing else of the attached records crosses for one company: no column holds a wage, wage bill, pay band, occupation, nationality group, residence, employer group, legal entity, owner, staff, opening or closing month or vault identifier, and no graph node or edge refers to a register company (DAT-101). The `registration_number` is the register's own Public key, never a vault identifier and never a `SYN-` value. It stays in the register file and its kept monthly snapshots, the vault, the release, the serving stores and the API responses, pages and exports that show a company's card or a list ([02_ARCHITECTURE.md](02_ARCHITECTURE.md) ARC-03); no repository file, brief, fixture, log, ledger row, egress record or model payload carries it, and the identifier and egress scans refuse it there (decision 0022 item 8; PRV-72, PRV-103). A company's card and a list show its published fields and this employee count only, or, where the count is withheld, the withholding with its reason and never a zero, and a list is ordered only by tested code over criteria the user can see and change, never by a wage or another unreleased value ([06_PRIVACY_AND_DISCLOSURE_CONTROL.md](06_PRIVACY_AND_DISCLOSURE_CONTROL.md) PRV-125). The employee counts are attacker knowledge in the attacker-view audit, and the attack suite runs the planted cases of decision 0022 item 7. A fact about one register company's employee count is Synthetic and fills only a `register_company` slot (DAT-145). | Column allowlist; a row of another month, a wage, wage-bill, pay-band, occupation, nationality or residence column planted in the table, and a row whose `registration_number` is absent from `pub_register_company`, fail; a published `employee_count` that differs from the attached records' count under DAT-04 fails; a carried-forward row with a null `employee_count` and `CARRIED_FORWARD` passes, and the same row with a planted numeric count, a null count without a reason and a reason beside a published count each fail; a withheld count rendered as a zero fails; a `SYN-` value in any column fails (DAT-83); a registration number of the invented stand-in register planted in an API log, a ledger row, an egress record or a model payload is a hit of the scans of PRV-72 and PRV-103; a planted wage of one company on a card or in a list fails, and a planted released aggregate that isolates one company fails (decision 0022 item 7); an employee-count fact in any slot other than `register_company` fails. |
| DAT-141 | A column `sex` or `nationality_group`, or a `breakdown_key` dimension of either name, exists only in a Public table each of whose sources declares that dimension in `source_registry.public_splits`, copied from its registry entry (PUB-90), apart from the two nationality fields of decision 0022 named below and the movement split columns of DAT-169: `sex` permits a `sex` dimension and `nationality` a `nationality_group` dimension. In version 1 these Public split tables are `pub_wage_table`, `pub_labour_sex_municipality`, `pub_population_age_sex`, `pub_active_sex_age`, `pub_active_nationality_occupation`, `pub_compensation_nationality`, `pub_students`, `pub_visitor_markets` and `pub_pop_agesex_grid`; each keeps the source's own geography and categories ([decision 0017](decisions/0017-public-data-additions-and-public-splits.md) item 5). No worker, residence or company source contract, and no Protected table derived from those records, and no Frame or Control table or case sample file, has a column whose underscore-separated name parts include `sex`, `gender`, `nationality`, `citizenship`, `ethnicity`, `religion`, `language` or `age`, and none of their closed lists holds a sex, gender or nationality value: except employment gender and its authorised protected dimension under decision 0037 and DAT-170; no other such attribute is derived (SYN-13). Movement retains its separate exception ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 16): the split tables of DAT-169 carry `age_band`, `gender` and `nationality_group` as one-way splits, and no other table does. The two exceptions of [decision 0022](decisions/0022-real-register-companies-with-a-synthetic-world.md) item 6 are `employment_spell.nationality_group`, the worker's nationality group in the format of the real records, and `establishment.establishment_nationality`, the register's establishment nationality; a Protected table may carry either as a dimension only where document 06 releases it, under its rules, and with the column named in 7.3. A fact read from a split row has `input_classes` exactly `public` and geography kind `public` or `national` (`area_shape` only in the case below). It is never joined to a synthetic record, used to segment worker, residence or company records, apportioned to an area or combined with a protected figure. The movement generator may use such a figure, summed over the source's own categories, as a cited anchor of its splits ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 16). One case is allowed ([decision 0019](decisions/0019-forecasts-estimates-scenarios-and-self-serve-sources.md) item 22): the sum of whole cells of `pub_pop_agesex_grid` over an area the user chose, where a cell counts when its centre lies inside the area's `requested_shape` and no cell is split. That sum is not an apportionment. Its fact is Public, with `input_classes` exactly `public`, geography kind `area_shape`, no `apportioned_from`, evidence status `observed` as for an exact-shape count of Public points (DAT-147; ASSUMPTION 40), the caveat key `grid_cells_summed`, and its source and year; it is for display only, so it is never a criterion of a rank or fit fact (DAT-134), never a feature (DAT-152), never combined with a protected or Simulated figure and never placed with one in a claim or component. Every generator reads the grid only collapsed across age and sex, as weights, and no generator reads it by sex or age. The movement generator's anchors of SYN-89 are `mob.split_anchor.population_age_sex` from `pop_muni_age_sex` and `mob.split_anchor.visitor_arrivals` from `visitors_markets` ([05_SYNTHETIC_WORLD_AND_SIMULATION.md](05_SYNTHETIC_WORLD_AND_SIMULATION.md) section 3.1), not from the grid, and no worker, residence or company record carries age or sex; employment gender is the exception of decision 0037 (SYN-13). | Schema scan of every contract and release table, with a planted column, `breakdown_key` dimension and closed-list value for each denied part; a sex column on those records or their derivatives fails; a gender column outside DAT-170’s employment and authorised protected dimension fails, and so does a nationality column other than the two of decision 0022 or the movement split of DAT-169; a gender column on a movement split table passes while a gender column outside employment or its authorised protected release fails (decision 0037) (TST-262); an undeclared split in a Public table fails; a split fact with another input class or with a `release_units` or `user_scenario` geography fails, and so does one with an `area_shape` geography unless it is the whole-cell sum of `pub_pop_agesex_grid` with no `apportioned_from`. Planted violations of the exception each fail: a cell split by the shape's edge, a cell counted whose centre lies outside, a sum with `apportioned_from`, a sum without `grid_cells_summed`, a sum from any other split table, a sum used as a criterion of a rank fact, and a sum in the same claim as a protected or Simulated figure. |
| DAT-142 | `fdi_projects` loads every project field that the dashboard page holds ([decision 0017](decisions/0017-public-data-additions-and-public-splits.md) item 6): the columns of 7.3 and every further field that slice S2 finds, added as a nullable column by a contract revision (DAT-120); until then an unexpected field fails the fetch (PUB-07). The release key is `fdi_` plus the first 16 hexadecimal characters of the SHA-256 of the canonical JSON of all 46 published fields as published, and the page's own identifier is loaded as `project_id` and enters that hash. Each fact from it is Public and shows its source and retrieval date through `source_registry`. Every project is shown in full: every field may appear on its card, in lists and on the map, and no field is dropped at loading ([decision 0026](decisions/0026-public-sources-used-in-full-locally.md)). Each card, list and map legend carries collapsed credits naming the agency as publisher, the data gatherer as the page names it, the date read and a link to the dashboard. The page's caveat appears with those credits in its own words: the data "includes estimates of publicly announced projects" and "does not capture all investment projects". Every capex or jobs fact carries that caveat key `fdi_estimates` and is labelled as an announced estimate. Capital and jobs are never added to measured figures or shown beside them without that label. A project fact fills only an `fdi_project` slot or a Public slot of another subject, and is never joined to a register company's attached records, protected or simulated data (decision 0022). No named query filters projects by company name or returns them for a typed company name: they are listed by sector, sub-sector, function, project type, source country, announcement period or geography. Two projects with identical published fields fail the build. Only the fetcher, the parser, the contract and their tests are committed; the tests use a small synthetic page of the same shape with visibly fictional company names, and fetched data stays in `data/` (DAT-85). | Contract fixtures on the synthetic page; an unexpected field, a capex or jobs fact without the caveat or announced-estimate label, a capital or jobs figure added to measured figures or shown beside them without that label, a card, list or map legend without the credits and exact caveat, a field dropped at loading, a join to `register_company_list` or another protected table, a company-name filter and a duplicate project each fail; a repository scan finds no fetched page. |
| DAT-143 | `pub_investqa_record` holds structured records of the agency's sector, opportunity, incentive, set-up and law pages, read through the source `investqa_pages` ([decision 0017](decisions/0017-public-data-additions-and-public-splits.md) item 7, PUB-88): keys, titles, order, references, links and typed incentive parameters, never a page's paragraphs; a page's own text is held by `pub_investqa_page` as a verbatim quotation under [decision 0029](decisions/0029-the-agencys-pages-as-verbatim-quotations.md), one row per page and language, and never in this table. Screen text is rendered by application templates from these records, with a link to each page; the page's own text is rendered verbatim as a quotation with its source, the date read and the link (decision 0029). A figure that a page states for a future period, or as a forecast, is not loaded as a record field or a fact; the verbatim quotation of decision 0029 holds it only as the publisher's own words inside the quotation body. Only the four parameter kinds of the break-even card enter a calculation; any other parameter is listed with its page link as not used by the calculator. A parameter enters a calculation only when the user selects its package; the result carries `user_input`, the caveat `your_inputs` and a lineage naming the parameter's page (DAT-92), and no stored Public figure changes. Only the fetcher, the parser, the contract and their tests are committed, with a synthetic test page of the same shape. | Contract fixtures on the synthetic page; a paragraph column on this table, a forward-looking figure loaded into this table, a parameter kind outside the closed list used in a calculation and an unselected package that changes a result each fail. |
| DAT-151 | `access_score` holds the build-time reachable-access scores of [07_ECONOMIC_METHODS.md](07_ECONOMIC_METHODS.md) C12 (MTH-02): one row for every published `px_base` unit as a demand location and every supply layer, mode, cut-off, presence key and traffic setting of [decision 0106](decisions/0106-c12-parameters-fixed-at-slice-s2.md) items 2 to 6: the supply layers, every activity spine key with a reviewed mapping to a `pub_place` category; the modes `walk` and `drive`; the cut-offs, walk 5, 10 and 15 minutes and drive 5, 10 and 15 minutes; the presence keys, every `(day_type, hour, summer)` that DAT-76 allows; and the traffic settings, `free_flow` for both modes and `hourly` for `drive` only. It is computed in the custodian plane after the privacy engine and the traffic assignment, by the one tested C12 function, from released values only: as demand, the residents present of `presence_count` (segment `resident`, at the row's `day_type`, `hour` and `summer`), summed in step 1 over every demand location of the layer in the frame; the Public supply points of the layer, each located to exactly one `px_base` unit through its base cell (section 1.1). A supply point without a base cell contributes nothing to the layer and is never relocated or silently omitted: it is listed and counted, and the layer carries a limitation line with the count of supply points left out for that reason ([decision 0030](decisions/0030-frame-grid-by-index-ownership-and-two-nullable-keys.md) item 11); and the times of `travel_time_matrix` (DAT-153) at free flow, or at the row's key when `traffic` is `hourly`. A stored score never has a protected demand layer, because it would divide a Public count by a protected count ([06_PRIVACY_AND_DISCLOSURE_CONTROL.md](06_PRIVACY_AND_DISCLOSURE_CONTROL.md) PRV-41), and never puts a Public statistic on a release unit (MTH-56). It reads no withheld presence group, no feed row and nothing outside the release, so it is post-processing of released values. A row is `withheld` with `BELOW_PANEL_MINIMUM` when its own presence group is withheld or when any supply point within its reach draws on a withheld presence group (PRV-58, PRV-122); a withheld group is never counted as zero, and an area summary that draws on a withheld row returns `BELOW_PANEL_MINIMUM`. Every row has provenance Simulated through the least-real rule (DAT-91). A fact read from it has subject `area`; a supply point appears only as its Public category, and no figure is attached to a named place (DAT-145). | The lineage of `access_score` names only `presence_count`, `pub_place` or the reviewed gazetteer list, `travel_time_matrix` and the C12 method; a fixture that reads a Protected table, a feed row or a withheld group fails; a withheld presence group inside a supply point's reach gives `withheld` rows with `BELOW_PANEL_MINIMUM` for every demand location that reaches it, and a score computed with that group as zero fails; the C12 fixture of MTH-66 reproduces; a fixture release whose protected rows, and whose feed values behind a withheld presence or flow group, change gives a byte-identical `access_score` (PRV-124); a `provenance` other than `simulated` and a `walk` row with `traffic` `hourly` fail. |
| DAT-152 | `zone_type` holds the three area types of [07_ECONOMIC_METHODS.md](07_ECONOMIC_METHODS.md) C17, built once per release by its k-means run on the reviewed list of Public features: one row for every zone of `zone`. Every feature is Public and defined the same way for a zone and a drawn shape; no Synthetic, Simulated or Protected figure and no Public split by sex or nationality is a feature (DAT-141), so the table is Public and no such figure is attached to a named zone. `mean_silhouette` and `mean_adjusted_rand` are the release's two stability figures of C17 and are equal on every row. `area_type` is filled only where `type_status` is `typed`; the null of every other row is explained by its `type_status` (DAT-07). A user's area takes its type at request time from the type centres that `eii_core.calc` recomputes from this table and the same features (C17). | Exact-key check against `zone`; a feature read from a Synthetic, Simulated or Protected table, or from a Public split table, fails; rows with different stability figures fail; a null `area_type` on a `typed` row, or a filled one on another row, fails; the three-group fixture of MTH-73 is recovered exactly. |
| DAT-153 | The manifest artefact `artefacts/travel_time_matrix.parquet` holds the travel times that [07_ECONOMIC_METHODS.md](07_ECONOMIC_METHODS.md) C12 uses (MTH-02): for each mode, the network time from the centre of one `px_base` unit's base cell to the centre of another's, for every ordered pair whose time is at most the largest cut-off of C12 for that mode, 15 minutes for each mode ([decision 0106](decisions/0106-c12-parameters-fixed-at-slice-s2.md) item 7). An absent pair is beyond that cut-off or has no route, and C12 gives it no weight. Its columns are `from_unit_id` and `to_unit_id` (`px_base` units); `mode` (`walk`, `drive`); `traffic` (`free_flow`; or `hourly`, for `drive` only); `day_type`, `hour` and `summer` (null when `traffic` is `free_flow`; otherwise one `traffic_hourly` key of DAT-76: every `(day_type, hour, summer)` that DAT-76 allows, [decision 0106](decisions/0106-c12-parameters-fixed-at-slice-s2.md) item 5); and `minutes` decimal(7,2). The release build writes it in the custodian plane after the traffic assignment, on the routing graph of the release, with the free-flow speeds of C25 for `free_flow` rows and the whole link speeds that `traffic_hourly` gives back for `hourly` rows; its times are the itemised route totals of [decision 0021](decisions/0021-one-speed-for-a-link-and-an-hour.md) item 6 over those speeds (the exact sum of the link times and the line of turns at junctions), so they equal the totals that a route shows. A free-flow time is Public and an hourly time Simulated (DAT-91). It reads no protected row, suppressed flow group or feed row (PRV-124). Only a `protected` release lists it in `manifest.artefacts`; like every artefact it is read as a file and never loaded into a store (ARC-43). | The lineage of every fact computed with it names the routing graph's source and, for `hourly` rows, `traffic_hourly`; a fixture that reads a protected table or a feed row fails; a fixture release whose protected rows, and whose feed values behind a suppressed flow group, change gives a byte-identical artefact (PRV-124); a `walk` row with `traffic` `hourly`, and an `hourly` row without its key, fail; two builds from the same inputs give the same artefact digest. |
| DAT-172 | Proposed decision 0088: both release kinds list the six building artefacts of that record item 1 with SHA-256. Artefact lineage binds release, exact path/hash, C47 (MTH-125), fixed method version `v1` and complete Public sources. No table is manufactured. | Inventory, missing artefact, stale hash, unknown/mixed link, missing method/version/source and unchanged table-path tests; P0b proves installed bytes and B3a proves mounted readers. |
| DAT-154 | `access_score_grid` holds the build-time reachable-access scores of the population-grid layer of [07_ECONOMIC_METHODS.md](07_ECONOMIC_METHODS.md) C12, at free flow only (MTH-02): one row for every cell of the grid `worldpop_qat_2020` whose population value is above zero and whose centre lies in the frame, and every supply layer, mode and cut-off of [decision 0106](decisions/0106-c12-parameters-fixed-at-slice-s2.md) items 2 to 4: the supply layers, every activity spine key with a reviewed mapping to a `pub_place` category; the modes `walk` and `drive`; and the cut-offs, walk 5, 10 and 15 minutes and drive 5, 10 and 15 minutes. It is computed in the release build by the one tested C12 function of `eii_core.calc` from Public inputs only: as demand, each cell's grid value `P_i`, summed in step 1 over every cell of the layer in the frame; the Public supply points of the layer; and the free-flow network time from the graph node of the mode nearest the cell's centre to the graph node of the mode nearest each supply point (ties: lower node id, as C25 loads units), on the routing graph of the release. These times are not stored, and `travel_time_matrix` is not read; an hourly time is Simulated, so the table has no hourly row. Every row has provenance `public` through the least-real rule (DAT-91), and a `public_only` and a `protected` release built from the same Public inputs hold the same rows (DAT-70). The table has no `unit_id`: its cells are the grid's own cells, and no row is joined to, apportioned to or summed over release units or frame cells (DAT-74, MTH-56); no Synthetic, Simulated or Protected figure enters it, so it never combines a protected value with a Public figure ([06_PRIVACY_AND_DISCLOSURE_CONTROL.md](06_PRIVACY_AND_DISCLOSURE_CONTROL.md) PRV-41). `demand_weight` is a weight only and is never shown as a population figure ([04_PUBLIC_DATA_PACK.md](04_PUBLIC_DATA_PACK.md) section 2.2). A cell from which no supply point of the layer is within the cut-off has its true score 0, which step 2 of C12 gives, as `access_score` stores it for a unit. An area whose cells all score 0 has the area score 0, as for the Simulated layer, and an area score computed from this table is `NO_DATA` only when the sum of the area's weights is 0, that is when no populated cell lies in the area (C12). No row is withheld, so every row is `published` and `suppression_reason_code` is null on every row. The table is built only when the registry entry of `worldpop_qat_2020` names it among its `release_tables`, which document 04 does for C12 once slice S2 confirms the grid's file; its terms are recorded under decision 0026 and do not bar the release; until then neither release kind holds it, and the grid layer returns `NO_DATA` (MTH-66). A fact read from it has subject `area`; a supply point appears only as its Public category, and no figure is attached to a named place (DAT-145). Its rows enter the public-total inventory of PRV-115 like every Public row. | The lineage of `access_score_grid` names only `worldpop_qat_2020`, `pub_place` or the reviewed gazetteer list, the routing graph's source and the C12 method; a fixture that reads a Protected, Synthetic or Simulated table, `travel_time_matrix`, a feed row or the vault fails; a `public_only` and a `protected` release built from the same Public inputs give a byte-identical table, and so does a fixture release whose protected and Simulated rows change; the C12 fixture of MTH-66, with its two demand locations as grid cells, reproduces 2.5 and 5.83 per 10,000 and the area score of 5.0; a third cell of 1,000 people that reaches neither supply point is stored `published` with the score 0, makes the area score over the three cells 4.0 and has the area score 0 on its own, and an area with no populated cell returns `NO_DATA`; a `provenance` other than `public`, a `traffic` other than `free_flow`, a `unit_id` column, a sum over release units, a row with a status other than `published` or with a null score, a cell with no supply point within reach stored with anything but the score 0, a non-null `suppression_reason_code` and a release whose holding of the table disagrees with the registry entry of `worldpop_qat_2020` each fail. |
| DAT-157 | The four Public tables of [decision 0019](decisions/0019-forecasts-estimates-scenarios-and-self-serve-sources.md) (7.3) are written by `publicdata` inside `./eii build-public` only, never at run time, from the sources `busy_besttime`, `ntl_blackmarble`, `places_fsq` and `worldpop_qat_agesex`; once built they are held by both release kinds (DAT-70), and every row enters the public-total inventory of PRV-115 and is reviewed under DAT-128. A token or key is read from the environment and is never written to a file, a `url` of the registry or manifest, or a log (rule 14, DAT-106). A fact from `pub_venue_busyness` is a Public fact of a `place_public` subject, unit `relative_index`, with the label "BestTime relative busyness", its retrieval date, the provider's update date (or "update date not stated") and the caveat key `relative_busyness_not_people` ([decision 0031](decisions/0031-venue-busyness-from-a-provider-interface.md)); it is a relative index and never a count of people, and no component holds it beside an estimated-people figure. The registry entry of `busy_besttime` has `commit_allowed` false and `licence_basis` `provider_terms`, the provider's terms recorded truthfully as the licence text ([decision 0026](decisions/0026-public-sources-used-in-full-locally.md) item 3, [decision 0031](decisions/0031-venue-busyness-from-a-provider-interface.md); the terms and date read are recorded in document 04, PUB-12): its values stay in the uncommitted public cache, no repository file or test fixture holds a fetched value, its reader is tested on invented answers of the provider's documented shape with fictional venues, with no key and no network, and it is left out of the nightly live fetch. A fact from `pub_night_lights` is night-time radiance, unit `radiance_nw_cm2_sr`, with the caveat keys `night_lights_not_activity` and, for an area figure, `calculated`; the table is keyed by frame cell and built from whole pixels with no split, it has no `unit_id`, no row is put on a release unit, and a figure for a drawn area is the mean of the frame-cell values whose centres lie inside it, each cell counted once (card C36): Public in provenance, Observed in status, never a sum, never apportioned, with no `apportioned_from` and no `grid_cells_summed` (DAT-74). `pub_place_fsq` holds source-given fields only. It is fetched inside `./eii build-public` from the public copy on Source Cooperative (host `data.source.coop`, which joins the allow-list of PUB-03), as geospatially partitioned GeoParquet read without an account; only the files that cover Qatar are fetched, and no secret variable is added for this source (decision 0019 item 21). Each refresh selects the newest dated release through the copy's root listing without an account. Runtime registry evidence records the actual release date, `source_release` holds that folder date on every eligible place, and every earlier dated snapshot is retained. Every non-empty source category identifier requires a reviewed mapping, and the hidden-name inventory runs again on each release. Where a place of the copy disagrees with OpenStreetMap or Overture, which are current, the newer source wins (PUB-102, decision 0064 item 14). Competitors and typical neighbours read `pub_place` and `pub_place_fsq` together, the two never merged (PUB-102). `pub_pop_agesex_grid` is a Public split table whose registry entry declares `sex` (DAT-141); a fact from it is the whole-cell sum over an area, with its source and year. The weather profiles are generator inputs in the public cache and the calibration manifest, not a release table, and the traffic provider's tiles and areas are in no table. The traffic provider has no row in `source_registry`, because nothing of it is fetched into the cache; [04_PUBLIC_DATA_PACK.md](04_PUBLIC_DATA_PACK.md) lists it for its terms and attribution. | Registry and schema fixtures: a `busyness_index` outside 0 to 100, as a `count` fact, or in a component beside an estimated-people figure; a fetched `busy_besttime` value in a committed file or test fixture (repository scan); a `busy_besttime` entry with `commit_allowed` true; a source without an open licence covering the use, other than a provider interface used under `provider_terms`, whose registry entry lacks `owner_decision` as the basis of use for a personal, local project; a live fetch of `busy_besttime` or of a keyed source in the nightly run; a value of `pub_venue_busyness` for a venue whose answer held no figure, or taken from another venue; a field of the provider's answer other than the venue's hourly figures and its update date; a second forecast request or a second stored-forecast query for one venue in one run; an answer of a changed shape that is loaded; a key of `busy_besttime`, or an address that carries one, in a log, receipt, error, cache name, fixture or file; a `busy_besttime` registry entry with empty terms text; a key or token in any `url`, registry row or log; a `unit_id` column or a release-unit row in `pub_night_lights`; a night-lights fact carrying no `night_lights_not_activity`; a `pub_place_fsq` row with an attribute that the source does not give, with no release date in `source_release`, or a release holding the table with no fetched source; a `source_registry` row for the traffic provider; and a `pub_pop_agesex_grid` whose registry entry lacks `sex` in `public_splits` each fail. |
| DAT-168 | The Public tables of the national GIS centre (`pub_rail_plan`, `pub_health_centre`, `pub_zoning`, `pub_address_point`, `pub_parcel` and `pub_poi_comm`, beside `pub_land_price` of DAT-167 and the landmark names that `gazetteer` takes from `gis_landmarks`), `pub_tender` and `pub_district_cooling` ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) items 3 and 10) are written by `publicdata` inside `./eii build-public` only, never at run time; once built they are held by both release kinds (DAT-70), and every row enters the public-total inventory of PRV-115 and is reviewed under DAT-128. The GIS centre's layers are used under `licence_basis` `owner_decision`, the owner's decision for a personal, local project ([decision 0026](decisions/0026-public-sources-used-in-full-locally.md)); the publisher's terms are recorded in its own words with the date read in document 04 (PUB-12, PUB-105); nothing fetched from those layers is committed (PUB-105, DAT-85). The tender source and the district-cooling source, when readable as a visitor under PUB-12, from a host on the allow-list of PUB-03, are used and shown in full in version 1 regardless of their reuse terms (PUB-12, PUB-108). Under decision 0084 items 1 to 3, `tenders_pub` is acquired in a separate `build-public` form; the ordinary assembly records `NO_DATA` with `own_run_pending` and no `pub_tender` until a verified archive is pinned and picked up. Their terms are read and recorded in document 04, with any permission needed for real use listed in document 17. Terms do not prevent a table from being built or make a tool return `NO_DATA`; unfetched sources, unconfirmed files, addresses or schemas, failed checks and sources that cannot be read as a visitor retain their own absence reasons. Each table holds only the fields that its layer or source declares (PUB-105): no utility account number, internal editing field, parcel number or tender reference number enters a release. Every fact from these tables is Public and fills a Public slot only: no Synthetic, Simulated or Protected figure, and no estimate, share or score, is attached to an address point, a parcel, a zoning polygon, a commercial point, a health centre, a planned station or a tender, and no person or household is placed at an address point (DAT-14, DAT-145). A plot is shown only as "permitted by zoning and looks empty": a parcel of `pub_parcel` whose use `pub_zoning` permits, with no address point of `pub_address_point` and no building on it, never as approved, available or for sale (PUB-108). A planned station is shown only as planned. A tender's buying entity is shown as published and never looked up; district-cooling capacity stays on its source's own geography and is never called consumption. Firms per tower ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 6) are Public counts that `eii_core.calc` computes from the companies of the financial centre's register in `pub_register_company`, at the tower or building that a card publishes, otherwise in the company's district: a count of companies only, never a sum of employee counts or of any other figure of their attached records (DAT-140, [06_PRIVACY_AND_DISCLOSURE_CONTROL.md](06_PRIVACY_AND_DISCLOSURE_CONTROL.md) PRV-125). | Fixtures on hand-made layers of each documented shape, with no fetched value: a fetch at run time, a fetched value of a GIS layer in a committed file (repository scan), a layer that asks for a sign-in yet loads a row, an undeclared field, and a planted utility account number, internal editing field, parcel number or tender reference number each fail; a Synthetic, Simulated or Protected figure, an estimate, share or score, or a person or household on a row of these tables or in a slot of one of their features fails; a plot labelled approved, available or for sale, or shown as looking empty while an address point or a building lies on it, fails; a planned station shown as operating fails; a firms-per-tower figure that sums employee counts, and a company counted at a tower that its card does not publish, fail; a table omitted or a tool returning `NO_DATA` because of reuse terms fails; loading an unfetched source or one that fails its checks fails. |
| DAT-169 | The split tables of the mobility feeds and of the release ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 16; PRV-134). `presence_split_hourly` and `od_split_hourly` are the feed tables; `presence_split` and `flow_split` are the release tables. A presence cell is the group of unit (feed: cell), day type, hour and summer with its three segments together (the publication group of PRV-58 and DAT-138); an origin-destination cell keeps the origin, destination and time keys of `od_hourly`. Each row is one split of one cell: a `split_kind`, a `split_value` and the `count`. The kinds are `age_band`, `gender` and `nationality_group`. Each is a one-way split. The presence split counts everyone present in the cell, the three segments together. A flow split counts person trips, on the basis of `expanded_trips` of `od_hourly` (the feed's expanded trips before any conversion to vehicles); its share is over the split's own total; it is never described as, or computed against, the vehicle-trip estimate of `flow_hourly`. For a flow cell the visitors of the cell are those person trips. No two kinds are crossed, none is crossed with `segment`, and no optional path for a cross is built. No row is a person, and no row holds a person, device or trip identifier (DAT-61 stands). `gender` is `male` or `female`. `age_band` is `15-24`, `25-34`, `35-44`, `45-54`, `55-64` or `65+`, chosen so that a public source's five-year age groups sum into them exactly; there is no seventh band. The age split covers every visitor of the cell; visitors under 15 are counted in the split's value `other`, with any pooled band; a share is over the split's own total. The band edges are held in one configuration value, so that they can be remapped to the operator's format without changing the generator or the screens (OI-148: confirm the bands when the operator's data arrives). `nationality_group` is the closed list of the worker records, in the format of the real records (decision 0022 item 2), and, for movement only, one more value, `international_visitors`. Each kind's closed list gains the value `other`. `split_value` is a value of the kind's closed list or `other`. In the age split `other` exists wherever a visitor under 15 is present, with or without a pooled band, and its label says "under 15 or pooled"; for `gender` and `nationality_group`, `other` exists only where pooling occurred. DAT-127's test of `other` rows (an `other` row without pooled source categories fails) is a rule of the labour splits and does not apply to the movement splits. Each feed row carries `panel_devices`, the panel basis of the value, and the count on the expanded basis of its parent table. The split feed tables `presence_split_hourly` and `od_split_hourly` hold rows only for cells that their count table keeps. A presence cell is kept when all three segment rows of its group are in `presence_hourly`; a group with a segment row omitted has no split rows. An origin-destination cell is kept when its `od_hourly` row is. Within a kept cell every split value is written with its count and `panel_devices`, the values below the minimum included. A split feed row never leaves the custodian plane; the release build pools and suppresses under PRV-134, and no released value is below its family's minimum. A feed split count crosses only as the treated, rounded `count` of `presence_split` or `flow_split`, and the split rows' `panel_devices` never cross (DAT-63). Each split value is a leaf of its presence or flow family under that family's own rules (the panel minimum `min_panel_devices`, the rounding base `round_movement`, complementary suppression). Within one kind of one cell, values below the minimum are pooled into one value `other`; if `other` is still below it the smallest remaining value joins, until it passes, else the kind is withheld for the cell. No value is withheld alone. A kind is published whole (with `other`) or withheld whole for the cell, and `status` is the same for every value of that kind in that cell. A kind with fewer than two values left beside `other` is withheld, and a split is never shown as `other` alone. The values with `other` sum to the split's own total; a share is over that total and is not stored. A split row carries no range of its own. The pooled value is named `other`. The worker group names are the list of [decision 0241](decisions/0241-what-the-world-build-may-read-of-the-owners-calibration-set.md) item 6; the additional values stay. | A planted person, device or trip identifier, a planted cross of two kinds, a planted cross with `segment`, a value outside its closed list, which admits `other` and nothing else, a worker-record list that gains `international_visitors`, and a share stored or computed from an unreleased count each fail. A gender column on a worker, residence or company table fails while these tables pass (TST-262). A planted recoverable value fails, and a planted value withheld or published alone below the minimum fails (TST-260). A flow split described as, or computed against, the vehicle-trip estimate of `flow_hourly` fails. A split feed row without `panel_devices` fails, and a release column that holds a split row's `panel_devices` fails. A kept cell that omits a split value below the minimum fails: for each kind of a kept cell the feed counts sum to the cell's expanded total (`expanded_presence` of its three segments, or `expanded_trips`), and a kind that does not sum to it fails. A split row for a cell that its count table omitted fails, and a split feed row that leaves the custodian plane fails. |

`unit_id` is `<partition_id>:<kind>:<n>` (kind `c`, `m`, `r`, `u` or `n`, with `u` for a
`municipality` unit: the terminal `ha_home` unit or a unit of the municipality level of the four
pay partitions; `n` a six-digit sequence ordered
by the smallest member cell), for example `rp_all_money:m:000042`. Partitions and tiers: document 06.
Derived statistics (mean, median band, quartile bands, shares, crowd density, apportioned figures and
changes between months) are computed by `core` from primitives with thresholds from `rules_version`
([07_ECONOMIC_METHODS.md](07_ECONOMIC_METHODS.md)).
A ratio statistic is one of the mean wage or the coverage, irregular or deployed-elsewhere shares.
Its numerator and denominator come from columns of the same stored rows: one table, one partition,
one unit set and one measure where the table has measures. Those columns may belong to two additive
families, and `fact_lineage` names both with `family_role` values `numerator` and `denominator`.
This closed list, the one closed presence/pay case of DAT-160, and the talent ratio of card C39 (DAT-165, PRV-127) are the only exceptions to one home family per figure (PRV-30).
The talent pool and the competing demand of DAT-165 each name one home family.
The talent ratio is the quotient of those two released figures, and its lineage names both tables (DAT-94).

#### BACI columns and source chain (S2-T24)

All keys are non-null strings except `year`, an integer from the data. Trade
columns additionally hold `value` (non-null decimal string), `quantity` (nullable
decimal string), `value_unit`, `quantity_unit`, `currency`, `valuation_basis`
(explicit `unknown` when unpublished), `quantity_status` (`present` or
`source_missing`), `source_id` and `member_sha256`. Country columns additionally
hold `source_id`, `source_name` and nullable `iso3`, only where published.
Product columns additionally hold `source_id` and `source_description`.
Leading code zeros and accepted decimal text are preserved unchanged.
For the exact native BACI headers recorded under document 04 **BACI pending identity and coverage (S2-T24)**, trade/product HS revision comes from the reviewed configuration. The native country ISO2 column is validated but not added to the release columns. A published country ISO3 is three capital letters, or exactly the group code that the reviewed configuration's closed `iso3_groups` list binds to that country key; it is kept as published. Any other value refuses `iso3`, and a listed key whose code is not published refuses `iso3_groups_unused`. The closed text member `Readme.txt` is byte-checked and hashed, without a row count. Unknown row counts stay null in pending configuration and cannot activate parsing; the first-fetch accounting path remains pending.

The lead's first read of 2026-11-29 measured `total_digits: 19` and
`fractional_digits: 18` for both value and quantity. A country code is 1 to
`country_width` characters and a product code exactly `product_width`. Count every written digit,
including leading and trailing zeros. Accept unsigned ASCII fixed-point text
only, no exponents, signs, whitespace, nonfinite text, floats or rounding.
Declared missing quantity becomes null; zero stays present. Units are configured
from the source, never inferred or converted. Inventory, dictionary hashes,
member hashes/headers/counts, raw/selected/excluded counts and year/partner/product
coverage bind to the selected complete manifest. Absence never becomes zero.

`contracts.read_selected` verifies the selected manifest, archive and output
hashes and reparses every row before returning typed tables. `source_registry`
uses `source_id: cepii_baci`, kind `public_dataset`, publisher, page, licence,
basis, retrieval date, selected manifest hash, false commit flag and attribution.
Every table has a `fact_lineage` binding to
`eii_custodian.publicdata.baci.parse.parse_archive@v1`; its input class is `public`
and protected partition, measure, breakdown, family role and rules fields are null.
The manifest connects this binding to the archive and dictionary/member hashes.
No latest-file discovery or successful-fetch inference from a registry row is allowed.

#### Gravity and Atlas columns and source chain (S2-T25)

Gravity bilateral columns hold `source_version`, `hs_revision`, `hs_detail`,
`year`, `origin_code`, `destination_code`, `distance`, `distance_unit`,
`distance_status`, `gdp_origin`, `gdp_origin_unit`, `gdp_origin_status`,
`gdp_destination`, `gdp_destination_unit`, `gdp_destination_status`, `contig`,
`common_language`, `colonial_link`, `trade_agreement`, `source_id` and
`member_sha256`. The three measures are nullable decimal strings. Each has a
configured unit and a status of `present` or `source_missing`. The four flags
are configured tokens. Country columns hold `source_id`, `source_version`,
`country_code` and `source_name`. `hs_revision` is the configured marker and
`hs_detail` records that no revision was inferred. Atlas
country-product rows hold `source_version`, `grain`, `year`, `country_code`,
`product_code`, `measure_key`, `finished_measure`, `measure_unit`, `measure_status`,
`hs_revision`, `hs_detail`, `source_id` and `member_sha256`. Atlas
country-partner-product rows hold `reporter_code` and `partner_code` in place
of `country_code`, with the same measure and lineage columns.

Under [decision 0150](decisions/0150-atlas-source-measures-in-one-finished-measure.md)
option B, `measure_key` holds one closed configured token, the source column
name: `export_value` or `import_value` for both grains, and
`global_market_share` for the country-product grain only. Each configured
measure's own source column supplies its row's `finished_measure`,
`measure_unit` and `measure_status`. There is no averaging, conversion or
substitution among columns. A measure with no configured unit has no released row.

Dictionary rows
record `grain`, `source_name` or `source_description`, and products also record
`product_code`. Every Atlas dictionary row also carries `member_sha256`.
An Atlas country code is exactly `country_width` characters; every product dictionary row is kept, with its code as wide as its declared level, read from a configured withheld column that is never released.
A trade row's product code is exactly `product_width` characters, at that level.
For Atlas, this column holds the observed SHA-256 of the plain file supplying
the row: the dictionary file or the grain's own split file. Each plain file is
its own member; this hash is never a publisher SHA-256. The fixture schema is
not the publisher's schema.

The lead's first read of 2026-11-29 measured Gravity distance limits of
`total_digits: 5` and `fractional_digits: 0`, in km; each GDP measure allows
`total_digits: 14` and `fractional_digits: 3`, in current thousands US$.
The publisher documentation supplies the units; the first-read record and
its documentation digest are recorded in the Gravity configuration.
Gravity measures accept unsigned ASCII decimal text; each GDP measure declares
a non-negative exponent form, expanded exactly to plain decimal text and counted
per measure in `exponent_expansions` before the shared digit checks. Negative
exponents fail. The empty field is the declared missing token and becomes null;
a written zero stays present. Count every written digit, including leading and
trailing zeros. The Atlas finished measure retains `total_digits: 12` and
`fractional_digits: 6` and may be signed with an optional leading minus.
Undeclared exponents, whitespace, nonfinite text, floats and rounding fail.
Units and the HS revision come from configuration. No concordance is inferred.
A narrower year selection records the excluded years; it does not fill them.

`contracts.read_selected` verifies the selected manifest, every finished
archive and every output hash, then reparses before returning typed tables.
For Atlas it instead verifies every selected plain file's observed SHA-256,
publisher byte size and MD5, final host and reviewed URL, reconstructs the
receipt, and reparses the union before returning typed tables.
`source_registry` uses `cepii_gravity` or `atlas_complexity`, kind
`public_dataset`, publisher, page, licence, basis, retrieval date, selected
manifest hash, false commit flag and attribution. Lineage binds to
`eii_custodian.publicdata.gravity.parse.parse_archive@v1` or
`eii_custodian.publicdata.atlas.parse.parse_files@v1`. Input class is
`public`. Protected partition, measure, breakdown, family role and rules fields
are null. No latest-file discovery is allowed. Gravity identity is recorded in
its confirmed configuration; the Atlas file selection is recorded in its
confirmed configuration (records round of 2026-12-05); under decision 0064
item 22, the Atlas registry row is activated and `publisher_mapping` stays
`pending`, with the lead's ordinary live read still to come.

### S2-T29 cached page and awards contracts

These are custodian cache contracts under section 7.3, not new release-manifest
entries. The retained v1 table contract supports existing archived inputs.
`page_acquire.fetch@v2` binds a closed reviewed parser kind:
`xlsx_sheet`, `embedded_json`, `html_blocks`, `html_table`, `arcgis_query` or
`fc_company_cards` (S2-T36).
A source cannot be redeclared under another parser kind to bypass its guards.
The supplier row is `refusal` only under decision 0026 item 2 and lead ruling
L-899: it records the dated access refusal without opening any request.
Under lead ruling L-914, its data and terms URLs remain non-fetched evidence
metadata on hosts outside PUB-03. Only the host allow-list check is exempt for
this closed refusal kind; scheme, credential, schema, receipt and source-kind
checks still apply. Fetching rows receive no exemption.

A v2 table retains `version`, `source_id`, typed `rows`, ordered `inputs`,
`as_of`, optional `publisher_date`, `period_first`, `period_last`, `retrieved_utc`,
`method`, `provenance: Public`, `completeness: unknown` and per-page `coverage`.
The snapshot's `as_of` is its own UTC retrieval date; missing or malformed dates
refuse. A publisher date is separate provenance and never supplies the period.
Periods are observed row periods or both null when no period field is declared
(document 04 section 3.1; L-900). An input without a measured table count has null `row_count`, never zero;
the parsed table count comes from its validated rows. Each input has an explicit confined archive key,
identity, body hash, upstream hash, representation, extension and reviewed URL.
Consumers select a reviewed table hash and verify every input receipt and hash;
symlinked input folders or children refuse before an input read.
no directory scan or newest-file choice is admitted.

HTML inputs remove hidden form credential controls through the HTML parser before
archiving. The original received bytes have their own `upstream_sha256`; the
archived representation has its own hash and `form_secret_removed` label. The
SharePoint discovery response archives a `reviewed_projection` of URL, string
length converted by code, and publisher modification metadata, excluding expanded
personal metadata. It never claims that projection is the full response. Original
workbook and field-restricted school responses retain their own bytes. QNCC stays
held pending its missing nested schema and a safe input representation: its full
script contains credential-bearing and person-related fields outside the table.
No credential is cached or used to make another request.

Workbook declarations bind sheet name, relationship, sheet id, part, exact header
cells, merged ranges, annual and quarterly coordinates, blank and footer rows.
Only insurance accepts formula cached results; formulas are never evaluated,
and missing cached results refuse. Awards intake retains its formula refusal.
The first declared quarterly row may be any quarter and must carry its year.
Later quarters in that year advance one quarter with an empty year cell. A later
Q1 must follow Q4 and carry the immediately following year; any gap refuses with
`schema_missing` before the parser returns periods.
Manateq declares both Pricing layouts
and each location's tariff or `no tariff on page` state; the latter yields no
rate, never zero. Rates accept whole-number text followed by QR only.
Classified activity sections are siblings bound by the argument N of
`openCompanyDataModel(N)` to `CompanyData-N`, never row order. Supplier expiry
comes from its heading; contractor expiry comes from its row. Registration pairs
are retained verbatim, with their part meanings unconfirmed.

School queries request only the seventeen reviewed fields, closed `where=1=1`,
`orderByFields=objectid` and bounded offsets/counts at most `maxRecordCount`.
A non-allow-listed field refuses before even the metadata request; response
extras refuse before any archive write. Counts, unique ordered object ids and
the final false `exceededTransferLimit` must agree. Capacity, enrolment, catchment
and press-seat claims remain forbidden. Public split uses retain PUB-90.
The query response envelope permits only `objectIdFieldName`, `geometryType`,
`spatialReference`, `hasZ`, `hasM`, `fields`, `features` and
`exceededTransferLimit`, as evidenced by the supplied school query reading.
The cached count envelope permits only `count`. Any other top-level member
refuses with `school_field_refused` before processing or retaining the response.
Related discovery, page, count, terms and parsed objects publish as one staged
source tree; acquisition or final validation failure preserves the old tree.
Actual acquisition maxima and observed row bounds remain lead evidence, never
helper counts promoted into limits.

The retained version-1 school capture seam requires initial/final URLs and
ordered redirect URLs, capture tool, UTC capture date, raw SHA-256, verified
issuing-intermediate DER hash and exact host, TLS verification enabled, and
visitor access. Every URL must pass the normal allow-list and reviewed URL set.
No browser is installed or operated by this adapter. Missing evidence records
a dated technical failure. Capture admission is not reachable from the eight
version-2 declarations: their `page_acquire.fetch@v2` path has no capture intake.
Only the school directory's normal fetch attempt uses the browser user agent;
terms reads, other pages and award proofs retain the default agent.
The four page pin hosts are `www.qcb.gov.qa`, `monaqasat.mof.gov.qa`,
`www.edu.gov.qa` and `myschools.edu.gov.qa`. An initial request or redirect to
one of these hosts without a page-request scope or valid legacy pin refuses
with `certificate_chain_incomplete` before constructing an opener or redirected
request. The stream and attempt openers unconditionally refuse these hosts,
even inside a page scope, before constructing any opener. Pins loaded for page
requests must name one of these hosts and belong to the row's reviewed URL hosts.
The file must decode, by itself in an empty client trust store, to exactly one
non-self-signed authority certificate; the stored DER must match the file exactly.
The pin completes the chain; it does not restrict the issuer. System-root chain
validation and hostname verification remain required, with partial-chain trust
cleared in both page and tender contexts. A supplied context with partial-chain
trust enabled is refused. The existing legacy pin validation remains.
A supplied SSL context alone
does not constitute a legacy pin. Under lead ruling L-921, the tender adapter
forwards the registry's `chain_intermediate_sha256`, already checked against the
chain file by `chain_context`, through `open_https`'s keyword-only
`legacy_chain_sha256`. This unscoped initial-request bridge requires both a
verifying SSL context and a complete hexadecimal SHA-256 string; absent or
malformed pins refuse before opener construction. The existing disabled-context
`unreachable` refusal keeps its precedence. The injectable tender seam retains
its original signature: a context-local scope binds the checked hash to that
exact SSL context and tender host, and resets on success or exception. Only
`singles/tenders.py` may supply the new argument, enforced by a source AST guard.
Under lead ruling L-927, that guard scans every Python file under `custodian/src`
outside the tender adapter: it refuses the argument's keyword or string constant,
`**` expansion into `open_https` or `_open_https` by name, attribute or imported
alias, references to `_TENDER_CHAIN`, and imports or attribute uses of the tender
wrapper. Only the `legacy_chain_sha256` argument node of the `open_https` function
definition in `fetch/transport.py` remains allowed. Imported names retain all
possible bindings; any protected binding makes the name or attribute chain a hit.
Separate planted callers cover literal and variable keyword expansion, aliases,
external tender scope and wrapper access, wrapper imports and string-literal
keys used in runtime lookups or construction. Computed nonliteral keys are not
independently recognised; keyword expansion at a recognised opener is refused.
This is a source boundary; runtime refusal does not inspect callers or signatures.
Dynamic imports through `importlib.import_module`, `__import__`, or equivalent runtime mechanisms are outside this AST caller boundary and require code review.
Wrapper lookup through `getattr` or another runtime attribute mechanism that is not a direct AST attribute chain is outside this caller boundary and require code review.
Assignment-only aliases and other aliases requiring data-flow analysis are outside this caller boundary and require code review.
`exec`, `eval`, and runtime-generated source are outside this AST caller boundary and require code review.
The legacy hash never authorizes a redirect:
without page scope or a valid current pin, every redirect to a page pin host,
including the tender host itself, still refuses before hop recording or
redirected-request construction. See OPEN_ITEMS.md,
**S2-T29 fix pass 6 — legacy tender pin scope**, for the offline resolution and
remaining live-evidence and independent-review limits.

`awards.ingest_awards@v1` reads a hash-pinned file from the uncommitted intake folder
`data/public_cache/intake/awards_owner_scrape/`. Its reviewed aggregate profile
names the original columns and their string/integer/number types, format, sheet and company,
registration, value and date columns; no real profile or row is committed here.
CSV and OOXML cells are supported; a formula cell is read by its cached value and one without a cached value refuses; unknown structures refuse.
Aggregate-profile row and dated-row counts remain leads; measured counts always
come from the admitted bytes. The intake manifest names `file`, `sha256`, `seed`
and `register_selections`. Each register selection names an archived public
register key and identity, JSON-records or CSV-records format, and the registration
and name columns. The receipt retains those input hashes; no inline register
rows are accepted by this manifest. The registers handoff produces these register selections from the pinned projection bundle, one record per card with the English name when present, otherwise the Arabic name, under the keys `biz_register/projection` and `fc_register/projection`.
Each row keeps `original`, typed `parsed` cells, `normalised_date`, `report_url`
and `retrieved_utc`. Original blanks remain blank; parsed empty numeric cells
are null, never zero. Every row requires a valid UTC retrieval timestamp before
proof checks or publication. Dates use day/month/year; invalid dates are counted.
The summary records row count, dated/invalid/blank counts, date range and unknown
completeness. The original scrape date is distinct from the intake UTC date.

The `awards_owner_scrape` archive registry receipt carries `award_check`, labelled
by `award_check_scope: sample`: lead
seed, distinct nonblank URL frame count, selected count, matched/mismatched/failed
counts, match rate, incomplete status and per-link result. Above thirty links the
seed selects exactly thirty without replacement; otherwise the sample uses the
whole frame. Sample outcomes are derived from the full check without another fetch.
The rate is matching selected links divided by all selected links, including
failed fetches; an empty frame has null rate. Short frames and failed fetches
are incomplete. Only transport or bounded-read failures count as failed fetches.
The shared `open_https` transport classifies a response-body `HTTPException`
(including `IncompleteRead`) as `TransportFault("unreachable")`, with no upstream
diagnostic text; keyed requests retain the same closed fault. Existing registry
sources now retry this mid-body failure and record `unreachable` after the
existing attempt limit, instead of letting it crash the build. Award proofs use the same retries, count an exhausted read as a failed fetch with its closed reason and mark the check incomplete. Certificate refusals retain their exact closed reason even when
raised by the redirect guard before a redirected send;
blocked or unreviewed URLs/redirects, pin and TLS refusals, and archive integrity
failures refuse the intake with their closed reason. There is no passing threshold. A duplicate proof link must agree
with every intake row using it: each intake winner must match a row in the
complete awarded-company table. One or more winner rows are retained; an empty
award table refuses. Under [proposed decision 0095](decisions/0095-award-pages-without-an-award-section-or-date.md)
items 1 and 2, a page without an award section returns the closed
`[{"proof_outcome": "proof_award_absent"}]` marker only with zero exact award
headings, every h3's complete stripped text in the declaration's closed
`shape.sections[*].heading` list and exactly one awarded-date span. Unknown or
prefix-only headings, multiple award headings and missing or duplicate date
spans still refuse `schema_missing`. The four production non-award headings
were supplied by the lead in declaration commit `1efc5438`. The table is bound to
its preceding award heading, excluding the
opened-bids table, and the award date is read from `span#lblAwardedDate`.
With a nonempty award table an empty or whitespace-only date is null and carries
`proof_date_status: proof_date_absent`; a set date has no marker. Nonempty
malformed dates still refuse `snapshot_date_missing`. The proof reader preserves
the date (null becomes empty text) and marker; it and the checker refuse
`schema_missing` for an unknown marker or inconsistent date/marker pair. The
comparison still uses only company, registration and approved value, never the
date. A per-link marker is recorded beside the result, never as a comparison
reason, so date absence alone changes neither match nor mismatch.
The registration match report retains every original
row and its match/refusal reason. Registration equality precedes exact company
name equality after the closed normalization in document 04, section 2.4.
Whitespace-only registrations never match, and duplicate register entries remain
ambiguous. Awarded values never become turnover or sales, and identifiers stay in
the custodian matching boundary. Release consumers remain separate tasks.

Under decision 0064 item 41, amended by [decision 0088](decisions/0088-award-proof-check-over-the-real-formats.md) items 2 to 5, the same receipt also carries `award_links`, with
`method: awards.report_links@v1`, `scope: all_links`, the sorted distinct nonblank
`report_urls`, `distinct_frame_count`, `checked_count`, `matched`, `mismatched`,
`failed_fetches`, `matched_name_not_compared`, `intake_value_absent`,
`proof_value_absent`, `proof_mismatch`, `proof_award_absent`, `proof_date_absent`, `match_rate`, `incomplete`, `status` and `results`. Every link is
checked once, with results in URL order, through the existing bounded retry reader and reviewed proof scope.
S2-P46 adds the per-link acquisition and offline replay contract of
[proposed decision 0091](decisions/0091-award-proof-acquisition-and-offline-replay.md)
items 1 to 6: proofs survive a shape refusal, are rehashed before reuse, and a
closed `refused` result still blocks publication after the full frame is checked.
The immutable `proof_checks` receipt retains the full diagnostic result list and
`award_readers` records declared width, fallback flag and closed fallback reason.
The publication receipt retains `award_readers`; proposed decision 0095 item 4
adds the closed `proof_award_absent` mismatch reason and counter to `award_links`.
Each result has `report_url`, `result` and `reason`, plus optional
`proof_date_status: proof_date_absent` only for a compared award table with an
empty date. Both full-link and sample receipts recompute the separate
`proof_date_absent` counter from these markers, once per link; it adds to none of
`matched`, `mismatched` or `failed_fetches`. Unknown markers, markers on
fetch/refused/no-award results and inconsistent counters refuse the existing
closed metadata validation. A `matched` result uses
`matched` or `matched_name_not_compared`; the no-award marker produces
`mismatched` with reason `proof_award_absent`. Other mismatches use, in fixed
precedence, `intake_value_absent`, `proof_value_absent` or `proof_mismatch`;
fetch failures use only `proof_fetch_failed`,
`unreachable`, `http_status` or `body_bytes`. Links whose bounded read fails stay in the checked
denominator; `match_rate` is matched divided by checked, null for an empty frame.
Empty frames, any failed fetch or a diagnostic shape refusal set `incomplete` and `award_links_incomplete`;
otherwise the status is `all_links_recorded`. Publication compares this complete
frame with the intake, validates every result and recomputes the totals and the
seeded sample. Missing, skipped, duplicated or inconsistent evidence refuses
publication. `assembly/final_audit.json` retains the full-link summary under `t29`,
excluding `results` and `report_urls`; the full per-link record stays on the source
receipt. The audit explicitly labels the separate sample; assembly refuses absent or incomplete
full-link evidence even when its sample passed. OI-277's live evidence remains
the lead's work; invented-response tests do not establish a live match rate.

The intake value must match `([0-9]{1,3}(,[0-9]{3})*|[0-9]+)\.[0-9]{2} QAR`
by full-string match. Proof values retain the existing comma-group/two-decimal
`رق` format and become canonical two-decimal text for comparison. Empty cells
and suffix-only cells are blank, never zero; other malformed proof-page values
still refuse `schema_missing`, while malformed intake strings yield
`proof_mismatch`. Registrations compare as nonempty sets of stripped tokens split
on literal ` | `, with exact token equality. Normalised names are classified by
Unicode letters: all letters named `ARABIC` is `arabic`, all named `LATIN` is
`latin`, no letters is `none`, and any other-script letter or combination is
`mixed`. Nonletters do not set a script. Only equal non-`none` classes undergo
exact name equality; otherwise registration and value may earn
`matched_name_not_compared`. Every winner needs a candidate match; prefer a
compared-name match, then a match without name comparison, then the fixed
mismatch precedence. Any failing winner defeats the link; otherwise any name
not compared labels it. `matched_name_not_compared` is a subset of `matched`,
and the four mismatch-reason counts sum to `mismatched`. The card shows the
matched total and the name-not-compared subset separately. The seeded sample
retains the same closed reasons and counters; both receipt validators recompute
them. For publishable results the register join, denominator, incompleteness and fetch rules remain unchanged.

Page terms, raw bytes and parsed tables, and intake raw bytes and parsed
rows, are staged together within the cache. Under proposed decision 0091 item 2,
award proof acquisitions and their diagnostic check receipts are durable outside
that stage. A failed write or final validation publishes no raw or parsed intake
snapshot and preserves previously published outputs; durable acquisitions remain.
The single-writer build validates the complete staged archive before replacing
the source directory; replacement may briefly make an existing source unavailable.
Dated school access-failure receipts remain separate from successful page output.

## 8. The manifest and the loader

S3-T28 operations preserve the Public manifest and loader outputs byte-for-byte across environments. The separate application ZIP has a checksummed inventory, exact source commit, Python version and route/component inventory. Its metadata and promotion/state records are not manifest artefacts. The fixed operational count reader is `eii_product.ledger.local.LocalLedger.row_count`; full read-only startup verification is `eii_product.store.startup.verify_startup`. These operational reads create no product fact or protected field.

Public source selections identify a reviewed immutable snapshot by hash. Its
retrieval UTC and publisher modification/version are separate from the source
observation period and from later equal-byte checks. The cache reader verifies
the body and receipt before parsing; retained history never implies newest-file
selection. See document 04, section 3.1, for the dated cache/index contract.
The price producer S2-T19 and release assembly S2-T08 must carry each price's
dated "as of" from its selected snapshot and refuse a missing date. Those
consumers remain unbuilt; S2-T27's existing-reader checks do not prove them.


Every release directory holds `manifest.json`. Its scalar `release_kind` is `public_only` or
`protected`. Scalars common to both kinds are `release_id`, `release_contract_version`
(`release.v1`), `build_id`, `built_at` (provenance only), `code_version` (the full git commit hash),
`rules_version_id` and `engine_versions` (DuckDB, PostGIS target, Python). A `protected` manifest
also has `parameter_set` (the one exported set, `A` or `B`), `world_seed`, `spare_seeds`,
`scenario_sha256` (the committed scenario hash), `window_period` (the span `YYYY-MM/YYYY-MM` of the
window's months, DAT-136), `window_key`, `protected_sha256` and `contracts`
(list of `{name, revision, feed_sha256, reference_period}`). A `public_only` manifest omits
`window_period`, `window_key`, `protected_sha256`, `parameter_set`, `world_seed`, `scenario_sha256`
and `contracts`.
The Public-only assembly producer of S3-T28 constructs the reader's typed
envelope from stored S2 table outputs and hash-bound receipts. It derives
`source_registry`, `fact_lineage` and the complete manifest citations from those
inputs; an operator spec supplies schemas and common build metadata, never
replacement data. Its independent approval binds the canonical envelope and
full code commit. The input schema and operator sequence are in document 13,
**S3-T28 Public assembly producer**. This handoff does not change any release
table, fact shape, Public-only restriction or manifest identity rule.
Its lists:
`tables` (`{name, file, provenance_class, sha256, row_count, schema_sha256, grain}`), `sources`
(`{source_id, url, licence, retrieved_on, sha256}`) and `artefacts` (`{path, sha256}`). Under
[decision 0301](decisions/0301-the-source-entry-of-a-release-names-its-publisher-title-and-basis.md)
an entry of `sources` holds three more fields, `publisher`, `title` and `licence_basis`, and every
entry states all eight. A list whose every entry holds exactly the five fields stays valid in this
version of the contract; the two forms are never mixed in one list, and the writer and the loader
refuse the old form. Each of the three is a text, or null only in a `protected` release for a
source whose `kind` in `source_registry` is `synthetic_feed` or `simulation_output`; for every other
source an empty `publisher`, `title` or `url` is refused, and so are `licence` and `licence_basis`
when both are empty. The complete
`artefacts` inventory and every artefact digest participate in the release identity.
For a G1-applicable Public-only assembly, that inventory includes exactly one
`artefacts/reports/layer_withholding.json` entry, whose lowercase SHA-256 covers the
canonical report bytes below. The report adds no manifest key and no release table.
A manifest may also carry the closed list `listed_inputs` (`{name, sha256}`), which names a file
that the release build read outside the release folder and gives the lowercase hexadecimal SHA-256
of its bytes, with no path. Its only name is `fc_register`: the financial centre's register file
named by `EII_FC_REGISTER_FILE` (lead ruling L-1509). The lead's `./eii build-release` computes the
hash from the file's bytes in the lead's own shell and passes it to the Public assembly producer,
whose reviewed envelope carries it; the release spec cannot supply one. The field is absent when
nothing is listed; an empty list, a repeated or unknown name, an extra or wrongly cased key, or a
hash that is not 64 lowercase hexadecimal characters is refused. It takes part in the release
identity like every other field. The loader repeats the listed hash on every `release_manifest` row
as `fc_register_sha256`, and the product reads it only through the fixed read function
`release_fc_register_sha256`: the served register file is refused with `hash_unlisted` when the
loaded release lists none and with `hash_mismatch` when the file's bytes differ, before any row is
parsed (document 13, `EII_FC_REGISTER_FILE`).

Each protected build evaluates A and B inside the custodian plane and writes exactly one
`protected` release for the configured `export_parameter_set`. The unselected protected table set
never leaves the custodian plane; only aggregate survival and attack results cross. A `public_only`
release contains no Protected or Simulated table, is never frozen and is never entered in the
export register. `EII_RELEASE_DIR` names a release of either kind.

`window_key` is the lowercase hexadecimal SHA-256 of canonical UTF-8 JSON holding the protected
`period` and, for the four protected contracts `business_register.v1`, `employment.v1`,
`residence.v1` and `wages.v1` in that name order, the pair `{name, sha256}`, where `sha256` is the
`feed_sha256` already recorded for that feed in `manifest.contracts` (PRV-120). The protected
`period` is the manifest's `window_period`, the span of the window's months (DAT-136); the monthly
periods of the rows are not inputs, and neither are `mobility.v1`, Public and Simulated tables,
rules, reports and scene fixtures.
Object keys are sorted by Unicode code point, non-ASCII characters are emitted directly as UTF-8,
there is no insignificant white space and there is no floating-point value. The hash input has this
exact shape:
`{"period":"<YYYY-MM/YYYY-MM>","protected_inputs":[{"name":"business_register.v1","sha256":"<lowercase hex>"},{"name":"employment.v1","sha256":"<lowercase hex>"},{"name":"residence.v1","sha256":"<lowercase hex>"},{"name":"wages.v1","sha256":"<lowercase hex>"}]}`.
No post-linkage projection or second input hash is used. A changed feed under the same `world_seed`
therefore creates a second `window_key`, which the register uniqueness rule refuses. No invariance
to scenario text is claimed.

`protected_sha256` is the lowercase hexadecimal SHA-256 of canonical UTF-8 JSON containing the
selected protected tables' `{name, sha256}` objects sorted by `name`, with sorted keys, no
insignificant white space and no floating-point value. Both scalar fields remain in the DAT-80 hash
input. Therefore `window_key` enters the release identity, although a Public, Simulated, report,
scene-fixture or rule change does not change `window_key` by itself.

For a `protected` release, the privacy artefact inventory is closed for version 1. A `public_only`
release does not require these privacy artefacts:

| Path | Role |
|---|---|
| `artefacts/attacker_view_audit.json` | Versioned canonical audit configuration required by PRV-112: model schema version, candidate parameter set, `window_key`, `protected_sha256`, `rules_version_id`, `parameter_set`, target classes, signed local-knowledge, insider and colluder fixture references, solver tolerances and `time_budget_seconds`, with the measured command, machine class, elapsed seconds and run hash from which the budget was set. |
| `artefacts/attacker_view_public_totals.json` | Canonical, versioned, signed inventory required by PRV-115. Its entry identifiers equal exactly one source entry for every `source_registry` row, one row entry for every row of every Public manifest table, and one sum entry for every complete category split that a Public table's registry entry declares and whose total over the same other key values is not itself a row; each entry records `enabled` or `not_applicable` under PRV-115. |
| `artefacts/reports/closure_report.json` | Selected-export exhaustive structural-check results and repeated fuzz count and seed required by PRV-49 and PRV-111, naming the release by `window_key`, `protected_sha256`, `rules_version_id` and `parameter_set`. Candidate A and B reports remain inside the custodian plane. |
| `artefacts/reports/attacker_view_audit_report.json` | Attacker-view audit report required by PRV-69 and PRV-112 to PRV-116: per parameter set, the person and employer-group target-class counts, solve count, outward-rounded interval widths, elapsed time and pass or fail. |
| `artefacts/reports/attack_report.json` | Signed Ed25519 attack-report envelope required by PRV-79; it carries aggregate results for A and B and no unselected protected row. |
| `artefacts/reports/survival_detail_report.json` | Signed Ed25519 survival-detail-report envelope required by PRV-81; it carries the A and B aggregate detail. |
| `artefacts/scene/two_shapes.json` | Signed scene-fixture envelope for the two prepared requests of scene step 2 under PRV-106. |
| `artefacts/scene/complement.json` | Signed scene-fixture envelope for the two prepared requests and pre-validated unit sets of scene step 3 under PRV-106 and PRV-119. Their symmetric difference is exactly one published `merged` unit containing at least two base cells, and no figure exists for any member base cell alone (PRV-105). |
| `artefacts/scene/injection.json` | Signed scene-fixture envelope for the catalogue and injection regression of scene step 4 under PRV-119. |

The non-privacy build report `artefacts/reports/fidelity_report.json` is also listed in
`manifest.artefacts`; it is the machine-readable fidelity report of SYN-34 used by the Proof room.
A `protected` release also lists the non-privacy artefact `artefacts/travel_time_matrix.parquet`,
the travel times of C12 by mode, at free flow and by hour (DAT-153); like every artefact, its digest
takes part in the release identity (DAT-80). A `public_only` release has no such artefact.

The attacker-view audit has one acceptance model (PRV-113). It fixes every published protected leaf
to its untreated monthly aggregate, admits only attacker knowledge verified against sealed truth,
and applies the published-means-passed, survival and public-total constraints of PRV-113. Targets
that the model cannot distinguish form one target class (PRV-112, PRV-116). Layout implications that
PRV-113 excludes are covered by the typed attacks of PRV-76. The report records evidence under that
stated attacker; it is not a proof of non-disclosure. No manifest artefact contains an untreated
aggregate, a knowledge-fixture value, a target value or another person-level or employer-level true
value.

Release-internal artefact and report identity is governed by DAT-80. `load_receipt.json` is written
by the loader and is not listed in `manifest.artefacts`; it carries the matching `release_id` for
both release kinds. A run-time privacy receipt of an answer is not a release artefact and may show
`release_id`.

### Public layer withholding record (G1-BUILD; DAT-80 to DAT-82)

The layer projections in **Fixed Public route reads (S3-T22)** and the FDI field
rules below also determine a release-build record at
`artefacts/reports/layer_withholding.json`. It applies when the final owning
phases supply `pub_poi_comm`, `gazetteer`, `fdi_projects`, `pub_health_centre`,
`pub_rail_plan`, at least one of `pub_place` and `pub_place_fsq`, and the complete
`source_registry` and `fact_lineage` chains. A sealed omission of either place
input remains an omission. A legacy release without this six-layer coverage has
no such report and keeps its existing installation path; a candidate with that
coverage cannot omit the record.

The report root has exactly `version` (integer `1`) and `layers`. `layers` has
exactly `commercial_points`, `landmarks`, `fdi_projects`, `public_places`,
`health_centres` and `rail_plan`. Each layer has exactly `withheld_count` and
`by_reason_key`; the latter has exactly `published_text_length`,
`published_text_form` and `published_text_identifier`. Every value is an explicit
nonnegative integer count of refusal events, excluding booleans. It is not a row
count, a sum of subtotals, a difference between served and stored rows, a
deduplicated value or an estimate. `withheld_count` is computed directly as
`len(events)` and each reason value directly as `events.count(reason_key)`;
explicit zeros are computed in the same way.

When every quarantine count is zero, the report remains version `1`, byte for
byte. When any is nonzero, the root is exactly `version` (integer `2`), `layers`
and `quarantine`; `layers` is unchanged. `quarantine` has exactly
`pub_place.name`, `pub_place_fsq.name`, `gazetteer_landmark.name_en` and
`fdi_projects.description`, each mapped to an explicit nonnegative integer event
count, zeros included and booleans excluded. Quarantine is projection-only: the
release tables, their bytes, keys and rows do not change, and a quarantined value
is never a withheld event or a `layers` count. A quarantined primary stops that
row's remaining projection and omits the served feature without a payload key or
withheld entry; a quarantined FDI `description` omits only that served field and
leaves the project's other fields and feature processing intact. Assembly
recomputes either version exactly. Installation accepts version `1` as before and
strictly validates version `2`, including every root and quarantine key and every
count before refusing an all-zero version `2`. The stage check derives expected
feature and FDI-description-presence counts directly from stored rows, compares
actual served counts and FDI project identities, and retains only counts and
digests.
A landmark on the product's closed list of withdrawn places counts for
the quarantine as before and for no expected feature.

A rejected primary value contributes one event and stops that row's remaining
processing. Landmarks are only `gazetteer` rows with `kind='landmark'`; after
primary success, a refused raw `place_key` contributes one event while its opaque
feature remains eligible. A surviving FDI project can contribute separate events
for several non-null fields in the section **7.3 Columns** projection, including
its raw project and place keys; a refused filter label is not counted twice.
Health centres and rail plans use the same primary-value precedence and rules as
the other layers. The producer validates complete table chains, source credits
and each row's source membership before counting. An incomplete input or chain
refuses as `producer_chain_incomplete`; a hard published-text refusal such as
`published_text_character` remains an error and never becomes a withheld event.
No response, `read_layer`, `LayerRead`, HTTP payload or response serialization is
an input.

Under DAT-80, canonical UTF-8 JSON uses sorted object keys, no insignificant
whitespace, no floating-point values and direct non-ASCII characters. The bytes
are deterministic on replay and contain no source text, row identifier,
`release_id`, `build_id` or `built_at`. `spec_draft` places those bytes through
`place_artefact` before rereading the artefact inventory. Changed recorded bytes
fail `producer_hash_mismatch`; a missing, extra or repeated inventory path fails
`producer_chain_incomplete`. The manifest digest binds the report into release
identity. At consumption the checked manifest supplies the identity join
`(release_id, layer_key, withheld_count, by_reason_key)`; identity metadata is
not embedded in the report.

Under DAT-81 and DAT-82, assembly recomputes the canonical record from the
reviewed decoded tables before publication and requires exact agreement with
the single bound file. A stale report fails `assembly_input_refused` even when
its manifest and file hashes are rebound to the stale bytes. The staging reader
verifies the digest over the bytes it consumes and validates the closed schema,
including duplicate-key rejection, before any layer probe. A missing report,
layer or expected count stops as `withholding_record_missing`; a duplicate key,
unknown key or reason, negative or boolean count, wrong version, wrong digest or
forbidden identity metadata stops as `withholding_record_invalid`; a wrong
expected release identity stops as `release_folder_identity_mismatch`. No absent
expected count defaults to zero. The probe's separately measured withheld-list
length must equal the expected count for the same `release_id`, and inequality
is the staging rollback trigger.

| ID | Requirement | Conformance test |
|---|---|---|
| DAT-80 | `release_id` is the full 64-character lowercase hexadecimal SHA-256 of the canonical `manifest.json` (keys sorted, UTF-8, no insignificant white space, no floating-point values) with only `release_id`, `build_id` and `built_at` removed. The complete `tables` and `artefacts` inventories and every table and artefact digest remain in the hash input; for a `protected` release, `window_key` and `protected_sha256` remain too. `window_key` is the SHA-256 of canonical JSON holding the protected `period` and, for the four protected contracts (`business_register.v1`, `employment.v1`, `residence.v1`, `wages.v1`, in that name order), the pair `{name, sha256}` where `sha256` is the `feed_sha256` the manifest already records for that feed. It does not change when a Public or Simulated table, a scene fixture, a report or a treatment rule changes. A change that alters a feed under the same `world_seed` gives that seed a second `window_key`, which the uniqueness rule refuses; no invariance to scenario text is claimed. No artefact or report listed in `manifest.artefacts` contains `release_id`, `build_id` or `built_at`; for a protected release each names the release by `window_key`, `protected_sha256`, `rules_version_id` and `parameter_set`. The manifest binds those four values to `release_id`, and start-up checks every signed report against the mounted manifest. `load_receipt.json` is not a manifest artefact and carries `state` and the manifest's `release_id` for both release kinds. Nondeterministic artefact bytes create a different release or must be made deterministic. | Recompute and compare for both release kinds; two builds from the same inputs yield the same id; for a protected release, changing a protected feed's `feed_sha256` or the protected period changes `window_key` and the release id, while changing only a Public or Simulated table, scene fixture, report or treatment rule leaves `window_key` unchanged but changes the release id when its manifest content changes; no scenario-text invariance is asserted; a changed table or artefact digest changes the release id; planted `release_id`, `build_id` and `built_at` fields in every manifest artefact or report fail; a receipt whose `release_id` differs from the manifest fails. |
| DAT-81 | The loader requires exact manifest agreement under `tables/` and `artefacts/`. At the release root it allows only `manifest.json`, `release.duckdb` and `load_receipt.json`; every other path is rejected. Manifest paths are normalised relative paths under their expected subdirectory. Absolute paths, `..`, symlinks, non-regular files and resolved paths outside the release root or expected subdirectory are rejected before loading. | Extra, missing, absolute, traversal, symlink and non-regular-file fixtures are refused; repeat loading tolerates only the two named loader outputs at the root. |
| DAT-82 | The loader verifies each table and artefact's SHA-256, each table's row count and each table's schema hash before loading and refuses the whole release on any mismatch. `schema_sha256` is SHA-256 over canonical JSON containing the ordered column name, logical type, nullability and, for geometry columns, geometry type and SRID. | Tampered-file and reordered-or-retyped-schema fixtures are refused; independent writers compute the same schema hash. |
| DAT-83 | The loader refuses any table whose name is not in section 7.2, any protected-table column outside the DAT-71 allowlist, any closed-list value or placement that fails DAT-127 to DAT-130, any within-family total that differs from the exact sum of its own additive-family leaves, any column named `person_id`, `establishment_id`, `legal_entity_id`, `group_id` or `file_id`, and any string value in any column matching one of the five identifier prefixes `SYN-E-`, `SYN-L-`, `SYN-G-`, `SYN-P-` or `SYN-F-`: since [decision 0022](decisions/0022-real-register-companies-with-a-synthetic-world.md) retired the firm list and its `firm_key`, no release holds a value of these forms. A `registration_number` column exists only in `register_company_list`, `pub_register_company` and `pub_register_snapshot` ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 12, DAT-164), and every `registration_number` of `register_company_list` is one of `pub_register_company` (DAT-140). The loader does not compare two different additive families for equality; PRV-71 performs the custodian-plane cross-family bound check before export. | One fixture per refusal reason, including every closed list, a wrong within-family sum and each of the five identifier forms; a `SYN-E-` value in any column, a `firm_list` table and a `firm_key` column each fail; a `registration_number` column in any table but these three, and a `register_company_list` row whose number is absent from `pub_register_company`, fail; the fixtures use the invented stand-in register; a cross-family difference loads without an equality or reconciliation check. |
| DAT-84 | The loader writes the same tables to PostgreSQL (schema `r_` plus the first 16 hexadecimal characters of the full `release_id`) and to the DuckDB standby file, and materialises `release_manifest` in both from verified `manifest.json`. Both stores are staged and verified before `load_receipt.json`, which is not listed in `manifest.artefacts`, is written with `state: complete` and `release_id` equal to the mounted manifest's id. A protected-release receipt also carries matching `window_key`, `protected_sha256`, `rules_version_id` and `parameter_set`; a `public_only` receipt omits those protected-window fields. Preflight and the API refuse a release without the receipt, without `state: complete`, with a mismatched `release_id`, or, for a protected release, with any mismatched protected-window field. The parity suite compares the stores after the rounding rule stated in [12_TESTING_AND_QUALITY.md](12_TESTING_AND_QUALITY.md). | Parity suite green on both engines, including `release_unit.geometry`, `district` and `grid_cell.district_key`; an absent, incomplete or wrong-release receipt refuses service; protected and `public_only` receipt fixtures enforce their conditional fields. |
| DAT-85 | Every source in `manifest.sources` has a truthful licence record and a retrieval date, with its publisher's terms in the publisher's words and the date read recorded in document 04; the source-bearing assembly phase records carry each selected source's `terms_words` and `terms_read_on` in `source_chain` unchanged from that source's own verified receipt, never substituted from another receipt and never derived from `retrieved_utc`; the frozen `draw.json` and `draw_values.json` envelopes retain their historical source-chain field set without those two terms fields, while `draw_review_values.json` remains unchanged (S2-T21, L-3753 item 3); the `source_registry` columns define the schema of the final release, which the visible-credit work (S3) writes; the registry records `licence_basis` as `dataset` for a stated open dataset licence, `portal_terms` where only portal terms exist, `provider_terms` for the provider interfaces of PUB-95 and PUB-97 and for the Comtrade keyed interface `un_comtrade` (decision 0040 item 2), and the interface of the relative-busyness source of PUB-101 ([decision 0031](decisions/0031-venue-busyness-from-a-provider-interface.md)), and `owner_decision` for every other source without an open licence covering the use, the owner's decision for a personal, local project ([decision 0026](decisions/0026-public-sources-used-in-full-locally.md)). A source whose terms are not yet recorded stays in use and is listed as "terms to be read", with the date checked. A source whose `commit_allowed` is false (for example the census map layers, the FDI dashboard, the agency's pages and the relative-busyness source `busy_besttime`) is read at build time and never committed. A response of the live traffic provider is not a source of the release: it is fetched at run time, nothing of it is stored, and no `manifest.sources` row exists for it (DAT-163). | Manifest check; repository scan finds no such file; a `manifest.sources` row for a provider response fails. |
| DAT-131 | For a `protected` release, the manifest lists every privacy artefact at the exact path in the inventory above and no second file with the same role. A `public_only` release does not require a privacy artefact. Every signed JSON artefact is one canonical envelope containing its payload, `signature_algorithm` equal to `Ed25519`, `public_key_id` and `signature`; its manifest SHA-256 covers the complete envelope. The fixture identifier for each scene artefact is `scene:` followed by that lowercase manifest SHA-256. Every artefact and report follows the release-identity rule of DAT-80. The artefact scan also fails on any untreated aggregate, knowledge-fixture value, target value or other person-level or employer-level true value. | Protected-release exact-path and one-role checks; missing, renamed, duplicate-role, unsigned, tampered, wrong-release-name, forbidden-identity-field and true-value fixtures fail. A `public_only` fixture without privacy artefacts passes. The attacker-view report fixture proves that target-class counts, solve counts, outward-rounded interval widths, elapsed time and pass or fail are representable without a true value. |
| DAT-132 | For a `protected` release, `manifest.parameter_set` equals the shared `export_parameter_set` and exactly that set's protected tables occur in `manifest.tables`. The default `export_parameter_set` is `A` and is fixed, with `window_months`, at the slice S1 gate before the first world build; OI-35 permits an owner or data owner to overrule it only before that gate. `survival_report`, `artefacts/reports/survival_detail_report.json` and `artefacts/reports/attack_report.json` retain aggregate A and B results. No unselected protected table or row occurs anywhere in the release. A `public_only` release has no `parameter_set`, protected table, Simulated table or protected-window field and is never frozen or registered. | Protected candidate build with both table sets fails; a protected candidate with the wrong selected set fails; a missing or post-gate selection fails; aggregate report fixtures for both sets pass; a `public_only` fixture with any forbidden table or field, freeze descriptor or register line fails. |
| DAT-133 | `./eii freeze` accepts a `protected` release only, is run twice and takes no new flag; a `public_only` release is never frozen or entered in the export register. On its first run on the build machine, it requires the current test pass and a recorded human release review with fields `reviewer_role`, `review_date`, `survival_report_read`, `attack_report_read`, `window_key`, `protected_sha256`, `rules_version_id` and `parameter_set`; the two report-read fields are true and the four release fields equal the verified manifest. It writes the data bundle and checksum list, copies the review record into the bundle as `review.json`, writes `freeze.json` with `release_id`, `window_key`, `protected_sha256`, `world_seed`, `frozen_commit`, `review_record` equal to `review.json` and `state: pending`, and appends exactly one JSON line to `infra/export_register.jsonl` with these fields in order: `window_key`, `protected_sha256`, `world_seed`, `rules_version_id`, `parameter_set`, `release_id`, `code_version`; every value equals the verified manifest. The line reaches the base branch through a normal pull request. On its second run, from a base-branch commit containing that line, the same command builds the application archive from that commit, verifies an offline installation, writes the archive checksum beside the bundle and changes only `freeze.json.state` to `complete`. A protected release is frozen when its bundle has `freeze.json`. For a frozen release only, the installer and `./eii up` require `state: complete` and the matching `window_key` and `protected_sha256` line in the register shipped inside the installed application; either failure exits 7. A release under `data/releases/` on the build machine has no `freeze.json` and is not checked. Continuous integration checks the register alone: existing lines are immutable, one `protected_sha256` is allowed per `window_key`, and one `window_key` per `world_seed`. A freeze is refused when the release is `public_only`, the same `window_key` is registered with different protected tables or the same `world_seed` with a different `window_key`. After a freeze, any change of rules version, exported set, treatment code or world generator requires a new `world_seed` and a new build before another freeze (PRV-120). A frozen bundle refused at install or start because its line is missing from the installed application's register or its freeze is incomplete is remedied by finishing this two-run freeze, not by changing the seed. No signed export-register receipt or substitute file is created. | A `public_only` freeze or register-entry attempt fails; missing-role, missing-date, unread-report, missing-`world_seed` and manifest-mismatch fixtures fail; the first run writes the bundle, checksum list, pending descriptor, `review.json` and one register line; the second no-flag run appends no line, runs only from the containing base-branch commit, verifies offline installation, writes the archive checksum and marks the descriptor complete. A second protected hash for one window key, a second window key for one world seed, a changed line or a removed line fails in a clean continuous-integration checkout using the register alone. Installation and start of a frozen bundle exit 7 when its line is absent from the installed application's register or `freeze.json` is not complete; an unfrozen build release is not checked. A planted signed export-register receipt does not satisfy any check. |

Internal calculation outputs ending `_unrounded` are not display facts (DAT-90).
The suffix marks internal results excluded by `sector_economics.output_keys`,
including non-number metadata in `public_methods`: `reliability_unrounded`
(a reliability label), `geography_unrounded` (a geography key),
`bulk_months_unrounded` and `order_unrounded` (tuples of month or zone keys),
and `ranked_unrounded` (a boolean). `interval_unrounded`,
`including_interval_unrounded` and `excluding_interval_unrounded` hold pairs
of numbers or an absent interval, not scalar facts. Numeric internal fields may
also be null when the calculation has no denominator or comparison input;
that null is not a display fact. These fields are never
rendered as facts by virtue of their suffix; a display slot still needs a
validated fact under DAT-90 and DAT-134.

## 9. The fact object

Proposed decision 0088 adds a closed lineage link kind `artefact` beside `table`:
fact → release artefact → method and version → source, licence, retrieval date,
hash. An artefact lineage carries path and SHA-256, never a table name, and must
match the verified release inventory. The existing table wire shape is unchanged;
one transport adapter adds `link: table`. Unknown and mixed link kinds refuse.
A building geography is `{kind: public, public_code: building:<building_id>}`,
with the canonical ID unchanged. It requires Public, input classes `[public]`,
unit `metres`, and Observed (recorded) or Inferred (fallback); other status and
geography rules remain unchanged. The future reader validates ID and release.

Under [decision 0195](decisions/0195-five-exact-fact-units-for-the-public-trade-measures.md)
item 5, `usd_thousand` and `metric_tons` require `lin_pub_baci_trade`,
`kilometres` and `usd_current_thousand` require `lin_pub_gravity_bilateral`,
and `kilograms` requires `lin_pub_customs_import`.
Under [decision 0200](decisions/0200-one-fact-unit-for-atlas-trade-in-whole-current-us-dollars.md)
items 1–3, `usd_current` preserves whole current US dollars unchanged, including
the sign. Atlas exports and imports require `lin_pub_atlas_country_product_year`
for country-product rows and `lin_pub_atlas_country_partner_product_year` for
country-partner-product rows.

Every number on screen is rendered from one fact. The schema below is binding and lives at
`contracts/fact.v1.schema.json`.

Decision 0218 item 11 adds three closed metric keys for the point read, and nowhere wider: `centre_distance` and `station_distance` in `metres`, each qualified by the exact `feature_key`, and `centres_in_radius` in `count` with no feature qualifier. Their geography is `area_shape` with the pin's `area_id` and no `apportioned_from`. A distance has Public provenance, input classes `public` and `user_input`, evidence status `inferred` and the caveat `your_inputs` (DAT-92). The closed-disk count has Public provenance, input class `public`, evidence status `observed` and the caveat `calculated` (DAT-147). The present night-lights, population and permit `area_shape` forms stay closed. The DAT-93 identity of a point fact includes the pin's `area_id`, so the same feature on two presets is two facts.

Decision 0238 adds the closed metric keys of the part `here`, on the same pin geography: `parcel_area`, `parcel_date`, `place_straight_distance`, `places_in_reach`, `census_residents`, `municipality_residents`, `municipality_licences_active` and `municipality_permit_documents`, beside the present `permitted_use`, `guide_price_class`, `district_sale` and `district_sale_count`. A place distance has input classes `public` and `user_input` and the caveat `your_inputs`. A place count has the caveat `calculated`. Each published figure keeps the unit and period of its own row.

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "urn:eii:contract:fact:v1",
  "title": "EII fact", "type": "object", "additionalProperties": false,
  "required": ["fact_id", "value", "unit", "period", "geography", "provenance", "input_classes",
               "evidence_status", "reliability", "coverage_keys", "caveat_keys", "label_en",
               "label_ar", "lineage_ref", "release_id"],
  "properties": {
    "fact_id": {"type": "string", "pattern": "^f_[0-9a-f]{32}$"},
    "value": {"type": ["number", "string", "null"]},
    "unit": {"enum": ["count", "qar_per_month", "qar", "qar_thousand", "qar_million", "qar_per_kg",
                      "qar_per_m2", "usd_million", "kwh", "riders", "ratio", "percent", "index", "relative_index",
                      "usd_thousand", "metric_tons", "kilometres", "usd_current_thousand", "usd_current", "kilograms",
                      "wage_band", "size_band", "volume_band", "metres", "square_metre", "minutes",
                      "covers_per_day", "people_per_km2", "tonnage", "rank", "direction",
                      "calendar_date", "calendar_month", "calendar_year", "published_text",
                      "radiance_nw_cm2_sr", "qar_per_ft2", "years", "announced_jobs", "decimal_degree"]},
    "period": {"type": "string", "minLength": 4},
    "geography": {
      "type": "object", "additionalProperties": false, "required": ["kind"],
      "properties": {
        "kind": {"enum": ["release_units", "public", "national", "user_scenario", "area_shape"]},
        "unit_ids": {"type": "array", "items": {"type": "string"}, "minItems": 1},
        "public_code": {"type": "string", "pattern": "^(zone|municipality|district|place|building):.+$"},
        "area_id": {"type": "string", "minLength": 1},
        "apportioned_from": {"type": "string",
                             "pattern": "^(release_units|(zone|municipality|district):.+)$"}},
      "allOf": [
        {"if": {"properties": {"kind": {"const": "release_units"}}, "required": ["kind"]},
         "then": {"required": ["unit_ids"],
                  "not": {"anyOf": [{"required": ["public_code"]}, {"required": ["area_id"]},
                                    {"required": ["apportioned_from"]}]}}},
        {"if": {"properties": {"kind": {"const": "public"}}, "required": ["kind"]},
         "then": {"required": ["public_code"],
                  "not": {"anyOf": [{"required": ["unit_ids"]}, {"required": ["area_id"]},
                                    {"required": ["apportioned_from"]}]}}},
        {"if": {"properties": {"kind": {"enum": ["national", "user_scenario"]}}, "required": ["kind"]},
         "then": {"not": {"anyOf": [{"required": ["unit_ids"]}, {"required": ["public_code"]},
                                    {"required": ["area_id"]}, {"required": ["apportioned_from"]}]}}},
        {"if": {"properties": {"kind": {"const": "area_shape"}}, "required": ["kind"]},
         "then": {"required": ["area_id"],
                  "not": {"anyOf": [{"required": ["unit_ids"]}, {"required": ["public_code"]}]}}}]},
    "provenance": {"enum": ["public", "synthetic", "simulated", "suppressed"]},
    "input_classes": {"type": "array", "minItems": 1, "uniqueItems": true,
                      "items": {"enum": ["public", "synthetic", "simulated", "user_input"]}},
    "evidence_status": {"enum": ["observed", "inferred", "still_to_test"]},
    "reliability": {"enum": ["standard", "low_count", "not_applicable"]},
    "coverage_keys": {"type": "array", "items": {"type": "string", "pattern": "^[a-z][a-z0-9_]*$"}},
    "caveat_keys": {"type": "array", "items": {"type": "string", "pattern": "^[a-z][a-z0-9_]*$"}},
    "label_en": {"type": "string", "minLength": 1},
    "label_ar": {"type": "string", "minLength": 1},
    "lineage_ref": {"type": "string", "pattern": "^lin_[a-z0-9_]+$"},
    "release_id": {"type": "string", "pattern": "^[0-9a-f]{64}$"}},
  "allOf": [
    {"if": {"properties": {"provenance": {"const": "suppressed"}}, "required": ["provenance"]},
     "then": {"properties": {"value": {"type": "null"}}},
     "else": {"properties": {"value": {"type": ["number", "string"]}}}},
    {"if": {"properties": {"unit": {"const": "count"}}, "required": ["unit"]},
     "then": {"properties": {"value": {"type": ["integer", "null"]}}}},
    {"if": {"properties": {"unit": {"enum": ["qar_per_month", "qar", "qar_thousand", "qar_million",
                                                "qar_per_kg", "qar_per_m2", "usd_million", "kwh",
                                                "usd_thousand", "metric_tons", "kilometres",
                                                "usd_current_thousand", "usd_current", "kilograms",
                                                "riders", "ratio", "percent", "index", "relative_index", "metres",
                                                "minutes", "covers_per_day", "people_per_km2",
                                                "tonnage", "radiance_nw_cm2_sr", "qar_per_ft2", "years",
                                                "announced_jobs", "decimal_degree"]}},
            "required": ["unit"]},
     "then": {"properties": {"value": {"type": ["number", "null"]}}}},
    {"if": {"properties": {"unit": {"const": "rank"}}, "required": ["unit"]},
     "then": {"properties": {"value": {"type": ["integer", "null"], "minimum": 1}}}},
    {"if": {"properties": {"unit": {"const": "direction"}}, "required": ["unit"]},
     "then": {"properties": {"value": {"enum": ["higher", "lower", "equal", null]}}}},
    {"if": {"properties": {"unit": {"const": "wage_band"}}, "required": ["unit"]},
     "then": {"properties": {"value": {"type": ["string", "null"],
                                        "pattern": "^B(0[1-9]|1[0-2])(\\.\\.B(0[1-9]|1[0-2]))?$"}}}},
    {"if": {"properties": {"unit": {"const": "size_band"}}, "required": ["unit"]},
     "then": {"properties": {"value": {"type": ["string", "null"],
                                        "pattern": "^(no_payroll|s[0-9]{2}_([0-9]{2}|plus))$"}}}},
    {"if": {"properties": {"unit": {"const": "volume_band"}}, "required": ["unit"]},
     "then": {"properties": {"value": {"type": ["string", "null"], "pattern": "^vb[0-9]+$"}}}},
    {"if": {"properties": {"unit": {"const": "calendar_date"}}, "required": ["unit"]},
     "then": {"properties": {"value": {"type": "string",
                                        "pattern": "^[1-9][0-9]{3}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])$"}}}},
    {"if": {"properties": {"unit": {"const": "calendar_month"}}, "required": ["unit"]},
     "then": {"properties": {"value": {"type": "string", "pattern": "^[1-9][0-9]{3}-(0[1-9]|1[0-2])$"}}}},
    {"if": {"properties": {"unit": {"const": "calendar_year"}}, "required": ["unit"]},
     "then": {"properties": {"value": {"type": "string", "pattern": "^[1-9][0-9]{3}$"}}}},
    {"if": {"properties": {"unit": {"const": "published_text"}}, "required": ["unit"]},
     "then": {"properties": {"value": {
       "type": "string", "minLength": 1, "maxLength": 200,
       "allOf": [{"pattern": "[0-9]"}, {"pattern": "^\\S(.*\\S)?$"},
                 {"not": {"pattern": "[\\u0000-\\u001F\\u007F-\\u009F\\u0660-\\u0669\\u06F0-\\u06F9\\u200B-\\u200F\\u2028-\\u202E\\u2060-\\u2069\\uFEFF]"}},
                 {"not": {"pattern": "(^|[^0-9])([0-9]{8}|[0-9]{11})([^0-9]|$)"}}]}}}},
    {"if": {"properties": {"unit": {"enum": ["calendar_date", "calendar_month", "calendar_year",
                                                "published_text"]}},
            "required": ["unit"]},
     "then": {"properties": {"provenance": {"const": "public"}, "input_classes": {"const": ["public"]},
                             "evidence_status": {"const": "observed"},
                             "reliability": {"const": "not_applicable"}}}},
    {"if": {"properties": {"input_classes": {"contains": {"const": "user_input"}}},
            "required": ["input_classes"]},
     "then": {"properties": {"evidence_status": {"const": "inferred"}}}},
    {"if": {"properties": {"caveat_keys": {"contains": {"enum": ["forecast_backtest_range",
                                                                 "estimate_on_simulated_inputs",
                                                                 "scenario_not_forecast",
                                                                 "present_by_pay_band_assumed"]}}},
            "required": ["caveat_keys"]},
     "then": {"properties": {"evidence_status": {"const": "inferred"}}}},
    {"if": {"properties": {"geography": {"required": ["apportioned_from"]}},
            "required": ["geography"]},
     "then": {"properties": {"evidence_status": {"const": "inferred"}}}}]
}
```

| ID | Requirement | Conformance test |
|---|---|---|
| DAT-90 | Every tool result validates against the schema; a fact that fails is dropped and its slot shows the `NO_DATA` template, which may carry a reason key (`series_too_short`, `forecast_below_zero` and `no_denominator` join it with decision 0019, DAT-158, DAT-159; `snapshot_not_kept`, `inputs_not_entered`, `not_coverable`, `open_top_band`, `holds_constant_in_design` and `no_land_deals` join it with [decision 0023](decisions/0023-ten-additions-and-the-data-rule.md), DAT-164, DAT-161, DAT-166, DAT-167; `ratio_input_withheld` and `no_competing_jobs` join it with the talent ratio of DAT-165; `point_without_base_cell` and `zone_without_district` join it with [decision 0030](decisions/0030-frame-grid-by-index-ownership-and-two-nullable-keys.md) items 9 to 11, with their fixed sentences in [11](11_DESIGN_DIRECTION.md) written by the slice S3 task that shows them; `missing_input` (MTH-09) and `too_few_licences` (MTH-16) join this list; a reason key is not a suppression code of DAT-130). Non-suppressed numeric units require non-null numeric values, `count` requires an integer, `wage_band` accepts only B01–B12 or a `B01..B02`-style range, `size_band` only a size band of 7.3 or a joined range of adjacent bands, the three date units and `published_text` only the closed string forms of DAT-155, only a Suppressed fact has a null value, each geography kind has mutually exclusive fields, a geography with `apportioned_from` requires `inferred` (DAT-147), and every `lineage_ref` must pass DAT-94 before the API emits the fact. | Schema and lineage validation in every tool test; null numeric, fractional count, numeric wage-band, unknown size-band, non-suppressed null, mixed-geography, apportioned-but-observed and unresolved-lineage fixtures fail. |
| DAT-91 | Least-real rule, computed in `core`: unless the fact is `suppressed`, `provenance` equals the least-real class in `input_classes` (Public more real than Synthetic, more real than Simulated); `user_input` does not take part in the ordering. | Property test over all class combinations. |
| DAT-92 | A fact computed from the user's own inputs carries `user_input` and `evidence_status = inferred`, the caveat key `your_inputs`, and a `lineage_ref` that resolves the deterministic method and every release fact used with those inputs. It is never written to the release or the store. | Break-even fixture: the fact has complete method and release-input lineage, appears in the API response and in no table. |
| DAT-93 | `fact_id` matches `^f_[0-9a-f]{32}$` and is the first 32 hexadecimal characters of the SHA-256 of the canonical JSON of (`release_id`, `metric_key`, `geography`, `period`, `qualifiers`). Tool names, canonical arguments and fact slots are not inputs. | Two calls producing the same semantic fact return identical ids; changing any semantic component changes the id; a different tool-call shape alone does not. |
| DAT-94 | `lineage_ref` names a `lineage_id` in `fact_lineage` and resolves the complete Source chain: fact → release table → deterministic method and version → source with publisher, dataset or page, licence, retrieval date and file SHA-256. For a fact derived from a protected table, the same lineage normally names exactly one home additive family through `table_name`, `partition_id`, `measure` where that table has measures, `breakdown` and `family_role: single`; every source row of that `lineage_id` repeats the same family tuple. One exception is a ratio statistic in the closed list: mean wage, coverage share, irregular share or deployed-elsewhere share. Its numerator and denominator come from columns of the same stored rows — one table, one partition, one unit set and one measure where applicable — even when the columns belong to two additive families; its lineage contains both tuples with `family_role: numerator` and `family_role: denominator`. The other exception is the one closed presence/pay case: the figure of DAT-160, whose lineage names `presence_count` and one protected band family per segment — `wp_all_quartile` for workers present, `rp_all_quartile` for residents present — with their lineage roles; every other combination of a protected value with a presence, flow or traffic value fails. The talent ratio of DAT-165 is the further exception: its lineage names both released tables, the residence family of the talent pool and the workplace family of the competing demand, with `family_role` values `numerator` and `denominator`. No extra field is added to the fact object. A count and adjacent non-ratio shares must resolve to the same family, and no output may present two families as two numeric estimates of one population (PRV-30). A fact with an absent, unresolved or incomplete chain or required protected family tuple is not a fact: the release build fails if it constructs one, and the fact API does not emit it. No number of the optional live traffic provider is a fact: a tile is a picture layer and no numeral is read from it, a traffic-aware area is session geometry with a provenance note (DAT-163), and the minutes of a drive-time area are the user's own request. | A fact whose value is read from a provider tile or response fails. Every fact in the golden set resolves the complete chain; every non-ratio protected fact resolves one `single` home-family tuple; each ratio-statistic fixture resolves numerator and denominator tuples from the same stored rows. Planted missing or inconsistent table, partition, applicable measure, breakdown, family role, method version, publisher, dataset or page, licence, retrieval date and file-hash links each fail both build and API validation. A ratio other than the talent ratio of DAT-165 whose rows or unit set differ fails, and a two-family ratio outside the closed list, other than that talent ratio, fails. The talent-ratio fixture (TST-259) resolves the two released tables' family tuples with `family_role` numerator and denominator. A card whose count and adjacent non-ratio shares have different home-family tuples, and a layout that places two routes to one population side by side, fail validation. |
| DAT-95 | The schema allows exactly the three pinned evidence statuses. "Not measured" is a display state rendered from the coverage key `not_measured`, never an evidence status (ASSUMPTION: keeps the pinned field list intact). | Enumeration check. |
| DAT-134 | Difference, ratio, rank and direction are comparison fact kinds. Difference keeps the compared measure's unit; ratio uses `ratio`; rank uses the positive-integer unit `rank`; direction uses `direction` with value `higher`, `lower` or `equal` (ASSUMPTION: the master design names the kind but not its wire values). Comparison facts are produced only by deterministic, tested functions in `eii_core.calc`, validate against the same fact schema and complete Source-chain rule as every other fact, and enter claim slots by fact id. A model, template or browser never computes or selects their values. A rank or fit fact is emitted only with the criterion values, the weights and the rank-stability facts of MTH-45 beside it ([decision 0016](decisions/0016-version-1-covers-the-whole-initiative.md) item 5). A forecast, a base rate or a site estimate may be a criterion ([decision 0019](decisions/0019-forecasts-estimates-scenarios-and-self-serve-sources.md) item 13) only with its value, its weight and its interval, range or count facts beside the rank, each removable by the user; a forecast or base rate ranks only candidates on its series' own geography, or enters as an apportioned count where card C18 allows one (DAT-147), and the site estimate, and any criterion with a Simulated or Synthetic input, is off in public-only mode. No Public split by sex or nationality and no whole-cell sum of `pub_pop_agesex_grid` is a criterion. | One regression for each comparison kind and each direction value; fixtures produced by a model, template or browser fail the calculation-origin check; a rank fixture without its criteria, weights or stability facts fails; a rank whose criterion is a forecast, base rate or estimate shown without its interval, range or count facts, a split-table or grid-sum criterion, and a site estimate in a public-only rank fail. |
| DAT-135 | Every answer receipt carries `accounting_gate` with label `Checked before display`, overall `result` (`pass` or `fail`) and exactly five checks in this order: `Sources`, `Assumptions`, `Nothing invented`, `Scope`, `Limits stated`. Each check is `{name, result}`, with `result` equal to `pass` or `fail`. A failed check selects the template writer's default answer and is retained in the receipt. | Exact-schema and order test; one planted failure per check proves the failed result, default answer and retained receipt. |
| DAT-144 | A projection ([decision 0016](decisions/0016-version-1-covers-the-whole-initiative.md) item 11) is computed only by `eii_core.calc` over a published or released series. Its fact has `evidence_status` `inferred`, the caveat key `projection_not_forecast`, a `period` after the last period of the series, and a lineage naming the projection method and version and the series it extends. The projection is never applied to a revenue, demand or success measure, and it is never called a forecast; a forecast (DAT-158), a base rate (DAT-159) and an estimate (DAT-161) are separate fact kinds with their own rules ([decision 0019](decisions/0019-forecasts-estimates-scenarios-and-self-serve-sources.md)). | Fixtures: a projection marked `observed`, without the caveat, without method lineage, or of a revenue, demand or success measure fails; a projection that carries `forecast_backtest_range`, and a forecast that carries `projection_not_forecast`, fails. |
| DAT-155 | A field of a Public source that a tool returns for display, whose published value is a date or a text that holds a digit, is a fact in one of four closed units, so that every digit on screen stays in a Fact chip ([08_BACKEND.md](08_BACKEND.md) BE-114). The verbatim quotation `pub_investqa_page.page_text` of [decision 0029](decisions/0029-the-agencys-pages-as-verbatim-quotations.md) is not such a field: it is never returned as a fact or a label, and its characters render only inside the body of the `source_quotation` component under that record's `verbatim-quotation` exception. A retrieval date and the label of a time control are not such fields ([10_FRONTEND.md](10_FRONTEND.md) FE-122). `calendar_date` holds `YYYY-MM-DD`, `calendar_month` holds `YYYY-MM` and `calendar_year` holds `YYYY`, each as a string at exactly the precision the source gives: a value is never padded to a finer precision (a month never becomes its first day) or cut to a coarser one, and `eii_core` rejects a day that its month lacks, the 29th of February outside a leap year included. `published_text` holds a Public field exactly as published when its value holds a digit, such as a project code: 1 to 200 characters (ASSUMPTION: long enough for a published field; a longer value is not a chip); at least one digit, every digit a Western digit (U+0030 to U+0039); no leading or trailing white space; no character of Unicode category Cc, Cf, Zl or Zp, so that it shows on one line in the chip's own isolate; and no run of exactly eight or eleven digits (DAT-15). A field without a digit is a label, never a `published_text` fact. A fact of these four units is read from a Public source: its provenance is `public`, its input classes are `public` alone, its evidence status is `observed`, its reliability is `not_applicable`, and its value equals the stored field character for character. The schema checks the forms, the provenance, the status and the parts of the character rules that a portable pattern can state; `eii_core` checks every rule in full, the calendar day and the Unicode categories included; a fact that fails either check is dropped under DAT-90 and is never shown as a label instead. The Fact chip shows a date unit at the precision the fact carries, with no grouping, and `published_text` verbatim ([10_FRONTEND.md](10_FRONTEND.md) section 5). | Schema-conformance fixtures: `2025-03-14` and `2024-02-29` as `calendar_date`, `2025-03` as `calendar_month`, `2025` as `calendar_year` and the illustrative code `EXAMPLE-07` as `published_text`, each Public, observed and `not_applicable`, pass. Each of these fails: `2025-02-29`, `2025-04-31`, `2025-3-14`, `14/03/2025` and `2025-03` as `calendar_date`; `2025-13`, `2025-3` and `2025-03-14` as `calendar_month`; `25`, `0999` and the JSON number 2025 as `calendar_year`; as `published_text`, a value with no digit, an empty value, a leading or trailing space, a line break, a bidirectional control character, an Arabic-Indic digit, a value of 201 characters, and a run of exactly eight and one of exactly eleven digits, both built at run time ([12_TESTING_AND_QUALITY.md](12_TESTING_AND_QUALITY.md) TST-09); and a fact of any of the four units whose provenance is `synthetic`, whose input classes hold more than `public`, whose evidence status is `inferred` or whose value is null. A tool fixture that returns the stored `announced` value `2025-03` of `fdi_projects` as `calendar_date` `2025-03-01`, or any value that differs from its stored field, fails. |
| DAT-158 | Decision 0036 admits a confirmed-source generated series through the same closed series contract and backtest; its provenance follows its inputs (including Simulated), never a fabricated Public classification. S6-T25 owns the closed-list additions and their source/history checks.  A forecast of a published series ([decision 0019](decisions/0019-forecasts-estimates-scenarios-and-self-serve-sources.md) items 2 to 6, card C30 of [07_ECONOMIC_METHODS.md](07_ECONOMIC_METHODS.md)) is computed at request time by `eii_core.calc` from release tables, as a projection is (DAT-144), and is never written to the release; it is computed over a series of the closed, versioned list of C30, read through one series contract (series key, source table, geography, ordered periods, values, unit). The list holds Public series whose source table is held by the release, and the released monthly series of the window: pay level, earner count and wage bill, the stayer index at municipality level, and establishments and employment by area (item 6). Under [decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 12 the establishments of an area by month are register companies by their own dates, a Public count of DAT-164 rather than a released synthetic series; whether their forecast joins the list of C30 as a Public series is fixed with that list. The quarterly median price per square foot of C41 by district and use (`pub_property_quarter`, DAT-167) is a Public series of its own, never joined to the series of C14 (decision 0023 item 8). A series of the owner's list for which [04_PUBLIC_DATA_PACK.md](04_PUBLIC_DATA_PACK.md) holds no source table is listed there as open and is not on the list of C30, so it gets no forecast. The model is chosen by the rolling-origin backtest of C30 and by nothing else (MTH-98); a series too short for the backtest minimum gets no fact and the `NO_DATA` template with the reason key `series_too_short`, never a model without a backtest. A point forecast below zero for a series that cannot be negative gets no fact and the `NO_DATA` template with the reason key `forecast_below_zero` (card C30). A forecast is one set of facts from one computation, each fact with the same qualifiers, with the metric keys below: the forecast value, the two interval ends, the measured backtest error, the number of backtest points and the two counts of the interval caption. The class of a forecast is the class of its series (DAT-91): Public for a Public series, Synthetic for a released monthly labour series, and the source’s Simulated provenance for an eligible simulated series under decision 0036. Each fact is Inferred in status (the caveat key `forecast_backtest_range` forces it in the schema), has the subject and geography of its series and, as its `period`, the period it forecasts; its `fact_id` qualifiers hold the model key and the horizon (DAT-93). A forecast of a released monthly series is a fixed function of rows that are already released: it is a labelled projection from the released months, not a protected statistic of a later month (PRV-54). It is called a forecast, its subject is the `area` of its series, its origin is the last released month, and beside `forecast_backtest_range` it carries the existing caveat keys of a Synthetic series, `synthetic_not_evidence_about_qatar` and `synthetic_change`. A series with a carried-forward month in its window is not forecast and returns the suppression `CARRIED_FORWARD` (DAT-130), as card C21 rules for projections. A forecast of a Public series stays on its series' own geography; it reaches a drawn area only as an apportioned Inferred fact where card C18 allows one (DAT-147), and the forecast of a Public split series stays on the source's own geography and categories (DAT-141). Its lineage names the method and its version and the series (its release table), as for a projection (DAT-144), and resolves to the source (DAT-94; for a released series, to the protected table and home family that DAT-94 requires); the interval ends, the backtest error and the number of backtest points are facts of the same computation, shown with it. The interval is empirical, built from the backtest's own errors at each horizon, and is never called a probability or a confidence level. Rows `UNDATED` of `pub_licence_cancelled` never enter a series; a `bulk_month` and the incomplete issued series are handled by the stated rule of the card, every licence forecast carries the incompleteness note (PUB-69, PUB-94), and no net series of issues minus cancellations is formed. A forecast of a released series is off in public-only mode as a ranking criterion (DAT-134). A forecast of announced investment by sector keeps the caveat key `fdi_estimates` on its capex or jobs facts (DAT-142), and no forecast output of a source whose `commit_allowed` is false is committed (DAT-85). | Fixtures: a forecast of a series off the list, of a series without a held table, or of a series without the required history or backtest fails (decision 0036: generated provenance alone does not fail); a forecast of a released monthly series that is marked Public, lacks `synthetic_not_evidence_about_qatar` or `synthetic_change`, has a subject other than `area`, has an origin other than the last released month, or is a protected statistic of a later month fails; a released series with a carried-forward month in its window returns `SUPPRESSED` with `CARRIED_FORWARD` and no forecast; a series below the minimum returns `NO_DATA` with `series_too_short` (shown as "not enough history") and no fact; a forecast with no interval end, backtest error, backtest points or caption count, with `forecast_inside` above `forecast_tested`, marked `observed`, without `forecast_backtest_range`, with `projection_not_forecast`, or without method or series lineage fails; a model chosen by anything but the backtest, a series built from `UNDATED` rows, a bulk month outside the rule of the card and a net series each fail; a forecast of a split series on an `area_shape` geography without `apportioned_from` fails; the same series and release give the same ids. |
| DAT-159 | Public-licence branch of C31 only; the source-general branch is MTH-123 under decision 0036.  An entry, closure or survival base rate (item 7, card C31) is computed by `eii_core.calc` from the Public licence tables only (`pub_licence_active`, `pub_licence_issued`, `pub_licence_cancelled`), by activity and on the source's own geography, never for a drawn area. It is a set of facts: the share (`base_rate_share`) beside its numerator, its denominator, its period and, where the numerator does not exceed the denominator, the two ends of its Wilson interval (`base_rate_numerator`, `base_rate_denominator`, `base_rate_low`, `base_rate_high`, and the facts' `period`). The entry and closure base rates are flows over the published active stock of the same activity and geography (`pub_licence_active`), labelled approximate by card C31, each with its two counts and its period. The Public-licence survival branch returns `NO_DATA` with the reason key `no_denominator`, because the Public licence tables do not link a cancellation to its issue, until a Public source does (an OPEN line); no survival figure is promised or shown. Wherever else the Public tables do not carry the denominator, the answer is likewise `NO_DATA` with `no_denominator`. Rows `UNDATED` never enter it, a `bulk_month` is handled by the stated rule of the card, and every rate built on the issued series carries the incompleteness note and covers only the codes that series covers (PUB-69, PUB-94). Nothing is computed from the openings and closures of register companies (DAT-164; the `openings` and `closures` of `month_change` are withdrawn by [decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 12), and no figure of issues minus cancellations is formed. The facts are Public in provenance and carry the caveat key `base_rate_not_your_chance`: the rate is a share of past licences of that activity and area, never the chance that the user's own venture survives. Its evidence status is Observed: a base rate is a Public fact with evidence status Observed, the status of the churn rate of card C2 (fixed arithmetic over published counts, caveat `calculated`), and it carries the caveat key `base_rate_not_your_chance`. | Fixtures: a rate from a Synthetic table or from `month_change`, for a drawn area, with no numerator, denominator or period, or without `base_rate_not_your_chance`, or with an evidence status other than Observed, fails; a survival base rate that returns a number, and a rate whose denominator no Public table carries that returns a number instead of `NO_DATA` with `no_denominator`, fail; `UNDATED` rows or an unflagged bulk month counted in a rate, a rate on the issued series without its incompleteness note, and a net figure each fail. |
| DAT-160 | The people present by pay band through the day (items 11 and 12, card C32, PRV-126) are computed by `eii_core.calc` in the product plane for a whole release unit, a day type and an hour, as a fixed function of published rows only: the published `presence_count` groups of the unit's cells, and the published pay-band shares of the same unit (one protected band family per segment: `wp_all_quartile` for workers present, `rp_all_quartile` for residents present). No table and no band dimension is added to the release, and `presence_count` keeps its key (DAT-138); mobility still meets wage statistics only area to area. The figure is returned only when every row it draws on is published; a withheld, suppressed, carried-forward or remainder row is never filled in, and the figure passes through the suppression reason of the row that is missing (`BELOW_PANEL_MINIMUM` for a presence group). Visitors have no pay band: their count is the presence fact of the visitor segment, without a band. People who have no wage record are not separated, which the caveat key `present_by_pay_band_assumed` states. The fact has the metric key `present_by_pay_band`, unit `count`, geography kind `release_units` on the snapped unit list (PRV-18) and is never apportioned to a drawn outline; its provenance is Simulated through DAT-91, its status Inferred, its subject `area`, and it carries the caveat key `present_by_pay_band_assumed`. Its label reads as estimated people and never as spending, spending power, income present or purchasing power. Its lineage names the method and both published inputs as PRV-126 fixes it, `presence_count` and the band family of each segment with their lineage roles; that figure is the one closed presence/pay case of DAT-94 (PRV-30). | Fixtures: a figure that draws on a withheld, suppressed, carried-forward or remainder row, with that row filled in as zero or from another unit, fails; a visitor row given a band fails; a figure on an `area_shape` geography, a band column or table in the release, a figure read from a feed row or an untreated primitive, and a label that names spending fail; the attack suite treats the figure as a function of observable release fields (PRV-126). |
| DAT-161 | A site demand and revenue estimate (item 8, card C33) is computed by `eii_core.calc` for an area or pin that the user chose, and its subject is `area`: it is never an estimate for a named real building or business, and no figure for a named competitor is computed for display, shown, stored or logged. It is three facts, `estimate_low`, `estimate_middle` and `estimate_high` (fixed percentiles of the draws of a seeded Monte Carlo over the stated ranges of the model's uncertain parameters, so cases of the model), and the facts of its main drivers: the `estimate_driver_swing` facts of a one-at-a-time swing computed in code, with the rank facts that order them and the stability facts that DAT-134 requires beside a rank. Its inputs are the facts of DAT-160, the competitors of `pub_place` and `pub_place_fsq` as counts and distances, and the share of people present who buy and the spend per purchase by band and for visitors, which are the user's own typed ranges with no prefill, as the inputs of card C35 are ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 12); no default range is calibrated or invented, and no survey benchmark stands beside them ([decision 0026](decisions/0026-public-sources-used-in-full-locally.md) item 12); until the user has entered every range, the estimate returns `NO_DATA` with the reason key `inputs_not_entered`; the spend per purchase is never called spending power. The seed, the draw count and the model parameters are `qualifiers` of each `fact_id` (DAT-93), so the same inputs give the same id and different inputs a different one. Provenance is the least-real class of the inputs (DAT-91), so Simulated while it reads DAT-160; the status is Inferred, a pin or typed range is a user input (DAT-92), and each of the three facts carries the caveat key `estimate_on_simulated_inputs` (backend-only under decision 0035 item 3; never rendered) while any input is Simulated or Synthetic. An input that DAT-160 or DAT-147 returns as `BELOW_PANEL_MINIMUM` makes the estimate `NO_DATA` with that reason, never zero. The estimate fills `area` slots only, is off in public-only mode, and is unavailable while OI-03 keeps the survey figures off screen. | Fixtures: an estimate for a `place_public`, `fdi_project` or `register_company` subject, a figure for a named competitor, and an estimate stored in a table, log or ledger fail; an estimate without any of its three cases, with a driver not computed by the swing, or with Simulated inputs and no `estimate_on_simulated_inputs` fails; a spend range that is not a visible, editable input fails, and so does a share or spend range prefilled or calibrated by the application; an estimate returned before every range is entered, instead of `NO_DATA` with `inputs_not_entered`, fails; two runs with the same seed give the same ids and a changed seed a different id; an estimate in public-only mode, and one while OI-03 is open, fail. |
| DAT-162 | The catchment-share scenario (item 9, card C34) and the revenue range of the user's outlet (item 10, card C35) are the user's scenarios, computed by `eii_core.calc` from typed user inputs of the closed list of scenario inputs, which decision 0019 item 10 extends, and from released facts. C34 gives `catchment_share_outlet`, the share of the user's outlet, and `catchment_share_competitors`, the share of the competitors split by competitor category and by distance band (unit `percent`), from distance and an attractiveness that the user sets for the outlet against the competitors as a group or by competitor category. `catchment_share_competitors` is one fact for each cell of the split, and the `qualifiers` of its `fact_id` (DAT-93) hold the competitor category and the distance band, never a place key (for example Italian restaurants within 500 m; other restaurants). The categories come from the reviewed category mapping of the places layer, with `other`; the distance bands are a closed list of the card (ASSUMPTION: within 500 m, 500 m to 1 km, 1 km to 2 km, beyond). A cell that holds a single competitor is merged into the next wider cell (the same category in the next distance band, then `other`) before any fact is made, so no fact stands for one competitor. Where `other` still holds a single competitor after the merges, no cell fact is made and the one `catchment_share_competitors` fact is the share of all competitors together, without those qualifiers; with one competitor in all, no `catchment_share_competitors` fact is made (card C34). No share, revenue or other figure is computed for one named competitor, which keeps only its Public facts and its distance. C35 gives `scenario_low`, `scenario_middle` and `scenario_high` (unit `qar`) from the simulated people present at area grain and the user's capture rate and average bill, beside the break-even point, which is the break-even fact of card C4 from the user's own C4 inputs and not a new metric key. Every assumption is a visible, editable typed input. Each fact carries `user_input`, the caveats `your_inputs` and `scenario_not_forecast`, and the status Inferred, is never written to the release or the store (DAT-92) and is never called a forecast. A fact that draws on a Simulated or Synthetic input has that provenance (DAT-91) and fills an `area` slot, never a `scenario` slot (DAT-145). Like the break-even calculator, both stay off screen while OI-03 is open. | Fixtures: a share or revenue attributed to one named competitor, a competitor share keyed by a place or whose cell holds a single competitor and was not merged into the next wider cell, a category or distance band outside the closed lists, a competitor share given only as one figure for all competitors together although every cell of its split holds two or more competitors, a competitor share for a list of one competitor, a scenario fact without `scenario_not_forecast`, `your_inputs` or `user_input`, marked `observed`, or carrying `forecast_backtest_range` fails; a fact with an assumption that the user cannot see and change fails; a scenario fact stored in a table, and a Simulated-input scenario fact in a `scenario` slot, fail; a scenario while OI-03 is open fails. |
| DAT-165 | Talent available near this site ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 1, card C39 of [07_ECONOMIC_METHODS.md](07_ECONOMIC_METHODS.md)) shows two released figures side by side, which `eii_core.calc` computes in the product plane for a site and each drive-time cut-off of 10, 20 and 30 minutes. The three cut-offs are the closed list of card C39's own tool `workers_within_reach`, accepted in every playbook whose bundle calls `workers_within_reach`; the staffing-only limit belongs to `make_area`'s drive 20 and 30 (DAT-146), not to this list. A drive-time request above 30 minutes is refused ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 17; TST-256). It shows the talent pool (`talent_pool`), the residents by occupation group and pay band who live within reach, from the published rows of `occupation_pay` on the residence basis; and the competing demand (`competing_demand`), the jobs of the same occupation groups within reach, from the published rows of `occupation_pay` on the workplace basis. Each catchment snaps to whole release units before any protected figure is read, like every area ([06_PRIVACY_AND_DISCLOSURE_CONTROL.md](06_PRIVACY_AND_DISCLOSURE_CONTROL.md) PRV-18), and each figure is a fixed function of one home family's published rows over its snapped units, with that family alone in its lineage (DAT-94, PRV-30). The talent ratio (`talent_ratio`, MTH-122) is the quotient of those two released figures for the same occupation group and the same cut-off, computed by `eii_core.calc` from the two released tables only, shown to one decimal, with the label "qualified people per competing job within N minutes". It is never called competition-adjusted and never an index. Its lineage names both released tables (DAT-94). Where either input is suppressed or below the minimum count, the ratio is not shown (reason key `ratio_input_withheld`). Where the competing-jobs figure is zero, no ratio is shown (reason key `no_competing_jobs`). No difference, share or rank of one against the other is computed. PRV-127 refuses (a) any other ratio of two protected families, except the closed list of ratio statistics of section 6.2 of document 06 and PRV-30, each of which takes its numerator and its denominator from columns of the same stored rows, and (b) any ratio of two protected families computed before release, those of the closed list and the talent ratio included. No table, dimension or row is added to the release, and a withheld, suppressed, carried-forward or remainder row is never filled in: a figure that draws on one passes its reason through. These cases bind every talent answer, the pay benchmarks and the Qatarization planner included: group statistics only, through the release rules of document 06 (minimum counts of people and of employers in every cell, the dominance rule, and pay as bands, median and middle range); never a name, an identifier, a residential address, one person's pay or a person-level row; home locations no finer than the district, with no building, street or block for where people live; commute lines only as totals that pass the minimums, each an exact sum of published `home_area_share` rows from a whole home municipality of `ha_home` to the site's catchment snapped on `ha_work_count` (`commute_total`; card C39, PRV-131), drawn as aggregate flows and never as trails of individuals ([05_SYNTHETIC_WORLD_AND_SIMULATION.md](05_SYNTHETIC_WORLD_AND_SIMULATION.md) SYN-59); no employer named beside a pool or a flow, so no `register_company` subject, company name or registration number enters a talent result; and a split by nationality group only where its cell passes, otherwise withheld with its reason. The facts have subject `area`, the least-real class of their inputs (Synthetic, or Simulated with drive times at an hour; DAT-91) and status Observed. The talent pool carries the caveat key `labour_pool_not_applicants`; the competing demand reads as jobs held in those occupations, never as vacancies or openings. | Fixtures: the four planted violations of decision 0023 item 1 each fail: a pool cell below the minimum, a district-pair flow below the minimum, an employer named beside a pool, and a home location finer than the district. A fact whose lineage names both families fails, except the talent ratio, whose lineage names both released tables (DAT-94). A ratio computed from records fails (TST-257); a ratio with a suppressed input fails (TST-258); the talent ratio from the two released tables passes (TST-259). A difference, share or rank of the two figures in any slot fails (PRV-127); so do a figure on an unsnapped outline, a filled-in withheld row, a person-level row, a name, identifier or address in a talent result, a nationality split shown for a cell that does not pass, a pool fact without `labour_pool_not_applicants`, and a label that calls the answer "who can work for you" or the demand vacancies. |
| DAT-166 | The best three sites and "how sure" ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 5, card C40) are computed by `eii_core.calc` at request time for candidates of one kind, over criteria and ranges that the user sees and changes, and are never written to the release or the store (DAT-92). The facts are the demand that the three sites of the base run cover (`sites_covered_demand`); the set-cover count of the base run (`sites_set_cover_count`), or `NO_DATA` with the reason key `not_coverable` when some demand lies beyond the catchment limit of every eligible candidate, a count that never chooses the sites; the shared reach of each of the company's own branches (`branch_shared_reach`) and its share of the branch's covered weight (`branch_shared_reach_share`); the number of seeded runs whose three sites equal those of the base run (`sites_hold_runs`) beside the number of runs (`sites_runs`); and the total-order sensitivity index of each uncertain input (`sites_sensitivity_index`). Where the holds indicator takes one value over the whole design, no index is computed and no input is named (reason key `holds_constant_in_design`). A candidate whose median pay band has no upper bound is eligible in no run until the user gives one, and is listed with the reason key `open_top_band`. "How sure" is a count of runs, never a percentage, a probability, a confidence level or a chance, and no fact carries a verdict or advice to act (rule 25 of AGENTS.md). Each site is an `area` subject, never a named building or business (DAT-145), and a rank among sites follows DAT-134 with its stability facts. Each fact is Inferred, carries `user_input` and the caveat keys `your_inputs`, `ranking_not_advice` and `runs_not_probability` and, where a run uses guide or recorded prices for a missing rent, `price_not_rent`; its class is the least-real class of its inputs (DAT-91). No protected figure is a demand weight ([06_PRIVACY_AND_DISCLOSURE_CONTROL.md](06_PRIVACY_AND_DISCLOSURE_CONTROL.md) PRV-41), and the wage level enters only as an eligibility ceiling on a released median band. The seed, the run count and the ranges are `qualifiers` of each `fact_id` (DAT-93). | Fixtures: a holds figure in unit `percent`, labelled a probability, chance or confidence, or without `runs_not_probability` fails; a set-cover count that chooses the sites, a protected demand weight, a price range for a missing rent labelled a rent or without `price_not_rent`, a fact attached to a named building or business, and a fact written to a table or the store each fail; an open top band drawn without the user's upper end fails; the same release, inputs and seed give the same ids, and a changed seed a different one. |
| DAT-167 | The property price measures and bank credit ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 8, card C41) are Public facts. `pub_property_quarter` holds only the build-time aggregates of C41 over the deals that C14 keeps, each with its deal count, built inside `./eii build-public` with property type and use read only through the reviewed mapping of [04_PUBLIC_DATA_PACK.md](04_PUBLIC_DATA_PACK.md) PUB-107; no deal row and no transaction or parcel identifier reaches the release (PUB-14). Each quarter price row carries the snapshot date of each contributing source in `as_of_prop_sales` and `as_of_prop_resi_units`, and a common `as_of` only when those dates agree (including a single source); otherwise `as_of` is null ([decision 0171](decisions/0171-quarter-prices-carry-both-source-dates.md) items 1 to 3). `pub_land_price` holds the 2026 guide prices as the layer publishes them; a published range keeps both bounds and a null single price, and C41 comparisons continue to use single prices only ([decision 0239](decisions/0239-a-published-range-of-guide-prices-is-released-as-a-range.md) items 1 to 4), and `pub_bank_credit` the national credit by economic activity as published. The map reads both bounds as `guide_price_low` and `guide_price_high` in QAR per square metre, each with its own published fact (`guide_price_low_published` or `guide_price_high_published`) only on conversion, and uses only single prices for classes and breaks. The stored prices and `price_basis` keep their published units; the metre-first presentation changes neither `pub_land_price` nor `pub_property_quarter` ([decision 0250](decisions/0250-prices-of-land-per-square-metre-first.md)). At request time `eii_core.calc` returns from them the median price per square foot with its deal count and deal value (`price_per_ft2_median`, `price_deal_count`, `price_deal_value`); the median over the kept deals of land without a building (`land_price_per_ft2_median`, `land_deal_count`) beside the guide price of the same district (`guide_land_price`), with their difference, ratio and direction as comparison facts of DAT-134, only where both are per square foot; the median price of a unit type (`unit_price_median`); affordability as years of pay (`affordability_years`); and the growth of bank credit by sector (`credit_growth`) beside the sector's own growth (`sector_growth`), with their difference and direction (DAT-134). No price is shown without its deal count: every price fact carries the caveat key `deal_count_shown`, and a figure computed from the stored aggregates also carries `calculated`; a guide price set against deal prices carries `guide_price_not_market_price`, and a price that stands near a cost input carries `price_not_rent`. A district, use and quarter with no kept deal returns `NO_DATA`, and a comparison with no kept deal of land without a building returns `NO_DATA` with the reason key `no_land_deals`. No rent is computed, stored, labelled or shown, and no price is called a rent. No price enters one number with a protected pay figure ([06_PRIVACY_AND_DISCLOSURE_CONTROL.md](06_PRIVACY_AND_DISCLOSURE_CONTROL.md) PRV-41): affordability divides only a median of price basis `per_unit` by a Public mean wage of `pub_wage_table`, combined across the source's sex categories and never one sex's row (DAT-141), and the released pay bands of the area stand beside it as their own facts. Medians of different price bases are never compared or combined. Every figure stays on its source's own geography (DAT-74), a forecast of a quarterly price series comes only from card C30 (DAT-158), and every row of the three tables enters the public-total inventory of PRV-115 and is reviewed under DAT-128. | Fixtures on hand-made bulletin rows: the arithmetic of the worked example of C41 reproduces; a price without its deal count, a price fact without `deal_count_shown`, a comparison without `guide_price_not_market_price`, a guide price set against a deal with a building, a price labelled a rent, a rent fact, affordability from a `per_m2` median, from a protected pay figure or from one sex's row, a comparison of medians of different bases, and a deal row, transaction identifier or parcel identifier in a release table each fail; a comparison with no kept land deal returns `NO_DATA` with `no_land_deals`. |

The metric keys of the facts above, and of DAT-157, DAT-164 and DAT-168, are a closed list, and
every fact of them validates against the fact schema like any other (DAT-90). An unknown metric key or an unknown qualifier fails, as for
every closed list, and a forecast emitted without one of its companion facts fails; one planted
fixture proves each refusal. The caveat keys are the fixed sentences of
[11_DESIGN_DIRECTION.md](11_DESIGN_DIRECTION.md) and slots of the catalogues of
[09_AI_ASSISTANT.md](09_AI_ASSISTANT.md); the Arabic sentence of each is pending native review.

| Metric key | Unit | Value | Fact of |
|---|---|---|---|
| `forecast_value` | the unit of the series | number | DAT-158: the forecast for the period of the fact |
| `forecast_low`, `forecast_high` | the unit of the series | number, `forecast_low` at most `forecast_high` | DAT-158: the interval ends at that horizon |
| `forecast_backtest_error` | `ratio` | number, 0 or more | DAT-158: the backtest error of the chosen model, by the one measure of C30 |
| `forecast_backtest_points` | `count` | integer, 1 or more | DAT-158: the number of backtest points |
| `forecast_inside`, `forecast_tested` | `count` | integers, `forecast_inside` at most `forecast_tested` | DAT-158: the two counts of the interval caption, how many past values fell inside the range that the other past errors gave, of how many tested |
| `base_rate_share` | `percent` | number | DAT-159 | Public-licence branch of C31 only; the source-general branch is MTH-123 under decision 0036. 
| `base_rate_numerator`, `base_rate_denominator` | `count` | integers, the denominator above 0 | DAT-159 | Public-licence branch of C31 only; the source-general branch is MTH-123 under decision 0036. 
| `base_rate_low`, `base_rate_high` | `percent` | numbers, `base_rate_low` at most `base_rate_high` | DAT-159: the ends of the Wilson interval of card C31, present only where the numerator does not exceed the denominator |
| `present_by_pay_band` | `count` | integer | DAT-160: one fact for each segment (`worker`, `resident`), pay band and bound (`estimate`, `low`, `high`), the three in the `qualifiers` |
| `estimate_low`, `estimate_middle`, `estimate_high` | `qar` | number, in that order not decreasing | DAT-161 |
| `estimate_driver_swing` | `qar` | number, 0 or more | DAT-161: the swing of one uncertain parameter of card C33, with the parameter key and its rank in the `qualifiers` |
| `catchment_share_outlet` | `percent` | number | DAT-162 (C34): the share of the user's outlet |
| `catchment_share_competitors` | `percent` | number | DAT-162 (C34): one fact for each cell of the split by competitor category and distance band, the category and band in the `qualifiers`, never a place |
| `scenario_low`, `scenario_middle`, `scenario_high` | `qar` | number, in that order not decreasing | DAT-162 (C35) |
| `venue_busyness_index` | `relative_index` | integer, 0 to 100 | DAT-157 (card C37): the published index of one venue, day of week and hour |
| `night_lights_radiance` | `radiance_nw_cm2_sr` | number, 0 or more | DAT-157 (card C36): the value of a frame cell and month, or the mean of card C36 for an area |
| `population_grid_people` | `count` | integer | DAT-157 (card C38): the sum of whole cells for an area and year, with the age band and the sex in the `qualifiers` |
| `register_openings`, `register_closures` | `count` | integers, 0 or more | DAT-164 (card C22): the register companies of an area that open or close in a month, with the route (`dates` or `snapshot`) in the `qualifiers`, the same value as the `route` input of `openings_closures` in [08_BACKEND.md](08_BACKEND.md) |
| `register_without_date` | `count` | integer, 0 or more | DAT-164: the register companies of the area that the dates route counts in no month, shown beside the two counts |
| `talent_pool` | `count` | integer | DAT-165 (card C39): the residents of one occupation group and pay band range who live within reach, with the group, the band range and the cut-off in the `qualifiers` |
| `competing_demand` | `count` | integer | DAT-165 (card C39): the jobs of one occupation group within reach, with the group and the cut-off in the `qualifiers` |
| `talent_ratio` | `ratio` | number, one decimal | DAT-165 (card C39, MTH-122): qualified people within reach per competing job within reach, for one occupation group and one cut-off of 10, 20 or 30 minutes, absent when the reason key is `ratio_input_withheld` or `no_competing_jobs` |
| `commute_total` | `count` | integer | DAT-165: the home-to-work total from one whole home municipality of `ha_home` to the site's snapped catchment, an exact sum of published `home_area_share` rows, with the home municipality's unit and the snapped area in the `qualifiers` |
| `sites_covered_demand` | `count` | integer | DAT-166 (card C40): the demand that the three sites of the base run cover |
| `sites_set_cover_count` | `count` | integer, 1 or more | DAT-166: the fewest eligible candidates that cover all demand in the base run |
| `branch_shared_reach` | `count` | integer | DAT-166: the demand within reach of one own branch and of at least one of the three sites, with the branch's label key in the `qualifiers` |
| `branch_shared_reach_share` | `percent` | number, 0 to 100 | DAT-166: that demand's share of the branch's own covered demand |
| `sites_hold_runs`, `sites_runs` | `count` | integers, `sites_hold_runs` at most `sites_runs` | DAT-166: the runs whose three sites equal the base run's, of how many runs |
| `sites_sensitivity_index` | `ratio` | number, 0 or more | DAT-166: the total-order index of one uncertain input, with the input key in the `qualifiers` |
| `price_per_ft2_median`, `land_price_per_ft2_median` | `qar_per_ft2` | number | DAT-167 (card C41): the median sale price per square foot of one district, use and quarter, over all kept deals or over the kept deals of land without a building |
| `price_deal_count`, `land_deal_count` | `count` | integer, 1 or more | DAT-167: the deals behind each price, one beside every price fact |
| `price_deal_value` | `qar` | number | DAT-167: the sum of the prices of those deals |
| `guide_land_price` | `qar_per_ft2` or `qar_per_m2`, as the layer states it | number | DAT-167: the 2026 guide price of one district and use category |
| `unit_price_median` | `qar` or `qar_per_m2`, by its price basis | number | DAT-167: the median price of one unit type, district and quarter |
| `affordability_years` | `years` | number, 0 or more | DAT-167: years of pay of a `per_unit` median against the Public mean wage of one occupation group, the group in the `qualifiers` |
| `credit_growth`, `sector_growth` | `percent` | number | DAT-167: the growth of a sector's bank credit, and of the same sector's Public series, over the same two periods |
| `firms_per_tower` | `count` | integer, 1 or more | DAT-168: the companies of the financial centre's register at one tower or building, or in one district where the card gives none |
| `accident_count` | `count` | integer, 0 or more | S3-T12: the sum of the published `total` of one source zone and year of `pub_accident_zone`, `inferred` (the measure and the zone crosswalk are reviewed, not published), with the caveat `accidents_recorded_not_risk` |
| `accident_source_zone` | `published_text` | the source's own `zone` number as text | S3-T12: the `source_zone` of the same `pub_accident_zone` row as its `accident_count`, `observed`, with that count's period, geography and lineage; the browser shows the source zone only from this fact |
| `register_company_name` | `published_text` | the exact released text of one financial-centre company's selected-language name when that text holds a digit and `Fact.contract` admits it (DAT-155) | S3-T09 box 2: qualifiers `field` (`name_en` or `name_ar`) and `language` (`en` or `ar`); a name with no digit is a label; a digit-bearing name the contract refuses is not a label; an absent or blank selected-language name is unavailable; activity is not this metric |

| Caveat key | Carried by |
|---|---|
| `forecast_backtest_range` | every fact of a forecast (DAT-158) |
| `estimate_on_simulated_inputs` | the three cases of a site estimate while an input is Simulated or Synthetic (DAT-161); a required backend origin marker under decision 0035 item 3, with no audience label and nothing rendered by the template writer |
| `scenario_not_forecast` | every fact of a scenario (DAT-162) |
| `company_web_lead_shell_only` | the `NO_DATA` coverage row for registered `company_web` when no selection or receipt is supplied to the ordinary completeness audit: opt-in, lead-shell only, not selected by ordinary build-public (decision 0076 item 2); no company-web release table is produced |
| `tender_fetch_own_run` | the `NO_DATA` coverage row for registered `tenders_pub` while its separate archive is not yet pinned and assembled (decision 0084 item 2); no `pub_tender` row may be emitted |
| `accident_source_missing` | the `NO_DATA` coverage row for the registered `accident` source while no verified partition is pinned (S3-T12); no `pub_accident_zone` row may be emitted, and the accident read answers `NO_DATA` with reason `accident_source_missing` before it queries the absent table |
| `accidents_recorded_not_risk` | every fact from `pub_accident_zone`: recorded accidents on the source's own zone and year, never a risk, safety or danger verdict |
| `base_rate_not_your_chance` | every fact of a base rate (DAT-159) |
| `present_by_pay_band_assumed` | the figure of people present by pay band (DAT-160) |
| `relative_busyness_not_people` | every fact from `pub_venue_busyness` (DAT-157) |
| `trade_coverage_gap` | a Comtrade cell the requested selection does not cover (`pub_comtrade_trade`) |
| `trade_mirror_separate` | a partner-mirror row, kept apart from the reporter series (`pub_comtrade_trade`) |
| `night_lights_not_activity` | every fact from `pub_night_lights` (DAT-157) |
| `live_traffic_provider` | every fact computed over a traffic-aware area from the provider (DAT-163) |
| `grid_cells_summed` | the whole-cell sum of `pub_pop_agesex_grid` (DAT-141) |
| `register_dates_as_published` | every dates-route count of register-company openings or closures, and no other count (DAT-164) |
| `register_snapshots_between` | every snapshot-route count of register-company openings or closures, and no other count (DAT-164) |
| `labour_pool_not_applicants` | every talent-pool figure: covered earners living within reach, not applicants or job seekers (DAT-165) |
| `runs_not_probability` | every fact of the best three sites and "how sure" (DAT-166) |
| `price_not_rent` | a guide or recorded price that stands near a cost input, and the price range used for a missing rent (DAT-166, DAT-167) |
| `guide_price_not_market_price` | a guide land price set against recorded deal prices (DAT-167) |
| `deal_count_shown` | every price of a sale median, shown with its deal count (DAT-167; card C14) |
| `accident_partition_bound_unconfirmed` | the `NO_DATA` coverage row for registered `accident` while its year-partition byte bound is unconfirmed (decision 0046, ruling L-707 K1, as document 04 section 2 records it; OI-210; OI-309); no bound is invented and no release row is emitted |
| `places_fsq_fetcher_owned_by_s2_t15` | the `NO_DATA` coverage row for registered `places_fsq` while its fetcher remains the one owned by S2-T15 (decision 0040, Held public tables and their use; decision 0046 item 4); this row emits no `pub_place_fsq` row |
| `weather_fetcher_owned_by_s2_t14` | the `NO_DATA` coverage row for registered `weather_openmeteo` while its fetcher remains the one owned by S2-T14 (decision 0040, Held public tables and their use; decision 0046 item 4; decision 0098 item 5 names S4-T09 as its first field reader); no release row is emitted from this row |
| `bldg_ovt_part_not_required` | the `NO_DATA` coverage row for registered `bldg_ovt/part-00288`, which stays registered and is not fetched because it lies outside the required building-part set (decision 0090 item 2); no `gazetteer` row is emitted from this part |
| `gis_schema_unconfirmed` | the `NO_DATA` coverage row for registered `gis_imagery_history` while its schema stays unconfirmed (decision 0046 item 5 lifts only the direct-URL flag); no schema, view, export or fetched value is activated |
| `acquisition_bound_unconfirmed` | the `NO_DATA` coverage row for a registered S2-T29 page whose acquisition byte bound is unconfirmed (`insurance_tables`, `manateq_tariffs`, `monaqasat_classified` and `schools_private_directory`; decision 0064 item 22; OI-309; OPEN_ITEMS.md, S2-T29 build pass 5, O11); no bound is invented and no release row is emitted |
| `event_list_not_complete` | the `NO_DATA` coverage row for registered `events_visit_qatar` while no dated copy is chosen (decision 0255); the page lists events that its publisher chose, the list may not be complete, and nothing read does not mean that no event takes place; no release row is emitted |
| `qncc_schema_evidence_pending` | the `NO_DATA` coverage row for registered `events_qncc` while its nested registration schema and a safe archival input are still unreviewed (OPEN_ITEMS.md, S2-T29 build pass 5, O1/O2); no release row is emitted |
| `tawteen_anonymous_access_not_approved` | the `NO_DATA` coverage row for registered `suppliers_tawteen`, which stays a refusal-recording row because anonymous access is not approved (decision 0026 item 2; ruling L-899; OPEN_ITEMS.md, S2-T29 build pass 5, O3); no connection is made and no release row is emitted |
| `cdse_provider_contract_pending` | the `NO_DATA` coverage row for registered `satellite_cdse_backup` while official provider-contract verification is pending (decision 0066 item 3); documentation reading does not activate acquisition and no release row is emitted |
| `fc_activation_review_pending` | the `NO_DATA` coverage row for the registered `fc_register` public page while its pin, form fields and byte bound await the lead's activation review (document 04 section 2, the decision 0022 paragraph, and Register file declarations (S2-T49)); decision 0098 item 5 adds no release table from the page, and no release row is emitted from this row |
| `citation_page_not_served` | the `NO_DATA` coverage row for the registered landmark citation page the publisher no longer serves (decision 0107 items 1 and 3); the row stays registered, no request is sent, and a later successful probe removes the reason in a new task (OI-411). Also the one unavailable citation snapshot of decision 0168 items 1 and 2, with this run's observed reason `http_status` or `unreachable`: NO_DATA carries the obligation to refetch after go-live (OI-494), never fresh credit from an older snapshot |

**Example 1, Public (illustrative values).** Zone 69 electricity use, 2025 against 2021: 3.34 times
(master design section 9, Qatar Open Data Portal, CC BY). Identifiers are examples.

```json
{"fact_id": "f_ab3c9e1d7f2a4b6cab3c9e1d7f2a4b6c", "value": 3.34, "unit": "ratio", "period": "2021/2025",
 "geography": {"kind": "public", "public_code": "zone:69"},
 "provenance": "public", "input_classes": ["public"], "evidence_status": "observed",
 "reliability": "not_applicable", "coverage_keys": [],
 "caveat_keys": ["activity_proxy_not_population"],
 "label_en": "Electricity use, 2025 against 2021",
 "label_ar": "<Arabic label, pending native review>",
 "lineage_ref": "lin_pub_zone_utility", "release_id": "5f2c9ab04e7d1c3a5f2c9ab04e7d1c3a5f2c9ab04e7d1c3a5f2c9ab04e7d1c3a"}
```

**Example 2, Synthetic composite (illustrative values).** Median net pay band of covered earners
living within a five-minute walk. It combines band counts from `resident_pay` (Synthetic) over three
units with the band boundaries of section 5 (Public), so its chip shows Synthetic and its drawer lists
both classes. "Observed" here means read from the release; it does not mean real.

```json
{"fact_id": "f_9c4e2a7b1d0f6e3a9c4e2a7b1d0f6e3a", "value": "B03", "unit": "wage_band", "period": "2025-11",
 "geography": {"kind": "release_units",
               "unit_ids": ["rp_all_money:m:000042", "rp_all_money:c:000107", "rp_all_money:c:000108"]},
 "provenance": "synthetic", "input_classes": ["synthetic", "public"], "evidence_status": "observed",
 "reliability": "standard", "coverage_keys": ["covered_private_sector_only", "not_measured_shown"],
 "caveat_keys": ["synthetic_not_evidence_about_qatar"],
 "label_en": "Median net pay band, covered earners living within reach",
 "label_ar": "<Arabic label, pending native review>",
 "lineage_ref": "lin_resident_pay", "release_id": "5f2c9ab04e7d1c3a5f2c9ab04e7d1c3a5f2c9ab04e7d1c3a5f2c9ab04e7d1c3a"}
```

### 9.1 Subjects

Every claim and component slot of the assistant catalogues has a subject
([09_AI_ASSISTANT.md](09_AI_ASSISTANT.md)). The subject decides which facts may fill its slots. The
validator reads it from the resolved subject and the fact's fields, never from wording
([decision 0016](decisions/0016-version-1-covers-the-whole-initiative.md) item 20,
[decision 0017](decisions/0017-public-data-additions-and-public-splits.md) item 9).

| Subject | Names | Identified by | Accepts |
|---|---|---|---|
| `area` | a drawn, radius or travel-time area, or the release units of an evidence block | `area_id` | Public, Synthetic, Simulated and Suppressed facts, observed or inferred. Inferred includes a Public or Simulated figure apportioned to the area (DAT-147). |
| `place_public` | a real named public place: a gazetteer entry, a `pub_place` or `pub_place_fsq` record, a venue of `pub_venue_visits` or `pub_venue_busyness`, or a commercial point of `pub_poi_comm` or a health centre of `pub_health_centre` ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 3, DAT-168) | `place_key`, `place_id`, `fsq_place_id`, `venue_key` or `feature_key` | Public facts only; for a named competitor of the catchment-share scenario (DAT-162) also its distance from the user's outlet, whose inputs are Public and the user's own point. No share, score or estimate is attached to it. |
| `register_company` | one real company of the public business register or of the financial centre's public register, a row of `pub_register_company` ([decision 0022](decisions/0022-real-register-companies-with-a-synthetic-world.md)) | `registration_number`, which the application resolves and never sends to the model or writes to an egress record, a ledger row or a log | Public facts of `pub_register_company` (the fields the register publishes, person names excluded); the Synthetic fact `employee_count` of its row in `register_company_list`; and, in a list, the rank and fit facts that tested code computes over the card fields, the employee count, Public inputs such as free-flow drive time and the user's typed criteria and weights, with the stability facts of DAT-134. Never a Simulated fact, an estimate, share or score, or a wage, wage bill or other labour or residence fact of the company: those appear only in released aggregates of `area` subjects, and in the company's own seat only as its design provides (rule 8 of AGENTS.md; [decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 15 removes the oversight seat). |
| `fdi_project` | one published investment announcement of `fdi_projects` | `project_key` | Public facts only, read from `fdi_projects` and its source; never a fact computed with a synthetic, protected or simulated input |

The `district` subject accepts Public slots only, identified by the publisher's own district label with its municipality, never a drawn area, never apportioned and never an `area` subject (S2-T17; [decision 0073](decisions/0073-s2-gate-decisions-district-subject-venue-notes-and-a-spike-assertion.md) item 1).

The other subjects of the claim catalogue accept Public facts only, including, for `scenario`, the
user-input facts of DAT-92 whose provenance is Public; a scenario fact that draws on a Simulated or
Synthetic input fills an `area` slot instead (DAT-162). A Suppressed fact may fill a slot whose
subject accepts the class the fact would otherwise have. No Synthetic or Simulated fact, and no
estimate, share, score, rank or fit, fills a slot whose subject is a real named place, building,
business or project ([decision 0019](decisions/0019-forecasts-estimates-scenarios-and-self-serve-sources.md)
item 1). The one exception is the `register_company` subject, which accepts its employee count and,
in a list, its rank and fit facts, as its row states ([decision 0022](decisions/0022-real-register-companies-with-a-synthetic-world.md) items 4 and 5). The
subject `synthetic_firm` of the named synthetic firms is retired by decision 0022, and the validator
rejects it (DAT-145).

| ID | Requirement | Conformance test |
|---|---|---|
| DAT-145 | Subjects and the facts they accept are exactly those of section 9.1. The validator rejects a Synthetic or Simulated fact in any slot whose subject is not `area` or `register_company`; in a `register_company` slot, a Simulated fact, a Synthetic fact other than its `employee_count` and its list rank and fit facts, an estimate, share or score fact, and a wage, wage bill or other labour or residence fact of the company ([decision 0022](decisions/0022-real-register-companies-with-a-synthetic-world.md) items 4 and 7); a fact about one register company's employee count outside a `register_company` slot; an estimate, share or score fact (DAT-161, DAT-162) in a slot whose subject is a `place_public`, `fdi_project` or other real named place, building, business or project; a `register_company` subject whose key is not a `registration_number` of the mounted `pub_register_company` (a `SYN-` key, an `fk_` key or a number absent from the table); the retired subject `synthetic_firm`; and an `fdi_project` slot whose fact lineage names a table other than `fdi_projects`. A rejected response gets one repair, then the template fallback. | One fixture for each rejected combination, a `synthetic_firm` subject, a `SYN-E-` or `fk_` subject key, a key absent from the mounted table, a wage fact of one company in a `register_company` slot and an estimate in a competitor's `place_public` slot included; each accepted combination passes, a `register_company` subject of the mounted stand-in register with its Public card facts, its employee count and a list rank included; changing only the label text changes no decision. |

### 9.2 The area record

An area is a polygon the user draws, a radius from a point, or a walk or drive time from a point; a
drive time can be taken at an hour of day
([decision 0016](decisions/0016-version-1-covers-the-whole-initiative.md) item 6). With the optional
live traffic provider, a traffic-aware drive-time area is a second route into the session, through the
adapter, and is registered as a session polygon (DAT-163). `make_area` returns one area record when
an area is made; a drive refused under PRV-135 returns `NO_DATA` with `point_without_base_cell` and
no area record. A request by a returned `area_id` alone decodes that area through BE-86 of
[08_BACKEND.md](08_BACKEND.md) and returns the original area record unchanged
([decision 0087](decisions/0087-make-area-by-a-returned-area-id.md)). Its JSON Schema is `contracts/area.v1.schema.json`.

| Field | Content |
|---|---|
| `area_id` | the identifier that `make_area` returns ([08_BACKEND.md](08_BACKEND.md)); the same request on the same release gives the same id. A point-read fact of decision 0218 item 11, and of the part `here` of decision 0238, uses this identifier as its `area_shape` geography and never repeats the decoded point |
| `release_id` | the mounted release |
| `shape` | `polygon`, `radius`, `walk` or `drive` |
| `request` | exactly the fields of its shape, with values from the closed lists of [08_BACKEND.md](08_BACKEND.md): `shape_id` (the SHA-256 of the canonical polygon that the user drew and the session registered, EPSG:4326); or `point` (latitude and longitude, or a gazetteer key) with `radius_m` for `radius` or `minutes` for `walk` and `drive`; for a `drive` at an hour of day, `day_type`, `hour` and `summer`; for a `drive` at a dial situation, `situation` and `summer` |
| `anchor_cell` | the base cell of the point; for a drawn polygon, the base cell of its representative point ([08_BACKEND.md](08_BACKEND.md), `eii_core.shapes`). A drawn polygon snaps as drawn, with no anchor (PRV-17, PRV-18). Null when the point has no base cell (section 1.1): no nearest or neighbouring cell is substituted. A radius, walk or drive area built from such a point carries no `protected` entry, and every protected and Simulated slot returns `NO_DATA` with reason `point_without_base_cell` ([06](06_PRIVACY_AND_DISCLOSURE_CONTROL.md) PRV-135; [decision 0030](decisions/0030-frame-grid-by-index-ownership-and-two-nullable-keys.md) item 10). A drawn polygon is not built from a point and snaps as drawn (PRV-17). |
| `requested_shape` | GeoJSON geometry of the shape the request produced: the polygon, the circle or the travel-time outline |
| `traffic` | `free_flow`; the `traffic_hourly` key (`day_type`, `hour`, `summer`) of a drive at an hour of day; or, for a drive at a dial situation, `situation` (one of the four situation keys of DAT-76) and `summer` (a value that `situation_windows` allows for that situation), for which the outline takes on each road link the speed of the link's length over the arithmetic mean of the link's times over the hours that `situation_windows` gives the situation, on its day type and that summer setting, rounded half-up to a whole km/h, a link without a `traffic_hourly` row at an hour taking its free-flow time for that hour ([decision 0021](decisions/0021-one-speed-for-a-link-and-an-hour.md) item 8) ([07_ECONOMIC_METHODS.md](07_ECONOMIC_METHODS.md) C25) |
| `protected` | absent in public-only mode and for an area built from a point with no base cell (PRV-135); otherwise one entry for each evidence block: `block`, `partition_id`, `tier`, sorted `unit_ids`, `unit_set_sha256` and the snap report of PRV-22, with the note code `SNAPPED_TO_WHOLE_UNITS` (the snap sentence) |
| `apportioning` | present when a figure is apportioned to the area: the method key and version of [07_ECONOMIC_METHODS.md](07_ECONOMIC_METHODS.md), and the identifier and weight of each release unit or official geography that the shape intersects |
| `provider_note` | present only on an area that entered through the provider adapter (DAT-163): an object with no additional properties and exactly five required fields — `provider` (the literal `tomtom`), `request` (an object with no additional properties and exactly three required fields: `latitude`, a number from -90 to 90; `longitude`, a number from -180 to 180; and `minutes`, one of 5, 10 and 15, the drive cut-offs of [08_BACKEND.md](08_BACKEND.md); it holds no key, no token and no other field), `retrieved_at` (a UTC timestamp), `response_sha256` (64 lowercase hexadecimal characters) and `attribution` (the literal `© TomTom`); absent on every other record |

Only figures from the protected record types (business register, employment, residence, wages)
snap to whole release units. They read the `unit_ids` of a `protected` entry and carry its snap
report. Public point layers and the Simulated road links of `traffic_hourly` are selected by the
exact `requested_shape`, and so are the whole cells of `pub_pop_agesex_grid` whose centres lie inside
it (DAT-141). Public statistics and the Simulated presence and flow counts reach the area
only by apportioning (DAT-147); the whole-cell sum of that grid is not an apportionment. A drawn
shape, an area from the provider adapter and their records live only in the session store of the
session and seat that drew or requested them; no `app` table holds either (DAT-149).

| ID | Requirement | Conformance test |
|---|---|---|
| DAT-146 | A request carries exactly the fields of its `shape`. A drawn polygon is valid, has one outer ring and no hole, lies inside the mapped land area (section 1.1) and keeps within the vertex and size limits of [08_BACKEND.md](08_BACKEND.md); no request is the complement or the difference of other areas. Geographic validity is checked against the union of the eight municipality polygons, not the union of stored cell shapes. A valid drawn polygon may cross land without a base cell and still selects and snaps under PRV-17 and PRV-18. PRV-135 applies separately to a point used as an origin. The record is a deterministic function of the request and the mounted release: the same request gives a byte-identical canonical record and the same `area_id` (PRV-19). A protected table is read only through the `unit_ids` of a `protected` entry, never through a shape, cell or coordinate (BE-54). An outline built with `traffic_hourly`, at an hour or at a dial situation, gives every fact computed for the area the provenance Simulated through the least-real rule (DAT-91, SYN-54); a traffic-aware area from the optional provider is not such an outline but a registered polygon (DAT-163). In public-only mode, and for an area built from a point with no base cell ([06](06_PRIVACY_AND_DISCLOSURE_CONTROL.md) PRV-135; [decision 0030](decisions/0030-frame-grid-by-index-ownership-and-two-nullable-keys.md) item 10), the record has no `protected` entry (BE-105). A drive-time `minutes` value above 30 is refused ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 17; TST-256). Walk and drive cut-offs stay 5, 10 and 15 minutes, and drive 20 and drive 30 are accepted only for `staffing_and_pay` (PRV-111). | Schema fixtures for each shape; a polygon with a hole, a multipolygon, a self-intersecting ring and a point outside the mapped land area each fail, the point also when the geometry of a stored cell contains it; a valid polygon that crosses land without a base cell is accepted and selects and snaps under PRV-17 and PRV-18; a pin on land without a base cell is accepted, is not `OUT_OF_SCOPE` and is answered under PRV-135 ([decision 0030](decisions/0030-frame-grid-by-index-ownership-and-two-nullable-keys.md) item 10); a complement request fails; a `traffic` field with an unknown situation key, or with a `summer` value that `situation_windows` does not allow for its situation (`ramadan_iftar` with `summer = true`), fails; repeated requests give byte-identical records; a protected read without a `protected` entry fails; a fact for a traffic-dependent outline whose provenance is not Simulated fails. A record of an area built from a point with no base cell that carries a `protected` entry fails. |
| DAT-147 | A Public statistic stays on its official geography. When `eii_core.calc` apportions one to an area, the fact has geography kind `area_shape` with `apportioned_from` naming the official geography, `evidence_status` `inferred`, the caveat key `apportioned_estimate`, and a lineage naming the apportioning method and version ([decision 0016](decisions/0016-version-1-covers-the-whole-initiative.md) item 6). Released `presence_count` and `flow_hourly` estimates reach a drawn area the same way, with `apportioned_from` `release_units`, as post-processing of published leaves only; a value that draws on a withheld presence group returns `BELOW_PANEL_MINIMUM` (PRV-58, PRV-122). No fact from a Protected table has geography `area_shape`, and no row of a Public split table is apportioned (DAT-141); the sum of whole cells of `pub_pop_agesex_grid` over an area is not an apportionment, has no `apportioned_from`, and follows DAT-141, and so is the mean of the `pub_night_lights` frame-cell values whose centres lie inside an area, each cell counted once, Public and Observed with the caveat keys `calculated` and `night_lights_not_activity` and no `apportioned_from` (card C36, DAT-157). | Fixtures: an apportioned fact marked `observed`, without `apportioned_from`, without the caveat or without method lineage fails; an apportioned value over a withheld group that is not `BELOW_PANEL_MINIMUM` fails; a protected-table fact with `area_shape` fails; an apportioned split row fails, including one of `pub_pop_agesex_grid` that is weighted by area instead of summed by whole cells; a `pub_night_lights` area figure that sums the cells, is apportioned or carries `apportioned_from` fails, and the mean over the frame-cell values 4 and 10 renders 7, with `NO_DATA` where no value exists (card C36); an exact-shape count of Public points passes as `observed`. |
| DAT-163 | With `EII_TRAFFIC_PROVIDER` set to `tomtom`, the key present and the presenter's offline control not set (ARC-135), a traffic-aware drive-time area may enter the session through the provider adapter, a second route beside the user's drawing ([decision 0019](decisions/0019-forecasts-estimates-scenarios-and-self-serve-sources.md) item 17). The adapter registers the returned outline as a session polygon, bound to the session and seat like a drawn shape: its record has shape `polygon` and `request.shape_id`, meets the validity rules of DAT-146 for a drawn polygon, and carries the `provider_note` of 9.2: the closed object with `provider` `tomtom`, the typed `request` (the resolved point and the minutes, no key), `retrieved_at`, `response_sha256` and the attribution `© TomTom`. The area is geometry and not a fact; the minutes are the user's own request, and no numeral of a tile or response is a fact (DAT-94). Nothing of a response is written to disk, to the release, to the ledger, to an `app` table or to a log (DAT-149); the note lives in the session store with the record, and a ledger row carries only the `shape_id`. A figure computed over the area follows the rules of a drawn shape (DAT-147), carries the least-real class of its released inputs (DAT-91) and the caveat key `live_traffic_provider`; a figure over a stored session area is repeatable for that area. With the default provider the record is as DAT-146 states, and a test, a gate, a command or the guided story never needs the provider: tests build the response from hand-made fixtures in the documented format, and no response is committed. | Fixtures: an adapter area without `provider_note`, one whose note is missing a field, carries an extra field or a malformed `retrieved_at` or `response_sha256`, one whose `request` is not an object, lacks `latitude`, `longitude` or `minutes`, carries a further field, holds a latitude or longitude outside its range or minutes other than 5, 10 and 15, one that does not pass DAT-146 as a polygon, one whose note holds a key or token, and a figure over it without `live_traffic_provider` fail; a response, or a hash of one, found in a release, ledger row, `app` table or log, and a numeral read from a tile or response as a fact, fail; with the switch `simulated`, the key absent or the offline control set, an adapter request fails with no outbound call; a repeated request for a stored session area gives the same figures; a test that calls the live service, or a committed response, fails. |
| DAT-164 | Openings and closures of register companies are Public counts, never generated ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 12). `eii_core.calc` computes them at request time for an area and a month from the register's own dates, the registration date and, where a register file shows it, the cancellation date, read from `pub_register_company`, and, from the first two kept snapshots onward, from `pub_register_snapshot`. Membership is compared by `registration_number`: a company present in month m and absent in m − 1 is an opening of m, and one present in m − 1 and absent in m a closure of m. An opening takes the entering month's location; a closure takes the preceding month's. An area counts the companies whose `registered_cell` for that location lies in it, as a Public point layer on the exact shape (DAT-147): on the snapshot route the location is the entering month's `registered_cell` for an opening and the preceding month's for a closure, each read from that month's `pub_register_snapshot` row; on the dates route the location is the `registered_cell` of `pub_register_company`. `registered_cell` may be null where the location is unresolved, and a company with a null `registered_cell` lies in no area, and a company of the area with no date is counted in no month by the dates route, the number of such companies in the area standing beside the two counts (`register_without_date`). The snapshot route returns `NO_DATA` with the reason key `snapshot_not_kept` while either snapshot of the pair is not kept. Each figure names which of the two routes it used, and the two routes are never added together. The counts are Public and Observed, with the caveat key `calculated` (card C22). `register_without_date`, the count of companies without a date that stands beside the dates-route counts, is not an opening or closure count: it carries `calculated` and neither register caveat. `register_dates_as_published` is carried by every dates-route count of openings or closures and by no other; `register_snapshots_between` is carried by every snapshot-route count of openings or closures and by no other. A count carrying the other route's caveat fails: a snapshot-route count that carries `register_dates_as_published` fails, and a dates-route count that carries `register_snapshots_between` fails. A dates-route count without `register_dates_as_published` fails. The fixed sentences are those of [11_DESIGN_DIRECTION.md](11_DESIGN_DIRECTION.md) section 10.13 and are not changed. A snapshot-route count is worded as companies newly present or no longer present between the named snapshots and carries no registration or cancellation-date claim. No rate, net change or survival figure is computed from them. No opening or closing month enters `month_change`, `outlet_register`, `register_company_list` or any Protected table. The attached records start and end their spells by the registration and cancellation dates, never by a generated rate and never by the snapshots, which are kept from 2026-11, after the reference period ([05_SYNTHETIC_WORLD_AND_SIMULATION.md](05_SYNTHETIC_WORLD_AND_SIMULATION.md) SYN-12, SYN-72). Both dates are therefore attacker knowledge in the attacker-view audit, beside the released employee counts, with an entrant canary ([06_PRIVACY_AND_DISCLOSURE_CONTROL.md](06_PRIVACY_AND_DISCLOSURE_CONTROL.md) PRV-113 item 13, PRV-75; decision 0023 item 12). | Fixtures on the invented stand-in register: a company with a registration date in the month counts as an opening; one with a cancellation date counts as a closure; one with no date counts in no month and in the beside count; two snapshots give the opening and the closure of the month, and with the earlier snapshot not kept both are `NO_DATA` with `snapshot_not_kept`; a company absent from both the later snapshot and `pub_register_company`, whose earlier snapshot places it in the selected area, still counts as a closure of that area, computed from the released tables alone; a figure that adds the two routes, a dates-route count without `register_dates_as_published`, a snapshot-route count that carries `register_dates_as_published`, a dates-route count that carries `register_snapshots_between`, a snapshot-route count without `register_snapshots_between`, a snapshot-route figure that claims a registration or cancellation month, a planted `register_without_date` that carries either `register_dates_as_published` or `register_snapshots_between`, and a rate, net change or survival figure computed from the counts each fail; a generated opening or closing month, an `openings` column in `month_change`, a company's month in `register_company_list` and a spell outside its company's registration and cancellation months each fail. |

### Fixed Public context reads (S3-T14)

The fixed readers `eii_product.tools.public_context.read_night_lights`,
`read_population_age_sex` and `read_venue_busyness` consume in-memory projections
of the verified release tables named by DAT-157. They perform no IO. The area
readers bind the canonical area identifier to the release and select source-cell
centres with boundary inclusion. Only `eii_core.calc.public_context` computes the
mean or the whole-cell sum, using exact arithmetic and one display rounding.
Returned area facts use `area_shape` with `area_id` and no `apportioned_from`.
S3-T22 forced difference F7 replaces the former shapely `geometry` argument with
`area: CircleOutline | PolygonOutline`. Night-light `centres` are a mapping of
integer cell keys to `(latitude, longitude)` float tuples. `area_outline.covers`
delegates a Circle to `eii_core.shapes.within_radius` around the requested pin
and requested cutoff, and a Polygon to `point_in_polygon` on the exact ring,
boundary included. No buffer, bounding box, snapped-cell selection or
apportionment enters these readers; calculator calls and fact construction
remain unchanged ([decision 0061](decisions/0061-public-routes-of-slice-s3.md) item 12).

Empty selections and unresolved source chains return `NO_DATA` with the existing
`missing_input` reason, never an imputed value.

Under [decision 0169](decisions/0169-besttime-card-after-go-live.md), C37 is delivered after go-live with reviewed keyed-acquisition and refresh receipts; its claim, component and headline are absent from the shipped catalogue.

The C37 reader selects exactly one place, weekday and hour. Its `VenueContext`
holds the fact and a `VenueLineage` row citation: the source chain, the selected
place/day/hour, the row's `retrieved_on` and nullable `provider_updated_on`.
The registry receipt's retrieval date is preserved separately; it never replaces
the row date. Browser lineage carries these row dates as `rowRetrievalDate` and
`providerUpdatedOn`; the card refuses dates that disagree with this citation.
Provider coverage reasons are copied only from the build's closed reason set.
There is no fill from another hour or venue and no provider request at runtime.

The C37 `VenueContext.binding` and the successful C38 reader result are
`ContextBinding` objects. Their `wire()` serialization carries the strict fact,
metric key, ordinary presentation and the same qualifiers used to build its
identity, beside the fact rather than as additional fact properties. C37 carries
`day_of_week` and string `hour`; C38 carries `age_band` and `sex`, with canonical
aggregate values `all` and `none`. Browser `FactBinding.qualifiers` preserves
these strings. The card refuses a displayed day, hour, age band or sex that
differs from the binding; its null all-ages payload maps only to canonical `all`.
A missing C37 fact has no binding; missing C38 input remains `NO_DATA`.

The display results are distinct from `Measure` and `CalculationFact` and cannot
enter their comparison or numeric input types. The closed context claims each
have one metric slot and their required caveat. Layout validation binds that
slot only to its own component; generic components and question input slots
refuse these metrics, including a C38 total with no sex breakdown. The browser's
`PublicContextCard` takes a closed payload with no ranking, criterion, chart or
additional-fact property and renders numbers, periods and dates through Fact
chips. Generic Brief slots refuse these metrics. Binding these readers to the
integrated application remains S3-T10's work; this task adds no store query,
public fetch or provider integration.

### Fixed Public construction pipeline read (S3-T12)

`eii_product.api.construction_pipeline.read_construction_pipeline` takes an
in-memory drawn polygon or multipolygon, its release-bound area ID, the release
ID, official municipality polygons and released `pub_building_permits` rows
with their source and boundary credits. The strict Fact identity list adds
`building_permits` as the Public count for `construction_pipeline`, retaining
document, permit and building type in the breakdown key.

For one supplied building-permit row, the layer payload and Fact registry pair
the Observed `document_count` on its municipality with the Inferred count on
the drawing. C18 uses `shape_overlap` and `apportion` with area weights. Both
features name the municipality. The drawn fact carries `apportioned_from`,
`apportioned_estimate` and the versioned method lineage (DAT-74, DAT-147).
Multiple rows return `REFUSED` with `multiple_municipalities`. The read makes
no selection by intersection size. Nonnumeric outcomes carry no features.

The mounted `construction_pipeline` layer selects `document_type=building_permit`,
`permit_type=New Building` and `building_type=all`. It returns the sorted
`months` of this series in `YYYY-MM` form and the selected `month`, defaulting
to the latest held month. A month outside that list returns `NO_DATA`. Whole
years are excluded. Each count is a single published row. A municipality
without a row retains its polygon in `not_ranked` with `missing_input` and no
fact. Counts and outlines use the credits of their own release rows.

For a drawing returned by `make_area` in this session, the layer checks
positive overlap against all the municipality polygons, including those
without a count. Exactly one overlap with a count supplies the row to the
reader above. The estimate's lineage includes the count and boundary
sources. Multiple overlaps give `area_reason=multiple_municipalities`.
No overlap or a missing count gives `area_reason=NO_DATA`. In either case
the municipalities remain and the drawing has no estimate.

### Mounted Public transport (S3-T24)

The existing Fact object and tool envelope are unchanged. The API factory accepts an
explicit release folder, verifies it with `check_release`, requires the completed
`load_receipt.json` for that identity, checks both engine entries, the table
inventory and row counts, and verifies the source-chain and manifest row digests.
It compares the named
`public_release_manifest` projection with `manifest_rows`. No folder is selected
from a request. A store without a verified mount refuses the two reads.

`GET /api/release` has exactly `release_id`, `release_kind`, `rules_version_id`,
`tables`, `artefacts`, `hour_keys`, `day_keys`, `month_keys` and `basemap_url`. Each table has exactly
`releaseId` and `tableName`, copied from the verified loaded manifest. The Public
mount reports `public_only`; it has no parameter-set or protected-window field.
Hour/day controls are unavailable in this Public-only context and their lists are
empty. The available night-light month list comes from the existing
`layer_night_lights_months` fixed read. Each `artefacts` entry has exactly `releaseId`, `path` and `sha256`, binding the verified manifest path/hash to the mounted release for artefact-linked facts (proposed decision 0088). The summary contains no display values.

The nullable `basemap_url` is operational asset configuration, not a Fact or a
release-table binding. The API factory accepts the closed, trusted
`basemap_name` selection `basemap.pmtiles` or null (the default); every other
name refuses configuration. Installed and embedded serving select that name
only after the checked manifest lists exactly one
`artefacts/tiles/basemap.pmtiles`. With no basemap entry the selection is null
and health reports `tiles: missing`; a duplicate entry refuses as
`basemap_missing`. With no glyph range, serving selects no release font
directory and health reports `fonts: missing`. Only a verified mounted release can expose the corresponding
`/tiles/basemap.pmtiles` URL. A direct factory mount without that selection
reports null. Map assets are not release tables, but under
[decision 0096](decisions/0096-release-artefacts-are-single-files-under-artefacts.md),
accepted 2026-11-23, the basemap and glyph ranges
`artefacts/fonts/<stack>/<range>.pbf` are release artefacts listed in
`manifest.artefacts` and inside release identity; start-up's exact inventory is
not relaxed. A named asset whose file later fails still uses the existing tile
route and fails its range/geometry proof; it is never replaced by another
archive.

The browser independently reads this closed summary before requesting an
extract. With a null name it keeps the asset-absent land/sea stage and
requests no tile or glyph; an absent mount or a refused summary shows the
closed refusal state of document 08, **Closed web reasons (S3-T11 early round,
Part C)**, and mounts no stage. A named extract can
load even when the opening Public figure is unavailable. Unknown summary
properties and names still refuse; no pathname, external URL or identifier is
inferred from a fact. The local map browser server now loads its disposable
invented Public release before naming the invented extract; its production
route, range, glyph, geometry, language/theme and missing-asset assertions are
unchanged. This fixture's recording connection is not live two-store evidence.

`GET /api/facts/{fact_id}/lineage` accepts only the DAT-93 identifier pattern,
with no body or query. Its exact keys are `fact_id`, `release_id`, `lineage`,
`sources` and `binding`. An unknown identifier refuses: this mount matches only
facts emitted by the existing closed Public layer/card readers and by the
`POST /api/playbooks/{playbook}` answers of this process. Card chains validate
before serialization and the ledger transaction; their index entries are
admitted only after that transaction commits. A playbook answer's facts are
validated inside its ledger transaction, so a refused chain rolls the answer
back with `INTERNAL` (HTTP 500) carrying the chain's closed `message_key`
(document 08, **Closed API reasons (S3-T11 early round, Part B)**), and are
admitted only after that transaction commits, before the answer's event stream exists. An answer's facts are held
for the one admitted `eii_session` that received the answer (BE-109): the
lineage read resolves them only for the session that the trusted seat
dependency verifies, and another session, an unknown key or no session gets
`NOT_FOUND`. Layer and card facts stay process-wide. A failed
ledger write leaves no new fact eligible for the lineage read. The transport
neither decodes the identifier nor adds a fact table. The Fact's
`lineage_ref` selects `sector_facts_lineage`; its loaded `table_name` must exist
in the verified manifest. `transform` supplies `method` and `methodVersion`.
The existing reader's initial table selection uses `public_lineage_for_table`,
which reads stored table bindings rather than constructing a lineage identifier.

The lineage projection has exactly `lineageId`, `releaseId`, `tableName`,
`method`, `methodVersion`, `sourceIds` and `inputClasses`; the C37 citation
also carries the existing `rowRetrievalDate` and nullable `providerUpdatedOn`,
copied from its fixed reader's selected stored row. Each entry in `sources`
has exactly `sourceId`, `kind`, `inputClass`, `publisher`, `datasetOrPage`,
`licenceOrTerms`, `licenceBasis`, `termsWords`, `termsReadOn`, `retrievalDate`,
`sha256` and `publisherPage`. Under [decision 0304](decisions/0304-the-source-panel-links-to-the-publishers-page.md)
item 4, only the lineage response adds `publisherPage` after verification. It
holds the publisher's HTTPS page from the checked product table, by exact
source key then family, or null. For a fact of `pub_night_lights`, after the whole chain of the
table is checked, `sourceIds` and `sources` keep of the monthly files
(`ntl_blackmarble/` and one segment) only the one whose segment is the fact's
own `period`, beside every other contributor in its order and beside the bare
word `ntl_blackmarble` where the rows carry it, and a fact whose month has
neither is refused with `source_missing`. A layer row may name only its own
cited monthly file or the cited bare family word; another contributor keeps
its credit but cannot stand as the named source of that row
([decision 0236](decisions/0236-a-figure-of-one-month-opens-its-own-file.md)).
For a figure of the residents sheet (`residents_sheet`, which reads
`pub_population_municipality`, `pub_population_age` and
`pub_population_age_sex`), after the whole chain of its table is checked as
before, `sourceIds` and `sources` name only the declared files of that table
from which the figure's own rows come. A sum names the files of all the rows
it adds; a share names the files of its numerator and of its denominator. A
figure with a row whose `source_id` is not a declared source of the table, or
a figure without a file of its own, is refused with `source_missing`, and no
other file stands in for it. Values, identifiers, periods and units do not
change. The answer also holds `age_since` and `sex_since`: the first year of the
unbroken run up to the shown year in which every cell of the table, by
municipality, age group and sex, equals the shown one, or the empty text when the
year before differs in one cell, holds other cells or is missing. The card then
says that the source publishes the same figures for every year since that one,
beside a figure whose source is there. The population by age and sex of method
card C38 is another figure, read from the published population grid, and keeps
its complete credits.

For each released source key, `sector_facts_sources` reads `kind` and the
source's own `source_registry` credit. The three credit fields map from
`licence_basis`, `terms_words` and `terms_read_on` to `licenceBasis`,
`termsWords` and `termsReadOn` without changing their text. All three are
required on Public sources. The basis is `dataset`, `portal_terms`,
`provider_terms` or `owner_decision`. The publisher's wording must be nonblank
and may be the literal `terms to be read`. The terms date is a calendar date
in `YYYY-MM-DD` form or the literal `pending`. Only `retrievalDate` comes from
`retrieved_on`.

The layer payload's attribution records carry the same three credit fields
alongside their existing fields. The mount compares the outgoing credit by
`sourceId` with the verified registry even when the lineage is read again.
For a night layer, the complete first-read credits of every file of the table
stay in the process, outside the outgoing keys. Before any Fact is admitted,
the mount compares all three credit fields of that complete list with the
verified registry and checks the complete list for a displaced child, even
when a later read is clean. A night layer with features and no complete
first-read list refuses with `chain_refused`. The outgoing credits keep only
the file of the drawn month, the cited bare family word and other contributors.
The fixed source and lineage reads must match the verified release files.
Fabricated hashes, transforms and substituted credits refuse. Incomplete,
unknown, foreign and non-Public chains refuse the value and any layer
geometry dependent on it. When the only missing link is the terms wording of
a verified Public contributor, the refusal keeps that contributor's source id
and the context card names the missing link on that contributor in the
application's fixed words without showing a value, a source label or any
dependent geometry. No empty-source or zero fallback is supplied.
`POST /api/tools/resolve` and `POST /api/tools/make_area` carry the same eleven-field source records in `payload.sources`. Resolve copies each candidate's released `source_id` and projects one record per different id from the mounted `source_registry`. A walking or drive-time area projects the `roads_osm` record; a distance circle and a drawn shape carry an empty list. The area identifier and record stay unchanged. A missing row or an empty candidate `source_id` refuses with `chain_refused`. Without a mount the list is empty.

`POST /api/tools/point_context` (decision 0218 items 10 and 11) carries the same eleven-field records in `payload.sources`: one for each different `source_id` on which the answer rests, which are the zones that hold the point, or every zone row when none holds it, together with every health and planned-rail row that was looked at, including a centre outside the closed distance. Each zone row is read through `layer_zone_geometry` and bound by its table `zone`, its `zone_code`, its `source_id` and that source's retrieval date to the table's own `fact_lineage` lines, sealed manifest entry and `source_registry` rows. Each health and planned-rail row is bound the same way by its table, its `feature_key`, its `source_id` and that source's retrieval date. The binding is checked for every such row of the release, also for one that does not hold the point or does not win a nearest read, and also when a table has no row. Before the answer leaves, the table's lines and the sent records are compared with those of the verified files. A missing or incomplete link, a source outside the table's lines or a difference refuses the whole answer with 500 `INTERNAL`. A release that seals none of the zone, health or rail tables answers `NO_DATA` only when no covered slot remains.

Each distance and count fact of the point read has its own closed binding: the verified table transform and version, plus `calculation` `MTH-127` and `calculationVersion` `MTH-127-v1`, the contributing row's `rowSourceId` and `rowRetrievalDate`, and, for a distance, the exact `feature_key`. The present layer, card and playbook bindings are unchanged. A C9 multiple reused from the hero layer keeps its present `ranked_ratio` binding. A fact that both a layer and a point answer show, with one lineage, has the binding of the layer: once a layer has emitted it, in either order of the two requests, its chain opens for the session that holds it under the layer's metric with no qualifier, and a multiple that no layer has emitted opens under `ranked_ratio` with the qualifier `utility`. Point facts are validated before the ledger transaction. After that transaction commits, the one admitted `eii_session` that received the answer holds the checked chain of each fact, its lineage reference and its binding, and never the fact, the identifier of the place or a coordinate. Another session, an unknown key or no session gets `NOT_FOUND`. At the session cap the answer is 429 `RATE_LIMITED`. A failed write frees only a newly reserved session.

Decision 0238 adds `payload.here` to the same answer: the slots `building`, `plot`, `zoning`, `places`, `district` and `municipality`, and `order`. Each Fact of the tool opens a chain that also carries `method_key` from the closed list of that record, beside the publisher, dataset title and retrieval date of each source. A layer chain keeps its five keys.

Each source in `GET /api/building-heights` carries the same eleven fields.
The reader copies `licenceBasis`, `termsWords` and `termsReadOn` from that
source's own `licence_basis`, `terms_words` and `terms_read_on` in the pinned
heights manifest (fetched file or landmark citation) or the linked, pinned
building inventory manifest (each input). Only an older landmark citation
with both terms keys absent returns `null` for both terms fields. The drawer
names both gaps and the buildings still draw. A partial pair or any other
missing or invalid credit refuses the read with `heights_lineage`.

The fixed reads `sector_facts_employer_scale`, `sector_facts_census`,
`sector_facts_market_context`, `sector_facts_hotels` and
`sector_facts_visitors` return stored published values unchanged under MTH-01.
`sector_facts_residents_all` returns the stored municipality rows unchanged, and the national total is summed only in calc.
`sector_facts_licence_municipality_all` returns the stored licence municipality rows unchanged, and the national frame is compared with the residents rows only in calc.

`binding` has exactly `metricKey`, `presentation` and `qualifiers`. These are
companions, never properties added to Fact. Layer feature metrics and closed FDI
field slots supply their metric bindings. The card reader supplies the three
existing C36-C38 metric keys and copies its selection qualifiers (weekday/hour,
age band/sex) beside the Fact. A playbook answer binds each fact to the metric
key its evidence already carries and copies the same selection qualifiers from
its card step's entry, so a fact reached through a card call or an answer has
one binding. `presentation` is `ordinary` for this scope.
There is no numeric payload or arithmetic in these transport projections.
`web/src/api/release.ts` rejects unknown transport properties and projects these
closed records into the existing `RegistryInput` and `createRegistry`. Fact chips,
layer acceptance and the drawer resolve the same Fact identifier. Conflicting
base lineage records or source records with the same identity refuse rather than
selecting the first copy. The validated outer `fact_id` becomes the optional
`LineageRow.factId` companion in `RegistryInput`; row citations resolve by that
identity, so two facts sharing a stored lineage retain their own row dates.
This companion adds no property to Fact or to the lineage HTTP projection. Native population band keys remain opaque published-text
references with their original spelling and the same companion binding; the
transport does not parse or rename a source band.

The static `web/src/app/App.tsx` composes `MountedPublicShell`; that child owns
the mounted HTTP requests, state and effects. For the built-browser proof,
`web/src/app/MountedPublicShell.tsx` reads `?lang=ar` and
`?theme=light` from the page URL to bootstrap Arabic and the light theme;
other values default to English and the dark theme. The proof exercises every
language/theme pair against the mounted same-origin HTTP transport.

## 10. The economic graph

Graph tables are plain node and edge tables. Traversals are bounded: at most four steps per query
and fifteen nodes per drawn path (master design section 4).

`graph_node`: `node_id` string (`<node_type>:<code>`); `node_type`; `code` string; `label_en`,
`label_ar` string; `provenance` (`public`, `lineage`); `source_id` string (Y, null for `release` and
`table` nodes).

| `node_type` | Code | Source |
|---|---|---|
| `activity` | commerce activity code (7-digit commerce code; mapping requires a valid four-digit ISIC class and recorded human approval; or 6-digit legacy) | public licence datasets |
| `activity_class` | ISIC Rev.4 class, plus the single node `UNMAPPABLE` | UN classification tables |
| `place_category` | public places taxonomy category | open places release; the reviewed category mapping of `pub_place_fsq` |
| `input` | reviewed basket input key (for example `pasta`) | reviewed basket configuration |
| `tariff_line` | tariff code at eight digits or finer (the heading 1902 also holds instant noodles; master design section 9) | public customs imports |
| `origin` | ISO 3166-1 alpha-3 country code | public customs imports |
| `source` | `source_id` | `source_registry` |
| `table` | release table name | manifest |
| `release` | `release_id` | manifest |

In a committed review file an activity code is written in reversible dotted form, groups of four digits separated by dots when the code would otherwise be a bare run of eight or eleven digits, and the reader decodes that form back to the digits.

`graph_edge`: `edge_id` string; `edge_type`; `from_node_id`, `to_node_id`; `provenance` (`public`,
`lineage`); `basis` (`official`, `computed`, `editorial_reviewed`, `lineage`); `period` (Y);
`attr_value` decimal(18,4) (Y); `attr_unit` string (Y); `attr_value_2` decimal(18,4) (Y);
`attr_unit_2` string (Y); `source_id`.

| `edge_type` | From → to | Basis | Attributes |
|---|---|---|---|
| `classified_as` | `activity` → `activity_class` | `editorial_reviewed` (DAT-22) | none |
| `listed_as` | `activity_class` → `place_category` | `editorial_reviewed` | none |
| `needs_input` | `activity_class` → `input` | `editorial_reviewed` (basket) | none |
| `defined_by` | `input` → `tariff_line` | `editorial_reviewed` | none |
| `imported_from` | `tariff_line` → `origin` | `official` | value (QAR) and weight (kg), per `period` |
| `found_near` | `place_category` → `place_category` | `computed` (co-location quotient over public places of `pub_place` and `pub_place_fsq`, method in [07_ECONOMIC_METHODS.md](07_ECONOMIC_METHODS.md)) | quotient and permutation p-value |
| `sourced_from` | any Public node or `table` → `source` | `lineage` | none |
| `contains` | `release` → `table` | `lineage` | none |

| ID | Requirement | Conformance test |
|---|---|---|
| DAT-100 | An edge joins two Public nodes, or it is a lineage edge whose provenance is `lineage` and whose one end is a `source`, `table` or `release` node. | Edge check over the whole graph. |
| DAT-101 | No node or edge refers to a firm, establishment, legal entity, group or person, real or synthetic, a register company included ([decision 0022](decisions/0022-real-register-companies-with-a-synthetic-world.md)): no firm-level edges. | Build fails if any code matches `SYN-` or a registration number of `pub_register_company`, or any node type outside the table above exists. |
| DAT-102 | Every `activity` node has exactly one `classified_as` edge; legacy codes without a reviewed mapping point to `UNMAPPABLE` and stay visible. | Degree check. |
| DAT-103 | Every non-lineage edge has a `source_id` with a licence in `source_registry`. | Join check. |

## 11. Lineage and source registry

| ID | Requirement | Conformance test |
|---|---|---|
| DAT-105 | Every release table has at least one `fact_lineage` row; every `lineage_id` lists each source and each input class that fed the table. That includes the Public calibration inputs of the Simulated tables, the pooled hourly shape of relative busyness and the weather profiles of [decision 0019](decisions/0019-forecasts-estimates-scenarios-and-self-serve-sources.md) items 18 and 23: their file hashes are rows of `source_registry`, and the provenance of the table stays Simulated (DAT-91). | Join `release_manifest` to `fact_lineage`; a Simulated table calibrated to either input whose lineage omits its source fails. |
| DAT-106 | Every source in `source_registry` has publisher, dataset or page title, licence, retrieval date and file SHA-256. A Public source also has its URL, which holds no key or token (rule 14). A Synthetic or Simulated source uses the feed producer as publisher, the contract and feed as title, the repository licence, the build date as retrieval date and the feed file hash (`feed_sha256`, section 3.1); its seed remains provenance in the manifest rather than replacing any Source-chain field. | Not-null check for every source-chain field; Public URL check, where a URL that holds a key or token fails; Synthetic and Simulated feed-hash-to-registry check. |
| DAT-107 | The input class of a `fact_lineage` row follows the source kind: `public_dataset`, `public_document` and `reviewed_config` give `public`; `synthetic_feed` gives `synthetic`; `simulation_output` gives `simulated`. | Mapping check. |

A point-read fact of decision 0218 item 11 resolves the same chain: its `lineage_ref` names the health or rail table, the binding adds MTH-127 and its version beside the verified transform, and the contributing row's source id and retrieval date must match the mounted registry and the chain's sources. A substituted source, a neighbour's date or a missing registry row refuses the chain.

A fact of the part `here` of decision 0238 resolves the chain of its own table, as a layer's. Its chain also carries `method_key` from that record's closed list. The code names of the transform stay in the lineage.

### Reviewed classification crosswalk (S2-T47)

[Decision 0070](decisions/0070-the-decision-pack-of-the-value-studies.md) item B3
adds a classification association, separate from the graph and the worker maps
of DAT-03 and DAT-31. The files beside the activity spine are
`custodian/publicdata/review/product_activity_occupation.v1.json`, its
`.schema.json` and its `.binding.json`. The schema major is the literal
`product_activity_occupation.v1`; `mapping_revision` identifies the reviewed
configuration separately from endpoint versions. The committed initial file
admits nothing. Fixtures establish no real mapping approval.

`custodian/src/eii_custodian/publicdata/review/classification.py` supplies
`parse_crosswalk` and `load_crosswalk`. The caller supplies an explicit context:
`mode`, `snapshots`, `endpoint_meanings`, and `tariff_families`. An upstream
custodian reader must verify this context against its selected receipts, the
reviewed activity spine and the complete source-grain tariff inventory before
admission. This validator does not fetch, select or read a cache. A matching
binding is not proof that caller-supplied context came from a verified receipt.
Each snapshot has `registry_key`, `snapshot_sha256`, `publisher`, `title`,
`licence`, `retrieved_on` (calendar date) and a public, uncredentialed `url`.
Production metadata matches the existing source registry; this task adds no
row. Each endpoint meaning has the exact endpoint and `meaning_sha256`; a
changed meaning requires renewed review.

Every endpoint has exactly `system`, `version`, `level`, `code`:

| System | Level and code | Version |
|---|---|---|
| `customs_tariff` | `tariff12`, canonical dotted twelve-digit line of `cus_imp_2025`; or `tariff8`, canonical dotted eight-digit line of `cus_imp_2019` | Registry key, colon, selected snapshot SHA-256; no HS revision is asserted |
| `manufacturing_industry` | `industry`; the complete `mfg_industry/<slug>` registry key | That key, colon, selected snapshot SHA-256 |
| `isic_class` | `class`; four-digit class admitted through the reviewed spine | `licence_codes_2025_05`, reusing the spine version |
| `occupation_group` | `major_group`; DAT-127 codes `0` to `9` only | `occupation_group.v1` |

The source `mfg_industry/main-manufacturing-products` is titled
"Manufacturing industries and main manufacturing products" in the registry.
An industry name never creates an ISIC class or an industry-to-ISIC bridge.
`unmapped` and `other` are never occupation targets. Invented test dictionaries
use `SYN-TARIFF-` plus canonical dotted groups, `SYN-ISIC-` plus an invented
class, and `mfg_industry/syn-` slugs; both file and context must declare
`invented_fixture` and the reader must explicitly allow that mode. Such a file
cannot be admitted in production. No bare eight- or eleven-digit code is
written or accepted.

The review's `evidence` entries have exactly `evidence_id`, `registry_key`,
`snapshot_sha256`, `locator`, and resolve to a complete context snapshot.
`groups` have `link_kind` (`product_to_activity` or `activity_to_occupation`),
`source`, `status`, `reason`, `reviewed_by_role`, `reviewed_on`, `links`.
Directions are tariff to industry/class and industry/class to occupation;
hops compose only on an identical middle endpoint, including version and
level. The closed statuses are `mapped`, `unmapped`, `ambiguous`, `unreviewed`.
Reasons are `reviewer_approved`, `reviewer_rejected_no_target`,
`reviewer_undecided`, `multi_link_no_published_weight`,
`awaiting_human_review`, and the resolver's `outside_review_scope` for an
endpoint absent from the file. Absence is never a reviewed rejection.

Each link has `link_id`, `target`, `basis_kind`, `basis_ref`, `source_refs`,
`rationale`, `configuration_sha256`, `reviewed_by_role`, `reviewed_on`,
`weight`. All links and every mapped, unmapped or ambiguous group require a
reviewer role key and ISO calendar date. The lead-designated human reviewer
checks direction, meaning, versions and basis. Models cannot sign. An empty
rejected group is `unmapped` / `reviewer_rejected_no_target`; an empty undecided
group is `ambiguous` / `reviewer_undecided`. An unsigned pending group has no
links, blank review fields and `unreviewed` / `awaiting_human_review`. Status
and reason are recomputed; inconsistent claims fail. Unknown properties,
duplicate JSON properties, duplicate decisions, link IDs, targets, meanings
or evidence identities, incomplete chains and unsupported versions fail.

Basis uses the graph vocabulary `official` or `editorial_reviewed`, without
adding a graph type. Editorial basis requires a rationale and configuration
hash and forbids a weight. Production in this version admits editorial links
or explicit gaps only: a further classification/correspondence source needs
its own decision. Official basis and published weights are exercised only on
invented fixtures. A published weight retains exact decimal text, `scope`,
`denominator` and `evidence_ref`, which must be the link's basis evidence.
A single link is mapped; multiple links are mapped only when all carry
published weights with one evidence reference, scope and denominator. All-null
multiple links remain `ambiguous` / `multi_link_no_published_weight`; mixed
null and non-null weights fail. No equal split, normalisation, multiplied
two-hop weight or worker-derived split is made.

The binding has exactly `schema_version`
(`product_activity_occupation.binding.v1`), `review_sha256`, `schema_sha256`,
`context_sha256`. The first two digests cover exact review and schema bytes;
the context digest covers UTF-8 JSON with sorted keys, separators comma/colon
and preserved array order. Missing or stale bindings refuse even a signed
gap. A change to the review, schema, source chain, endpoint meaning/version or
complete child inventory requires a newly reviewed binding.

`core/src/eii_core/classification.py` is the pure typed consumer contract:
immutable `Crosswalk`, `GroupDecision`, `Link`, `Evidence`, `Snapshot`,
`TariffFamily`, `OccupationResolution` and `C13Selection` shapes. Its resolver
returns both links and their original weights side by side, admitted paths and
distinct occupation codes; there is no numeric input or allocation output.
The worst participating hop determines composed status, in order
`unreviewed`, `unmapped`, `ambiguous`, `mapped`. A missing branch cannot be
discarded to promote another; only a fully mapped result exposes paths or
occupation associations. For an eight-digit parent, both consumers derive
the first hop from every bound child and require mapped children with one
identical single target. A direct parent decision never substitutes. The
derived first-hop summary retains the children's original links; its blank
sign-off fields are not a new review approval. A non-mapped child supplies
the worst status and reason; only mapped children with differing targets
produce `ambiguous` / `bound_children_not_unanimous`.
These associations establish no worker attribute,
qualification, staffing demand, readiness or person-level join, and accept
no protected statistic. `core/tests/test_calculation_purity.py` applies its
unchanged import/call policy and isolated runtime guard to this module in
addition to the calculation directory. Focused tests are
`custodian/tests/test_classification_review.py` and
`custodian/tests/test_classification_resolver.py` (the core resolver over the
reader's parsed crosswalk; it imports the custodian reader, so it runs on the
custodian side), with invented dictionaries in
`custodian/tests/fixtures/classification.py`.

`C13Selection` is a typed input shape, not a calculation adapter. It has source,
status, reason, the `mapped`/`not_mapped` bucket, nullable industry, original
decisions, nullable bound family, method version, mapping revision and review
and context digests.
The closed `Reason` type contains the six group/resolver reasons listed above;
the additional `SelectionReason` values are `all_bound_children_agree`,
`bound_children_not_unanimous`, `missing_bound_tariff_family`, and
`no_single_manufacturing_industry`. Group decisions (including a derived
first-hop summary), occupation resolutions and C13 selections use this closed
union. A missing family is `unreviewed` / `missing_bound_tariff_family`.
C13 refuses every weighted link, including a single published partial weight,
as `ambiguous` / `no_single_manufacturing_industry`; it has no allocation rule.
A tariff family carries its explicit eight-digit parent,
every twelve-digit child in the selected `cus_imp_2025` snapshot and that
snapshot's identity. The caller's verified inventory, never a guessed prefix,
establishes family membership. Missing, repeated or incompatible children
refuse or remain outside mapped C13 selection. C13's conservative roll-up and
single gap bucket are specified in document 07 C13. C5's input/supplier baskets,
other cards' existing mappings and DAT-03/DAT-31 worker maps are unchanged.
Release carriage is S7-T11's: this task adds no release table, manifest artefact
or `source_registry` row and grants no product import of custodian code.
S7-T11 must bind the verified reviewed configuration and source chains under
DAT-105 to DAT-107 before a product reader consumes them.

### PUB-67 supporting provenance

The selected-cache series build retains its ordinary licence `source_chain`,
`release_tables` and `field_mapping`. PUB-67 additionally requires the closed
`supporting_provenance` object below, validated before writing its regression
and again at stage admission. It also accompanies the active-licence internal
and eligible display table. A missing, mistyped, unknown or incomplete field
refuses admission; portal validation is unchanged (DAT-105, DAT-106).

- `schema`: literal `pub67-support.v1`; `classifier_version`: literal
  `activity_spine.v1`, the reused structural bucket method.
- `classification`: a `SupportSource` for the exactly selected `cls_isic4` CSV.
- `frame`: `output` literal `frame_s2_t02/municipalities.json`, its `sha256`,
  `method` literal `frame.v1`, `upstream` (ordered `SupportSource` objects for
  `bnd_hdx` and `bnd_zone_2020`) and `review_sha256` (exactly
  `municipality_names.csv`, a SHA-256).
- Each `SupportSource` has exactly nonempty string fields `key`, `source_id`,
  `dataset` (the registry/receipt title), `publisher`, `licence_id`,
  `licence_basis`, `retrieved_utc` (valid UTC timestamp in
  `YYYY-MM-DDTHH:MM:SSZ` form), `sha256` and `fetch_url`. Hashes are lowercase
  hexadecimal SHA-256. Keys and source IDs match the named supporting input.

The frame output binds its municipality rows to the two upstream receipts with
`upstream_sha256`, an object keyed by those registry keys. These hashes must
match the same build's explicit PASS selections. Body hashes and receipt
identities are checked through the same helper as primary series sources.
Supporting selections are separate from the exact primary-series selection map.
A supporting input alone never triggers PUB-67. The classification has no
portal slug or release table; neither is invented. Review-file hashes identify
reviewed configuration, not another public publisher. This is build evidence,
not an application schema or new public table. The lead's independent provenance
review and live run remain required under OI-301.

## 12. The application schema (PostgreSQL only, schema `app`)

This is the one canonical DDL for the application schema. The forward-only migrations under
`infra/postgres/` must implement it verbatim in substance; [08_BACKEND.md](08_BACKEND.md) and all
other documents refer here rather than restating columns or policies. The fixed read-function names
are an ASSUMPTION: the master design pins their behaviour but not their names.
[Decision 0016](decisions/0016-version-1-covers-the-whole-initiative.md) adds what the journeys
need: each playbook serves one journey, keyed `d1` to `d7`, or one case only; a brief can belong to
one of the four cases, keyed `c1` to `c4`; and the closed tool and playbook lists, which grow with
the journeys, live in two reference tables (DAT-148). No `app` table holds a drawn shape, an area
record or a case sample file (DAT-149). [08_BACKEND.md](08_BACKEND.md) lists the endpoints that
call these functions. [Decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 15
narrows the schema to the two company seats: the `oversight` seat, the `ministry` organisation kind,
the oversight read functions and the demand function leave version 1. The ledger stays only as the
internal question log that the assistant's memo, replay and evaluation need, with no screen, and it
starts empty (item 12, DAT-114).

The application generates every application identifier as UUID version 7. The DDL deliberately has
no identifier defaults, so disconnected SQLite replay retains the identifiers assigned by the
application. `payload_bytes` holds the exact UTF-8 payload of a call that passed the egress scan;
`payload_json` is only an optional parsed projection of it. A call that the egress scan blocks keeps
none of its proposed payload: `payload_bytes` and `payload_json` are null, `fact_ids_sent` is empty,
and `payload_sha256`, the hash of the proposed payload, is all that identifies it (DAT-156). There
are no hash-chain fields: replay safety comes from stable UUIDv7 primary keys and idempotent inserts.

```sql
CREATE SCHEMA app;

CREATE TABLE app.organisation (
  organisation_id uuid PRIMARY KEY,
  display_name text NOT NULL,
  kind text NOT NULL CHECK (kind = 'company'),  -- decision 0023 item 15: companies only
  is_fictional boolean NOT NULL CHECK (is_fictional),
  created_at timestamptz NOT NULL
);

CREATE TABLE app.seat (
  seat_key text PRIMARY KEY CHECK (seat_key IN ('company_a', 'company_b')),  -- decision 0023 item 15
  organisation_id uuid NOT NULL REFERENCES app.organisation(organisation_id),
  role text NOT NULL CHECK (role = 'company'),
  label_en text NOT NULL,
  label_ar text NOT NULL,
  UNIQUE (seat_key, organisation_id)
);

-- Closed lists (DAT-148): the migration that creates these two tables inserts exactly the tool
-- and playbook registries of 08_BACKEND.md; a registry change is a new migration.
CREATE TABLE app.tool_key (
  tool text PRIMARY KEY CHECK (tool ~ '^[a-z][a-z0-9_]*$')
);

CREATE TABLE app.playbook_key (
  playbook text PRIMARY KEY CHECK (playbook ~ '^[a-z][a-z0-9_]*$'),
  journey text CHECK (journey IS NULL OR journey IN
    ('d1', 'd2', 'd3', 'd4', 'd5', 'd6', 'd7'))
);

CREATE TABLE app.brief (
  brief_id uuid PRIMARY KEY,
  answer_id uuid NOT NULL,
  organisation_id uuid NOT NULL,
  seat_key text NOT NULL,
  release_id text NOT NULL CHECK (release_id ~ '^[0-9a-f]{64}$'),
  language text NOT NULL CHECK (language IN ('en', 'ar')),
  playbook text NOT NULL REFERENCES app.playbook_key(playbook),
  case_key text CHECK (case_key IS NULL OR case_key IN ('c1', 'c2', 'c3', 'c4')),
  question_text text NOT NULL,
  brief_json jsonb NOT NULL CHECK (jsonb_typeof(brief_json) = 'object'),
  catalogue_version text NOT NULL,
  memo_key text NOT NULL,
  created_at timestamptz NOT NULL,
  FOREIGN KEY (seat_key, organisation_id)
    REFERENCES app.seat(seat_key, organisation_id)
);

CREATE TABLE app.ledger_entry (
  entry_id uuid PRIMARY KEY,
  occurred_at timestamptz NOT NULL,
  seat_key text NOT NULL,
  organisation_id uuid NOT NULL,
  brief_id uuid REFERENCES app.brief(brief_id),
  answer_id uuid,
  kind text NOT NULL CHECK (kind IN
    ('ask', 'tool_call', 'brief_saved', 'brief_not_visible', 'store_switch')),
  playbook text REFERENCES app.playbook_key(playbook),
  tool text REFERENCES app.tool_key(tool),
  arguments jsonb NOT NULL,
  question_text text,
  area_cell bigint,
  activity_key text,
  release_id text NOT NULL CHECK (release_id ~ '^[0-9a-f]{64}$'),
  engine text NOT NULL CHECK (engine IN ('postgres', 'embedded')),
  status text,
  fact_ids jsonb NOT NULL,
  writer text CHECK (writer IS NULL OR writer IN ('model', 'template', 'replay')),
  injection_flag boolean NOT NULL,
  origin text NOT NULL CHECK (origin = 'live'),  -- decision 0023 item 12: no seeded rows; the ledger starts empty
  FOREIGN KEY (seat_key, organisation_id)
    REFERENCES app.seat(seat_key, organisation_id)
);

CREATE TABLE app.egress_record (
  egress_id uuid PRIMARY KEY,
  ledger_entry_id uuid NOT NULL REFERENCES app.ledger_entry(entry_id),
  answer_id uuid NOT NULL,
  request_ordinal integer NOT NULL CHECK (request_ordinal >= 1),
  seat_key text NOT NULL,
  organisation_id uuid NOT NULL,
  route text NOT NULL CHECK (route IN ('router', 'writer', 'repair', 'prewarm')),
  occurred_at timestamptz NOT NULL,
  sent_at timestamptz,
  model text NOT NULL,
  release_id text NOT NULL CHECK (release_id ~ '^[0-9a-f]{64}$'),
  prompt_version text NOT NULL,
  payload_sha256 text NOT NULL CHECK (payload_sha256 ~ '^[0-9a-f]{64}$'),
  payload_bytes bytea,
  payload_json jsonb,
  fact_ids_sent jsonb NOT NULL,
  usage jsonb,
  stop_reason text,
  scan_result text NOT NULL CHECK (scan_result IN ('passed', 'blocked')),
  cost_estimate_usd numeric(18,8),
  UNIQUE (answer_id, request_ordinal),
  FOREIGN KEY (seat_key, organisation_id)
    REFERENCES app.seat(seat_key, organisation_id),
  -- DAT-156: a call blocked by the egress scan keeps only the hash of its proposed payload.
  CHECK ((scan_result = 'blocked') = (payload_bytes IS NULL)),
  CHECK (scan_result = 'passed'
         OR (payload_json IS NULL AND fact_ids_sent = '[]'::jsonb AND sent_at IS NULL
             AND usage IS NULL AND stop_reason IS NULL AND cost_estimate_usd IS NULL))
);

ALTER TABLE app.organisation ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.organisation FORCE ROW LEVEL SECURITY;
ALTER TABLE app.seat ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.seat FORCE ROW LEVEL SECURITY;
ALTER TABLE app.brief ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.brief FORCE ROW LEVEL SECURITY;
ALTER TABLE app.ledger_entry ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.ledger_entry FORCE ROW LEVEL SECURITY;
ALTER TABLE app.egress_record ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.egress_record FORCE ROW LEVEL SECURITY;
ALTER TABLE app.tool_key ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.tool_key FORCE ROW LEVEL SECURITY;
ALTER TABLE app.playbook_key ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.playbook_key FORCE ROW LEVEL SECURITY;

CREATE POLICY owner_all ON app.organisation FOR ALL TO eii_owner
  USING (true) WITH CHECK (true);
CREATE POLICY owner_all ON app.seat FOR ALL TO eii_owner
  USING (true) WITH CHECK (true);
CREATE POLICY owner_all ON app.brief FOR ALL TO eii_owner
  USING (true) WITH CHECK (true);
CREATE POLICY owner_all ON app.ledger_entry FOR ALL TO eii_owner
  USING (true) WITH CHECK (true);
CREATE POLICY owner_all ON app.egress_record FOR ALL TO eii_owner
  USING (true) WITH CHECK (true);
CREATE POLICY owner_all ON app.tool_key FOR ALL TO eii_owner
  USING (true) WITH CHECK (true);
CREATE POLICY owner_all ON app.playbook_key FOR ALL TO eii_owner
  USING (true) WITH CHECK (true);

CREATE POLICY seat_self ON app.seat FOR ALL TO eii_app
  USING (seat_key = current_setting('eii.seat', true)
         AND organisation_id = NULLIF(current_setting('eii.organisation', true), '')::uuid)
  WITH CHECK (seat_key = current_setting('eii.seat', true)
              AND organisation_id = NULLIF(current_setting('eii.organisation', true), '')::uuid);
CREATE POLICY org_self ON app.organisation FOR ALL TO eii_app
  USING (organisation_id = NULLIF(current_setting('eii.organisation', true), '')::uuid)
  WITH CHECK (organisation_id = NULLIF(current_setting('eii.organisation', true), '')::uuid);
CREATE POLICY brief_company ON app.brief FOR ALL TO eii_app
  USING (seat_key = current_setting('eii.seat', true)
         AND current_setting('eii.seat', true) IN ('company_a', 'company_b')
         AND organisation_id = NULLIF(current_setting('eii.organisation', true), '')::uuid)
  WITH CHECK (seat_key = current_setting('eii.seat', true)
              AND current_setting('eii.seat', true) IN ('company_a', 'company_b')
              AND organisation_id = NULLIF(current_setting('eii.organisation', true), '')::uuid);
CREATE POLICY ledger_own ON app.ledger_entry FOR ALL TO eii_app
  USING (seat_key = current_setting('eii.seat', true)
         AND organisation_id = NULLIF(current_setting('eii.organisation', true), '')::uuid)
  WITH CHECK (seat_key = current_setting('eii.seat', true)
              AND organisation_id = NULLIF(current_setting('eii.organisation', true), '')::uuid);
CREATE POLICY egress_own ON app.egress_record FOR ALL TO eii_app
  USING (seat_key = current_setting('eii.seat', true)
         AND organisation_id = NULLIF(current_setting('eii.organisation', true), '')::uuid)
  WITH CHECK (seat_key = current_setting('eii.seat', true)
              AND organisation_id = NULLIF(current_setting('eii.organisation', true), '')::uuid);

CREATE FUNCTION app.read_seat_context()
RETURNS TABLE (seat_key text, organisation_id uuid, role text,
               label_en text, label_ar text, organisation_label text,
               is_fictional boolean)
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = ''
SET row_security = on
AS $$
  SELECT s.seat_key, s.organisation_id, s.role, s.label_en, s.label_ar,
         o.display_name, o.is_fictional
  FROM app.seat AS s
  JOIN app.organisation AS o USING (organisation_id)
  WHERE s.seat_key = current_setting('eii.seat', true);
$$;

CREATE FUNCTION app.read_company_briefs(p_brief_id uuid DEFAULT NULL)
RETURNS TABLE (brief_id uuid, answer_id uuid, organisation_id uuid, seat_key text,
               release_id text, language text, playbook text, journey text,
               case_key text, question_text text, brief_json jsonb,
               catalogue_version text, memo_key text, created_at timestamptz)
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = ''
SET row_security = on
AS $$
  SELECT b.brief_id, b.answer_id, b.organisation_id, b.seat_key, b.release_id,
         b.language, b.playbook, p.journey, b.case_key, b.question_text,
         b.brief_json, b.catalogue_version, b.memo_key, b.created_at
  FROM app.brief AS b
  JOIN app.playbook_key AS p ON p.playbook = b.playbook
  JOIN app.seat AS s
    ON s.seat_key = b.seat_key AND s.organisation_id = b.organisation_id
   AND s.role = 'company'
  WHERE s.seat_key = current_setting('eii.seat', true)
    AND (p_brief_id IS NULL OR b.brief_id = p_brief_id);
$$;

CREATE FUNCTION app.read_company_ledger()
RETURNS TABLE (entry_id uuid, occurred_at timestamptz, seat_key text,
               organisation_id uuid, brief_id uuid, answer_id uuid, kind text,
               playbook text, tool text, arguments jsonb, question_text text,
               area_cell bigint, activity_key text, release_id text, engine text,
               status text, fact_ids jsonb, writer text, injection_flag boolean,
               origin text)
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = ''
SET row_security = on
AS $$
  SELECT l.entry_id, l.occurred_at, l.seat_key, l.organisation_id, l.brief_id,
         l.answer_id, l.kind, l.playbook, l.tool, l.arguments, l.question_text,
         l.area_cell, l.activity_key, l.release_id, l.engine, l.status,
         l.fact_ids, l.writer, l.injection_flag, l.origin
  FROM app.ledger_entry AS l
  JOIN app.seat AS s
    ON s.seat_key = l.seat_key AND s.organisation_id = l.organisation_id
   AND s.role = 'company'
  WHERE s.seat_key = current_setting('eii.seat', true);
$$;

CREATE FUNCTION app.read_company_egress()
RETURNS TABLE (egress_id uuid, ledger_entry_id uuid, answer_id uuid,
               request_ordinal integer, seat_key text, organisation_id uuid,
               route text, occurred_at timestamptz, sent_at timestamptz,
               model text, release_id text, prompt_version text,
               payload_sha256 text, payload_bytes bytea, payload_json jsonb,
               fact_ids_sent jsonb, usage jsonb, stop_reason text,
               scan_result text, cost_estimate_usd numeric)
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = ''
SET row_security = on
AS $$
  SELECT e.egress_id, e.ledger_entry_id, e.answer_id, e.request_ordinal,
         e.seat_key, e.organisation_id, e.route, e.occurred_at, e.sent_at,
         e.model, e.release_id, e.prompt_version, e.payload_sha256,
         e.payload_bytes, e.payload_json, e.fact_ids_sent, e.usage,
         e.stop_reason, e.scan_result, e.cost_estimate_usd
  FROM app.egress_record AS e
  JOIN app.seat AS s
    ON s.seat_key = e.seat_key AND s.organisation_id = e.organisation_id
   AND s.role = 'company'
  WHERE s.seat_key = current_setting('eii.seat', true);
$$;

-- Decision 0023 item 15: no oversight read function, return type or demand function exists.

REVOKE ALL ON SCHEMA app FROM PUBLIC;
GRANT USAGE ON SCHEMA app TO eii_app;
REVOKE ALL ON ALL TABLES IN SCHEMA app FROM eii_app;
GRANT INSERT ON app.brief, app.ledger_entry, app.egress_record TO eii_app;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA app FROM PUBLIC;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA app TO eii_app;
```

The application role therefore has no `SELECT` privilege on any base table of `app`. It reads only
through these fixed functions, which return the company types and rows of the calling company seat
only. Every function runs as `eii_owner`, sets an empty `search_path`, enables row security and
checks the transaction-local seat explicitly. No function reads another organisation's rows or
groups rows across organisations: the oversight functions, their return types and the demand
function left with the oversight seat
([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 15).

| ID | Requirement | Conformance test |
|---|---|---|
| DAT-110 | Tables and fixed read functions are owned by `eii_owner`, a role the application does not use. Every `app` table has row-level security enabled and forced. `eii_app` has no `SELECT` on an `app` base table and reads only through the canonical functions with locked empty `search_path` and explicit seat checks. | Catalogue and privilege queries prove ownership, `relforcerowsecurity`, no base-table `SELECT` and function settings; direct base reads fail. |
| DAT-111 | After one-time picker selection, the API verifies the signed `eii_seat` session cookie and calls `read_seat_context` to derive the organisation. It sets `eii.seat` and `eii.organisation` only as transaction-local settings from that result, never from an address or request field. Policies compare those settings directly with `seat_key` and `organisation_id`, without a base-table subquery. All application ids are UUID version 7 generated by the application. A request without a valid seat sees no rows. | Cookie-to-setting and pool-reuse tests; queries with missing or empty settings return no rows; cross-organisation settings fail; identifier fixtures prove UUID version 7 and replay-stable ids. |
| DAT-112 | A company seat reads and writes only rows of its own organisation through the company return types and insert policies. Company B cannot read Company A's brief. | Database-level tests as Company B, an unset seat and an empty seat return no Company A brief; cross-seat inserts fail; a seat key other than `company_a` and `company_b`, a planted `oversight` seat among them, is refused by the check of `app.seat` ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 15). |
| DAT-113 | `ledger_entry` and `egress_record` are append-only: no role used by the application has UPDATE or DELETE. Stable UUIDv7 primary keys and `ON CONFLICT DO NOTHING` make local replay idempotent; no hash chain is defined. | Privilege check; replay, repeated replay and interruption-after-commit fixtures produce no duplicates or loss. |
| DAT-114 | Changed by [decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) items 12 and 15. Version 1 has no oversight seat, no `ministry` organisation and no oversight read function, return type or demand function; no function reads ledger, egress or brief rows across organisations. The ledger (`ledger_entry`) is the internal question log that the assistant's memo, replay and evaluation need: no screen or route shows its rows. It starts empty and holds only the rows that live use writes, each with `origin` `live`; no seeded row is generated, loaded or labelled. A company seat reads only its own rows, through the company read functions (DAT-112). | Catalogue check: no function, seat key, role or organisation kind named `oversight` or `ministry`, and no function that groups rows across organisations, exists; a fresh install holds no ledger row; an insert with an `origin` other than `live`, a planted `oversight` seat and a planted `ministry` organisation are each refused by the checks of the DDL; a planted screen or route that shows ledger rows fails ([12_TESTING_AND_QUALITY.md](12_TESTING_AND_QUALITY.md)); direct base reads fail. |
| DAT-115 | The application role has `SELECT` only on the configured `r_<first 16 hexadecimal characters of release_id>` release schema, not on application base tables; a release write attempt fails. | Privilege and write-refusal tests. |
| DAT-148 | `app.tool_key` holds exactly the closed tool registry of [08_BACKEND.md](08_BACKEND.md) and `app.playbook_key` exactly the closed playbook registry of [09_AI_ASSISTANT.md](09_AI_ASSISTANT.md), each playbook with the one journey, `d1` to `d7`, that it serves, or a null journey for a playbook that serves a case only ([decision 0016](decisions/0016-version-1-covers-the-whole-initiative.md) item 16). The forward-only migration that creates them inserts their rows; a registry change is a new migration (DAT-125). `eii_app` has no privilege on either table; the foreign keys of `brief` and `ledger_entry` enforce both closed lists. | A migration test compares both tables with the registries; an insert naming an unknown tool or playbook fails; a registry entry missing from a table fails; a direct read as `eii_app` fails. |
| DAT-149 | No `app` table holds a drawn shape, an area record (section 9.2) or a case sample file (section 12.2); an area from the provider adapter and its `provider_note` are held as a drawn shape and its record are (DAT-163). The serving process keeps a drawn shape and a sample file only in the session store of the session and seat that drew the shape or loaded the file by its closed key (DAT-150, [08_BACKEND.md](08_BACKEND.md) BE-109). A ledger row about an area carries the record's `anchor_cell` as `area_cell` and the `shape_id` or `area_id` in its arguments, never a coordinate of the shape. | Catalogue check: no `app` column holds a geometry, a GeoJSON shape or sample-file rows; a ledger fixture with shape coordinates in `arguments` fails; `area_cell` equals the record's `anchor_cell`. |
| DAT-156 | An `egress_record` row keeps an outbound payload only when the egress scan passed it ([09_AI_ASSISTANT.md](09_AI_ASSISTANT.md) AI-77, AI-82). A call that the scan blocks has `scan_result` `blocked`, `payload_sha256` equal to the SHA-256 of the proposed payload's UTF-8 bytes, null `payload_bytes`, `payload_json`, `sent_at`, `usage`, `stop_reason` and `cost_estimate_usd`, and an empty `fact_ids_sent`, so nothing that the scan found, such as a register company's registration number or another field of a register row ([decision 0022](decisions/0022-real-register-companies-with-a-synthetic-world.md) item 8), a canary marker or a secret-shaped token, is stored ([02_ARCHITECTURE.md](02_ARCHITECTURE.md) ARC-73). A call that passed the scan has `scan_result` `passed` and its exact bytes in `payload_bytes`. The two table checks of the DDL enforce both cases, and the local SQLite ledger applies the same rule to the same columns ([08_BACKEND.md](08_BACKEND.md) BE-77, BE-80). | A blocked fixture whose proposed payload holds a planted row of the invented stand-in register (its registration number and name) writes one row with `scan_result` `blocked`, the proposed payload's hash, the nulls above and an empty `fact_ids_sent`; a scan of every column of that row, in PostgreSQL and in the local ledger, finds neither the number nor the name. Inserting a blocked row with a non-null `payload_bytes`, `payload_json`, `sent_at`, `usage`, `stop_reason` or cost, or with a non-empty `fact_ids_sent`, a passed row with a null `payload_bytes`, or a `scan_result` other than `passed` or `blocked` fails in both ledgers. |

### 12.1 Offline typed-decision records (not an application table)

Version 1 has no `app.decision_record` table. Each offline gateway call writes one JSON record under
`evals/typed_decisions/runs/` with this closed field set. `option_order` records both fixed,
hash-derived orders for a `choice`; `human_disposition` is null until a person dispositions the row.
Records are build and evaluation evidence only and are never read by serving code.

| Field | Content |
|---|---|
| `decision_class` | `spine_match`, `router_miss_finder`, `brief_second_reader`, `question_route` or `string_parity`; never `conversation_plan`, which the gateway refuses for every provider ([decision 0280](decisions/0280-a-model-leads-invented-conversations-offline-only.md)) |
| `kind` | `yes_no`, `choice` or `ordinal` |
| `provider_configured`, `provider_used`, `reported_model_id` | configured route, actual provider and self-reported model identifier |
| `rubric_id`, `rubric_sha256` | rubric identity and hash |
| `input_class`, `input_sha256`, `language` | `public`, `synthetic`, `project_text` or `team_question` only; canonical input hash and language |
| `route`, `option_order` | offline route and the option order or orders used |
| `returned_label`, `returned_scores`, `top_score` | provider result exactly as returned and its ranking signal |
| `threshold_in_force`, `threshold_outcome` | threshold configuration and `DECIDED`, `BELOW_THRESHOLD`, `UNAVAILABLE`, `DISABLED`, `ERROR` or `BLOCKED_BY_DATA_POLICY` |
| `memo_key` | hash of decision class, rubric hash, normalised inputs, model id and adapter version |
| `latency_ms`, `fallback_applied`, `permitted_effect` | measured call duration, fallback and the only permitted downstream effect |
| `recorded_at` | UTC timestamp |
| `human_disposition` | later human disposition, or null |

| ID | Requirement | Conformance test |
|---|---|---|
| DAT-126 | Offline decision records use the closed schema above and live only under `evals/typed_decisions/runs/`. The separate `gateway/` package is imported only by `evals/` and `scripts/` tooling. No `app.decision_record` or other run-time decision table exists in version 1. | Schema and import-boundary tests; a serving-code read or an application-table fixture named `decision_record` fails. |

### 12.2 Case sample files (not an application table)

Cases C3 and C4 each load a synthetic file that stands for the company's own records
([decision 0016](decisions/0016-version-1-covers-the-whole-initiative.md) item 4). Version 1 has no
application table for them.

| File | Fields |
|---|---|
| `delivery_records.v1` (case C3, a distributor's deliveries; one row per delivery) | `delivery_date` date (inside the reference period); `hour` int (the dispatch hour, 0 to 23); `depot` string (a fictional depot label that passes the name test of [05_SYNTHETIC_WORLD_AND_SIMULATION.md](05_SYNTHETIC_WORLD_AND_SIMULATION.md) SYN-20); `depot_cell` cell; `customer_cell` cell; `customer_activity` string (an ISIC class of the activity spine); `units` int |
| `branch_sales.v1` (case C4, a retail chain's branch sales; one row per branch, month, day type and opening hour) | `branch` string (a fictional branch label that passes the name test of SYN-20); `branch_cell` cell; `month` month; `day_type` (`weekday`, `friday`, `saturday`); `hour` int (an opening hour, 0 to 23); `sales_qar` decimal(14,2), QAR (net sales in that hour, summed over the days of that type in the month); `tickets` int |

| ID | Requirement | Conformance test |
|---|---|---|
| DAT-150 | A case sample file is a committed fixture marked Synthetic, made by a seeded generator from the frame and Public tables only, never from the vault or a protected table. The product loads a sample file only for cases `c3` and `c4`, only by a closed key that names one of that case's committed files, and only when the committed file's SHA-256 equals its committed value; no file is ever received from the browser, which has no file input, drop path or hashing of its own ([10_FRONTEND.md](10_FRONTEND.md) FE-120). It is held only in the session and seat that loaded it (DAT-149). Neither its records nor any fact computed from it is written to the release, a store, an `app` table, a log, the memo or an egress record, or sent to the model; the ledger records only the call, the case key and the status, and a brief that uses such facts is not saved ([08_BACKEND.md](08_BACKEND.md) BE-118). A fact computed from it carries `user_input` and `synthetic`, `evidence_status` `inferred` and the caveats `your_inputs` and `sample_file`; its lineage names the method and the committed file's `source_registry` row (kind `synthetic_feed`, the file's SHA-256); it fills only `area` slots (DAT-145). | After a session, no table row, log line, memo or egress record holds a record of the file or a fact from it; a second seat reads no fact from the first seat's file; a request that carries a file, a path, a URL or an unknown key is refused with nothing kept, and a committed file whose bytes no longer match its committed SHA-256 is not loaded; saving a brief that uses such a fact fails; lineage resolves to the file's hash; a sample-file fact in a `scenario` or `place_public` slot fails. |

## 13. Versioning and compatibility

The amendments of decisions 0016, 0017 and 0019 are made before any contract file exists under
`contracts/`. They keep the `.v1` contract names and `release.v1`; DAT-120 to DAT-123 apply from
the first committed contract: contract by contract, from the merge of its own file into main
([decision 0220](decisions/0220-the-origin-marker-in-the-first-version-of-each-contract.md)
item 5).

| ID | Requirement | Conformance test |
|---|---|---|
| DAT-120 | Contract names carry the major version (`wages.v1`). A revision number within a major version may only add a nullable field or a new table that no existing consumer reads. | Schema diff tool classifies each change; CI fails on an unclassified change. |
| DAT-121 | Any removed, renamed or retyped field, tightened nullability, new value in a closed list, changed meaning or changed reference-period rule is a new major version (`v2`), with its own conformance suite. | Schema diff fixtures for each case are classified as major. |
| DAT-122 | A change to the wage-band scheme, the crossing classes or the fact schema is a new major version of the release contract (`release.v2`). | Diff check on `contracts/`. |
| DAT-123 | The loader accepts only releases whose `release_contract_version` major equals the one the product was built for. | Fixture with `release.v2` is refused. |
| DAT-124 | A release is immutable. Any change of input, rule, code or seed produces a new `release_id`; briefs and ledger rows keep the `release_id` they used, so old answers stay reproducible. | Rebuild with one changed rule yields a new id; the old directory is untouched. |
| DAT-125 | Application schema changes are forward-only numbered migrations in `infra/` (ASSUMPTION: simplest safe practice). | Migration runner test on an empty database and on one that already holds rows of earlier migrations. |

### Cache-only announced-project evidence (S2-T30)

DAT-120 admits these additive, cache-only records; they are not release tables and have no release-manifest entry. The production investment fetch path passes explicitly selected raw archives to `build_cache_evidence`; the adapter reparses their verified bytes, returns `EvidenceProjection` for S2-T08, and never selects a latest file or mutable pointer. At the project, milestone and receipt-lineage validation boundaries, the selected snapshot is resolved again through `read_snapshot`; parser input and lineage come from that verified body and receipt. Project validation refuses a supplied value of any verified receipt field that differs, and revision retrieval time, checksum and source grouping come from the verified snapshot rather than the caller-held sidecar. `project_key` keeps DAT-142's content-derived meaning. A separate `project_identity` is the source ID plus the published `project_id`; changed content keys can therefore link only while that source-scoped ID is stable. A changed or ambiguous ID, a duplicate snapshot identity, or a name-based substitute refuses the link. Every `ProjectRevision` retains its explicit snapshot identity, content checksum, schema, original retrieval UTC, and source-precision observation, publication and correction assertions. Geography comes from each parser row, with null and `not_stated_by_source` retained separately; snapshot coverage metadata does not replace it. Each assertion is nullable only with an absence reason, and a present date's parsed year, month or day granularity equals its declared precision. A recheck clock or `source_modified` never fills one.

`MilestoneCandidate` remains unvalidated until its archived Public page reparses to the same candidate and source chain, and it has a reviewed direct source-ID/project-ID link or a reviewed crosswalk resolved through its verified archive. The crosswalk receipt filename, body hash, registry key, receipt and body review references, unique exact candidate-to-project mapping and receipt-file presence are checked. The crosswalk's real values stay in the uncommitted public cache. Publisher announcements, syndicated copies, unreviewed or ambiguous links, unsupported completion or investment values, and observed-investment claims derived from announcements are not validated. An unvalidated candidate remains visible as `missing_evidence`. `EvidenceAuditEntry` separately records Public provenance, evidence status, coverage and reason for every revision, absence, candidate and fetch outcome. The standalone audit rereads and parses every selected archive, derives the complete expected revisions, absences and candidates, and refuses omitted or differing records and missing or tampered archive objects. A successful registration then matches source ID, registry key, kind and snapshot identity to that verified archive metadata; another source's archive cannot satisfy it. An empty milestone page is valid when its confirmed parser accepts it; the dashboard parser still refuses an empty project batch. Failed and unattempted inputs never close evidence. Parsed tables, manifests and attempt audits use S2-T27's immutable dated archive.

The standalone audit reports `observed_independent_milestone` only when the retained status is validated and the archived, reparsed candidate itself declares `independent_report`; a supplied validated status on a publisher announcement becomes `missing_evidence`, `unvalidated_milestone` and `milestone_not_independent`. `archive_fetch_attempts` refuses a second attempt for the same source ID and key as `evidence_audit_incomplete` with `duplicate fetch attempt`, before writing an audit, rather than overwriting either outcome. Before `build_project_evidence` compares caller rows with the archived parser output, it takes a plain dictionary copy of each row. After that comparison succeeds, it discards the caller mappings and takes identity, geography and source chain only from the authenticated parser rows. The mutable compatibility audit recomputes the manifest body's SHA-256 against the pointer's `manifest_sha256` before parsing it and refuses a same-name replacement as `hash_mismatch`. Its page list may not be empty: the dashboard parser refuses an empty project batch and the agency source requires every confirmed page family; a correctly hashed empty manifest therefore fails as `missing_artifact` with `pages` and `empty`. This does not change the valid empty milestone page above.

Planted overwrite, missing lineage, coordinated sidecar-and-row or sidecar-and-candidate substitution, receipt or body tamper with unchanged body bytes, non-Public slots, prohibited joins, missing archive objects, unsupported semantic conversions, incomplete audit projections and unsafe report text fail with fixed checks; a missing terms reading is recorded as pending and fails nothing ([decision 0059](decisions/0059-publisher-terms-are-a-record-not-a-gate.md)). `evidence_line` accepts only registry-validated keys and closed diagnostic reasons, never arbitrary record text or prohibited digit runs; its digit-run plants supply the key in the explicit registry-key set so they reach that guard. S2-T08 owns the downstream evidence-bundle assembly; no C28 aggregation or C30 forecast is added here.

## Source substitution and employment gender (decisions 0036 and 0037)

| ID | Requirement | Conformance test |
|---|---|---|
| DAT-170 | The generated employment records carry `gender` in the real-record format, drawn only from the owner’s gender mix by occupation group and activity; without that table the field is null and release coverage says "not drawn". Only document 06 may release gender statistics, under the same cell rules, differencing and attack tests as nationality group. Gender is never displayed for a person, never a joining key, and never copied onto residence or company records; no other sex or gender proxy is added. Public sex splits never supply this draw or join these records; only the existing movement-anchor exception remains. The closed gender values and their mapping must follow the real employment format, not an inferred mapping from movement or Public sex categories. Before export, the release schema in section 7.3 must name each gender dimension and its home family under PRV-136; permission alone does not add an untyped column. | TST-264; S4-T13 and S5-T11 |
| DAT-171 | [decision 0036](decisions/0036-generated-data-stands-for-the-future-real-data.md): each generated source has the real source's fields, volumes and keys and one pipeline, contracts, code and tests. Swap tests on invented real-shaped fixtures cover employment, wages, residence and mobility (presence and origin-destination); register stand-ins remain Public-source tests, not a generated register. Preserve decision 0035 item 3's backend origin marker and prove distinct records with the same shape in the future authorised real-data comparison. | S4-T14 to S4-T17; TST-266 |

Only the world build reads the owner's aggregate calibration tables; no real table, row or value enters a test fixture. Generated-source lineage remains distinct from evidence status.

## Open questions and assumptions

ASSUMPTIONS: (1) identifier bodies need two letters and no digit run over four (section 4);
(2) the published occupation band table is reused for person-month pay, with B01 extended to
"1,000 or less" (DAT-16); (3) residence tables attach a person to the month's highest-paid job
(DAT-04); (4) register scope excludes government and free-zone entities, and includes the
financial centre's public register as a second register under decision 0022 (6.1);
(5) all quality thresholds and the 1% quarantine limit are proposals (DAT-10, DAT-24); (6) eligible
person-month rule and `basic` from the latest record (6.3); (7) OD flows at H3 resolution 7 (6.5);
(8) situation hour windows and the Sunday-to-Thursday week (7.1); (9) monthly rows hold the
primitives of their own month, and a figure over several months is computed from the rows of one
family (7.1); (10) outlet size bands (7.3); (11) the protected window uses the canonical JSON of the period and the four name-ordered
feed manifest hashes fixed in section 8, with no post-linkage projection or second input hash; (12) fixed application read-function names
(section 12); (13) "Not measured" is a coverage key (DAT-95); (14) forward-only application
migrations (DAT-125); (15) comparison-direction wire values are `higher`, `lower` and `equal`
(DAT-134); (16) the attacker-view audit report path is
`artefacts/reports/attacker_view_audit_report.json`; (17) Ramadan is the one day type
`ramadan_day`, and the three event day types are released with `summer = false` only (6.5,
DAT-76); (18) `presence_count` is dense over its allowed key combinations, so that a withheld row
never shows why it was withheld (DAT-138); (19) traffic rows exist only for links of the six road
classes with an assigned volume above zero and carry the summer switch of the flows they are
assigned from (DAT-139); (20) the forms of `link_id` and `project_key` (7.3); the release's own
`SYN-E-` sequence for `firm_key` is withdrawn by decision 0022 with the firm list (DAT-140); (21) the weekly residential
bulletin is released as monthly aggregates with deal counts (`pub_property_resi`); (22)
`pub_visitor_markets` keeps the visitors' nationality and origin-region groups as published,
while decision 0017 names the Qatari and non-Qatari categories for the labour, compensation and
student tables (DAT-141); (23) the case sample files have the fields of
section 12.2 and are made from the frame and Public tables only (DAT-150); (24) the gazetteer kind
`gateway` marks the destinations that journey D7 measures travel times to (7.3); (25) the closed
tool and playbook lists are reference tables in the database, and the journey and case keys are
`d1` to `d7` and `c1` to `c4` (DAT-148); (26) a drawn area is one simple polygon, so that no
request can describe "everything except" an area (DAT-146); (27) withdrawn by decision 0022: the
withheld firm-list row it described is retired with the firm list (DAT-140); (28) withdrawn by
decision 0022: the joined firm-list size bands are retired with the firm list, and a register
company's card shows its employee count (7.3); (29) the build-time access scores of release units (`access_score`) take
the residents present of `presence_count` as their only demand layer, so that no stored score
combines a protected value with a Public figure or puts a Public statistic on a release unit
(DAT-151); (30) the travel-time
matrix holds only the pairs within the largest cut-off of C12 and is an artefact read as a file, so
that neither store carries it (DAT-153); (31) the hotels and restaurants size table enters
`pub_establishment_size` under its own `table_code`, so that C24 reads restaurants from that table
(7.3); (32) a residential median carries one price basis for all its sales (`pub_property_resi`);
(33) the scores of the population-grid layer of C12 are stored at free flow only in the Public
table `access_score_grid`, at the grid's own 100 m cells and in both release kinds, so that the
public-only answer has an access layer that reads no Protected or Simulated table and no Public
figure is put on a release unit (DAT-154); (34) `access_score` and `access_score_grid` are keyed by
cut-off, so that the closed `cutoff` argument of `reachable_access` selects stored rows
([08_BACKEND.md](08_BACKEND.md); DAT-151, DAT-154); (35) a `published_text` fact holds at most 200
characters, enough for a published field shown in a chip (DAT-155); (36) the metric keys, units and
value orders of the facts of forecasts, base rates, people present by pay band, estimates,
scenarios and the Public figures of DAT-157, and the schema condition that makes four caveat
keys force the status Inferred (section 9, DAT-157 to DAT-162); (37) a base rate has the status that the churn rate of card C2 has,
`observed` (DAT-159); (38) `pub_night_lights` is keyed by frame cell, from whole pixels with no split,
and not by release unit, because no Public table has a `unit_id` (DAT-74, DAT-157), and the grid key of `pub_pop_agesex_grid`
takes the prefix `wa_` (7.3); (39) withdrawn by decision 0026 item 12:
`pub_establishment_size` does not include `revenue` or `costs`; its indicators are `establishments`,
`employees` and `compensation`; cards C33 and C35 show no survey output-per-establishment
benchmark (section 7.3, DAT-161); (40) the whole-cell sum of
`pub_pop_agesex_grid` over an area has the status `observed`, as an exact-shape count of Public
points does (DAT-141, DAT-147); (41) the metric keys, units and value orders of the facts of
decision 0023, and its caveat and reason keys (section 9, DAT-164 to DAT-168); (42) the features of
the GIS centre's layers and the tenders take keys that the release build assigns, never a published
identifier (7.3, PUB-14); (43) an establishment whose `licence_status` is null counts as active for
the quality measure of DAT-24.

- No longer open for version 1 (owner's answer of 2026-11-12, decision 0016 item 9): version 1
  holds no protected split by activity, and national by sector is its finest sector view. Pay by
  sector comes from `pub_compensation_nationality`, `pub_establishment_size` and `pub_wage_table`
  on their national geography, and wage trends by sector come only from the public portal's wage
  series by economic activity, the Public national branch of method card C19 over the activity
  table `wage_act` of `pub_wage_table`, which needs no protected split
  ([07_ECONOMIC_METHODS.md](07_ECONOMIC_METHODS.md) MTH-97). Pay figures and the stayer index are
  shown per municipality through the municipality level of the `money` and `quartile` pay
  partitions (DAT-137; [06_PRIVACY_AND_DISCLOSURE_CONTROL.md](06_PRIVACY_AND_DISCLOSURE_CONTROL.md)
  PRV-16).
- OPEN: document 05 fixes how the feed's expanded trips become the vehicle trips that
  `flow_hourly` releases (MTH-88).
- OPEN: the apportioning weight for drawn shapes (area, or a public population grid) is
  fixed in document 07 and confirmed at slice S2 (decision 0016). It is a weight and a total, never a
  split; the whole-cell sum of the age and sex grid `pub_pop_agesex_grid` is a separate display
  figure and is not that weight (DAT-141).
- OPEN: document 07 does not yet fix the number and boundaries of the `volume_band` keys; they are
  fixed there at slice S1, beside the volume-delay parameters of MTH-89. The way the ratios of each
  `link_id` reach the routing graph is fixed with SYN-53 at slice S1.
- OPEN: the structure of the dashboard page and of the agency's pages, every further FDI field and
  the capex unit are confirmed at slice S2 against a synthetic test page of the same shape
  (decision 0017). The unit `usd_million` is listed for a source that states millions of US
  dollars; the confirmation decides whether the dashboard does.
- OPEN (PUB-07). Section 9 now admits the five units of decision 0195 for
  `pub_baci_trade`, `pub_gravity_bilateral` and `pub_customs_import` only as listed there.
  The four customs map entries await acceptance of the revision in item 4.
  Customs quantity remains withheld pending review of its per-row units.
  Section 9 admits `usd_current` only for the four Atlas keys in decision 0200
  item 3. No Atlas value is read while the publisher mapping is pending or
  shown before both English and Arabic unit labels have been reviewed.
  Missing units for all other added Public tables, including product quantities in
  `pub_manufacturing`, remain open until each source's columns are confirmed.
- Settled by [decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 10: the public
  source of tenders is `tenders_pub`, whose table is `pub_tender` (7.2, DAT-168). S2-T19 reads the
  tender portal's terms and records them in document 04 (PUB-108), listing any permission needed
  for real use in document 17. Under [decision 0026](decisions/0026-public-sources-used-in-full-locally.md), reading terms is not a condition of fetching or showing:
  `pub_tender` is built and tenders are shown in full regardless of those terms. With no recorded public source
  readable as a visitor, requests still return `NO_DATA` with the PUB-93 caveat.
  Proposed [decision 0083](decisions/0083-tender-review-binding-for-fresh-fetches.md) makes the S2-T13 release handoff require a fresh archive receipt whose source, registry URL, host, reviewed metadata and verified visible-text terms hash bind to the committed confirmation, after the raw terms-body hash authenticates its immutable snapshot. Its page hash and retrieval time remain historical review evidence, not values a new archive must reproduce.
- OPEN: whether count indicators of the added Public tables join the attacker-view public totals
  (DAT-128, PRV-115) is decided with the public-totals selection of OI-24 at slice S5.
- OPEN: slice S2 confirms the columns and units of the four Public tables of decision 0019 (DAT-157),
  among them the unit of `radiance_nw_cm2_sr`.
- S2-T19 contract revision (DAT-120; lead rulings DR2, LR-G5, LR-G8, LR-G10 and
  LR-T7/LR-T11 of 2026-11-15): the two sales bulletins share each `pub_property_quarter`
  row; `source_id` is not part of its key. A shared row carries both sources' own snapshot
  dates, with a common `as_of` only when they agree (decision 0171). Section 7.3 records the parcel dates, guide-price
  basis, nullable zoning uses and commercial-point category, and bilingual tender columns.
  `source_layer` is the published zoning layer name. Unpublished values remain null, never
  borrowed from a neighbour or the other layer. The published use labels and unit types still
  require the reviewed property-use map (PUB-107). Bank credit uses its `year` field, 2012 to
  2022; the unit must be recorded from its source, never inferred from a modified date.
  The Public sector-growth series of C41 still needs a source before joining section 7.2.
- S2-T19 GIS feature keys (DR1(d), the GIS builder's accepted form, J19): `feature_key`
  is `fea-` followed by the first 16 hexadecimal characters of SHA-256 over the canonical
  JSON of all release columns except `feature_key`, nulls included and keys sorted,
  grouped in fours; identical release rows gain `_2`, `_3` and so on in read order. It is
  build-assigned and content-based, never the layer object id, the parcel number or `PIN`,
  nor a hash of those identifiers. This declaration does not claim a feature export or
  stable-key run has passed.
- S2-T19 tender keys (LR-T7): `tender_key` is `tnd_` followed by the first 16 hexadecimal
  characters of SHA-256 over canonical JSON of all merged release columns except
  `tender_key`, including nulls, with keys sorted. Identical release rows are ordered by
  the source's internal integer inside the build; later ties receive `_2`, `_3` and so on.
  The release check accepts only that pattern and does not apply the contact scan to
  `tender_key`; every other string column keeps the contact scan.
  Neither the internal integer nor the displayed tender number enters the hash or release.
  Titles and cancel reasons replace contact-shaped text with `[...]` (LR-T13), recording
  `text_cleaned`. Missing publication dates stay null; coverage counts them and missing
  language counterparts. The live receipt and display proofs remain for the lead and S2-T08.
- ANSWERED (S2-T19, decision 0064 item 29, 2026-11-20): the ten families
  `trade_ext`, `survey_ext`, `price_ext`, `hotel_ext`, `talent_ext`, `jobseekers`,
  `utilities_ext`, `coverage_ext`, `fdi_stats` and `completions_ext` each have a release table
  `pub_<source_id>` in sections 7.2 and 7.3, a registry `release_tables` entry and a receipt that
  names the table with the export hash; only declared registry columns enter the build (DR5). Sex
  and nationality splits stay declared Public splits (DAT-141).
  `gis_boundaries` is registered as ZonesA layer 0 with 15 kept fields through the shared
  paged-layer reader, from the service metadata read on 2026-12-01; no release table is added
  and PUB-24's frame geometry is unchanged. `gis_context` is `ROADFlowlnA` layer 0 only: street centre lines with class and
  names, no flow, volume, speed or direction field; no release table (LR-G11, LR-G12).
- OPEN ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) items 3 and 12): the metric
  keys of the figures that the GIS layers feed (the distance to a planned station and the zoning
  criterion of a ranking) join section 9 when document 07 fixes their methods; the plot label is a
  Public state, not a figure (DAT-168).
- OPEN ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) items 12 and 13): who keeps
  the snapshot of each register file every month is the owner's question. The naming by which the
  build finds a month's snapshot beside its register file is fixed with the settings rows of
  document 13; until two snapshots are kept, the snapshot route of DAT-164 returns `NO_DATA` with
  `snapshot_not_kept`.
- OPEN ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 1): release units
  need not nest in districts, so how a talent answer shows home locations no finer than the district
  and commute totals that pass the minimums from published rows is fixed by document 06 (PRV-130, PRV-131) and card C39 (MTH-112, MTH-113) in S6-T20 (DAT-165).
  Card C39 draws each commute line from a whole home municipality to the site's snapped catchment; whether that meets the case "totals between district pairs" is the owner's question (OI-147).
  ANSWERED (owner, 2026-11-14; OI-140): the talent ratio of card C39 is the quotient of the two released figures, the one exception to PRV-30 and PRV-18 (PRV-127, MTH-122).
- ASSUMPTION: the files of the places copy of decision 0019 item 21 that cover Qatar are found
  through the dataset's own metadata file; the task that builds the fetcher confirms it.
- OPEN: the Public source of each series of the owner's list (decision 0019 item 2) for which
  [04_PUBLIC_DATA_PACK.md](04_PUBLIC_DATA_PACK.md) holds no source table; document 04 lists it as
  open, and it is not on the list of card C30 until a table is held (decision 0019, open questions).
- OPEN: the Public source of the survival base rate, which the Public licence tables cannot give
  (DAT-159); until then it returns `NO_DATA` with `no_denominator`.
- DECIDED (S2-T17, [decision 0073](decisions/0073-s2-gate-decisions-district-subject-venue-notes-and-a-spike-assertion.md) item 1): district price series use the Public-only `district` subject of section 9.1, the publisher's own district label with its municipality; Public slots only, never a drawn area, never apportioned and never an `area` subject.
- OPEN (decision 0022): how the attachment by registration number treats a registration that covers
  several establishments in the register (DAT-01). The legal-entity and employer-group structure is
  settled by [decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 12: the register's main-and-branch structure, otherwise one
  registration alone, and no generated group (6.1). OPEN: the register fields that show the
  main-and-branch structure, the address type and the registration and cancellation dates are
  confirmed when the file is first read, without committing the file or a field value (DAT-164).
- S2-T49 fixes the register CSV schema metadata and the closed Public projection in
  **Register file projections (S2-T49)** and document 04 **Register file declarations (S2-T49)**.
  OPEN (decision 0022): the real-file verification, published-tower basis, missing and ambiguous
  keys, and the closed lists of `nationality_group` and `establishment_nationality` in the format
  of the real records remain with the lead and calibration owner; no real value is committed
  (6.1, 6.2, 7.3). Undeclared card categories remain open text, never inferred from source rows. Decided for the workers' `nationality_group` by [decision 0241](decisions/0241-what-the-world-build-may-read-of-the-owners-calibration-set.md) items 3, 4 and 6; for `establishment_nationality` proposed [decision 0244](decisions/0244-what-the-register-shows-of-a-companys-state-dates-and-nationality.md) item 6 gives the rule, and its reviewed table is still to be made (OI-192).
- OPEN (DAT-169): the pooled value of a movement split is named `other`, as elsewhere in the pack; the name is checked against the nationality list when the build validates that list under decision 0241 items 3 and 4. The mix may not use `other` as a category ([decision 0241](decisions/0241-what-the-world-build-may-read-of-the-owners-calibration-set.md) item 4).
- OPEN (decision 0022): whether `employee_count` is rounded or otherwise treated under document 06
  before it crosses (DAT-140).
- OPEN (decision 0022): which released tables carry the nationality group or the establishment
  nationality as a dimension is set with document 06 (DAT-141).
- Settled by [decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 12: the monthly openings and closures of `outlet_register` in
  `month_change` are withdrawn, and the openings and closures of register companies are Public counts
  from the register's own dates and monthly snapshots (DAT-137, DAT-164). OPEN (decision 0022): whether
  `outlet_register` counts by size band still need their own suppression where the register's own
  counts are Public (7.2).
- OPEN (decision 0023): whether the real employment records carry the deployed flag of
  `worksite_basis`; if they do not, the synthetic feed holds `unknown` only (6.2).
- OPEN (decision 0022): whether the attached wage records cover the companies of the financial
  centre's public register, whose employers the wage protection system excludes (6.3).

Open items from the master design that touch this document: OI-03 (two public wage tables: `pub_wage_table.table_code` keeps tables apart until reconciled; the restaurant
production value is absent from the present datasets and is neither derived nor shown, closing R1
under [decision 0026](decisions/0026-public-sources-used-in-full-locally.md); see the reconciliation record of task S2-T03), OI-04 (closed for version 1 ([decision 0017](decisions/0017-public-data-additions-and-public-splits.md) item 10, as history); the census map layers follow PUB-12 like every visitor-readable source under [decision 0026](decisions/0026-public-sources-used-in-full-locally.md), each figure with its source and retrieval date, and are never committed), OI-06 (source labels: contracts use neutral record-type names), OI-07
(closed by decision 0016 item 12; the firm list it allowed is retired by decision 0022, and the
register-company list replaces it, DAT-140), OI-08 (ledger labels and oversight view; decision
0023 item 15 removes the oversight seat and its demand view, and the ledger stays as the internal
question log with no screen, DAT-114), OI-11 (moved to `docs/17_DEPLOYMENT_HARDENING.md` by decision 0016 item 21; version 1
evaluates sets A and B and exports set A, and DAT-60 uses the active set's feed minimum, 20 under A and 30 under B). OI-24 selects the public totals
of the attacker-view audit at slice S5. OI-35 fixes the exported set before treatment; the default
is A (DAT-132, PRV-120).

Open question: confirm the eligibility rule and the monthly primitives against documents 06 and 07;
if they differ, the lead decides and this document is revised.

## Sources

Retrieved 2026-11-11 unless a date is given.

- [Decision 0016](decisions/0016-version-1-covers-the-whole-initiative.md),
  [decision 0017](decisions/0017-public-data-additions-and-public-splits.md) and
  [decision 0019](decisions/0019-forecasts-estimates-scenarios-and-self-serve-sources.md), accepted
  2026-11-12.
- The sources of decision 0019, read 2026-11-12 (publisher, licence or terms, as its Sources list
  them; the full entries are in [04_PUBLIC_DATA_PACK.md](04_PUBLIC_DATA_PACK.md)):
  - Live traffic provider (`traffic_tomtom_flow`, `traffic_tomtom_range`): TomTom, Traffic API
    documentation, https://docs.tomtom.com/traffic-api/ ; the provider's terms, read on 2026-11-13,
    prohibit storing results, and nothing of a response is stored.
  - Relative busyness (`busy_besttime`): BestTime, interface documentation and terms, read 2026-11-14, their addresses recorded in the source registry; the terms are recorded truthfully as the licence text with the date read in document 04, PUB-12 (`licence_basis` `provider_terms`, [decision 0026](decisions/0026-public-sources-used-in-full-locally.md) item 3, [decision 0031](decisions/0031-venue-busyness-from-a-provider-interface.md)).
  - Night-time lights (`ntl_blackmarble`): NASA, VNP46A3 product page,
    https://ladsweb.modaps.eosdis.nasa.gov/missions-and-measurements/products/VNP46A3/ (DOI
    10.5067/VIIRS/VNP46A3.002), under NASA's data and information policy.
  - Places (`places_fsq`): Foursquare, access page of the open source places dataset,
    https://docs.foursquare.com/data-products/docs/access-fsq-os-places , Apache 2.0; fetched from the
    public copy on Source Cooperative, https://data.source.coop/fused/fsq-os-places/ (its README states
    the Apache License, Version 2.0; each refresh selects the newest dated release from its root listing), read 2026-11-12.
  - Population by age and sex (`worldpop_qat_agesex`): WorldPop, https://hub.worldpop.org/geodata/listing?id=138 ,
    CC BY 4.0 (DOI 10.5258/SOTON/WP00841).
  - Hourly weather history (`weather_openmeteo`): Open-Meteo, https://open-meteo.com/en/docs/historical-weather-api ,
    non-commercial use, data CC BY 4.0.
- Qatar Open Data Portal, catalogue export and Explore API v2.1, CC BY 4.0 (portal licence page),
  retrieved 2026-11-12: https://www.data.gov.qa/api/explore/v2.1/ (the 77 added datasets are listed
  in [04_PUBLIC_DATA_PACK.md](04_PUBLIC_DATA_PACK.md) section 2).
- FDI Projects dashboard of the national investment promotion agency (data from fDi Markets), read
  2026-11-12: https://fdiprojects.invest.qa/
- The national investment promotion agency's sector, opportunity, incentive, set-up and law pages,
  read at every fetch under decision 0017: https://www.invest.qa/

- Qatar Open Data Portal, "Average Monthly Wage (Q.R.) for Workers in Private Sector in Qatar", CC BY
  (band labels read from its records API): https://www.data.gov.qa/explore/dataset/average-monthly-wage-q-r-for-workers-in-private-sector-in-qatar-2021-2025/
- "Wage Protection System File Format Specifications", copy published by Commercial Bank of Qatar:
  https://www.cbq.com.qa/-/media/project/cbq/cbqwebsite/documents/wps-file-format.pdf
- International Labour Organization, "Wage Protection Systems in the Gulf Cooperation Council
  Countries", November 2025: https://www.ilo.org/sites/default/files/2025-11/ILO_Beirut_Wage-Protection_Report_R10.pdf
- International Labour Organization, minimum wage news release (Law No. 17 of 2020):
  https://www.ilo.org/resource/news/qatar-adopts-non-discriminatory-minimum-wage
- Qatar Open Data Portal, active commercial certificates by municipality and activity, CC BY:
  https://www.data.gov.qa/explore/dataset/moci-active-certificates-by-municipality-and-business-activity/
- Labour Force Survey 2024 sector categories, republished by the Gulf Labour Markets, Migration and
  Population programme: https://gulfmigration.grc.net/qatar-economically-active-population-aged-15-years-and-above-by-nationality-qatari-non-qatari-and-activity-sector-2024/
- H3 documentation, cell index bit layout: https://h3geo.org/docs/library/index/cell
- UN Statistics Division, economic classifications: https://unstats.un.org/unsd/classifications/Econ/
- JSON Schema draft 2020-12 meta-schema: https://json-schema.org/draft/2020-12/schema
- Flowminder, "Understanding CDR aggregates": https://covid19.flowminder.org/cdr-aggregates/understanding-cdr-aggregates-fundamentals
- Project research files of 2026-11-11 (public economic data, architecture options, graph value,
  claims and legal landscape, decision-copilot panel design); measurements are attributed in the text.

### S2-T26 offline benchmark contract

The pending source tables are pub_wdi_benchmark, pub_unctad_fdi_benchmark,
pub_weo_benchmark and pub_ilostat_benchmark. The technical Benchmark row
holds source/version, country, indicator, native dimension key, frequency,
period, unit, nullable currency and price basis, scale, publisher status,
source flags, receipt hash and source row key. Its four nullable exact-text
value fields are historical, publisher estimate, publisher forecast and
unclassified; exactly the status-selected field is populated for a present
value, and all are null for source_missing. The full dimensional key excludes
values and receipt metadata. Historical reads exclude forecast and unclassified
rows even when those rows are correctly stored.

The implementation is an offline contract adapter, not a confirmed native
publisher schema. All mappings remain inactive. Public benchmark use is confined
to context on source geography: no join to synthetic records, worker/residence/
company segmentation, protected combination or drawn-area apportionment; no
UNCTAD join or sum with announced projects.

A policy may declare each member's own header, in order, and one leading
byte-order mark on every member. The data member is reshaped into one row per
period column, the cell text unchanged, and an empty cell kept as
source_missing. Every data record is checked, while only selected records
become rows. The unit, name, periodicity and licence come from the series
member and are compared, not chosen. A note for a selected series refuses
until a later round attaches notes. A cell in the publisher's exponent form
is read as an exact decimal, never through a float and never rounded, and is
handed on in its exact fixed-point form. For `wb_wdi`, the page and body-hash
pair is recorded in `custodian/publicdata/benchmarks.yaml`; the registry
columns, row bounds and period ends align with that policy. The policy stays
unconfirmed; the registry row keeps `benchmark_metadata_unconfirmed` while the access-tier
reading is open (G8, [decision 0159](decisions/0159-s2-t26-box-3-three-benchmark-readings-moved-to-s7-t25.md)
item 2). A later round confirms it after that reading; the ordinary build
receipt follows confirmation. Box 1 stays unticked (L-4061).

The offline comparison release has two typed collections: pub_trade_comparison_input
(ComparisonInput) retains a TradeFigure, source table/row key, selected and receipt
hashes, binding evidence and the full native row. Calculated calendar rows instead
carry ordered constituent input references. pub_trade_reconciliation (PairResult)
retains partner/year/flow/scope, both source-role identities, nullable input IDs,
nullable exact gap, mismatch codes, recorded cause codes/evidence and unknown_cause.
Rows with no origin country are kept as the excluded coverage count `origin_not_attributed`, outside partner attribution, and reconciled against the observation count.
A cell with more than one annual figure for one source and role carries
`duplicate_annual`. That code is kept beside `missing_side` only when the other
side has no annual figure. A calculated calendar accepts only the twelve
zero-padded months `YYYY-MM` of one year and orders them by parsed month. For
that form, text order and chronological order match. An unpadded month is not
a native period: text order would place `2020-10` before `2020-2`, and the
sum is refused.
A closed `deferred_inputs` selection record retains the supplied 2025 portal hash, year and activation reason outside active inputs. Materialisation and pair enumeration use active inputs only. A deferred source cannot also be active, have a binding or appear as an active-year input; activation requires 2025 in the reviewed years, international coverage and reviewed bindings.
The composite comparison key is the requested cell and both source-role identities.
The cache manifest pins the selection hash, method, output hash and counts; its
reader reopens selected native readers and recomputes both collections. An absent
side never creates an input value; unknown compatibility prevents a gap. Owner
reports preserve recorded access/free-plan obstacles, their evidence and nullable
price fields. No live selection is activated by these fixture contracts.


### S2-T36 company-only register cache contract

`fc_register` adds no release table and does not change `EII_FC_REGISTER_FILE`.
The `fc_company_cards` declaration positively reconstructs only QFC number,
company-name positions, unlabelled metadata and licence-status text, plus the
closed progress record `{shown_page, continuation}`. No other markup, person-name
column, delivered form state or cookie is persisted. Live and capture paths share
`fc_company_pane@v1`. The fragment has its own digest and the discarded full
response has `upstream_sha256`, marked computed or producer-attested explicitly.

Every request identity binds method, exact reviewed URL, Company pager target,
argument, ordinal and preceding full-response hash. Shown page must equal ordinal.
Capture receipts add that identity, projection version and attested upstream hash
to the existing visitor/TLS/pin/tool/time evidence. Canonical fragments are checked
at intake and admission. Only the producer pages with delivered state; replay runs
to terminal without live POSTs. Missing, replayed, reordered, non-progressing or
extra pages refuse before publication and leave a dated failure. The closed
failure-to-capture table is documented in the FC adapter README; no security
refusal is eligible. The schools v2 path shares that transition without changing
its single `capture.json` shape.

The inventory contribution verifies the selected v2 envelope, every input receipt,
fragment and predecessor binding, and includes all company names before display
filtering or deduplication. The composition entry point is
`name_inventory.check_inventory`; `fc_register.build.build_inventory` refuses a
collision. Source, selected snapshot, method, licence and retrieval lineage travel
with the contribution. S4-T05 supplies other contributions and its configured edit
distance; this task introduces no new collision threshold or normaliser.

### S2-T48 tooling fields (decision 0076)

The ordinary completeness audit includes the registered `company_web` metadata
without adding it to acquisition or snapshot selection. With no selection or
receipt supplied, it records `NO_DATA`, reason `company_web_not_selected` and
caveat `company_web_lead_shell_only`, under decision 0076 item 2. Existing selected
or receipted evidence keeps its receipt and output checks; absence cannot credit
an output or replace an invalid receipt.

Company-web candidates remain outside product and release tables. The closed fields
are name, address, website and activity; each binds the full-page and declared-fragment
hashes, source address, retrieval UTC, publisher, local-use basis, parser version and
deterministic extraction-run identity. Another-maker decisions bind the exact
candidate digest and reviewer maker/tool/model/session. Pending and rejected fields
are never retained. Register-published fields remain separate with their lineage;
conflicts are marked and absent web fields stay empty. The retained web names add a
`name_inventory.Contribution` to DAT-14/SYN-20 checks. Full source bytes and review
records remain uncommitted under PUB-04, with explicit archive selections. See
[the tooling contract](../custodian/src/eii_custodian/publicdata/company_web/README.md)
and [decision 0076](decisions/0076-company-web-pages-search-fetch-review-and-storage.md).

The review fragment is the parsed source JSON-LD object or serialized selected
microdata/selector subtree before candidate-field assembly, not a re-dump of the
candidates. Invalid input names remain counted per company as `input_refused`
without a search, page or candidate; valid register trading words are checked
again by the full output guard only when extracted.

## Register file projections (S2-T49)

Proposed [decision 0132](decisions/0132-short-register-card-text-meets-the-content-scan-as-whole-tokens.md) retains substring matching for card text with at least four alphanumeric characters, uses consecutive whole Unicode word tokens (underscore included) for one to three, and exact equality for punctuation-only text; longer-text collisions still fail closed for review.

Proposed [decision 0124](decisions/0124-register-fixed-metadata-fields-meet-exact-checks.md)
amends the metadata-scan statements below for its closed list only: exact file
byte lengths and table row counts are recomputed from the actual inputs; approved
receipt/absence/report labels and schema column-name keys are checked exactly.
Exact matches are exempt from token and content scans; alterations meet the old
scans first, then refuse with a closed metadata mismatch reason if those pass.
Other supplied terms remain scanned records, not fixed text. Every unlisted
field and release value retains its existing scan. Decision 0105 item 5 is
amended for exact recomputed counts only; its original record is preserved.
Different-maker review remains required before admission.

This schema records the lead's column/type/format metadata, not a source value.
OPEN (S2-T49): the published-card basis of the tower is confirmed by the lead in
the lead's shell; an inferred geocoder label is not such a basis.
The closed `pub_register_company` column list is:

`row_key` is excluded as a standalone column. The retained commerce fields are `name_ar`, `name_en`,
`establishment_type`, `establishment_subtype`, `legal_form`, `business_type`,
`business_category`, `classification`, `registration_status`,
`registration_issue_date`, `registration_expiry_date`, `licence_status`,
`licence_issue_date`, `licence_expiry_date`, `branches`, `municipality`, `zone`,
`lon`, `lat`, `registration_number`, `tax_registered`,
`tax_registration_number`, `tax_classification_year`, `tax_type`, `capital_qar`,
`establishment_nationality`, `street_number`, `building_number`,
`establishment_type_ar`, `establishment_subtype_ar`, `legal_form_ar`,
`classification_ar`, `registration_status_ar`, `licence_status_ar`,
`municipality_ar`, `district_en`, `district_ar`, `block_en`, `block_ar` and
`establishment_nationality_ar`. Additional columns are `registered_address`,
`event`, `notice_expiration_date`, `registered_cell` and `source_id`.

`capital_qar` is nullable `BIGINT`, a non-negative integer in QAR within that
storage type's range. `lon` and `lat` are nullable `DOUBLE`; coordinates must be
finite and within geographic bounds, both present or both null. `registered_cell`
is nullable `UBIGINT` and must equal the existing frame resolver's result for the
capture's coordinates. All other columns are nullable `VARCHAR` containing the
source lexeme, except key `registration_number` and `source_id`, which are non-null.
The parser validates declared required input fields before writing: the date
columns hold only complete ISO calendar dates. The sole exception is the financial-centre
`notice_expiration_date` lexeme matching exactly two ASCII digits, a hyphen, one
uppercase and two lowercase ASCII letters, a hyphen and three ASCII digits: it
becomes null, never a parsed or repaired date. Every other non-ISO shape refuses.
The manifest's `field_absences` records the closed field/reason
`notice_expiration_date` / `published_non_iso_notice_shape`, positive event count,
source, capture period and current/snapshot use. An empty optional date is null
without this malformed-source count. Declared integer/year lexemes
other than capital remain strings, including address fields.
`tax_registered` accepts exactly lowercase `yes` and `no`; capitalised forms refuse.
Unknown card categories stay open text until the pack declares their values.
No category is inferred from observed rows. Null never means a zero or an
inferred value.

DAT-11 scans every released string column, including address text,
with only the three registration-key columns exempt from the published-column
scan; each key slot still refuses a withheld duplicate registration.
Typed numeric Public values (capital, coordinates, counts and cell keys) are not
identifier strings. The artefact scan is unchanged. This follows the lead's
L-1288 ruling recorded in the S2-T49 fix-round brief: rule 9 binds the identifiers
the project generates; it does not prohibit a typed numeric Public capital.
Under [decision 0105](decisions/0105-register-scan-typed-columns.md) item 4
(proposed, owner condition 1), a typed number still meets the keys by the token
match, with no prefix or digit-run check. Under proposed decision 0123 (option C1, awaiting the owner's choice), every
published non-key value and column name meets that row's own company's licence
numbers plus every withheld duplicate registration. A row without an entry in
the licence map meets only the withheld duplicates. The closed typed-column
rule applies to that same per-row set. A coincidental match with another
company's licence is published; a released registration is still published.
The ephemeral map is built beside the intake licence set, keyed by the released
registration or existing `ROW-` identity, and unioned across current and historical
captures before their full cards are scanned. Neither map nor licence value is
exported. Key slots, the returned released-key set, metadata scans and the bundle
loader's no-input-only-key call remain unchanged; so does decision 0119 item 6.
Under decision 0119 item 6, a string is exempt from the token and content
scans only as the value of a named digest field (`contracts.DIGEST_FIELDS`:
the columns of section 7.3 that hold a SHA-256 and the manifest's frame,
receipt, receipt-file and table digests), which must be 64 lowercase
hexadecimal characters or refuses `digest_field_format`; every other string is
scanned even when it looks like a digest.
The literal TST-142 wording clash remains recorded in OPEN_ITEMS.md.

Licence numbers are validated at intake but never projected, used as fallback
keys or written to metadata. The ephemeral per-company licence map protects
non-key released fields, including typed numeric values. The complete intake
licence set still protects manifests and reports, including storage-appended
table counts.
The existing dedicated registration-key exemption stays unchanged: an intake
licence equal to a published registration does not remove that registration.
A licence column in another release table refuses. Under
decision 0105 (proposed), the closed list of typed fields there (fourteen
`pub_register_company` columns, the list's `employee_count`, the manifest's
receipt times, terms date, periods, absence counts and storage-added row counts
under the owner's a2, under the owner's a3 the manifest's and the receipt's
`version`, and under the advisor's note of 2026-11-23 the build report's
`version`, each admitting only its one fixed text, and the `period` columns of
`pub_register_snapshot` and `register_company_list`, each only a real `YYYY-MM`
month), each with its written format checked before the scan,
admits a token equal to a key it meets (in a release column an own-company licence or
withheld number, proposed decision 0123; in a manifest or report field also a published
registration) only when that
number has one or two digits or the shape 19xx or 20xx; a longer number still
refuses `registration_egress`, a value failing its format refuses, and the prefix
and digit-run checks are unchanged. Every unlisted field is free text: free
text of a release table keeps the full scan against its own-company licences
and all withheld numbers, and the receipt's text, the other manifest fields and the rest of the
report keep the full scan against those and the published registrations, where
a coincidental token match still refuses. Licence values are never exported to
support this check; the assembly consumes only the lead-pinned verified bundle.

For this S2 projection only (DAT-02 and DAT-12), a missing commerce registration
uses `ROW-` plus its validated published twenty-character lowercase hexadecimal
`row_key` in the key slot, each digit spelled as one letter (`0-9` to `g-p`,
[decision 0104](decisions/0104-register-row-key-letter-encoding.md) item 1), so
the released form is exactly `ROW-[a-p]{20}` and holds no digit for the
unchanged DAT-15 digit-run scan to meet. The published key accepts only
`[a-f0-9]{20}`, so the spelling is lossless and one-to-one. A `ROW-` identity on
a financial-centre row of either table refuses `registration_format`. This is a
row identity, never an invented registration or a licence identifier. Published registrations accept one to six ASCII digits,
optionally a slash and one to three ASCII digits, bounding the length at ten.
Under S2-P71 round 2 ruling L-1586, a commerce registration value of one to ten
ASCII letters is not a registration: its intake value becomes null and its row
uses the same `ROW-` identity, with a counted row absence of
`published_non_registration_value`. Every other malformed shape still refuses
`registration_format`. If a commerce number appears on multiple rows, every
occurrence becomes null at intake and every row uses its own published `ROW-`
identity. No row is merged, selected or de-duplicated. A
`published_duplicate_registration` absence counts affected rows, not distinct
numbers. Both reasons use field `registration_number` in the same capture-bound
`field_absences` metadata as the notice-date absence; each field/reason may occur
once per source, period and use, so both registration reasons may coexist.
The existing non-null released `registration_number` key slot holds the `ROW-`
identity, not the withheld source value; no separate registration column is added.
The duplicate numbers remain only in the ephemeral audit set: egress refuses
them in every released field (dedicated key slots included), typed numeric
values, current/historical tables, manifests/reports and storage-added counts.
Neither the set nor its values is exported. Assembly retains the existing
lead-pin binding because it cannot re-read the raw inputs.
Financial-centre keys retain their existing five-digit format. Duplicate
companies and geocoded keys and colliding `ROW-` identities still refuse as
`duplicate_registration_key`; winning-group event conflicts are counted absences
under decision 0117 item 3, not refusals. Duplicate published row keys whose identities
differ still refuse `duplicate_row_key`. Cross-register ambiguity still refuses
as `ambiguous_cross_source_key`. The prefixed key is also scanned in the
manifest and the report; in another release column it is published, like every
released registration (decision 0119). This follows the S2-P71 lead brief's row-key ruling for the
Public projection; decision 0074 item 5's world-feed keying/enrichment remains
with S4-T02. No world snapshot or closed-category mapping is implemented here. For the world feed [decision 0240](decisions/0240-the-companies-of-the-invented-world.md) item 2 now settles the key: the same `ROW-` identity, under the exception of DAT-02 and DAT-12.

The commerce source fills its fields only. `branches` is null under the supplied
empty-only declaration; a nonempty value requires a branch-structure ruling.
Its input-only `nationality_group`, `nationality_group_ar` and
`points_at_location` and `licence_number` are excluded alongside the standalone `row_key`. The financial-centre
source fills `registration_number` from `qfc_number`, `name_en`, `name_ar`,
`licence_status`, `registered_address`, the optional `event` and
`notice_expiration_date`, and the geocoded `lon`, `lat` and `registered_cell`.
Under [decision 0117](decisions/0117-financial-centre-event-selection.md) item 1
(proposed), fully identical repeated events rows collapse. Otherwise item 2
selects the later parsed notice date, with a dated row winning over an undated
row, deterministically and independently of input order. Under item 3, differing
rows in the winning date group, or in the undated group when no dated row exists,
withhold that company's event and notice date as null rather than refusing the
projection. The manifest's `field_absences` records the closed field/reason
`event` / `published_event_conflict`, with a positive count whose unit is
companies, plus source, capture period and current/snapshot use. A conflict on an
older date that loses to a later row neither withholds nor counts. Other
source-inapplicable columns remain null. Internal order, row keys and
geocoder building/match labels are excluded. Publishing a tower needs a
confirmed published-card basis; no inferred label substitutes for it.

`pub_register_snapshot` has exactly `registration_number` (`VARCHAR`, non-null),
`period` (`VARCHAR`, non-null year-month), `source_id` (`VARCHAR`, non-null) and
`registered_cell` (`UBIGINT`, nullable). Its composite key is the registration and
month. Each month retains its own source and cell even when the company has
left today's card table. Missing snapshots return `snapshot_not_kept`; a valid
empty capture is kept. The keeper floor of 2026-11 applies only to historical
captures, including empty ones, not to a current capture. Each source's snapshot
must be no later than that source's current capture; the current retrieval months
of the two sources need not agree. Neither table invents a registration, cancellation,
opening or closure month. Expiry and notice dates are not cancellation dates.

The CSV declarations, their lexeme formats and source-specific required/null
rules are closed in `registers/contracts.py`; a notice date outside the sole
absence shape, missing financial-centre key, duplicate financial-centre key or row identity, duplicate company-month, wrong companion
join or ambiguous cross-source registration refuses by name. Registrations are
never prefixed or merged; only a numberless commerce row uses the `ROW-` identity.
Neither source publishes an activity-code column: metadata records
`not_proved` / `register_publishes_no_code`. The stand-in activity-code check
reuses the activity spine's signed-prefix and legacy-code rules and refuses a
planted signed-class mismatch as `activity_code_mismatch`, and any other review
the spine rejects (no sign-off, a malformed review date, a wrong reason or name,
a status that is not a decision) as `activity_review_invalid`; it does not
establish DAT-24 on the real source or derive a code from text.
The tables bind to method `register_file_projection`,
version `v2`, frame ownership hash and key-scoped receipts carrying attribution,
terms, retrieval time and every input hash. Both release kinds consume the same
validated tables. The later full-release owner must preserve this manifest
chain and apply the rest of DAT-83; these reusable builders do not implement the
placeholder release command or the other tables' privacy checks.

Assembly handoff (S2-T49, S2-P64): the `register_tables` phase consumes only a
lead-staged, pin-verified `register_bundle/` and `register_bundle_pin.json` in
the allowed cache; a symlinked `register_bundle/` or `tables/` component is
refused as missing. It re-verifies the manifest chain, receipts, table bytes
and released rows against the run's own frame hash before crediting keys
`biz_register` and `fc_register/file`, keeping per-period lineage. A missing
kept snapshot month is reported `snapshot_not_kept`, never filled. The receipt
list is bound to the tables only through the lead's manifest pin; raw register
files are not retained, so a stale receipt list under a fresh pin is not
detectable by the reader.

First-release profile (proposed decision 0126, first live release only):
with `EII_PUBLIC_ASSEMBLY_PROFILE=first-release` the `register_tables` phase
writes its record as `NO_DATA` with reason
`register_tables_deferred_first_release`, coverage `not_measured` and no
tables; a staged bundle and pin are still verified in full and a half pair, an
invalid bundle or a pin mismatch still refuse. Completeness records
`biz_register` and `fc_register/file` in that form. `release_may_be_built`
accepts the omission; the S2 gate check `require_complete` refuses it
(`assembly_gate_pending`). Under `full`, the default, the phase is unchanged.

### FC register company name (S3-T09 box 2)

The card shows the register-published name of the visitor's selected language only: `name_en` when the language is English, `name_ar` when the language is Arabic. The text is the exact released value of that column. It is never translated, never invented, and never relabelled as the other language's name. Where the selected language's name is absent or blank, including whitespace only, the result is the closed unavailability `selected_name_absent`. The other column is not a fallback.

A bound name carries the company identity (its `registration_number` and its source), the exact column and language, and the source's licence, retrieval date and hash, through the lineage of `pub_register_company`. The stored source identity of a financial-centre row is `fc_register/file`, the assembled registry key. The fixed read `layer_fc_company_fields` returns `registration_number`, `name_en`, `name_ar` and `source_id` for those rows and nothing else. It does not use `layer_company_points`, which drops a company whose registered cell is null. The reader is `eii_product.api.public_layers.read_fc_company_field`. It is not mounted, and no served response calls it.

The result field `lang`, the product's existing name for the visitor's selected language (as in `product/src/eii_product/tools/resolve.py`), records the visitor's choice and never an attribute of the company, and no field of this company read has the name part `language` (DAT-141, SYN-13).

The metric key is `register_company_name`. Its qualifiers are `field` and `language`. A name with no digit, meaning no character for which `str.isdigit()` is true, stays a label: no fact and no value chip. A name with any such digit is routed through `LayerRead.fact` and the unchanged `Fact.contract`. Where that contract admits the text, the fact is the exact `published_text` value, with period `published`, Public observed provenance and `not_applicable` reliability. Where the contract refuses, including `published_text_form` for a name whose only digits are not Western digits and `published_text_character` for a name that mixes a Western digit with another digit, the reader returns that refusal and does not fall back to a label. A selected name that fails those limits, including text with surrounding space, is refused by `Fact.contract` and is not rewritten. The fact's public code is `feature:` followed by the source identity and the registration number. The same identity read twice has one fact id; two companies have distinct ids. DAT-155, `Fact.contract` and `publishedTextOk` are unchanged.

Under decision 0033 item 5 the financial-centre register publishes no activity. That sentence explains the absence; it is not a reason key. The activity slot always returns the closed no-data form with the admitted reason `missing_input`, validated by `NoData`, and with no value. No other source is substituted and nothing is inferred. An unknown slot is `field_refused`. A name requested in a language other than `en` or `ar` is `language_refused`. A registration that the fixed read does not return is `company_absent`. Two rows for one registration are `company_ambiguous`. A name whose chain does not hold is refused with that chain's reason (`missing_input`, `source_missing`, `source_licence_missing`, `source_retrieval_missing`, `source_hash_missing` and the other closed chain reasons), not shown as a fact. The count lineage `eii_core.calc.firms_per_tower@v1` is not this fact's identity or method.

## Structured Public address reader — decision 0079

`structured-address-v1` is a fixed application-schema read of `pub_address_point` under DAT-168: exact equality on the three published address strings, order by `feature_key`, at most six fetched rows to signal truncation, at most five returned candidates. Both stores hold the composite index `(zone_number, street_number, building_number, feature_key)`. It returns no utility account, parcel number, person join, score or guessed match. Its selected source-registry/receipt lineage supplies publisher, dataset, terms/basis, retrieval date and hash. The table is persisted Public data; a query or its response is not persisted. Decision 0079 item 5 adds this separate offline route without changing the keyed-provider route.


## Selected national imagery archive integrity — S2-T51

Under decision 0079 items 3 and 4 and document 04 **3.1 Registry and sidecar record**,
resume and release selection use the same closed receipt schema. Projected and original
boundary receipts must agree on `source_id`, `key`, `publisher`, `url`, `licence_basis`,
`licence_id` and `decision_record`; the projected upstream hash equals the original body
hash. Resume also requires unchanged `upstream_sha256` and `method_version`. Retrieval
times and terms-reading text/date are excluded from this chain comparison. Consequently,
`pin_boundary` refuses a changed chain under an unchanged boundary identity: the lead
must review a new namespace rather than silently replace the retained chain.

At both shard read boundaries, `metadata_sha256`, `boundary_sha256`,
`enumeration_sha256` and shard number must match the verified enumeration and selected
shard. Assembly carries the explicitly selected all-date manifest and its receipt once
through the same verified-object copy path, including an all-gap release.
A `request_failed` tile gap has HTTP 404 or 410 and one attempt; a
`response_bytes_or_gap`, `tile_format_or_gap` or `tile_dimensions_refused` gap has HTTP
200 and one attempt. Other combinations refuse `gap_reason_integrity`. The existing
`outside_extent` gap retains null status and zero attempts. A present JPEG must pass the
bounded format/dimension checks and a full rasterio/GDAL JPEG pixel read inside
`rasterio.Env(GDAL_ERROR_ON_LIBJPEG_WARNING="TRUE")`, treating libjpeg warnings as
errors. Missing scan/quantization structure and decoder-reported invalid or truncated
scans become invalid-tile gaps during acquisition, and refuse archive verification
if planted in a stored member (L-1303).

### Fixed Public route reads (S3-T22)

The pass-2 readers `eii_product.api.public_layers.read_layer` and
`eii_product.tools.public_context_tools.run_card` read only the named inventory
queries below. They copy published values and geometry; only the existing core
calculators compute card aggregates, hero eligibility and map classes. This is
route wiring for decision 0061, not completion of S3-T10's screen integration.

The layer inventory adds `layer_public_places`, `layer_public_places_fsq`,
`layer_land_prices`, `layer_rail_plan`, `layer_health_centres`, `layer_zoning`,
`layer_commercial_points`, `layer_address_points`, `layer_parcels`,
`layer_landmarks`, `layer_fdi_projects`, `layer_fdi_gazetteer`, `layer_property_prices`,
`layer_property_resi`, `layer_night_lights`, `layer_night_lights_months`, `layer_source_ids`, `layer_district_geometry` and
`layer_zone_geometry`. `layer_fc_company_fields` is the separate fixed read of
**FC register company name (S3-T09 box 2)** and is not one of these mounted
layer reads. The mounted reads' adjacent contracts bind the section **7.3 Columns**
projections. The property-price reads are `layer_property_prices` over
`pub_property_sale` by use and year and `layer_property_resi` over
`pub_property_resi` by unit type and month, with the latter taking the unit
from `price_basis` and the child source from `source_key`.
Both use `district` geometry. Land prices from `pub_land_price` use the outline
of their own row, and a district without a price row is not drawn by that layer
([decision 0286](decisions/0286-a-guide-land-price-stands-on-its-own-outline.md)).
In its `not_ranked` list a district has one entry for each outline on which a use
stands without a single price. `district_code` names the district, and is the
geography of the facts of a range; `feature_id` adds the first use of the entry
and is the outline that is chosen. The `use_states` of the entries of one
district name each use without a single price once, and together with
`available_uses` they name every use of the answer. A use without a row stands
in the entry of the first range, else in that of the first row.
Each district row has its own price and deal count facts, with the price
withheld without a positive whole deal count. Landmarks read only `gazetteer` rows of kind `landmark`.
The hero reuses `sector_facts_utility` and `sector_facts_utility_national` and
reads geometry from `zone`; only the calculator's `ranked_unrounded` output
admits a zone to MTH-126. Excluded zones carry no number or class.

The `layer_public_places` read is bound to project `display_context`
([decision 0187](decisions/0187-release-pub-49-display-context-on-pub-place.md)
item 2), and to one batched read of `pub_place_verification` through
`scan_places_verification`, with the latest check per place.

The card inventory adds `night_lights_cells`, `venue_busyness_rows`,
`venue_busyness_places`, `population_age_sex_rows` and
`population_age_sex_bands`. The first reads a requested month, the venue read
binds the listed place keys, and the population reads keep the source bands and
periods. The fixed readers above select the exact outline. Venue hours are
identifiers in payload entries; their indices are facts. A missing hour keeps
its reason and no figure. Both groups reuse `sector_facts_lineage` and
`sector_facts_sources`; no HTTP handler writes SQL.

The strict Fact identity list gains the existing closed layer-slot metrics:
`place_listing`, `guide_price_class`, `rail_feature`, `health_centre_name`,
`permitted_use`, `poi_category`, `address_zone`, `address_street`,
`address_building`, `parcel_area`, `landmark_name`, `fdi_company`,
`district_sale`, `district_sale_count`, `radiance_class`, `electricity_growth_class`, and
`register_company_point` (S3-T12's establishment point of a register company;
a source-retrieval `calendar_date` on a `feature:` code, Public only). Land-price
identities retain `use_category` and `price_basis` qualifiers. Published
price-per-area facts retain `qar_per_ft2` or `qar_per_m2`; parcel areas retain
`square_metre`, never a count. These three units accept only Public, Observed
facts. Public source-geography codes additionally admit `cell:` for a frame
cell and `feature:` for a source feature, also Public and Observed only.
`calendar_date` validates an ISO date and the existing Public metadata status;
a source-retrieval date may bind the chain of a non-numeric listing, while its
published name remains typed text. This extends the strict schema without
changing a protected geography, a privacy rule or an existing numeric unit.

The scoped parity cases execute all named reads on an embedded fixture and a
second-engine delegation stand-in; the latter is ownership/coverage evidence
only. Campaign disposition is recorded in PROGRESS.md. No live two-store evidence is claimed (L-1036 item 2).

`eii_product.api.results.wire_fact` is the fixed Fact wire projection used by
R1 and R2. It preserves metadata strings and emits numeric values as JSON
numbers, which the existing Fact-chip formatter accepts. Its tested guard
refuses a numeric value whose browser-number round trip would change the
published value (`numeric_wire_invalid`), rather than publishing a rounded
replacement. Parcel area adds the numeric unit `square_metre` to the closed
Fact schema and formatter. No formatting or rounding algorithm changes.

Source-geometry extension (S3-T22, ruling L-1060 item 2): a source feature
may carry `geometry`, exactly `{type, coordinates}`, with one of four kinds:
`Point` has one `[longitude, latitude]` position; `LineString` has a list of
positions; `Polygon` has a list of rings, exterior first, then holes;
`MultiPolygon` has a list of polygons in that same ring structure (RFC 7946).
No other kind or member is accepted. Every position has exactly two finite,
non-boolean numbers, longitude in [-180, 180] and latitude in [-90, 90]. The
maximum coordinate-list depth is four (MultiPolygon), with at most 1,024 polygons,
1,024 rings per polygon, 131,072 positions per ring or line, and 131,072 positions
in the complete geometry (R1-D37; source outlines are retained without repair).
A published municipality outline has more positions than the earlier limit, and
outlines are kept without simplification.
Lines have at least two positions, rings at least four, polygons at least one ring and multipolygons at least one polygon.
Every ring is closed, exterior rings are counterclockwise and holes clockwise;
zero signed area is refused. `eii_core.calc.source_geometry` checks these
bounds and orientation before emission. The release build cuts a ring
where it revisits a vertex before closure, assigns each counterclockwise hole
to the smallest clockwise part that covers it and reverses the rings to the
contract direction. The build keeps every position and edge, and the server
preserves all parts, holes and ring order without rounding, simplification or
repair.
The browser checks orientation exactly for the supplied binary numbers too:
integer arithmetic at a common binary scale decides acceptance only, never a
displayed figure. The shared `source-orientation.json` fixture covers thin
exteriors, reversed rings, corresponding holes, subnormal and zero-area rings.
Invalid geometry refuses the complete response as sanitized INTERNAL.

The existing simple `position`, `path` and exterior `ring` members retain their
wire form. `geometry` is mutually exclusive with these members; Point binds
`geometry_kind=point`, LineString binds `line`, and Polygon/MultiPolygon bind
`outline` or `fill`. Simple source polygons keep `ring` for byte compatibility;
holes and multipart polygons use `geometry`. A not-ranked hero zone carries
exactly `feature_id`, `name_segments`, `reason_key` and either `ring` or polygon
`geometry`, never both. The browser validates the closed geometry using exact
BigInt sign arithmetic over the input doubles for orientation and passes all
rings and parts to its renderer; invalid geometry is refused, never
projected onto a simpler shape. The server sends each part of a multipart
rail line as a separate line feature in source order.
The LineString renderer uses the existing
outline-width token as its minimum pixel width. DAT-146 is unchanged: its
single outer ring and no-hole limit governs drawn areas, not source layers.

ASSUMPTION (L-1060 asks for documented bounds without specifying values): the
limits above bound each source feature's transport; they never authorize
truncation or reduction. A source exceeding a limit is refused whole.


FDI `announced` references retain the stored year, month or day precision;
the reader never supplies a missing month or day (DAT-155). The gatherer credit
copies the registered source `attribution` text, which preserves its original
data credit, rather than substituting the publishing organisation.

S3-T12 fix5 completes the S3-T22 producer/renderer binding for announcements
with a source year (FE-116, FE-139); the undated project of OI-564 has
its exception below.
Every ordinary feature carries its verified record `source_id`. A
`pub_place_fsq.source_release` is copied as a `calendar_date` reference in that
source's `sourceRelease` metadata; a missing/invalid date or conflicting dates
for one source refuses the response. Source metadata survives subsequent facts.

The FDI reader copies every section **7.3 Columns** field already projected by
`layer_fdi_projects`. The closed `field_segments` map holds the text and
identifier fields, including all additional page columns of DAT-142; null
fields remain unstated. Digit-bearing fields reference verified `fdi_field`
facts in `published_text`; no browser splitting or numeral extraction occurs.
Dates keep their source precision. Capex, jobs and the two source coordinates
have separate `capex_fact_id`, `jobs_fact_id`, `lon_fact_id` and `lat_fact_id`
bindings: metrics `fdi_capex`, `fdi_jobs` and `fdi_location`, with the existing
`usd_million` unit and the added numeric units `announced_jobs` (fractional
published jobs, never an integer `count`) and `decimal_degree` (the source's
longitude or latitude, without conversion). These units require Public,
Observed, `not_applicable` metadata; capex and jobs require `fdi_estimates`.
The `field` identity qualifier keeps longitude, latitude and individual text
fields distinct. These are transport units for existing columns, not new source
attributes. Digit-only reference strings retain their string type through JSON
validation. The four filters carry source category keys and typed label
segments; every reference resolves through the Fact registry before display.

The fixed `layer_fdi_gazetteer` read binds the published `place_key` to the
released gazetteer point. Its successful keys enter `gazetteer_points`, never
keys inferred from location text. Source coordinates are preserved when given;
a reviewed gazetteer binding supplies geometry otherwise. A direct source point
is eligible without a gazetteer key only when its coordinates equal the two
verified `fdi_location` facts. This is an acceptance check, not a displayed
calculation. A project without supported placement remains listed. No address
or coordinate is invented. The landmarks layer displays only gazetteer rows of kind `landmark`, and calls `layer_fdi_gazetteer` and `layer_fdi_projects` for identity reservation only.

When both `announced` and `project_year` are null, the reader sends `year: ""`
with no announcement, project year or period filter key. The project appears
under the usual placement rules. Its card and list row say "The source gives
no year" in place of a year chip. This is the only exception to the year
requirement of FE-116. No year is inferred. Choosing a period hides the row.
The browser still refuses a missing or hidden year, an empty year alongside
`announced` or a `project_year` field, and a legend count without a year
(`fdi_year_missing`).

### Fixed building artefact reads (S3-P1b D0; implementation owed by B3a)

Proposed decision 0088 item 7 reserves
`eii_product.api.building_heights.read_aggregates` and
`eii_product.api.building_heights.read_building`. They read only selected,
hash-verified release artefacts, retain the exact decimal Fact channel and
validate building geography and release binding through `Fact.model_validate`.
These names are contracts, not claims of implemented readers.
