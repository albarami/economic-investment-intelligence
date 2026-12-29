import { useId } from 'react';
import { text, type Language, type StringKey } from '../i18n';
import {
  datasetName,
  datasetTitle,
  licenceName,
  licenceWord,
} from './source-words';
import { FactChip, type ReferenceKind } from './FactChip';
import type { SourceCreditFields, SourceMetadata } from './types';

/** Separate the known row metadata. Extra keys must reach the credit guard. */
export function splitSource({
  sourceId,
  kind,
  inputClass,
  datasetOrPage,
  publisherPage,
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
    publisherPage,
    licenceOrTerms,
    retrievalDate,
    sha256,
    credit,
  };
}

export function Pair({
  label,
  value,
  valueId,
  recordId,
  language,
  kind = 'published_text',
  word,
}: {
  label: string;
  value: string;
  valueId?: string;
  recordId: string;
  language: Language;
  kind?: ReferenceKind;
  word?: StringKey;
}) {
  return (
    <span className="chain-pair">
      <span className="chain-label">{label}</span>
      <bdi className="chain-value" id={valueId}>
        {word ? (
          <span
            data-credit-word={word}
            data-kind="catalogue"
            data-record={recordId}
          >
            {text(language, word)}
          </span>
        ) : (
          <FactChip
            variant="reference"
            kind={kind}
            value={value}
            recordId={recordId}
            language={language}
          />
        )}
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

export function knownCredit(credit: SourceCreditFields) {
  return Object.keys(credit).every((key) => Object.hasOwn(FIELDS, key));
}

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
  if (!knownCredit(credit))
    return (
      <span data-missing="credit">{text(language, 'drawer.link.credit')}</span>
    );

  const unread = credit.termsWords === 'terms to be read';
  const attempted =
    unread && credit.termsReadOn && credit.termsReadOn !== 'pending';
  return (
    <span
      className="chain-pair"
      data-component="source_credit"
      data-licence-basis={credit.licenceBasis}
    >
      {keys.map((key) => {
        const [label, link] = FIELDS[key];
        const value = credit[key];
        if (typeof value !== 'string' || !value.trim())
          return (
            <span key={key} data-missing={link}>
              {text(language, `drawer.link.${link}`)}
            </span>
          );
        if (key === 'licenceBasis') return null;
        const word =
          key === 'termsReadOn' && value === 'pending'
            ? 'drawer.noReadDate'
            : key === 'termsWords' && unread
              ? attempted
                ? 'drawer.failedRead'
                : 'drawer.unread'
              : undefined;
        const heading =
          key === 'termsReadOn' && unread
            ? attempted
              ? 'drawer.lastAttempt'
              : 'drawer.termsDate'
            : key === 'termsWords' && unread
              ? 'drawer.termsStatus'
              : label;
        return (
          <Pair
            key={key}
            label={text(language, heading)}
            value={value}
            word={word}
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

type Citation = Pick<
  SourceMetadata,
  | 'sourceId'
  | 'datasetOrPage'
  | 'licenceOrTerms'
  | 'retrievalDate'
  | 'publisherPage'
> & { credit: SourceCreditFields };

// Publisher notices are quotations. Digits and document identifiers stay in
// a reference chip. Only the lineage answer supplies the panel's page link.
const notices = new Map([
  [
    'places_fsq',
    'Copyright 2024 Foursquare Labs, Inc. All rights reserved. Licensed under the Apache License, Version 2.0.',
  ],
  [
    'ntl_blackmarble',
    'NASA Black Marble VNP46A3, DOI 10.5067/VIIRS/VNP46A3.002. NASA is acknowledged as the source.',
  ],
  ['worldpop_qat_agesex', 'WorldPop, DOI 10.5258/SOTON/WP00841'],
  [
    'bnd_hdx',
    'Planning and Statistics Authority via HDX (COD-AB Qatar), CC BY-IGO. creativecommons.org/licenses/by/3.0/igo/legalcode',
  ],
  [
    'roads_osm',
    '© OpenStreetMap contributors. Available under the Open Database License.',
  ],
]);

function noticeFor(id: string) {
  const family = id.split('/')[0]!;
  return notices.get(family === 'bldg_ovt' ? 'roads_osm' : family);
}

/** Only combine identical visitor credits. All original rows remain on the chain. */
export function distinctCredits<T extends Citation>(
  sources: readonly T[],
  language: Language,
  extra?: (source: T) => unknown,
) {
  const seen = new Set<string>();
  return sources.filter((source) => {
    // A malformed credit must still reach the refusal in SourceCredit.
    if (!knownCredit(source.credit)) return true;
    const { publisher, termsWords, termsReadOn } = source.credit;
    const key = JSON.stringify([
      publisher,
      noticeFor(source.sourceId),
      extra?.(source),
      source.publisherPage,
      datasetTitle(source),
      datasetName(language, source),
      source.credit.licenceBasis,
      source.licenceOrTerms === 'ODbL' ? 'ODbL-1.0' : source.licenceOrTerms,
      source.retrievalDate,
      termsWords,
      termsReadOn,
    ]);
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

export function CitationFields({
  source,
  language,
  inPanel = false,
}: {
  inPanel?: boolean;
  source: Citation;
  language: Language;
}) {
  const { sourceId: recordId, credit } = source;
  const id = useId();
  const page = inPanel && source.publisherPage;
  const props = { recordId, language };
  const notice = noticeFor(recordId);
  const attribution = source.licenceOrTerms === 'CC-BY-4.0';
  return (
    <>
      <SourceCredit credit={credit} {...props} />
      <Pair
        label={text(language, 'drawer.dataset')}
        value={datasetName(language, source)}
        valueId={page ? id : undefined}
        {...props}
      />
      {page && (
        <a
          className="publisher-page"
          href={page}
          target="_blank"
          rel="noopener noreferrer"
          aria-labelledby={`${id}-link ${id} ${id}-tab`}
        >
          <span id={`${id}-link`}>{text(language, 'credits.landingPage')}</span>
          <span id={`${id}-tab`} className="visually-hidden">
            {language === 'ar'
              ? 'تفتح في علامة تبويب جديدة'
              : 'Opens in a new tab'}
          </span>
        </a>
      )}
      <Pair
        label={text(language, 'drawer.licence')}
        value={licenceName(language, source.licenceOrTerms)}
        word={licenceWord(source.licenceOrTerms)}
        {...props}
      />
      <Pair
        label={text(language, 'drawer.retrieved')}
        value={source.retrievalDate}
        kind="calendar_date"
        {...props}
      />
      {notice && !credit.termsWords?.includes(notice) && (
        <Pair
          label={text(language, 'drawer.notice')}
          value={notice}
          {...props}
        />
      )}
      {attribution && (
        <Pair
          label={text(language, 'drawer.licenceAddress')}
          value="creativecommons.org/licenses/by/4.0/"
          {...props}
        />
      )}
      {!inPanel && (attribution || notice || recordId === 'fdi_projects') && (
        <span>{text(language, 'drawer.noEndorsement')}</span>
      )}
    </>
  );
}
