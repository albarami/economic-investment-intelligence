# S2-T23 criterion 1 — retained Comtrade metadata evidence index

Records narrowing, 2026-12-03; independent review pending. Base:
`7945b16bd71751cc909b9be4494148d9eab1e4d3`. No criterion is closed here.
Builder persona: principal public-data provenance engineer. Required independent
reader persona: strict evidence and criterion reviewer from another maker.

## Scope and requirement anchors

The requirement is [TASKS.md](../../TASKS.md), **S2-T23 — Comtrade registry and
free-plan fetch**, criterion 1. Its implementation-plan counterpart is
[document 14](../14_IMPLEMENTATION_PLAN.md), **10. slice S2 — Public pack, frame, spine, places and investment sources**,
S2-T23. Source admission is [document 04](../04_PUBLIC_DATA_PACK.md),
**2.3 Trade and benchmark source plan — decision 0040**; the later retained
readings are **Publisher metadata readings (S2-P18)** and **Comtrade first-read
source host (S2-T23)**. The source-chain contract is [document 03](../03_DATA_CONTRACTS.md),
DAT-85 and the `source_registry` row; the trade table is `pub_comtrade_trade`.
The downstream boundary is document 03, **S2-T26 offline benchmark contract**,
and [document 07](../07_ECONOMIC_METHODS.md), **Public trade and benchmark method
inputs — decision 0040**. Requirements use these stable anchors; line locators
below identify the observed repository evidence at the base, not requirement authority.

## Reading key

`R` means established by a retained named repository record, only to the extent
stated. It does not mean the underlying external bytes were reopened. `T` means
technical contract or invented-fixture coverage only. `U` means unsupported by
the inspected retained records for the requested source/release claim.

Locator aliases (all repository-relative):

- `P`: `custodian/publicdata/review/trade_publisher_readings.yaml`, `un_comtrade` block.
- `F`: `custodian/publicdata/comtrade_first_read.yaml`.
- `R`: `custodian/publicdata/sources.yaml`, `un_comtrade` row.
- `C`: `custodian/src/eii_custodian/publicdata/comtrade/first_read.py`.
- `Y`: `custodian/src/eii_custodian/publicdata/comtrade/policy.py`.
- `T`: `custodian/tests/test_comtrade_first_read.py`.

## Clause-by-clause inventory

| Criterion field | Class and retained evidence | Limit / unsupported subfield |
|---|---|---|
| Publisher | R: `P:4-5` and `R:28787-28788` name UN Comtrade and United Nations Statistics Division. | Catalogue identity, not proof of a selected export or successful release. |
| Dataset/page | R: `P:7-78` names tools, API, keys, subscriptions, access and licence pages with per-page reading records; Swagger is an HTTP error. `F:3-8,12` records the first-read host, path, selectors and API evidence page. | The page addresses and the held-answer request identities are different objects. The planned dataset identity in document 04 **2.3 Trade and benchmark source plan — decision 0040**, `un_comtrade` row, does not activate a download. |
| Licence words | R: `P:57-70` retains the licence-agreement address, date, body digest and prohibition/transferability excerpts. `R:28789-28797,28801` records `not_stated`, `provider_terms`, the earlier terms excerpt/date and `commit_allowed: false`. | These are publisher terms, not an established open dataset licence. The earlier terms date and later metadata-page reading date are separate readings. No permission or change of basis is inferred. |
| Retrieval date | R: `P:9,19,29,38,50,59,73` dates the metadata readings. `F:15-98` dates each named held answer separately through `retrieved_utc` (for example `F:21` and `F:98`). | These are retained identities, not newly verified receipts. The first-read measurement time is a separate generated field (`C:416-420`). An ordinary selected-release retrieval chain is U. |
| Version | R: `P:2` identifies the review record as `trade-publisher-readings-v1`; `F:4` retains a request path containing `v1`. T: `Y:17-19` declares parser method/version and schema version. | U: confirmed publisher API/data version and selected `source_version`. Neither the review version, parser version nor path text establishes that publisher version; `P:127` still lists API version as unverified. |
| Hash | R: each page has its own body digest (`P:12,22,32,41,53,62,76`); `F:12-13` retains a later API evidence URL/digest; each named answer has its own byte length/digest (`F:19-20` through `F:96-97`). | The API-page digests in `P:22` and `F:13` differ and must stay attached to their separate records. An answer hash/byte length is an observed acquisition identity, never publisher metadata or a publisher byte bound. Underlying page bodies, held bodies and generated receipts were not read here. Selected-export/release hashes are U. |
| Schema | R: `F:10-11` retains top-level keys and total selectors. T: `C:224-268` requires the configured top keys, integer count equal to data length, empty error, nonempty uniform row keys and matching selectors; `C:271-305` measures item keys, field profiles and classification counts. `T:26,49-100,133-169` uses an invented row-key list and tests those profiles. | U: a reviewed complete native response mapping, classification revision, measure/unit pairs and decimal precision/scale for activation. `P:127` remains pending; `Y:136-156,173-213,627-656` defines a typed response/policy contract, not proof that a publisher supplied those fields. |
| Count bounds | R: `F:9` is the requested `record_cap`; answer `bytes` fields are exact retained answer identities. T: `C:235-242` checks count equality and refuses a response at or above that cap. `Y:581-594` validates inclusive policy row bounds. | U: selected count minimum/maximum and selected byte bounds (`P:127`; `R:28826-28829` remains null/empty). No row counts occur in the answer identity records. A requested cap is not a measured count or a confirmed tier limit; no observed answer size is promoted to a general byte bound. |
| Typed release contracts | R: document 03 `pub_comtrade_trade` grain/key row and typed-column row (`03_DATA_CONTRACTS.md:688,881`) define reporter/mirror dimensions, exact nullable measures, flags, source version and receipt hash. `R:28802-28825` names the table and columns. T: document 03 **S2-T26 offline benchmark contract** (`:2685-2704`) defines separate comparison inputs/reconciliation with selected/receipt hashes, native rows, mismatches and unknown causes. | Contract recorded; actual native-to-release bindings, selected export and successful ordinary release remain U. The downstream contract explicitly says no live selection is activated. Document 07 **Public trade and benchmark method inputs — decision 0040** requires compatible source coverage and lineage before method admission; it is not a measured method result. |

## Reconcile the dated status records

The prior-work card's merged subjects and full identities were checked in local
git history: `d66d742c3736168560278d717da257fdaa34aac5` is the slice S2 train
including trade (#82), and `01bbdd920072acb7b9cc7970e41bb3e7d9ef1d68` is the
S2-59 records train including S2-T23 criterion 2 (#230); both are ancestors of
the base. The configuration, pending-budget record and committed-file test named
by that card are retained at `F:3-98`, `P:121-130` and `T:330-353`.

TASKS.md **S2-T23**, **S2-P18 publisher-reading evidence**, leaves metadata and
quota evidence open. Its **S2 gate evidence, 2026-12-02** explicitly supersedes
only the older host-evidence status. Document 04 **Comtrade first-read source
host (S2-T23)** records direct answers from `comtradeapi.un.org` and no redirect;
its **Publisher metadata readings (S2-P18)** retains the historical Swagger 404
and points to that later host reading. Thus `P:122-124` and the later host
heading narrow the older host uncertainty; they do not remove `P:125-129`.

The subscription statements in `P:79-114` distinguish registered downloads,
daily API access, an unstated-tier per-call statement, keyed registration and
public preview access. Their per-call tier binding, reset and quota scope stay
unverified (`P:125-126`). The configured request cap (`F:9`) and selectors
(`F:4-8`) establish what was requested, not the missing budget binding.
Document 04 **2.3 Trade and benchmark source plan — decision 0040** contains
the planned budget rule; its later **Publisher metadata readings (S2-P18)**
and the pending record prevent treating that rule as confirmed publisher metadata.

The held first read is not a selected export. Document 04 **2.3 Trade and
benchmark source plan — decision 0040** expressly says it publishes no manifest,
table, selection, coverage file or ledger. `C:389-398` requires the pending
state before reading; `Y:297-330` refuses activation without a confirmed policy,
matching bounds, reset/scope and reviewed schema. `R:28793-28801,28826-28836`
retains empty fetch identity, disabled nightly fetch, no committed values,
unknown counts and unconfirmed policy. No ordinary live release follows from
the catalogue record, held acquisition identity or technical adapter.

## Tests read as evidence, not rerun

| Existing test | What its assertions cover | What it cannot establish |
|---|---|---|
| `test_committed_file` (`T:330-353`) | Loads committed config and registry, checks unconfirmed policy, retained answer count/byte identities and their sum, canonical request addresses and absence of a subscription-key query token. | Does not open held answer bodies, verify publisher metadata, measure real row counts, establish tier limits or produce a release. |
| `test_cap` (`T:237-251`) | Invented exact-cap response must refuse specifically as `first_read_truncation`. | Does not confirm the actual publisher's cap or completeness of a below-cap source answer. |
| `test_no_socket` (`T:194-197`) | Invented fixture execution succeeds while `socket.socket` raises if used. | Does not prove a live acquisition, real coverage or network behaviour of another path. |

These tests were inspected only. No fresh passing result, new plant or runtime
suite is claimed by this index.

## Remaining full-box evidence obligation

One obligation remains: retain and independently review a source-specific,
identity-bound metadata-to-selected-release evidence packet that supplies the
unsupported fields above. Its required input kinds are:

- LEAD-ONLY: held publisher page/API evidence bodies and their acquisition
  records, including the later API-page digest's date/identity; resolve publisher
  version, per-call tier binding, daily reset and quota scope without guessing.
- LEAD-ONLY: held answer bodies, verified receipts and generated first-read
  measurement record; verify actual row schema/types, counts, classifications
  and exact answer identities. Stop this part here: those inputs are outside
  this tracked repository and were not opened.
- LEAD-ONLY: reviewed owner selection and source-specific native mapping, with
  periods, partners, products, flow/frequency, revision, units, valuation,
  precision/scale, selected count/byte evidence and source version. `P:127-129`
  leaves these technical/selection matters pending under PO-S2-80.
- LEAD-ONLY: selected-export manifest, receipt/table bindings and ordinary-build
  evidence, or explicit retained absence/refusal for each missing stage. A held
  read cannot substitute for the selected or released stage. The live source
  chain and measured free-plan coverage remain open in TASKS.md **S2-T23**.

This obligation names missing evidence; it neither authorizes acquisition nor
changes activation. Full closure needs the packet and independent review, not
another parser, transport, host registry or comparator. The separate BACI
selection-completeness proposal and the Atlas/benchmark records lanes listed in
the supplied work inventory were not changed or duplicated.

## Verification boundary

Only this appended evidence note and an appended S2-T23 status line are in
scope. Earlier evidence, criterion ticks, refusals and inactive settings remain
as recorded. Checks and actual exits are in the task return. Independent review
is still pending; this note is not an approval.
