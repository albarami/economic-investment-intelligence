// @vitest-environment jsdom
/**
 * Night-time radiance on the page (decision 0236). The key and the night
 * legend of the panel say what a blank spot is; a row without a value gives no
 * cell and a real zero is drawn; a card of one month and the layer of another
 * month stand on one page, each with the file of its own month. Every cell,
 * value, source and month here is invented.
 */
import { cleanup, fireEvent } from '@testing-library/react';
import { cellToCenterChild, cellToChildren, getRes0Cells } from 'h3-js';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { loadPublicLayer } from '../../src/api/public-layer';
import { mergeInputs } from '../../src/api/public-opening';
import { loadRegistryInput } from '../../src/api/release';
import { createRegistry } from '../../src/facts/registry';
import type { Fact } from '../../src/facts/types';
import ar from '../../src/i18n/ar.json';
import en from '../../src/i18n/en.json';
import { text } from '../../src/i18n';
import { deckLayers } from '../../src/stage/layers/overlay';
import type { LayerPayload } from '../../src/stage/layers/payload';
import { acceptPayload } from '../../src/stage/layers/refuse';
import { factId } from '../fixtures/facts';
import { layerRegistry } from '../fixtures/layer-registry';
import { basePayload } from '../fixtures/layers';
import responses from '../fixtures/public-layer-responses.json';
import { viewport } from '../fixtures/window-size';
import { fixture, mountedStage } from '../unit/drawn-stage';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const KEY = '.stage > .active-legend';
const PANEL = '[data-part="night-legend"]';
const LEGENDS = [
  ['key', KEY],
  ['night legend of the panel', PANEL],
] as const;
const WORDS = {
  en: 'A blank spot has no published value here. That does not mean it is dark.',
  ar: 'البقعة الفارغة ليست لها قيمة منشورة هنا، ولا يعني ذلك أنها مظلمة.',
} as const;
const WINDOWS = [
  ['small', 390, 844],
  ['large', 1440, 900],
] as const;
const languages = ['en', 'ar'] as const;

/** A window of this size for both readers of the size: the key and the map. */
function size(width: number, height: number) {
  viewport(width, height);
  vi.stubGlobal('innerWidth', width);
  vi.stubGlobal('innerHeight', height);
  fireEvent.resize(window);
}

/** The part of a legend that stands directly after its caveat. */
function afterCaveat(legend: Element, language: (typeof languages)[number]) {
  const caveat = [...legend.children].filter(
    (part) => part.textContent === text(language, 'layers.night.caveat'),
  );
  expect(caveat, 'one caveat').toHaveLength(1);
  return caveat[0]!.nextElementSibling;
}

function times(whole: string, part: string) {
  return whole.split(part).length - 1;
}

describe.each(languages)('what a blank spot is, in %s', (language) => {
  it.each(WINDOWS)(
    'stands directly after the caveat of the key and of the panel in a %s window',
    async (form, width, height) => {
      size(width, height);
      const view = await mountedStage(language);
      await view.change(fixture('night_lights'));
      const stage = view.container.querySelector('.stage')!;
      expect(stage.hasAttribute('data-small'), 'small form').toBe(
        form === 'small',
      );
      const direction = text(language, 'direction.higher');
      const pause = language === 'ar' ? '، ' : ', ';
      expect(
        view.container
          .querySelector(PANEL)!
          .textContent!.includes(direction + pause),
        'large form',
      ).toBe(form === 'large');
      for (const [name, selector] of LEGENDS) {
        const legend = view.container.querySelector(selector);
        expect(legend, name).not.toBeNull();
        expect(afterCaveat(legend!, language)?.textContent, name).toBe(
          WORDS[language],
        );
        expect(times(legend!.textContent!, WORDS[language]), name).toBe(1);
      }
    },
  );

  it('stays when the month has a single class', async () => {
    size(1440, 900);
    const view = await mountedStage(language);
    const single = fixture('night_lights');
    const month = single.layerPayload.layers[0]!;
    month.features.splice(1);
    month.class_breaks = [
      { group_key: null, breaks: month.class_breaks![0]!.breaks.slice(0, 1) },
    ];
    await view.change(single);
    for (const [name, selector] of LEGENDS) {
      const legend = view.container.querySelector(selector)!;
      expect(legend.textContent, name).toContain(
        text(language, 'stage.scale.single'),
      );
      expect(afterCaveat(legend, language)?.textContent, name).toBe(
        WORDS[language],
      );
    }
  });

  it('leaves with the key: another layer shows no such sentence', async () => {
    const view = await mountedStage(language);
    await view.change(fixture('night_lights'));
    expect(times(view.container.textContent!, WORDS[language])).toBe(2);
    await view.change(fixture('zone_electricity_growth'));
    expect(view.container.querySelector(KEY)).not.toBeNull();
    expect(times(view.container.textContent!, WORDS[language])).toBe(0);
  });
});

it('holds the sentence in both catalogues, with no number, no rule and no code, and the Arabic waits for a native reader', () => {
  const key = 'layers.night.blank';
  const strings = { en: en.strings, ar: ar.strings } as Record<
    string,
    Record<string, string>
  >;
  expect(strings.en![key]).toBe(WORDS.en);
  expect(strings.ar![key]).toBe(WORDS.ar);
  expect((ar.review as Record<string, string>)[key]).toBe(
    'pending-native-review',
  );
  for (const words of Object.values(WORDS)) {
    expect(words).not.toMatch(/\p{Nd}/u);
    expect(words).not.toMatch(/[A-Z]{2,}|[_-]/);
  }
  expect(WORDS.ar).not.toMatch(/[A-Za-z]/);
  expect(WORDS.en).toContain('spot');
  expect(WORDS.en).not.toMatch(/square|cell/i);
});

// Topological test cells only: no coordinate, place or released frame is read.
describe('a blank spot on the map', () => {
  const [zero, blank, lit] = cellToChildren(
    cellToCenterChild(getRes0Cells()[0]!, 8),
    9,
  ) as [string, string, string];

  function night(cells: readonly (readonly [string, string])[]) {
    return basePayload({
      layers: [
        {
          key: 'night_lights',
          visible: true,
          source_chain_fact_id: factId(0),
          source_id: 'src_places',
          features: cells.map(([cell, classId], index) => ({
            feature_id: `night:${cell}`,
            metric_key: 'radiance_class',
            provenance: 'public',
            subject: 'statistic',
            geometry_kind: 'hex',
            cell,
            resolution: 9,
            fact_id: factId(index),
            class_id: classId,
          })),
        },
      ],
      night: {
        month: '2026-03',
        direction: 'higher',
        class_id: 'band_low',
        unit: 'radiance_nw_cm2_sr',
        caveat_key: 'night_lights_not_activity',
      },
    });
  }

  function drawn(payload: LayerPayload, values: readonly number[]) {
    const registry = layerRegistry(
      values.map((value, index) => ({
        id: factId(index),
        metric: 'radiance_class',
        table: 'pub_night_lights',
        value,
      })),
    );
    const accepted = acceptPayload(payload, registry);
    if (!accepted.ok) throw new Error(accepted.code);
    const layers = deckLayers(accepted.draw.layers, null);
    expect(layers).toHaveLength(1);
    // deck.gl holds constructor-supplied async data here before layer setup.
    const supplied = layers[0]!.props as unknown as Record<
      symbol,
      { data: { cell: string; factId: string; classId: string }[] }
    >;
    const rows =
      supplied[Symbol.for('asyncPropOriginal')]?.data ??
      supplied[Symbol.for('asyncPropResolved')]!.data;
    return { rows, registry };
  }

  it('draws the cells that hold a value, a real zero among them, and nothing where no row was sent', () => {
    const { rows, registry } = drawn(
      night([
        [zero, 'band_low'],
        [lit, 'band_high'],
      ]),
      [0, 9],
    );
    expect(rows.map((row) => [row.cell, row.classId, row.factId])).toEqual([
      [zero, 'band_low', factId(0)],
      [lit, 'band_high', factId(1)],
    ]);
    expect(rows.map((row) => row.cell)).not.toContain(blank);
    const value = registry.resolve(factId(0));
    expect(value.status === 'ready' && value.binding.fact.value).toBe(0);
  });

  it('gives a spot without a row no class: the lowest class is drawn only where a row carries it', () => {
    const { rows } = drawn(night([[lit, 'band_high']]), [9]);
    expect(rows.map((row) => [row.cell, row.classId])).toEqual([
      [lit, 'band_high'],
    ]);
  });
});

describe('a card of one month beside the layer of another month', () => {
  const RELEASE = responses.night_lights.facts[0]!.release_id;
  const LINEAGE = 'lin_pub_night_lights';
  const file = (month: string) => `ntl_blackmarble/${month}`;

  function source(month: string) {
    return {
      sourceId: file(month),
      kind: 'public_dataset',
      inputClass: 'public',
      publisher: 'INVENTED-publisher',
      datasetOrPage: `INVENTED radiance of ${month}`,
      licenceOrTerms: 'INVENTED-licence',
      licenceBasis: 'dataset',
      termsWords: 'INVENTED terms of this receipt',
      termsReadOn: '2026-04-05',
      retrievalDate: '2026-04-0' + month.slice(-1),
      sha256: month.slice(-1).repeat(64),
    };
  }

  /** The layer of March as the server sends it: the file of March alone. */
  function layerBody() {
    const body = structuredClone(responses.night_lights);
    const credit = body.payload.sources[0]!;
    body.payload.layers[0]!.source_id = file('2026-03');
    body.payload.sources = [
      {
        ...credit,
        sourceId: file('2026-03'),
        datasetOrPage: source('2026-03').datasetOrPage,
        retrievalDate: source('2026-03').retrievalDate,
      },
    ];
    return body;
  }

  const cardFact = {
    ...responses.night_lights.facts[0]!,
    fact_id: 'f_' + 'c1'.repeat(16),
    value: 2,
    period: '2026-01',
    geography: { kind: 'area_shape', area_id: 'INVENTED-area' },
    label_en: 'Night-time radiance',
    label_ar: 'الإشعاع الضوئي الليلي',
  } as unknown as Fact;

  /** Each figure opens the file of its own month, as the server answers. */
  function serve() {
    const requests: string[] = [];
    const periods = new Map<string, [string, string]>([
      [cardFact.fact_id, ['2026-01', 'night_lights_radiance']],
      ...responses.night_lights.facts.map(
        (fact): [string, [string, string]] => [
          fact.fact_id,
          [fact.period, 'radiance_class'],
        ],
      ),
    ]);
    vi.stubGlobal('fetch', async (path: string) => {
      requests.push(path);
      const reply = (body: unknown) => ({ ok: true, json: async () => body });
      if (path === '/api/release')
        return reply({
          release_id: RELEASE,
          release_kind: 'public_only',
          rules_version_id: 'INVENTED-rules',
          tables: [{ releaseId: RELEASE, tableName: 'pub_night_lights' }],
          artefacts: [],
          hour_keys: [],
          day_keys: [],
          month_keys: ['2026-01', '2026-02', '2026-03'],
          basemap_url: null,
        });
      if (path === '/api/layers/night_lights?month_key=2026-03')
        return reply(layerBody());
      const id = /^\/api\/facts\/(f_[0-9a-f]{32})\/lineage$/.exec(path)?.[1];
      const held = id ? periods.get(id) : undefined;
      if (!id || !held) return { ok: false, json: async () => ({}) };
      const [month, metricKey] = held;
      return reply({
        fact_id: id,
        release_id: RELEASE,
        lineage: {
          lineageId: LINEAGE,
          releaseId: RELEASE,
          tableName: 'pub_night_lights',
          method: 'invented.read',
          methodVersion: 'v1',
          sourceIds: [file(month)],
          inputClasses: ['public'],
        },
        sources: [source(month)],
        binding: { metricKey, presentation: 'ordinary', qualifiers: {} },
      });
    });
    return requests;
  }

  function filesOf(
    registry: ReturnType<typeof createRegistry>,
    id: string,
  ): [string, string][] | string {
    const found = registry.resolve(id);
    return found.status === 'ready'
      ? found.sources.map((row): [string, string] => [row.sourceId, row.sha256])
      : found.status;
  }

  it('both figures open their own file on one page, and nothing refuses', async () => {
    serve();
    const layer = await loadPublicLayer('night_lights', {
      month_key: '2026-03',
    });
    const card = await loadRegistryInput([cardFact]);
    // The page keeps one registry for the layer and the cards beside it.
    const registry = createRegistry(mergeInputs([layer.input, card]));
    const march: [string, string][] = [[file('2026-03'), '3'.repeat(64)]];
    expect(filesOf(registry, cardFact.fact_id)).toEqual([
      [file('2026-01'), '1'.repeat(64)],
    ]);
    for (const fact of responses.night_lights.facts)
      expect(filesOf(registry, fact.fact_id), fact.fact_id).toEqual(march);
    const accepted = acceptPayload(layer.payload, registry);
    expect(accepted.ok, accepted.ok ? '' : accepted.code).toBe(true);
    expect(layer.payload.sources.map((row) => row.sourceId)).toEqual([
      file('2026-03'),
    ]);
  });

  it('the layer asks for the chain of its month once, and the card for its own', async () => {
    const requests = serve();
    await loadPublicLayer('night_lights', { month_key: '2026-03' });
    await loadRegistryInput([cardFact]);
    const key = responses.night_lights.payload.layers[0]!.source_chain_fact_id;
    expect(requests).toEqual([
      '/api/layers/night_lights?month_key=2026-03',
      '/api/release',
      `/api/facts/${key}/lineage`,
      '/api/release',
      `/api/facts/${cardFact.fact_id}/lineage`,
    ]);
  });

  it('two months in one answer are still refused: each answer is loaded by its own call', async () => {
    serve();
    const march = responses.night_lights.facts[0] as unknown as Fact;
    await expect(loadRegistryInput([cardFact, march])).rejects.toThrow(
      'chain_refused',
    );
  });
});
