# Decision 0205: The next release starts privately before the public page changes

| | |
|---|---|
| Status | Ordered by lead 1 in ruling L-7276 item 8, 2026-12-23. It takes effect when this record merges after an independent read by a maker other than its writer |
| Date | 2026-12-23 |
| Owner | Lead 1, who runs the steps |
| Amends | Document 13, **S3-T20 entry at the owner's address**, "First exposure and the tunnel", for a first exposure that replaces a page already served through the forwarder of decision 0127; AGENTS.md and CLAUDE.md rule 44 and their Status row |
| Does not amend | The seven evidence items of a live operation; the approval that `expose_public` needs; the entry's admission and request rules; one public entry on port 8088; [decision 0127](0127-first-sight-on-the-domain-before-the-merges.md) items 1 to 3 and 5; the present order, which stays valid where no page is being replaced |
| Purpose | Keep today's page in service while the new release starts and is checked |
| Read first | Document 13, **S3-T20 entry at the owner's address**; `scripts/operations/deploy.py`, `up`; `scripts/operations/activation.py`, `activate`; `scripts/operations/runbook.py`, `require_tunnel_start` |

## Context

The public page is served today from staging, through the forwarder on port 8088. The present order for a first live exposure stops the tunnel first, then starts the live release, then exposes it. The first release took 3,445 seconds to start in staging on 2026-12-23 (PROGRESS.md), so the page would be dark for about an hour.

The code does not need this. `./eii up` starts the new backend on the private port 18088, waits until it is ready, and writes the route. Only its last step touches port 8088: it starts the public entry there. With the forwarder still on that port, this last step fails, although everything before it succeeded.

The present order has one good reason: an entry on port 8088 without an approved host must never meet a running tunnel. The order below keeps that. No such entry is ever started.

## Decision

1. **One new option of `./eii up`, for the live environment only:** `--entry hold` and `--entry wait`. Without the option nothing changes.
2. **`--entry hold`** is for a loopback request. It does everything that `up` does until the backend is ready and the route is written. It starts no entry, says so in one line, and exits 0. Nothing listens on port 8088 for the live release.
3. **`--entry wait`** is for an `expose_public` request. It makes every check first, while the old page still serves. Then it says in one line that it waits for port 8088, and waits at most ten minutes for the port to become free. Then it starts the entry with its approved host and waits for readiness, as today. If the port stays busy, it refuses `entry_port_busy`, and the old page goes on serving. Repeating the command recovers, as document 13 already says for a failed handover.
4. **The order.**

   | Step | What the lead does | Public page |
   |---|---|---|
   | 1 `live_start_held` | `up --entry hold` with the `initial_live_activation` request; exit 0 | Old release |
   | 2 | Checks the new release on the private port 18088, in English and Arabic | Old release |
   | 3 | Starts `up --entry wait` with the `expose_public` request, and waits for its line | Old release |
   | 4 `tunnel_stopped` | Stops the tunnel, then the forwarder | Dark, from here |
   | 5 `handover` | The command of step 3 starts the entry; exit 0 | Dark |
   | 6 | Starts the tunnel; checks the public page in both languages | New release |

   `require_tunnel_start` accepts this order beside the present one, and refuses a mixture of the two.
5. **Conditions.**
   - Steps 1 and 3 need the same seven evidence items as today, bound to the commit, the release and the archive. The private start is no way around a missing one.
   - The tunnel and the forwarder never point at port 18088.
   - The live release has its own folders, database and schema. The old release stays healthy through steps 1 to 3: the lead checks it before and after each. If it does not, the lead stops the new backend with `./eii down` for the live environment.
   - Two backends run side by side, so the lead checks free memory before step 1. If there is not enough, the start waits.
   - The log-on start keeps its present target until step 6 has succeeded.
6. **The way back.** Before step 4 there is nothing to undo: the old page still serves, and `./eii down` for the live environment stops the new backend. After step 4: stop the tunnel, run `./eii down` for the live environment, start the forwarder to port 8089, start the tunnel. The older way back on port 8095 stays behind it.
7. **The rehearsal.** The build proves the switch on invented processes and real loopback ports: the port is held, the command waits, the port is freed, the entry answers. Before step 1 the lead stops and starts the present forwarder once at a quiet time and writes down how long the page was dark. This gives a measured time for the forwarder part of the way back.
8. **If it cannot be kept private.** If the new backend or its checks touch the old release in any way, today's page keeps serving and the step comes back to the two seats.

## What is built

One small build, before the code commit of the next release closes: the option in `./eii up`, the wait, the reason `entry_port_busy`, the second order in `scripts/operations/runbook.py`, their tests with planted faults, and the text of document 13. Until it is merged, nobody uses the option.

## Rule 44

This text joins rule 44 of AGENTS.md and CLAUDE.md, and the two files stay byte-identical:

> `./eii up --entry hold` and `./eii up --entry wait` (decision 0205) are for the live environment and the lead's own shell only: the first starts the new backend on its private port and starts no public entry, the second makes every check of an `expose_public` request and then waits at most ten minutes for port 8088 to become free; never a worker, a test or CI on a real release.

## Alternatives

- **Keep the present order.** Rejected: the page would be dark for the whole start of the new release.
- **Let the last step of `up` fail and go on from there.** Rejected: it works in the code today, but an expected failure is no proof, and it hides a real one.
- **A second public listener on another port.** Rejected: there is one entry, and the tunnel points at one port.
- **Move the forwarder to port 18088.** Rejected: the entry's rules for hosts, origins and requests would be passed by.

## Reversal

A later decision record. The present order stays in document 13.

## Sources

- Ruling L-7276 item 8, and the conditions of the two other seats of 2026-12-23.
- Ruling L-7267 (the public page runs from staging through the forwarder) and ruling L-7269 (the next release is the one that goes live).
- Decisions 0041, 0071 and 0127; `scripts/operations/deploy.py`, `activation.py`, `runbook.py` and `remote.py`.
