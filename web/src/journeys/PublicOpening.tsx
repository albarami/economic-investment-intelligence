import { useState } from 'react';
import type { PlaceCandidate } from '../api/areas';
import { AddressSearch } from '../controls/AddressSearch';
import { text, type Language } from '../i18n';
import type { OpeningView } from '../stage/layers/opening';
import { segmentWords } from '../stage/layers/published-name';
import { PointName } from '../stage/layers/PointName';
import { OpeningFeature } from '../stage/layers/OpeningMarks';
import { findListed, ListedCandidates } from './ListedCandidates';

const questions = {
  site: 'zone_electricity_growth',
  health: 'health_centres',
  rail: 'rail_plan',
  land: 'land_prices',
  permits: 'construction_pipeline',
  projects: 'fdi_projects',
} as const;
type Question = keyof typeof questions;

export function PublicOpening({
  language,
  opening,
  onOpen,
  onClose,
  onStart,
  onGuided,
  onGazetteer,
  onPlace,
}: {
  language: Language;
  opening: OpeningView;
  onOpen: (id: string) => void;
  onClose: () => void;
  onStart: (layer: (typeof questions)[Question]) => void;
  onGuided: () => void;
  onGazetteer: () => void;
  /** A place of the named place list was pressed under the field. */
  onPlace: (place: PlaceCandidate) => void;
}) {
  const [more, setMore] = useState(false);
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
    <section className="public-opening" data-scene="opening">
      <h1>{text(language, 'opening.question')}</h1>
      <AddressSearch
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
          {text(language, 'draw.gazetteerOnly')}
        </button>
      </AddressSearch>
      {opening.selected ? (
        <OpeningFeature
          key={opening.revision}
          point={opening.selected}
          language={language}
          onClose={onClose}
          onOpen={onOpen}
        />
      ) : (
        <nav aria-label={text(language, 'opening.journeys')} data-more={more}>
          {(Object.keys(questions) as Question[]).map((key) => (
            <button
              key={key}
              type="button"
              data-question={key}
              onClick={() => onStart(questions[key])}
            >
              {text(language, `opening.ask.${key}`)}
            </button>
          ))}
          <button
            type="button"
            className="more-questions"
            aria-expanded={more}
            onClick={() => setMore(!more)}
          >
            {text(language, more ? 'opening.less' : 'opening.more')}
          </button>
          <button type="button" data-action="guided-story" onClick={onGuided}>
            {text(language, 'opening.guided')}
          </button>
        </nav>
      )}
    </section>
  );
}
