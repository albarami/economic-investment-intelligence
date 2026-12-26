/**
 * The subject of an answer on the one map: the listed points, a ring for the
 * entries that lie on one another, and the chosen one. The credit of each
 * drawn row stands with the map credits. Nothing here measures a distance:
 * entries form a group only when their published positions are the same.
 *
 * District outlines are not drawn: no read gives the outline of a published
 * district without its prices.
 */
import { useLayoutEffect, useRef } from 'react';

import { text, type Language } from '../../i18n';
import type { ListedPoint, MapSubject } from '../../journeys/answer/contract';
import type { MapHandle } from '../map-boot';
import { OpeningCredit } from './OpeningCredit';

type Place = { members: readonly ListedPoint[] };

/** One rule for the marks and for their credits: a listed point is drawn
 * only with a source to name. A subject without one is not drawn at all. */
export function drawnSubject(subject: MapSubject | null): MapSubject | null {
  return subject && subject.listed.length > 0 && subject.sources.length > 0
    ? subject
    : null;
}

/** The listed points by their published position, in the order of the list. */
export function subjectPlaces(listed: readonly ListedPoint[]): Place[] {
  const places = new Map<string, ListedPoint[]>();
  for (const point of listed) {
    const key = point.position.join(' ');
    places.set(key, [...(places.get(key) ?? []), point]);
  }
  return [...places.values()].map((members) => ({ members }));
}

function position(root: HTMLElement, places: Place[], handle: MapHandle) {
  root
    .querySelectorAll<HTMLElement>('[data-subject-point]')
    .forEach((mark, index) => {
      const [longitude, latitude] = (places[index] as Place).members[0]!
        .position;
      const { x, y } = handle.project({ longitude, latitude });
      mark.style.transform = `translate(${x}px,${y}px) translate(-50%,-50%)`;
    });
}

export function AnswerSubjectMarks({
  subject,
  handle,
  language,
  onPick,
}: {
  subject: MapSubject;
  handle: MapHandle;
  language: Language;
  onPick?: (id: string) => void;
}) {
  const root = useRef<HTMLDivElement>(null);
  const places = subjectPlaces(drawnSubject(subject)?.listed ?? []);
  useLayoutEffect(() => {
    const element = root.current;
    if (!element) return;
    const update = () => position(element, places, handle);
    update();
    handle.bindView(update);
    return () => handle.unbindView(update);
  });
  if (places.length === 0) return null;
  return (
    <div
      className="subject-marks"
      data-part="answer-subject"
      role="group"
      aria-label={text(language, 'answer.subject.marks')}
      ref={root}
    >
      {places.map(({ members }) => {
        const first = members[0] as ListedPoint;
        const chosen = members.some((point) => point.id === subject.selected);
        const grouped = members.length > 1;
        return (
          <button
            type="button"
            key={first.id}
            data-subject-point={first.id}
            data-members={members.map((point) => point.id).join(' ')}
            data-group={grouped || undefined}
            data-chosen={chosen || undefined}
            aria-pressed={chosen}
            onClick={() => onPick?.(first.id)}
          >
            <span aria-hidden="true" className="subject-sign" />
            <span className="visually-hidden">
              {text(
                language,
                grouped ? 'answer.subject.group' : 'answer.subject.point',
              )}
              {chosen ? ` · ${text(language, 'answer.subject.chosen')}` : ''}
            </span>
          </button>
        );
      })}
    </div>
  );
}

/** The credit of every drawn row, beside the credit of the map. */
export function AnswerSubjectCredits({
  subject,
  language,
}: {
  subject: MapSubject;
  language: Language;
}) {
  if (!drawnSubject(subject)) return null;
  return (
    <>
      {subject.sources.map((source) => (
        <OpeningCredit
          key={source.sourceId}
          source={source}
          language={language}
        />
      ))}
    </>
  );
}
