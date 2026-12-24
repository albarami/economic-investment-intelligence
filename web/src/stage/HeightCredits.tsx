/** PUB-110: the fallback building-height credits while those heights are drawn. */
import { text, type Language } from '../i18n';
import { SegmentText } from './layers/Segments';
import {
  footprintCredits,
  heightCredits,
  type HeightCreditInputs,
  type HeightSource,
} from './map-credits';

export function HeightCredits({
  language,
  drawn,
  inputs,
}: {
  language: Language;
  drawn: readonly HeightSource[];
  inputs: HeightCreditInputs;
}) {
  // Each fallback stands alone: one refused credit withholds only its own
  // heights (see creditedBuildings) and never another source's credit.
  return drawn.map((sourceId) => {
    const credits = heightCredits(language, [sourceId], inputs);
    if (credits.kind === 'refused') {
      return (
        <p key={sourceId} data-height-credit-refused={credits.reason}>
          {text(language, 'credits.heights.refused')}
        </p>
      );
    }
    return credits.lines.map((line) => (
      <p key={line.sourceId} data-credit={line.sourceId}>
        {line.parts.map((part, index) =>
          Array.isArray(part) ? (
            <bdi key={index} dir="ltr" lang="en">
              <SegmentText segments={part} language={language} />
            </bdi>
          ) : (
            <SegmentText key={index} segments={[part]} language={language} />
          ),
        )}
        {line.link ? (
          <>
            {' '}
            <a href={line.link}>{text(language, 'credits.landingPage')}</a>
          </>
        ) : null}
      </p>
    ));
  });
}

/** PUB-110: Overture, ODbL and the contributor notices while footprints draw. */
export function FootprintCredits({
  language,
  datasets,
}: {
  language: Language;
  datasets: readonly string[];
}) {
  const credits = footprintCredits(language, datasets);
  if (credits.kind === 'refused') {
    return (
      <p data-footprint-credit-refused={credits.reason}>
        {text(language, 'credits.footprints.refused')}
      </p>
    );
  }
  return credits.lines.map((line) => (
    <p key={line.id} data-credit={line.id}>
      <SegmentText segments={line.segments} language={language} />
    </p>
  ));
}
