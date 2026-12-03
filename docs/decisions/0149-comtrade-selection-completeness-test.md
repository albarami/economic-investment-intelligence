# Decision 0149: Comtrade selection completeness test

| | |
|---|---|
| Status | Accepted, 2026-12-03, option A, at the reviewed head eb8ab893, signed by the owner's advisor and observer jointly under the owner's delegation of 2026-12-02 to decide and approve; another maker approved this record's text at that head. See **Acceptance** |
| Date | 2026-12-01 |
| Owner | The owner |
| Amends | Nothing; acceptance makes the refusals of option A required checks before a Comtrade answer is used (see **Consequences**) |
| Purpose | Decide the completeness evidence required before using a Comtrade answer for one selection. |
| Read first | TASKS.md S2-T24, the box beginning "HS revision, units, coverage and reporter reconciliation recorded", and S2-T26, the box beginning "portal imports, Comtrade reporter/mirror and BACI compared"; `custodian/src/eii_custodian/publicdata/comtrade/policy.py`, `parse_policy` and `activation_check` |

## Acceptance

Option A is accepted on 2026-12-03 at the reviewed head eb8ab893, in a
decision signed by both the owner's advisor and observer. Option B is not
taken. The acceptance:

- makes the eight refusals of option A, in their stated order, required
  checks before a Comtrade answer is used, and records a passing pair,
  like the invented valid control, as `consistent_below_cap`, never as
  complete;
- ticks no acceptance box and activates nothing: the S2-T24 and S2-T26
  boxes named in **Read first** stay open, and so does every clause under
  **What stays open whichever option is chosen**;
- leaves the build of option A as written there: a value-free check with
  invented fixtures for each refusal and the control, each guard removed
  alone and restored, then a different-maker review and the lead's
  offline replay on held answers, with counts kept in the lead's shell.
- acquires nothing new: the replay reuses the held answers, and no
  duplicate acquisition is made.

## Context

The TASKS.md S2-T24 reporter-reconciliation box needs Comtrade reporter figures
beside BACI and the customs portal; S2-T26 has the matching trade-comparison
box. Both remain open. The ordinary Comtrade reader refuses before reading
an answer while its access policy is unconfirmed. In `policy.py`,
`parse_policy` returns `UnconfirmedPolicy` for the unconfirmed declaration;
`activation_check` returns `metadata_unconfirmed` for an unconfirmed policy.

The lead's **S2-T24 #4: truncation decision memo**, **Source read** and
**What the pinned source text shows**, reports the official client
`uncomtrade/comtradeapicall`, commit `d8b19588`, file
`src/comtradeapicall/PreviewGet.py`, retrieved on 2026-12-01, sha256
`d114c439a7b81e6e316a2c839f6d356dc924c0603ee66ab1aa36c2de71a608cd`.
The following are the memo's client-text observations, not an independent
server verification:

- `getCountFinalData` calls `getFinalData` with the caller's selectors,
  `maxRecords=None`, `format_output=None`, `includeDesc=None` and
  `countOnly=True`.
- `getPreviewData` drops every parameter whose value is `None`. The count
  request therefore uses the same keyed data path and selectors as the data
  request, without `maxRecords` and with `countOnly=True`.
- When `countOnly` is set, the client reads only `jsonResult['count']`;
  otherwise it reads `jsonResult['data']`.
- A status other than HTTP 200 raises; the client retries transport errors
  once per period in the multi-period wrappers.

## Limits

The memo's **What it does not show** leaves these limits:

- The client cannot show whether the server computes `count` independently
  of a server-side record cap. The count may itself be capped at a tier or
  server maximum; the criterion must not rely on independence.
- A server cap below CAP cannot be seen from the client. A count and a data
  answer could both be cut at such a cap and still agree. No held evidence
  shows that `count` is computed without a server cap.
- The client does not show whether `count` in an ordinary data answer means
  the total available or the number returned. No field of the held answers
  is accepted as a truncation field. That meaning remains unresolved and is
  not used.

## Options

### Option A (recommended): the memo's completeness criterion

As proposed in the memo's **Proposed criterion**, as amended on
2026-12-02, let CAP be the smaller of the request's `maxRecords`, when the
request sets one, and the records-per-call limit of the key's tier, as
stated on the held public subscriptions page (sha256 prefix `65ec76f8`).
When the request sets no `maxRecords`, CAP is that tier limit. When that
page states no per-call limit for the key's tier, CAP is not established
and the pair refuses with `cap_unknown`. No numeric cap is set by this
record. A data answer for one selection passes this test only when all of
the following hold:

1. A count-only request with byte-identical selectors (type, frequency,
   classification, period, reporter, commodity, flow, partner, second
   partner, customs, transport mode, aggregation and breakdown) returned
   HTTP 200 with an integer `count` = N.
2. Both requests ran under the same release vintage: the same day window
   of the run, and no change of the provider's release marker between them,
   if one is exposed. Without a marker, both requests must be within one
   run and the count must come first.
3. N is strictly below CAP. A count at or above CAP could be a capped count,
   so it refuses.
4. The data answer holds exactly N records.

A pair that meets all four conditions is consistent below CAP. It is not
proven complete: a server cap below CAP would let a cut count and a cut
answer agree (see **Limits**). Without positive evidence that `count` is
computed without a server cap, such as a provider statement or a receipt
that shows it, the completeness outcome stays unproven, and the pair is
recorded as `consistent_below_cap`, never as complete.

The memo names these required refusals for the subsequent build. They are
checked in this order, and the first that applies is the only outcome:

- `cap_unknown`: CAP is not established, because the held page states no
  per-call limit for the key's tier.
- `count_missing`: no count answer, or a count field that is absent or not
  an integer.
- `count_ambiguous`: more than one count field, or a count of another type.
- `selector_mismatch`: any selector differs between the requests, including
  classification.
- `vintage_mismatch`: the requests are not inside one run window, or a
  release marker differs.
- `count_at_cap`: N at or above CAP.
- `data_capped`: the data answer holds CAP records.
- `record_count_mismatch`: the data answer's record count differs from N.

Valid control: an invented pair with identical selectors, N below CAP and
exactly N records passes all four conditions and is recorded as
`consistent_below_cap`.

After acceptance, the memo's **Build that follows a decision** requires a
value-free check in the trade activation path, with invented fixtures for
each refusal and the control. Each guard is removed alone to show its
fixture red at the named assertion, then restored. Real use starts only
after different-maker review and the lead's offline replay on held answers,
with counts kept in the lead's shell. Workers receive no held answer,
count, period or key. This record assigns no implementation and supplies
no held answer.

### Option B: a provider-documented truncation field

Accept a provider-documented truncation field instead, only if the provider
documents one. The pinned client shows none, so option B cannot be taken
today. The limits above remain; an ordinary answer's `count` is not accepted
as such a field.

## What stays open whichever option is chosen

The memo's **Remaining T24 #4 clauses, unchanged** are retained:

The reset rule and its time zone, the quota scope, the period and product
limit of the keyed tier, the exhaustion signal and the allowed redirect
hosts remain unproved. This record does not close them.

Proof that an answer is complete, as against consistent below CAP, also
stays open under either option: it needs positive evidence that `count` is
computed without a server cap (see **Limits**).

## Consequences

Acceptance of option A makes the named refusals, in their stated order,
required checks before a Comtrade answer is used, and records a passing
pair as `consistent_below_cap`, not as complete. Option A was accepted on 2026-12-03 (see **Acceptance**).
No acceptance box is ticked by this record, and it does not activate
Comtrade. No code, test, registry or configuration changes here; the
unconfirmed-policy refusal remains.

## Sources and limits

The lead's **S2-T24 #4: truncation decision memo**, with the section anchors
cited above, supplies the pinned-client observations, their limits, the
criterion, refusals, control, subsequent build and remaining clauses.
The client bytes were not read independently for this proposal; its hash
and retrieval date are the memo's attribution. TASKS.md S2-T24 and S2-T26
supply the open boxes; `policy.py`, `parse_policy` and `activation_check`,
supply the existing unconfirmed-policy handling. Decision 0144 supplies the
record's context, options and consequences shape. The owner delegated this decision to the advisor and the observer on 2026-12-02.
