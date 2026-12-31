// @vitest-environment jsdom
import { act, cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { PUBLIC_LAYERS } from '../../src/app/MountedPublicShell';
import { createRegistry, type RegistryInput } from '../../src/facts/registry';
import { direction, hasText, text } from '../../src/i18n';
import { MarkLegend } from '../../src/stage/layers/MarkLegend';
import type { LayerPayload } from '../../src/stage/layers/payload';
import { chooseSale } from '../../src/stage/layers/property-sales';
import { segmentWords } from '../../src/stage/layers/published-name';
import { acceptPayload } from '../../src/stage/layers/refuse';
import { publishViewRevision } from '../../src/state/area-actions';
import { fakeMap } from '../fixtures/building-stage';
import permits from '../fixtures/construction-pipeline.json';
import { fcPayload, fcRegistry } from '../fixtures/fc-firms';
import { layerRegistry } from '../fixtures/layer-registry';
import { GAZETTEER_POINT } from '../fixtures/layers';
import { numeralsOutsideChips } from '../fixtures/numerals';
import { sourceGeometries } from '../fixtures/source-geometries';
import { fixture, mountedStage } from '../unit/drawn-stage';

const KEY = '.stage > .mark-legend';
const languages = ['en', 'ar'] as const;
const BOUNDARY = 'var(--eii-map-boundary)';
const DENSE = ['address_points', 'parcels', 'zoning', 'public_places'] as const;
const simple = PUBLIC_LAYERS.filter(
  (key) =>
    key !== 'zone_electricity_growth' &&
    key !== 'night_lights' &&
    key !== 'land_prices' &&
    key !== 'company_points' &&
    key !== 'fc_firms_per_tower',
);

function scene(key: (typeof simple)[number]) {
  if (key === 'construction_pipeline')
    return {
      layerPayload: structuredClone(permits.payload) as LayerPayload,
      registry: createRegistry(permits.registry as RegistryInput),
    };
  const result = fixture(key);
  const layer = result.layerPayload.layers[0]!;
  const first = layer.features[0]!;
  if (key === 'property_prices') {
    layer.features = [first, layer.features[2]!];
    const table = 'pub_property_sale';
    result.registry = layerRegistry(
      layer.features.flatMap((row) => [
        { table, metric: 'district_sale', id: row.fact_id! },
        { table, metric: 'district_sale_count', id: row.deal_count_fact_id! },
      ]),
      layer.source_id,
    );
  }
  if (key === 'fdi_projects') {
    result.layerPayload.gazetteer_points.push(GAZETTEER_POINT);
    first.place_key = GAZETTEER_POINT;
  }
  return result;
}

function size(width: number, height: number) {
  vi.stubGlobal('innerWidth', width);
  vi.stubGlobal('innerHeight', height);
  fireEvent.resize(window);
}

beforeEach(() => size(1440, 900));
afterEach(() => {
  cleanup();
  chooseSale({});
  vi.unstubAllGlobals();
});

describe.each(languages)('map keys in %s', (language) => {
  it.each(['property_prices', 'construction_pipeline'] as const)(
    'explains the neutral %s fill without a scale',
    async (key) => {
      const view = await mountedStage(language);
      await view.change(scene(key));
      const legend = view.container.querySelector(KEY)!;
      const message = `layers.key.${key}` as const;
      const expected =
        key === 'property_prices'
          ? language === 'en'
            ? 'Shading marks districts with sales records. It shows neither rank nor sales amount.'
            : 'يشير التظليل إلى وجود سجلات مبيعات في المنطقة، ولا يبيّن ترتيبها أو قيمة المبيعات.'
          : language === 'en'
            ? 'Shading marks municipalities with permit records. It shows neither rank nor permit count.'
            : 'يشير التظليل إلى وجود سجلات رخص في البلدية، ولا يبيّن ترتيبها أو عدد الرخص.';
      expect(hasText(message)).toBe(true);
      expect(text(language, message)).toBe(expected);
      expect(legend.textContent).toContain(expected);
      expect(
        legend.querySelector('[data-class], [data-swatch], [data-ramp]'),
      ).toBeNull();
    },
  );

  it.each(simple)(
    'R1 names the mounted %s with its actual mark',
    async (key) => {
      const view = await mountedStage(language);
      const input = scene(key);
      await view.change(input);
      expect(view.container.querySelector('[data-refusal]')).toBeNull();
      const legend = view.container.querySelector<HTMLElement>(KEY);
      expect(legend?.querySelector('strong')?.textContent).toBe(
        text(language, `layers.name.${key}`),
      );
      expect(legend!.dir).toBe(direction(language));
      expect(legend!.closest('details')).toBeNull();
      expect(numeralsOutsideChips(legend!)).toEqual([]);
      expect(legend!.querySelector('[data-fact-id]')).toBeNull();
      if (DENSE.some((dense) => dense === key)) {
        expect(legend!.textContent).toBe(text(language, `layers.name.${key}`));
      }
      const sample = legend!.querySelector('svg[aria-hidden="true"]')!;
      expect(sample).not.toBeNull();
      if (key === 'parcels' || key === 'zoning') {
        expect(sample.querySelector('rect')?.getAttribute('fill')).toBe('none');
        expect(sample.querySelector('rect')?.getAttribute('stroke-width')).toBe(
          '1',
        );
        expect(sample.querySelector('rect')?.getAttribute('stroke')).toBe(
          BOUNDARY,
        );
      } else if (key === 'property_prices' || key === 'construction_pipeline') {
        const fill = sample.querySelector('rect')!;
        expect(fill.getAttribute('fill')).toBe(BOUNDARY);
        expect(fill.getAttribute('stroke')).toBe(BOUNDARY);
        expect(Number(fill.getAttribute('fill-opacity'))).toBe(64 / 255);
      } else {
        expect(sample.querySelector('circle')?.getAttribute('r')).toBe('4');
        expect(sample.querySelector('circle')?.getAttribute('fill')).toBe(
          BOUNDARY,
        );
      }
      if (key === 'fdi_projects') {
        expect(
          legend!.querySelector('details[data-surface="legend"]'),
        ).not.toBeNull();
      } else expect(legend!.querySelector('details')).toBeNull();
      size(390, 844);
      const phoneKey = view.container.querySelector(KEY);
      if (
        key === 'zoning' ||
        key === 'property_prices' ||
        key === 'construction_pipeline'
      ) {
        expect(phoneKey?.querySelector('strong')?.textContent).toBe(
          text(language, `layers.name.${key}`),
        );
        expect(phoneKey!.querySelector('[data-class]')).toBeNull();
        if (key === 'zoning') {
          const source = input.layerPayload.sources[0]!;
          expect(
            phoneKey!.querySelector('[data-legend="source"]')?.textContent,
          ).toContain(segmentWords(source.attribution));
        }
      } else expect(phoneKey).toBeNull();
    },
  );

  it('R1 shows the rail line and station together only at large sizes', async () => {
    const view = await mountedStage(language);
    const rail = fixture('rail_plan');
    const features = rail.layerPayload.layers[0]!.features;
    features.push({
      ...features[0]!,
      feature_id: 'invented-track',
      geometry_kind: 'line',
      position: undefined,
      geometry: sourceGeometries[1],
    });
    await view.change(rail);
    const key = () => view.container.querySelector(KEY);
    expect(key()?.querySelector('path')?.getAttribute('stroke')).toBe(BOUNDARY);
    expect(key()?.querySelector('path')?.getAttribute('stroke-width')).toBe(
      '2',
    );
    expect(key()?.querySelector('circle')?.getAttribute('fill')).toBe(BOUNDARY);
    size(1439, 900);
    expect(key()).toBeNull();
    size(1920, 899);
    expect(key()).toBeNull();
    size(3413, 1440);
    expect(key()).not.toBeNull();
    await view.change(fixture('fdi_projects'));
    expect(view.container.querySelector('[data-refusal]')).toBeNull();
    expect(key()).toBeNull();
    await view.change({});
    expect(key()).toBeNull();
    expect(view.plate()?.dataset.layer).toBe('zone_electricity_growth');
  });
});

describe.each(languages)('visible rows in %s', (language) => {
  it('keeps the heights note alone when a sale has no polygon', () => {
    const { layerPayload, registry } = scene('property_prices');
    delete layerPayload.layers[0]!.features[0]!.ring;
    const accepted = acceptPayload(layerPayload, registry);
    if (!accepted.ok) throw new Error(accepted.code);
    const { container } = render(
      <MarkLegend
        compact
        language={language}
        layer={accepted.draw.layers[0]!}
        handle={fakeMap().handle}
        credits={null}
        note={<span data-words="heights-estimates" />}
      />,
    );
    expect(container.querySelector('.mark-legend')).toBeNull();
    expect(
      container.querySelector('[data-words="heights-estimates"]'),
    ).not.toBeNull();
  });

  it('R1 needs a position on the project that is actually placed', async () => {
    const view = await mountedStage(language);
    const projects = scene('fdi_projects');
    const rows = projects.layerPayload.layers[0]!.features;
    rows.push({ ...rows[0]!, feature_id: 'unplaced', place_key: null });
    delete rows[0]!.position;
    await view.change(projects);
    expect(view.container.querySelector('[data-refusal]')).toBeNull();
    expect(view.container.querySelector(KEY)).toBeNull();
  });

  it('R1 follows only the displayed sale period', async () => {
    const view = await mountedStage(language);
    const sales = scene('property_prices');
    const [current, other] = sales.layerPayload.layers[0]!.features;
    delete other!.ring;
    await view.change(sales);
    expect(view.container.querySelector(KEY)).not.toBeNull();
    act(() => chooseSale({ series: other!.series, period: other!.year }));
    expect(view.container.querySelector('[data-refusal]')).toBeNull();
    expect(view.container.querySelector(KEY)).toBeNull();
    act(() => chooseSale({ series: current!.series, period: current!.year }));
    expect(view.container.querySelector(KEY)).not.toBeNull();
  });

  it('R1 does not invent a line for a track without a path', async () => {
    const view = await mountedStage(language);
    const rail = fixture('rail_plan');
    const track = rail.layerPayload.layers[0]!.features[0]!;
    track.geometry_kind = 'line';
    delete track.position;
    await view.change(rail);
    expect(view.container.querySelector('[data-refusal]')).toBeNull();
    expect(view.container.querySelector(KEY)).toBeNull();
  });

  it('R1 keeps the opening key instead of adding the area key', async () => {
    const view = await mountedStage(language);
    const { layerPayload: payload, registry } = fixture('health_centres');
    const accepted = acceptPayload(payload, registry);
    if (!accepted.ok) throw new Error(accepted.code);
    const feature = payload.layers[0]!.features[0]!;
    const source = accepted.draw.layers[0]!.sources[0]!;
    const selected = {
      key: 'health_centres',
      feature,
      source,
      position: feature.position!,
      factId: feature.fact_id!,
    };
    await view.change({
      quiet: true,
      registry,
      opening: {
        revision: 1,
        loading: false,
        missing: ['rail_plan'],
        points: [selected],
        selected,
        select: vi.fn(),
        registry,
      },
    });
    expect(
      view.container.querySelectorAll('.opening-legend .legend-entry'),
    ).toHaveLength(1);
    expect(
      view.container.querySelector('.opening-legend')?.textContent,
    ).toContain(text(language, 'opening.health'));
    expect(view.container.querySelector(KEY)).toBeNull();
  });
});

describe.each(languages)('class boundaries in %s', (language) => {
  it('R6 gives each of five class boundaries its own upper limit, not equal values or firms', async () => {
    const view = await mountedStage(language);
    const words = language === 'en' ? 'up to' : 'حتى';
    for (const section of [
      view.plate()!,
      view.container.querySelector('.layer-plate')!,
    ]) {
      const chips = [
        ...section.querySelectorAll('li[data-class] [data-fact-id]'),
      ];
      expect(chips).toHaveLength(5);
      expect(
        chips.map((chip) => chip.previousElementSibling?.textContent),
      ).toEqual(Array(5).fill(words));
    }
    size(1024, 768);
    const compact = [
      ...view.plate()!.querySelectorAll('li[data-class] [data-fact-id]'),
    ];
    expect(
      compact.map((chip) => chip.previousElementSibling?.textContent),
    ).toEqual(Array(5).fill(words));
    size(1440, 900);
    const one = fixture('zone_electricity_growth');
    const layer = one.layerPayload.layers[0]!;
    layer.features.splice(1);
    layer.class_breaks = [
      { group_key: null, breaks: layer.class_breaks![0]!.breaks.slice(0, 1) },
    ];
    await view.change(one);
    expect(view.plate()!.textContent).toContain(
      text(language, 'stage.scale.single'),
    );
    expect(view.plate()!.textContent).not.toContain(words);
    await view.change({ layerPayload: fcPayload(), registry: fcRegistry() });
    expect(view.plate()!.querySelectorAll('li[data-class]')).toHaveLength(
      fcPayload().fc_firms!.breaks.length,
    );
    expect(view.plate()!.textContent).not.toContain(words);
  });

  it.each(['land_prices', 'night_lights'] as const)(
    'R6 keeps the bound chips of %s',
    async (key) => {
      const view = await mountedStage(language);
      const answer = fixture(key);
      await view.change(answer);
      const words = language === 'en' ? 'up to' : 'حتى';
      const bands = answer.layerPayload.layers[0]!.class_breaks![0]!.breaks;
      const chips = [
        ...view.plate()!.querySelectorAll('li[data-class] [data-fact-id]'),
      ];
      expect(chips.map((chip) => chip.getAttribute('data-fact-id'))).toEqual(
        bands.map((band) => band.fact_id),
      );
      for (const [index, chip] of chips.entries()) {
        expect(chip.previousElementSibling?.textContent).toBe(words);
        fireEvent.click(chip);
        expect(view.chain).toHaveBeenLastCalledWith(bands[index]!.fact_id);
      }
    },
  );

  it('R6 separates the night direction and class with a spoken pause', async () => {
    const view = await mountedStage(language);
    const night = fixture('night_lights');
    night.layerPayload.night!.class_id = 'band_high';
    await view.change(night);
    const legend = view.container.querySelector('[data-part="night-legend"]')!;
    const higher = text(language, 'direction.higher');
    const highest = text(language, 'layers.night.class.band_high');
    expect(legend.textContent).toContain(
      higher + (language === 'ar' ? '، ' : ', ') + highest,
    );
    size(390, 844);
    expect(legend.textContent).toContain(higher + highest);
    size(1440, 900);
    const single = fixture('night_lights');
    const month = single.layerPayload.layers[0]!;
    month.features.splice(1);
    month.class_breaks = [
      { group_key: null, breaks: month.class_breaks![0]!.breaks.slice(0, 1) },
    ];
    await view.change(single);
    const one = view.container.querySelector('[data-part="night-legend"]')!;
    expect(one.textContent).toContain(text(language, 'stage.scale.single'));
    expect(one.textContent).not.toContain(
      higher + (language === 'ar' ? '،' : ','),
    );
    expect(one.textContent).not.toContain(language === 'en' ? 'up to' : 'حتى');
  });
});

describe.each(languages)('zoom guidance in %s', (language) => {
  it.each(DENSE)('R7 follows zoom in both directions for %s', async (key) => {
    const view = await mountedStage(language);
    const original = view.listeners.size;
    let zoom = 12;
    view.handle.cameraState = () => ({
      center: [1, 1],
      zoom,
      bearing: 0,
      pitch: 0,
    });
    const hint =
      language === 'en'
        ? 'Zoom in to see them separately.'
        : 'قرّب الخريطة لترى كلًّا منها على حدة.';
    const marked = () => view.container.querySelector(KEY)?.textContent ?? '';
    await view.change(fixture(key));
    expect(marked()).toContain(hint);
    zoom = 13;
    act(publishViewRevision);
    expect(marked()).toBe(text(language, `layers.name.${key}`));
    zoom = 12.99;
    act(publishViewRevision);
    expect(marked()).toContain(hint);
    expect(view.listeners.size).toBe(original);
    await view.change(fixture('landmarks'));
    expect(marked()).toBe(text(language, 'layers.name.landmarks'));
  });
});

describe.each(languages)('source shapes in %s', (language) => {
  it('R1 follows the supplied geometry, not just the layer name', async () => {
    const view = await mountedStage(language);
    const health = fixture('health_centres');
    const row = health.layerPayload.layers[0]!.features[0]!;
    row.geometry_kind = 'outline';
    delete row.position;
    row.geometry = sourceGeometries[2];
    await view.change(health);
    const mark = () => view.container.querySelector(KEY);
    expect(mark()?.querySelector('rect')?.getAttribute('fill')).toBe('none');
    expect(mark()?.querySelector('circle')).toBeNull();
    const absent = fixture('health_centres');
    delete absent.layerPayload.layers[0]!.features[0]!.position;
    await view.change(absent);
    expect(view.container.querySelector('[data-refusal]')).toBeNull();
    expect(mark()).toBeNull();
    const empty = fixture('health_centres');
    empty.layerPayload.layers[0]!.features = [];
    await view.change(empty);
    expect(view.container.querySelector('[data-refusal]')).toBeNull();
    expect(mark()).toBeNull();
  });

  it('R1 does not add a neutral dot to a classed firms layer without a district', async () => {
    const view = await mountedStage(language);
    const layerPayload = fcPayload();
    layerPayload.layers[0]!.features.pop();
    await view.change({ layerPayload, registry: fcRegistry() });
    expect(
      view.container.querySelector('[data-part="fc-firms-legend"]'),
    ).not.toBeNull();
    expect(view.container.querySelector(KEY)).toBeNull();
  });

  it('R1 respects an outline-only layer even with a polygon fill row', async () => {
    const view = await mountedStage(language);
    const parcels = fixture('parcels');
    parcels.layerPayload.layers[0]!.features[0]!.geometry_kind = 'fill';
    await view.change(parcels);
    expect(view.container.querySelector('[data-refusal]')).toBeNull();
    expect(
      view.container.querySelector(KEY + ' rect')?.getAttribute('fill'),
    ).toBe('none');
  });

  it('R1 names the outlines when only excluded zones are drawn', async () => {
    const view = await mountedStage(language);
    const answer = fixture('zone_electricity_growth');
    const layer = answer.layerPayload.layers[0]!;
    layer.features = [];
    delete layer.class_breaks;
    expect(layer.not_ranked!.length).toBeGreaterThan(0);
    await view.change(answer);
    expect(view.container.querySelector('[data-refusal]')).toBeNull();
    expect(view.container.querySelector(KEY + ' strong')?.textContent).toBe(
      text(language, 'layers.name.zone_electricity_growth'),
    );
    expect(
      view.container.querySelector(KEY + ' rect')?.getAttribute('fill'),
    ).toBe('none');
  });

  it.each(['drawing', 'outline'])(
    'R1 does not colour a permit %s',
    async (kind) => {
      const view = await mountedStage(language);
      const answer = scene('construction_pipeline');
      const row = answer.layerPayload.layers[0]!.features[0]!;
      if (kind === 'drawing') delete row.geometry;
      else row.geometry_kind = 'outline';
      await view.change(answer);
      expect(view.container.querySelector('[data-refusal]')).toBeNull();
      expect(
        view.container.querySelector(KEY + ' rect')?.getAttribute('fill'),
      ).toBe('none');
      expect(view.container.querySelector(KEY)?.textContent).toBe(
        text(language, 'layers.name.construction_pipeline'),
      );
    },
  );

  it('R1 removes the mark with the layer, including a refused geometry', async () => {
    const view = await mountedStage(language);
    const visible = fixture('landmarks');
    await view.change(visible);
    expect(view.container.querySelector(KEY)).not.toBeNull();
    const hidden = fixture('landmarks');
    hidden.layerPayload.layers[0]!.visible = false;
    await view.change(hidden);
    expect(view.container.querySelector('[data-refusal]')).toBeNull();
    expect(view.container.querySelector(KEY)).toBeNull();
    const refused = fixture('landmarks');
    refused.layerPayload.layers[0]!.features[0]!.geometry = sourceGeometries[0];
    await view.change(refused);
    expect(
      view.container
        .querySelector('[data-refusal]')
        ?.getAttribute('data-refusal'),
    ).toBe('source_geometry_invalid');
    expect(view.container.querySelector(KEY)).toBeNull();
  });
});

it.each(languages)(
  'names the unfilled permit areas beside the filled sample (%s)',
  async (language) => {
    const view = await mountedStage(language);
    const answer = scene('construction_pipeline');
    const layer = answer.layerPayload.layers[0]!;
    layer.not_ranked = [
      {
        feature_id: 'missing-SYN',
        reason_key: 'missing_input',
        name_segments: [{ kind: 'plain', text: 'INVENTED' }],
        ring: [
          [0, 0],
          [1, 0],
          [1, 1],
          [0, 0],
        ],
      },
    ];
    await view.change(answer);
    const line = view.container.querySelector(
      KEY + ' [data-excluded="missing_input"]',
    );
    expect(line?.textContent).toBe(
      language === 'en'
        ? 'Municipality with no published figure for the selected month and permit type.'
        : 'بلدية لم يُنشر لها رقم لهذا النوع من الرخص في الشهر المختار.',
    );
    expect(line?.querySelector('[aria-hidden="true"]')).not.toBeNull();
    await view.change(scene('construction_pipeline'));
    expect(view.container.querySelector(KEY + ' [data-excluded]')).toBeNull();
  },
);
