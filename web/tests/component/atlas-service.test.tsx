// @vitest-environment jsdom
import { cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { text, type Language } from '../../src/i18n';
import { OpeningCredit } from '../../src/stage/layers/OpeningCredit';
import { OpeningFeature } from '../../src/stage/layers/OpeningMarks';
import type { OpeningPoint } from '../../src/stage/layers/opening';
import { factId, makeSource } from '../fixtures/facts';
import { layerSourceRow } from '../fixtures/layer-registry';
import { plain } from '../fixtures/layers';

const services = [
  ['rail_plan', 'gis_rail', 'opening.station'],
  ['health_centres', 'gis_phcc', 'opening.health'],
] as const;
const technical = 'INVENTED_SERVICE_NAME';

afterEach(cleanup);

function openCard(
  language: Language,
  key: (typeof services)[number][0],
  sourceId: string,
  arabicOnly = false,
) {
  const source = layerSourceRow(
    makeSource({ sourceId, datasetOrPage: technical }),
  );
  const station = key === 'rail_plan';
  const point: OpeningPoint = {
    key,
    position: [1, 2],
    source,
    factId: factId(0),
    feature: {
      feature_id: 'INVENTED-point',
      geometry_kind: 'point',
      position: [1, 2],
      provenance: 'public',
      subject: 'place',
      metric_key: station ? 'rail_feature' : 'health_centre_name',
      ...(station && { status_key: 'planned' }),
      ...(!arabicOnly && { name_segments: [plain('INVENTED')] }),
      name_ar: [plain('اسم تجريبي')],
    },
  };
  const onOpen = vi.fn();
  const { container } = render(
    <>
      <OpeningFeature
        point={point}
        language={language}
        onOpen={onOpen}
        onClose={vi.fn()}
      />
      <OpeningCredit source={source} language={language} />
    </>,
  );
  const card = container.querySelector('.opening-feature')!;
  const credit = container.querySelector('[data-source]')!;
  return { card, credit, onOpen };
}

describe.each(['en', 'ar'] as const)('map service in %s', (language) => {
  it.each(services)(
    'names %s in words and keeps the dated service credit',
    (key, id, kind) => {
      const { card, credit, onOpen } = openCard(language, key, id);
      expect(card.textContent).not.toContain(technical);
      expect(card.textContent).toContain(text(language, 'atlas.map.service'));
      expect(card.querySelector('strong')?.textContent).toBe(
        text(language, kind),
      );
      expect(credit.textContent).toContain(technical);
      for (const box of [card, credit])
        expect(
          box
            .querySelector('[data-kind="calendar_date"]')
            ?.getAttribute('data-record'),
        ).toBe(id);
      fireEvent.click(card.querySelector('[data-action="source-chain"]')!);
      expect(onOpen).toHaveBeenCalledWith(factId(0));
    },
  );

  it.each(services)(
    'keeps the original dataset on %s from another source',
    (key) => {
      const { card } = openCard(language, key, 'INVENTED-other');
      expect(
        card.querySelector('[data-kind="published_text"]')?.textContent,
      ).toBe(technical);
    },
  );

  it.each(services)(
    'does not relabel the service of %s for a different layer',
    (key, id) => {
      const other = key === 'rail_plan' ? 'health_centres' : 'rail_plan';
      const { card } = openCard(language, other, id);
      expect(
        card.querySelector('[data-kind="published_text"]')?.textContent,
      ).toBe(technical);
    },
  );
});

it.each(services)(
  'gives the kind once if %s has no English title',
  (key, id, kind) => {
    const { card } = openCard('en', key, id, true);
    expect(card.querySelector('h2')?.textContent).toBe(text('en', kind));
    expect(card.querySelector('strong')).toBeNull();
  },
);
