/** C36-C38, application-owned text and one isolated display fact per card. */
import { useId, useRef, useState, type ReactElement } from 'react';
import { fragmentField } from '../brief/catalogue';
import { FactChip } from '../facts/FactChip';
import { WithheldMark } from '../facts/ProvenanceMark';
import { contextGeography, ContextPeriod } from '../facts/SourceChainDrawer';
import { Pair, SourceCredit, splitSource } from '../facts/SourceCredit';
import type { FactRegistry } from '../facts/registry';
import type { Resolution, SourceMetadata } from '../facts/types';
import type { Language } from '../i18n';
import { text } from '../i18n';
import { formatFactValue } from '../facts/formatters';
import { contextFamilies, type ContextFamily } from './public-context-contract';
import './public-context.css';

type Day =
  | 'monday'
  | 'tuesday'
  | 'wednesday'
  | 'thursday'
  | 'friday'
  | 'saturday'
  | 'sunday';
type Ready = { state: 'ready'; factId: string };
export type ContextPayload =
  | (Ready & { family: 'night_lights' })
  | (Ready & {
      family: 'venue_busyness';
      retrievedOn: string;
      providerUpdatedOn: string | null;
      day: Day;
      hour: string;
    })
  | (Ready & {
      family: 'population_age_sex';
      ageBand: string | null;
      sex: 'female' | 'male' | 'none';
    })
  | {
      family: ContextFamily;
      state: 'no_data';
      reason: 'missing_input' | 'no_forecast';
    };

function words(key: string, language: Language): string {
  return (
    fragmentField(key, language === 'ar' ? 'template_ar' : 'template_en') ?? ''
  );
}

function dateAccepted(value: unknown): value is string {
  return (
    typeof value === 'string' &&
    formatFactValue(value, 'calendar_date', 'en', 'reference').ok
  );
}

function hasContextShape(payload: unknown): payload is ContextPayload {
  if (!payload || typeof payload !== 'object') return false;
  const item = payload as Record<string, unknown>;
  if (
    typeof item.family !== 'string' ||
    !Object.hasOwn(contextFamilies, item.family)
  )
    return false;
  const family = item.family as ContextFamily;
  if (item.state === 'no_data') {
    return (
      Object.keys(item).length === 3 &&
      (item.reason === 'missing_input' ||
        (family === 'venue_busyness' && item.reason === 'no_forecast'))
    );
  }
  if (item.state !== 'ready' || typeof item.factId !== 'string') return false;
  const keys = ['family', 'state', 'factId'];
  if (family === 'venue_busyness') {
    keys.push('retrievedOn', 'providerUpdatedOn', 'day', 'hour');
    if (
      !dateAccepted(item.retrievedOn) ||
      (item.providerUpdatedOn !== null && !dateAccepted(item.providerUpdatedOn))
    )
      return false;
    if (
      ![
        'monday',
        'tuesday',
        'wednesday',
        'thursday',
        'friday',
        'saturday',
        'sunday',
      ].includes(String(item.day))
    )
      return false;
    if (
      typeof item.hour !== 'string' ||
      !/^(?:[0-9]|1[0-9]|2[0-3])$/.test(item.hour)
    )
      return false;
  }
  if (family === 'population_age_sex') {
    keys.push('ageBand', 'sex');
    if (
      item.ageBand !== null &&
      (typeof item.ageBand !== 'string' ||
        !formatFactValue(item.ageBand, 'published_text', 'en', 'reference').ok)
    )
      return false;
    if (!['female', 'male', 'none'].includes(String(item.sex))) return false;
  }
  if (
    Object.keys(item).length !== keys.length ||
    Object.keys(item).some((key) => !keys.includes(key))
  )
    return false;
  return true;
}

function resolveContext(payload: unknown, registry: FactRegistry) {
  if (!hasContextShape(payload)) return null;
  if (payload.state === 'no_data') return { status: 'no_data' } as const;
  const resolved = registry.resolve(payload.factId);
  if (
    resolved.status === 'refused' &&
    resolved.missing === 'terms_words' &&
    resolved.sourceId
  )
    return resolved;
  return resolved.status === 'ready' && matchesContext(payload, resolved)
    ? resolved
    : null;
}

export function contextAccepted(
  payload: unknown,
  registry: FactRegistry,
): payload is ContextPayload {
  const resolved = resolveContext(payload, registry);
  return resolved !== null && resolved.status !== 'refused';
}

function matchesContext(
  item: Extract<ContextPayload, Ready>,
  resolved: Extract<Resolution, { status: 'ready' }>,
): boolean {
  const { family } = item;
  const { binding, table } = resolved;
  const fact = binding.fact;
  const spec = contextFamilies[family];
  if (
    binding.metricKey !== spec.metric ||
    fact.unit !== spec.unit ||
    table.tableName !== spec.table ||
    fact.label_en !== spec.label
  )
    return false;
  if (
    (fact.provenance !== 'public' && fact.provenance !== 'suppressed') ||
    fact.evidence_status !== 'observed' ||
    binding.presentation !== 'ordinary'
  )
    return false;
  if (fact.input_classes.length !== 1 || fact.input_classes[0] !== 'public')
    return false;
  if (
    !fact.caveat_keys.includes(spec.caveat) ||
    fact.geography.kind !== spec.geography ||
    fact.geography.apportioned_from !== undefined
  )
    return false;
  if (
    family === 'night_lights' &&
    fact.caveat_keys.includes('grid_cells_summed')
  )
    return false;
  if (
    family === 'venue_busyness' &&
    (fact.period !== item.retrievedOn ||
      resolved.lineage.rowRetrievalDate !== item.retrievedOn ||
      resolved.lineage.providerUpdatedOn !== item.providerUpdatedOn ||
      binding.qualifiers?.day_of_week !== item.day ||
      binding.qualifiers?.hour !== item.hour)
  )
    return false;
  if (
    family === 'population_age_sex' &&
    (binding.qualifiers?.age_band !== (item.ageBand ?? 'all') ||
      binding.qualifiers?.sex !== item.sex)
  )
    return false;
  return true;
}

type Level = 'answer' | 'comparison' | 'evidence';

/** Native buttons supply Enter, Space and pointer activation without dragging. */
function ContextLevel({
  level,
  language,
  factId,
  children,
}: {
  level: Level;
  language: Language;
  factId?: string;
  children: ReactElement | null;
}) {
  const id = useId();
  const [open, setOpen] = useState(level === 'answer');
  return (
    <section data-context-level={level}>
      <button
        type="button"
        id={`${id}-control`}
        aria-expanded={open}
        aria-controls={`${id}-content`}
        onClick={() => setOpen(!open)}
      >
        {words(`context_level_${level}`, language)}
      </button>
      <div
        id={`${id}-content`}
        role="region"
        aria-labelledby={`${id}-control`}
        hidden={!open}
        data-fact-id={factId}
        className="context-level-body"
      >
        {open ? children : null}
      </div>
    </section>
  );
}

/** Read the same resolved chain as the answer; citation text may contain digits. */
function ContextEvidence({
  resolved,
  language,
}: {
  resolved: Extract<Resolution, { status: 'ready' }>;
  language: Language;
}) {
  const fields = [
    ['drawer.release', resolved.table.tableName, resolved.binding.fact.fact_id],
    ['drawer.method', resolved.lineage.method, resolved.lineage.lineageId],
  ] as const;
  return (
    <dl className="context-chain">
      {fields.map(([label, value, recordId]) => (
        <div key={label}>
          <dt>{text(language, label)}</dt>
          <dd>
            <FactChip
              variant="reference"
              kind="published_text"
              value={value}
              recordId={recordId}
              language={language}
            />
            {label === 'drawer.method' ? (
              <FactChip
                variant="reference"
                kind="published_text"
                value={resolved.lineage.methodVersion}
                recordId={resolved.lineage.lineageId}
                language={language}
              />
            ) : null}
          </dd>
        </div>
      ))}
      {resolved.sources.map(splitSource).map((source) => (
        <div key={source.sourceId} data-context-source={source.sourceId}>
          <dt>{text(language, 'drawer.source')}</dt>
          <dd>
            <SourceCredit
              credit={source.credit}
              recordId={source.sourceId}
              language={language}
            />
            {(
              [
                ['drawer.dataset', source.datasetOrPage, 'published_text'],
                ['drawer.licence', source.licenceOrTerms, 'published_text'],
                ['drawer.retrieved', source.retrievalDate, 'calendar_date'],
                ['drawer.hash', source.sha256, 'published_text'],
              ] as const
            ).map(([label, value, kind]) => (
              <Pair
                key={label}
                label={text(language, label)}
                value={value}
                kind={kind}
                recordId={source.sourceId}
                language={language}
              />
            ))}
          </dd>
        </div>
      ))}
    </dl>
  );
}

function WithheldExplanation({
  language,
  family,
}: {
  language: Language;
  family: ContextFamily;
}) {
  const action = useRef<HTMLButtonElement>(null);
  const drawer = useRef<HTMLDialogElement>(null);
  const title = useId();
  const why = text(language, 'context.why');
  return (
    <>
      <button
        type="button"
        ref={action}
        aria-haspopup="dialog"
        onClick={() => drawer.current?.showModal()}
      >
        {why}
      </button>
      {/* Keep the sheet from handling Escape before the native dialog. */}
      <dialog
        ref={drawer}
        className="drawer"
        aria-labelledby={title}
        onKeyDown={(event) => event.stopPropagation()}
        onClose={() => action.current?.focus()}
      >
        <div className="drawer-block">
          <div className="drawer-top">
            <h3 id={title}>{why}</h3>
            <button
              type="button"
              className="drawer-close"
              onClick={() => drawer.current?.close()}
            >
              {text(language, 'drawer.close')}
            </button>
          </div>
          <span>{text(language, 'context.rule')}</span>
          <span>
            {text(
              language,
              family === 'venue_busyness'
                ? 'context.nearbyTime'
                : 'context.wider',
            )}
          </span>
        </div>
      </dialog>
    </>
  );
}

function SourceField({
  source,
  field,
  language,
}: {
  source: SourceMetadata;
  field: 'publisher' | 'datasetOrPage' | 'retrievalDate';
  language: Language;
}) {
  return (
    <FactChip
      variant="reference"
      kind={field === 'retrievalDate' ? 'calendar_date' : 'published_text'}
      value={source[field]}
      recordId={source.sourceId}
      language={language}
    />
  );
}

/**
 * The first source of each different publisher, in the order of the sources.
 * Names are compared as published: one differing character is another name.
 */
function firstOfEachPublisher(sources: SourceMetadata[]): SourceMetadata[] {
  return sources.filter(
    (source, index) =>
      sources.findIndex((row) => row.publisher === source.publisher) === index,
  );
}

/**
 * Marks the card whose figure cannot fit it at the size of its class; the
 * stylesheet alone sets that figure smaller. It is measured again, with the
 * mark taken off first, at each change of the card's text, of the window, of
 * the loaded fonts and of the card's own box, which a hidden deck gives it
 * only when it is shown. No digit is read or counted.
 */
function watchFigureFit(card: HTMLElement | null) {
  if (!card) return;
  const measure = () => {
    card.removeAttribute('data-fit');
    const chip = card.querySelector(
      '[data-context-level="answer"] [data-fact-chip="value"]',
    );
    if (chip && chip.scrollWidth > chip.clientWidth)
      card.setAttribute('data-fit', 'tight');
  };
  measure();
  const changes = new MutationObserver(measure);
  changes.observe(card, {
    characterData: true,
    childList: true,
    subtree: true,
  });
  // The mark may change the height of the card, so its box is answered in
  // the next frame and never inside the observer's own delivery.
  const box =
    typeof ResizeObserver === 'undefined'
      ? null
      : new ResizeObserver(() => requestAnimationFrame(measure));
  box?.observe(card);
  window.addEventListener('resize', measure);
  void document.fonts?.ready.then(measure);
  return () => {
    changes.disconnect();
    box?.disconnect();
    window.removeEventListener('resize', measure);
  };
}

function ContextFooter({
  sources,
  language,
}: {
  sources: SourceMetadata[];
  language: Language;
}) {
  return (
    <footer>
      {sources.map((source) => (
        <p className="context-caption" key={source.sourceId}>
          <SourceField field="publisher" source={source} language={language} />
          <SourceField
            field="datasetOrPage"
            source={source}
            language={language}
          />
          <span>{text(language, 'drawer.retrieved')}</span>
          <SourceField
            field="retrievalDate"
            source={source}
            language={language}
          />
        </p>
      ))}
    </footer>
  );
}

export function PublicContextCard({
  payload,
  registry,
  language,
  onOpen,
}: {
  payload: ContextPayload;
  registry: FactRegistry;
  language: Language;
  onOpen: (factId: string) => void;
}) {
  const resolved = resolveContext(payload, registry);
  if (!resolved) return null;
  const spec = contextFamilies[payload.family];
  const reason =
    payload.state === 'no_data'
      ? payload.reason === 'no_forecast'
        ? 'context_no_forecast'
        : 'context_no_data'
      : resolved?.status === 'ready' && resolved.display === 'withheld'
        ? 'context_withheld_reason'
        : null;
  return (
    <article
      className="public-context-card"
      ref={watchFigureFit}
      data-context-family={payload.family}
      lang={language}
      dir={language === 'ar' ? 'rtl' : 'ltr'}
    >
      <header>
        <h2>
          <bdi>{words(payload.family, language)}</bdi>
        </h2>
      </header>
      <ContextLevel
        level="answer"
        language={language}
        factId={payload.state === 'ready' ? payload.factId : undefined}
      >
        {payload.state === 'no_data' ? (
          <p data-state="NO_DATA">{words(reason!, language)}</p>
        ) : resolved.status === 'refused' ? null : (
          <>
            {resolved?.status === 'ready' && resolved.display === 'withheld' ? (
              <div
                className="layer-sample context-withheld"
                data-pattern="hatch-lock"
                data-state="withheld"
              >
                <span className="layer-hatch" aria-hidden="true" />
                <span className="chip-withheld">
                  <WithheldMark language={language} />
                </span>
                <p>{words('context_withheld_reason', language)}</p>
                <WithheldExplanation
                  language={language}
                  family={payload.family}
                />
              </div>
            ) : (
              <FactChip
                variant="value"
                size="large"
                factId={payload.factId}
                registry={registry}
                language={language}
                onOpen={onOpen}
              />
            )}
            {resolved.status === 'ready' &&
            payload.family === 'night_lights' ? (
              <ContextPeriod
                kind="calendar_month"
                fact={resolved.binding.fact}
                factId={payload.factId}
                onOpen={onOpen}
                language={language}
              />
            ) : null}
            {payload.family === 'venue_busyness' ? (
              <div className="context-meta">
                <bdi>{words(`context_${payload.day}`, language)}</bdi>
                <FactChip
                  variant="reference"
                  factId={payload.factId}
                  onOpen={onOpen}
                  kind="published_text"
                  value={payload.hour}
                  recordId={payload.factId}
                  language={language}
                />
                <span>{words('context_retrieved', language)}</span>
                <FactChip
                  variant="reference"
                  factId={payload.factId}
                  onOpen={onOpen}
                  kind="calendar_date"
                  value={payload.retrievedOn}
                  recordId={payload.factId}
                  language={language}
                />
                {payload.providerUpdatedOn === null ? (
                  <span>{words('context_update_not_stated', language)}</span>
                ) : (
                  <>
                    <span>{words('context_updated', language)}</span>
                    <FactChip
                      variant="reference"
                      factId={payload.factId}
                      onOpen={onOpen}
                      kind="calendar_date"
                      value={payload.providerUpdatedOn}
                      recordId={payload.factId}
                      language={language}
                    />
                  </>
                )}
              </div>
            ) : null}
            {payload.family === 'population_age_sex' ? (
              <div className="context-meta">
                {payload.ageBand === null ? (
                  <span>{words('context_all_ages', language)}</span>
                ) : (
                  <>
                    <span>{words('context_age_band', language)}</span>
                    <FactChip
                      variant="reference"
                      factId={payload.factId}
                      onOpen={onOpen}
                      kind="published_text"
                      value={payload.ageBand}
                      recordId={payload.factId}
                      language={language}
                    />
                  </>
                )}
                <span>{words(`context_${payload.sex}`, language)}</span>
              </div>
            ) : null}
            <button type="button" onClick={() => onOpen(payload.factId)}>
              {words('context_source', language)}
            </button>
          </>
        )}
      </ContextLevel>
      {resolved.status === 'ready' ? (
        <div className="context-caption">
          <span>{text(language, 'drawer.source')}</span>
          {firstOfEachPublisher(resolved.sources).map((source) => (
            <SourceField
              key={source.sourceId}
              field="publisher"
              source={source}
              language={language}
            />
          ))}
          {/* The selection label is catalogue copy, never publisher text. */}
          <bdi
            data-record={resolved.binding.fact.fact_id}
            data-geography={resolved.binding.fact.geography.kind}
          >
            {contextGeography(resolved.binding.fact, language)}
          </bdi>
          {payload.state === 'ready' &&
          payload.family === 'population_age_sex' ? (
            <ContextPeriod
              kind="calendar_year"
              fact={resolved.binding.fact}
              factId={payload.factId}
              onOpen={onOpen}
              language={language}
            />
          ) : null}
        </div>
      ) : null}
      <ContextLevel
        level="comparison"
        language={language}
        factId={payload.state === 'ready' ? payload.factId : undefined}
      >
        <p>{words(spec.comparison, language)}</p>
      </ContextLevel>
      <p data-caveat={spec.caveat}>
        <bdi>{words(spec.caveat, language)}</bdi>
      </p>
      {resolved.status === 'ready' ? (
        <ContextFooter sources={resolved.sources} language={language} />
      ) : null}
      <ContextLevel
        level="evidence"
        language={language}
        factId={payload.state === 'ready' ? payload.factId : undefined}
      >
        <>
          {reason ? <p>{words(reason, language)}</p> : null}
          {resolved.status === 'refused' ? (
            <div data-context-source={resolved.sourceId}>
              <span data-missing="terms_words">
                {text(language, 'drawer.link.terms_words')}
              </span>
            </div>
          ) : resolved.status === 'ready' ? (
            <ContextEvidence resolved={resolved} language={language} />
          ) : null}
        </>
      </ContextLevel>
    </article>
  );
}
