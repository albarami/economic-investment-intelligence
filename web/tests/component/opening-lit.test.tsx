// @vitest-environment jsdom
import {
  cleanup,
  fireEvent,
  render,
  screen,
  act,
} from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { MountedPublicShell } from '../../src/app/MountedPublicShell';
import { createRegistry } from '../../src/facts/registry';
import {
  completeInput,
  makeBinding,
  makeFact,
  factId,
  makeLineage,
  makeSource,
} from '../fixtures/facts';
import { layerSourceRow } from '../fixtures/layer-registry';
import type {
  LayerPayload,
  LayerFeature,
} from '../../src/stage/layers/payload';
import { plain } from '../fixtures/layers';

const load = vi.hoisted(() => vi.fn());
const overlay = vi.hoisted(() =>
  vi.fn((payload: LayerPayload) => ({ payload })),
);
vi.mock('../../src/api/public-layer', () => ({ loadPublicLayer: load }));
vi.mock('../../src/stage/layers/overlay', () => ({
  overlayFor: overlay,
  firstLabelLayerId: () => null,
}));
vi.mock('../../src/stage/map-boot', () => ({
  startMap: () => ({
    remove: vi.fn(),
    restoreGestures: vi.fn(),
    suspendGestures: vi.fn(),
    bind: vi.fn(),
    unbind: vi.fn(),
    mountOverlay: vi.fn(),
    bindView: vi.fn(),
    unbindView: vi.fn(),
    project: () => ({ x: 140, y: 160 }),
    centre: () => ({ longitude: 0, latitude: 0 }),
  }),
}));

const keys = ['health_centres', 'rail_plan'];
function response(key: string, empty = false) {
  const rail = key === 'rail_plan';
  const tableName = rail ? 'pub_rail_plan' : 'pub_health_centre';
  const metricKey = rail ? 'rail_feature' : 'health_centre_name';
  const source = makeSource({
    sourceId: key,
    datasetOrPage: `INVENTED-${key}`,
  });
  const id = factId(rail ? 1 : 0);
  const input = {
    ...completeInput(),
    facts: [
      makeBinding({
        metricKey,
        fact: makeFact({ fact_id: id, lineage_ref: `lin_${key}` }),
      }),
    ],
    tables: [{ releaseId: makeFact().release_id, tableName }],
    lineages: [
      makeLineage({ lineageId: `lin_${key}`, tableName, sourceIds: [key] }),
    ],
    sources: [source],
  };
  const point: LayerFeature = {
    feature_id: key,
    metric_key: metricKey,
    subject: 'place',
    provenance: 'public',
    geometry_kind: 'point',
    position: [1, 2],
    fact_id: id,
    name_segments: [plain(`INVENTED-${key}`)],
    ...(rail ? { status_key: 'planned' } : {}),
  };
  const features: LayerFeature[] = [
    point,
    {
      ...point,
      feature_id: `${key}-outline`,
      geometry_kind: 'outline',
      ring: [
        [0, 0],
        [2, 1],
        [1, 2],
        [0, 0],
      ],
    },
  ];
  if (rail)
    features.push({
      ...point,
      feature_id: 'route',
      geometry_kind: 'line',
      path: [
        [0, 0],
        [1, 2],
      ],
    });
  const payload: LayerPayload = {
    layers: [
      {
        key,
        visible: true,
        features: empty ? [] : features,
        source_chain_fact_id: id,
        source_id: key,
      },
    ],
    sources: [layerSourceRow(source)],
    gazetteer_points: [],
  };
  return {
    status: empty ? 'NO_DATA' : 'ok',
    payload,
    input,
    registry: createRegistry(input),
  };
}

async function mount(
  failed: string[] = [],
  empty: string[] = [],
  changeRail?: (row: ReturnType<typeof response>) => void,
) {
  vi.stubGlobal('fetch', async () => ({ ok: false }));
  load.mockImplementation(async (key: string) => {
    if (failed.includes(key)) throw new Error('layer_refused');
    const row = response(key, empty.includes(key));
    if (key === 'rail_plan') changeRail?.(row);
    return row;
  });
  const view = render(<MountedPublicShell extractUrl="/INVENTED.pmtiles" />);
  await act(async () => {
    await import('../../src/stage/map-boot');
    await import('../../src/stage/layers/overlay');
  });
  return view.container;
}

afterEach(() => {
  cleanup();
  vi.resetAllMocks();
  vi.unstubAllGlobals();
  history.replaceState(null, '', '/');
});

it('requests only health and planned rail', async () => {
  await mount();
  expect(load.mock.calls.map(([key]) => key)).toEqual(keys);
});

it('draws the base map, centres and planned rail without outlines or buildings', async () => {
  const root = await mount();
  expect(root.querySelector('.stage-host')).not.toBeNull();
  const payload = overlay.mock.calls.at(-1)?.[0] as LayerPayload | undefined;
  expect(
    payload?.layers.flatMap((row) => row.features.map((f) => f.feature_id)),
  ).toEqual([...keys, 'route']);
  expect(root.querySelector('.opening-legend')?.textContent).toContain(
    'Health centre',
  );
  expect(root.querySelector('.opening-legend')?.textContent).toContain(
    'Planned rail',
  );
  expect(
    root.querySelector('.buildings-legend,.layer-inspector,.sheet-toggle'),
  ).toBeNull();
});

it('starts light unless dark was requested', async () => {
  await mount();
  expect(document.documentElement.dataset.theme).toBe('light');
  cleanup();
  history.replaceState(null, '', '/?theme=dark');
  await mount();
  expect(document.documentElement.dataset.theme).toBe('dark');
});

it('offers one field and the six questions, not journeys or electricity', async () => {
  const root = await mount();
  expect(screen.queryAllByRole('searchbox')).toHaveLength(1);
  expect(
    root.querySelector(
      '[data-journey],[data-fragment="opening_electricity_unavailable"]',
    ),
  ).toBeNull();
  expect(root.querySelectorAll('[data-question]')).toHaveLength(6);
});

for (const [question, layer] of Object.entries({
  site: 'zone_electricity_growth',
  health: 'health_centres',
  rail: 'rail_plan',
  land: 'land_prices',
  permits: 'construction_pipeline',
  projects: 'fdi_projects',
}))
  it(`opens ${question} in the area scene`, async () => {
    const root = await mount();
    const button = root.querySelector(`[data-question="${question}"]`);
    expect(button).not.toBeNull();
    fireEvent.click(button!);
    expect(root.querySelector('.layer-chooser select')).toHaveProperty(
      'value',
      layer,
    );
    expect(root.querySelector('[data-scene="area"]')).not.toBeNull();
    expect(root.querySelector('[data-part="guided"]')).toBeNull();
  });

for (const failed of [keys.slice(0, 1), keys.slice(1), keys])
  for (const empty of [false, true])
    it(`keeps independent layers when ${failed.join(' and ')} ${empty ? 'empty' : 'failed'}`, async () => {
      const root = await mount(empty ? [] : failed, empty ? failed : []);
      expect(
        [...root.querySelectorAll('[data-missing-layer]')].map((n) =>
          n.getAttribute('data-missing-layer'),
        ),
      ).toEqual(failed);
      for (const key of keys) {
        const missing = failed.includes(key);
        expect(root.querySelector(`[data-mark="${key}"]`) !== null).toBe(
          !missing,
        );
        expect(
          root.querySelector(`.stage-credits [data-source="${key}"]`) !== null,
        ).toBe(!missing);
        if (missing)
          expect(
            root.querySelector(`[data-missing-layer="${key}"]`)?.textContent,
          ).toBe(
            key === 'rail_plan'
              ? 'Planned rail data is unavailable.'
              : 'Health centre data is unavailable.',
          );
      }
      expect(root.querySelector('.stage-host')).not.toBeNull();
      expect(screen.queryAllByRole('searchbox')).toHaveLength(1);
    });

function mixedOpening() {
  return mount([], [], (row) => {
    row.input.releases[0]!.releaseId = 'INVENTED-other-release';
  });
}

it.each([
  [
    'en',
    'ltr',
    'The data was updated while this page was open.',
    'Reload page',
  ],
  [
    'ar',
    'rtl',
    'حُدِّثت البيانات بينما كانت الصفحة مفتوحة.',
    'إعادة تحميل الصفحة',
  ],
])(
  'T6 T10 withholds both opening layers and explains why (%s)',
  async (lang, dir, message, button) => {
    history.replaceState(null, '', '/?lang=' + lang);
    const root = await mixedOpening();
    expect(root.querySelector('.stage-host')).not.toBeNull();
    expect(root.querySelector('.stage-credits [data-source]')).toBeNull();
    for (const key of keys)
      expect(root.querySelector(`[data-mark="${key}"]`)).toBeNull();
    expect(root.querySelectorAll('[data-missing-layer]')).toHaveLength(0);
    expect(document.documentElement.dir).toBe(dir);
    expect(screen.queryByText(message)?.getAttribute('role')).toBe('status');
    expect(screen.queryAllByRole('button', { name: button })).toHaveLength(1);
  },
);

it('T8 reloads once at the current language and theme', async () => {
  const root = await mixedOpening();
  fireEvent.click(root.querySelector('[data-control="language"]')!);
  fireEvent.click(root.querySelector('[data-control="theme-dark"]')!);
  const before = location.href;
  expect(location.search).toBe('?lang=ar&theme=dark');
  const reload = vi.fn();
  vi.stubGlobal('location', { href: before, reload });
  const button = screen.queryByRole('button', { name: 'إعادة تحميل الصفحة' });
  expect(button).not.toBeNull();
  fireEvent.click(button!);
  expect(reload).toHaveBeenCalledTimes(1);
  expect(location.href).toBe(before);
  expect(document.URL).toBe(before);
});

it('withholds a refused rail payload even when only its outline is invalid', async () => {
  const root = await mount([], [], (row) => {
    row.payload.layers[0]!.features[1]!.display_rule = 'withheld';
  });
  expect(root.querySelector('[data-missing-layer]')?.textContent).toBe(
    'Planned rail data is unavailable.',
  );
  expect(root.querySelector('[data-mark="health_centres"]')).not.toBeNull();
});

it('names a missing layer when it has only outlines', async () => {
  const root = await mount([], [], (row) => {
    row.payload.layers[0]!.features = row.payload.layers[0]!.features.filter(
      (f) => f.geometry_kind === 'outline',
    );
  });
  expect(root.querySelector('[data-missing-layer]')?.textContent).toBe(
    'Planned rail data is unavailable.',
  );
  expect(root.querySelector('[data-mark="health_centres"]')).not.toBeNull();
});

it('T6 includes an empty opening response in the release check', async () => {
  const root = await mount([], ['rail_plan'], (row) => {
    row.input.releases[0]!.releaseId = 'INVENTED-other-release';
    row.input.tables[0]!.releaseId = 'INVENTED-other-release';
    row.input.facts = [];
    row.input.lineages = [];
    row.input.sources = [];
    row.payload.sources = [];
    row.payload.layers[0]!.source_chain_fact_id = '';
    row.payload.layers[0]!.source_id = '';
    row.registry = createRegistry(row.input);
  });
  expect(
    screen.queryByText('The data was updated while this page was open.'),
  ).not.toBeNull();
  expect(root.querySelector('[data-missing-layer], [data-mark]')).toBeNull();
});
