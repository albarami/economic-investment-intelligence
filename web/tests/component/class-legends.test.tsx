// @vitest-environment jsdom
import { cleanup, render } from '@testing-library/react';
import { afterEach, expect, it } from 'vitest';
import hero from '../fixtures/hero-layer.json';
import land from '../fixtures/land-price-layer.json';
import responses from '../fixtures/public-layer-responses.json';
import { routeRegistry } from '../fixtures/public-route-registry';
import { PublicLayers } from '../../src/stage/layers/PublicLayers';
import type { LayerPayload } from '../../src/stage/layers/payload';
import type { Fact } from '../../src/facts/types';
import { text } from '../../src/i18n';
type Body = { facts: Fact[]; payload: LayerPayload };
const SENTENCE =
  'Every value here is the same, so the map shows a single colour.';
const LANGUAGES = ['en', 'ar'] as const;
// Keep the lowest `count` classes of a one-group layer, with their own breaks.
function cut(source: unknown, count: number): Body {
  const body = structuredClone(source) as Body;
  const layer = body.payload.layers[0]!;
  layer.features = layer.features.slice(0, count);
  layer.class_breaks = [
    {
      group_key: null,
      breaks: layer.class_breaks![0]!.breaks.slice(0, count),
    },
  ];
  return body;
}
function shown(body: Body, language: (typeof LANGUAGES)[number]) {
  return render(
    <PublicLayers
      payload={body.payload}
      registry={routeRegistry(body)}
      language={language}
      onOpenChain={() => {}}
    />,
  ).container;
}
afterEach(cleanup);
it('binds only the five present commercial boundary chips', () => {
  const body = land as unknown as { facts: Fact[]; payload: LayerPayload };
  const { container } = render(
    <PublicLayers
      payload={body.payload}
      registry={routeRegistry(body)}
      language="en"
      onOpenChain={() => {}}
    />,
  );
  const bands = [...container.querySelectorAll('li[data-class]')];
  expect(bands.map((li) => li.getAttribute('data-class'))).toEqual([
    'band_low',
    'band_mid_low',
    'band_mid',
    'band_mid_high',
    'band_high',
  ]);
  expect(
    bands.every(
      (li) =>
        li.querySelector('[data-fact-id]')?.getAttribute('data-state') ===
        'ready',
    ),
  ).toBe(true);
  expect(
    bands.map((li) => li.querySelector('.chip-figure')?.textContent),
  ).toEqual([
    '22QAR per square metre',
    '32QAR per square metre',
    '54QAR per square metre',
    '86QAR per square metre',
    '226QAR per square metre',
  ]);
  const breaks = body.payload.layers[0]!.class_breaks![0]!.breaks;
  expect(
    breaks.map((band) => {
      const row = body.payload.layers[0]!.features.find(
        (f) => f.fact_id === band.fact_id,
      )!;
      const published = body.facts.find(
        (f) => f.fact_id === row.published_price_fact_id,
      )!;
      return [published.value, published.unit];
    }),
  ).toEqual([2, 3, 5, 8, 21].map((value) => [value, 'qar_per_ft2']));
  expect(
    bands.map((li) =>
      li.querySelector('[data-fact-id]')?.getAttribute('data-fact-id'),
    ),
  ).toEqual(breaks.map((b) => b.fact_id));
});
it.each(LANGUAGES)(
  'keeps guide rows in the reading direction in %s',
  (lang) => {
    const container = shown(land as unknown as Body, lang);
    const rows = [...container.querySelectorAll('li[data-class]')];
    expect(rows.map((row) => row.getAttribute('dir'))).toEqual(
      Array(5).fill(lang === 'ar' ? 'rtl' : 'ltr'),
    );
  },
);
it('shows the sentence in place of the class word when a group has one class', () => {
  expect(text('en', 'stage.scale.single')).toBe(SENTENCE);
  for (const language of LANGUAGES) {
    const container = shown(cut(hero, 1), language);
    const bands = [...container.querySelectorAll('li[data-class]')];
    expect(bands).toHaveLength(1);
    const words = [...bands[0]!.children].filter(
      (node) => node.tagName === 'SPAN' && !node.hasAttribute('data-swatch'),
    );
    expect(words.map((node) => node.textContent)).toEqual([
      text(language, 'stage.scale.single'),
    ]);
    expect(bands[0]!.querySelector('[data-swatch="band_low"]')).not.toBeNull();
    expect(
      bands[0]!.querySelector('[data-fact-id]')?.getAttribute('data-state'),
    ).toBe('ready');
    cleanup();
  }
});
it('keeps both class words when a group has two classes', () => {
  for (const language of LANGUAGES) {
    const container = shown(cut(hero, 2), language);
    const legend = container.querySelector('[data-part="class-legend"]')!;
    expect(
      [
        ...legend.querySelectorAll('li[data-class] > span:not([data-swatch])'),
      ].map((node) => node.textContent),
    ).toEqual([
      text(language, 'layers.night.class.band_low'),
      text(language, 'layers.class.upTo'),
      text(language, 'layers.night.class.band_mid_low'),
      text(language, 'layers.class.upTo'),
    ]);
    expect(container.textContent).not.toContain(
      text(language, 'stage.scale.single'),
    );
    cleanup();
  }
});
it('shows the sentence once in the night legend, and no class word, when the month has one class', () => {
  for (const language of LANGUAGES) {
    const container = shown(cut(responses.night_lights, 1), language);
    const night = container.querySelector('[data-part="night-legend"]')!;
    const sentence = text(language, 'stage.scale.single');
    expect(night.textContent!.split(sentence)).toHaveLength(2);
    expect(night.querySelector('[data-legend="class"]')).toBeNull();
    expect(night.textContent).not.toContain(
      text(language, 'layers.night.class.band_low'),
    );
    expect(night.querySelectorAll('[data-swatch]')).toHaveLength(1);
    cleanup();
  }
});
it('keeps the class word of the night legend when the month has two classes', () => {
  for (const language of LANGUAGES) {
    const container = shown(cut(responses.night_lights, 2), language);
    const night = container.querySelector('[data-part="night-legend"]')!;
    expect(night.querySelector('[data-legend="class"]')?.textContent).toBe(
      text(language, 'layers.night.class.band_low'),
    );
    expect(night.textContent).not.toContain(
      text(language, 'stage.scale.single'),
    );
    cleanup();
  }
});
