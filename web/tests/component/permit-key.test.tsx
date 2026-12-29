// @vitest-environment jsdom
import { cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { createRegistry, type RegistryInput } from '../../src/facts/registry';
import type { LayerPayload } from '../../src/stage/layers/payload';
import { PublicLayers } from '../../src/stage/layers/PublicLayers';
import { acceptPayload } from '../../src/stage/layers/refuse';
import type { PolygonCoordinates } from '../../src/stage/layers/source-geometry';
import permitFixture from '../fixtures/construction-pipeline.json';
import { factId } from '../fixtures/facts';
import { plain } from '../fixtures/layers';
import { numeralsOutsideChips } from '../fixtures/numerals';
import { fixture, mountedStage } from '../unit/drawn-stage';

const KEY = '.stage > .mark-legend';
const languages = ['en', 'ar'] as const;

/**
 * The words stand here letter for letter. A case that read them from the
 * language files would follow any change of those files.
 */
const WORDS = {
  en: {
    layer: 'Building permits',
    unpublished:
      'Municipality with no published figure for the selected month and permit type.',
    tag: 'No published figure',
    emptyAnswer: 'No data for this request.',
    emptyTag: 'No data',
  },
  ar: {
    layer: 'رخص البناء',
    unpublished: 'بلدية لم يُنشر لها رقم لهذا النوع من الرخص في الشهر المختار.',
    tag: 'لم يُنشر لها رقم',
    emptyAnswer: 'لا توجد بيانات لهذا الطلب.',
    emptyTag: 'لا توجد بيانات',
  },
} as const;

/** The words of the electricity map. This change leaves them alone. */
const OTHER = {
  en: {
    tag: 'No comparison available',
    below_ranking_floor: 'Starting use was too low for comparison.',
    missing_input: 'Some figures are missing.',
    no_denominator: 'There is no usable starting figure for comparison.',
  },
  ar: {
    tag: 'المقارنة غير متاحة',
    below_ranking_floor:
      'كان الاستهلاك في البداية أقلّ من الحدّ اللازم للمقارنة.',
    missing_input: 'بعض الأرقام غير متاحة.',
    no_denominator: 'لا يتوفر رقم بداية يصلح للمقارنة.',
  },
} as const;

const LETTERS = [
  ['Aleph', 'ألف'],
  ['Beth', 'باء'],
  ['Gimel', 'جيم'],
  ['Daleth', 'دال'],
  ['He', 'هاء'],
  ['Waw', 'واو'],
  ['Zayin', 'زاي'],
  ['Heth', 'حاء'],
] as const;

const square = (west: number): PolygonCoordinates => [
  [
    [west, 0],
    [west + 1, 0],
    [west + 1, 1],
    [west, 1],
    [west, 0],
  ],
];

/**
 * The answer of one month as the server builds it: the first `counted`
 * invented municipalities carry a published count and `missing` more carry
 * none. Every outline holds its Arabic name.
 */
function permits(counted: number, missing: number) {
  const payload = structuredClone(
    permitFixture.payload,
  ) as unknown as LayerPayload;
  const input = structuredClone(permitFixture.registry) as RegistryInput;
  const layer = payload.layers[0]!;
  const official = layer.features[0]!;
  const fact = input.facts[0]!;
  const areas = LETTERS.slice(0, counted + missing).map(
    ([english, arabic], index) => {
      const code = 'municipality:SYN-' + english.toLowerCase();
      return {
        code,
        id: index < counted ? 'permit-' + factId(index) : 'missing-' + code,
        en: 'INVENTED ' + english,
        ar: 'بلدية مخترعة ' + arabic,
        geometry: { type: 'Polygon' as const, coordinates: square(index) },
      };
    },
  );
  // The chain of the layer stays whole even where no count is drawn.
  input.facts = areas.slice(0, Math.max(counted, 1)).map((area, index) => ({
    ...fact,
    fact: {
      ...fact.fact,
      fact_id: factId(index),
      geography: { kind: 'public', public_code: area.code },
    },
  }));
  layer.source_chain_fact_id = factId(0);
  layer.features = areas.slice(0, counted).map((area, index) => ({
    ...official,
    feature_id: area.id,
    fact_id: factId(index),
    geography_code: area.code,
    geometry: area.geometry,
    name_segments: [plain(area.en)],
  }));
  layer.not_ranked = areas.slice(counted).map((area) => ({
    feature_id: area.id,
    reason_key: 'missing_input',
    name_segments: [plain(area.en)],
    geometry: area.geometry,
  }));
  layer.month = fact.fact.period;
  layer.months = [fact.fact.period];
  layer.boundary_method = 'invented.outline@v1';
  layer.boundaries = Object.fromEntries(
    areas.map((area) => [
      area.id,
      {
        source_id: 'SYN-boundary',
        sha256: 'a'.repeat(64),
        name_ar: [plain(area.ar)],
      },
    ]),
  );
  delete payload.selected_feature_id;
  const registry = createRegistry(input);
  const accepted = acceptPayload(payload, registry);
  if (!accepted.ok) throw new Error('fixture refused: ' + accepted.code);
  const drawn = accepted.draw.layers[0]!;
  if (drawn.features.length !== counted || drawn.notRanked.length !== missing)
    throw new Error('fixture does not hold the stated municipalities');
  return { layerPayload: payload, registry, areas };
}

beforeEach(() => {
  vi.stubGlobal('innerWidth', 1440);
  vi.stubGlobal('innerHeight', 900);
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe.each(languages)('the permits map in %s', (language) => {
  const words = WORDS[language];

  function plate(counted: number, missing: number) {
    const { layerPayload, registry, areas } = permits(counted, missing);
    const { container } = render(
      <PublicLayers
        payload={layerPayload}
        language={language}
        registry={registry}
        onOpenChain={() => undefined}
      />,
    );
    expect(container.querySelector('[data-part="layer-refusal"]')).toBeNull();
    const list = [
      ...container.querySelectorAll<HTMLElement>('[data-not-ranked]'),
    ];
    return { container, areas, list };
  }

  it.each([
    ['seven municipalities carry a count and one carries none', 7, 1],
    ['no municipality carries a count', 0, 8],
  ] as const)(
    'names in its key the area without a published figure when %s',
    async (_, counted, missing) => {
      const view = await mountedStage(language);
      const { layerPayload, registry } = permits(counted, missing);
      await view.change({ layerPayload, registry });
      expect(view.container.querySelector('[data-refusal]')).toBeNull();
      const key = view.container.querySelector<HTMLElement>(KEY);
      expect(key).not.toBeNull();
      if (!key) return;
      expect(key.querySelector('strong')?.textContent).toBe(words.layer);
      const lines = [...key.querySelectorAll('[data-excluded]')];
      expect(lines.map((line) => line.getAttribute('data-excluded'))).toEqual([
        'missing_input',
      ]);
      // The sentence of an empty request called the whole map empty.
      expect(lines[0]!.textContent).not.toBe(words.emptyAnswer);
      expect(lines[0]!.textContent).toBe(words.unpublished);
      expect(lines[0]!.querySelector('[aria-hidden="true"]')).not.toBeNull();
      expect(key.textContent).not.toContain(words.emptyAnswer);
      expect(numeralsOutsideChips(key)).toEqual([]);
    },
  );

  it('says the same beside the name of a pressed municipality without a figure', () => {
    const { container, areas, list } = plate(7, 1);
    const area = areas[7]!;
    expect(list.map((row) => row.dataset.notRanked)).toEqual([area.id]);
    fireEvent.click(list[0]!);
    const panel = container.querySelector<HTMLElement>(
      '[data-part="not-ranked-panel"]',
    );
    expect(panel).not.toBeNull();
    if (!panel) return;
    expect(panel.dataset.zone).toBe(area.id);
    expect(panel.dataset.reason).toBe('missing_input');
    const sentence = panel.querySelector('p');
    expect(sentence?.textContent).not.toBe(words.emptyAnswer);
    expect(sentence?.textContent).toBe(words.unpublished);
    // The name stands first and the sentence right after it.
    expect(panel.firstElementChild?.textContent).toBe(area[language]);
    expect(sentence?.previousElementSibling).toBe(panel.firstElementChild);
    expect(panel.textContent).not.toContain(words.emptyAnswer);
    expect(numeralsOutsideChips(container)).toEqual([]);
  });

  it('agrees with it on the button of that municipality in the list', () => {
    const { container, areas, list } = plate(7, 1);
    const button = list[0]!;
    expect(button.firstElementChild?.textContent).toBe(areas[7]![language]);
    expect(button.lastChild?.textContent).not.toBe(words.emptyTag);
    expect(button.lastChild?.textContent).toBe(words.tag);
    // A municipality with a count carries its name alone.
    const counted = [...container.querySelectorAll('[data-feature]')];
    expect(counted.map((row) => row.textContent)).toEqual(
      areas.slice(0, 7).map((area) => area[language]),
    );
  });

  it('keeps the same words when no municipality carries a count', () => {
    const { container, areas, list } = plate(0, 8);
    expect(container.querySelector('[data-feature]')).toBeNull();
    expect(list.map((row) => row.firstElementChild?.textContent)).toEqual(
      areas.map((area) => area[language]),
    );
    expect(list.map((row) => row.lastChild?.textContent)).toEqual(
      areas.map(() => words.tag),
    );
    fireEvent.click(list[3]!);
    const panel = container.querySelector<HTMLElement>(
      '[data-part="not-ranked-panel"]',
    );
    expect(panel?.dataset.zone).toBe(areas[3]!.id);
    expect(panel?.querySelector('p')?.textContent).toBe(words.unpublished);
    expect(numeralsOutsideChips(container)).toEqual([]);
  });
});

describe.each(languages)('another map beside the permits in %s', (language) => {
  const words = OTHER[language];
  type Reason = Exclude<keyof typeof words, 'tag'>;

  function electricity() {
    const { layerPayload, registry } = fixture('zone_electricity_growth');
    const reasons = layerPayload.layers[0]!.not_ranked!.map(
      (zone) => zone.reason_key as Reason,
    );
    expect(reasons).toEqual([
      'below_ranking_floor',
      'missing_input',
      'no_denominator',
    ]);
    return { layerPayload, registry, reasons };
  }

  function plate() {
    const { layerPayload, registry, reasons } = electricity();
    const { container } = render(
      <PublicLayers
        payload={layerPayload}
        language={language}
        registry={registry}
        onOpenChain={() => undefined}
      />,
    );
    const list = [
      ...container.querySelectorAll<HTMLElement>('[data-not-ranked]'),
    ];
    return { container, list, reasons };
  }

  it('keeps its own reasons in its key', async () => {
    const view = await mountedStage(language);
    const { layerPayload, registry, reasons } = electricity();
    await view.change({ layerPayload, registry });
    const lines = [...view.plate()!.querySelectorAll('[data-excluded]')];
    expect(lines.map((line) => line.textContent)).toEqual(
      reasons.map((reason) => words[reason]),
    );
  });

  it('keeps its own tag on the buttons of its list', () => {
    const { list, reasons } = plate();
    expect(list.map((row) => row.lastChild?.textContent)).toEqual(
      reasons.map(() => words.tag),
    );
  });

  it('keeps its own reason beside a pressed area', () => {
    const { container, list, reasons } = plate();
    expect(list).toHaveLength(reasons.length);
    reasons.forEach((reason, index) => {
      fireEvent.click(list[index]!);
      const panel = container.querySelector('[data-part="not-ranked-panel"]');
      expect(panel?.getAttribute('data-reason')).toBe(reason);
      expect(panel?.querySelector('p')?.textContent).toBe(words[reason]);
    });
  });
});
