import { text, type Language, type StringKey } from '../i18n';
import { FactChip, type ReferenceKind } from './FactChip';
import type { SourceCreditFields, SourceMetadata } from './types';

/** Separate the known row metadata. Extra keys must reach the credit guard. */
export function splitSource({
  sourceId,
  kind,
  inputClass,
  datasetOrPage,
  licenceOrTerms,
  retrievalDate,
  sha256,
  ...credit
}: SourceMetadata & SourceCreditFields) {
  return {
    sourceId,
    kind,
    inputClass,
    datasetOrPage,
    licenceOrTerms,
    retrievalDate,
    sha256,
    credit,
  };
}

export function Pair({
  label,
  value,
  recordId,
  language,
  kind = 'published_text',
}: {
  label: string;
  value: string;
  recordId: string;
  language: Language;
  kind?: ReferenceKind;
}) {
  return (
    <span className="chain-pair">
      <span className="chain-label">{label}</span>
      <bdi className="chain-value">
        <FactChip
          variant="reference"
          kind={kind}
          value={value}
          recordId={recordId}
          language={language}
        />
      </bdi>
    </span>
  );
}

const FIELDS = {
  publisher: ['drawer.publisher', 'publisher'],
  licenceBasis: ['drawer.licenceBasis', 'licence_basis'],
  termsWords: ['drawer.termsWords', 'terms_words'],
  termsReadOn: ['drawer.termsReadOn', 'terms_read_on'],
} as const satisfies Record<
  keyof SourceCreditFields,
  readonly [StringKey, string]
>;

const keys = Object.keys(FIELDS) as (keyof SourceCreditFields)[];

/** Only the application supplies the language and the chip's record identity. */
export function SourceCredit({
  credit,
  recordId,
  language,
}: {
  credit: SourceCreditFields;
  recordId: string;
  language: Language;
}) {
  if (Object.keys(credit).some((key) => !Object.hasOwn(FIELDS, key)))
    return (
      <span data-missing="credit">{text(language, 'drawer.link.credit')}</span>
    );

  return (
    <span className="chain-pair" data-component="source_credit">
      {keys.map((key) => {
        const [label, link] = FIELDS[key];
        const value = credit[key];
        if (typeof value !== 'string' || !value.trim())
          return (
            <span key={key} data-missing={link}>
              {text(language, `drawer.link.${link}`)}
            </span>
          );
        return (
          <Pair
            key={key}
            label={text(language, label)}
            value={value}
            kind={
              key === 'termsReadOn' && value !== 'pending'
                ? 'calendar_date'
                : 'published_text'
            }
            recordId={recordId}
            language={language}
          />
        );
      })}
    </span>
  );
}
