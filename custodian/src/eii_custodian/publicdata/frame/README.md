# Frame build status — S2-T02

`build_frame(cache, registry, review, output=None, build_date=None)` reads verified source pairs
without network access. Its result contains tables, receipts with method
`frame.v1`, inventories and named limitations. It is a partial frame build, not
a completed release. Fixtures contain invented values only.

Both public-build paths use `build_public_frame`, the required composition of
`build_frame` and the canonical building producer of S2-T20 (proposed decision
0077). It passes the same explicit selection mapping to both dependencies,
uses all returned municipality geometries and has no inventory-skip argument.
The frame-only geometry API above remains independent. Callers invalidate old
building artifacts before the attempt; inventory errors retain their own
`FAIL buildings` name. Heights then verifies the table's completion manifest
against the same pins before reading it. National live coverage is unconfirmed.

The four buildings STAC metadata registry rows inherit the same release's
`bldg_ovt` licence fields exactly, including its terms wording and date read.
`commit_allowed` remains false. Item addresses still require confirmation;
the licence record does not establish completeness.

Staged table validation translates a height-contract refusal to
`building_table_invalid`, retaining its name in the error detail and publishing
neither artifact. The table is replaced before its completion manifest. The
manifest's `optional_fields` counts only kept table rows;
`optional_fields_all_read` preserves counts over all source rows before spatial
and footprint exclusions. `optional_field_scope` describes both populations.

For nonzero in-box-outside-boundary counts the manifest defaults to
`pending_lead_review`. The lead may write the closed local record
`cache/review/building_boundary.json`: exactly `version` (integer one),
`source_chain_sha256` (SHA-256 of the building manifest's canonical
`source_chain`, using `building_inputs.dump`), `inside_box_outside_boundary`
(the producer's exact integer count), and `outcome` (`reviewed_no_land` or
`boundary_amendment_required`). A stale or malformed record refuses
`building_boundary_review`; an accepted outcome carries its relative path and
hash into the manifest. The second outcome requires a lead open item and a
boundary amendment; it never edits geometry. This review does not replace the
computed STAC and frame-box guards or determine their completeness flag.

The lead's structure-only note for ruling L-202, read on 2026-11-14, supplies the
raw schemas and join rules. `raw.py` reads the three named administrative
GeoJSON members inside the licensed `bnd_hdx` ZIP without extracting files.
It checks CRS84, properties, code structure and polygon types. Municipality,
zone and district geometry all come from that source under L-202 R1.

`layers.py` validates the closed attribute sets of the seven map layers. Their
geometry is never used: their cached exports state no coordinate system.
`joins.py` checks equal zone sets, derives the municipality codes through those
zones, and requires a consistent one-to-one municipality mapping. The two boundary sources
are joined by keys, never by names. District census rows first join the
map boundary layer by zone and district number; that layer joins licensed
districts by zone and English name. The district numberings are never compared.
For land prices, `map_districts` links two layers from the same GIS centre by
district number, with the English name confirming the match. Only a unique
number in the 2020 district layer can supply the licensed district key.
Unmatched name pairs are reported and excluded until a reviewed alias exists.
The committed `review/district_layer_aliases.csv` keeps the reviewed CSV header.
Under S2-T22, human-reviewed alias rows are written by the lead to
`review/district_layer_aliases.csv` inside the uncommitted public cache; no
source value without an open licence is committed. `district_aliases` reads
both paths through the same strict CSV reader. With no local alias file it
uses only the committed file, so a district needing an alias remains unmatched.
Under L-1027 (a), PO-S2-33 selects reporting: the public-data build's
`build-log.json` records only `present`, `absent` or `invalid` for that local
alias file and `local_expectations/PUB-71.json`, using their existing parsers.
It writes an initial report before the stages, retaining those statuses if a
stage raises. The initial report preserves the previous terms rows verbatim;
only a successful build replaces that baseline with its own terms rows. A
returned failure records its lines and statuses with the previous terms rows.
No local value or parser error text enters those statuses. Existing stage refusals and alias
matching remain in force; absence adds no failing check and creates no file.

When an output folder is supplied, the build writes the derived municipality
mapping to `municipality_names.csv` there for human review. It does so before
later frame checks, so a subsequent refusal does not hide the map that needs
review. The committed review mappings are not populated from fetched records.
The Greater Doha set remains the lead's assumption in its CSV; a name that does
not resolve through the reviewed municipality names refuses. This
selects the explicit set after the key-based join; it does not join the two
municipality sources by name.

The same build also writes the joined municipality codes and exact names to
`cache/frame_s2_t02/municipalities.json`; the public-series stage reads that
file back, never the review alias map, to code the licence rows of its run.

The district population field `POP2020` maps to the closed residents/persons
pair in `pub_census_district`, on its joined district, with receipt lineage.
All map attributes are inventoried. L-212 M1–M5 and the lead's service-description
note, read on 2026-11-14, now fix the zone measures. `measures.py` emits employees
from the sector total only after checking equality with the nine named occupation
counts, excluding `Other`, in every zone. Both layers must be present together,
have the same zones and the same null coverage. Household totals sum `Qatari` and
`Non_Qatari` only when both exist. Nulls emit no rows; zero remains a figure.
Receipt lineage stays source-specific, including the occupation receipt used by
the employment check. Sector and occupation breakdowns, the population aged above
15 and the labour-gathering counts stay unloaded with their reason and DAT-128
status `not_applicable` in the build report. Household split fields are separately
listed as undeclared. The registry currently declares no nationality split; no
split-schema extension is invented if a future registry declares one.

L-222 N1–N5 confirms `pop_muni.municipality` as English and `lbldy` as
Arabic. Both fields resolve through the committed `municipality_names.csv`
(PUB-27), using the shared lookup in `crosswalk.py`. Whitespace runs, including
non-breaking spaces, collapse to a plain space and end whitespace is dropped;
no other normalisation is applied. Conflicting normalised spellings or keys
outside the frame refuse the crosswalk load. Both names on a row must resolve
to the same key. Unmapped spellings fail with source, field and distinct count;
only `output/build_report.json` receives the spellings, when output is supplied.
No spelling is printed or added to the committed crosswalk by the builder.
Unknown indicator tokens remain inventoried and unloaded. The
`zone_population` row retains its confirmed publisher and licence but remains
skipped with `cache_fields_unconfirmed; adapter_unavailable`.
`census_hh_type_2020` is read into `pub_census_night_people`: one row for each
municipality, loaded census year and household type, unit `persons`, counted
on the census night. Years 2015 and 2020 are loaded; 2016 to 2019 and 2021 to
2023 are compared cell by cell with the earlier year before the two source
splits are summed, then named in the report as repeating an earlier year;
2014 is named as a year not explained by the source. `census_zone_hh` and
`census_zone_lab` give no table of people, reason `unit not stated`.
`est_census` has no skip reason and is read into `pub_census_national`.
`bnd_muni_2025` is read when its registry row is present and not skipped: each published polygon is checked against the licensed municipality of the same key, and the measured agreement is recorded on the frame report. `bnd_geob` is not read by the frame build.

There is one assembler: `build_frame` inspects verified raw source pairs and
calls `build_live_frame`. The old staged-only assembler is removed under L-212
M7. Integration fixtures use the same ZIP and map-layer envelopes as the real
build. Primitive geometry, crosswalk, census and gazetteer tests remain.

Showcase and flagship source points resolve when `source_id` and `record_ref`
are both filled and the places output names that point. An entry that is still
null stays pending S2-T06. Team-written Arabic remains pending native review
(PUB-32). The raw build reports those unresolved points rather than inventing
them. No geometry repair, tolerance, privacy parameter, new network fetcher or
command is introduced.

Library references recorded by the previous pass on 2026-11-14:
[h3-py API](https://uber.github.io/h3-py/api_verbose.html),
[h3-py changelog](https://uber.github.io/h3-py/_changelog.html),
[Shapely manual](https://shapely.readthedocs.io/en/2.2.0/manual.html), and
[Shapely constructive operations](https://shapely.readthedocs.io/en/2.2.0/constructive.html).
The minimal local stubs describe only calls this task uses. Third-party
libraries stay in the root engine dependency group, as L-202 requires.


Under ruling L-255, split a resolution-8 parent if any resolution-9 child has
its centre in a Greater Doha municipality, even when the parent's centre is
outside the frame. Store only the split parent's children whose own centres
are in the frame; never store that parent. Store an unsplit parent only when
its own centre is in the frame. Each stored cell takes its municipality, zone,
district and Greater Doha flag from its own centre. Siblings outside Greater
Doha therefore remain resolution 9; no Greater Doha cell is resolution 8.
Ambiguous centre membership still refuses. Stored ancestors and duplicate
resolution-9 ownership units both refuse.

Point ownership uses the point's resolution-9 index, or that index's
resolution-8 parent when stored. No owner means no cell; no neighbouring cell
is substituted. A fine cell uses its native hexagon. A coarse cell uses
`h3.cells_to_geo` over its resolution-9 children, tracing their shared outline
from indexes rather than a floating-point polygon union. The resolution-8 geometry is not a hexagon.
The h3 4.5.0 installed implementation and the official API reference above
were checked on 2026-11-14; fixture tests exercise the outline and ownership.

Municipalities and zones must tile the frame exactly. Districts must be valid,
non-overlapping and wholly inside exactly one zone with consistent keys.
Each zone must be covered exactly by districts or contain none and appear in
`zones_without_districts.csv` with `no_district_in_boundary_source`.
Partial coverage, unknown exceptions, unlisted gaps and listed zones with a
district all refuse. Null grid district keys occur only in those reviewed
zones, counted once with `zone_without_district`. Districts without a centre
stay in the district table and are counted; zones without a centre refuse.
Administrative gazetteer points remain unchanged when they have no owner:
only municipality, zone and district rows may have null cells, counted by
kind with `point_without_base_cell`. Other kinds still require a cell.

Measured limits from the lead's L-255 real-boundary probe of 2026-11-14
(not reproduced by this fixture-only pass): 460 resolution-9 units whose
centres are on land have no owner because the unsplit parent centre is outside
the frame; 473 owned units have centres outside the frame. The probe's rough
area equivalents are about 48.45 and 49.82 square kilometres, respectively;
these are not exact land/sea intersection areas. The centre rule can omit
land and extend stored shapes over sea. The source's district-free zone 99
has three offshore pieces and five coarse-cell centres. Two districts have
no stored centre, and five administrative district points have no owner.
The frame is not an exact geographic cover of land.

Every municipality's four source names (licensed English and Arabic, zone
layer English and Arabic) must resolve to its own frame code in the committed
names file. Greater Doha aliases use that same lookup; duplicate codes refuse.
The optional output includes `proposed_zone_crosswalk.csv` with every inspected
zone-number source, and `proposed_population_indicators.csv` with all indicator
names unmapped. Existing reviewed rows are preserved; supplemental proposed
rows retain previously unlisted source tokens even for an existing zone number.
Every number outside the frame is marked unmatched in the supplemental rows.
Only committed review filenames are read, never proposed files. The report
summarises unlisted zone numbers once per source; the proposal holds the detail.

The public-build integration supplies its one build-start UTC date as
`build_date`; the live frame forwards it to the places stage before gazetteer
resolution. Direct callers loading verification files supply a fixed date.
The frame's municipality handover also records `upstream_sha256` for `bnd_hdx`
and `bnd_zone_2020` from the frame result's receipts. The PUB-67 series builder
requires those hashes to agree with the same build's explicit selections;
see document 03, **PUB-67 supporting provenance**.

S2-P48 adds the national C8 producer from `census_2020_workbook`, sheet `76`.
The national-count parser is shared with the pinned C8 replay. It selects the
unique Both Sexes block label in column B, keeps Private and Total as the
national-only `private_employed_residents` and `employed_residents` indicators
(unit `persons`, period `2020`), and appends them beside `est_census` rows.
The selected hash and full receipt remain under that source with method
`frame.census.table76.v1: Both Sexes Private / Total`. Missing or malformed
inputs refuse. Decision 0089 names the two pairs; DAT-128's audit
selectors are unchanged. The lead's real-cache replay passed and the decision
was accepted under L-1443; PO-S2-48 closes on merge. Fixtures prove no real
census value or completed release.

## Shared CSV comments

`crosswalk.read_csv` skips a physical line beginning with `#` only outside an
open quoted field, tracking quote parity and preserving doubled quotes. Both
reader forms preserve quoted continuations. The `header=` form retains strict
header, row-width and CSV-syntax refusals; the default reader remains permissive
for an unterminated field at end of file.
