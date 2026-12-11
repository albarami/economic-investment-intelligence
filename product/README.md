# product/ — serving plane `eii_product`

This folder will hold `eii_product`, the read-only serving plane: the store, the tools, the governed assistant, the ledger and the API.

## Rules

- `eii_product` never imports `eii_custodian` and never reaches `data/vault/` (ARC-06, BE-02, BE-05).
- `eii_product` never imports the typed-decision gateway and never reads its settings (BE-102).
- Only a verified release crosses from the custodian plane to this plane.

The store is `eii_product.store`. A tool calls `ReleaseStore.fetch` with a `QueryName` looked up from that store's inventory and bound parameters. `load_inventory` stays importable from `eii_product.store.registry` for tests and for start-up, not for a tool. `ToolResult` and `Fact` are placeholders until the task that defines the tool result. The packaged folder `src/eii_product/store/sql/` is empty: no production query is shipped here. The drivers `duckdb` and `psycopg` stay in the root group `engine` (open item OI-116) and are imported only when a store opens. A later tool adds its `.sql` file, the adjacent `.toml` contract and a parity case; task S3-T03 registers tools.

Status: package skeleton plus the tile spike API under `eii_product.api` and its HTTP range tests (task S1-T04). It also holds a fixture-only [area spike](src/eii_product/areas_spike/README.md) (task S1-T03): walk and drive areas from pyvalhalla in process, on a synthetic road extract built by the spike's own generator, with one set of routing tiles for each distinct hourly speed factor; the engine's polygon is kept exactly beside whole frame cells. A real road network, the release graph and performance with many tile sets are not proven. No release loader is claimed to work. The store registry, the two read-only adapters and the portability lint are in place. A geometry column is returned as upper-case little-endian ISO WKB in hexadecimal, with no spatial-reference identifier; the query file selects the column bare and the adapter wraps it outside the file. The PostgreSQL adapter names the extension's function by the extension's own schema, read at open. Two-engine parity on a real PostgreSQL service is not proved here. Source: product/src/eii_product/. Dependencies: eii_core only (FastAPI and uvicorn are installed through the root `dev` group until task S3-T08, see open item OI-116; `duckdb` and `psycopg` through the root `engine` group). Task S3-T07 adds the closed claim, component, fragment and question catalogues and refuses an unknown key, an unknown property, a swapped fact slot and a numeral in a template.

Read: [02_ARCHITECTURE.md](../docs/02_ARCHITECTURE.md), [08_BACKEND.md](../docs/08_BACKEND.md)
