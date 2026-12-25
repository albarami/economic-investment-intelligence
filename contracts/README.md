# contracts/ — source contracts and the release contract

This folder holds the source contracts and the release contract: JSON Schema files with a semantics note for each contract, the wage-band boundaries, and the reviewed-map headers.

## Rules

- Record types keep their neutral contract names: `business_register.v1`, `employment.v1`, `wages.v1`, `residence.v1` and `mobility.v1`. No custodian is named.
- No real custodian field name, file name, record or count is ever written here.

Status: the source contracts, the release contract and the conformance inputs live here (task S4-T01). The suite that checks them lives in the custodian package. The production nationality-group list is not in this folder: it is read only from the file named by `EII_NATIONALITY_GROUPS_FILE`, and an unset variable or a missing, unreadable or empty file is `NATIONALITY_LIST_ABSENT`.

Read: [03_DATA_CONTRACTS.md](../docs/03_DATA_CONTRACTS.md)
