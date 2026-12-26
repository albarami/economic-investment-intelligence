# residence.v1 semantics

The suite checks DAT-05, DAT-07, DAT-08, DAT-12, DAT-50, DAT-51, DAT-52, DAT-53 and DAT-54.

A nullable gap written as zero is refused. The same gap left blank, with `cell_status` `unresolved`, is accepted. An unresolved resident with a cell value is refused. A cell is accepted only when it is in the caller-supplied cell catalogue. A missing catalogue is `MISSING_CELL_CATALOGUE` and is not a pass.

No address, street, building, unit or coordinate column is accepted. The frame join beyond the supplied catalogue is not rebuilt here.

DAT-173 checks `origin` (`synthetic`), `generator_name` (`worldgen`) and
`generator_version` (`v` and one to four lowercase letters) independently in the bundle root,
each table entry, each Parquet footer or uniform CSV columns, coverage root and every record.
Missing, blank or differing markers are refused; a header-only CSV has no file marker.
Every nonblank origin and generator name at an entry, footer or coverage root is compared
with the bundle root, including unknown words. Unknown row words fail the schema alone;
known differing row markers are compared even on schema-rejected rows, before the
quarantine threshold is checked. CSV rows receive no second file refusal for an unknown
word. Coverage checked without a manifest compares its origin and generator name with
the contract. The nullable record columns have no named-adapter exception today.
No level fills another's keys. These are conformance requirements, not a claim that a
generator already writes the markers.
