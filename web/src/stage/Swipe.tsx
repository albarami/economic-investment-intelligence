/** Comparison alternative to a dragging divider; the baseline is never hidden. */
import { useId, useState, type ReactElement } from 'react';
import { FactChip } from '../facts/FactChip';
import type { FactRegistry } from '../facts/registry';
import { direction, text, type Language, type StringKey } from '../i18n';
import { SegmentText } from './layers/Segments';
import type { TextSegment } from './layers/payload';
import {
  calendarAccepted,
  gisSourceLine,
  type GisSourceLineInput,
} from './map-credits';

export type ScenarioComparison = {
  kind: 'scenario';
  baselineFactId: string;
  changedFactId: string;
};
/**
 * One fixed view of S2-T19's imagery history: its capture date and its fixed
 * local picture, a same-origin path served by the application itself.
 */
export type HistoryView = {
  viewId: string;
  capturedOn: string;
  image: string;
  sha256: string;
  credit: Record<
    'publisher' | 'service' | 'terms' | 'basis',
    readonly TextSegment[]
  >;
};
export type HistoryComparison = {
  kind: 'imagery-history';
  placeId: string;
  /** Identities from the explicitly selected, verified release for this place. */
  releasedIdentities: Readonly<Record<string, string>>;
  beforeViewId: string;
  afterViewId: string;
  /** The closed list of fixed views S2-T19 supplies. */
  views: readonly HistoryView[];
  source: GisSourceLineInput;
};
export type ComparisonInput = ScenarioComparison | HistoryComparison;

export type SwipeStates =
  | { kind: 'scenario'; first: string; second: string }
  | {
      kind: 'imagery-history';
      first: HistoryView;
      second: HistoryView;
      sourceLine: TextSegment[];
    }
  | {
      kind: 'refused';
      reason:
        | 'history_coverage_missing'
        | 'history_view_unverified'
        | 'history_credit_absent'
        | 'swipe_states_same'
        | 'scenario_state_untested'
        | 'history_view_unknown'
        | 'history_view_date_invalid'
        | 'history_view_image_invalid'
        | 'gis_source_line_absent'
        | 'gis_retrieval_date_invalid'
        | 'gis_numeral_outside_chip'
        | 'gis_reference_invalid';
    };

/** A same-origin picture path: no scheme, no host, no parent-folder step. */
const LOCAL_IMAGE =
  /^\/(?:[A-Za-z0-9_-]+[./])*[A-Za-z0-9_-]+\.(?:png|jpe?g|webp)$/;

/** The two states the swipe may show, or the closed reason it shows none. */
export function swipeStates(
  comparison: ComparisonInput,
  registry: FactRegistry,
): SwipeStates {
  if (comparison.kind === 'scenario') {
    const { baselineFactId: first, changedFactId: second } = comparison;
    if (first === second) {
      return { kind: 'refused', reason: 'swipe_states_same' };
    }
    const untested = [first, second].some((id) => {
      const state = registry.resolve(id);
      return (
        state.status !== 'ready' ||
        state.display !== 'value' ||
        state.binding.fact.geography.kind !== 'user_scenario' ||
        !state.binding.fact.input_classes.includes('user_input')
      );
    });
    if (untested) return { kind: 'refused', reason: 'scenario_state_untested' };
    return { kind: 'scenario', first, second };
  }
  if (comparison.views.length < 2) {
    return { kind: 'refused', reason: 'history_coverage_missing' };
  }
  if (
    comparison.views.some(
      (view) =>
        !/^[a-f0-9]{64}$/.test(view.sha256) ||
        comparison.releasedIdentities[view.viewId] !== view.sha256,
    )
  ) {
    return { kind: 'refused', reason: 'history_view_unverified' };
  }
  for (const view of comparison.views) {
    for (const field of ['publisher', 'service', 'terms', 'basis'] as const) {
      if (!view.credit?.[field]?.length) {
        return { kind: 'refused', reason: 'history_credit_absent' };
      }
      const credit = gisSourceLine({
        ...comparison.source,
        attribution: view.credit[field],
      });
      if (credit.kind === 'refused') return credit;
    }
  }
  if (comparison.beforeViewId === comparison.afterViewId) {
    return { kind: 'refused', reason: 'swipe_states_same' };
  }
  const find = (id: string) => comparison.views.find((v) => v.viewId === id);
  const first = find(comparison.beforeViewId);
  const second = find(comparison.afterViewId);
  if (!first || !second) {
    return { kind: 'refused', reason: 'history_view_unknown' };
  }
  if (
    !comparison.views.every((view) =>
      calendarAccepted(view.capturedOn, 'calendar_date'),
    )
  ) {
    return { kind: 'refused', reason: 'history_view_date_invalid' };
  }
  if (!comparison.views.every((view) => LOCAL_IMAGE.test(view.image))) {
    return { kind: 'refused', reason: 'history_view_image_invalid' };
  }
  if (first.image === second.image || first.capturedOn === second.capturedOn) {
    return { kind: 'refused', reason: 'swipe_states_same' };
  }
  const line = gisSourceLine(comparison.source);
  if (line.kind === 'refused') return line;
  return { kind: 'imagery-history', first, second, sourceLine: line.segments };
}

const KEYS = {
  scenario: {
    label: 'comparison.label',
    first: 'comparison.baseline',
    second: 'comparison.changed',
    showFirst: 'comparison.showBaseline',
    showSecond: 'comparison.showChanged',
  },
  'imagery-history': {
    label: 'comparison.history.label',
    first: 'comparison.history.before',
    second: 'comparison.history.after',
    showFirst: 'comparison.history.showBefore',
    showSecond: 'comparison.history.showAfter',
  },
} as const satisfies Record<string, Record<string, StringKey>>;

export function Swipe({
  language,
  comparison,
  registry,
  onOpen,
}: {
  language: Language;
  comparison: ComparisonInput;
  registry: FactRegistry;
  onOpen: (id: string) => void;
}) {
  const controlId = useId();
  const [dates, setDates] = useState<{
    owner: ComparisonInput;
    first: string;
    second: string;
  } | null>(null);
  const [selected, select] = useState<'first' | 'second'>('first');
  const active =
    comparison.kind === 'imagery-history' && dates?.owner === comparison
      ? { ...comparison, beforeViewId: dates.first, afterViewId: dates.second }
      : comparison;
  const states = swipeStates(active, registry);
  if (states.kind === 'refused')
    return states.reason === 'history_coverage_missing' ? (
      <section
        dir={direction(language)}
        aria-label={text(language, 'comparison.history.label')}
      >
        <p role="status">{text(language, 'comparison.history.unavailable')}</p>
      </section>
    ) : null;
  const choose = (which: 'first' | 'second', viewId: string) => {
    if (active.kind !== 'imagery-history') return;
    const next = {
      ...active,
      [which === 'first' ? 'beforeViewId' : 'afterViewId']: viewId,
    };
    if (swipeStates(next, registry).kind === 'refused') return;
    setDates({
      owner: comparison,
      first: next.beforeViewId,
      second: next.afterViewId,
    });
  };
  const keys = KEYS[states.kind];
  const side = (which: 'first' | 'second'): ReactElement =>
    states.kind === 'scenario' ? (
      <FactChip
        variant="value"
        size="standard"
        language={language}
        factId={states[which]}
        registry={registry}
        onOpen={onOpen}
      />
    ) : (
      <>
        <img
          src={states[which].image}
          alt={text(language, keys[which])}
          data-history-image={states[which].viewId}
        />
        <FactChip
          variant="reference"
          language={language}
          kind="calendar_date"
          value={states[which].capturedOn}
          recordId={states[which].viewId}
        />
        <div data-picture-credit={which}>
          {(['publisher', 'service', 'terms', 'basis'] as const).map(
            (field) => (
              <p key={field}>
                <SegmentText
                  segments={states[which].credit[field]}
                  language={language}
                />
              </p>
            ),
          )}
        </div>
      </>
    );
  return (
    <section
      className="scenario-comparison"
      dir={direction(language)}
      aria-label={text(language, keys.label)}
    >
      <div className="comparison-controls">
        <button
          type="button"
          aria-pressed={selected === 'first'}
          onClick={() => select('first')}
        >
          {text(language, keys.showFirst)}
        </button>
        <button
          type="button"
          aria-pressed={selected === 'second'}
          onClick={() => select('second')}
        >
          {text(language, keys.showSecond)}
        </button>
        <button
          type="button"
          onClick={() => {
            select('first');
            setDates(null);
          }}
        >
          {text(language, 'comparison.reset')}
        </button>
      </div>
      {states.kind === 'imagery-history' && active.kind === 'imagery-history'
        ? (['first', 'second'] as const).map((which) => (
            <fieldset key={which}>
              <legend>
                {text(
                  language,
                  which === 'first'
                    ? 'comparison.history.leftDate'
                    : 'comparison.history.rightDate',
                )}
              </legend>
              {active.views.map((view) => {
                const other = states[which === 'first' ? 'second' : 'first'];
                return (
                  <label key={view.viewId}>
                    <input
                      type="radio"
                      name={`${controlId}-${which}`}
                      value={view.viewId}
                      checked={states[which].viewId === view.viewId}
                      disabled={view.capturedOn === other.capturedOn}
                      onChange={() => choose(which, view.viewId)}
                      onKeyDown={(event) => {
                        if (
                          ![
                            'ArrowDown',
                            'ArrowUp',
                            'ArrowLeft',
                            'ArrowRight',
                          ].includes(event.key)
                        )
                          return;
                        event.preventDefault();
                        const inputs = [
                          ...(event.currentTarget
                            .closest('fieldset')
                            ?.querySelectorAll<HTMLInputElement>(
                              'input:not(:disabled)',
                            ) ?? []),
                        ];
                        const forward =
                          event.key === 'ArrowDown' ||
                          event.key ===
                            (language === 'ar' ? 'ArrowLeft' : 'ArrowRight');
                        const index = inputs.indexOf(event.currentTarget);
                        const target =
                          inputs[
                            (index + (forward ? 1 : inputs.length - 1)) %
                              inputs.length
                          ];
                        if (!target) return;
                        target.focus();
                        choose(which, target.value);
                      }}
                    />
                    <FactChip
                      variant="reference"
                      language={language}
                      kind="calendar_date"
                      value={view.capturedOn}
                      recordId={view.viewId}
                    />
                  </label>
                );
              })}
            </fieldset>
          ))
        : null}
      {(['first', 'second'] as const).map((which) => (
        <div
          key={which}
          role="group"
          aria-label={text(language, keys[which])}
          data-emphasis={selected === which}
        >
          <p>{text(language, keys[which])}</p>
          {side(which)}
        </div>
      ))}
      {states.kind === 'imagery-history' ? (
        <p data-credit="gis_imagery_history">
          <SegmentText segments={states.sourceLine} language={language} />
        </p>
      ) : null}
    </section>
  );
}
