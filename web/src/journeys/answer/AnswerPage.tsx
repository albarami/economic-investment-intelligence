/**
 * The frame that holds an answer: the line of the reading, the answer of the
 * part, the next questions or the opening plans. It computes nothing; a
 * figure belongs to the part and opens its source through `onOpen`.
 */
import { SitePicker } from '../PublicStory';
import { BusinessPath } from '../../atlas/BusinessPath';
import {
  businessPath,
  industrialGuide,
  type BusinessTopic,
} from '../../atlas/business-path';
import { ReadyQuestions } from '../opening/ResponseChoices';
import { useLayoutEffect, useRef, type ReactElement } from 'react';

import '../../styles/answer-page.css';
import type { FactRegistry } from '../../facts/registry';
import { direction, text, type Language } from '../../i18n';
import { AnswerBoundary } from './AnswerBoundary';
import type { AnswerPart, AnswerPartProps, Asked } from './contract';
import {
  DISTRICT_CHOICES,
  PARTS,
  partOf,
  roomOf,
  type PartTable,
} from './parts';
import { questionText, served, valueWord } from './questions';
import { ReadingLine } from './ReadingLine';
import { Sentence } from './SentencePart';
import {
  askFrom,
  back,
  failTurn,
  getTurns,
  setCandidate,
  setMapForward,
  setPicked,
  setSubject,
  watchLeaving,
  type Turn,
} from './turns';

type Need = AnswerPart['needs'][number];

/** The first thing that the part needs and the question does not hold. */
function missing(part: AnswerPart | null, asked: Asked): Need | null {
  for (const need of part?.needs ?? []) {
    if (need === 'area' && asked.areaId === undefined) return need;
    if (need === 'districts' && !asked.districts?.length) return need;
  }
  return null;
}

function scrollPort(root: HTMLElement | null): HTMLElement | null {
  return root?.closest<HTMLElement>('.brief-column') ?? root;
}

/** The focus and the place of a turn, when it is shown and when it is left. */
function useTurnPlace(turn: Turn) {
  const root = useRef<HTMLElement>(null);
  useLayoutEffect(() => {
    watchLeaving(() => ({
      scroll: scrollPort(root.current)?.scrollTop ?? 0,
      focus:
        document.activeElement
          ?.closest<HTMLElement>('[data-focus-key]')
          ?.getAttribute('data-focus-key') ?? null,
    }));
    return () => watchLeaving(null);
  }, []);
  useLayoutEffect(() => {
    const page = root.current;
    const port = scrollPort(page);
    if (port) port.scrollTop = turn.scroll;
    const held = turn.focus
      ? page?.querySelector<HTMLElement>(`[data-focus-key="${turn.focus}"]`)
      : null;
    (
      held ?? page?.querySelector<HTMLElement>('[data-part="answer-title"]')
    )?.focus();
    // Only a new turn moves the place and the focus.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [turn.id]);
  return root;
}

export function AnswerPage({
  turn,
  language,
  onOpen,
  table = PARTS,
  topic,
  backToPlace,
  evidence,
}: {
  turn: Turn;
  topic?: BusinessTopic;
  language: Language;
  /** Opens a source in the drawer of the shell. */
  onOpen: (factId: string, registry: FactRegistry) => void;
  /** Stand-in for a test. Production leaves this unset. */
  table?: PartTable;
  /** Back leads to the place card on the first mapped answer. */
  backToPlace?: boolean;
  evidence?: ReactElement | null;
}) {
  const root = useTurnPlace(turn);
  const { asked, id } = turn;
  const part = partOf(table, asked.key);
  const need = missing(part, asked);
  const room = roomOf(table, asked.key, turn.mapForward);
  const live = () => getTurns().present?.id === id;
  function change(next: Asked, focus?: string | null) {
    if (
      asked.carriedBusiness &&
      next.values.business !== asked.values.business
    ) {
      next = { ...next };
      delete next.carriedBusiness;
    }
    askFrom(id, next, focus ?? undefined);
  }
  const props: AnswerPartProps = {
    asked,
    language,
    onAsk: change,
    onOpen: (factId, registry) => {
      if (live()) onOpen(factId, registry);
    },
    onMap: (subject) => setSubject(id, subject),
    picked: turn.picked,
    presses: turn.presses,
  };
  const available = (key: string) => served(key) && partOf(table, key) !== null;
  const Choices = DISTRICT_CHOICES;
  const failed = (
    <p data-part="answer-failed" role="alert">
      {text(language, 'answer.failed')}
    </p>
  );
  return (
    <section
      className="answer-page"
      data-part="answer-page"
      data-room={room}
      data-question={asked.key}
      dir={direction(language)}
      aria-label={text(language, 'answer.page')}
      ref={root}
    >
      <div className="answer-bar">
        <button
          type="button"
          data-action={backToPlace ? 'back-to-place' : 'answer-back'}
          data-focus-key="back"
          onClick={back}
        >
          {text(language, backToPlace ? 'pick.backToPlace' : 'answer.back')}
        </button>

        {part?.room === 'sheet' && (
          <button
            type="button"
            data-action="answer-room"
            data-focus-key="room"
            aria-pressed={turn.mapForward}
            onClick={() => setMapForward(id, !turn.mapForward)}
          >
            {text(
              language,
              turn.mapForward ? 'answer.room.wide' : 'answer.room.map',
            )}
          </button>
        )}
      </div>
      <ReadingLine asked={asked} language={language} onChange={change} />
      <div className="answer-body" data-part="answer-body">
        <h2 data-part="answer-title" tabIndex={-1}>
          {questionText(asked.key, language) ?? text(language, 'answer.page')}
        </h2>
        {turn.failed ? (
          failed
        ) : (
          <AnswerBoundary
            key={id}
            fallback={failed}
            onFail={() => failTurn(id)}
          >
            {industrialGuide(asked, topic) ? (
              <p data-industrial-gap="" role="status">
                {text(language, 'atlas.industrialGap')}
              </p>
            ) : need ? (
              <div data-part="answer-need" data-need={need} role="status">
                <p>{text(language, `answer.need.${need}`)}</p>
                {need === 'area' && asked.key === 'places_nearby' && (
                  <div className="public-story">
                    <SitePicker
                      language={language}
                      named={turn.named}
                      initialPlace={
                        asked.values.place && asked.values.place !== 'here'
                          ? (valueWord('place', asked.values.place, language) ??
                            undefined)
                          : undefined
                      }
                      onNamed={(place, changed) =>
                        setCandidate(id, place, changed)
                      }
                    />
                    <button
                      type="button"
                      data-compare-districts=""
                      onClick={() =>
                        props.onAsk({ ...asked, key: 'districts_listed' })
                      }
                    >
                      {text(language, 'places.compare')}
                    </button>
                  </div>
                )}
                {need === 'districts' &&
                  (Choices ? (
                    <Choices {...props} />
                  ) : (
                    <p>{text(language, 'answer.need.noChoices')}</p>
                  ))}
              </div>
            ) : part ? (
              <>
                {' '}
                <part.Part key={id} {...props} />
                {evidence}
              </>
            ) : (
              <Sentence asked={asked} language={language} />
            )}
          </AnswerBoundary>
        )}
      </div>
      <BusinessPath {...props} topic={topic} available={available} />
      {businessPath(asked, topic, available).next.length === 0 && (
        <ReadyQuestions
          language={language}
          previous={asked}
          onAsk={props.onAsk}
        />
      )}
    </section>
  );
}

/** A listed point was pressed on the map. The press counts for the turn that
 * drew the mark, and only while the subject that is shown lists the point. */
export function pickOnMap(id: number, pointId: string): void {
  const listed = getTurns().present?.subject?.listed ?? [];
  if (listed.some((point) => point.id === pointId)) setPicked(id, pointId);
}
