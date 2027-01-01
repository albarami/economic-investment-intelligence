/**
 * The card of the one chosen place (decision 0218 item 4): its name, its
 * reach, what the service holds there in the service's own order, and the
 * questions that can be asked from it. A second spot is offered beside it
 * and, on request, shown side by side with it.
 */
import { useEffect, useId, useRef } from 'react';
import {
  DISTANCE_PRESETS,
  DRIVE_PRESETS,
  WALK_PRESETS,
} from '../../controls/presets';
import { FactChip } from '../../facts/FactChip';
import type { FactRegistry } from '../../facts/registry';
import { direction, text, type Language, type StringKey } from '../../i18n';
import {
  EnglishName,
  nameMark,
  pageName,
  SegmentText,
} from '../../stage/layers/Segments';
import {
  backPlace,
  cancelSecond,
  changeToSecond,
  chooseReach,
  compareSecond,
  retryPlace,
} from '../../state/area-actions';
import {
  useArea,
  type ChoiceName,
  type PlaceAnswer,
  type PlaceChoice,
  type SecondPlace,
} from '../../state/store';
import { examples, hasDestination, question } from '../opening/routes';
import {
  Credit,
  partOf,
  Rows,
  type Part,
  type Row,
  type Show,
  type Shown,
} from './slots';
import '../../styles/press.css';

type Open = (factId: string, from?: FactRegistry) => void;

const REACHES = [
  ['pick.reach.distance', DISTANCE_PRESETS],
  ['pick.reach.walk', WALK_PRESETS],
  ['pick.reach.drive', DRIVE_PRESETS],
] as const;

/** The parts of the exact spot. When none gives anything, one sentence says so. */
const SPOT: readonly Part['key'][] = ['building', 'plot', 'zoning', 'places'];

/** The card offers at most this many questions; all topics stand below it. */
const OFFERED = 4;

const WAITING: Partial<Record<PlaceChoice['phase'], StringKey>> = {
  pending: 'pick.reading',
  outside: 'pick.outside',
  no_data: 'pick.noData',
};

const SECOND: Partial<Record<SecondPlace['phase'], StringKey>> = {
  offered: 'pick.second.offer',
  pending: 'pick.reading',
  outside: 'pick.outside',
  no_data: 'pick.noData',
  failed: 'pick.failed',
};

function PlaceName({
  named,
  language,
}: {
  named: ChoiceName | null;
  language: Language;
}) {
  if (!named) return text(language, 'pick.spot');
  return (
    <bdi {...nameMark(language, named.nameAr)}>
      <SegmentText
        language={language}
        segments={pageName(language, named.name, named.nameAr) ?? []}
      />
    </bdi>
  );
}

function GroundName({
  answer,
  language,
}: {
  answer?: PlaceAnswer | null;
  language: Language;
}) {
  const names = answer?.read.slots.flatMap((slot) =>
    (slot.key === 'district' || slot.key === 'municipality') &&
    slot.areas.length === 1
      ? [slot.areas[0]!]
      : [],
  );
  if (!names?.length) return text(language, 'pick.spot');
  return names.map((name) => (
    <span className="place-geography" key={name.key}>
      <PlaceName named={name} language={language} />
    </span>
  ));
}

/** The nine reaches of the page: the present presets, as the present chips. */
function Reach({
  language,
  presetId,
}: {
  language: Language;
  presetId: string;
}) {
  return (
    <details className="place-reach">
      <summary>{text(language, 'pick.reach')}</summary>
      {REACHES.map(([label, presets]) => (
        <div
          key={label}
          className="place-reach-mode"
          role="group"
          aria-label={text(language, label)}
        >
          <span className="place-label" aria-hidden="true">
            {text(language, label)}
          </span>
          {presets.map((preset) => (
            <button
              key={preset.id}
              type="button"
              className="draw-preset"
              data-reach={preset.id}
              aria-pressed={preset.id === presetId}
              onClick={() => void chooseReach(preset.id)}
            >
              <FactChip
                variant="input"
                language={language}
                kind="preset"
                value={preset.value}
                unit={preset.unit}
                recordId={preset.recordId}
              />
            </button>
          ))}
        </div>
      ))}
    </details>
  );
}

function partTitle(language: Language, key: Part['key']) {
  return text(
    language,
    key === 'multiple'
      ? 'layers.name.zone_electricity_growth'
      : `pick.${key}.title`,
  );
}

function PartSection({ part, language }: { part: Part; language: Language }) {
  return (
    <section
      className="place-part"
      data-slot={part.key}
      data-empty={part.empty || undefined}
    >
      <h2>{partTitle(language, part.key)}</h2>
      {part.notes.map((key) => (
        <p className="place-note" key={key}>
          {text(language, key)}
        </p>
      ))}
      <Rows rows={part.rows} />
      <Credit sources={part.sources} language={language} />
    </section>
  );
}

/** Every part in the order of the service; the district needs no press. */
function Parts({ answer, show }: { answer: PlaceAnswer; show: Show }) {
  const parts = answer.read.slots.map((slot) => partOf(slot, show));
  const little = SPOT.every(
    (key) => parts.find((part) => part.key === key)?.empty ?? true,
  );
  return (
    <>
      {little && (
        <p className="place-little" data-part="place-little">
          {text(show.language, 'pick.little')}
        </p>
      )}
      {parts.map((part) => (
        <PartSection key={part.key} part={part} language={show.language} />
      ))}
    </>
  );
}

/** The other spot: marked, and asked only when the visitor compares. */
function Second({
  language,
  second,
  firstReady,
}: {
  language: Language;
  second: SecondPlace;
  firstReady: boolean;
}) {
  const sentence =
    !firstReady && second.phase === 'pending'
      ? undefined
      : SECOND[second.phase];
  const open = second.phase === 'offered' || second.phase === 'failed';
  return (
    <section
      className="place-second"
      data-part="second-place"
      data-phase={second.phase}
    >
      <h2>
        {text(language, 'pick.second.title')}
        {second.named && (
          <span className="place-kind">
            <PlaceName named={second.named} language={language} />
          </span>
        )}
      </h2>
      <p role="status">{sentence ? text(language, sentence) : null}</p>
      <div className="place-actions">
        {open && (
          <button
            type="button"
            data-action="second-compare"
            onClick={() => void compareSecond()}
          >
            {text(language, 'pick.second.compare')}
          </button>
        )}
        {(open || second.phase === 'compared') && (
          <button
            type="button"
            data-action="second-change"
            onClick={changeToSecond}
          >
            {text(language, 'pick.second.change')}
          </button>
        )}
        <button
          type="button"
          data-action="second-cancel"
          onClick={cancelSecond}
        >
          {text(language, 'pick.second.cancel')}
        </button>
      </div>
    </section>
  );
}

/** A row that one place lacks says so on that side; a sentence stays its own. */
function cell(row: Row | undefined, own: boolean, language: Language): Shown {
  if (row) return row.value;
  return own ? null : text(language, 'pick.compare.absent');
}

function ComparePart({
  language,
  first,
  second,
}: {
  language: Language;
  first: Part | undefined;
  second: Part | undefined;
}) {
  const key = (first ?? second)!.key;
  const left = new Map(first?.rows.map((row) => [row.id, row]));
  const right = new Map(second?.rows.map((row) => [row.id, row]));
  // The rows of the first place in its order, then those only the second has.
  const ids = [...new Set([...left.keys(), ...right.keys()])];
  const notes = [
    ...new Set([...(first?.notes ?? []), ...(second?.notes ?? [])]),
  ];
  const sides = [
    text(language, 'pick.compare.first'),
    text(language, 'pick.compare.second'),
  ] as const;
  return (
    <section className="place-part" data-slot={key}>
      <h2>{partTitle(language, key)}</h2>
      {notes.map((note) => (
        <p className="place-note" key={note}>
          {text(language, note)}
        </p>
      ))}
      <div className="compare-rows" role="table">
        <div className="visually-hidden" role="row">
          <span role="columnheader" />
          <span role="columnheader">{sides[0]}</span>
          <span role="columnheader">{sides[1]}</span>
        </div>
        {ids.map((id) => {
          const row = (left.get(id) ?? right.get(id))!;
          return (
            <div className="compare-row" role="row" key={id} data-row={id}>
              <span className="place-name" role="rowheader">
                {row.label}
              </span>
              <span
                className="place-value"
                role="cell"
                data-side="first"
                data-side-name={sides[0]}
              >
                {cell(left.get(id), !!row.own, language)}
              </span>
              <span
                className="place-value"
                role="cell"
                data-side="second"
                data-side-name={sides[1]}
              >
                {cell(right.get(id), !!row.own, language)}
              </span>
            </div>
          );
        })}
        <div className="compare-row" role="row" data-row={`${key}.source`}>
          <span className="place-name" role="rowheader">
            {text(language, 'pick.source')}
          </span>
          <span
            className="place-value"
            role="cell"
            data-side="first"
            data-side-name={sides[0]}
          >
            <Credit sources={first?.sources ?? []} language={language} />
          </span>
          <span
            className="place-value"
            role="cell"
            data-side="second"
            data-side-name={sides[1]}
          >
            <Credit sources={second?.sources ?? []} language={language} />
          </span>
        </div>
      </div>
    </section>
  );
}

/**
 * Both places at the same reach: the same rows in the same order, each value
 * with its own year and source. No difference, no order and no colour says
 * that one is better than the other.
 */
function Compare({
  language,
  first,
  second,
  names,
  onOpen,
}: {
  language: Language;
  first: PlaceAnswer;
  second: PlaceAnswer;
  names: readonly [ChoiceName | null, ChoiceName | null];
  onOpen: Open;
}) {
  const parts = (answer: PlaceAnswer) =>
    answer.read.slots.map((slot) =>
      partOf(slot, { language, registry: answer.registry, onOpen }),
    );
  const left = parts(first);
  const right = parts(second);
  const keys = [...new Set([...left, ...right].map((part) => part.key))];
  return (
    <section className="place-compare" data-part="place-compare">
      <h2>{text(language, 'pick.compare.title')}</h2>
      <p className="place-note">{text(language, 'pick.compare.note')}</p>
      <div className="compare-row compare-head" aria-hidden="true">
        <span />
        {(['first', 'second'] as const).map((side, index) => (
          <span key={side} data-side={side}>
            <span className="place-label">
              {text(language, `pick.compare.${side}`)}
            </span>
            <PlaceName named={names[index] ?? null} language={language} />
          </span>
        ))}
      </div>
      {keys.map((key) => (
        <ComparePart
          key={key}
          language={language}
          first={left.find((part) => part.key === key)}
          second={right.find((part) => part.key === key)}
        />
      ))}
    </section>
  );
}

/** Closed-list questions with a destination today, by their own words. */
function Questions({
  language,
  kept,
  choose,
}: {
  language: Language;
  kept: readonly string[];
  choose: (key: string) => void;
}) {
  // What was asked from this card comes first, the newest at the head.
  const offered = [
    ...new Set([
      ...[...kept].reverse(),
      ...[...examples, 'places_nearby'].filter(hasDestination),
    ]),
  ].slice(0, OFFERED);
  return (
    <nav className="place-questions" aria-label={text(language, 'pick.ask')}>
      <h2>{text(language, 'pick.ask')}</h2>
      {offered.map((key) => (
        <button
          key={key}
          type="button"
          data-question={key}
          data-asked={kept.includes(key) || undefined}
          onClick={() => choose(key)}
        >
          <span>
            {question(key)[`text_${language}`]}
            {kept.includes(key) && (
              <span className="place-asked">
                {text(language, 'pick.asked')}
              </span>
            )}
          </span>
        </button>
      ))}
    </nav>
  );
}

export function PlaceCard({
  language,
  onOpen,
  choose,
}: {
  language: Language;
  onOpen: Open;
  /** Asks a question of the closed list; the place stays with it. */
  choose: (key: string) => void;
}) {
  const { choice, second } = useArea();
  const heading = useRef<HTMLHeadingElement>(null);
  const announced = useRef<PlaceChoice['origin'] | null>(null);
  const headingId = useId();
  const accepted = choice?.phase === 'accepted';
  const origin = choice?.origin ?? null;
  useEffect(() => {
    // The heading takes the focus once for each accepted place, and says it.
    if (!accepted || announced.current === origin) return;
    announced.current = origin;
    heading.current?.focus();
  }, [accepted, origin]);
  if (!choice) return null;
  const { answer, phase } = choice;
  const waiting = accepted && !answer ? 'pick.reading' : WAITING[phase];
  const compared = second?.phase === 'compared' ? second.answer : null;
  return (
    <section
      className="place-card"
      data-part="place-card"
      data-phase={phase}
      dir={direction(language)}
      aria-labelledby={headingId}
    >
      <div className="place-bar">
        <button type="button" data-action="place-back" onClick={backPlace}>
          {text(language, 'pick.back')}
        </button>
      </div>
      <h1 id={headingId} ref={heading} tabIndex={-1}>
        <span className="place-kicker">{text(language, 'pick.kicker')}</span>
        {choice.named ? (
          <PlaceName named={choice.named} language={language} />
        ) : (
          <GroundName answer={answer} language={language} />
        )}
      </h1>
      {choice.named && (
        <EnglishName
          language={language}
          original={choice.named.name}
          arabic={choice.named.nameAr}
        />
      )}
      <p role="status" data-part="place-status">
        {waiting ? text(language, waiting) : null}
      </p>
      {phase === 'failed' && (
        <div className="place-failed">
          <p role="alert">{text(language, 'pick.failed')}</p>
          <button
            type="button"
            data-action="place-retry"
            onClick={() => void retryPlace()}
          >
            {text(language, 'pick.retry')}
          </button>
        </div>
      )}
      {(accepted || phase === 'pending') && (
        <Reach language={language} presetId={choice.presetId} />
      )}
      {second && (
        <Second language={language} second={second} firstReady={!!answer} />
      )}
      {answer && compared && (
        <Compare
          language={language}
          first={answer}
          second={compared}
          names={[choice.named, second?.named ?? null]}
          onOpen={onOpen}
        />
      )}
      {answer && !compared && (
        <Parts
          answer={answer}
          show={{
            language,
            registry: answer.registry,
            onOpen,
            onAgain: () => void retryPlace(),
            onPrices: () => choose('land_prices'),
          }}
        />
      )}
      {accepted && (
        <Questions
          language={language}
          kept={choice.questions}
          choose={choose}
        />
      )}
    </section>
  );
}
