# S2-T25 criterion 6 — cells record for the five open cells

| | |
|---|---|
| Status | Records only; read by the train confirmation reader of another maker in the same pull request; ticks nothing by itself |
| Date | 2026-12-04 |
| Owner | lead |
| Purpose | Record the five cells that [the field comparison for Gravity and the Atlas](S2-T25-6-FIELD-COMPARISON.md), **Result**, left open: each one either closes on a publisher sentence or is recorded as not stated on the publisher's public page, with the retained reading, its date and its hash, and no inferred value |
| Basis | The observer's decision for the owner of 2026-12-04, 16:47 Qatar, on S2-T25 box 6, made under the owner's delegation of 2026-12-02 (widened 2026-12-04): YES to all four cells put to it, and cell 5 decided by the selected file's version. This is the same explicit-unknown principle that the owner approved at 14:20 for S2-T24 box 4 and S2-T26 box 5, and that the narrowing record of S2-T23 criterion 4 (`docs/gate/S2-T23-4-NARROWING.md`, train S2-71) uses |
| Box | TASKS.md, **S2-T25 — Gravity and finished Atlas downloads**, criterion 6: "HS revision, country keys, units and missing coverage recorded without inferred detail" |
| Read first | [the field comparison for Gravity and the Atlas](S2-T25-6-FIELD-COMPARISON.md), **2. Field comparison**, **Inferred detail found** and **Result** |

## Readings used

Only these readings are used. Each one is either a retained page of
`custodian/publicdata/review/trade_publisher_readings.yaml` or a publisher
page that the lead read again on 2026-12-04. The lead holds the re-read bodies
outside the repository. No body was reopened for this record, and no network
request was made for it.

| Reading | Publisher and page | Read on | Body SHA-256 |
|---|---|---|---|
| R1, page `gravity_documentation` | CEPII, `https://www.cepii.fr/DATA_DOWNLOAD/gravity/doc/Gravity_documentation.pdf` | 2026-11-29; read again 2026-12-04, same bytes | `98af30f5d5a76a1cf2aca7fd6c796e69d88314df35caf5095337de7ae0c20b53` |
| R2, page `gravity` | CEPII, Gravity landing page `https://www.cepii.fr/CEPII/en/bdd_modele/bdd_modele_item.asp?id=8` | 2026-11-21; read again 2026-12-04, same bytes | `7d9a401b1714f633fecc8bf35b66bb81f9bd1ade15ee3d5ea8d1747cf87da6e6` |
| R3 | CEPII, BACI page `https://www.cepii.fr/CEPII/en/bdd_modele/bdd_modele_item.asp?id=37`, one link from R2 | 2026-12-04 | `0689cf69a963eb0ca6ef05731482b04898bcef215a90127edeb2a78ff4990c60` |
| R4, page `atlas_hs92_dictionary` | Harvard Growth Lab, the HS92 data dictionary of dataset `doi:10.7910/DVN/T4CHWJ` | 2026-11-29; read again 2026-12-04, same bytes | `c8cbf90b676b3f9417d265751dde6f8e8c7f698f56ca521f038e5ebd91a331a1` |
| R5, page `atlas` | Harvard Growth Lab, `https://atlas.hks.harvard.edu/data-downloads` | 2026-11-21; read again 2026-12-04, same bytes | `c880b9e92765c8d5fe42c776da6fe29a2ba6b840ffa5df78e660f60c84fb2b5b` |
| R6, page `atlas_faq` | Harvard Growth Lab, `https://atlas.hks.harvard.edu/faq` | 2026-11-20; read again 2026-12-04, same bytes | `e2acf8498c8d410f786ac0b3cbacfb8f110bb82c6389070553f52d7b0716fcf0` |

The lead also read on 2026-12-04, for cells 4 and 5, the Atlas glossary and
trade-data methodology pages, the dataset metadata of `doi:10.7910/DVN/T4CHWJ`,
the API documentation that R5 links to, and the descriptions of the site's own
download tables. None of them states a value that this record leaves open.

## The five cells

| # | Cell | Recorded value | Evidence |
|---|---|---|---|
| 1 | Gravity, HS revision | Not stated on the publisher's public page. | R1, section 8.3, names HS only as the nomenclature of BACI ("The product nomenclature is the Harmonized System (henceforth HS).") and names the first revision of SITC for the Comtrade flows. R3 lists BACI by HS revision, but does not say which BACI revision or version the Gravity flows use. R2 has no HS sentence. No revision is inferred. |
| 2 | Gravity, country key | Closes on the publisher's sentence. R1, section 1 (printed page 4): "becomes country_id_o when referring to the origin and country_id_d when referring to the destination". R1, section 1 (printed page 3), gives the same rule for every variable name: "the name ends with _o when the information refers to the origin country, and with _d when it refers to the destination country". | The publisher states the origin and destination role of each key column. `country_code`, `origin_code` and `destination_code` are the application's own column names in document 03. They rename the publisher's columns and state nothing about the publisher. |
| 3 | Gravity, missing coverage (the token of a missing cell) | Not stated on the publisher's public page. | R1 states the rule: "when either the destination or the origin country do not exist, variables are set to missing, and dummy variables allow to easily identify these observations." It names no token or representation for a missing cell. Its format paragraph names only the three file formats and the numeric coding of categorical variables. R2 names none either. No token is inferred. |
| 4 | Atlas, role of `country_id` | Not stated on the publisher's public page. | R4 gives `country_id` its scheme ("Augmented version of UN M49 codes.") and says the partner keys name the same countries ("Values correspond to identical countries as country ID field."). R5 and R6 say the released values "combine exporter and importer reports into a single estimated trade value". No sentence gives `country_id` a reporter, exporter or importer role, and none is inferred. `reporter_code` and `partner_code` are the application's own column names in document 03. |
| 5 | Atlas, units by dataset version | Current USD for version 18 of `doi:10.7910/DVN/T4CHWJ` (R4: "Export value in current USD" and "Import value in current USD"). Not stated on the publisher's public page for any other version. | The decision closes this cell on the held sentence only if the selected file is version 18 alone. No file is selected: `atlas.yaml` keeps `source_version` empty and pending until the decision 0064 item 22 confirmation (OI-309), and the Atlas README says that no reading establishes a selected file vintage. So the cell is recorded as an explicit unknown for every version other than 18. R5 and R6 state how the Atlas adjusts its constant-dollar values, but give no mapping by dataset version. No unit is stated for `global_market_share`; it stays withheld under decision 0150. |

## What the box then records

With these five cells, every cell of criterion 6 is a publisher sentence, an
observation already recorded, or an explicit unknown with its reading:

- Gravity units and the Atlas HS revision stay as the field comparison records them: publisher words and Observed.
- Atlas missing coverage stays recorded as not stated.
- The five cells above are as recorded in this file.

The strings that the field comparison lists under **Inferred detail found**
are not the record of any cell. These are the `not_applicable` value of
`gravity.yaml` key `hs_revision`, the column maps to document 03's names, and
the `value_unit` clause "vintage-specific current/constant mapping pending".
Each cell's record is the value in this file. No inferred value is added.

Consequences that stay in force:

- `gravity.yaml`, `atlas.yaml`, the readings file, the registry and every test stay unchanged. Atlas stays inactive (`confirmed: false`, `measures` empty), and `global_market_share` stays withheld.
- The decision 0064 item 22 confirmation of the Atlas version stays open (OI-309). When a version is selected, cell 5 is read again for that version.
- A later publisher statement of any cell recorded as not stated reopens that cell.
- No live fetch, key, `build-public` or release build ran for this record.
