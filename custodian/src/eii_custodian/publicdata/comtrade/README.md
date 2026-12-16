# UN Comtrade fetch

This adapter is the keyed provider interface of decision 0040 item 2. The download policy remains unconfirmed with `skip_reason: metadata_unconfirmed`. S2-P18 records the publisher's documentation, licence-agreement words and partial subscription statements in `custodian/publicdata/review/trade_publisher_readings.yaml`, linked by the registry row's `basis_note`. Its documentation and licence hosts remain reading-only, outside the fetch allow-list (L-1270); per-call tier binding, API source/redirect hosts, schema, quota reset/scope, selected bounds and owner selection remain pending; S2-T23 criterion 4 stays open. No data request or key was used.

## What the lead checks before any fetch

1. The source's own landing page, documentation and terms: publisher, dataset title, the publisher's terms in the publisher's words, the basis, the date read, the page hash, the version and the free tier.
2. Daily allowance, its scope, reset and exhaustion signal; keyed and public per-call limits; endpoint families; filter meaning; schema; units; flags; source host and redirect hosts.
3. The closed selection: years, frequencies, one classification revision aligned with S2-T24, flows, chapters and the mirror partners. The selection is a registry value. It is not chosen from a ranking of fetched rows.
4. Count bounds and the last periods, checked equal to the policy.

Missing technical metadata keeps activation unconfirmed. A missing terms reading alone never refuses a source (decision 0059).

## Confirmed mapping

None. Field names are now measured from the held answers; the mapping stays unreviewed. The release columns are the contract in document 03, section 7.3, table `pub_comtrade_trade`. A production row copies each dimension from the response through the closed schema mapping. A dimension the answer does not hold is refused. A null source measure stays null only when the answer states null. The mapping stays unreviewed, and activation refuses, until the lead records the source schema. The chapter-to-product mapping is pending on the same terms: a product subdivision refuses activation until that reviewed mapping is recorded, and invented mappings appear only in fixtures. Measure and unit pairs come only from the reviewed mapping. No currency is converted.

## Limits

Budgets and record caps are fields of `comtrade_policy`, not constants in code. A response whose count equals the cap is split again on the next subdivision field. An indivisible exact cap is unresolved truncation and does not write a finished manifest. The secondary slot is used only after the primary daily counter reaches the recorded allowance and the exhaustion signal is `calls_reached`. There is no Deliver, Bulk or Async family, and the run returns instead of sleeping into the next day. Resume reads `data/public_cache/un_comtrade/state.json`.

## Credentials

Only `scripts/commands/build_public.py` can read the two environment names, and only when that command itself opens the connection. It passes an accessor that reads the selected slot's variable at the moment of that slot's permitted request. A skipped row, a failed activation and an injected transport read neither name. The header name is `Ocp-Apim-Subscription-Key`. Tests pass an invented marker in memory and never open a socket. There is no automatic retry: a throttle stops the run with the ledger written, and the next permitted run continues.

## Failure text

A failure names `un_comtrade`, the failed check, a canonical URL built from the allow-listed host and path and the closed selectors, and an endpoint id. Provider error text, redirect targets and header echoes are not written.

The offline checks below leave the source inactive.

| Code | When the check refuses |
|---|---|
| `selected_url` | A confirmed registry policy has an empty URL. |
| `selected_endpoint` | The keyed data template is absent or the URL differs from its canonical endpoint. |
| `blocked_host` | The registered fetch host differs from the template host. |
| `expansion_roles` | A selected role lacks native or reviewed input, or its source, role, flow and year inventory differs from the selection. |
| `expansion_changed` | The canonical expansion differs from the supplied review digest. |
| `body_bytes` | The bounded opener detects a response above the applicable byte limit. |
| `receipt_bytes` | The stored child byte count is absent, is not an integer or differs from the verified body length. |
| `lineage_missing` | The child source version or canonical request URL disagrees with the policy and partition. |
| `truncation_basis_missing`, `truncation_basis_invalid` | A marker manifest or child omits the basis or changes its required wording. |
| `snapshot_selection_invalid` | The required reviewed manifest pin is absent. |
| `selected_manifest_mismatch` | The reviewed manifest body lacks a matching fetch digest in the ordinary build, or a selected comparison role differs from the build manifest. |
| `binding_measure` | A monetary binding uses net weight or a row other than net weight claims the `measure_not_selected` exclusion. |
| `cause_scope` | A classification cause lacks selected source roles, flow or two-digit chapter. Its evidence applies only to that pair, partner, year, flow and chapter. |

## Offline first read

The first-read stage admits only the reviewed answer identities in `custodian/publicdata/comtrade_first_read.yaml`, while the registry stays pending. It measures the held bytes offline and keeps verified bodies, receipts and a first-read record through the existing receipt helpers. It makes no request and publishes no manifest, table, selection, coverage file or ledger; policy and response mapping await separate review.

The offline `replay_run_folder` reader validates one retained run folder against its attested receipt and object structure, hashes, request selectors and call order, refusing malformed or inconsistent inputs with closed codes; it preserves recorded refusals and passes staged pairs to the unchanged decision 0149 **Option A** check with an explicitly supplied tier limit (an unknown limit gives `cap_unknown`). Its frozen results retain every receipt and object hash, recorded run, host and retrieval times, the folder name and “read offline, no request”; it writes nothing and is not reachable from any build, assembly or adapter.
