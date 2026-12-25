# Decision 0209: One hand-run workflow makes the candidate pictures of the conversation test lab

| | |
|---|---|
| Status | Proposed, 2026-12-23. The text was ordered by rulings L-7238 item 2 and L-7279 item 3. It takes effect when it is accepted and merged, after the first live release and after an independent read by a maker other than its writer |
| Date | 2026-12-23 |
| Owner | Lead 1 |
| Amends | Nothing by itself. The build it allows extends the guard `scripts/tests/ci_workflow_rules.py` by one named file |
| Does not amend | `ci.yml`, `docs.yml`, `sandbox.yml`, `mutation-pilot.yml`, their pins and their rules; the six required checks; the capture prerequisites of `evals/question_lab/`; any criterion of S3-T21 |
| Purpose | Allow the one missing producer of the S3-T21 screenshot gallery, and set its limits before anyone builds it |
| Read first | [Decision 0044](0044-the-conversation-test-lab.md) items 1 to 8; [decision 0049](0049-one-product-for-every-screen-size.md) item 2; [TASKS.md](../../TASKS.md) S3-T21 and S1-T20; [the test lab's README](../../evals/question_lab/README.md) |

## Context

S3-T21 asks for a screenshot gallery at stage and phone width, in both languages and both themes. The browser part of the test lab starts only when approved pictures from continuous integration exist to compare with. It has no way to make them, and none may be added to it: a comparison that can refresh its own reference proves nothing.

No committed workflow makes such pictures. The guard admits exactly the three required workflows, each held by its SHA-256, and one pilot that is started by hand (S1-T20), with its own pin and its own rule. Any other file under `.github/workflows` fails. A second hand-run workflow is therefore a change to a hard guard, and needs a record (AGENTS.md rule 46).

The accepted preparation S3L1-T21B4PREP.b1 counted the set at `50faa4824355`: 19,440 pictures that a visitor's path can reach, and 720 refusal cells that no path reaches, listed with their reasons. The repository tracks six PNG files today.

## Decision

1. **One more workflow, started by hand.** A single file, `question-lab-pictures.yml`. Its only trigger is `workflow_dispatch`. It is outside the six required checks, blocks no merge and shares no job name with them.
2. **Its limits.**
   - Permission `contents: read` for the file, and no job with more.
   - No secret, no credential kept after checkout, no paid service, provider `none`.
   - Only actions that `ci.yml` already pins, at the same full commits.
   - It is dispatched from `main`. Its inputs are a full commit reachable from `main` and a choice from a closed list of parts of the picture set. Both are checked before any selected code runs. There is no free text.
   - No retry, no `continue-on-error` and no softened command.
3. **What it may read.** The committed invented cases and the invented release fixture. It reads no real release, cache, register or setting.
4. **What it gives.** One artifact for each run: the candidate pictures of the chosen part, a manifest with every file's SHA-256, the application commit, the workflow commit, the run's identity and the list of cells it did not make, each with its reason. The manifest says `origin: CI` and `review: PENDING`. It writes nothing to the repository, and an unexpected gap fails the run.
5. **It shares the picture code and does not touch the comparison.** The producer uses the same matrix, driver, checks and file names as the browser part. The comparison keeps `updateSnapshots: none` and its demand for approved pictures.
6. **Approval stays with people and another maker.** Only a reviewed change turns `PENDING` into `APPROVED`, for the exact hashes of one artifact, after a read by another maker than the producer's builder. No workflow, script or model does it. No picture made on a developer's machine enters the set.
7. **How the guard grows.** The new file gets its own pin and is held to every check that the pilot's rule makes today. The check of the workflow files then admits exactly five names. The three required workflows, the pilot and their four pins stay equal byte for byte in that change.
8. **Planted faults the build owes.** One for each limit above, each alone, red at its named test for the planted reason, and restored byte for byte:
   - **The file and its start (item 1):** a third hand-run file; a second trigger; a job name of a required check.
   - **Rights and tools (item 2):** a wider permission in the file, and in a job; a secret; credentials kept after checkout; a paid service; a provider other than `none`; an action without a full commit; an action that `ci.yml` does not pin.
   - **Inputs (item 2):** a dispatch from a ref other than `main`; a commit that is not a full identifier; a commit that `main` does not reach; a part outside the closed list; an added free-text input; a check of the inputs that runs after the selected code.
   - **No second chance (item 2):** a retry; `continue-on-error`; a softened command.
   - **What it reads (item 3):** a step that names a real release, and one each for a cache, a register and a settings file.
   - **What it gives (item 4):** a second artifact; a picture whose SHA-256 differs from the manifest; a manifest without the application commit, and one each without the workflow commit and the run's identity; another `origin`; a cell not made and listed without a reason; a missing picture that the run does not report; a step that writes to the repository.
   - **The comparison (item 5):** a producer with its own matrix, and one each with its own driver, checks and file names; `updateSnapshots` other than `none`; a comparison that starts without approved pictures.
   - **Approval (item 6):** a manifest that calls itself approved; an approval written by a workflow, a script or a model; an approval for other hashes than those of the artifact; a picture whose origin is a developer's machine.
   - **The guard (item 7):** one changed byte in the new file, in each of the three required workflows and in the pilot; one changed character in each of the five pins.
   - **Two limits that no planted fault can prove.** That people and another maker approve (item 6): the review of the pull request holds it, with the reader's return and maker in the ledger (AGENTS.md rules 35 and 38). That the workflow blocks no merge (item 1): the list of required checks is a setting of the hosted repository, so lead 1 reads it before that build merges and records it; the planted job name above holds the part that the code decides.
9. **Size first.** The first hosted run makes one small part and reports the number of pictures, their bytes and the elapsed time. The full set is made only after lead 1 has seen those figures and decided where the approved set is kept.

## Not decided here

- **Where the approved pictures live.** The present check reads them from `web/tests/question_lab/baselines/`. Whether 19,440 pictures belong in the repository is open until item 9 has its figures. Another place would need its own decision, because it changes what the check trusts.
- **The 720 cells without a path.** L-7236 item 4 keeps the box open if its text is read to require them.
- **The rest of the box and of qualification:** the budgets, the native devices, the separate evaluator and the human approvals stay as the test lab's README lists them.

## Consequences

Nothing changes on `main` until a separate reviewed build delivers items 1 to 8, with its rows in documents 12 and 13. That build starts after the first live release. S3-T21 box 4 stays open until the approved pictures exist and the gallery has run against them.

## Sources

- L-7236 items 1 to 4, L-7238 items 1 to 4 and L-7279 item 3.
- `scripts/tests/ci_workflow_rules.py` at `d8fd7d71fd53`: the three names and pins, the pilot's name and pin, the check of the workflow files and the check of the pilot; `.github/workflows/mutation-pilot.yml` for the dispatch and validation form.
- S3L1-T21B4PREP.b1, `BASELINE-REQUEST.md` and `CELLS-COUNTS.md`, accepted with a comment on 2026-12-22 after S3L2-T21B4PREPRD.k1.
- `evals/question_lab/README.md`, "Evidence and fail-closed operation" and "Capture and parity companions"; `web/playwright.question-lab.config.ts`; `TASKS.md`, S3-T21 and S1-T20.
