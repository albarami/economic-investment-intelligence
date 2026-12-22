# Decision 0197: Projection-only quarantine of four published-text fields

| | |
|---|---|
| Status | Proposed, 2026-12-22, under ruling L-7203; implementation and different-maker review are pending. This record grants no gate, merge or release approval |
| Date | 2026-12-22 |
| Owner | The lead |
| Scope | The shared published-text classifier, Public layer release withholding record, assembly replay, installation and stage checks, and Public layer serving projection for four fields |
| Amends | On acceptance, [document 03](../03_DATA_CONTRACTS.md), **Public layer withholding record (G1-BUILD; DAT-80 to DAT-82)** |
| Purpose | Quarantine the seventeen exactly typed, reviewed character refusals at projection while preserving every release table row and every withheld event |
| Read first | Rulings L-7201 item 6, L-7202 items 2 and 4, and L-7203 item 1; document 03 **Public layer withholding record (G1-BUILD; DAT-80 to DAT-82)** |

## Context and evidence

The metadata-only count in `.overnight/IN/count/reasons2.out` found seventeen
single `value_error` refusals with empty locations and inner bare
`ValueError("published_text_character")`: three `pub_place` primary names, twelve
`pub_place_fsq` primary names, one gazetteer landmark `name_en`, and one
`fdi_projects.description`. The projected diagnostic code is `operation_failed`,
but that code is not the classifier's identity.

The closed character count in `.overnight/IN/count/chars/CLASS-PREDICATES.md` and
`chars.out` is the source of the admitted code points. It contains categories,
code points and counts, no input text. Arabic-Indic digits account for 3 / 11 /
0 / 0 values in the four fields and 5 / 31 / 0 / 0 characters; each other class
has one value and one character. No counted value mixes classes. U+200D and every
other character remain hard.

## Decision

1. **Exact shared classifier.** Beside the unchanged
   `_key_published_text_refusal`, `_published_text_quarantine(field_key, text)`
   returns true only for one pydantic `value_error` with an empty location and an
   inner bare `ValueError` whose args are exactly
   `("published_text_character",)`. A projected code, substring, error subclass
   or different tuple does not qualify. Length, form and identifier refusals stay
   on their existing paths. The classifier accepts only these four field keys
   and their frozen per-field class literals:

   - `pub_place.name`: Arabic-Indic digits U+0660 through U+0669;
   - `pub_place_fsq.name`: Arabic-Indic digits U+0660 through U+0669, or the bidi
     marks U+200E, U+200F and U+061C;
   - `gazetteer_landmark.name_en`: tab U+0009, line feed U+000A or carriage
     return U+000D;
   - `fdi_projects.description`: soft hyphen U+00AD.

   Every refusing character of one value must belong to one single class admitted
   for that field. A cross-field class, a mixture of two classes, an unlisted
   character and U+200D return false and retain the hard raise. The Fact rule and
   its existing hard test are unchanged.

2. **Four projection sites only.** Release and serving consult the classifier
   only where the existing code would otherwise raise for the primary value of
   `pub_place`, `pub_place_fsq`, or a gazetteer row of kind `landmark`, and for
   `fdi_projects.description`. The landmark raw-key check stays outside the
   primary catch. `pub_poi_comm`, `pub_health_centre`, `pub_rail_plan`, every
   other FDI field, `company`, and all project and place keys remain hard.
   `public_point_snapshot` is unchanged.

3. **Withholding record version 2.** With every quarantine count zero, version 1
   bytes remain exactly the current bytes for the same inputs. With any nonzero
   count, the root is exactly `version` (integer `2`), `layers` and `quarantine`.
   `layers` keeps its current keys and meaning and holds no quarantined value.
   `quarantine` holds exactly `pub_place.name`, `pub_place_fsq.name`,
   `gazetteer_landmark.name_en` and `fdi_projects.description`, each with an
   explicit nonnegative integer event count, zeros included. Canonical bytes
   follow DAT-80. A quarantined primary stops that row's remaining projection as
   a rejected primary does, but increments only `quarantine`; a quarantined FDI
   description does not stop the project's other fields.

4. **Assembly and install.** Assembly recomputes the record from decoded tables
   and requires exact agreement for both versions. Installation accepts version 1
   as today. For version 2 it refuses an unknown or missing root or quarantine
   key, a boolean, negative or non-integer count, and an all-zero quarantine as
   `withholding_record_invalid`. It validates every key and count before the
   all-zero decision. `withholding_rollback_required`, its compared withheld
   counts and its returned rows are unchanged.

5. **Independent stage check.** A stage check derives expected served feature
   counts and FDI description-presence counts directly from the stored rows and
   the record's quarantine counts, never by subtracting a field count from a row
   count. It compares those expectations with actual served features and actual
   description presence. For FDI it also compares actual feature IDs, the project
   identity used by `fdi_fields`, with the expected project keys, refusing a
   duplicate or missing key even when counts agree. It retains only counts and
   digests, never a project key or published value.

6. **Serving omission and immutable release rows.** A quarantined primary omits
   its feature without a `ctx.withheld` entry or payload key. A quarantined FDI
   description omits only that field from `field_segments` and `words`; the
   project and its other fields remain. Quarantine is projection-only: no release
   table, table byte, key or row changes, and no quarantined value becomes a
   withheld event.

## Consequences and change triggers

The change is limited to the classifier, release record, assembly verification,
install and stage checks, serving projection, their tests, and document 03's
G1-BUILD section. Any additional field, character, class or payload surface needs
a new reviewed decision. This proposal does not tick a box, authorize a merge, or
make a release.

## Sources

- Rulings L-7201 item 6, L-7202 items 2 and 4, and L-7203 item 1.
- `.overnight/IN/count/reasons2.out`, exact typed reason counts.
- `.overnight/IN/count/chars/CLASS-PREDICATES.md` and `chars.out`, closed classes,
  code points and counts.
- [Document 03](../03_DATA_CONTRACTS.md), **Public layer withholding record
  (G1-BUILD; DAT-80 to DAT-82)**.
