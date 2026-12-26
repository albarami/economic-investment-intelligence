# mobility.v1 semantics

The suite checks DAT-05, DAT-08, DAT-60, DAT-61, DAT-62, DAT-64 and DAT-169.

`presence_hourly` and `od_hourly` refuse `panel_devices` below 20. That floor is the count-table rule of DAT-60 and SYN-57. TST-32 still says "the minimum panel devices of the active parameter set". This suite does not read that sentence as permission to apply set B's 30, or to apply 20 to a split row. Set B, pooling into `other`, and complementary suppression stay in the privacy engine (PRV-134).

A presence cell is kept only when all three segment rows are present and each is at or above 20. An origin-destination cell is kept when its count row is at or above 20. Split rows exist only for kept cells. Inside a kept cell every split value is kept, including a value whose own `panel_devices` is below 20. The values of each kind must sum to the cell total: the three segments' `expanded_presence` for presence, and `expanded_trips` for an origin-destination cell. A deleted small value, a missing kind, or a split whose parent segment was removed is refused. A stored share is refused.

A split feed row is not release evidence. `international_visitors` is allowed on a nationality split and refused on a worker record. The production nationality-group list is read only from the file named by `EII_NATIONALITY_GROUPS_FILE`; an unset variable or a missing, unreadable or empty file is `NATIONALITY_LIST_ABSENT`, and tests inject a stand-in list instead of installing one.

No device, person, trip, sequence or purpose column is accepted.

DAT-173 checks `origin` (`simulated`), `generator_name` (`mobility`) and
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
