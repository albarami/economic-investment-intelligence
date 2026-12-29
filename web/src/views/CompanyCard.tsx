/**
 * Published card of one register company: the register's published fields
 * that this release carries, and nothing else. The employee count comes only
 * from the Protected company list; where the release does not hold it, the
 * card says so with its reason and never shows a zero (DAT-140).
 */
import type { ReactElement } from 'react';

import { text, type Language, type StringKey } from '../i18n';
import { digitInPlain } from '../stage/layers/checks';
import {
  isCompanyCardKey,
  type CompanyCardField,
  type CompanyEmployeeCount,
  type FcCompanyRow,
} from '../stage/layers/payload';
import { segmentWords } from '../stage/layers/published-name';
import { SegmentText, type SegmentFacts } from '../stage/layers/Segments';

const CARD_FIELDS = new Set(['trade_name', 'activity']);

function companyLabel(
  key: CompanyCardField['key'],
  segments?: CompanyCardField['segments'],
): StringKey {
  if (
    key === 'registration_number' &&
    segments &&
    /^ROW-[a-p]{20}$/u.test(segmentWords(segments))
  )
    return 'layers.company.registerRowId';
  return key === 'establishment_nationality'
    ? 'layers.company.nationality'
    : `layers.company.${key}`;
}

const ABSENT_TEXT: Record<CompanyEmployeeCount['reason_key'], StringKey> = {
  protected_not_in_public_release: 'layers.company.employees_absent',
};

export function CompanyCard({
  row,
  language,
  employeeCount,
  facts,
}: {
  row: Pick<FcCompanyRow, 'row_id' | 'fields'>;
  language: Language;
  employeeCount?: CompanyEmployeeCount;
  facts?: SegmentFacts;
}): ReactElement {
  return (
    <section data-part="company-card" data-row={row.row_id}>
      {row.fields.map((field) => {
        const label = isCompanyCardKey(field.key)
          ? companyLabel(field.key, field.segments)
          : null;
        if (employeeCount) {
          if (!label || !field.segments || digitInPlain(field.segments))
            return null;
        } else if (!CARD_FIELDS.has(field.key)) return null;
        return (
          <p key={field.key} data-field={field.key}>
            {label ? (
              <span data-label={field.key}>{text(language, label)} </span>
            ) : null}
            {field.segments ? (
              <SegmentText
                segments={field.segments}
                language={language}
                facts={facts}
              />
            ) : (
              <bdi>{field.text}</bdi>
            )}
          </p>
        );
      })}
      {employeeCount ? (
        <p
          data-field="employee_count"
          data-state={employeeCount.state}
          data-reason={employeeCount.reason_key}
        >
          {text(language, ABSENT_TEXT[employeeCount.reason_key])}
        </p>
      ) : null}
    </section>
  );
}
