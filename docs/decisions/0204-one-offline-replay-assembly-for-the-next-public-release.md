# Decision 0204: One offline replay assembly for the next Public release

| | |
|---|---|
| Status | Ordered by lead 1 in ruling L-7276, 2026-12-23. It takes effect when this record merges after an independent read by a maker other than its writer |
| Date | 2026-12-23 |
| Owner | Lead 1, who runs it |
| Amends | AGENTS.md and CLAUDE.md rule 44 and their Status row; [decision 0126](0126-first-live-release-without-the-register-bundle.md) item 6, for the one release named here; document 03, the first-release profile paragraph; document 13, **S3-T28 Public assembly producer** |
| Does not amend | Decision 0126 items 1 to 5, 7 and 8; any archive, production, accident, audit, privacy or release check; the S2 gate; `scripts/acq38_retained.py`, which stays without authority |
| Purpose | Let the next Public release be assembled once more from the inputs that are already held, with no request to any source |
| Read first | Decision 0126; OPEN_ITEMS.md PO-S3-ACQ38-RETAINED-RULE44; `scripts/registry_tables_reissue.py`; document 13, **S3-T28 Public assembly producer** |

## Context

The first Public release was assembled by an offline replay: the build ran on held files, took the recorded outcome of the fetch as its fetch result, and refused every network connection. The next release needs the assembly again, because the code of two of its stages changed.

On 2026-12-23 a disk clean-up removed the two clones that held the only complete source folder. Lead 1 measured what is left. The folder had 87,988 files. 85,424 are held in five other clones. 2,564 are lost: page captures of 2026-12-20 with their index and check records, and the fetch log. Of the 870 pinned keys other than `bnd_hdx`, all 4,187 files are held and equal the hashes taken before the first assembly. The body of `bnd_hdx` is held; its reissued receipt is lost and can be written again. No reviewed selection names a lost file. The first release itself is untouched.

Fetching the lost pages again could change a number, and no stage needs them. So nothing is fetched.

## Decision

1. **One run.** The next Public release may be assembled by one offline replay, `scripts/release_replay.py`, in the lead's own shell. The authority ends when that run completes an assembly. A run that refuses or is stopped has made no assembly: its log is kept, its cause is written down, and it may be started again on the same inputs file. Any other use needs a new decision record.
2. **The command.** Four forms, each with the same inputs file, whose SHA-256 is given on the command line:

   ```
   uv run --locked --offline --all-packages --group engine \
       python -I scripts/release_replay.py FORM --inputs FILE --expect-inputs-sha256 HEX
   ```

   `FORM` is `source`, `select`, `run` or `compare`. The inputs file is outside the repository and names: this record and ruling L-7276; the full commit; the seed of the first assembly; the folders that hold the parts; the hash list taken before the first assembly; the expected SHA-256 of the selection file; the expected identity of the `bnd_hdx` receipt; the profile and its omitted units; and the folder of the first release's assembly records. No value of it is committed.
3. **The order, each step only after the one before it succeeded.**
   - `source` rebuilds the source folder in a fresh clone. A file is copied only when its SHA-256 equals the recorded list. Files that are not found are written to a list. A file of a pinned key that is not found, or any other difference, stops the step. The folders that hold the parts are only read.
   - `scripts/registry_tables_reissue.py`, in its form of rule 44, writes the receipt of `bnd_hdx` again. Its identity must equal the pinned one.
   - `select` installs the selection file only when its SHA-256 equals the recorded one.
   - The two reissue checks and the offline award replay, in their forms of rule 44, each exit 0.
   - `run` makes the assembly.
   - `compare` checks the result against the first release's records (item 6).
4. **What the run takes from the record.** The recorded outcome of the fetch (`assembly/fetch_archive.json`) and the recorded capture attempts are the fetch result. The fetch log is lost, and two lists came from it. The list of terms is read by no assembly stage and is given empty. The list of terms attempts is read only for the credits of the two building-height sources; its three entries come from the held height manifest, with their times. No other entry of the lost log is used, and the run's record says so.
5. **What the run refuses.** Every network connection. A checkout that is not clean or not at the named commit. An inputs file with another hash. A cache that already holds a complete new assembly. A profile or a set of omitted units other than the one named. A selection that names an `accident` snapshot, until a ruling settles it. No check of the build is patched, skipped or caught, and the merged final audit runs as it is.
6. **The proof after the run.** The plan expects a change in five stages: `frame`, `gis_property_singles`, `final_audit`, `draw` and `reports`. Each of the other 14 is compared with the first release's record. A difference there is reported by stage, table and field, without values, and the assembly is not used until it is explained in writing. One is foreseen: the capture audit of `investment_capture` may be shorter, because lost history files no longer stand in the archive. The whole build log is kept, with its REFUSED lines by stage and reason ([decision 0201](0201-three-more-carried-rows-leave-s3-t11-for-after-go-live.md)).
7. **Merged code.** The run uses a commit of main, never a branch. Before the run, and again before the release build, lead 1 compares the acquisition code, the registered inputs and the producer's inputs with the commit used. A difference stops the step until it is recorded and accepted.
8. **The machine.** The run is alone on the machine, after the checks of free memory and disk that the first assembly used.

## The profile of this one release

The setting is `EII_PUBLIC_ASSEMBLY_PROFILE=first-release`, for this release only. Decision 0126 item 6 allowed it for the first live release. That release is served from staging and is never activated live (ruling L-7269), so the next one is the first live release. The profile gives no standing permission: a later release needs `full` or its own record.

The omitted units must be exactly those that the first release's build record names. They can only come from this closed list, and each is shown as "Not measured":

| Unit | What is missing | Who closes it |
|---|---|---|
| `register_tables` | Company register tables and cards | Lead 1, under S2-T49 and S3-T12, after the register bundle is staged (decision 0102) |
| `fsq` | The second places source | Lead 1, under S2-T15 |
| `busyness` | Relative busyness of named venues | The S3-T14 lead, under OI-495, after go-live (decision 0169) |
| `industry_additions` | One table of establishments by size, social and personal services | Lead 1, when its indicator names are confirmed; left out only while they are open |
| `pub71` | One regression record; its figure is still computed and checked | Lead 1, under S2-T35; left out only while the local expectations file is absent |
| `method_pins` | The method-card pin file | Lead 1, under S2-T09 and decision 0094; left out only while its inputs are not bound |

An omission closes as decision 0126 item 7 says: a `full` assembly records the unit in use.

## The conditions of PO-S3-ACQ38-RETAINED-RULE44

That item waits for a decision on `scripts/acq38_retained.py`. This record gives that script no authority, and the item stays open for it. Its conditions apply to the replay as follows:

| Condition | Here |
|---|---|
| A decision limits the exception to one run and exact selections | Kept: items 1 and 3 |
| The exact rule 44 text in both instruction files | Kept: item 2 and the text below |
| The acquisition code and registered inputs are compared; any difference stops | Kept: item 7 |
| The accident check is looked at first against the merged code | Kept, before the run. The release build runs `accident_start_check` when the selection names an `accident` snapshot, and then asks for a complete fetch journal and an audit without omissions, which this profile cannot give. Lead 1 therefore checks that the selection names no `accident` snapshot. If it names one, the run does not start until a ruling settles it. The check itself is never weakened |
| A separate admission record, and a disposition of the other incomplete entries | Falls away. They belong to the interrupted fetch of that script. The replay takes the recorded outcome of the fetch behind the first release, and refuses an unavailable entry without its one closed reason |
| No change to an archive, production, accident, audit or release check | Kept: item 5 |
| The journal is never rewritten | Kept: the replay writes no fetch journal |

## Rule 44

This text joins rule 44 of AGENTS.md and CLAUDE.md, and the two files stay byte-identical:

> `uv run --locked --offline --all-packages --group engine python -I scripts/release_replay.py FORM --inputs FILE --expect-inputs-sha256 HEX`, with FORM one of `source`, `select`, `run` and `compare`, is the one offline replay assembly of the next Public release under decision 0204: the lead's own shell only, after a different maker's approval, on merged code, in that record's order, with every network connection refused; never a worker, a test, a gate or CI on a real cache; it ends with the one completed assembly, and any other use needs a new decision record.

The script is built and read in its own task. Until it is merged, nobody runs the command.

## Alternatives

- **Fetch the sources again.** Rejected: a new capture could change a number, and the reviews of the selections would have to be repeated.
- **Use `scripts/acq38_retained.py`.** Rejected: it is bound to another fetch and another ruling, and it did not make the first release.
- **Build only the changed stages.** Rejected: the assembly removes every declared output first and has no partial run.
- **Assemble under `full`.** Rejected for this release: the register bundle, the busyness reading and the second places source are not ready, and the owner's order is to go live.

## Reversal

A later decision record. The first release and its records are not changed by any step here.

## Sources

- Ruling L-7276 items 1 to 6, and lead 1's measured facts of 2026-12-23 on the held and lost files.
- Ruling L-6884 item 2 (merged code only) and ruling L-7269 (the first release is not activated live).
- Decisions 0094, 0102, 0126, 0169 and 0201; `custodian/src/eii_custodian/publicdata/release_profile.py`; `custodian/src/eii_custodian/publicdata/accident_start.py`; `custodian/src/eii_custodian/release/assembly.py`; `custodian/src/eii_custodian/publicdata/assembly_inventory.py`.
