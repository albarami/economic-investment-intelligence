/**
 * Published card of one register company. Two fields, and nothing else.
 */
import type { ReactElement } from 'react';

import type { Language } from '../i18n';
import type { FcCompanyRow } from '../stage/layers/payload';
import { SegmentText } from '../stage/layers/Segments';

const CARD_FIELDS = new Set(['trade_name', 'activity']);

export function CompanyCard({
  row,
  language,
}: {
  row: FcCompanyRow;
  language: Language;
}): ReactElement {
  return (
    <section data-part="company-card" data-row={row.row_id}>
      {row.fields.map((field) =>
        CARD_FIELDS.has(field.key) ? (
          <p key={field.key} data-field={field.key}>
            {field.segments ? (
              <SegmentText segments={field.segments} language={language} />
            ) : (
              <bdi>{field.text}</bdi>
            )}
          </p>
        ) : null,
      )}
    </section>
  );
}
