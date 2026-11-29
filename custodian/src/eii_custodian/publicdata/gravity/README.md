# Gravity separate-series source

S2-T25 implements `eii_custodian.publicdata.gravity.parse.parse_archive@v1`.
The lead's page reading records visitor access, version 202211 and Etalab 2.0
in `gravity.yaml`. The first read of 2026-11-29 measured archive identity,
full member headers and coverage; exact counts are in the registry row and
configuration, now `confirmed: true` with `bound_origin: source_evidence`.
The publisher documentation supplies units and column meanings:
`Gravity_documentation.pdf`, SHA-256 98af30f5d5a76a1cf2aca7fd6c796e69d88314df35caf5095337de7ae0c20b53.
The configuration records the first-read record and archive digests.
Publisher country mapping stays pending.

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

Measured distance limits are 5 total digits and 0 fractional digits, in km;
each GDP measure allows 14 total digits and 3 fractional digits, in current
thousands of US dollars. GDP declares a non-negative exponent form, expanded
exactly and counted per measure before shared digit checks. Negative exponents
fail. The empty field is the declared missing token and becomes null; a written
zero stays present. Flags are configured tokens `0` and `1`, or declared missing.
Country keys admit widths of three and five characters. Inventory-only members
are hashed and sized without CSV parsing; their pinned checksums fix their
recorded row counts. No HS revision is inferred. Qatar origin or destination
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
