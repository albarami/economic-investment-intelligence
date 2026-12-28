# Linkage

This package links the four source feeds on keyed tokens. It reads the feed
bundles and writes `linked_job_month` and `linked_resident_month`. A table may be
CSV or Parquet (document 03, Bundle layout); an empty employment, wages or
residence table is Parquet, because only there it can state its origin. Parquet
instants are read in whole seconds: two pay files of one month whose instants
differ by less, with different basic rates, are refused as
`AMBIGUOUS_BASIC_RATE`.

ASSUMPTION: the link key is an argument of exactly 32 bytes, the length of the
SHA-256 derivation from the sealed scenario seed (PRV-93). The derivation
itself is left to the wiring task.

Deduplication sums net, extra income and deductions over the group's records
in the month. Basic is the latest record's monthly rate, as required by
document 03, Eligible person-month (the wage primitive), at DAT-04 group grain.
ASSUMPTION: latest means the parent file_created_at instant, although the
wages.v1 contract labels it provenance only. Establishment and group steps
share this selection: agreeing latest rates are accepted; conflicting latest
rates refuse with AMBIGUOUS_BASIC_RATE. The group retains the selected
member's basic text and instant.

ASSUMPTION: deduplication
keeps the establishment of the highest month net. A tie keeps the lowest
normalised establishment identifier, fixed before tokenising (DAT-04).
`working_days` is that winning establishment's figure, never a sum across
establishments. Within one employer, the working days of combined records of
payment frequency `B` are summed, as their net pay is (DAT-44). One record of a
frequency other than `B` beside records of frequency `B` is counted once under
`DUPLICATE_MONTH_WAGE` and is not summed.

ASSUMPTION: merging is per reference month, so a row of one month is not
merged with a row held in another month. Where two spell rows of one person
at one establishment stand in one month and are merged, the occupation and the
nationality group are those of the row with the latest spell start. A tie
keeps the lowest occupation code, then the lowest nationality group, then the
spell end with an absent end last and an earlier dated end before a later one.
The order ends there: the rows are already grouped by reference month, so a
month key can decide nothing, and rows equal on those four fields are the same
row for that month. This order is an assumption of this task: DAT-32 does not
say which row's attributes a merged spell carries.

ASSUMPTION: a job-month of an open spell with no linked wage is written with
`wage_status` `no_wage` and with the four pay fields and `working_days` empty.
The resident-month of a person whose jobs of that month all lack a wage is
attached by the tie rule of DAT-04, with an empty `net_salary`.

ASSUMPTION: an ISCO-08 unit group is four digits. The employment contract
already closes `occupation_code` with the pattern `^[0-9]{4}$`, or null. The
linked job table uses that same pattern. An empty occupation is the case
where only occupation text was recorded.

The linkage normalises a registration number and rejects placeholders.
Membership of that number in the register file (DAT-12) is the duty of the
checked feed before this package, and it is not done here. The number is not
copied into either linked table. Within a snapshot month, linkage refuses a
repeated canonical number as `REGISTRATION_REPEATED` and a repeated
establishment as `DUPLICATE_ESTABLISHMENT_MONTH`, even when its rows agree.
These checks run before tokenisation, and the registration number still reaches
neither linked table.

LIMIT: a register's own number may be a short run of digits, so it can equal
a valid day count, cell, occupation code or amount by coincidence. A guard
without an exemption would refuse a correct run. What keeps the number out of
the linked tables is: no column is fed from the registration field; every
column has a closed domain checked at the output boundary; and a cell that
carries no mark from this package's own assembly is compared, in one
canonical form, with every registration number of the run. Nationality group
and the token columns are never marked exempt.

LIMIT: a token column is checked by its shape, 64 hexadecimal characters, and
against the unkeyed hashes of the identifiers seen on input and of the
registration numbers. It is not checked for containment of an identifier body.
A body made of hexadecimal characters can stand inside a keyed token by
chance, and that chance would refuse a clean world.
