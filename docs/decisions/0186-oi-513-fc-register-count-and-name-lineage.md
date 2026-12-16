# Decision 0186: two lineages on the financial centre's register table

| | |
|---|---|
| Status | Proposed lead decision, 2026-12-16, under ruling L-6176 item 1, awaiting a reader's verdict and acceptance |
| Date | 2026-12-16 |
| Owner | The lead |
| Scope | Open item OI-513: the count and the published name of a company of the financial centre's register, both carried by `pub_register_company` |
| Amends | Nothing while proposed. On acceptance, the acceptance commit amends exactly these anchors: [document 03](../03_DATA_CONTRACTS.md) section 7.3 `fact_lineage` (heading **7.3 Columns**); DAT-15, DAT-93, DAT-94, DAT-105, DAT-106 and DAT-168; the headings **Register file projections (S2-T49)**, **FC register company name (S3-T09 box 2)**, **Fixed Public route reads (S3-T22)** and **Mounted Public transport (S3-T24)**; and [proposed decision 0061](0061-public-routes-of-slice-s3.md) item 7 ("`fc_firms_per_tower` and its bodies unchanged"). Until that acceptance, none of those anchors is edited. The index row in [docs/README.md](../README.md) is this proposal's record, not that amendment |
| Does not amend | Every other item of proposed decision 0061; document 03 section **7.2 Table catalogue**; DAT-155; [document 04](../04_PUBLIC_DATA_PACK.md) heading **Register file declarations (S2-T49)**; the published-tower row of [decision 0179](0179-s3-t11-keeps-120-carried-rows-and-names-54-conditional-exceptions.md); [OPEN_ITEMS.md](../../OPEN_ITEMS.md) heading **S2-T49 fix round 1 — bounded open records**; OI-513; the acceptance criteria of [TASKS.md](../../TASKS.md) task S3-T09; any code, test, fixture, pin or check |
| Purpose | Record the lead's choice of two explicitly selected transforms on `pub_register_company`, so a count and a name do not share one lineage id, and leave the tower basis, the company token and the register handoff for the lead |
| Read first | AGENTS.md rules 7, 16, 19, 22, 23 and 46; document 03 headings **7.3 Columns**, **9. The fact object**, **11. Lineage and source registry**, **Register file projections (S2-T49)**, **FC register company name (S3-T09 box 2)**, **Fixed Public route reads (S3-T22)** and **Mounted Public transport (S3-T24)**; DAT-15, DAT-93, DAT-94, DAT-105, DAT-106 and DAT-168; proposed decision 0061 item 7; decision 0179 heading **Retained in S3-T11 (120)**; OPEN_ITEMS.md headings **S2-T49 fix round 1 — bounded open records** and **OI-513**; document 04 heading **Register file declarations (S2-T49)**; TASKS.md task S3-T09 |

## Context and authority

OI-513 is open. Its NEEDED line is to mount the financial-centre response and reconcile the count lineage `eii_core.calc.firms_per_tower@v1` with the assembled table chain before the card binds the name. [TASKS.md](../../TASKS.md) task S3-T09 leaves the acceptance criterion "every chip opens its source chain" unticked.

[Document 03](../03_DATA_CONTRACTS.md), heading **FC register company name (S3-T09 box 2)**, states that the count lineage `eii_core.calc.firms_per_tower@v1` is not the name fact's identity or method, and that `eii_product.api.public_layers.read_fc_company_field` is not mounted. Heading **7.3 Columns**, row `fact_lineage`, allows a lineage id of `lin_` plus the table name, with a suffix when one table has several transforms. DAT-94 requires one complete source chain for a fact. DAT-105 requires every lineage id to list each source that fed its table. The metric `firms_per_tower`, under heading **9. The fact object**, cites DAT-168: the companies of the financial centre's register at one tower or building, or in one district where the card gives none. The same requirement's firms-per-tower sentence says those counts are Public counts that `eii_core.calc` computes from the companies of that register in `pub_register_company`.

`product/src/eii_product/tools/public_context_tools.py`, function `chain`, collects the distinct `lineage_id` values of one table and raises `lineage_ambiguous` when that set holds more than one id. `core/src/eii_core/calc/firms_per_tower.py`, function `firms_per_tower`, is the calculation named by the count lineage. `custodian/src/eii_custodian/publicdata/assembly_adapters.py`, method `Production.register_tables`, is the assembly phase that consumes the pin-verified register bundle. `Production.record` writes `method_version` `1`. `custodian/src/eii_custodian/release/producer.py`, function `_candidate`, writes a table's transform as `eii_custodian.publicdata.assembly_adapters.Production.` plus the phase plus `@` plus that version. The constant `PHASES` in that module does not name `register_tables`.

This proposal records the lead's choice. It does not assert that a release already carries either transform, and it does not assert that a test, a mount or a gate passes.

## Decision

1. **Option A.** For the company name and the company points, the lineage of `pub_register_company` is the assembly transform `eii_custodian.publicdata.assembly_adapters.Production.register_tables`. That is the transform `_candidate` writes when the phase is `register_tables` and `method_version` is `1`. Admitting that phase is open question 3, so this item does not say a current release already carries the transform. The name is the metric `register_company_name` read by `read_fc_company_field`. The company points are `company_points` and `seal_company_points` in `product/src/eii_product/api/public_layers.py`, metric `register_company_point`. The same table gains a second lineage id, `lin_` plus the table name plus a suffix, for the transform `eii_core.calc.firms_per_tower@v1`, with every contributing source. The characters of the suffix are written when acceptance amends the `fact_lineage` row. This proposal does not invent them. The count calculation is the existing function `firms_per_tower`, reused unchanged.
2. **One id on each fact.** Each fact carries exactly one lineage id. A closed role-specific selector chooses the assembly role (names and company points) or the calculation role (counts). The selector is added beside `chain`. Several contributing sources may share the one id of a role. The generic single-id lookup `chain` keeps its `lineage_ambiguous` refusal when one table has more than one lineage id.
3. **The build follows acceptance**, in three steps, and is not done by this record. First, the release binding: both register tables named by `custodian/src/eii_custodian/publicdata/registers/bundle.py`, `_TABLES` (`pub_register_company` and `pub_register_snapshot`), and the two verified transform groups of `pub_register_company`. Second, the mount of the financial-centre response, including the role selector. Third, the selector and the card. The second lineage is on `pub_register_company` only. The three open questions below are not settled by those steps.
4. **What stays open in the records.** OI-513 stays open. The unticked S3-T09 criterion "every chip opens its source chain" stays unticked. Acceptance of this record is not checkbox credit.

## Reasons

- The `fact_lineage` column already allows a suffix when one table has several transforms. A second id on `pub_register_company` uses that allowance. A new release table is not required for the count.
- The name subsection already refuses the count lineage as the name's identity. The assembly role keeps the name and the company points on the assembly transform. The calculation role keeps the counts on `eii_core.calc.firms_per_tower@v1`. One fact then has one chain, which is what DAT-94 requires of a fact.
- `chain` already refuses two ids. The selector is the explicit choice of one id for one role. The generic lookup stays a single-id lookup.
- DAT-168 already assigns the tower and district counts to `eii_core.calc` over `pub_register_company`. Reusing `firms_per_tower` keeps that assignment. DAT-105 still requires every source of each lineage id. The calculation lineage lists every contributing source.
- Proposed decision 0061 item 7 says `fc_firms_per_tower` and its bodies stay unchanged. Two lineages change the chain of that layer's count, so acceptance amends that item. This proposal does not rewrite it.
- The served layer key `fc_firms_per_tower` is `LAYER_KEY` in `product/src/eii_product/api/layers.py`. This record does not rename it.

## Alternatives

**Option B is not taken.** It would add a derived table `pub_fc_firm_counts`, a manifest contract and a store projection, and would keep `pub_register_company` on the assembly transform alone. Section **7.2 Table catalogue** does not list `pub_fc_firm_counts`. This proposal does not add it, and acceptance of Option A does not amend section 7.2.

## Open questions

The lead decides each of these later, in the lead's own shell. This record decides none of them.

1. **Published-tower basis.** Home: [OPEN_ITEMS.md](../../OPEN_ITEMS.md), heading **S2-T49 fix round 1 — bounded open records**, the open item "Published tower obligation"; [decision 0179](0179-s3-t11-keeps-120-carried-rows-and-names-54-conditional-exceptions.md), heading **Retained in S3-T11 (120)**, row "S2-T49 published-tower basis"; document 03, heading **Register file projections (S2-T49)**, the open sentence that the published-card basis of the tower is confirmed by the lead in the lead's shell, and that an inferred geocoder label is not such a basis. Decision 0023 item 6 counts firms per tower and says the geocoded file is delivered outside the repository and read through its setting.
2. **Opaque company token.** Home: DAT-15, under heading **4. Identifiers for synthetic entities**, and the sentence in **FC register company name (S3-T09 box 2)** that the fact's public code is `feature:` followed by the source identity and the registration number. `public_layers.py`, function `_fc_code`, returns that code. Function `_company_token` already builds an opaque token for `company_points`. This record does not adopt `_company_token`, or any other form, as the name fact's code.
3. **Register release handoff.** Home: `producer.py`, constant `PHASES` and functions `_candidate` and `_source`, against document 04 heading **Register file declarations (S2-T49)** and DAT-106. `PHASES` does not name `register_tables`, and `_candidate` admits a table only when its phase is one of the phases loaded from `PHASES`. Document 04 says the register file declarations contain no fetch URL, fetch host, landing URL or terms URL, and that the closed file kind is `register_file`. `custodian/src/eii_custodian/publicdata/registers/provenance.py`, function `receipt_for`, sets the receipt `kind` to `register_file`. `PUBLIC_RECEIPT_KINDS` in `custodian/src/eii_custodian/publicdata/fetch/registry.py` does not include `register_file`. `_source` refuses a kind outside that set with `producer_non_public`. DAT-106 says a Public source also has its URL. `Production.register_tables` sets `fetch_url` to an empty string on each receipt whose `use` is `current`. This record does not admit a phase, invent a URL, or choose a receipt kind.

## Consequences

While this record is only proposed, the anchors under Amends stay as they are. Rule 46 is how a later acceptance amends them: one acceptance commit, not a silent edit. The build of the three steps is a later change, after that acceptance, and after the lead has decided the open questions those steps need.

No code, test, fixture, pin, baseline or check changes with this file. Nothing here claims that a count, a name, a mount or a release producer succeeds.

Rollback removes this record and its index row in [docs/README.md](../README.md) in one reviewed change.
