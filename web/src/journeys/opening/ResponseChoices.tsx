import { useLayoutEffect, useRef } from 'react';
import { text, type Language } from '../../i18n';
import type { MatchResult, MatchValues } from '../question-match';
import { question, type destination } from './routes';

type Sentence = Extract<ReturnType<typeof destination>, { kind: 'sentence' }>;
export type Reading = MatchResult | (Sentence & { values: MatchValues });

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
        {question(key)[`text_${language}`]}
      </button>
    );
  }

  if ('words' in reading) {
    return (
      <div
        ref={response}
        tabIndex={-1}
        data-sentence=""
        className="opening-response"
      >
        <p role="status">{reading.words[`sentence_${language}`]}</p>
        {option(reading.next)}
      </div>
    );
  }
  return (
    <div ref={response} tabIndex={-1} className="opening-response">
      <p role="status">
        {text(
          language,
          reading.keys.length ? 'opening.which' : 'opening.noMatch',
        )}
      </p>
      {reading.keys.map(option)}
    </div>
  );
}
