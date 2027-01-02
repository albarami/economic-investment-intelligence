# December coverage and pay reference

S4-T03 Part A2 implements the construction adopted by decision 0051 items 1–8
(supplied approved with the build brief), PLAN-A2 Q1–Q8 and ruling L-741.
This is a custodian library, not a world-build command, feed or fit acceptance.
Spread status: **pending S4-T12**. Public-mean status: **pending S4-T12**.

`reference.build_reference` takes a verified December stock folder, a new sibling
output folder and an A2 seed. Its explicit input contract is `reference._prepare`:
reviewed `coverage.CoveragePolicy`, admitted `coverage.Employer` mappings,
`FurtherInputs` already read by `calibration.further.load_further`, its original
`DeclaredFormat`, a `levels.PayFormat`, a predeclared `levels.FitSpec`, Public
`offers`, confirmed `MeanAdmission` entries, the existing `PayMap`, and the existing
sandbox grant/mount/role. An optional existing `Resolution` supplies the retained
Public pay source approval. `register_keys`, the pairs of establishment identifier
and registration number of the register month, is a required input with no default:
the caller takes it from the register, and `_prepare` hands it to
`read_december_stock` as it is, so that reader's refusals keep their codes and a
call without a mapping refuses `PAY_INPUT`. Nothing in this package builds,
completes or repairs the pairs or reads them from the stock folder, and the
metadata gains no entry for them, because the stock hash already binds the pairs
of the rows that were checked. `input_record`, the unsigned input record of the
build, is a required input with no default as well: `_prepare` hands it to
`read_december_stock`, which refuses a stock of another build as `seam_record`,
and compares the raw digest of the handed declaration with the record
(`PAY_DECLARED_FORMAT`) and that of the handed salary table (`PAY_INPUT_HASH`).
The record is the one home of those raw digests (decision 0241 item 8); it is
unsigned, and no file of this package holds one of them.
No environment path or private table is discovered.
Reader calls use the same inputs, excluding the seed and output destination.

Coverage requires private employment plus explicit section and job eligibility.
Missing policy or unresolved job eligibility refuses. Exclusions are supported by
`classify_coverage`, but the complete stock currently has exact salary targets
for every job: excluding such a member refuses `PAY_CALIBRATION_POPULATION`.
There are no latent references for excluded jobs. The module
`reference_places` is a candidate for proposed decision 0341 and is called by nothing.
`Employer.activity` is the
admitted actual employer activity; `section` is the reviewed coverage policy key.
Missing/duplicate mappings refuse, and no keyword or occupation inference occurs.

Original level-cell keys retain occupation, activity, size band and target,
including pooled keys. Separate spread keys use occupation, actual employer
activity and complete-stock employer headcount: micro below 10, small 10–49,
medium 50–99, large at least 100 (decision 0036 item 4). `PayFormat.size_classes`
is an explicit one-to-one mapping of private spread labels to those four bands;
no Public size class is re-banded. The spread table declares one column of each
kind: occupation_group, activity, size, measure, percentile and amount. Both
basic/net series must have every declared percentile and p10/p90 endpoints,
with positive nondecreasing values. Absent/suppressed series refuse; no sigma or
neighbour fallback exists. Formats, mappings and pre-run fit criteria are supplied
properties, not defaults for a real private table.

Ranks are evenly spaced from zero to one (singleton one-half), using shared
basic/net ranks, exact rational interpolation and flat tails. Canonically sorted
spread keys scope `wages.a2.v1.rank` and `wages.a2.v1.tie` through the existing
`stream`; stock stream names, counters and metadata are untouched. Public means
are selected by `select_calibration` and admitted only with explicit basis,
population, period and category confirmation. Margins scale in source/category/
basis order before original-cell net median repair. Every supported margin is
remeasured after repair and flooring, including overlaps; these values remain
internal and are not serialized as fit reports. Unsupported source compatibility
remains a selection gap; attempting to admit an unavailable mean refuses.

Money is QAR/month. Ranks and scale ratios are dimensionless. Monetary quantum
must be explicitly one QAR, one tenth or one hundredth, compatible with the wage
contract's scale. `money` uses exact rational half-even rounding and integer
cents, with the decimal(18,2) bound. `repair_median` shifts by the exact central
median, rounds, and pins the odd centre or both even centres to the original
target. Nonpositive or unrepresentable output refuses. The unchanged
`rounded_median` must also equal the original target. Basic uses its own spread
and the manifest floor; a below-floor basic p10 is retained unchanged as a fit
conflict for S4-T12. Net below that floor is not itself invalid.

The schema at `custodian/worldgen/wages/pay_reference.schema.json` closes all rows
and metadata, including nested objects. The three artifacts are:

- `december_coverage.csv`: person_id, establishment_id, coverage_class, origin,
  generator_name, generator_version. Its keys equal stock keys.
- `december_pay_reference.csv`: person_id, establishment_id, reference_month,
  reference_net_qar, reference_basic_qar, origin, generator_name,
  generator_version. Its keys equal covered keys.
- `pay_reference.json`: version, origin, generator_name, generator_version,
  reference_month, input_hashes, streams, output_hashes, checks. Separate hashes
  bind the three stock members, the employer mappings, policy, manifest, selected
  Public source chains, receipts and approval evidence, mean admissions and fit
  specification. The declared format, the pay format, the salary table and the
  pay map hold content of the private set and have no hash of their own: the one
  hash `private_inputs` stands over the build identity of the unsigned input
  record together with all four, and a change in any of them refuses
  `PAY_INPUT_HASH` as before.

Checks have only check_id, tolerance_ref and passed. The exact-median check is
separate from `PAY_SPREAD_PENDING` and `PAY_MEAN_PENDING`: these have tolerance
reference `pending S4-T12` and `passed: false`, meaning unevaluated, not a measured
fit failure. The returned `PayResult` also exposes both pending statuses. CSV
files share these file-level statuses through their hashes in the sidecar.
All rows/files carry origin `synthetic` and generator `worldgen.wages`, version
`a2.v1` (decision 0035 item 3). No protected person attribute is copied. Errors
contain fixed rule names only; input-bearing objects suppress their repr.

Builds validate in memory, write to a temporary sibling directory, read and
validate it, then rename the bundle into a new destination. Destinations inside
or above stock and existing destinations refuse. Tests compare the bytes of all
three stock members across success and refusals, and test input reordering.
Callers supply their authorised internal workspace; this library adds no sandbox
fallback and never reads the vault by discovery.

Construction assumptions A1–A5 remain decision 0051 open items. Fit tolerances,
percentile estimator acceptance, correlations, Public/private comparisons and
occupation ordering belong to S4-T12. Part B owns monthly wage rows, lawful pay
parts/deductions, housing/food minima, drift, heaping, employer effects, zero-pay
and late filing, and must revalidate final identities and spreads. S4-T15 owns
source swap. The independent reviewer and lead retain full tests and mutation.

The wage feed: `feed.py` writes the monthly rows as one `wages.v1` bundle.
`write_wage_feed` takes the records of one month after the other, January 2024
to December 2025, and holds the rows of one month at a time while it writes; the
check that follows reads each whole table. It writes one salary file for
each employer and month, with the count and the exact sum of its own rows, and
gives each written file the next `SYN-F-` identifier of the stream
`wage_file_ids`, in the order of month and employer. That stream is not one of
the December stock. Only columns of the contract go out; the standing parts stay
inside. The bundle is written into a scratch folder, checked by the unchanged
conformance check with a release window that ends in November 2025, and copied
to its destination only on `pass`. A month that is missing, repeated, out of
order or mixed with another month refuses by a fixed rule name. A refusal while
the months are written takes away the two tables of that run and its scratch
folder. A folder that stood before stays as it is and refuses the run; what
somebody else has put in the folder, or in its place, stays too.

An overtime amount of zero goes out as an empty field when the overtime hours
of the same record are zero, because DAT-07 refuses a zero in a field that may
be empty; the hours, always filled, then say that there was no overtime
(assumption `WAGE_FEED_EMPTY_OVERTIME`, decision 0242 item 13). A zero overtime
amount beside hours above zero refuses with `WAGE_FEED_OVERTIME_ZERO`, a zero
housing, food or transport amount with `WAGE_FEED_PART_ZERO`. Inside the world
the zero stays a number.

Late filing touches December 2025 alone: one draw for each employer, from the
stream `wages.b.v1.late` on the seed and the employer, against the rate that is
handed in. A late employer has no file and no record in that month and uses up
no identifier. Coverage names December 2025 `incomplete` in every run, also at
rate zero, and does not give the number of missing files.

The pay of the month walk: `walk.py` joins the pay to the real output of
`derive_spells`. `walk_jobs` gives each spell once, with the first and last day
that the employment feed gives it (`spell_dates` of `employment/feed.py`, one
function for both). `last_staffed` gives a company without December staff its own
last month with staff. `walk_pay` hands the months to `write_wage_feed` one after
the other. It draws nothing and changes no pay. A spell outside the private
sector, or register months that are not the 24 months in order, refuse before a
file is opened. The homes, the reference and the rates are handed in.

The seven pay checks of the fit, F9, F10, F11, F12, F13, SPREAD and MEANS, have
their written declarations in `check_declarations.py`. `declare_pay_checks`
returns them in that closed order. Each record names method, numerator,
denominator, population, period, units, estimator, eligibility, comparison and
the roster's `tolerance_ref`. No declaration holds a pay amount, a target or a
tolerance number. The fit binds either none or exactly those seven, frozen
before a pay value is read. Without them a pay check that would otherwise be
judged is the named gap `MISSING_DECLARATIONS`.
