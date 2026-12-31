# Decision 0318: The declaration of the pay table

| | |
|---|---|
| Status | Accepted by the main advisor on 2026-12-31 with decision 0317, on the text of `41eccb0cb6cf`. It takes effect when this change is on the base branch. Item 7 stands: every invented declaration is tested before the build. No real use |
| Date | 2026-12-30 |
| Owner | The owner |
| Amends | Proposed text for decision 0241 item 9 and its item 2 field list, only for the pay block; TASKS.md S4-T03, the pay-declaration box; document 05 SYN-28 |
| Purpose | Propose a closed form for the pay declaration before the first pay step. No rule in force changes here. |
| Read first | Decision 0241 items 2, 7, 8 and 9; decision 0051 items 3, 4, 6 and 7; decision 0317 items 1 to 7; TASKS.md S4-T03; document 05 SYN-28 |

## Context

The direction of 30 December 2026 is to use the percentile figures as they
stand in the table. Net pay is basic plus allowances plus overtime minus
deductions. This record proposes how to declare those facts. It records no
confirmation of a real table. No real file was seen.

The pay box of S4-T03 asks for three declarations and who confirmed each.
Decision 0241 item 9 leaves their form open. The code has no such block.
The code references below describe the base, not an implemented change.

## Proposed decision

1. **The place: one top field.** Put `pay_declaration` at the top of the one
   adjacent `declared_format.json`. It belongs to the pay table only. It is
   not a new file, a setting, a mount or another reader.

   Today `read_declaration` in `calibration/declared.py` accepts only the
   three required fields and `further_tables`. `_further_tables` also has a
   closed list for each table entry. Either place needs a code change.
   A block inside the `salary_spread` entry would tie it directly to that
   table. But it would add a role-specific branch to the common table reader.
   A top field leaves every further-table entry as it is. We recommend that
   top field alone. A future parser must add exactly this field to its top
   list and carry it, unchanged and immutable, with `DeclaredFormat`.

   This is a proposed, narrow exception to the field list of decision 0241
   item 2. Until it is accepted, that list wins: the present reader refuses
   the new field with `declared_format_shape`. The three required fields
   keep their names, types and checks. The new block is required for pay,
   not for an operation that uses no pay table. Missing it must not become
   an empty default or an inferred confirmation.

2. **Three fields and their words.** The block has exactly these fields.
   Each field is an object with exactly `value` and `confirmed_by`.
   `confirmed_by` is an object with exactly `role`, `date` and `record`.
   These are strings, not nulls. No free text or extra key is allowed.

   - `percentile_method` has the single word `as_tabulated`. Use the declared
     percentile figures as they stand. Do not estimate them again. This word
     does not name or certify the table's own percentile estimator.
   - `net_meaning` has the single word
     `monthly_basic_plus_allowances_plus_overtime_minus_deductions`.
     For each month, net is basic plus allowances plus overtime minus
     deductions. Every part has the same declared monetary unit per month.
     This does not convert a unit or admit a new unit. `PayFormat` and
     `spread_series` keep their existing `QAR/month` check. It does not say
     that net minus basic is an allowance.
   - `absent_group_rule` has one of two words. An unknown word refuses.
     `refuse` keeps decision 0051 item 3 as it stands: an absent or
     suppressed required group stops with `PAY_SPREAD_UNAVAILABLE`.
     `nearest_wider_group_assumed` stands for decision 0317 items 1 to 7,
     which carry the direction of 30 December 2026: a wholly absent group
     takes the spread of the nearest wider group that the table supplies,
     in that record's one order, and each such use carries the internal mark
     `ASSUMED` of its item 5.

     Under both words a present group with a missing measure, or with an
     empty or suppressed amount, still refuses. No neighbouring group and
     no pooled percentile supplies a spread. The word selects the rule. It
     names no wider group and confirms none. With no wider group named in a
     confirmed form, an absent group stops with `PAY_SPREAD_UNAVAILABLE`,
     as in case C09 of decision 0317.

   For each field separately, `role` must be exactly `build_observer` or
   `build_advisor`. This is the proposed closed role list, not a grant of
   authority or a claim that either role has confirmed anything. A name,
   even an invented name, is not a role. There is no name field.
   `date` must be a real calendar date in the exact form `YYYY-MM-DD`.
   It must be on or before the UTC build date fixed before the build starts.
   It is the confirmation date, not the period of the pay table.
   The build date comes from the build context, never from this block.

   `record` is a stable record key in a closed repository index of accepted
   confirmation records. It is not a path, a URL or text to print. That
   record must carry this field's word, the role and the date. A non-empty
   string alone proves nothing. A later builder must provide the index and
   its invented stand-in before this form can be used. One record may carry
   all three confirmations; all three fields still name it separately.
   The build checks the match inside the sandbox and reveals no values.

3. **The table and the fit are different methods.** `FitSpec` names the
   estimator for measuring the finished world. Today `require_fit` asks for
   a non-empty estimator and the other fit declarations. In
   `calibration/fit.py`, `pay_outcomes` accepts `hyndman_fan_type7` alone for
   the spread fit. Keep both checks, their population, period, ratio and
   tolerance reference. This record changes none of them.

   The table's own estimator may be unknown. Using its stated figures as
   targets does not prove that its estimator equals the fit estimator.
   The comparison therefore makes an assumption. Write that assumption in
   the pre-run fit method record of decision 0051 item 6, beside `FitSpec`:
   the table is used as tabulated, its estimator is not known, and the fit
   measures the final world with its named estimator. Keep that record in
   the custodian plane under decision 0241 item 8. Do not add a fourth field
   or a private value to the release. A fit pass is only a pass under that
   assumption. It does not establish the missing source method. No tolerance
   changes. The source-method question of decision 0051's open item A2 is
   not claimed closed by this proposal.

4. **Three declaration codes, in order.** The future check uses these codes.
   It never prints a value, a path, a field's word or an input exception.
   Its outward message is the fixed code alone. Existing unrelated refusals
   keep their codes.

   - `declared_format_shape`: malformed declaration JSON, or a repeated
     field at any depth, including inside this block. The existing byte
     parser runs first. It must keep its duplicate-field check. Unknown
     fields outside this block keep this existing refusal too.
   - `PAY_DECLARATION_REQUIRED`: the block is absent, or any of its three
     fields is absent. Check absence before checking a present field.
   - `PAY_DECLARATION_INVALID`: a present block, field or confirmation has
     a wrong type; a word is unknown; or an extra key occurs in the block,
     a field or a confirmation. Also use it for a missing confirmation,
     missing role, date or record, an unknown role, a name used as a role,
     an empty or unmatched record, an invalid date, or a date after the
     build. A null block is invalid, not absent.

   In `wages/reference.py`, `_prepare` first keeps the `PAY_INPUT` check,
   `read_december_stock` and all that reader's refusals. It then keeps the
   comparison of `declared.sha256` with the stock's declared-format digest.
   A difference still raises `PAY_DECLARED_FORMAT` first. Insert the new
   pay-declaration check immediately after that comparison and before
   `require_fit(fit)`. It therefore precedes `spread_series(further.salary,
   ...)`, which first uses pay rows here. Admission of this block in the
   byte parser is not permission to read pay rows. The world orchestration
   must also check it before loading any pay-table row, within the existing
   sandbox steps of decision 0241 item 7. A later builder must prove both
   boundaries on invented inputs.

5. **The digest and an older stock.** `read_declaration` hashes the exact
   bytes it parses. The December stock is bound to that digest. Adding or
   changing this block changes those bytes. A stock built with the earlier
   declaration then fails `PAY_DECLARED_FORMAT` before the new pay check.
   Refuse that stock and build it again with the new declaration. Never
   carry it over, patch its digest or change its bytes in the pay step.
   Raw digests stay in the signed input record in the vault, as decision
   0241 item 8 requires. This proposal does not claim that the current
   sidecar storage has already moved there.

6. **What stays.** The three required declaration fields and every
   further-table entry keep their present contract. Only the top field
   proposed in item 1 extends the list. Every sandbox and file-access rule
   stays. The gender confirmation and required pay mapping of decision
   0241 item 9 are separate and unchanged. `GENDER_DECLARATION_REQUIRED`
   and `unconfirmed_mapping` keep their purpose. This block confirms
   neither one. Exact original-cell net medians, `rounded_median`, all
   tolerances and every privacy rule stay. No number, program, test,
   contract, pin or acceptance box changes with this paper.

7. **Before use.** Another maker must read this proposal independently.
   It must be accepted, and the invented examples below must be green,
   before one line of product code follows it. Decision 0317 must be
   accepted with it or before it, because one of its words stands for it.
   The later code also needs green invented cases for every branch here,
   with planted guards, the digest boundary and the two pay-row boundaries.
   This paper's small example reader is only a reading aid. It proves no product behaviour.
   Whether the real declaration can carry these words is NOT KNOWN here.
   No real declaration was opened. No approval or confirmation is claimed.

## Invented examples

All cases below are invented. The build date in this exercise is
`2026-12-30` UTC. The other declaration fields, stock digest, fit inputs and
sandbox checks are assumed valid. `PASS` means only that this new check
passes. It is not a build or fit pass.

The invented index has only `invented-pay-confirmation`. For each field in
item 2 it carries that field's allowed word, role `build_observer` and date
`2026-12-30`. For absent_group_rule that word is `refuse`; in the case
rule_wider alone the index carries `nearest_wider_group_assumed`. This index
is not a real confirmation record or an accepted record. Only the reading
aid uses it. All table cases start from `whole` and change only the stated
input. The three bad JSON texts replace that case in the table; they do not
add a second change.

| case | what the block says | what the build does |
|---|---|---|
| whole | All three fields and confirmations are whole | `PASS` |
| block_missing | No block | `PAY_DECLARATION_REQUIRED` |
| percentile_missing | No percentile_method | `PAY_DECLARATION_REQUIRED` |
| meaning_missing | No net_meaning | `PAY_DECLARATION_REQUIRED` |
| rule_missing | No absent_group_rule | `PAY_DECLARATION_REQUIRED` |
| percentile_unknown | percentile_method has invented_method | `PAY_DECLARATION_INVALID` |
| meaning_unknown | net_meaning has invented_meaning | `PAY_DECLARATION_INVALID` |
| rule_unknown | absent_group_rule has invented_fallback | `PAY_DECLARATION_INVALID` |
| rule_wider | absent_group_rule has nearest_wider_group_assumed, and its record carries that word | `PASS` |
| rule_wider_unmatched | absent_group_rule has nearest_wider_group_assumed, but its record carries refuse | `PAY_DECLARATION_INVALID` |
| block_extra | Block has an extra key | `PAY_DECLARATION_INVALID` |
| field_extra | net_meaning has an extra key | `PAY_DECLARATION_INVALID` |
| confirmation_extra | net_meaning confirmation has an extra key | `PAY_DECLARATION_INVALID` |
| confirmation_missing | net_meaning has no confirmation | `PAY_DECLARATION_INVALID` |
| role_missing | net_meaning confirmation has no role | `PAY_DECLARATION_INVALID` |
| role_name | net_meaning role is invented_person | `PAY_DECLARATION_INVALID` |
| date_missing | net_meaning confirmation has no date | `PAY_DECLARATION_INVALID` |
| date_future | net_meaning confirmation date is 2026-12-31 | `PAY_DECLARATION_INVALID` |
| date_invalid | net_meaning confirmation date is 2026-02-30 | `PAY_DECLARATION_INVALID` |
| record_missing | net_meaning confirmation has no record | `PAY_DECLARATION_INVALID` |
| record_unknown | net_meaning record is invented-unknown | `PAY_DECLARATION_INVALID` |
| block_null | Block is null | `PAY_DECLARATION_INVALID` |
| field_null | net_meaning is null | `PAY_DECLARATION_INVALID` |
| confirmation_null | net_meaning confirmation is null | `PAY_DECLARATION_INVALID` |
| field_twice | percentile_method occurs twice in the JSON text | `declared_format_shape` |

### Invented JSON: whole

This JSON is invented.

```json
{
  "pay_declaration": {
    "percentile_method": {"value": "as_tabulated", "confirmed_by": {"role": "build_observer", "date": "2026-12-30", "record": "invented-pay-confirmation"}},
    "net_meaning": {"value": "monthly_basic_plus_allowances_plus_overtime_minus_deductions", "confirmed_by": {"role": "build_observer", "date": "2026-12-30", "record": "invented-pay-confirmation"}},
    "absent_group_rule": {"value": "refuse", "confirmed_by": {"role": "build_observer", "date": "2026-12-30", "record": "invented-pay-confirmation"}}
  }
}
```

### Invented JSON: percentile_missing

This JSON is invented.

```json
{
  "pay_declaration": {
    "net_meaning": {"value": "monthly_basic_plus_allowances_plus_overtime_minus_deductions", "confirmed_by": {"role": "build_observer", "date": "2026-12-30", "record": "invented-pay-confirmation"}},
    "absent_group_rule": {"value": "refuse", "confirmed_by": {"role": "build_observer", "date": "2026-12-30", "record": "invented-pay-confirmation"}}
  }
}
```

### Invented JSON: rule_unknown

This JSON is invented.

```json
{
  "pay_declaration": {
    "percentile_method": {"value": "as_tabulated", "confirmed_by": {"role": "build_observer", "date": "2026-12-30", "record": "invented-pay-confirmation"}},
    "net_meaning": {"value": "monthly_basic_plus_allowances_plus_overtime_minus_deductions", "confirmed_by": {"role": "build_observer", "date": "2026-12-30", "record": "invented-pay-confirmation"}},
    "absent_group_rule": {"value": "invented_fallback", "confirmed_by": {"role": "build_observer", "date": "2026-12-30", "record": "invented-pay-confirmation"}}
  }
}
```

### Invented JSON: role_missing

This JSON is invented.

```json
{
  "pay_declaration": {
    "percentile_method": {"value": "as_tabulated", "confirmed_by": {"role": "build_observer", "date": "2026-12-30", "record": "invented-pay-confirmation"}},
    "net_meaning": {"value": "monthly_basic_plus_allowances_plus_overtime_minus_deductions", "confirmed_by": {"date": "2026-12-30", "record": "invented-pay-confirmation"}},
    "absent_group_rule": {"value": "refuse", "confirmed_by": {"role": "build_observer", "date": "2026-12-30", "record": "invented-pay-confirmation"}}
  }
}
```

## Amended passages

PROPOSED TEXT only. None of the target files below changes with this draft.
No box is ticked. The old words are copied exactly from the base.

### Decision 0241 item 9

Exact old words:

```text
9. **Gender and pay keep their own confirmations.** Whenever gender is drawn, the same confirmed gender declaration must pass through December and the pay step. Today the pay step does not pass it. A missing confirmation for drawn gender refuses with `GENDER_DECLARATION_REQUIRED`. When a required pay mapping is unconfirmed, the build must stop with the selector's `unconfirmed_mapping` gap code; today the selector only notes that gap. This record gives neither confirmation a form and admits no file for it.
```

Exact new words:

```text
9. **Gender and pay keep their own confirmations.** Whenever gender is drawn, the same confirmed gender declaration must pass through December and the pay step. Today the pay step does not pass it. A missing confirmation for drawn gender refuses with `GENDER_DECLARATION_REQUIRED`. When a required pay mapping is unconfirmed, the build must stop with the selector's `unconfirmed_mapping` gap code; today the selector only notes that gap. This record gives neither confirmation a form and admits no file for it. The pay table also needs the top-level pay_declaration block defined by decision 0318 items 1 to 4, in the same adjacent declaration and with no new file. For this block alone, that record extends the field list of item 2. The block states percentile_method, net_meaning and absent_group_rule, each with its own role, date and confirmation record. It confirms neither gender nor a required pay mapping. Before any pay row is used the block must pass that record's closed checks; the existing PAY_DECLARED_FORMAT digest refusal comes first at _prepare. An older stock whose declaration digest differs is refused and built again.
```

### TASKS.md S4-T03, the pay-declaration box

This is only the first box in the amendment called
"placement of the open rows, 2026-12-25". The other boxes stay word for word.

Exact old words:

```text
[ ] before the first pay step the declaration of the calibration set names the percentile method of the pay spread, the meaning of the pay and the rule for groups that the table does not cover, and who confirmed each; a missing one refuses the build by its closed code, and no value stands in a message (decision 0051 items 1 to 8, decision 0241 item 9);
```

Exact new words:

```text
[ ] before the first pay step the one adjacent declaration of the calibration set holds the top-level pay_declaration block of decision 0318 items 1 to 4: percentile_method is as_tabulated, net_meaning is monthly_basic_plus_allowances_plus_overtime_minus_deductions and absent_group_rule is refuse or nearest_wider_group_assumed, the second under decision 0317 items 1 to 7 with its internal mark ASSUMED at every use, each with a closed role, a date no later than the build and a record carrying its confirmation; before any pay row is used a missing or invalid block refuses with that record's closed code, repeated fields keep declared_format_shape, and no value stands in a message; _prepare checks it after PAY_DECLARED_FORMAT and before require_fit, and a stock with the old declaration digest is refused and built again (decision 0051 items 1 to 8, decision 0241 item 9);
```

### Document 05 at SYN-28

One new sentence, to append to the requirement text after its present last
sentence; the verification cell stays unchanged:

```text
Before any pay row is used, the one adjacent declaration must pass the pay_declaration checks of decision 0318 items 1 to 4, with the declaration digest bound to the December stock as item 5 requires and every exact median and tolerance unchanged.
```

## Open points and limits

- This proposal's confirmation roles need acceptance. Their names grant no
  new right to read a file. The present private-file limits win throughout.
- Decision 0317 items 2 and 7 ask that the declaration name each supplied
  wider group and its scope in a confirmed form. This block has no field for
  that. A separate accepted decision must admit one before a wider group is
  used; the word alone lifts no refusal.
- The real declaration's ability to state these words is unknown. No value
  or source estimator is inferred from it.
- The later builder must wire the immutable block, confirmation index and
  fixed build date through the existing sandbox. That work is not here.
- Decision 0051 open item A2 asks for a source percentile estimator. This
  paper supplies no such estimator. Until an accepted record settles the
  assumption in item 3, no implementation may treat the missing method as
  confirmed. This is the stricter reading of the present open item.

## Sources

- The direction of 30 December 2026, as supplied in this task's brief, for
  using the tabulated figures and the monthly net identity.
- [Decision 0241](0241-what-the-world-build-may-read-of-the-owners-calibration-set.md),
  items 2, 7, 8 and 9, for the single declaration, fields, sandbox, digests
  and the confirmations that remain separate.
- [Decision 0051](0051-the-december-pay-reference.md), items 3, 4, 6 and 7
  and open item A2, for absent groups, pay units, fit and the December seam.
- [Decision 0317](0317-a-pay-group-that-the-table-does-not-hold.md), items 1
  to 7 and case C09, for the wider group, its order and the mark `ASSUMED`.
- [TASKS.md](../../TASKS.md), S4-T03, amendment "placement of the open rows,
  2026-12-25"; [document 05](../05_SYNTHETIC_WORLD_AND_SIMULATION.md), SYN-28.
- [declared.py](../../custodian/src/eii_custodian/worldgen/calibration/declared.py),
  `read_declaration`, `_parse_object`, `_unique_object` and `_further_tables`.
- [reference.py](../../custodian/src/eii_custodian/worldgen/wages/reference.py),
  `_prepare`; [levels.py](../../custodian/src/eii_custodian/worldgen/wages/levels.py),
  `PayFormat`, `FitSpec`, `require_fit` and `spread_series`;
  [fit.py](../../custodian/src/eii_custodian/worldgen/calibration/fit.py),
  `pay_outcomes`. These are code sources, not proof of a future check.
