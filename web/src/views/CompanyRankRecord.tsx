/** Application-only record of register_company_list. All figures are Fact chips. */
import { Fragment } from 'react';

import {
  catalogue,
  companyRecordRefusal,
  recordTemplate,
  type CompanyRankRecord as RecordBindings,
} from '../brief/catalogue';
import { FactChip } from '../facts/FactChip';
import type { FactRegistry } from '../facts/registry';
import { direction, type Language } from '../i18n';

export function CompanyRankRecord({
  record,
  registry,
  language,
  onOpen,
}: {
  record: RecordBindings;
  registry: FactRegistry;
  language: Language;
  onOpen: (factId: string) => void;
}) {
  if (companyRecordRefusal(record, registry) !== null) return null;
  const templates = ['firm_fit_rank', 'rank_stability'] as const;
  if (templates.some((key) => recordTemplate(key, language) === null))
    return null;
  const chip = (factId: string) => (
    <FactChip
      variant="value"
      size="inline"
      factId={factId}
      registry={registry}
      language={language}
      onOpen={onOpen}
    />
  );
  return (
    <div
      data-component="register_company_list"
      data-catalogue={catalogue.version}
      lang={language}
      dir={direction(language)}
    >
      {templates.map((key) => (
        <p key={key} data-template={key}>
          {recordTemplate(key, language)!
            .split(/(\{[a-z][a-z0-9_]*\})/)
            .map((part, index) => {
              const name = part.startsWith('{') ? part.slice(1, -1) : null;
              const slot =
                name === null
                  ? null
                  : record[key].find((bound) => bound.name === name);
              return (
                <Fragment key={index}>
                  {slot ? chip(slot.factId) : part}
                </Fragment>
              );
            })}
        </p>
      ))}
      {record.criteria.map((criterion) => (
        <p key={criterion.valueId} data-part="criterion">
          {chip(criterion.valueId)} {chip(criterion.weightId)}
        </p>
      ))}
    </div>
  );
}
