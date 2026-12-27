import { useLayoutEffect, useRef, useState } from 'react';
import { text, type Language } from '../i18n';
import {
  VALUE_KINDS,
  valueWord,
  questionText,
} from '../journeys/answer/questions';
import {
  examples,
  hasDestination,
  openingWords,
} from '../journeys/opening/routes';
import type { MatchValues } from '../journeys/question-match';
import type { Asked } from '../journeys/answer/contract';
import { matchQuestion, type MatchResult } from '../journeys/question-match';
import { Glyph } from './Identity';

type Props = {
  asked: Asked;
  language: Language;
  onAsk: (next: Asked) => void;
};

/** The words stay in the field. Only confirmed closed keys may leave it. */
export function FollowUp({
  asked,
  language,
  onAsk,
}: Omit<Props, 'asked'> & { asked?: Asked }) {
  const [offers, setOffers] = useState<MatchResult>();
  const field = useRef<HTMLInputElement>(null);
  return (
    <div
      className="atlas-follow"
      data-follow=""
      onKeyDown={(event) => {
        if (event.key === 'Escape' && offers) {
          event.stopPropagation();
          event.preventDefault();
          setOffers(undefined);
          field.current?.focus();
        }
      }}
    >
      <form
        onSubmit={(event) => {
          event.preventDefault();
          setOffers(
            matchQuestion(
              field.current!.value,
              asked && {
                keys: [asked.key],
                values: asked.values,
                followed: false,
              },
            ),
          );
        }}
      >
        <input
          type="text"
          maxLength={200}
          ref={field}
          autoComplete="off"
          spellCheck={false}
          dir="auto"
          aria-label={text(language, 'atlas.follow')}
          placeholder={text(language, 'atlas.follow')}
          onChange={() => setOffers(undefined)}
          required
        />
        <button type="submit" aria-label={text(language, 'atlas.send')}>
          <Glyph name="arrow" />
        </button>
      </form>
      {offers && (
        <FollowUpChoices
          language={language}
          reading={offers}
          choose={(key, values) => {
            const next = {
              ...asked,
              key,
              values: { ...asked?.values, ...values },
            };
            if (key !== asked?.key) delete next.subject;
            onAsk(next);
          }}
        />
      )}
    </div>
  );
}

// A recovery button explicitly names a trade. Keep the place and period,
// even when this replaces the trade of an earlier answer.
const trades = {
  electricity_growth: 'factory',
  hotel_season: 'hotel',
  land_prices: 'shop',
} as const;

function FollowUpChoices({
  reading,
  language,
  choose,
}: {
  reading: MatchResult;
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
