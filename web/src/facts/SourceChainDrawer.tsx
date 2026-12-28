/** The registry verifies the entire chain before any citation or figure is drawn. */
import { useEffect, useRef, type RefObject } from 'react';

import { fragmentField } from '../brief/catalogue';
import { contextFamilies } from '../cards/public-context-contract';
import { direction, text, type Language, type StringKey } from '../i18n';
import { LAYER_ENTRIES } from '../stage/layers/registry';
import { FactChip, type ReferenceBinding } from './FactChip';
import { EvidenceMark, WithheldMark } from './ProvenanceMark';
import type { FactRegistry } from './registry';
import {
  CitationFields,
  distinctCredits,
  Pair,
  splitSource,
} from './SourceCredit';
import { methodOf } from './source-words';
import type { Fact, Resolution } from './types';

export interface GuideConversion {
  publishedId: string;
  divisor: string;
}

export function SourceChainDrawer({
  factId,
  guide,
  layer,
  registry,
  language,
  receiptHref,
  outside,
  onClose,
}: {
  factId: string;
  guide?: GuideConversion;
  layer?: string;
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
          layer={layer}
          resolution={resolution}
          registry={registry}
          language={language}
          receiptHref={receiptHref}
        />
      ) : (
        <p data-part="missing">
          {text(language, 'drawer.missing')}
          {resolution.status === 'refused' ? (
            <span data-missing={resolution.missing} />
          ) : null}
        </p>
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

type Ready = Extract<Resolution, { status: 'ready' }>;
type ChainProps = {
  factId: string;
  guide?: GuideConversion;
  resolution: Ready;
  registry: FactRegistry;
  language: Language;
  layer?: string;
  receiptHref?: string;
};

export function MethodWords({
  resolution,
  language,
  conversion = false,
  caption = false,
  layer,
}: {
  resolution: Ready;
  language: Language;
  conversion?: boolean;
  caption?: boolean;
  layer?: string;
}) {
  const key = methodOf(resolution, conversion, layer);
  return key ? (
    <p data-part="method-words">
      {!layer && !caption && (
        <span className="chain-label">{text(language, 'pick.method')} </span>
      )}
      {text(language, key)}
    </p>
  ) : null;
}

export function contextWords(key: string, language: Language): string {
  return (
    fragmentField(key, language === 'ar' ? 'template_ar' : 'template_en') ?? ''
  );
}

export function ContextDetails({
  resolution,
  language,
  ...reference
}: { resolution: Ready; language: Language } & ReferenceBinding) {
  const {
    binding: { metricKey, qualifiers, fact },
    lineage,
  } = resolution;
  return (
    <>
      {' '}
      {metricKey === 'venue_busyness_index' &&
      qualifiers?.hour &&
      qualifiers.day_of_week ? (
        <div className="context-meta">
          <bdi>
            {contextWords(`context_${qualifiers?.day_of_week}`, language)}
          </bdi>
          <FactChip
            variant="reference"
            {...reference}
            kind="published_text"
            value={qualifiers.hour}
            recordId={fact.fact_id}
            language={language}
          />
          <span>{contextWords('context_retrieved', language)}</span>
          <FactChip
            variant="reference"
            {...reference}
            kind="calendar_date"
            value={fact.period}
            recordId={fact.fact_id}
            language={language}
          />
          {!lineage.providerUpdatedOn ? (
            <span>{contextWords('context_update_not_stated', language)}</span>
          ) : (
            <>
              <span>{contextWords('context_updated', language)}</span>
              <FactChip
                variant="reference"
                {...reference}
                kind="calendar_date"
                value={lineage.providerUpdatedOn}
                recordId={fact.fact_id}
                language={language}
              />
            </>
          )}
        </div>
      ) : null}
      {metricKey === 'population_grid_people' && qualifiers?.sex ? (
        <div className="context-meta">
          {!qualifiers?.age_band || qualifiers.age_band === 'all' ? (
            <span>{contextWords('context_all_ages', language)}</span>
          ) : (
            <>
              <span>{contextWords('context_age_band', language)}</span>
              <FactChip
                variant="reference"
                {...reference}
                kind="published_text"
                value={qualifiers.age_band}
                recordId={fact.fact_id}
                language={language}
              />
            </>
          )}
          <span>{contextWords(`context_${qualifiers?.sex}`, language)}</span>
        </div>
      ) : null}
    </>
  );
}

function scopeOf({ geography }: Fact, language: Language) {
  if (geography.kind === 'area_shape') return text(language, 'context.area');
  if (geography.kind === 'national') return text(language, 'drawer.national');
  const code = geography.public_code;
  if (code?.startsWith('district:')) return text(language, 'drawer.district');
  if (code?.startsWith('municipality:'))
    return text(language, 'drawer.municipality');
  if (code?.startsWith('zone:')) return text(language, 'drawer.zone');
  return null;
}

function FigureCaption({ fact, language }: { fact: Fact; language: Language }) {
  const scope = scopeOf(fact, language);
  const period = fact.period;
  const kind = /^\d{4}$/.test(period)
    ? 'calendar_year'
    : /^\d{4}-\d{2}$/.test(period)
      ? 'calendar_month'
      : /^\d{4}-\d{2}-\d{2}$/.test(period)
        ? 'calendar_date'
        : null;
  return (
    <div className="context-caption">
      {kind && (
        <FactChip
          variant="reference"
          kind={kind}
          value={period}
          recordId={fact.fact_id}
          language={language}
        />
      )}
      {scope && (
        <FactChip
          variant="reference"
          kind="published_text"
          value={scope}
          recordId={fact.fact_id}
          language={language}
        />
      )}
    </div>
  );
}

function Figure({ factId, guide, resolution, registry, language }: ChainProps) {
  const { fact, metricKey } = resolution.binding;
  const radianceArea =
    metricKey === contextFamilies.night_lights.metric &&
    fact.geography.kind === 'area_shape';
  const title = layerTitle(metricKey, language);
  const label =
    guide?.publishedId === factId
      ? text(language, 'layers.guide.published')
      : title && fact.label_en === 'Published layer value'
        ? title
        : language === 'ar'
          ? fact.label_ar
          : fact.label_en;
  return (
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
        {radianceArea && <FigureCaption fact={fact} language={language} />}
      </div>
      {metricKey === 'venue_busyness_index' ? (
        <span>{text(language, 'context.venue')}</span>
      ) : (
        !radianceArea && <FigureCaption fact={fact} language={language} />
      )}
      <ContextDetails resolution={resolution} language={language} />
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
      {fact.reliability === 'low_count' && (
        <p data-part="reliability">
          {text(language, 'drawer.reliability.low_count')}
        </p>
      )}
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
    </div>
  );
}

function layerFor(metric: string) {
  return LAYER_ENTRIES.find((item) => item.metricKeys.includes(metric))?.key;
}

function layerTitle(metric: string, language: Language) {
  const layer = layerFor(metric);
  return layer && text(language, `layers.name.${layer}` as StringKey);
}

// Ordinary map records can carry an identifier or retrieval date solely to
// attach the source. They never stand for the measure of a selected feature.
function recordLayer({ binding: { metricKey, fact } }: Ready) {
  const code = fact.geography.public_code;
  if (!code?.startsWith('place:') && !code?.startsWith('feature:')) return;
  if (
    (fact.unit === 'calendar_date' && !metricKey.startsWith('fdi_')) ||
    (fact.unit === 'published_text' &&
      code.slice(code.indexOf(':') + 1) === fact.value)
  )
    return layerFor(metricKey);
}

function ReadyChain(props: ChainProps) {
  const { resolution, language, guide, receiptHref } = props;
  const layer = props.layer ?? recordLayer(resolution);
  const { metricKey, fact } = resolution.binding;
  // Both linked guide prices explain how the per-metre price was obtained.
  const conversion = !layer && guide;
  const credits = distinctCredits(
    resolution.sources.map(splitSource),
    language,
  );
  return (
    <div className="drawer-body" lang={language} dir={direction(language)}>
      {layer ? (
        <div className="drawer-block">
          <p data-part="label">
            {text(language, `layers.name.${layer}` as StringKey)}
          </p>
        </div>
      ) : (
        <Figure {...props} />
      )}
      <div data-part="method" data-method={resolution.lineage.method}>
        {conversion && (
          <div data-part="guide-method">
            <Pair
              label={text(language, 'layers.guide.divisor')}
              value={conversion.divisor}
              recordId={fact.fact_id}
              language={language}
            />
          </div>
        )}
        <MethodWords
          resolution={resolution}
          language={language}
          conversion={!!conversion}
          layer={layer}
        />
        {(conversion ||
          layer === 'land_prices' ||
          methodOf(resolution) === 'pick.method.convert') && (
          <p>{text(language, 'pick.method.guide')}</p>
        )}
        {metricKey === 'place_listing' && (
          <p>{text(language, 'layers.listings.incomplete')}</p>
        )}
        {metricKey === 'station_distance' && (
          <p>{text(language, 'pick.method.rail')}</p>
        )}
        {(layer === 'fdi_projects' || metricKey.startsWith('fdi_')) && (
          <p>
            {text(language, 'layers.fdi.caveat.estimates')} ·{' '}
            {text(language, 'layers.fdi.caveat.coverage')}
          </p>
        )}
      </div>
      <ol data-part="why" className="thread">
        {credits.map((source) => (
          <li key={source.sourceId} data-part="source">
            <CitationFields source={source} language={language} />
          </li>
        ))}
      </ol>
      {receiptHref && (
        <a data-part="receipt" href={receiptHref}>
          {text(language, 'drawer.receipt')}
        </a>
      )}
    </div>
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
