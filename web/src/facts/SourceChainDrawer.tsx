/**
 * One fact's source chain. The receipt address is injected.
 * Dates, codes and hashes render through the reference chip.
 */
import { useEffect, useRef, type RefObject } from 'react';

import { contextFamilies } from '../cards/public-context-contract';
import { direction, text, type Language, type StringKey } from '../i18n';
import { FactChip, type ReferenceBinding } from './FactChip';
import { EvidenceMark, WithheldMark } from './ProvenanceMark';
import type { FactRegistry } from './registry';
import { Pair, SourceCredit, splitSource } from './SourceCredit';
import type { Fact, MissingLink, Reliability, Resolution } from './types';

const MISSING_KEY: Record<MissingLink, StringKey> = {
  fact: 'drawer.link.fact',
  release: 'drawer.link.release',
  table: 'drawer.link.table',
  lineage: 'drawer.link.lineage',
  method: 'drawer.link.method',
  method_version: 'drawer.link.method_version',
  source: 'drawer.link.source',
  publisher: 'drawer.link.publisher',
  licence_basis: 'drawer.link.licence_basis',
  terms_words: 'drawer.link.terms_words',
  terms_read_on: 'drawer.link.terms_read_on',
  dataset_or_page: 'drawer.link.dataset_or_page',
  licence_or_terms: 'drawer.link.licence_or_terms',
  retrieval_date: 'drawer.link.retrieval_date',
  hash: 'drawer.link.hash',
  release_identity: 'drawer.link.release_identity',
  input_class_source: 'drawer.link.input_class_source',
  source_kind: 'drawer.link.source_kind',
  companion: 'drawer.link.companion',
};

export interface GuideConversion {
  publishedId: string;
  divisor: string;
}

export function SourceChainDrawer({
  factId,
  guide,
  registry,
  language,
  receiptHref,
  outside,
  onClose,
}: {
  factId: string;
  guide?: GuideConversion;
  registry: FactRegistry;
  language: Language;
  receiptHref?: string;
  /**
   * A control beside the drawer that stays live while it is open. With one
   * the drawer is not modal: Tab walks the drawer, then that control.
   */
  outside?: RefObject<HTMLElement | null>;
  onClose: () => void;
}) {
  const closeRef = useRef<HTMLButtonElement>(null);
  const dialogRef = useRef<HTMLElement>(null);
  const opened = useRef(false);
  const resolution = registry.resolve(factId);
  useEffect(() => {
    // Opening takes the focus; a later pass leaves it on the control beside.
    if (!opened.current || document.activeElement !== outside?.current)
      closeRef.current?.focus();
    opened.current = true;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
      if (event.key !== 'Tab') return;
      const root = dialogRef.current;
      if (!root) return;
      const items = [...root.querySelectorAll<HTMLElement>('a[href], button')];
      if (items.length === 0) return;
      const first = items[0];
      const last = items[items.length - 1];
      if (!first || !last) return;
      const active = document.activeElement;
      const beside = outside?.current ?? null;
      // The ring: the drawer's own controls, then the control beside it.
      const [edge, entry] = event.shiftKey ? [first, last] : [last, first];
      let next: HTMLElement | null = null;
      if (active === edge) next = beside ?? entry;
      else if (active === beside || !root.contains(active)) next = entry;
      if (!next) return;
      event.preventDefault();
      next.focus();
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onClose, outside]);

  return (
    <aside
      ref={dialogRef}
      className="drawer"
      role="dialog"
      aria-modal={outside ? undefined : 'true'}
      aria-labelledby="source-chain-title"
      data-fact-id={factId}
    >
      <div className="drawer-top">
        <h2 id="source-chain-title" lang="en" dir="ltr">
          {text(language, 'drawer.title')}
        </h2>
        <button
          ref={closeRef}
          type="button"
          className="drawer-close"
          onClick={onClose}
        >
          {text(language, 'drawer.close')}
        </button>
      </div>
      {resolution.status === 'ready' ? (
        <ReadyChain
          factId={factId}
          guide={guide}
          resolution={resolution}
          registry={registry}
          language={language}
          receiptHref={receiptHref}
        />
      ) : (
        <p data-part="missing">
          {resolution.status === 'refused'
            ? text(language, MISSING_KEY[resolution.missing])
            : text(language, 'drawer.missing')}
          {resolution.status === 'refused' ? (
            <span data-missing={resolution.missing} />
          ) : null}
        </p>
      )}
      {resolution.status === 'ready' &&
        registry.payComparison?.nationalId === factId && (
          <OtherTable
            other={registry.payComparison}
            registry={registry}
            language={language}
          />
        )}
    </aside>
  );
}

type ContextFact = { fact: Fact; language: Language } & ReferenceBinding;

export function ContextPeriod({
  fact,
  language,
  kind,
  ...binding
}: ContextFact & { kind: 'calendar_month' | 'calendar_year' }) {
  return (
    <FactChip
      variant="reference"
      kind={kind}
      value={fact.period}
      recordId={fact.fact_id}
      language={language}
      {...binding}
    />
  );
}

/** Area keys can contain coordinates. Describe the context selection instead. */
export function contextGeography(fact: Fact, language: Language) {
  return text(
    language,
    fact.geography.kind === 'area_shape' ? 'context.area' : 'context.venue',
  );
}

function ReadyChain({
  factId,
  guide,
  resolution,
  registry,
  language,
  receiptHref,
}: {
  factId: string;
  guide?: GuideConversion;
  resolution: Extract<Resolution, { status: 'ready' }>;
  registry: FactRegistry;
  language: Language;
  receiptHref?: string;
}) {
  const fact = resolution.binding.fact;
  const metric = resolution.binding.metricKey;
  const monthly = [
    'issued_count',
    'cancelled_count',
    'issued_total',
    'cancelled_total',
    'cancelled_without_bulk',
  ].includes(metric);
  const annual = [
    'residents_count',
    'residents_share',
    'pay_monthly_mean',
    'pay_paid_workers',
  ].includes(metric);
  const radianceArea =
    resolution.binding.metricKey === contextFamilies.night_lights.metric &&
    fact.geography.kind === 'area_shape';
  const label =
    guide?.publishedId === factId
      ? text(language, 'layers.guide.published')
      : language === 'ar'
        ? fact.label_ar
        : fact.label_en;
  return (
    <div className="drawer-body" lang={language} dir={direction(language)}>
      <div className="drawer-block">
        <p data-part="label">{label}</p>
        <div data-part="chip">
          <FactChip
            variant="value"
            size="large"
            factId={factId}
            registry={registry}
            language={language}
            onOpen={() => undefined}
            figure
          />
          {(monthly || annual) && (
            <FactChip
              variant="reference"
              kind={monthly ? 'calendar_month' : 'calendar_year'}
              value={fact.period}
              recordId={fact.period}
              language={language}
            />
          )}
          {radianceArea ? (
            <div className="context-caption">
              <ContextPeriod
                kind="calendar_month"
                fact={fact}
                language={language}
              />
              <FactChip
                variant="reference"
                kind="published_text"
                value={contextGeography(fact, language)}
                recordId={fact.fact_id}
                language={language}
              />
            </div>
          ) : null}
        </div>
        {guide && guide.publishedId !== factId && (
          <div className="guide-original">
            <span>{text(language, 'layers.guide.published')}</span>
            <FactChip
              variant="value"
              size="standard"
              factId={guide.publishedId}
              registry={registry}
              language={language}
              onOpen={() => undefined}
              figure
            />
          </div>
        )}
        {resolution.display === 'withheld' ? (
          <p data-part="withheld">
            <WithheldMark language={language} />
          </p>
        ) : null}
        <p data-part="status">
          <EvidenceMark status={fact.evidence_status} language={language} />
        </p>
      </div>
      <ol data-part="why" className="thread">
        <li data-part="fact">{text(language, 'drawer.fact')}</li>
        <li data-part="table">
          <span className="chain-label">
            {text(language, 'drawer.release')}
          </span>
          <FactChip
            variant="reference"
            language={language}
            kind="published_text"
            value={resolution.table.tableName}
            recordId={resolution.table.tableName}
          />
        </li>
        <li data-part="method">
          {resolution.lineage.methodKey && (
            <p data-part="method-words">
              <span className="chain-label">
                {text(language, 'pick.method')}
              </span>{' '}
              {text(language, `pick.method.${resolution.lineage.methodKey}`)}
            </p>
          )}
          <Pair
            label={text(language, 'drawer.method')}
            value={resolution.lineage.method}
            recordId={resolution.lineage.lineageId}
            language={language}
          />
          <FactChip
            variant="reference"
            language={language}
            kind="published_text"
            value={resolution.lineage.methodVersion}
            recordId={resolution.lineage.methodVersion}
          />
          {guide && (
            <div data-part="guide-method">
              <Pair
                label={text(language, 'layers.guide.divisor')}
                value={guide.divisor}
                recordId={resolution.lineage.lineageId}
                language={language}
              />
              <p>{text(language, 'layers.guide.method')}</p>
            </div>
          )}
        </li>
        {resolution.sources.map(splitSource).map((source) => (
          <li key={source.sourceId} data-part="source">
            <SourceCredit
              credit={source.credit}
              recordId={source.sourceId}
              language={language}
            />
            <Pair
              label={text(language, 'drawer.dataset')}
              value={source.datasetOrPage}
              recordId={source.sourceId}
              language={language}
            />
            <Pair
              label={text(language, 'drawer.licence')}
              value={source.licenceOrTerms}
              recordId={source.sourceId}
              language={language}
            />
            <Pair
              label={text(language, 'drawer.retrieved')}
              language={language}
              kind="calendar_date"
              value={source.retrievalDate}
              recordId={source.sourceId}
            />
            <Pair
              label={text(language, 'drawer.hash')}
              language={language}
              value={source.sha256}
              recordId={source.sourceId}
            />
          </li>
        ))}
      </ol>
      <div className="drawer-block">
        <p data-part="coverage">
          {fact.coverage_keys.map((key) => (
            <span key={key}>{sentence(language, 'coverage', key)}</span>
          ))}
        </p>
        <p data-part="caveat">
          {fact.caveat_keys.map((key) => (
            <span key={key}>{sentence(language, 'caveat', key)}</span>
          ))}
        </p>
        <p data-part="reliability">
          {text(language, reliabilityKey(fact.reliability))}
        </p>
        {receiptHref ? (
          <a data-part="receipt" href={receiptHref}>
            {text(language, 'drawer.receipt')}
          </a>
        ) : null}
      </div>
    </div>
  );
}

const RELIABILITY_KEY: Record<Reliability, StringKey> = {
  standard: 'drawer.reliability.standard',
  low_count: 'drawer.reliability.low_count',
  not_applicable: 'drawer.reliability.not_applicable',
};

function reliabilityKey(value: Reliability): StringKey {
  return RELIABILITY_KEY[value];
}

function OtherTable({
  registry,
  language,
  other,
}: {
  registry: FactRegistry;
  language: Language;
  other: NonNullable<FactRegistry['payComparison']>;
}) {
  const resolution = 'factId' in other ? registry.resolve(other.factId) : null;
  return (
    <section data-other-table="" lang={language} dir={direction(language)}>
      <h3>{text(language, 'market.sheet.other')}</h3>
      {'reason' in other ? (
        <p>
          <FactChip
            variant="reference"
            kind="calendar_year"
            value={other.period}
            recordId={other.period}
            language={language}
          />{' '}
          · {text(language, `market.sheet.${other.reason}`)}
        </p>
      ) : resolution?.status === 'ready' ? (
        <>
          <p>{text(language, 'market.sheet.disagreement')}</p>
          <ReadyChain
            factId={other.factId}
            language={language}
            registry={registry}
            resolution={resolution}
          />
        </>
      ) : (
        <p>{text(language, 'market.sheet.chain_refused')}</p>
      )}
    </section>
  );
}

function sentence(
  language: Language,
  kind: 'coverage' | 'caveat',
  key: string,
): string {
  const full = `${kind}.${key}` as 'coverage.rows_kept' | 'caveat.limits_named';
  if (full === 'coverage.rows_kept' || full === 'caveat.limits_named')
    return text(language, full);
  return '';
}
