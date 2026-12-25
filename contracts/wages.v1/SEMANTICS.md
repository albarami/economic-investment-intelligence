# wages.v1 semantics

The suite checks DAT-01, DAT-05, DAT-08, DAT-12, DAT-40, DAT-41, DAT-42, DAT-43, DAT-44, DAT-45, DAT-46 and DAT-47.

Wage bands are the twelve boundaries in document 03 section 5. That section names the Qatar Open Data Portal dataset "Average Monthly Wage (Q.R.) for Workers in Private Sector in Qatar", licence CC BY, retrieval date 2026-11-11. The boundaries are copied from that section. This task does not claim that the registry entry `wage_bands_priv` was fetched or confirmed. An amount is rounded half-up to whole QAR, then banded. Bi-weekly amounts are summed for the month before banding. Net and basic are not pooled.

An incomplete coverage month is refused when a supplied release window includes it. A missing window, while an incomplete month exists, is `MISSING_RELEASE_WINDOW` and is not a pass.

The bank, payer, name, notes and reserved fields are refused. Joining a wage to a legal entity that has more than one establishment in the same month is `AMBIGUOUS_REGISTRATION`. The register snapshot is a caller input.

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
