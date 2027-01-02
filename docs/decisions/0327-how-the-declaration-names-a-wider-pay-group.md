# Decision 0327: How the declaration names a wider pay group

| | |
|---|---|
| Status | Proposed |
| Date | 2026-12-31 |
| Owner | Project proposal |
| Amends if accepted | Decision 0318 item 2 and its open point about the wider group, only as shown under Amended passages |
| Does not amend | Decision 0317; decision 0318 items 1 and 3 to 7; any program, test, number, tolerance, gate or privacy rule |
| Purpose | Propose a closed way to name a wider series that the pay table supplies |
| Read first | Decision 0317 items 1 to 7 and C09; decision 0318 items 1 to 7 and Open points and limits; decision 0241 items 2, 7, 8 and 9; TASKS.md S4-T03 |

## Context

The direction of 30 December 2026 is carried by decisions 0317 and 0318.
Decision 0317 fixes three wider scopes. Decision 0318 gives no field that
names a supplied group at those scopes. Its rule word alone lifts no refusal.
This paper proposes that missing form. It changes no rule in force.

No real table, declaration, settings folder, results folder or sign-in file
was opened. Which form the real table uses is **NOT KNOWN** here. Whether it
supplies a wider series is **NOT KNOWN**. Whether anyone can confirm such a
series is **NOT KNOWN** too. Every example below is invented.

## Proposed decision

1. **A table must supply its own wider series.** A pay row carries words
   for occupation group, activity and size. Each column has a declared kind.
   `_further_tables` checks those column declarations. It does not give a
   cell word a wider meaning. `spread_series` needs exactly one column of
   each required kind. It maps size words to four exact size bands. It then
   matches the occupation, activity and mapped size to a needed exact key.

   There are three possible ways to represent a wider scope. None is known
   to be the form of the real table.

   - A word in a column may mean all its members. Today an unknown size
     word either fails the loader's `codes` check or, if its form passes,
     fails `PAY_CELL_MAPPING` in `spread_series`. All-size is not a fifth
     exact band. The loader accepts an activity section or `*`, but an
     unknown activity word fails `codes`. It accepts only a single digit
     for occupation group; an all-occupation word fails `codes`. Even an
     accepted `*` activity has no wider-group route in `spread_series`.
     It is matched literally, not expanded. Rows outside needed exact keys
     are ignored there. They do not supply a missing key.
   - An empty cell may be intended to mean all members. Today the loader's
     `codes` check rejects it in each of these three columns. If passed
     directly to `spread_series`, an empty size has no mapping and refuses
     `PAY_CELL_MAPPING`. Empty occupation or activity is matched literally;
     it supplies no ordinary needed exact key. A blank is no wildcard.
   - There may be no row at that wider scope. That supplies no series.
     No code may make one by pooling rows. Today a needed key with no basic
     or net series refuses `PAY_SPREAD_UNAVAILABLE`.

   This proposal admits only an explicit, non-empty table word for a wider
   column. It does not assign a meaning to an empty cell or a missing row.
   A later reader needs a narrow, tested route for declared wider words.
   Until that code is accepted, the present loader and refusals still win.
   Ordinary exact words keep all their present checks. A real table that
   uses blanks cannot use this form without a further accepted decision.

2. **Put one optional list inside `pay_declaration`.** Call it
   `wider_groups`. This is the recommended place. The other choice is a
   part inside the `salary_spread` entry of `further_tables`. That would
   tie the part directly to the table, but would change the common table
   entry and split the pay confirmations between two places. The top pay
   block already belongs only to that one pay table. Keep its confirmations
   together. Leave every further-table entry as it is.

   Keep the three required fields of decision 0318 item 2. Only
   `wider_groups` is optional. It is a list, not null. Each entry has exactly
   `step`, `table_key` and `confirmed_by`. No other key is allowed.
   `step` is an integer, not a boolean, and is exactly 1, 2 or 3.
   `table_key` has exactly `occupation_group`, `activity` and `size`.
   Each is a non-empty string copied exactly from that column of the table.
   Do not trim, fold, translate or match a similar word.

   The key names are column kinds, not private column headings. A retained
   column names the child's ordinary exact group. A widened column names
   the table's own all-members series. Step 1 widens size alone. Step 2
   widens activity and size. Step 3 widens all three. The step fixes the
   whole scope of decision 0317 item 3. No members list, amount, count,
   reason, label, path or free-text field is allowed. A string names a
   table token only; it is not a place for an explanation.

   `confirmed_by` has exactly the string fields `role`, `date` and `record`.
   Keep decision 0318 item 2's roles, calendar-date check, fixed UTC build
   date and closed accepted-record index. A confirmation must cover this
   entry's step, its complete scope and its exact table key. It must agree
   with the admitted confirmation record. One record may confirm several
   entries; each still carries its own confirmation. Different entries
   need not have the same date or role. Two claims for the same entry must
   agree; a conflicting record does not provide a second choice.

   The index must contain no private table word. Its public record key,
   role, date and closed step may be checked there. The private key and
   the table's scope are checked only inside the sandbox. Their binding
   belongs in the existing signed input record in the vault under decision
   0241 item 8. This admits no new private input file or reader. If that
   existing mechanism cannot prove the scope and binding, the mapping is
   unconfirmed and refuses `unconfirmed_mapping`. A declaration's assertion
   alone does not prove that a word means all members.

3. **An absent list is not a parent.** With `absent_group_rule.value` equal
   to `refuse`, `wider_groups` must be absent. Even an empty list is refused
   with `PAY_DECLARATION_INVALID`. With `nearest_wider_group_assumed`, an
   absent list and an empty list both name no wider group. Neither is an
   error by itself. An absent exact group then still stops with
   `PAY_SPREAD_UNAVAILABLE`, as in decision 0317 C09. No default parent is
   supplied. A valid exact group still uses its own series.

4. **Keep the refusal order.** The byte parser runs first. Malformed JSON
   and a repeated field at any depth keep `declared_format_shape`.
   The stock read and all its refusals stay. In `_prepare`, a digest
   difference still stops with `PAY_DECLARED_FORMAT` before the pay check.
   Next check for the block and its three required fields. Absence keeps
   `PAY_DECLARATION_REQUIRED`. The optional list is never a fourth required
   field. Next check all present declaration shapes and confirmations with
   `PAY_DECLARATION_INVALID`. These checks precede `require_fit` and every
   pay-row load, at both boundaries of decision 0318 item 4.

   Use the following order within the new part. Check shape and closed
   values, then confirmations, then ties visible from the declaration.
   After that, the existing fit and input checks stay in their order.
   When the sandbox reads the table, check mapping and scope before using
   a named series. The wider-word route must not bypass any existing table
   validation. A mapping fault found at that load stops there. A later
   series fault stops at spread selection. Neither reaches the draw.

   | Fault | Code | Where it can be found | Stop point in decision 0318 item 4 |
   |---|---|---|---|
   | Unknown step, including zero, a string or a boolean | `PAY_DECLARATION_INVALID` | Declaration alone | Present-field check after required fields, before `require_fit` and pay-row loading |
   | Wrong type, missing entry key, extra key or empty token | `PAY_DECLARATION_INVALID` | Declaration alone | Same present-field check |
   | Missing or invalid confirmation; unknown record; date, role or scope claim differs from its accepted record | `PAY_DECLARATION_INVALID` | Declaration plus its closed confirmation record; no table needed | Confirmation part of that check |
   | Two confirmations for the same entry differ | `PAY_DECLARATION_INVALID` | Declaration and confirmation record | Confirmation part of that check; repeated JSON keys stop earlier with `declared_format_shape` |
   | An entry is repeated with the same key and step | `PAY_DECLARATION_INVALID` | Declaration alone | Present-field check; this is a repeated declaration, not two supplied keys |
   | Two different keys compete at one step for the same child | `PAY_SPREAD_UNAVAILABLE` | Declaration alone when retained columns match; otherwise table mapping reveals it | After declaration shape and confirmation checks, or at the table mapping check, before either candidate's amounts are chosen |
   | One word in one column names two scopes or groups | `unconfirmed_mapping` | Declaration alone if it assigns both meanings; otherwise table and confirmed mapping | After declaration checks, at mapping, before series use |
   | A declared wider word does not occur in its table column | `unconfirmed_mapping` | Only when the table is read | Mapping check before series use |
   | A wider word is also an ordinary exact-group name in the same column | `unconfirmed_mapping` | Table and exact-group mapping; declaration alone does not prove it | Mapping check before series use |
   | A wider group's scope is only part of its step, or cannot be proved | `unconfirmed_mapping` | Confirmed scope and table mapping | Mapping check before series use; no partial scope is promoted |
   | Words occur, but no rows hold their full declared tuple | `PAY_SPREAD_UNAVAILABLE` | Only when the table is read | Named-series selection; this is a broken named parent, not an unnamed step |
   | Named series has an empty or suppressed amount, or lacks one measure | `PAY_SPREAD_UNAVAILABLE` | Only when the table is read | Existing table validation first; if admitted, spread selection stops with this code |
   | Named series is partial, duplicated or falling, or has an unsupported unit | `PAY_SPREAD_INVALID` | Only when the table is read | Existing table validation first; if admitted, spread selection stops with this code |

   Ties are per child, not a ban on separate groups for different children.
   At step 1 compare the retained occupation and activity. At step 2 compare
   the retained occupation. At step 3 no column is retained. Two different
   keys with those same retained parts are a tie. Do not choose by label,
   amount or fit. A token used in two different columns is not ambiguous
   for that reason alone; each column gives it its own meaning.

   A conflict between the declaration and the record is an invalid
   confirmation. A record that matches the declaration but does not prove
   full scope is an unconfirmed mapping. This separates the two refusals.
   No new refusal code is needed: the existing codes cover shape,
   confirmation, mapping, ties and series faults. Existing earlier loader
   codes, including `codes`, `amounts` and `one_row_per_cell`, still win
   when they apply. The series codes above do not rename an earlier fault.

5. **No silent skipped step.** Try the exact group first. Only a wholly
   absent exact group enters the fixed order of decision 0317 item 3.
   A step with no declared applicable group has the closed internal state
   `NO_NAMED_GROUP`. Record the step and try the next one. A named group
   that fails has the closed internal state `NAMED_GROUP_REFUSED`, the step
   and the fixed refusal code. Stop there. A declared group with no rows
   is in this second state. Do not quietly treat it as a missing declaration.

   These states are entries in a closed build-internal report, not new
   outward codes. They contain no table word, key, amount, row position or
   person key. They allow an internal reader to tell absence from failure.
   The report stays in the vault and admits no new intake file or reader.
   A successful wider use keeps exactly decision 0317 item 5's `ASSUMED`,
   step and count of jobs. Do not add a table label to that mark or count
   jobs at a skipped or refused step. The current closed reference checks
   gain no field through this paper.

6. **Keep every private word inside the vault.** Real table tokens in the
   declaration stay there and in sandbox memory. They stand in no message,
   log, report, release or repository file, including a confirmation index.
   The existing signed record may bind their declaration bytes by digest;
   it must not copy their words. Raw digests also stay in that vault record.
   Outward failures give only the fixed code, as decision 0318 item 4 says.
   Neither the step states nor assumed-job counts leave the vault.
   The invented `SYN-` words below come from no real file.

7. **Keep the construction and every guard.** Exact groups come first.
   Keep all three steps in their fixed order. Take basic and net from one
   supplied group. Never pool rows or use a neighbour. Keep ranks within
   each original child, exact interpolation, flat tails and money rounding.
   Keep compatible Public means, the original exact net medians repaired
   last, the fit method and criteria, the floor, every tolerance and every
   privacy and security rule. A fit failure never starts another search.
   Decision 0318 item 5's exact-byte digest rule is unchanged. A change to
   this list requires a new stock, not a patched digest or a reused stock.

8. **Before use, obtain a separate independent read and acceptance.**
   A maker other than this writer must read this proposal. It must be
   accepted, and the invented cases must be green, before one line of code
   follows it. The later implementation needs planted tests at every
   refusal and both pay-row boundaries. This paper's reading aid proves
   no product behaviour or fit pass. It rests on no work in another clone.
   No independent approval of this proposal is claimed here.

   Whether the real table supplies any wider group, or anyone can confirm
   one, remains **NOT KNOWN**. With none, the build stops as today on an
   absent needed group. With an unconfirmed mapping it stops with
   `unconfirmed_mapping`. No real file is opened to answer these questions.

## Invented examples

Every case, token, record and table state here is invented. The fixed
invented build date is `2026-12-31` UTC. `SYN-occ-a`, `SYN-act-a` and
`SYN-size-a` stand for already valid ordinary child words in this exercise.
They do not claim to pass today's real vocabulary checks. The exact group
has no rows unless the table says `exact valid` or `exact empty`.
`valid` means one whole basic-and-net pair at the declared key. It has the
confirmed full scope, meaning, percentiles, unit, period and population.
The earlier loader checks, stock digest and fit inputs are valid in these
small cases. `broken series` below is a falling series after those checks.
There is no amount in an example.

The invented closed index admits only `SYN-confirmation`. It confirms the
three original allowed words, and each full step with its stated key, role
`build_observer` and date `2026-12-30`. It never confirms a partial scope.
`record mismatch` means only that the entry uses `SYN-unmatched` instead.
`word ambiguous`, `word missing`, `exact collision` and `partial scope`
are invented results of the sandbox mapping check, not guesses from a word.
`tuple absent` means every token occurs but the complete key has no rows.

For the short table recipes, start with the whole `good_step1` block below.
`step 2` also uses `SYN-all-activities` in activity. `step 3` also uses
`SYN-all-occupations` in occupation. `absent list`, `empty list` and
`refuse no list` change only what their words say. `refuse with list`
changes only the rule word, with its valid matching confirmation.
`tie` adds a distinct `SYN-other-all-sizes` key at step 1 with a valid
confirmation. `duplicate` repeats that step 1 entry. `confirmation absent`
removes only the entry's `confirmed_by`. `confirmation differs` changes
only its date to `2026-12-29`. `JSON` selects the whole named block.
`USE_EXACT` and `USE_STEP_1` to `USE_STEP_3` are reading-aid outcomes only.
They are not new product codes or a fit pass.

| Case | What the declaration says | What the invented table holds | What the build does |
|---|---|---|---|
| W01 invented | JSON good_step1 | valid | `USE_STEP_1` |
| W02 invented | step 2 | valid | `USE_STEP_2` |
| W03 invented | step 3 | valid | `USE_STEP_3` |
| W04 invented | refuse no list | exact valid | `USE_EXACT` |
| W05 invented | JSON bad_refuse | valid | `PAY_DECLARATION_INVALID` |
| W06 invented | empty list | no parent | `PAY_SPREAD_UNAVAILABLE` |
| W07 invented | absent list | no parent | `PAY_SPREAD_UNAVAILABLE` |
| W08 invented | JSON bad_step | valid | `PAY_DECLARATION_INVALID` |
| W09 invented | tie | valid | `PAY_SPREAD_UNAVAILABLE` |
| W10 invented | step 1 | word ambiguous | `unconfirmed_mapping` |
| W11 invented | step 1 | word missing | `unconfirmed_mapping` |
| W12 invented | step 1 | exact collision | `unconfirmed_mapping` |
| W13 invented | step 1 | partial scope | `unconfirmed_mapping` |
| W14 invented | JSON bad_confirmation | valid | `PAY_DECLARATION_INVALID` |
| W15 invented | confirmation differs | valid | `PAY_DECLARATION_INVALID` |
| W16 invented | record mismatch | valid | `PAY_DECLARATION_INVALID` |
| W17 invented | duplicate | valid | `PAY_DECLARATION_INVALID` |
| W18 invented | step 1 | tuple absent | `PAY_SPREAD_UNAVAILABLE` |
| W19 invented | step 1 | missing measure | `PAY_SPREAD_UNAVAILABLE` |
| W20 invented | step 1 | suppressed amount | `PAY_SPREAD_UNAVAILABLE` |
| W21 invented | step 1 | broken series | `PAY_SPREAD_INVALID` |
| W22 invented | step 1 | exact valid | `USE_EXACT` |
| W23 invented | step 1 | exact empty | `PAY_SPREAD_UNAVAILABLE` |
| W24 invented | refuse no list | no parent | `PAY_SPREAD_UNAVAILABLE` |
| W25 invented | refuse empty list | exact valid | `PAY_DECLARATION_INVALID` |

### good_step1 — invented whole block

Every word and record in this JSON example is invented.

```json
{
  "pay_declaration": {
    "percentile_method": {"value": "as_tabulated", "confirmed_by": {"role": "build_observer", "date": "2026-12-30", "record": "SYN-confirmation"}},
    "net_meaning": {"value": "monthly_basic_plus_allowances_plus_overtime_minus_deductions", "confirmed_by": {"role": "build_observer", "date": "2026-12-30", "record": "SYN-confirmation"}},
    "absent_group_rule": {"value": "nearest_wider_group_assumed", "confirmed_by": {"role": "build_observer", "date": "2026-12-30", "record": "SYN-confirmation"}},
    "wider_groups": [
      {"step": 1, "table_key": {"occupation_group": "SYN-occ-a", "activity": "SYN-act-a", "size": "SYN-all-sizes"}, "confirmed_by": {"role": "build_observer", "date": "2026-12-30", "record": "SYN-confirmation"}}
    ]
  }
}
```

### bad_step — invented whole block

Every word and record in this JSON example is invented. The step is unknown.

```json
{
  "pay_declaration": {
    "percentile_method": {"value": "as_tabulated", "confirmed_by": {"role": "build_observer", "date": "2026-12-30", "record": "SYN-confirmation"}},
    "net_meaning": {"value": "monthly_basic_plus_allowances_plus_overtime_minus_deductions", "confirmed_by": {"role": "build_observer", "date": "2026-12-30", "record": "SYN-confirmation"}},
    "absent_group_rule": {"value": "nearest_wider_group_assumed", "confirmed_by": {"role": "build_observer", "date": "2026-12-30", "record": "SYN-confirmation"}},
    "wider_groups": [
      {"step": 4, "table_key": {"occupation_group": "SYN-occ-a", "activity": "SYN-act-a", "size": "SYN-all-sizes"}, "confirmed_by": {"role": "build_observer", "date": "2026-12-30", "record": "SYN-confirmation"}}
    ]
  }
}
```

### bad_confirmation — invented whole block

Every word and record in this JSON example is invented. Only the wider
entry's confirmation is absent. The original three confirmations are valid.

```json
{
  "pay_declaration": {
    "percentile_method": {"value": "as_tabulated", "confirmed_by": {"role": "build_observer", "date": "2026-12-30", "record": "SYN-confirmation"}},
    "net_meaning": {"value": "monthly_basic_plus_allowances_plus_overtime_minus_deductions", "confirmed_by": {"role": "build_observer", "date": "2026-12-30", "record": "SYN-confirmation"}},
    "absent_group_rule": {"value": "nearest_wider_group_assumed", "confirmed_by": {"role": "build_observer", "date": "2026-12-30", "record": "SYN-confirmation"}},
    "wider_groups": [
      {"step": 1, "table_key": {"occupation_group": "SYN-occ-a", "activity": "SYN-act-a", "size": "SYN-all-sizes"}}
    ]
  }
}
```

### bad_refuse — invented whole block

Every word and record in this JSON example is invented. The `refuse` word
has its matching invented confirmation. Only the forbidden list is wrong.

```json
{
  "pay_declaration": {
    "percentile_method": {"value": "as_tabulated", "confirmed_by": {"role": "build_observer", "date": "2026-12-30", "record": "SYN-confirmation"}},
    "net_meaning": {"value": "monthly_basic_plus_allowances_plus_overtime_minus_deductions", "confirmed_by": {"role": "build_observer", "date": "2026-12-30", "record": "SYN-confirmation"}},
    "absent_group_rule": {"value": "refuse", "confirmed_by": {"role": "build_observer", "date": "2026-12-30", "record": "SYN-confirmation"}},
    "wider_groups": [
      {"step": 1, "table_key": {"occupation_group": "SYN-occ-a", "activity": "SYN-act-a", "size": "SYN-all-sizes"}, "confirmed_by": {"role": "build_observer", "date": "2026-12-30", "record": "SYN-confirmation"}}
    ]
  }
}
```


## Amended passages

**PROPOSED TEXT ONLY.** Decision 0318 is unchanged. These exact replacements
apply only after independent review and acceptance of this proposal.
No passage of decision 0317 is changed.

### Decision 0318, item 2

Exact old words:

```markdown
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
```

Exact new words:

```markdown
2. **Three required fields and one optional list.** The block has the
   three required fields below and the optional `wider_groups` list.
   Each required field is an object with exactly `value` and `confirmed_by`.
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

   `wider_groups` is a list inside this block. It must be absent with
   `refuse`; even an empty list then refuses `PAY_DECLARATION_INVALID`.
   With `nearest_wider_group_assumed`, an absent or empty list names no
   wider group. Neither is an error alone. An absent needed group still
   refuses `PAY_SPREAD_UNAVAILABLE`, as in decision 0317 C09.

   Each entry has exactly `step`, `table_key` and `confirmed_by`. `step`
   is an integer, not a boolean, and is exactly 1, 2 or 3 of decision 0317
   item 3. `table_key` has exactly `occupation_group`, `activity` and `size`.
   Each is a non-empty string, equal to that column's own word in the
   supplied table. A retained column names the child's exact group. A
   widened column names all members of that split. Step 1 widens size;
   step 2 widens activity and size; step 3 widens all three. An empty cell
   or a missing row cannot name a parent. No amount, count, reason, members
   list or free text is allowed. Every unlisted key refuses.

   Each entry's `confirmed_by` has exactly `role`, `date` and `record`,
   under the same role, date and accepted-record checks above. It confirms
   the whole step scope and the exact table key, not merely the rule word.
   Declaration shape and confirmation faults refuse
   `PAY_DECLARATION_INVALID`, after required-field checks and before
   `require_fit` and pay-row loading. Duplicate JSON fields keep
   `declared_format_shape`. Two distinct parent keys at one step for one
   child are a tie and refuse `PAY_SPREAD_UNAVAILABLE` after those checks.
   A repeated entry is invalid. Missing table words, ambiguous words,
   exact-name collisions and partial or unproved scopes refuse
   `unconfirmed_mapping` at the sandbox mapping check before series use.
   Named missing or broken series keep decision 0317's codes and stop;
   they are never skipped as unnamed steps.

   No private table word enters the repository index. The existing signed
   input record in the vault binds the declaration and table bytes without
   copying their words. Scope and key are checked inside the sandbox. If
   the existing confirmation mechanism cannot prove this without a new
   private input, refuse `unconfirmed_mapping`. Admit no new file or reader.
   Decision 0327 items 1 to 8 give the full form, refusal order, internal
   states, privacy limits and prerequisites. Its invented cases are not
   evidence about a real table. Decision 0318 item 5's digest rule stays.
```

### Decision 0318, Open points and limits, wider-group point

Exact old words:

```markdown
- Decision 0317 items 2 and 7 ask that the declaration name each supplied
  wider group and its scope in a confirmed form. This block has no field for
  that. A separate accepted decision must admit one before a wider group is
  used; the word alone lifts no refusal.
```

Exact new words:

```markdown
- Decision 0327 items 1 to 8 propose the optional `wider_groups` list for
  the supplied groups and full scopes of decision 0317 items 2 and 7.
  Its independent read, acceptance and green invented cases must come
  before code uses it. The rule word alone still lifts no refusal. Whether
  the real table supplies any wider group, or one can be confirmed, is
  NOT KNOWN. Without one, an absent needed group still stops as today.
```


## Open points and limits

- The real table's form and wider-series coverage remain unknown. Nothing
  here confirms a real mapping, group, scope or source method.
- Decision 0051 open item A2 and decision 0318 item 3 keep the source-method
  question open. A wider group does not close it.
- A private token cannot be put into a repository confirmation record to
  make confirmation easier. If the existing sandbox mechanism cannot prove
  the scope, the stricter private-file limit wins and the build refuses.
- No current loader or reference builder is claimed to accept this list.
  Product implementation and its independent review are later work.

## Sources

- The direction of 30 December 2026, as carried by the two records below.
- [Decision 0317](0317-a-pay-group-that-the-table-does-not-hold.md), items
  1 to 7 and C01 to C16, for the exact-first rule, the three scopes,
  unavailable and invalid series, ties, internal marks and prerequisites.
- [Decision 0318](0318-the-declaration-of-the-pay-table.md), items 1 to 7
  and Open points and limits, for the existing form, confirmations,
  refusal order, two pay-row boundaries and digest rule.
- [Decision 0241](0241-what-the-world-build-may-read-of-the-owners-calibration-set.md),
  items 2, 7, 8 and 9, for the closed intake, sandbox and signed vault record.
- [Decision 0051](0051-the-december-pay-reference.md), items 1 to 8 and
  open item A2, for the unchanged construction, fit, median and scope limits.
- [TASKS.md](../../TASKS.md), S4-T03, amendment on placement of the open rows;
  [implementation plan](../14_IMPLEMENTATION_PLAN.md), slice S4.
- [declared.py](../../custodian/src/eii_custodian/worldgen/calibration/declared.py),
  `_further_tables` and `read_declaration`, for column kinds and closed fields.
- [further.py](../../custodian/src/eii_custodian/worldgen/calibration/further.py),
  `_valid` and `_load_one`, for the current cell-word checks and earlier refusals.
- [levels.py](../../custodian/src/eii_custodian/worldgen/wages/levels.py),
  `spread_series`, for the exact size mapping, key matches and series refusals;
  [reference.py](../../custodian/src/eii_custodian/worldgen/wages/reference.py),
  `_prepare`, for the stock, digest, fit and first-series order.
