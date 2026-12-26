import { examples, hasDestination, openingWords } from './routes';
import {
  VALUE_KINDS,
  valueWord,
  questionText,
  sentenceText,
} from '../answer/questions';
import { useLayoutEffect, useRef } from 'react';
import { shortfalls } from '../../atlas/shortfalls';
import { text, type Language } from '../../i18n';
import type { MatchResult, MatchValues } from '../question-match';
import { type destination } from './routes';

type Sentence = Omit<
  Extract<ReturnType<typeof destination>, { kind: 'sentence' }>,
  'words'
>;
export type Reading = MatchResult | (Sentence & { values: MatchValues });

// A recovery button explicitly names a trade. Keep the place and period,
// even when this replaces the trade of an earlier answer.
const trades = {
  electricity_growth: 'factory',
  hotel_season: 'hotel',
  land_prices: 'shop',
} as const;

export function ResponseChoices({
  reading,
  language,
  choose,
}: {
  reading: Reading;
  language: Language;
  choose: (key: string, values: MatchValues) => void;
}) {
  const response = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    response.current?.focus();
  }, [reading]);

  function option(key: string) {
    return (
      <button
        type="button"
        key={key}
        data-choice={key}
        onClick={() => choose(key, reading.values)}
      >
        {questionText(key, language)}
      </button>
    );
  }

  if ('kind' in reading) {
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
        {option(reading.next)}
      </div>
    );
  }
  return (
    <div ref={response} tabIndex={-1} className="opening-response">
      <p role="status">
        {text(
          language,
          reading.keys.length === 1
            ? 'atlas.confirm'
            : reading.keys.length
              ? 'opening.which'
              : 'opening.noMatch',
        )}
      </p>
      {reading.keys.length > 0 &&
        VALUE_KINDS.map((kind) => {
          const value = reading.values[kind];
          const word = value && valueWord(kind, value, language);
          return (
            word && (
              <bdi data-offer-context={kind} key={kind}>
                {word}
              </bdi>
            )
          );
        })}
      {reading.keys.map(option)}
      {!reading.keys.length &&
        examples.filter(hasDestination).map((key) => (
          <button
            type="button"
            key={key}
            data-recover={key}
            onClick={() =>
              choose(key, { ...reading.values, business: trades[key] })
            }
          >
            {openingWords(key, language)}
          </button>
        ))}
    </div>
  );
}
