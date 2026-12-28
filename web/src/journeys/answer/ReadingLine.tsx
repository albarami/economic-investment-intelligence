/**
 * The line that says what the page understood: the question in its own short
 * words and each closed value as a part of its own. A press on a part offers
 * the other values of its kind, and its cross takes it out.
 */
import { useRef, useState } from 'react';

import { text, type Language, type StringKey } from '../../i18n';
import { leaveArea } from '../../state/area-actions';
import type { Asked } from './contract';
import {
  questionText,
  VALUE_KINDS,
  valueKeys,
  valueWord,
  type ValueKind,
} from './questions';

type Kind = ValueKind | 'area' | 'districts' | 'period';

type LinePart = {
  kind: Kind;
  /** The word that the visitor reads; never a key of the list. */
  word: string;
  value?: string;
  /** The other values of the kind, where the list holds more than one. */
  choices: readonly string[];
  without: () => Asked | null;
};

function kindWord(language: Language, kind: Kind): string {
  return text(language, `answer.kind.${kind}` as StringKey);
}

function lineWord(
  question: string,
  kind: ValueKind,
  value: string,
  language: Language,
) {
  return question === 'licences' && kind === 'business' && value === 'food_shop'
    ? text(language, 'atlas.trade.food_shop')
    : valueWord(kind, value, language);
}

function drop<K extends keyof Asked>(asked: Asked, member: K): Asked {
  const next = { ...asked };
  delete next[member];
  return next;
}

/** The parts that are present, in one order. */
function lineParts(asked: Asked, language: Language): LinePart[] {
  const parts: LinePart[] = [];
  for (const kind of VALUE_KINDS) {
    const value = asked.values[kind];
    const word =
      value === undefined ? null : lineWord(asked.key, kind, value, language);
    if (value === undefined || word === null) continue;
    const values = { ...asked.values };
    delete values[kind];
    parts.push({
      kind,
      word,
      value,
      // A place is confirmed on the map, never swapped for another name here.
      choices:
        kind === 'place' ? [] : valueKeys(kind).filter((key) => key !== value),
      without: () => ({ ...asked, values }),
    });
  }
  const more: [Kind, boolean, () => Asked | null][] = [
    // The area state leaves the area; the turn follows it.
    ['area', asked.areaId !== undefined, () => (leaveArea(), null)],
    ['districts', !!asked.districts?.length, () => drop(asked, 'districts')],
    ['period', asked.period !== undefined, () => drop(asked, 'period')],
  ];
  for (const [kind, present, without] of more)
    if (present)
      parts.push({
        kind,
        word: kindWord(language, kind),
        choices: [],
        without,
      });
  return parts;
}

export function ReadingLine({
  asked,
  language,
  onChange,
}: {
  asked: Asked;
  language: Language;
  onChange: (next: Asked, focus: string | null) => void;
}) {
  const [open, setOpen] = useState<Kind | null>(null);
  const line = useRef<HTMLDivElement>(null);
  const subject = questionText(asked.key, language);
  function close(kind: Kind) {
    setOpen(null);
    line.current
      ?.querySelector<HTMLElement>(`[data-focus-key="change:${kind}"]`)
      ?.focus();
  }
  return (
    <div
      className="reading-line"
      data-part="reading-line"
      role="group"
      aria-label={text(language, 'answer.read')}
      ref={line}
    >
      <span className="reading-label">{text(language, 'answer.read')}</span>
      {subject && (
        <span className="reading-part" data-kind="subject">
          {subject}
        </span>
      )}
      {lineParts(asked, language).map((part) => {
        const name = `${kindWord(language, part.kind)}: ${part.word}`;
        return (
          <span
            className="reading-part"
            key={part.kind}
            data-kind={part.kind}
            data-value={part.value}
            onKeyDown={(event) => {
              if (event.key !== 'Escape' || open !== part.kind) return;
              // The drawing of an area listens for Escape on the document.
              event.stopPropagation();
              event.preventDefault();
              close(part.kind);
            }}
          >
            {part.choices.length > 0 ? (
              <button
                type="button"
                data-action="change"
                data-focus-key={`change:${part.kind}`}
                aria-expanded={open === part.kind}
                aria-label={`${text(language, 'answer.change')} · ${name}`}
                onClick={() => setOpen(open === part.kind ? null : part.kind)}
              >
                <bdi>{part.word}</bdi>
              </button>
            ) : (
              <bdi>{part.word}</bdi>
            )}
            <button
              type="button"
              data-action="remove"
              data-focus-key={`remove:${part.kind}`}
              aria-label={`${text(language, 'answer.remove')} · ${name}`}
              onClick={() => {
                setOpen(null);
                const next = part.without();
                if (next) onChange(next, null);
              }}
            />
            {open === part.kind && (
              <ul data-part="reading-choices" aria-label={name}>
                {part.choices.map((value) => (
                  <li key={value}>
                    <button
                      type="button"
                      data-choice={value}
                      data-focus-key={`change:${part.kind}`}
                      onClick={() => {
                        setOpen(null);
                        onChange(
                          {
                            ...asked,
                            values: { ...asked.values, [part.kind]: value },
                          },
                          `change:${part.kind}`,
                        );
                      }}
                    >
                      <bdi>
                        {lineWord(
                          asked.key,
                          part.kind as ValueKind,
                          value,
                          language,
                        )}
                      </bdi>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </span>
        );
      })}
    </div>
  );
}
