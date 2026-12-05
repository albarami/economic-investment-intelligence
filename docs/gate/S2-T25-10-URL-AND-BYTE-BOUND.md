# S2-T25 box 10 — URL and byte bound

| Field | Record |
|---|---|
| Status | Partial evidence; box unticked; OI-309 CARRIED |
| Date | 2026-12-04 |
| Base | `46aebfd88caab7b291472c585f534213e0c05174` |
| Builder persona | Senior data-provenance engineer |
| Strict self-review persona | Principal auditor; independent maker review remains with the lead |
| Scope | TASKS.md, **S2-T25 — Gravity and finished Atlas downloads**, amendment box 10; decision 0064 item 22 |

## Gravity

Source: `custodian/publicdata/gravity.yaml`, header comment, `reviewed_urls`, `archive_bytes`, `first_read_url`, `first_read_bytes`, `first_read_sha256`, `confirmed` and `bound_origin`; and the lead's publisher-metadata exhibit of 2026-12-04, S2-T25 #10 (a). Publisher attribution in the configuration: CEPII, Gravity, version 202211, Etalab 2.0; publisher page read 2026-11-21, lead first read 2026-11-29. Module names below are relative to `eii_custodian.publicdata`.

| URL | What is read | Exhibit status; Content-Length; SHA-256 | Configuration bound in bytes | Equals publisher Content-Length? | Enforcing function | Over-bound refusing test and case |
|---|---|---|---|---|---|---|
| https://www.cepii.fr/CEPII/en/bdd_modele/bdd_modele_item.asp?id=8 | Page | Not supplied by exhibit; configured `page_sha256` is `7d9a401b1714f633fecc8bf35b66bb81f9bd1ade15ee3d5ea8d1747cf87da6e6` | `archive_bytes[1]`: 206707748 maximum for metadata | Not established: no page Content-Length in exhibit | `gravity.fetch._metadata` → `fetch.bounded.read_metadata`; `gravity.fetch.fetch_gravity` verifies page hash | `custodian/tests/test_gravity_atlas_metadata.py::test_metadata_acquisition_bound` (`source=gravity`, `phase=page`, `case=overflow` and `continuing`) |
| https://www.cepii.fr/DATA_DOWNLOAD/gravity/data/Gravity_csv_V202211.zip | Archive | 200; 206707748; `7ffea0510a536587f2f9295bbafef4a312a36b366acc256eb6d9770fe35e44b1` | `archive_bytes`: [206707748, 206707748]; `first_read_bytes`: 206707748 | Yes, both endpoints and first-read size | `gravity.fetch._download` → `fetch.bounded.stream_download`; `gravity.first_read.first_read_gravity` uses exact `first_read_bytes` | `custodian/tests/test_gravity_first_read.py::test_exact_stream_bound` (`delta=1`); `custodian/tests/test_gravity_atlas_guards.py::test_numeric_edges` (`source=gravity`, `grain=0`, `bound=archive`, `edge=above`) |
| https://www.cepii.fr/DATA_DOWNLOAD/gravity/doc/Gravity_documentation.pdf | Documentation | 200; 276192; `98af30f5d5a76a1cf2aca7fd6c796e69d88314df35caf5095337de7ae0c20b53` | No PDF-specific bound in this configuration; if passed as reviewed terms to `_metadata`, the shared maximum is `archive_bytes[1]`: 206707748 | Shared maximum does not equal PDF Content-Length; no exact PDF bound | `gravity.fetch._entry_check` reviews a nonempty terms URL; `gravity.fetch.fetch_gravity` passes it to `_metadata` → `fetch.bounded.read_metadata` | Shared terms path only: `custodian/tests/test_gravity_atlas_metadata.py::test_metadata_acquisition_bound` (`source=gravity`, `phase=terms`, `case=overflow` and `continuing`); no PDF-specific test asserted |

The exhibit reports bytes received equal to Content-Length for both files: archive request start `2026-11-29T08:27:24.207+03:00`, PDF request start `2026-11-29T15:35:15.120+03:00`. Its later HEAD readings report status 200 and Content-Length 206707748 at `2026-12-04T01:57:24+0300` for the archive, and status 200 and Content-Length 276192 at `2026-12-04T01:57:25+0300` for the PDF. Last-Modified is respectively `Mon, 15 Apr 2024 10:17:14 GMT` and `Mon, 15 Apr 2024 10:17:15 GMT`. The receipts did not record Last-Modified; those values come from the later HEAD readings. The archive receipt records `expected_bytes` 206707748; the PDF receipt has no `expected_bytes`.

The documentation URL's membership in `reviewed_urls` does not itself cause a read. The named fetch function reads the configured page, a nonempty registry terms URL, and the archive; it has no separate PDF acquisition step. Its generic metadata ceiling is not a publisher-derived PDF size pin. The PDF's identity and reported read are supported by the exhibit and the configuration's documentation attribution, not by a claimed PDF-specific guard.

`gravity.config.Config.from_mapping` loads `archive_bytes` through `bounds` and types `first_read_bytes` as an integer. `gravity.first_read.first_read_gravity` is pending-only and uses exact first-read size; confirmed configuration uses `gravity.fetch.fetch_gravity`, whose entry gates require confirmation and non-pending bound origin. The latter checks `first_read_sha256` before parsing. Additional archive-size refusal evidence: `custodian/tests/test_gravity.py::test_gravity_archive_and_bound_plants`, the `high` configuration with `archive_bytes=[1, 2]`, expects `archive_bytes`. These are invented-response controls, not live acquisition evidence.

## Atlas of complexity

Source: `custodian/publicdata/atlas.yaml`, header comment and `first_read_files`. Publisher bytes and MD5 below are recorded from the lead's publisher metadata reading of 2026-11-29. They are distinct from the per-file `observed_sha256`, retrieval date and header, which describe held-copy observations. Attribution: Harvard Growth Lab, Atlas of Economic Complexity; Dataverse files CC0 1.0, publisher page and Dataverse API read 2026-11-21. Dataset identities and licences are in `first_read_datasets`.

| URL | Publisher bytes | Publisher MD5 | Enforcement and refusing tests |
|---|---|---|---|
| https://dataverse.harvard.edu/api/access/datafile/13685115 | 1014979406 | `1a4d55307e5b30bbdcfade17a24f680c` | `atlas.first_read.first_read_atlas`, `atlas.first_read._inventory`; shared refusing cases below |
| https://dataverse.harvard.edu/api/access/datafile/13685106 | 1940426282 | `20af51028928e4797a10a408019d81a4` | `atlas.first_read.first_read_atlas`, `atlas.first_read._inventory`; shared refusing cases below |
| https://dataverse.harvard.edu/api/access/datafile/13685108 | 4637596778 | `8dfb0c1877dd1de2923ed1644507379d` | `atlas.first_read.first_read_atlas`, `atlas.first_read._inventory`; shared refusing cases below |
| https://dataverse.harvard.edu/api/access/datafile/13685120 | 5595000168 | `6addcac41be6dd5ad62682a443347b13` | `atlas.first_read.first_read_atlas`, `atlas.first_read._inventory`; shared refusing cases below |
| https://dataverse.harvard.edu/api/access/datafile/13685118 | 2855413820 | `5ebf020c25720532232354d81e34a7fe` | `atlas.first_read.first_read_atlas`, `atlas.first_read._inventory`; shared refusing cases below |
| https://dataverse.harvard.edu/api/access/datafile/13685113 | 3257 | `8416d43f7cc94b583750554d8d3515d6` | `atlas.first_read.first_read_atlas`, `atlas.first_read._inventory`; shared refusing cases below |
| https://dataverse.harvard.edu/api/access/datafile/13809180 | 9677 | `9cc1c0eb7624f2a32d55b6dec1b6b21a` | `atlas.first_read.first_read_atlas`, `atlas.first_read._inventory`; shared refusing cases below |
| https://dataverse.harvard.edu/api/access/datafile/13438093 | 837108 | `c4a7dc2bbb9f6711b99bd983dc610d79` | `atlas.first_read.first_read_atlas`, `atlas.first_read._inventory`; shared refusing cases below |
| https://dataverse.harvard.edu/api/access/datafile/13438091 | 2917 | `1314bdc67b7d85d1fe82f61eaeef132b` | `atlas.first_read.first_read_atlas`, `atlas.first_read._inventory`; shared refusing cases below |

For every row, `atlas.first_read.first_read_atlas` supplies `(expected.bytes, expected.bytes)` to `fetch.bounded.stream_download`; `atlas.first_read.measure_file` calls `_inventory`, which verifies exact byte size and MD5 and refuses `first_read_inventory`. Shared refusing tests in `custodian/tests/test_atlas_first_read.py`: `test_bad_inventory_and_header` (`change=short` and `long`, reason `archive_bytes`; `change=md5`, reason `first_read_inventory`), `test_offline_inventory_stops_at_one_over`, and `test_inventory_byte_count_alone` (direct inventory size refusal). These invented fixtures exercise the generic per-file path, not a separate live test for each listed URL.

Today `confirmed: false`, `bound_origin: pending` and both `downloads[].archive_bytes: [0, 0]` remain in `atlas.yaml`. `atlas.fetch.fetch_atlas` first refuses `atlas_metadata_unconfirmed`; it does not fetch with those zero bounds. Its next bound-origin gate would refuse `bounds_unconfirmed`. If activated with reviewed configuration, its download loop supplies each `download.archive_bytes` to `fetch.bounded.stream_download`; `_metadata` uses the greatest configured archive maximum. Existing archive-parser controls are `custodian/tests/test_gravity_atlas_guards.py::test_numeric_edges` (`source=atlas`, `grain=0` and `1`, `bound=archive`, `edge=above`); archive-reader controls are `test_atlas_each_archive_reader` in that file (`grain=0` and `1`, `case=bytes`, reason `archive_bytes`). They do not activate the pending CSV identities.

The Atlas activation contract is the subject of proposed decision 0152, **Atlas finished files read as the publisher's plain CSV files**, which is not on main. No further content of that proposal is asserted here.

## Live build

`gravity.yaml`'s header and attribution record the lead first read of 2026-11-29, first-read record SHA-256 `cd5757fcd0c797837680bc0ec8a0421d1f8fd8a9beb4784070be64ff344aec2f` and the documentation hash. Its confirmed configuration pins the archive URL, byte bound and observed archive hash. The lead's publisher-metadata exhibit of 2026-12-04, S2-T25 #10 (a), reports successful archive and documentation transfers. Together these establish the recorded live Gravity read, without claiming an independently inspected completed build or release. Document 04, **Gravity pending identity and coverage (S2-T25)**, records the activated registry row and measured first read.

Atlas's tracked `first_read_files` record held-copy observations dated 2026-11-29, and document 04, **Atlas pending identity and coverage (S2-T25)**, distinguishes the pending-only first read from publishing: no manifest, table or selection is published by that stage. `atlas.fetch.fetch_atlas` still refuses unconfirmed metadata. These records do not establish that the ordinary live build has read and published Atlas under a confirmed activation contract. No cache or receipt was inspected here, and no network request was made.

## Result

- **Gravity — MET** for the source URL, publisher-derived archive byte bound and recorded live first read: the exhibit's archive Content-Length equals both configured archive endpoints and `first_read_bytes`; the configuration header/attribution and exhibit record the read. No missing item for that scoped half. The page has no exhibited Content-Length and the documentation PDF has no separate exact bound; their metadata-path limits and evidence limits are explicit above. This is not confirmation of a completed release build.
- **Atlas — NOT MET**: publisher bytes and MD5 are recorded for the first-read files, but confirmation/activation and the ordinary live build read remain missing; `confirmed` is false, `bound_origin` pending and download archive bounds remain [0, 0].
- **Box 10 stays unticked** because the Atlas half is not met. OI-309 stays CARRIED; this record closes neither the box nor the open item.

## Tests run

- `uv run --locked python -m pytest custodian/tests/test_gravity_atlas_metadata.py custodian/tests/test_gravity_atlas_guards.py custodian/tests/test_gravity.py custodian/tests/test_gravity_first_read.py custodian/tests/test_atlas_first_read.py -p no:cacheprovider -q` — exit 0; `605 passed, 1 warning in 84.00s (0:01:24)`. Warning: the duplicate-name fixture in `test_inventory[duplicate]` emits the standard ZIP duplicate-name warning.
- `python3 scripts/check_docs.py` — exit 0; `checked 1491 text files, 195 Markdown files: OK`.
- `python3 scripts/check_tree.py` — exit 0; `checked 8 rules: OK`.

The documentation and tree checks were run after adding this record and the OI-309 UPDATE; their final repeat after replacing this results placeholder is recorded in the return.

Records only: no guard or test is added or changed, so red-first does not apply. Existing tests are verification of retained behaviour, not new behaviour or coverage-only tests introduced by this task.

## Correction (2026-12-05)

- **Gravity — MET**, under **Result**, refers to the lead's first read of 2026-11-29 only, the read recorded in `gravity.yaml`'s header and in the exhibit; it is not a read by the ordinary build.
- The ordinary build refused Gravity at its page: `fetch.transport.open_https` refused the reviewed page URL, which carries a query string, as `blocked_host`, and assembly then stopped with `assembly_fetch_refused`. It keeps refusing on main until the reviewed-page bridge for the Gravity page in `open_https` (candidate `d3a60c2496a749223aae4f50b8039d43b6871453`, base `162c3e19aceb590d812b19ec616a6b81ca1607b8`) merges. Its tests are in `scripts/tests/test_build_public_gravity_transport.py`.
- **Live build** and **Result** stand as corrected here. Box 10 stays unticked, and OI-309 stays CARRIED.
