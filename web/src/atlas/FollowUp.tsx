import { useRef, useState } from 'react';
import { text, type Language } from '../i18n';
import { ResponseChoices } from '../journeys/opening/ResponseChoices';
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
        <ResponseChoices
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

export function LayerAnswer({ asked, language }: Props) {
  return (
    <p className="atlas-map-guide">
      {text(language, `atlas.guide.${asked.key}` as Parameters<typeof text>[1])}
    </p>
  );
}
