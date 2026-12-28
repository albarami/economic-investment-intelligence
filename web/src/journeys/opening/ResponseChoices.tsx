import {
  examples,
  hasDestination,
  openingWords,
  type destination,
} from './routes';
import { questionText, sentenceText } from '../answer/questions';
import type { Asked } from '../answer/contract';
import { Glyph } from '../../atlas/Identity';
import { useLayoutEffect, useRef } from 'react';
import { shortfalls } from '../../atlas/shortfalls';
import { text, type Language } from '../../i18n';

export type Reading = Omit<
  Extract<ReturnType<typeof destination>, { kind: 'sentence' }>,
  'words'
>;

const plans = {
  electricity_growth: 'opening.factory',
  hotel_season: 'opening.hotels',
  land_prices: 'opening.shop',
} as const;

/** A plan starts its own path while keeping the place and closed choices. */
export function ReadyQuestions({
  language,
  previous,
  onAsk,
  opening = false,
}: {
  language: Language;
  previous?: Asked;
  onAsk: (asked: Asked) => void;
  opening?: boolean;
}) {
  const buttons = examples.filter(hasDestination).map((key) => (
    <button
      type="button"
      key={key}
      data-question={key}
      data-focus-key={`example:${key}`}
      onClick={() => {
        const next = {
          ...previous,
          key,
          values: previous?.values ?? {},
          topic: plans[key],
          carriedBusiness: previous?.values.business,
        };
        delete next.subject;
        onAsk(next);
      }}
    >
      {opening && <Glyph name={key} />}
      <span>{openingWords(key, language)}</span>
      {opening && <Glyph name="arrow" />}
    </button>
  ));
  const title = text(language, 'opening.examples');
  const questions = <nav aria-label={title}>{buttons}</nav>;
  return opening ? (
    questions
  ) : (
    <div className="atlas-business">
      <h3>{title}</h3>
      {questions}
    </div>
  );
}

export function ResponseChoices({
  reading,
  language,
  choose,
}: {
  reading: Reading;
  language: Language;
  choose: (key: string) => void;
}) {
  const response = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    response.current?.focus();
  }, [reading]);

  const detail = shortfalls.get(reading.key)?.detail;
  return (
    <div
      ref={response}
      tabIndex={-1}
      data-sentence=""
      className="opening-response"
    >
      <p role="status">{sentenceText(reading.key, language)}</p>
      {detail && <p data-coverage="">{text(language, detail)}</p>}
      <button
        type="button"
        data-choice={reading.next}
        onClick={() => choose(reading.next)}
      >
        {questionText(reading.next, language)}
      </button>
    </div>
  );
}
