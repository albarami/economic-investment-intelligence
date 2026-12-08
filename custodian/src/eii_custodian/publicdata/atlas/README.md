# Atlas finished-file source

S2-T25 implements `eii_custodian.publicdata.atlas.parse.parse_files@v1`.
S2-P18 records dated publisher readings in
`custodian/publicdata/review/trade_publisher_readings.yaml`, linked by the registry.
The current download page and legacy index have different classification/history
statements; neither establishes a selected file vintage or native measure mapping.
The dataset page and legacy index hosts remain outside PUB-03; a page reading
never admits a fetch host.
The publisher byte sizes, MD5 values, reviewed URLs and observed SHA-256
identities are copied from the committed first-read inventory into seven
plain-file downloads. A rounded MB label is not an exact byte bound.
`confirmed: true` records the header, column mappings and withheld columns of
each download, the Qatar key and the HS revision (records round of 2026-12-05).
The registry row is activated under decision 0064 item 22, and
`publisher_mapping` stays `pending`; the lead's ordinary live read is still to come. Pending terms alone refuse nothing under
decision 0059.

Under accepted decision 0152 option A items 1 to 6, each entry names one CSV
file. One serves the country-product grain, four form the partner-grain union,
and the shared country and product dictionaries serve both grains. Each grain
keeps separate dictionary release tables. A rebuild kind or
`finished_only: false` is refused. No concordance is inferred.

`byte_bound_origin: source_evidence` identifies exact publisher bytes.
`row_bound_origin` admits `pending`, `assumption` and `lead_counted`, never
`source_evidence`. Only the lead counts verified bytes after size and MD5
checks. A `lead_counted` bound is an equal-endpoint inclusive pair with the
file's observed SHA-256 and an ISO count date, never a publisher row count.
The grain bounds sum their data files; `raw_rows` sums both grains, excluding
dictionaries. Counted rows never populate registry row-count bounds. The
committed configuration records the lead's counts of 2026-12-04 for all seven
files as `lead_counted`.

The reading of 2026-12-05 in `trade_publisher_readings.yaml` gives
`source_version` 18 (the Dataverse version of the trade dataset), the period
1995 to 2023 (the publisher's stated time period covered) and the integer type
of `export_value` and `import_value`. The held grain files also carry year
2024, so `year_selection` is `narrower`. The committed measures allow 12 total
digits, no fractional digit, a sign and no missing token: Observed on the
verified held files, not publisher statements. `global_market_share` stays
withheld (decision 0150).

ASSUMPTION from invented fixtures, pending the lead: the finished measure
allows 12 total digits and 6 fractional digits and may be signed. A declared
missing token becomes null. A written zero stays present. Qatar selection keeps
a country-product row for the configured key and both directions of a
country-partner-product row, after every row has been validated. A narrower
year selection records the excluded coverage.

Acquisition reuses the first-read bounded stream and redirect validation:
the normal build reads each Atlas file through one reviewed hop to the
configured storage host, bounded at the reader, with no signed address kept,
or a direct answer from the reviewed URL's own host. Each staged file keeps
its reviewed name. The connection is opened only in `fetch/transport.py` through
`open_checked_stream`; `atlas/storage_stream.py` supplies the redirect and bounded
response policies.
Received bytes must equal the publisher size exactly, and their MD5 must match
the publisher checksum. The observed SHA-256 must match the held-copy identity.
ZIP local-file, empty-archive and spanned signatures refuse before CSV parsing,
regardless of name or media type. Every row is validated before selection;
per-file, per-grain union and total row bounds are checked.
The exact duplicate trade-key check uses temporary disk-backed bucket files, removed on success and on refusal.

Completion is published last in the caller's uncommitted `atlas_complexity`
cache. Each file is published as `<observed SHA-256>.csv`; the `files` manifest
map records its observed SHA-256, publisher MD5 and bytes, reviewed URL and final
host. The country-product file supplies the primary receipt; every other file
gets its own acquisition receipt. Registration or a paid tier fetches nothing.

An interrupted write leaves the previous complete manifest readable. Metadata
and terms acquisition reads at most the largest configured publisher file size
plus one byte, then refuses overflow. Upstream exception context is suppressed
at conversion. `contracts.read_selected` rechecks the selected manifest, each
file's stored and observed hashes, exact size, MD5, reviewed URL and final host,
then reconstructs the receipt and reparses every file and output. Every release
row's `member_sha256` names the observed plain-file hash supplying that row,
including dictionary rows. It is never a publisher SHA-256.

The pending-only first-read stage admits the reviewed Dataverse file identities
(address, publisher-declared byte count and MD5) without reading the page.
It accepts at most one HTTPS redirect to `dvn-cloud-iqss.s3.amazonaws.com`,
without a user part or port, and records only the final host. Every file is
measured offline as plain CSV; all files must pass before any are kept through
the ordinary snapshot helper, with acquisition receipts and one first-read
record. Held bytes are freshly hashed before reuse. This stage publishes no
manifest, table or selection and confirms no parser mapping or release coverage.

Each download binds an exact ordered header to closed schema targets through
`columns`; every other header name is explicitly listed in `withheld` (absent
means empty), with no overlap, duplicate or unnamed column. The parser checks
the full row width and emits bound columns only. The configured withheld
`level_column` is read only to check product levels and never emitted. A required `hs_revision` comes
from the configuration when no column binds it; a bound revision retains its
existing row check. Country keys use the same representation in dictionary and
grain bindings, and measures bind only when configured with their unit and
decimal limits. Confirmation remains a separate lead records step.
