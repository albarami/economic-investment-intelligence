# Decision 0295: One fresh signing key for one world build

| | |
|---|---|
| Status | Proposed, 2026-12-29. Items 1 to 3 wait for the word of the advisor of the build. Item 4 is an open question with a proposal and is not decided with them. Nothing here is built or permitted before that, except on invented data |
| Date | 2026-12-29 |
| Owner | albarami |
| Amends | When accepted: rule 14 of `AGENTS.md` and `CLAUDE.md`; SYN-03 and section 2 of document 05; section 3.4 of document 02; section 7 of document 13; document 03, beside DAT-131. When built and proved: rule 44, only as to two commands |
| Builds on | [Decision 0241](0241-what-the-world-build-may-read-of-the-owners-calibration-set.md) items 6, 7, 8 and 10; decision 0022 |
| Does not amend | Any privacy rule, gate, minimum or tolerance; rule 13; the hash of a release; the Public-only release; decision 0241 |
| Purpose | Say how the record of a world build is signed, who holds the key and for how long, so that every later step can tell its own record from another one |

## Context

- SYN-03 asks each world build for a signed input record. Decision 0241 item 8 says that no signing key exists yet, that the custodian role makes it and keeps it inside the custodian plane, that only its public part leaves, and that the first real build waits for this.
- A world build has two closed steps, and a protected release build follows. Between them, files lie in the vault. Somebody who can write there could put an older, valid record in the place of the right one. A checksum or a public key that lies beside the file does not help: it can be exchanged with it.
- The design was drawn on invented data and read by a model of another maker, with the threats, the life of the key and the build order as tables. The first two forms were refused in part and corrected; the last form was approved. No real file was opened for the design, its reads or this record.
- What a signature does not do: it says nothing on whether the inputs are true, and it is no formal privacy. Whoever controls the launcher, the checked-out code or the machine itself can still sign a lie. The privacy read of the pieces stays.

## Decision

1. **A new key for every world build, made by the build itself.** The second closed step makes one Ed25519 key in memory, from the randomness of the system, after every check of the inputs has passed and before anything is drawn. A process that does only this signs one record once and ends.
   - The private key is never written, shown, passed on, kept or used again. No person, agent or service supplies it. It is not made from the seed of the world or from any other value of the build.
   - The key signs the unchanged input record together with a fixed name for this purpose. The signed record and the list of groups are written once into the vault. No unsigned copy lies beside them.
   - A plain checksum in place of the signature is not accepted, and there is no unsigned way through.
2. **The public part goes by a way of its own.** It goes on a private pipe from the signing step to the process that started it, together with one value that ties it to this record. It does not lie in the vault, in the environment or beside the file, and no reader takes a key from the file that it checks.
   - Every step that rests on the record checks it first against that public part: the kind of the record, this build, its exact scale, its inputs and the list of groups. One mismatch stops the step before the first dependent row is read.
   - What a private step is told, with the places of its files and the numbers of its pipes, goes to the supervisor and to the sandbox program on private pipes and stands on no command line.
3. **One parent holds the build from beginning to end.** The process that runs the world build also runs the protected release build after it, in one session. Between the two it keeps the public part and the tying value, in memory only.
   - A protected release build that is started alone refuses. The Public-only release build is not touched and needs none of this.
   - If the parent, the key or an answer is lost, the build is thrown away and begun again with a new key. Trust is never rebuilt from a file. An aborted world loses its vault, as today.
   - If the two operations ever have to run apart, that needs a decision of its own.
4. **Open, not decided here: two builds of one world.** SYN-64 asks today that two builds from the same inputs give files that are equal byte for byte, and SYN-65 that the lists of their checksums are compared. Two fresh keys give two different public parts and two different signatures. So under the words of today this gate cannot pass for the signed record, and nobody may report it as passed.
   - **The proposal.** For the signed record alone, the comparison leaves out two values: the name of the public key and the signature. All other bytes of the record, and every byte of every other file, stay equal.
   - It holds only on these terms, all of them. The first checksum of each file is kept, that of the signed record included. Each signed record is checked against the public part of its own build before anything is compared. The two public parts differ. A test fails for every other difference: a third value, a missing or added file, a changed order. The hash of a release and the comparison of releases stay as they are.
   - Until this is decided, the full equality of today stands, and no real world build may count as reproduced.

## What the documents will say

These sentences are added when items 1 to 3 are accepted. Until then no document changes but the index.

| Place | Sentence |
|---|---|
| Rule 14 of `AGENTS.md` and `CLAUDE.md`, both alike | "For a world input record the second sandboxed step creates one signing key in memory, uses it once and destroys the signing process. No secret is supplied, saved or handed over. Only the public part may leave that process as key material." |
| Document 05, SYN-03 | "The second step signs the checked input before any draw and writes the envelope and one bound list once in the vault. It stores no separate unsigned record. Its ordered command replaces variable host locations and descriptor numbers with fixed roles. Every dependent reader checks the independently supplied public key, build binding, exact scale and list before use." |
| Document 03, after DAT-131 | "The private world input record uses the four fields of this envelope with its own world-input.v1 signing domain and its unchanged unsigned record inside the payload. It is never a release artefact. Its complete file hash belongs to the custodian inventory alone." |
| Document 02, section 3.4; document 13, section 7 | "A single custodian parent runs the world and protected release operations in order. It pins the vault and carries the public key and a run-bound commitment only in memory between their sandboxed steps. A lost parent requires a clean rebuild. An aborted world also loses its vault." |
| Document 05, section 2, as a proof that is still required | "The second world step receives a fixed launch description on a separate private pipe and returns a bounded success frame on its private answer pipe. The options of each private launch, with their host places and descriptor numbers, reach the supervisor and the sandbox program on private pipes and stand on no command line. The protected release receives only the verification frame on its own private input. No calibration channel, member or private key enters the release sandbox." |
| Rule 44 of both files, and the command tables of documents 02 and 13, only when built and proved | "The lead alone starts the protected sequence with `./eii build-world`. The custodian parent runs the world operation and then the protected `./eii build-release` operation in one live session. A separate protected release invocation refuses. The Public-only command is unchanged." The conditions of the freeze keep a sentence of their own |

If item 4 is decided as proposed, SYN-64 and SYN-65 and the gate of slice S4 get its words in a change of their own.

## Tests required before real use

Invented data and keys that a test makes for itself, and nothing else. Each guard has a planted case that turns its test red.

- **The record:** an older valid record in the place of the right one; one of another build with the same inputs; a changed list of groups; another scale; a file cut short; a field written twice; a valid signature of another purpose.
- **The key:** found in no file, output, environment, process list or message; a second signature with it is not possible; the signing process has ended before the first draw; two builds with the same inputs have two keys; randomness or a library that fails stops the build, and nothing takes its place.
- **The way of the public part:** a key laid beside the record changes nothing; a second message, a message too long or too short, and a lost pipe each refuse.
- **The session:** a protected release build alone refuses; the loss of the parent at each stage leaves no trust behind; every way out removes the vault; a vault whose removal is not confirmed stops the publication.
- **The process list:** it shows no place of a private file, no number of a pipe and no role of the set.
- **The verification:** a different signature algorithm, a lower one, or none fails; a parameter, setting or test mode does not skip the check, and a bare record refuses.
- **The inputs:** a file that was read and is not named, one that is named and was not read, and one that changes after the signature each stop the build.
- **The bytes in use:** a file that is exchanged between its check and its use changes nothing, because a step uses only the bytes that it checked.
- **For item 4, once decided:** every other difference fails, one case for each kind.

## What this does not decide

- **Reports of slice S5.** They need a key that lives longer than one build. That is a decision of its own, with its own custody. A key of a world build never signs a report.
- **The size limit** for the private files other than the declaration. The build may describe no size of the set, so that number is a word of a person. The gap stays open until it is given.
- **The library.** One is tried first on invented data, with its pin and a written retreat, and the sandbox gets nothing more than that trial proves necessary.
- **A real build.** It also waits for the conditions of decision 0241 and the privacy read of the pieces.

## If it is not accepted

The signing path stays closed. Everything that does not depend on it goes on: the safeguards of the pipes and the checks of the unsigned record on invented data. No real world is built, because decision 0241 item 8 asks for the signature.

## Sources

Decision 0241 items 6 to 8 and 10; SYN-03, SYN-64 and SYN-65; ARC-46; DAT-80 and DAT-131; the approved design S4L2-SIGNKEYPLAN with its reads S4L2-SIGNPLANRD.
