# business_register.v1 semantics

The suite checks DAT-01, DAT-02, DAT-03, DAT-08, DAT-09, DAT-12, DAT-20, DAT-21, DAT-22, DAT-23 and DAT-24 on this contract.

A legal entity is a main registration with the branches the supplied register snapshot shows, otherwise one registration. A non-null `group_id` that links establishments the snapshot does not link is refused. The snapshot is a caller input (DAT-09); it is not copied into this bundle.

Every activity row that the world build writes has `activity_basis`: `register`
when its register publishes an activity, or `not_published` when it publishes none
(decision 0245). The column came into this contract after its first version
(decision 0339). A feed from before it has no such column, or leaves it empty in
every row, and keeps its older rule: each row needs a code or text, and an empty
mark says nothing about the register. A feed that marks some of its rows and not
the others is refused under DAT-21. A `register` row needs a code or text; a
`not_published` row has neither and is the company's sole, primary row at that
date (DAT-23). No web text or other substitute supplies the missing activity.
The mark stays in the vault as NEVER and enters no release list. The month keeps
every company that exists in it, including those without a published activity;
these have no section or attached jobs. Counts of both marks by register stay in
the vault and never enter a release or the text form of the writer result.

Activity text is released only through a reviewed map row (`status` `mapped` and a non-empty `reviewed_on`). A six-digit code mapped to its own first four digits is a prefix map and is refused, including the spare-parts code named in document 03 section 6.1. The feed suite checks the DAT-24 rules that hold for every register feed: the resolved-address share, a seven-digit code mapped only with a valid class and a recorded approval, and a six-digit legacy code never mapped by its prefix. The four-group distribution of the active licence-activity extract of May 2025 is checked by `check_activity_extract`, which the build that holds that extract calls. The production nationality-group list is read only from the file named by `EII_NATIONALITY_GROUPS_FILE`; an unset variable or a missing, unreadable or empty file is `NATIONALITY_LIST_ABSENT`, and tests inject a stand-in list instead of installing one.

Name collision against real names (DAT-14) is owned by S4-T02.
