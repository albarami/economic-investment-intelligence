import { useLayoutEffect, useRef, useState, type ReactElement } from 'react';
import type { PlaceCandidate } from '../api/areas';
import type { PublicLayerKey } from '../api/public-layer';
import { AddressSearch } from '../controls/AddressSearch';
import type { NameList } from '../controls/NameOptions';
import { text, type Language } from '../i18n';
import type { OpeningPoint, OpeningView } from '../stage/layers/opening';
import { openingKind, segmentWords } from '../stage/layers/published-name';
import { PointName } from '../stage/layers/PointName';
import { OpeningFeature } from '../stage/layers/OpeningMarks';
import { findListed, listedNames } from './ListedCandidates';
import type { Asked } from './answer/contract';
import { keepOpening, takeOpening, type OpeningPlace } from './answer/turns';
import { fold } from './fold';
import { destination } from './opening/routes';
import { Topics } from './opening/Topics';
import {
  ReadyQuestions,
  ResponseChoices,
  type Reading,
} from './opening/ResponseChoices';
import '../styles/opening.css';
import { Glyph } from '../atlas/Identity';
import { BusinessPath } from '../atlas/BusinessPath';
import { LayerBrowser } from '../atlas/LayerBrowser';

type Props = {
  language: Language;
  opening: OpeningView;
  former?: Asked;
  /** True when the answer page took the question. */
  onAsk: (asked: Asked) => boolean;
  onOpen: (id: string) => void;
  onClose: () => void;
  onStart: (layer: PublicLayerKey) => void;
  onGuided: () => void;
  onGazetteer: () => void;
  onPlace: (place: PlaceCandidate) => void;
  onFound?: () => void;
  /** The card of a chosen place, in the room of the opening's own words. */
  card?: (choose: (key: string) => void) => ReactElement;
  onUse?: (point: OpeningPoint) => void;
};

const FIELD = 'input[type="search"]';

/** The opening as a question leaves it: the words in its field, its place
 * and the question that was pressed. In memory only. */
function openingPlace(): OpeningPlace {
  const root = document.querySelector<HTMLElement>('.public-opening');
  return {
    words: root?.querySelector<HTMLInputElement>(FIELD)?.value ?? '',
    scroll: root?.closest('.brief-column')?.scrollTop ?? 0,
    focus: document.activeElement?.getAttribute('data-question') ?? null,
  };
}

/** Back from the first answer: the field, the place and the focus as they
 * were. The words go in as typing does, so the field holds them itself. */
function returnTo(root: HTMLElement | null, place: OpeningPlace | null): void {
  if (!root || !place) return;
  const field = root.querySelector<HTMLInputElement>(FIELD);
  if (field && place.words) {
    Object.getOwnPropertyDescriptor(
      HTMLInputElement.prototype,
      'value',
    )?.set?.call(field, place.words);
    field.dispatchEvent(new Event('input', { bubbles: true }));
  }
  const port = root.closest('.brief-column');
  if (port) port.scrollTop = place.scroll;
  const pressed = [...root.querySelectorAll<HTMLElement>('[data-question]')];
  (
    pressed.find((button) => button.dataset.question === place.focus) ?? field
  )?.focus({ preventScroll: true });
}

function useDecision(
  { opening, onAsk, onStart, onClose }: Props,
  hideTopics: () => void,
) {
  const [reading, setReading] = useState<Reading>();
  const [preview, setPreview] = useState<Asked>();
  const [revision, newSearch] = useState(0);
  function choose(asked: Asked) {
    const { key } = asked;
    const end = destination(key);
    setPreview(asked);
    const place = openingPlace();
    hideTopics();
    if (onAsk(asked)) return keepOpening(place);
    if (end.kind === 'layer') {
      onStart(end.layer);
    } else {
      if (opening.selected) onClose();
      newSearch((revision) => revision + 1);
      setReading(
        end.kind === 'sentence'
          ? end
          : { kind: 'sentence', key, next: 'electricity_growth' },
      );
    }
  }

  return {
    reading,
    preview,
    setPreview,
    revision,
    choose,
    clearReading: () => setReading(undefined),
  };
}

export function PublicOpening(props: Props) {
  const { language, opening, onGuided } = props;
  const [topics, setTopics] = useState(false);
  const decision = useDecision(props, () => setTopics(false));
  const { reading, choose } = decision;
  const trigger = useRef<HTMLButtonElement>(null);
  const restore = useRef(false);
  const section = useRef<HTMLElement>(null);

  useLayoutEffect(() => returnTo(section.current, takeOpening()), []);

  useLayoutEffect(() => {
    if (!topics && restore.current) trigger.current?.focus();
    restore.current = false;
  }, [topics]);

  function closeTopics() {
    restore.current = true;
    setTopics(false);
  }

  return (
    <section
      className="public-opening"
      data-scene="opening"
      ref={section}
      onKeyDownCapture={(event) => {
        if (event.key !== 'Escape' || (!topics && !reading)) return;
        event.preventDefault();
        event.stopPropagation();
        if (topics) closeTopics();
        else {
          decision.clearReading();
          event.currentTarget.querySelector('input')?.focus();
        }
      }}
    >
      <div className="opening-body" hidden={topics}>
        {props.card?.((key) =>
          choose({ key, values: props.former?.values ?? {} }),
        ) ?? (
          <h1>
            {text(language, 'atlas.opening')}{' '}
            <span>{text(language, 'atlas.tail')}</span>
          </h1>
        )}
        {!reading && !props.card && (
          <p className="atlas-intro">{text(language, 'atlas.prompt')}</p>
        )}
        <OpeningSearch {...props} {...decision} />
        {reading && decision.preview && (
          <BusinessPath
            asked={decision.preview}
            language={language}
            topic={decision.preview.topic}
            previewOnly
            onAsk={(next) => {
              if (next.key === 'districts_residents') {
                const place = openingPlace();
                if (props.onAsk(next)) keepOpening(place);
              } else decision.setPreview(next);
            }}
          />
        )}
        {opening.selected ? (
          <OpeningFeature
            key={opening.revision}
            point={opening.selected}
            language={language}
            onClose={props.onClose}
            onOpen={props.onOpen}
            onUse={props.onUse}
          />
        ) : (
          !reading &&
          !props.card && (
            <ReadyQuestions
              language={language}
              previous={props.former}
              onAsk={choose}
              opening
            />
          )
        )}
        {(!opening.selected || reading) && (
          <div className="opening-links">
            <button
              type="button"
              data-topics=""
              ref={trigger}
              aria-expanded={topics}
              onClick={() => setTopics(true)}
            >
              <Glyph name="explore" />
              {text(language, 'atlas.top')}
            </button>
            <LayerBrowser language={language} onChoose={props.onStart} />
            {!reading && !topics && (
              <button
                type="button"
                data-action="guided-story"
                onClick={onGuided}
              >
                {text(language, 'opening.guided')}
              </button>
            )}
          </div>
        )}
      </div>
      {topics && (
        <Topics
          onSite={props.onGazetteer}
          language={language}
          onChoose={(key, topic) => {
            choose({ key, topic, values: props.former?.values ?? {} });
          }}
          onClose={closeTopics}
          onGuided={onGuided}
        />
      )}
    </section>
  );
}

const NAME_LIMIT = 8;

/** Keep the map order. Only the first omitted match is needed for the notice. */
function drawnNames(
  points: readonly OpeningPoint[],
  query: string,
  submitted: boolean,
) {
  const part = fold(query).trim();
  if (!part) return [];
  if (
    !submitted &&
    (!/\p{L}.*\p{L}/u.test(query.replaceAll('ـ', '')) ||
      /[?؟]/u.test(query) ||
      part.split(/\s+/u).length > 4)
  )
    return [];
  // Keep literal hits too. NFKC can join a letter to a mark just beyond the typed part.
  const literal = query.trim().toLowerCase();
  const hits: OpeningPoint[] = [];
  for (const point of points) {
    const { feature } = point;
    const found = [feature.name_segments, feature.name_ar].some((name) => {
      const words = name && segmentWords(name);
      return (
        words &&
        (fold(words).includes(part) || words.toLowerCase().includes(literal))
      );
    });
    if (found) hits.push(point);
    if (hits.length > NAME_LIMIT) break;
  }
  return hits;
}

function OpeningSearch({
  language,
  opening,
  onGazetteer,
  onPlace,
  onFound,
  onUse,
  reading,
  revision,
  preview,
  card,
  former,
  choose,
  clearReading,
}: Pick<
  Props,
  | 'card'
  | 'former'
  | 'language'
  | 'opening'
  | 'onGazetteer'
  | 'onPlace'
  | 'onFound'
  | 'onUse'
> &
  ReturnType<typeof useDecision>) {
  // Both pages search either published name by folded substring and show it as published.
  function matches(query: string, submitted: boolean): NameList | null {
    const hits = drawnNames(opening.points, query, submitted);
    if (!hits.length) return null;
    return {
      more: hits.length > NAME_LIMIT,
      options: hits.slice(0, NAME_LIMIT).map((point) => ({
        key: point.feature.feature_id,
        group: openingKind(point.key),
        label: <PointName as="bdi" point={point} language={language} />,
        choose: () => onUse?.(point),
        preview: (clear: () => void) =>
          opening.showPreview?.({
            id: point.feature.feature_id,
            press() {
              clear();
              onFound?.();
              opening.select(point.feature.feature_id);
            },
          }),
      })),
    };
  }
  return (
    <AddressSearch
      question={{
        revision,
        clear: clearReading,
        reply: reading && preview && (
          <ResponseChoices
            reading={reading}
            language={language}
            choose={(key) =>
              choose({ key, values: preview.values, topic: preview.topic })
            }
          />
        ),
      }}
      language={language}
      notices={opening.missing.map((key) => (
        <p key={key} data-missing-layer={key} role="status">
          {text(language, `opening.missing.${key}`)}
        </p>
      ))}
      local={{ matches, stopPreview: opening.stopPreview }}
      listed={async (query) => {
        const found = await findListed(query, language, 'place');
        return found && listedNames({ ...found, language, onSelect: onPlace });
      }}
    >
      <>
        <button type="button" onClick={onGazetteer}>
          {text(language, 'atlas.list')}
        </button>
        {(card || opening.selected) && (
          <ReadyQuestions
            language={language}
            previous={former}
            onAsk={choose}
            opening
          />
        )}
      </>
    </AddressSearch>
  );
}
