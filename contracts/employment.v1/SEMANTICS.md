# employment.v1 semantics

The suite checks DAT-02, DAT-03, DAT-04, DAT-05, DAT-08, DAT-12, DAT-30, DAT-31, DAT-32, DAT-33, DAT-34 and the worker nationality rule of DAT-169.

The manifest field `adapter` selects only the synthetic-feed rule: when its value is `synthetic`, an `employer_sector` other than `private` is refused. Any other adapter value leaves the contract's sector enum unchanged.

`international_visitors` is refused on `nationality_group`. The production nationality-group list is read only from the file named by `EII_NATIONALITY_GROUPS_FILE`; an unset variable or a missing, unreadable or empty file is `NATIONALITY_LIST_ABSENT`, and tests inject a stand-in list instead of installing one.

A duplicated person within an employer group and month is refused. `deduped_counts` is the count the contract states after that deduplication: one job per person, group and month, and one resident per person and month.

No worksite column is accepted. Sex, age and every other spelling or proxy remain refused (DAT-141).
Decision 0037 and DAT-170 admit exactly nullable `employment_spell.gender`.
An empty cell is null; this optional column is not required. Populated codes
require the handed confirmed declaration and the private occupation/activity
mix. Public and movement splits never supply it. Gender is never a key or a
person display. Missing calibration yields the known gap
“Employment gender: not drawn”. Release propagation belongs to S5-T11.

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
