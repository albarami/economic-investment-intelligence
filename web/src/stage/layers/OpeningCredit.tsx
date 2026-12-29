import { useRef, useState } from 'react';
import { datasetName } from '../../facts/source-words';
import { FactChip } from '../../facts/FactChip';
import { SourceCredit } from '../../facts/SourceCredit';
import { direction, text, type Language } from '../../i18n';
import { splitAttribution } from './PublicLayers';
import { SegmentText } from './Segments';
import type { OpeningPoint } from './opening';
import { openingKind, segmentWords } from './published-name';

export function OpeningCredit({
  source,
  language,
}: {
  source: OpeningPoint['source'];
  language: Language;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  return (
    <>
      <span data-source={source.sourceId}>
        <SegmentText language={language} segments={source.publisher} />
        {' · '}
        {segmentWords(source.attribution) !== source.datasetOrPage && (
          <>
            <SegmentText language={language} segments={source.attribution} />
            {' · '}
          </>
        )}
        <FactChip
          variant="reference"
          kind="published_text"
          value={datasetName(language, source)}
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
        <section>
          <FactChip
            variant="reference"
            kind="published_text"
            value={datasetName(language, source)}
            recordId={source.sourceId}
            language={language}
          />
          <SourceCredit
            language={language}
            recordId={source.sourceId}
            credit={splitAttribution(source).credit}
          />
        </section>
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

export function OpeningLegend({
  point,
  language,
}: {
  point: OpeningPoint;
  language: Language;
}) {
  const [expanded, toggle] = useState(false);
  return (
    <div className="opening-legend" dir={direction(language)}>
      <button
        type="button"
        aria-label={text(language, 'opening.legend')}
        aria-expanded={expanded}
        onClick={() => toggle(!expanded)}
      />
      <span className="legend-entry">
        <OpeningSign health={point.key === 'health_centres'} />
        <span className="legend-name">
          {text(language, openingKind(point.key))}
        </span>
      </span>
    </div>
  );
}
