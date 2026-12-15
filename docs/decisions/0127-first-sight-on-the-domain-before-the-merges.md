# Decision 0127: First sight on the domain before the merges

| | |
|---|---|
| Status | Accepted by the owner, 2026-11-25 (his two messages below) |
| Date | 2026-11-25 |
| Owner | The owner |
| Amends | Document 13 section **S3-T20** promotion evidence, for the first sight only; no rule of CLAUDE.md |
| Purpose | Let the owner see the first Public-only release on his own domain before the S2 and S3 merges, while keeping every data, secret, privacy and sandbox check. |
| Read first | Document 13 sections **S3-T20** and **S3-T28 isolated Public setup and operator sequence**; `scripts/operations/evidence.py` |

## Context

`initial_live_activation` needs seven evidence items. Two of them, `merged`
(the code on `main` with the six hosted checks green on that commit) and
`gates` (S3-T02 and the other gates APPROVED on that commit), exist only
after the S2 and S3 trains merge. The first Public-only release (R1) is built
from a local tree that joins the approved S3 train with the S2 fills. Staging
needs neither item, and staging is loopback only, on port 8089.

The owner wrote, in two messages on 2026-11-25:

> "i want to see the map anyway . we are not loweing let me see it on the domain soonest from staging or otherothers and enhamce later"

> "i want to see it in from the domain faster lower whatever you want to lower for me to see it in the domanin . and enhance and fix later whne its read as agreed"

## Decision

1. **Route.** The R1 release is installed and started as **staging** on
   127.0.0.1:8089 under the unchanged staging checks. The owner's domain
   reaches it through one loopback TCP forwarder that listens on
   127.0.0.1:8088, where the domain already points, and passes each
   connection unchanged to 127.0.0.1:8089. No product code, check, test or
   operation request is changed, and no live environment is activated.
2. **What is deferred.** Only the live-promotion evidence `merged` and `gates`
   of `initial_live_activation`, and with them the live environment itself.
   Those two items are not waived in code: the live start is simply not used
   until they exist.
3. **What stays.** Public data only. No secret leaves the environment. No real
   custodian data. The privacy, sandbox, release-check, load-receipt,
   release-hash and lineage checks all run, and all must pass, before
   staging starts.
4. **Closing check.** After the S2 gate and the S3 train merge with green
   hosted checks and their gate approvals, the forwarder is stopped and the
   release is activated as `live` on 8088 with all seven evidence items real.
   The closing list of the go-live plan carries this item until then.
5. **Visible state.** The staging page shows the release identity it serves.
   The lowering is recorded here and in the go-live closing list. The product
   has no screen slot for promotion state, so no new text is added to the
   page.
