# Decision 0164: Keep a reviewed selected snapshot when the publisher withdraws the registered file

| | |
|---|---|
| Status | Accepted, 2026-12-10 (lead ruling L-4625 item 1). One read, under a one-use review exception (lead rulings L-4325 and L-4326): S2-HDXHELD.b1.rv1 (Moonshot), APPROVED on head `ce6f0efea95ff1cc3502ddf8182cbf9c747bce19`; merged by pull request 298 as `7de6f5311f709ef3b300b3cc6632b84b9f85b6c7`; the observed-404 condition of lead ruling L-4327 merged by pull request 300 as `7382a4c544687e874d54ce9ab21195ed313251ef` (lead ruling L-4337) |
| Date | 2026-12-08 |
| Owner | albarami |
| Purpose | Hold the reviewed boundary selection on the registered file's withdrawal, with explicit historical coverage and unchanged downstream checks. |
| Read first | [Document 04](../04_PUBLIC_DATA_PACK.md), section 2.2; `custodian/src/eii_custodian/publicdata/fetch/checks.py`, `PUBLISHER_WITHDRAWN_KEYS`; `custodian/src/eii_custodian/publicdata/building_inputs.py`, `outside_review` |

## Context and evidence

The lead's supplied exhibit HDX-E1-reissue-facts, read on 8 December 2026 from the public HDX package API and files, records HTTP 404 at the registered boundary resource and a reissue with changed place codes and properties. This record concerns retaining the reviewed selection only; it does not authorise reading that reissue. The exhibit is supplied task evidence, not an independent source acquisition by this builder.

## Decision (proposed)

1. A row in the closed mapping `PUBLISHER_WITHDRAWN_KEYS` is held only when its registered address answers HTTP 404, the lead's reviewed selection file selects a snapshot for that key, that snapshot verifies through the existing readers, and its body hash equals its tracked review pin. The mapping contains `bnd_hdx` alone. Its pin is `bnd_hdx_sha256` in `custodian/publicdata/review/national_boundary_outside.json`.
2. A held row prints exactly one `HELD` line with reason `publisher_withdrawn`, one dated `COVERAGE` line carrying observed, retrieved, last checked and kept values, and one `EVIDENCE` line with state `held_withdrawn` and reason `publisher_withdrawn`. It is never a fresh `PASS`; the build continues to the next row.
3. All other cases fail as before with a closed check word: a 404 on another key; any other status on this key; a transport fault or unreachable host; no selected snapshot; an unverifiable snapshot; a body hash different from the review pin; or an unreadable or malformed review file. The new hold refusals are `publisher_withdrawn_unpinned`, `publisher_withdrawn_snapshot_refused`, `publisher_withdrawn_review_refused` and `publisher_withdrawn_pin_mismatch`.
4. Every downstream check stays unchanged. The boundary frame, building stage and outside-part review continue to read the selected snapshot through their own readers and pins. The build writes neither the review file nor the selection file.
5. Reading the publisher's reissue, route R, is outside this record. Adding any key to `PUBLISHER_WITHDRAWN_KEYS` requires a new decision.

## Consequences and change control

The held result preserves the original retrieval and selected snapshot's last check separately from the withdrawal observation. It grants no fresh acquisition or downstream approval. A future route or source addition requires its own decision and review; this record remains proposed pending the lead's two readers from other makers.

## Sources

- Supplied task exhibit HDX-E1-reissue-facts, lead reading dated 2026-12-08, public HDX COD-AB Qatar package and files; no source file is read by this implementation task.
- [Document 04](../04_PUBLIC_DATA_PACK.md), section 2.2 and PUB-17; `custodian/publicdata/sources.yaml`, row `bnd_hdx`; `custodian/publicdata/review/national_boundary_outside.json`, key names only.

Amended 2026-12-08: the 404 is the numeric HTTP status the transport carries on the failure as http_code, for page-scoped and plain file requests alike; the failure lines and their observed text are unchanged.
