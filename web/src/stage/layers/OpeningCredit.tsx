import { useRef, useState } from 'react';
import { FactChip } from '../../facts/FactChip';
import { SourceCredit } from '../../facts/SourceCredit';
import { direction, text, type Language } from '../../i18n';
import { splitAttribution } from './PublicLayers';
import { SegmentText } from './Segments';
import type { OpeningView } from './opening';

type Props = { view: OpeningView; language: Language };

export function OpeningCredit({ view, language }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  if (!view.sources.length) return null;
  return (
    <>
      {view.sources.map((source) => (
        <span data-source={source.sourceId} key={source.sourceId}>
          <SegmentText language={language} segments={source.publisher} />
          {' · '}
          {source.attribution
            .map((s) => (s.kind === 'plain' ? s.text : s.value))
            .join('') !== source.datasetOrPage && (
            <>
              <SegmentText language={language} segments={source.attribution} />
              {' · '}
            </>
          )}
          <FactChip
            variant="reference"
            kind="published_text"
            value={source.datasetOrPage}
            recordId={source.sourceId}
            language={language}
          />
          {' · '}
          <FactChip
            variant="reference"
            kind="calendar_date"
            value={source.retrievalDate}
            recordId={source.sourceId}
            language={language}
          />
        </span>
      ))}
      <button
        type="button"
        data-action="sources"
        onClick={() => dialog.current?.showModal()}
      >
        {text(language, 'opening.sources')}
      </button>
      <dialog ref={dialog} aria-label={text(language, 'opening.sources')}>
        <button type="button" onClick={() => dialog.current?.close()}>
          {text(language, 'drawer.close')}
        </button>
        {view.sources.map((source) => (
          <section key={source.sourceId}>
            <FactChip
              variant="reference"
              kind="published_text"
              value={source.datasetOrPage}
              recordId={source.sourceId}
              language={language}
            />
            <SourceCredit
              language={language}
              recordId={source.sourceId}
              credit={splitAttribution(source).credit}
            />
          </section>
        ))}
      </dialog>
    </>
  );
}

export function OpeningSign({ health }: { health: boolean }) {
  return (
    <span aria-hidden="true" className={health ? 'centre-sign' : 'rail-sign'}>
      <span />
    </span>
  );
}

export function OpeningLegend({ view, language }: Props) {
  const [expanded, toggle] = useState(false);
  if (!view.layers.length) return null;
  const entries = view.layers.map(({ key }) => {
    const health = key === 'health_centres';
    return (
      <span className="legend-entry" key={key}>
        <OpeningSign health={health} />
        <span className="legend-name">
          {text(language, health ? 'opening.health' : 'opening.rail')}
        </span>
      </span>
    );
  });
  return (
    <div className="opening-legend" dir={direction(language)}>
      <button
        type="button"
        aria-label={text(language, 'opening.legend')}
        aria-expanded={expanded}
        onClick={() => toggle(!expanded)}
      >
        {entries}
      </button>
      <div>{entries}</div>
    </div>
  );
}
