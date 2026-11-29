# Gravity separate-series source

S2-T25 implements `eii_custodian.publicdata.gravity.parse.parse_archive@v1`.
The lead's page reading records visitor access, version 202211 and Etalab 2.0
in `gravity.yaml`; country keys, units and technical coverage remain pending.
`confirmed: false` and `bound_origin: pending` prevent publishing requests.

`first_read.first_read_gravity` admits only the pending state, the reviewed
archive address and exact first-read byte count, with the reviewed page hash
and registry identity. It checks the page, streams once within that exact byte
count, and measures every ZIP member offline with expanded-size and checksum
verification. CSV measurements preserve headers, row and cell counts, written
decimal digit extents, bounded distinct-value listings, target-code counts and
year ranges. It keeps three content objects: the archive, its native acquisition
receipt and the measurement record, each through the existing snapshot helper
with its dated files, index, compatibility links and check events. No manifest,
table or selection is published, and no metadata is confirmed.
The return value carries the measurement record and its content digest.

A repeated first read verifies the held bytes and receipt before reuse. Later,
separately reviewed configuration may name `first_read_sha256`; the publishing
path reuses those freshly hashed bytes without an archive request and preserves
their acquisition time. A downloaded archive with another hash refuses before
parsing; corrupt held bytes refuse instead of triggering a second download.

`gravity.yaml` is closed. Pending empty metadata and zero bounds are
placeholders, never source facts. Activation requires reviewed URLs, a page
hash, one country member, one bilateral member, source version, attribution
and an evidence reference. Every bound is inclusive. A missing bound fails
closed-schema validation.

ASSUMPTION from invented fixtures, pending the lead: distance allows 9 total
digits and 3 fractional digits; each GDP measure allows 16 total digits and 4
fractional digits. Measures are unsigned fixed-point ASCII. A declared missing
token becomes null. A written zero stays present. Flags are only the configured
tokens `0` and `1`. No HS revision is inferred. Qatar origin or destination
rows are kept after every row, including excluded rows, has been validated.
Missing partners are recorded and are not zeros.

Completion is published last in the caller's uncommitted `cepii_gravity` cache.
`contracts.read_selected` requires an explicit digest. Registration or a paid
tier fetches nothing.

Review repairs (S2-T25): the declared final period must be present even for a
narrower selection; other years remain in excluded coverage. Metadata and terms
acquisition reads at most the configured archive upper bound plus one byte,
then refuses overflow. Upstream exception context is suppressed at conversion.
The manifest records the actual final host; the reader checks that host against
this source's reviewed addresses and reconstructs the receipt with it.
The manifest's `archive_host` binds the final host independently of the receipt;
the registry continues to bind the initial address to its initial host.
