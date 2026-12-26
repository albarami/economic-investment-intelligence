# Decision 0188: A lead-shell history scan for the geocoded register file in rule 44

| | |
|---|---|
| Status | Accepted by the owner on 2026-12-26. Rule 44 of both rule files has held the text of the command since 2026-12-18. The command is used only after the scanner is merged under its own approval (item 9). It ticks no box |
| Date | 2026-12-18 |
| Scope | AGENTS.md and CLAUDE.md rule 44; [TASKS.md](../../TASKS.md) S3-T17 acceptance box 1, item (iii); `scripts/fc_register_history.py` and its tests |
| Amends | AGENTS.md and CLAUDE.md rule 44 and their Status row, on acceptance |
| Purpose | Admit one lead-shell command that checks every locally retained Git object for the geocoded register file and its renamed, moved, deleted, re-suffixed or edited copies, and prints counts and booleans only. It is permission to run a reviewed tool, not a new data source |
| Read first | [decision 0022](0022-real-register-companies-with-a-synthetic-world.md) items 1 and 8; [decision 0102](0102-register-projection-run-in-rule-44.md); [decision 0147](0147-register-handoff-run-in-rule-44.md); AGENTS.md rules 3, 8, 11, 13, 14, 15, 44 and 46 |

## Context and evidence

S3-T17's first acceptance box (TASKS.md, S3-T17) says that the geocoded file is read only through its setting `EII_FC_REGISTER_FILE` and never committed. The box is not ticked. Two checks for it are on main: the pinned readers with their runtime guard (`scripts/tests/test_fc_register_guard.py`), and the whole-history path scan of `scripts/ci_history_scan.py` (PROGRESS.md, Train S3-19), which fails on any path added under `data/` in any locally retained commit (`scripts/tests/test_whole_history.py`).

Item (iii), as PROGRESS.md names it in Train S3-19, is still open. "Never committed" must also hold for a copy that is not at its own path:

- a copy renamed or moved out of `data/`;
- a copy added and then deleted;
- a copy under another suffix;
- a copy with some rows edited or left out.

The path scan cannot see these, because it lists added paths below `data/` with renames turned off. Matching a copy by its content needs the file's own bytes. The file lies outside the repository, and no rule 44 command reads it for a history check. The projection (decision 0102) reads the register inputs. The handoff (decision 0147) reads only the hash-checked frame-cells file and the pinned projection bundle. A change to rule 44 needs a decision record (rule 46).

## Proposed decision

1. **The command.** From the repository root, in the lead's own shell, with `EII_FC_REGISTER_FILE` set as for the register projection:

   ```
   uv run --locked python scripts/fc_register_history.py scan
   ```

   It takes no other argument. No real value, path or hash is committed here.

2. **Who may run it.** The lead's own shell only; never a worker tool, a test, a gate or continuous integration. Automated tests use invented stand-in files in temporary repositories only. No test, fixture, brief or worker sees the real file, its path, its bytes or any digest of it.

3. **What it reads.**
   - The file named by `EII_FC_REGISTER_FILE`, once, through a bounded read that does not follow a symbolic link and checks the file before and after. It reads no other setting, sibling, index or folder, and searches for nothing.
   - The repository's own Git objects through read-only `git` commands. These are every object reachable from any ref, every object named by any reflog entry, and every unreachable object that `git fsck` reports.
   - It fetches nothing, writes nothing and starts no other program.

4. **What it matches, in memory only.**
   - **Whole file:** any blob whose bytes equal the file's bytes, whatever its path, name or suffix.
   - **Rows:** each data row of the file, in one canonical form, compared with each line of every text blob in the same form. The canonical form decodes UTF-8 (with any byte-order mark removed), ends lines with LF, strips trailing white space, and drops the header row and empty rows. Rows shorter than a fixed minimum length are not used and are counted apart. A blob holding one or more rows of the file counts as a content match.
   - **Names:** any path, at any commit, renamed or not, whose final name with every suffix removed equals the file's name with every suffix removed, compared without regard to letter case.
   - The digests and rows exist only in the process's memory and are never written, printed or logged.

5. **What it prints.** Counts and booleans only:
   - the commits, blobs and text blobs scanned;
   - the binary blobs not matched by rows;
   - the rows used and the short rows left out;
   - the whole-file matches, the content-match blobs, the matched rows and the name matches;
   - one result line.

   It prints no path, name, hash, row or value. It exits 0 when every match count is zero and 1 otherwise. An argument error exits 2.

6. **Refusals.** Each refusal prints one fixed reason code and exits 2:
   - a missing or empty setting;
   - a path that is not a regular `.csv` file, or that is a symbolic link;
   - a file above the size bound, or one that changes during the read;
   - a file with no data row;
   - a failed `git` command.

   A refusal ends the run and is never worked around.

7. **Limits, stated rather than hidden.**
   - A copy inside a compressed or archive blob is not matched by rows; its blob is counted as binary.
   - A row whose fields were reordered or re-encoded is not matched.
   - Objects that Git no longer retains locally cannot be checked.
   - A run says nothing about a clone or fork elsewhere.

8. **What stays forbidden.** This record does not change:
   - decisions 0022, 0102 and 0147, the pinned readers `read_fc_register_rows` and `from_environment`, or their guards;
   - the rule that no register byte or value enters the repository, a fixture, a log, a brief, a model request or a worker's or reviewer's view (decision 0022 items 1 and 8; rules 3, 13, 14 and 15).

   No other form of the command is admitted. No test, gate or continuous integration job changes.

9. **Boxes.** This record and its rule 44 amendment clear only the records precondition of S3-T17 box 1 item (iii). The item then needs:
   - the scanner, merged under its own build, red-first tests, plants and an independent read by another maker;
   - the lead's actual run, with every match count zero and its exit recorded in PROGRESS.md;
   - the normal review and gate evidence.

   It stays unticked until each has its own receipt.

## Alternative considered

The owner computes, in the owner's own shell, the whole-file SHA-256 and per-row digests in a stated canonical form, and the lead matches those digests against history without ever seeing the file. This keeps the file away from the lead's shell. It still needs a built and reviewed matcher, and it moves a manual digest step and its transfer into the owner's hands on every run. The single lead-shell form reads the file through its setting, with a bounded read that re-checks the file's identity, as the projection command already does.

## Consequences and limits

On acceptance, the command text of item 1, with its conditions in short, is appended to rule 44 of AGENTS.md and CLAUDE.md in one change. The two files stay byte-identical, and their Status row names this decision. The scanner merges only after that, under its own approval and hosted checks. A run with every count zero ticks no box by itself. Any change to the command's form, inputs or outputs needs a new decision under rule 46.
