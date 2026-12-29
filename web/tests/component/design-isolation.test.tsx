// @vitest-environment jsdom
import { cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, assert, expect, it } from 'vitest';
import { FactChip } from '../../src/facts/FactChip';
import { direction, text } from '../../src/i18n';
import { BuildingsLegend } from '../../src/stage/BuildingsLegend';
import { readBuildingHeights } from '../../src/stage/buildings3d';
import { SegmentText } from '../../src/stage/layers/Segments';
import { MapCredits } from '../../src/stage/Stage';
import { heightsBody } from '../fixtures/building-heights';
import { plain } from '../fixtures/layers';
import { operationalMeter } from '../fixtures/operational-meter';

afterEach(cleanup);

function englishRuns(root: ParentNode) {
  const runs = root.querySelectorAll('bdi[dir="ltr"][lang="en"]');
  return Array.from(runs, (run) => run.textContent?.trim());
}

it.each(['ar', 'en'] as const)(
  'keeps the whole stage attribution in one English isolate inside %s',
  (language) => {
    const view = render(<MapCredits language={language} />);
    const line = view.container.querySelector('[data-part="attribution"]')!;
    expect(line.getAttribute('dir')).toBe(direction(language));
    expect(englishRuns(line)).toEqual(['© OpenStreetMap © Protomaps']);
  },
);

it('keeps the numbers isolated and the operational identifiers off screen in Arabic', () => {
  const view = render(
    <FactChip
      variant="operational"
      language="ar"
      meter={operationalMeter}
      reason={null}
    />,
  );
  fireEvent.click(view.getByRole('button'));
  const panel = view.getByRole('region');
  expect(operationalMeter.method_version).toBe('1');
  expect(englishRuns(panel)).toEqual([
    operationalMeter.price_per_thousand_usd,
    operationalMeter.ceiling_usd,
  ]);
  for (const code of [
    'Budget.meter',
    'EII_PHOTOREAL_PRICE_PER_THOUSAND',
    'SPEND_CEILING_USD',
  ])
    expect(panel.textContent).not.toContain(code);
  expect(panel.textContent).toContain(text('ar', 'operational.calculation'));
});

it('isolates Latin in mixed credits without moving punctuation', () => {
  const parts = [
    text('ar', 'credits.globfp.author'),
    text('ar', 'credits.wsf3d.publisher'),
    text('ar', 'credits.wsf3d.copyright'),
  ];
  const { container } = render(
    <SegmentText language="ar" segments={parts.map(plain)} />,
  );
  expect(container.textContent).toBe(parts.join(''));
  expect(englishRuns(container)).toEqual(['Che et al.', 'DLR', 'CC BY', 'DLR']);
});

it('distinguishes Latin codes, Arabic words and unknown names', () => {
  const arabic = text('ar', 'buildings.source.recorded');
  const view = render(
    <SegmentText
      language="ar"
      segments={[plain('SYN_CODE'), plain(arabic), plain('例示')]}
    />,
  );
  expect(englishRuns(view.container)).toEqual(['SYN_CODE']);
  expect(view.getByText(arabic).dir).toBe('rtl');
  expect(view.getByText(arabic).lang).toBe('ar');
  expect(view.getByText('例示').dir).toBe('auto');
});

it('isolates the source in Arabic fallback and picked-building labels', () => {
  const result = readBuildingHeights(heightsBody());
  assert(result.ok);
  const { read } = result;
  const view = render(
    <BuildingsLegend
      language="ar"
      heights={read}
      selection={{ casting: [], limited: false }}
      picked={read.buildings.find((row) => row.height_source === 'wsf3d')}
      onOpenChain={() => undefined}
    />,
  );
  const summary = view.getByText(text('ar', 'buildings.moreEvidence'));
  fireEvent.click(summary);
  expect(summary.closest('details')?.open).toBe(true);
  for (const [selector, key, code] of [
    ['[data-fallback="3dglobfp"] h4', 'buildings.source.3dglobfp', 'GloBFP'],
    ['[data-fallback="wsf3d"] h4', 'buildings.source.wsf3d', 'WSF'],
    ['[data-height-source="wsf3d"]', 'buildings.source.wsf3d', 'WSF'],
  ] as const) {
    const label = view.container.querySelector(selector)!;
    expect(label.textContent).toBe(text('ar', key));
    expect(englishRuns(label)).toEqual([code]);
  }
});
