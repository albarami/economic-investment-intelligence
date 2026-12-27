import { useLayoutEffect, useRef, useState, type ReactElement } from 'react';
import type { PlaceCandidate } from '../api/areas';
import type { PublicLayerKey } from '../api/public-layer';
import { AddressSearch } from '../controls/AddressSearch';
import { text, type Language } from '../i18n';
import type { OpeningPoint, OpeningView } from '../stage/layers/opening';
import { segmentWords } from '../stage/layers/published-name';
import { PointName } from '../stage/layers/PointName';
import { OpeningFeature } from '../stage/layers/OpeningMarks';
import { findListed, ListedCandidates } from './ListedCandidates';
import type { Asked } from './answer/contract';
import { keepOpening, takeOpening, type OpeningPlace } from './answer/turns';
import { matchQuestion, type MatchValues } from './question-match';
import {
  destination,
  examples,
  hasDestination,
  openingWords,
} from './opening/routes';
import { Topics } from './opening/Topics';
import { ResponseChoices, type Reading } from './opening/ResponseChoices';
import '../styles/opening.css';
import { Glyph } from '../atlas/Identity';
import { BusinessPath } from '../atlas/BusinessPath';
import type { BusinessTopic } from '../atlas/business-path';
import { LayerBrowser } from '../atlas/LayerBrowser';

type Props = {
  language: Language;
  opening: OpeningView;
  topic?: BusinessTopic;
  former?: Asked;
  /** True when the answer page took the question. */
  onAsk: (asked: Asked) => boolean;
  onOpen: (id: string) => void;
  onClose: () => void;
  onTopic?: (topic: BusinessTopic) => void;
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
  { opening, former, onAsk, onStart, onClose }: Props,
  hideTopics: () => void,
) {
  const [reading, setReading] = useState<Reading>();
  const [preview, setPreview] = useState<Asked>();
  const [revision, newSearch] = useState(0);
  function choose(key: string, values: MatchValues = former?.values ?? {}) {
    setPreview({ key, values });
    const place = openingPlace();
    hideTopics();
    if (onAsk({ key, values })) return keepOpening(place);
    // Page actions such as district comparison have no catalogue fallback.
    const end = destination(key);
    if (end.kind === 'layer') {
      onStart(end.layer);
    } else {
      if (opening.selected) onClose();
      newSearch((revision) => revision + 1);
      setReading(
        end.kind === 'sentence'
          ? { ...end, values }
          : { kind: 'sentence', key, values, next: 'electricity_growth' },
      );
    }
  }

  function consider(query: string) {
    const match = matchQuestion(
      query,
      former && { keys: [former.key], values: former.values, followed: false },
    );
    if (
      !match.keys.length &&
      !/[?؟]/u.test(query) &&
      query.trim().split(/\s+/u).length <= 4
    )
      return false;
    setReading(match);
    return true;
  }

  return {
    reading,
    preview,
    setPreview,
    revision,
    choose,
    consider,
    clearReading: () => setReading(undefined),
  };
}

export function PublicOpening(props: Props) {
  const { language, opening, onGuided } = props;
  const plans = {
    electricity_growth: 'opening.factory',
    hotel_season: 'opening.hotels',
    land_prices: 'opening.shop',
  } as const;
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
        {props.card?.((key) => choose(key)) ?? (
          <h1>
            {text(language, 'atlas.opening')}{' '}
            <span>{text(language, 'atlas.tail')}</span>
          </h1>
        )}
        {!reading && !props.card && (
          <p className="atlas-intro">{text(language, 'atlas.prompt')}</p>
        )}
        <OpeningSearch {...props} {...decision} />
        {reading && 'kind' in reading && decision.preview && (
          <BusinessPath
            asked={decision.preview}
            language={language}
            topic={props.topic}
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
            <nav aria-label={text(language, 'opening.examples')}>
              {examples.filter(hasDestination).map((key) => (
                <button
                  key={key}
                  type="button"
                  data-question={key}
                  onClick={() => {
                    props.onTopic?.(plans[key]);
                    choose(key);
                  }}
                >
                  <Glyph name={key} />
                  <span>{openingWords(key, language)}</span>
                  <Glyph name="arrow" />
                </button>
              ))}
            </nav>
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
            props.onTopic?.(topic);
            choose(key);
          }}
          onClose={closeTopics}
          onGuided={onGuided}
        />
      )}
    </section>
  );
}

function OpeningSearch({
  language,
  opening,
  onGazetteer,
  onPlace,
  onFound,
  reading,
  revision,
  consider,
  choose,
  clearReading,
}: Pick<Props, 'language' | 'opening' | 'onGazetteer' | 'onPlace' | 'onFound'> &
  ReturnType<typeof useDecision>) {
  // Either published name finds its row, on both pages; the text is compared as typed.
  function matches(query: string) {
    return opening.points.filter(({ feature }) =>
      [feature.name_segments, feature.name_ar].some(
        (name) =>
          name &&
          segmentWords(name).toLowerCase().includes(query.trim().toLowerCase()),
      ),
    );
  }
  return (
    <AddressSearch
      question={{
        revision,
        consider,
        clear: clearReading,
        reply: reading && (
          <ResponseChoices
            reading={reading}
            language={language}
            choose={choose}
          />
        ),
        offerPlace: !!reading && 'keys' in reading,
      }}
      language={language}
      notices={opening.missing.map((key) => (
        <p key={key} data-missing-layer={key} role="status">
          {text(language, `opening.missing.${key}`)}
        </p>
      ))}
      local={(query, clear) => {
        const hits = matches(query);
        return hits.length ? (
          <div className="picker-results">
            {hits.map((point) => (
              <button
                type="button"
                key={point.feature.feature_id}
                data-local-hit=""
                onClick={() => {
                  clear();
                  onFound?.();
                  opening.select(point.feature.feature_id);
                }}
              >
                <PointName as="bdi" point={point} language={language} />
              </button>
            ))}
          </div>
        ) : null;
      }}
      listed={async (query) => {
        // A text that finds no local name goes once to the page's own list.
        const found = await findListed(query, language, 'place');
        return found ? (
          <ListedCandidates
            language={language}
            candidates={found.candidates}
            sources={found.sources}
            onSelect={onPlace}
          />
        ) : null;
      }}
    >
      <button type="button" onClick={onGazetteer}>
        {text(language, 'atlas.list')}
      </button>
    </AddressSearch>
  );
}
