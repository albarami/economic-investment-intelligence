/**
 * The Fact chip family. value and compact take a fact id, never free text.
 * No class word or mark is drawn on the chip.
 */
import { useId, useState, type KeyboardEvent, type ReactNode } from 'react';

import {
  direction,
  text,
  unitLabel,
  unitWord,
  type Language,
  type StringKey,
} from '../i18n';
import { formatFactValue, formatRange, type SignMode } from './formatters';
import { NumericInput, type Preset } from './NumericInput';
import type { FactRegistry } from './registry';
import type { Resolution } from './types';
import type { ModeReason, SpendMeter } from '../stage/map-modes';

export type ValueSize = 'hero' | 'large' | 'standard' | 'inline';

export type ReferenceKind =
  'calendar_date' | 'calendar_month' | 'calendar_year' | 'published_text';

type Open = (factId: string) => void;
export type ReferenceBinding =
  { factId: string; onOpen: Open } | { factId?: never; onOpen?: never };

export type FactChipProps =
  | {
      variant: 'operational';
      language: Language;
      meter: SpendMeter | null;
      reason: ModeReason | null;
      factId?: never;
      registry?: never;
    }
  | {
      variant: 'value';
      meter?: never;
      size: ValueSize;
      /** A pending request is inert. Only an unanswered one can be retried. */
      retry?: (() => void) | null;
      factId: string;
      registry: FactRegistry;
      language: Language;
      onOpen: Open;
      figure?: boolean;
    }
  | {
      variant: 'compact';
      meter?: never;
      factId: string;
      registry: FactRegistry;
      language: Language;
      onOpen: Open;
      figure?: boolean;
    }
  | {
      variant: 'input';
      language: Language;
      value: string;
      onChange: (value: string) => void;
      presets: readonly Preset[];
    }
  | {
      variant: 'input';
      kind: 'preset';
      grouped?: boolean;
      language: Language;
      value: number;
      unit: 'metres' | 'kilometres' | 'minutes';
      recordId: string;
    }
  | (ReferenceBinding & {
      variant: 'reference';
      language: Language;
      kind: ReferenceKind;
      value: string;
      recordId: string;
    });

function openLabel(language: Language, head: string) {
  const action = text(language, 'chip.open');
  return language === 'ar' ? `${head}، ${action}` : `${head} ${action}`;
}

function openHandlers(factId: string, onOpen: Open) {
  const open = () => onOpen(factId);
  return {
    onClick: open,
    onKeyDown(event: KeyboardEvent<HTMLButtonElement>) {
      if (event.key !== 'Enter') return;
      event.preventDefault();
      open();
    },
  };
}

function Isolate({
  children,
  language,
  automatic,
  opaque,
}: {
  children: ReactNode;
  language: Language;
  automatic: boolean;
  opaque?: boolean;
}) {
  if (automatic)
    return (
      <bdi className="chip-num" dir="auto" lang={language}>
        {children}
      </bdi>
    );
  return (
    <bdi className="chip-num" dir={opaque ? 'auto' : 'ltr'} lang="en">
      {children}
    </bdi>
  );
}

function suppliedDirection(
  registry: FactRegistry,
  parentId: string,
  directionId: string | undefined,
  language: Language,
): string {
  if (!directionId) return '';
  const referencers = registry.directionReferencers(directionId);
  if (referencers.length !== 1 || referencers[0] !== parentId) return '';
  const resolved = registry.resolve(directionId);
  if (resolved.status !== 'ready' || resolved.display !== 'value') return '';
  const value = resolved.binding.fact.value;
  if (resolved.binding.fact.unit !== 'direction' || typeof value !== 'string')
    return '';
  if (value !== 'higher' && value !== 'lower' && value !== 'equal') return '';
  return text(language, `direction.${value}`);
}

function Words({
  language,
  state,
}: {
  language: Language;
  state: 'refused' | 'no_data' | 'error' | 'loading';
}) {
  const key =
    state === 'no_data'
      ? 'chip.noData'
      : state === 'loading'
        ? 'chip.loading'
        : state === 'error'
          ? 'chip.error'
          : 'chip.refused';
  const label = text(language, key);
  if (state === 'loading')
    return <span className="chip-skeleton" aria-label={label} />;
  return <span className="chip-unit">{label}</span>;
}

export function rangeText(
  registry: FactRegistry,
  lowId: string,
  highId: string,
  unit: string,
  language: Language,
): string | null {
  const low = registry.resolve(lowId);
  const high = registry.resolve(highId);
  if (low.status !== 'ready' || high.status !== 'ready') return null;
  if (typeof low.binding.fact.value !== 'number') return null;
  if (typeof high.binding.fact.value !== 'number') return null;
  const formatted = formatRange(
    low.binding.fact.value,
    high.binding.fact.value,
    unit,
    language,
  );
  return formatted.ok ? formatted.text : null;
}

function Bound({
  name,
  shown,
  factId,
  onOpen,
}: {
  name: 'low' | 'high';
  shown: string;
  factId: string;
  onOpen: Open;
}) {
  return (
    <span
      data-bound={name}
      onClick={(event) => {
        event.stopPropagation();
        onOpen(factId);
      }}
      onKeyDown={(event) => {
        if (event.key !== 'Enter') return;
        event.preventDefault();
        event.stopPropagation();
        onOpen(factId);
      }}
    >
      {shown}
    </span>
  );
}

function readyBody(
  resolution: Extract<Resolution, { status: 'ready' }>,
  {
    registry,
    language,
    factId,
    onOpen,
    variant,
  }: Extract<FactChipProps, { variant: 'value' | 'compact' }>,
): { state: string; label: string; body: ReactNode } {
  if (resolution.display === 'withheld') {
    // The reason in words, never a value and never zero (decision 0042 item 7).
    const reason = text(language, 'chip.withheld');
    return {
      state: 'withheld',
      label: openLabel(language, reason),
      body: <span className="chip-withheld chip-unit">{reason}</span>,
    };
  }
  const fact = resolution.binding.fact;
  const sign: SignMode =
    resolution.binding.presentation === 'change' ? 'always' : 'auto';
  const formatted = formatFactValue(
    fact.value,
    fact.unit,
    language,
    'fact',
    sign,
    resolution.binding.metricKey,
  );
  if (!formatted.ok) {
    const label = text(language, 'chip.error');
    return {
      state: 'error',
      label,
      body: <span className="chip-unit">{label}</span>,
    };
  }
  let range: string | null = null;
  let lowShown: string | null = null;
  let highShown: string | null = null;
  if (resolution.binding.presentation === 'estimated_count') {
    const lowId = resolution.binding.rangeLowId;
    const highId = resolution.binding.rangeHighId;
    if (!lowId || !highId) {
      const label = text(language, 'chip.error');
      return {
        state: 'error',
        label,
        body: <span className="chip-unit">{label}</span>,
      };
    }
    const low = registry.resolve(lowId);
    const high = registry.resolve(highId);
    if (low.status !== 'ready' || high.status !== 'ready') {
      const label = text(language, 'chip.error');
      return {
        state: 'error',
        label,
        body: <span className="chip-unit">{label}</span>,
      };
    }
    if (typeof low.binding.fact.value !== 'number') {
      const label = text(language, 'chip.error');
      return {
        state: 'error',
        label,
        body: <span className="chip-unit">{label}</span>,
      };
    }
    if (typeof high.binding.fact.value !== 'number') {
      const label = text(language, 'chip.error');
      return {
        state: 'error',
        label,
        body: <span className="chip-unit">{label}</span>,
      };
    }
    const left = formatFactValue(low.binding.fact.value, fact.unit, language);
    const right = formatFactValue(high.binding.fact.value, fact.unit, language);
    if (!left.ok || !right.ok) {
      const label = text(language, 'chip.error');
      return {
        state: 'error',
        label,
        body: <span className="chip-unit">{label}</span>,
      };
    }
    lowShown = left.text;
    highShown = right.text;
    range = `${left.text}\u2013${right.text}`;
  }
  // The map's compact class limits retain their existing scale unit.
  const times =
    variant === 'value' &&
    fact.unit === 'ratio' &&
    (resolution.binding.metricKey === 'ranked_ratio' ||
      resolution.binding.metricKey === 'electricity_growth_class');
  const unit = times
    ? text(language, 'pick.unit.times')
    : fact.unit === 'percent'
      ? null
      : unitLabel(
          language,
          fact.unit,
          resolution.binding.metricKey,
          resolution.binding.qualifiers?.indicator,
        );
  const signed =
    resolution.binding.presentation === 'change'
      ? suppliedDirection(
          registry,
          resolution.binding.fact.fact_id,
          resolution.binding.directionId,
          language,
        )
      : '';
  const head = [formatted.text, unit, signed].filter((part) => part).join(' ');
  return {
    state: 'ready',
    label: openLabel(language, head),
    body: (
      <bdi className="chip-root">
        <span className="chip-figure">
          <Isolate
            language={language}
            automatic={fact.unit.startsWith('calendar')}
            opaque={fact.unit === 'published_text'}
          >
            {formatted.text}
          </Isolate>
          {unit ? <span className="chip-unit">{unit}</span> : null}
          {signed ? <span className="chip-unit">{signed}</span> : null}
        </span>
        {range && lowShown && highShown ? (
          <span className="chip-range">
            <span className="chip-unit">{text(language, 'chip.range')}</span>
            <Isolate language={language} automatic={false}>
              <Bound
                name="low"
                shown={lowShown}
                factId={factId}
                onOpen={onOpen}
              />
              {'\u2013'}
              <Bound
                name="high"
                shown={highShown}
                factId={factId}
                onOpen={onOpen}
              />
            </Isolate>
          </span>
        ) : null}
      </bdi>
    ),
  };
}

export function FactChip(props: FactChipProps) {
  if (props.variant === 'operational') return <OperationalChip {...props} />;
  if (props.variant === 'input') {
    if ('kind' in props) {
      const formatted = formatFactValue(
        props.value,
        props.unit,
        props.language,
      );
      return (
        <span
          className="chip chip-input"
          data-fact-chip="input"
          data-kind="preset"
          data-record={props.recordId}
          data-state={formatted.ok ? 'ready' : 'error'}
        >
          {!props.grouped && (
            <span className="chip-tag">
              {text(props.language, 'input.yours')}
            </span>
          )}
          {formatted.ok ? (
            <>
              <Isolate language={props.language} automatic={false}>
                {formatted.text}
              </Isolate>{' '}
              <span className="chip-unit">
                {unitWord(props.language, props.unit)}
              </span>
            </>
          ) : (
            <Words language={props.language} state="error" />
          )}
        </span>
      );
    }
    return (
      <NumericInput
        language={props.language}
        value={props.value}
        onChange={props.onChange}
        presets={props.presets}
      />
    );
  }
  if (props.variant === 'reference') {
    const formatted = formatFactValue(
      props.value,
      props.kind,
      props.language,
      'reference',
    );
    if (!formatted.ok) {
      return (
        <span
          className="chip"
          data-fact-chip="reference"
          data-kind={props.kind}
          data-state="error"
        >
          <Words language={props.language} state="error" />
        </span>
      );
    }
    const attributes = {
      className: 'chip',
      'data-fact-chip': props.variant,
      'data-kind': props.kind,
      'data-state': 'ready',
      'data-record': props.recordId,
    };
    const body = (
      <Isolate
        language={props.language}
        automatic={props.kind.startsWith('calendar')}
        opaque={props.kind === 'published_text'}
      >
        {formatted.text}
      </Isolate>
    );
    if (!props.onOpen) return <span {...attributes}>{body}</span>;
    return (
      <button
        type="button"
        {...attributes}
        data-fact-id={props.factId}
        aria-label={openLabel(props.language, formatted.text)}
        {...openHandlers(props.factId, props.onOpen)}
      >
        {body}
      </button>
    );
  }
  const resolution = props.registry.resolve(props.factId);
  const view =
    resolution.status === 'ready'
      ? readyBody(resolution, props)
      : {
          state:
            resolution.status === 'loading'
              ? 'loading'
              : resolution.status === 'no_data'
                ? 'no_data'
                : 'refused',
          label: text(
            props.language,
            resolution.status === 'loading'
              ? 'chip.loading'
              : resolution.status === 'no_data'
                ? 'chip.noData'
                : 'chip.refused',
          ),
          body: (
            <Words
              language={props.language}
              state={
                resolution.status === 'loading'
                  ? 'loading'
                  : resolution.status === 'no_data'
                    ? 'no_data'
                    : 'refused'
              }
            />
          ),
        };
  const size = props.variant === 'value' ? props.size : 'compact';
  if (props.figure) {
    return (
      <span
        className="chip"
        data-fact-chip={props.variant}
        data-fact-id={props.factId}
        data-state={view.state}
        data-size={size}
        data-figure="true"
      >
        {view.body}
      </span>
    );
  }
  const pending =
    view.state === 'loading' &&
    props.variant === 'value' &&
    props.retry !== undefined;
  const retry = pending && props.retry;
  return (
    <button
      type="button"
      className="chip"
      data-fact-chip={props.variant}
      data-fact-id={props.factId}
      data-state={view.state}
      data-size={size}
      aria-label={retry ? text(props.language, 'places.retry') : view.label}
      {...(retry
        ? { onClick: retry }
        : pending
          ? { 'aria-disabled': true, tabIndex: -1 }
          : openHandlers(props.factId, props.onOpen))}
    >
      {view.body}
      {retry && (
        <span className="chip-unit">
          {text(props.language, 'places.retry')}
        </span>
      )}
    </button>
  );
}

/** One operational object, no release identity and no arithmetic. */
function OperationalChip({
  meter,
  language,
  reason,
}: Extract<FactChipProps, { variant: 'operational' }>) {
  const [open, setOpen] = useState(false);
  const panelId = useId();
  const quantity = (
    name: string,
    label: StringKey,
    value: number | string,
    unit: 'count' | 'usd' | 'published_text' | 'calendar_date',
  ) => {
    const formatted = formatFactValue(
      value,
      unit,
      language,
      unit === 'published_text' ? 'reference' : 'operational',
    );
    return (
      <span className="operational-quantity" data-quantity={name}>
        <span className="chip-unit">{text(language, label)}</span>
        {formatted.ok ? (
          <Isolate language={language} automatic={unit === 'calendar_date'}>
            {formatted.text}
          </Isolate>
        ) : (
          <Words language={language} state="error" />
        )}
      </span>
    );
  };
  return (
    <div
      className="operational-meter"
      data-fact-chip={meter === null ? undefined : 'operational'}
      data-state={meter === null ? 'withheld' : 'ready'}
      onKeyDown={(event) => {
        if (event.key === 'Escape') setOpen(false);
      }}
      lang={language}
      dir={direction(language)}
    >
      {meter === null ? (
        <div className="chip">
          <span className="chip-withheld" />
          <span>
            {text(language, 'operational.unavailable').replace(
              '{reason}',
              text(language, `mapModes.${reason ?? 'network'}`),
            )}
          </span>
        </div>
      ) : (
        <>
          <button
            type="button"
            className="chip"
            aria-expanded={open}
            aria-controls={open ? panelId : undefined}
            onClick={() => setOpen(!open)}
          >
            <span className="operational-quantities">
              <span>{text(language, 'operational.title')}</span>
              {quantity(
                'requests',
                'operational.requests',
                meter.billable_requests,
                'count',
              )}
              {quantity(
                'limit',
                'operational.limit',
                meter.request_limit,
                'count',
              )}
              {quantity('spend', 'operational.spend', meter.spend_usd, 'usd')}
              {quantity(
                'ceiling',
                'operational.ceiling',
                meter.ceiling_usd,
                'usd',
              )}
              <span>{text(language, 'chip.open')}</span>
            </span>
          </button>
          {meter.warning ? (
            <p role="status">{text(language, 'operational.warning')}</p>
          ) : null}
          {open ? (
            <section
              id={panelId}
              role="region"
              aria-label={text(language, 'operational.title')}
            >
              <dl>
                <dt>{text(language, 'operational.source')}</dt>
                <dd>{text(language, 'operational.journal')}</dd>
                <dt>{text(language, 'operational.method')}</dt>
                <dd>{text(language, 'operational.calculation')}</dd>
                <dt>{text(language, 'operational.price')}</dt>
                <dd>
                  {quantity(
                    'price',
                    'operational.priceUnit',
                    meter.price_per_thousand_usd,
                    'usd',
                  )}
                </dd>
                <dt>{text(language, 'operational.defaultPriceRead')}</dt>
                <dd>
                  {quantity(
                    'retrieved',
                    'operational.retrieved',
                    meter.default_price_retrieved_on,
                    'calendar_date',
                  )}
                </dd>
                <dt>{text(language, 'operational.ceiling')}</dt>
                <dd>
                  {quantity(
                    'ceiling',
                    'operational.ceiling',
                    meter.ceiling_usd,
                    'usd',
                  )}
                </dd>
              </dl>
            </section>
          ) : null}
        </>
      )}
    </div>
  );
}
