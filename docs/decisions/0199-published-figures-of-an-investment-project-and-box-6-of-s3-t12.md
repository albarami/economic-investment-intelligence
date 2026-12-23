# Decision 0199: What a source publishes about an investment project, and box 6 of S3-T12

| | |
|---|---|
| Status | Accepted, 2026-12-23. Decided by the advisor under the owner's delegation, on the exact draft with SHA-256 starting `8aee6a3402b6`; recorded by lead 1 as ruling L-7256 |
| Date | 2026-12-23 |
| Owner | The lead |
| Scope | [TASKS.md](../../TASKS.md) S3-T12 Acceptance criteria, box 6; [OPEN_ITEMS.md](../../OPEN_ITEMS.md) OI-511 |
| Amends | The wording of that one box. No other box, rule, contract or document changes |
| Read first | [Decision 0026](0026-public-sources-used-in-full-locally.md) item 7, [document 03](../03_DATA_CONTRACTS.md) DAT-142, [document 07](../07_ECONOMIC_METHODS.md) C28 and [AGENTS.md](../../AGENTS.md) rules 8, 24 and 25 |

## Context

Box 6 of S3-T12 says: "no Synthetic or Simulated value, and no estimate, share
or score, is attached to a real named place, business, building or FDI project".

Decision 0026 item 7 orders that an investment project is shown in full, with
the capital and jobs figures that its source publishes, "always labelled as
announced estimates". Read word for word, the box forbids what the decision
orders. OI-511 records this conflict and asks for a decision.

The two texts protect against different things. The box keeps this product from
putting a figure of its own on a named thing. The decision shows what a public
source says about a project. Such a figure is a Public fact: it has a publisher,
a date read and a source chain, and the product computes nothing.

## Decision

1. **The distinction.** A capital or jobs figure that the source itself
   publishes about an investment project is a Public fact of that project. It is
   not an estimate of this product, and box 6 does not forbid it. This covers
   only these two published fields of `fdi_projects`.
2. **The conditions are those already in force.** The figure is shown as
   published, with its source, its date read and the label "announced
   estimates", under decision 0026 item 7, FE-116 and C28. It is never added to
   a measured figure and never shown beside one without that label. A figure
   that lacks the caveat `fdi_estimates` is refused.
3. **What stays forbidden, without exception.** No estimate, share or score that
   this product computes, infers or takes from another source is attached to an
   FDI project. No Synthetic or Simulated value is attached to it. For a named
   place, a business and a building nothing changes: no estimate, share or score
   at all, whoever publishes it.
4. **The new words of box 6.** The old text is replaced by: "no Synthetic or
   Simulated value, and no estimate, share or score, is attached to a real named
   place, business, building or FDI project; the capital and jobs figures that
   the source itself publishes for an FDI project are Public facts, shown only
   with their source and the label "announced estimates" ([decision
   0199](docs/decisions/0199-published-figures-of-an-investment-project-and-box-6-of-s3-t12.md))".
5. **The proof of the box.** The box is ticked only with all of these on one
   head: the tests of the named subjects on the served layers
   (`product/tests/test_public_layers_named_subjects.py` and the business cases
   of `product/tests/test_company_points_layer.py`); one more case there, that a
   planted estimate field on an FDI project refuses the layer; and the existing
   refusal of a capital or jobs figure without its caveat
   (`core/tests/test_fdi_facts.py::test_announced_estimate_caveat_cannot_be_omitted`,
   and `announced_estimate_unlabelled` in the page). The tick is its own line in the records, after a different
   maker's read.
6. OI-511 closes with this decision. Decision 0026 item 7 is unchanged.

## Alternatives not taken

- **Hide capital and jobs.** This would contradict decision 0026 item 7 and hold
  back published facts that carry their source.
- **Exempt every published estimate on every named thing.** This is wider than
  the conflict. A published rating or score of a named venue is a different
  question and stays under its own rules.

## Consequences

No product code changes. One test case is added, one box is reworded, and one
open item closes. The boxes of other tasks that forbid an estimate, share or
score on a named place, building or company keep their words.

## Sources

- TASKS.md, **S3-T12**, Acceptance criteria, box 6; OPEN_ITEMS.md, **OI-511**.
- [Decision 0026](0026-public-sources-used-in-full-locally.md) item 7.
- PROGRESS.md, **S3-T12 correction of the public-layer geography and refusal box
  decision (2026-12-15)**, the row of box 6.
