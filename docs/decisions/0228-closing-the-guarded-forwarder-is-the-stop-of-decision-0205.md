# Decision 0228: Closing the guarded forwarder is the stop of decision 0205

| | |
|---|---|
| Status | Signed by the advisor on 2026-12-24 at 12:30, on one condition: it applies only after a successful rehearsal on the real forwarders (item 6). Until then, and after a failed rehearsal, decision 0205 applies as written. It also needs its merge after an independent read by a maker other than its writer |
| Date | 2026-12-24 |
| Owner | Lead 1, who alone runs the steps |
| Scope | The switch of the public page to the corrected release of ruling L-7297, and its way back |
| Amends | [Decision 0205](0205-the-next-release-starts-privately-before-the-public-page-changes.md): item 4, steps 4 and 6; item 6; and in item 7 what is rehearsed. [Document 13](../13_DEPLOYMENT_AND_OPERATIONS.md), **S3-T20 entry at the owner's address**, by one paragraph |
| Does not amend | The order of the steps; the seven evidence items; the approval that `expose_public` needs; the ban on port 18088 for the tunnel and the forwarder; the rows of the gate record and their exit codes; `require_tunnel_start`; the present order for a first exposure where no page is replaced; any code; AGENTS.md and CLAUDE.md |
| Purpose | Say what the row `tunnel_stopped` means when nobody at the keyboard may stop the tunnel's own service |
| Read first | Decision 0205; document 13, **The second order, when a page already served is replaced** |

## Context

Step 4 of decision 0205 says: "Stops the tunnel, then the forwarder". The tunnel is a service of the owner's computer that starts by itself. To stop it needs administrator rights, which neither lead 1 nor the advisor has.

The purpose of the step is that no visitor meets a half-changed page, and that an entry on port 8088 without an approved host never meets a running tunnel. The tunnel has one destination, the guarded forwarder. While that forwarder is stopped, no request that comes through the tunnel can reach port 8088.

This rests on the tunnel having that single destination. If it has another one, this record does not apply.

## Decision

1. **The stop.** For this switch, the row `tunnel_stopped` with exit code 0 is written when the guarded forwarder has stopped and its address refuses a connection. The gate record says beside the row that the tunnel's own service was running. Nobody writes that the service was stopped.
2. **The opening.** Step 6, "Starts the tunnel", is the start of the guarded forwarder that points at the new public entry. It starts only after the entry has named the expected release on the loopback address.
3. **The way back opens the old page first.** After step 4 the door is opened to the present release first, so that visitors see it again at once. Then the new live release is taken down and the loopback forwarder is started again. Item 6 of decision 0205 had the other order.
4. **The tool.** Only the switch tool of lead 1 does this, in the form that a maker other than its writer has approved, and lead 1 alone runs it. A changed form needs its own approval before the rehearsal.
5. **The switch stays a decision of its own.** This record gives no permission to switch, to start a live release or to expose it.
6. **The rehearsal,** at a quiet time that lead 1 names, on the real forwarders and with today's release behind them. Lead 1 records: the identity of the approved tool, its exit code, the measured time for which the page was dark, a refused connection at the guarded address while the door was closed, and one good health answer of the restored page. If a connection is accepted while the door is closed, or any of the five is missing, the rehearsal has failed.

## Evidence

- An earlier form of the tool was approved by a maker other than its writer on 2026-12-24 (S3L2-SWITCHLIVERD.rv5). Its return reports 25 cases and 11 planted faults seen.
- On spare ports the door was closed for 0.4 to 0.5 seconds. That is not the measurement of item 6.

The rehearsal had not been held when this record was written. Its result goes into the gate record, not into this file.

## Alternatives

- **Ask for administrator rights.** Rejected: they reach far beyond this one step.
- **Keep the words of decision 0205 and write the row anyway.** Rejected: the record would say that a service was stopped which was running.
- **Leave the door open during the switch.** Rejected: visitors could meet a half-changed page.

## Change triggers and rollback

A failed rehearsal, a second destination of the tunnel, or a later release needs a new decision. To roll back, revert this record, its index row and its paragraph in document 13 together; decision 0205 then applies as written.

## Sources

- The advisor's signed decision of 2026-12-24, 12:30 Qatar time, on a draft of lead 1's side; ruling L-7297.
- `scripts/operations/runbook.py`, `require_tunnel_start` and `require_held_order`: they check the rows of the record and observe no tunnel.
