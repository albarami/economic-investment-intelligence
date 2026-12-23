import { useState } from 'react';
import { AddressSearch } from '../controls/AddressSearch';
import { text, type Language } from '../i18n';
import type { OpeningView } from '../stage/layers/opening';
import { publishSelection } from '../stage/layers/selection';
import { nameMark, pageName, SegmentText } from '../stage/layers/Segments';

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
  onStart,
  onGuided,
  onGazetteer,
}: {
  language: Language;
  opening: OpeningView;
  onStart: (layer: (typeof questions)[Question]) => void;
  onGuided: () => void;
  onGazetteer: () => void;
}) {
  const [more, setMore] = useState(false);
  // Either published name finds its row, on both pages; the text is compared as typed.
  function matches(query: string) {
    return opening.points.filter(({ feature }) =>
      [feature.name_segments, feature.name_ar].some((name) =>
        name
          ?.map((s) => (s.kind === 'plain' ? s.text : s.value))
          .join('')
          .toLowerCase()
          .includes(query.trim().toLowerCase()),
      ),
    );
  }
  return (
    <section className="public-opening" data-scene="opening">
      <h1>{text(language, 'opening.question')}</h1>
      <AddressSearch
        language={language}
        local={(query, clear) => {
          const hits = matches(query);
          return hits.length ? (
            <div className="picker-results">
              {hits.map(({ feature }) => (
                <button
                  type="button"
                  key={feature.feature_id}
                  data-local-hit=""
                  onClick={() => {
                    clear();
                    publishSelection(feature.feature_id, true);
                  }}
                >
                  <bdi {...nameMark(language, feature.name_ar)}>
                    <SegmentText
                      language={language}
                      segments={
                        pageName(
                          language,
                          feature.name_segments,
                          feature.name_ar,
                        ) ?? []
                      }
                    />
                  </bdi>
                </button>
              ))}
            </div>
          ) : null;
        }}
      >
        <button type="button" onClick={onGazetteer}>
          {text(language, 'draw.gazetteerOnly')}
        </button>
      </AddressSearch>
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
      {opening.missing.map((key) => (
        <p key={key} data-missing-layer={key} role="status">
          {text(language, `opening.missing.${key}`)}
        </p>
      ))}
    </section>
  );
}
