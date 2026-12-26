import { useId, useLayoutEffect, useMemo, useRef, useState } from 'react';
import type { Place } from '../../../api/place-reads';
import { FactChip } from '../../../facts/FactChip';
import { text, type Language } from '../../../i18n';
import { subjectPlaces } from '../../../stage/layers/answer-subject';
import { segmentWords } from '../../../stage/layers/published-name';
import {
  nameMark,
  pageName,
  SegmentText,
  type SegmentFacts,
} from '../../../stage/layers/Segments';
import type { AnswerPartProps, MapSubject } from '../contract';

export type Display = SegmentFacts & { language: Language };
const face = 12;

export function Mark({
  language,
  index,
}: {
  language: Language;
  index: number;
}) {
  return (
    <span className="places-mark">
      {text(language, 'places.letters')[index]}
    </span>
  );
}

/** Original spellings only. A record identifier in the name slot is not a name. */
function Name({
  place,
  language,
  includeOriginal = false,
}: {
  place: Place;
  language: Language;
  includeOriginal?: boolean;
}) {
  const name = segmentWords(place.name) === place.id ? undefined : place.name;
  const arabic =
    place.arabic && segmentWords(place.arabic) !== place.id
      ? place.arabic
      : undefined;
  const shown = pageName(language, name, arabic);
  return shown ? (
    <>
      <bdi {...nameMark(language, arabic)}>
        <SegmentText segments={shown} language={language} />
      </bdi>
      {includeOriginal && language === 'ar' && arabic && name && (
        <bdi lang="en" dir="ltr">
          <SegmentText segments={name} language={language} />
        </bdi>
      )}
    </>
  ) : (
    <>{text(language, 'places.unnamed')}</>
  );
}

type Links = {
  selected: Place | null;
  group: readonly Place[];
  indexOf: (place: Place) => number;
  choose: (place: Place, reveal?: boolean) => void;
  reveal: boolean;
};

/** Publish only on a real change. The frame supplies a new callback even
 * when the render was caused by publication itself. */
export function useMap(
  onMap: AnswerPartProps['onMap'],
  subject: MapSubject | null,
) {
  const send = useRef(onMap);
  useLayoutEffect(() => {
    send.current = onMap;
  });
  useLayoutEffect(() => {
    send.current(subject);
  }, [subject]);
  useLayoutEffect(() => () => send.current(null), []);
}

export function useLinks(
  { onMap, picked, presses = 0 }: AnswerPartProps,
  places: readonly Place[],
  districts: readonly string[],
  sources: MapSubject['sources'],
): Links {
  const [choice, setChoice] = useState<{
    picked: string | null;
    presses: number;
    selected: Place | null;
    reveal: boolean;
  }>({ picked: null, presses: 0, selected: null, reveal: false });
  const byId = useMemo(
    () => new Map(places.map((place, index) => [place.id, { place, index }])),
    [places],
  );
  if (picked !== choice.picked || presses !== choice.presses) {
    const selected = picked ? (byId.get(picked)?.place ?? null) : null;
    setChoice({ picked, presses, selected, reveal: true });
  }
  const { selected, reveal } = choice;
  const listed = useMemo(
    () => places.map(({ id, position }) => ({ id, position })),
    [places],
  );
  const subject = useMemo(
    () => ({ districts, listed, selected: selected?.id ?? null, sources }),
    [districts, listed, selected, sources],
  );
  useMap(onMap, subject);
  const group = useMemo(() => {
    if (!selected) return [];
    const found = subjectPlaces(listed).find(({ members }) =>
      members.some((member) => member.id === selected.id),
    );
    return found?.members.map((member) => byId.get(member.id)!.place) ?? [];
  }, [byId, listed, selected]);
  function choose(place: Place, reveal = false) {
    setChoice({
      picked,
      presses,
      selected: selected === place ? null : place,
      reveal,
    });
  }
  // Letters follow the complete map order across district columns.
  const indexOf = (place: Place) => byId.get(place.id)!.index;
  return { selected, group, choose, reveal, indexOf };
}

export function Announce({
  links,
  language,
}: {
  links: Links;
  language: Language;
}) {
  const [hasSelection, setHasSelection] = useState(false);
  if (links.selected && !hasSelection) setHasSelection(true);
  return (
    <span className="visually-hidden" aria-live="polite" aria-atomic="true">
      {links.selected ? (
        <>
          {text(language, 'places.chosen')}{' '}
          <Mark language={language} index={links.indexOf(links.selected)} />{' '}
          <Name place={links.selected} language={language} />
        </>
      ) : (
        hasSelection && text(language, 'places.clear')
      )}
    </span>
  );
}

type RowProps = { place: Place; index: number; links: Links; display: Display };

function AtPoint({ links, language }: { links: Links; language: Language }) {
  return (
    <div
      className="places-group"
      role="group"
      aria-label={text(language, 'places.group')}
    >
      <span>{text(language, 'places.group')}</span>
      {links.group.map((place) => (
        <button
          type="button"
          key={place.id}
          aria-pressed={place === links.selected}
          onClick={() => links.choose(place, true)}
        >
          <Mark index={links.indexOf(place)} language={language} />{' '}
          <Name place={place} language={language} />
          <small>{text(language, `places.category.${place.category}`)}</small>
        </button>
      ))}
    </div>
  );
}

function Row({ place, index, links, display }: RowProps) {
  const { language, onOpen } = display;
  const chosen = place === links.selected;
  const button = useRef<HTMLButtonElement>(null);
  const nameId = useId();
  const sourceId = useId();
  useLayoutEffect(() => {
    if (chosen && links.reveal) {
      button.current?.focus({ preventScroll: true });
      button.current?.scrollIntoView?.({
        block: 'nearest',
        behavior: 'instant',
      });
    }
  }, [chosen, links.reveal]);
  return (
    <li data-chosen={chosen || undefined}>
      <button
        type="button"
        className="places-pick"
        ref={button}
        data-place-id={place.id}
        id={nameId}
        aria-pressed={chosen}
        onClick={() => links.choose(place)}
      >
        <Mark index={index} language={language} />
        <span>
          <Name place={place} language={language} includeOriginal />
          <small>{text(language, `places.category.${place.category}`)}</small>
        </span>
      </button>
      <button
        className="places-source"
        type="button"
        aria-labelledby={sourceId + ' ' + nameId}
        onClick={() => onOpen(place.listingId)}
      >
        <span id={sourceId} className="visually-hidden">
          {text(language, 'places.source')}
        </span>
        <svg
          aria-hidden="true"
          width="20"
          height="20"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.7"
        >
          <path d="M6 3h9l4 4v14H6zM14 3v5h5M9 12h7M9 16h5" />
        </svg>
      </button>
      {place.distanceId && (
        <FactChip variant="compact" factId={place.distanceId} {...display} />
      )}
      {chosen && links.group.length > 1 && (
        <AtPoint links={links} language={language} />
      )}
    </li>
  );
}

export function Directory({
  places,
  links,
  display,
}: {
  places: Place[];
  links: Links;
  display: Display;
}) {
  const [expanded, setExpanded] = useState(false);
  if (!expanded && links.selected && places.indexOf(links.selected) >= face)
    setExpanded(true);
  if (!places.length) return <p>{text(display.language, 'places.zero')}</p>;
  const more = !expanded && places.length > face;
  return (
    <>
      <ol
        className="places-list"
        aria-label={text(display.language, 'places.entries')}
      >
        {(more ? places.slice(0, face) : places).map((place) => (
          <Row
            key={place.id}
            index={links.indexOf(place)}
            {...{ place, display, links }}
          />
        ))}
      </ol>
      {more && (
        <button type="button" onClick={() => setExpanded(true)}>
          {text(display.language, 'places.more')}
        </button>
      )}
    </>
  );
}
