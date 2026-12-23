# Decision 0140: Independent expert Arabic persona signs the Arabic catalogue

| | |
|---|---|
| Status | Accepted |
| Date | 2026-11-29 |
| Owner | The owner |
| Decided by | The owner, 2026-11-29 |
| Amends | OPEN_ITEMS.md OI-09; TASKS.md S3 labels, S8 language sets, S10-T04/T07 and slice S10 gate; document 14 corresponding tasks, slice S10 gate, Arabic risk and OI-09; document 12 TST-118, TST-219 and slice S10 gate; document index. The OI-09 review requirement in documents 10 and 11 is governed by this record; their other criteria remain unchanged. |
| Purpose | Independent expert Arabic persona signs the Arabic catalogue. |

## Owner decision

The owner's 12:32 Doha wording supersedes the earlier same-day formal-editor requirement:

> Owner, 29 Nov. OI-09: the expert Arabic persona, from a maker other than the translator (Anthropic or OpenAI), IS the formal sign-off, recorded as model review. I do not need a named human editor to close S10; a native editor is an optional enhancement after go-live.

> Rule for every Arabic text (S3 labels, S8 language sets, S10-T04): native, meaning-based Arabic, never word for word, same numbers and meaning as the English; the persona checks this explicitly.

## Decision

1. The formal Arabic sign-off for OI-09 and S10-T04 belongs to a Gulf-Arabic expert persona from Anthropic or OpenAI whose maker differs from the translator's. Record the translator maker, reviewer maker, model, catalogue or language-set revision, scope and verdict. Record the sign-off as **model review**. Outputs reviewed this way must never be described as human-labelled or human-approved.
2. Apply the Arabic acceptance rule below to the actual S3 labels, S8 language sets and S10-T04 catalogue; the independent review covers every prepared text, not a sample.
3. A native Arabic editor is an optional post-go-live enhancement. The owner and a named human editor have no sign-off duty at the S10 gate. OI-09 records the chosen reviewer method. Completion of S10-T04 still requires the recorded review of the actual texts.
4. The formal model review is a recorded, independent review by the designated persona. The project's automated string-parity or decision gateway remains advisory under project rule 28.

References: OPEN_ITEMS OI-09, TASKS S10-T04, S3 labels, S8 language sets, document 12's Arabic tests and project rules 23, 28 and 35.

## Arabic acceptance rule

For every Arabic text, including S3 labels, S8 language sets and S10-T04, require native, meaning-based Arabic, never word for word, with the same numbers, units and meaning as the English. The independent persona checks each actual string in its screen or question context explicitly for this rule, Western digits, RTL layout and completeness. Record copy and screenshot scope. All other Arabic criteria refer to this rule. Plant a literal but misleading translation, changed number/unit/meaning, missing string, broken RTL and unsigned revision; each must fail its specific check. The automated string-parity or decision gateway is advisory and never approves.
