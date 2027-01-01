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
import { text, type Language } from '../../src/i18n';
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
const camera = vi.hoisted(() => vi.fn());
const overlay = vi.hoisted(() =>
  vi.fn((payload: LayerPayload | null) => ({ payload })),
);
vi.mock('../../src/api/public-layer', () => ({ loadPublicLayer: load }));
vi.mock('../../src/stage/layers/overlay', () => ({
  overlayFor: overlay,
  firstLabelLayerId: () => null,
}));
vi.mock('../../src/stage/map-boot', () => ({
  startMap: () => ({
    camera,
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

const keys = ['health_centres', 'rail_plan'] as const;
type Key = (typeof keys)[number];
const arabic = { health_centres: 'مركز مخترع', rail_plan: 'محطة مخترعة' };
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
    position: rail ? [3, 4] : [1, 2],
    fact_id: id,
    name_segments: [plain(`INVENTED-${key}`)],
    name_ar: [plain(rail ? arabic.rail_plan : arabic.health_centres)],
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
  failed: readonly string[] = [],
  empty: readonly string[] = [],
  change?: (row: ReturnType<typeof response>, key: string) => void,
) {
  vi.stubGlobal('fetch', async () => ({ ok: false }));
  load.mockImplementation(async (key: string) => {
    if (failed.includes(key)) throw new Error('layer_refused');
    const row = response(key, empty.includes(key));
    change?.(row, key);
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

function clearMap(root: ParentNode) {
  expect(root.querySelector('.stage-host')).not.toBeNull();
  expect(root.querySelectorAll('[data-mark]')).toHaveLength(0);
  expect(root.querySelector('.opening-feature')).toBeNull();
  expect(root.querySelector('.opening-legend')).toBeNull();
  expect(root.querySelector('.stage-credits [data-source]')).toBeNull();
  expect(root.querySelector('[data-action="sources"]')).toBeNull();
  expect(root.querySelector('.stage-credits p')?.textContent).toContain(
    text('en', 'stage.attribution'),
  );
  expect(root.querySelector('[data-missing-layer]')).toBeNull();
  expect(screen.queryAllByRole('combobox')).toHaveLength(1);
  expect(screen.getByRole('combobox')).toHaveProperty('value', '');
  expect(root.querySelectorAll('[data-question]')).toHaveLength(3);
  expect(
    root.querySelector('.buildings-legend,.layer-inspector,.sheet-toggle'),
  ).toBeNull();
}

function noOverlayFeatures() {
  expect(
    overlay.mock.calls.flatMap(
      ([payload]) =>
        payload?.layers.flatMap((row) =>
          row.features.map((f) => f.feature_id),
        ) ?? [],
    ),
  ).toEqual([]);
}

it('T1 starts with the base map and only reads the two searchable lists', async () => {
  const root = await mount();
  clearMap(root);
  expect(load.mock.calls.map(([key]) => key)).toEqual(keys);
  noOverlayFeatures();
});

it('starts light unless dark was requested', async () => {
  await mount();
  expect(document.documentElement.dataset.theme).toBe('light');
  cleanup();
  history.replaceState(null, '', '/?theme=dark');
  await mount();
  expect(document.documentElement.dataset.theme).toBe('dark');
});

it('offers one field and three examples, with all destinations in topics', async () => {
  const root = await mount();
  expect(screen.queryAllByRole('combobox')).toHaveLength(1);
  expect(
    root.querySelector(
      '[data-journey],[data-fragment="opening_electricity_unavailable"]',
    ),
  ).toBeNull();
  expect(root.querySelectorAll('[data-question]')).toHaveLength(3);
});

function openTopics(root: ParentNode) {
  const toggle = root.querySelector('[data-topics]');
  expect(toggle).not.toBeNull();
  fireEvent.click(toggle!);
}

for (const [question, layer] of Object.entries({
  electricity_growth: 'zone_electricity_growth',
  health_centres: 'health_centres',
  planned_rail: 'rail_plan',
  land_prices: 'land_prices',
  building_permits: 'construction_pipeline',
  foreign_projects: 'fdi_projects',
}))
  it(`opens ${question} in the area scene`, async () => {
    const root = await mount();
    openTopics(root);
    const button = root.querySelector(`[data-topic="${question}"]`);
    expect(button).not.toBeNull();
    fireEvent.click(button!);
    expect(root.querySelector('.layer-chooser select')).toHaveProperty(
      'value',
      layer,
    );
    expect(root.querySelector('[data-scene="area"]')).not.toBeNull();
    expect(root.querySelector('[data-part="guided"]')).toBeNull();
  });

function search(root: ParentNode, query: string) {
  const field = screen.getByRole('combobox');
  fireEvent.change(field, { target: { value: query } });
  fireEvent.submit(field.closest('form')!);
  expect(root.querySelector('[data-choice]')).toBeNull();
  return [...root.querySelectorAll<HTMLElement>('[data-local-hit]')];
}

function pressMark(root: ParentNode, hit: Element) {
  fireEvent.pointerMove(hit);
  const mark = root.querySelector('[data-mark]');
  expect(mark).not.toBeNull();
  fireEvent.click(mark!);
}

function choose(root: ParentNode, key: Key, query = `INVENTED-${key}`) {
  const hits = search(root, query);
  expect(hits).toHaveLength(1);
  pressMark(root, hits[0]!);
}

function onePlace(root: ParentNode, key: Key, language: Language = 'en') {
  const health = key === 'health_centres';
  const kind = text(language, health ? 'opening.health' : 'opening.station');
  const name = language === 'ar' ? arabic[key] : `INVENTED-${key}`;
  const marks = root.querySelectorAll('[data-mark]');
  expect(marks).toHaveLength(1);
  const mark = marks[0]!;
  expect(mark.getAttribute('data-mark')).toBe(key);
  expect(
    mark.querySelector(health ? '.centre-sign' : '.rail-sign'),
  ).not.toBeNull();
  expect(mark.querySelector('.mark-name')?.textContent).toBe(name);
  expect(mark.textContent).toContain(kind);
  const cards = root.querySelectorAll('.opening-feature');
  expect(cards).toHaveLength(1);
  const card = cards[0]!;
  expect(card.querySelector('h2')?.textContent).toBe(name);
  expect(card.querySelector('strong')?.textContent).toBe(kind);
  expect(card.querySelector('[data-publisher]')?.textContent).toBe(
    makeSource().publisher,
  );
  expect(card.querySelector('[data-action="source-chain"]')).not.toBeNull();
  const entries = root.querySelectorAll('.opening-legend .legend-entry');
  expect(entries).toHaveLength(1);
  expect(entries[0]?.textContent).toBe(kind);
  expect(
    entries[0]?.querySelector(health ? '.centre-sign' : '.rail-sign'),
  ).not.toBeNull();
  const credits = root.querySelectorAll('.stage-credits [data-source]');
  expect(credits).toHaveLength(1);
  expect(credits[0]?.getAttribute('data-source')).toBe(key);
  expect(credits[0]?.textContent).toContain(makeSource().publisher);
  for (const box of [card, credits[0]!]) {
    expect(box.querySelector('[data-kind="published_text"]')?.textContent).toBe(
      `INVENTED-${key}`,
    );
    expect(
      box
        .querySelector('[data-kind="calendar_date"]')
        ?.getAttribute('data-record'),
    ).toBe(key);
  }
  expect(
    root.querySelectorAll('.stage-credits [data-action="sources"]'),
  ).toHaveLength(1);
}

for (const language of ['en', 'ar'] as const)
  for (const key of keys)
    for (const query of [`INVENTED-${key}`, arabic[key]])
      it(`T2 shows only ${key} for ${query} on the ${language} page`, async () => {
        history.replaceState(null, '', '/?lang=' + language);
        const root = await mount();
        choose(root, key, query);
        await act(async () => {});
        onePlace(root, key, language);
        expect(camera).toHaveBeenCalledWith(
          key === 'rail_plan'
            ? { longitude: 3, latitude: 4 }
            : { longitude: 1, latitude: 2 },
        );
        noOverlayFeatures();
      });

it('T3 replaces the first place, card, key and credit together', async () => {
  const root = await mount();
  choose(root, 'health_centres');
  expect(root.querySelector('.opening-feature h2')?.textContent).toBe(
    'INVENTED-health_centres',
  );
  choose(root, 'rail_plan');
  onePlace(root, 'rail_plan');
  expect(root.querySelector('.stage-credits')?.textContent).not.toContain(
    'INVENTED-health_centres',
  );
});

it('T3 choosing the same result again restores its camera and card focus', async () => {
  const root = await mount();
  choose(root, 'health_centres');
  camera.mockClear();
  const [hit] = search(root, 'INVENTED-health_centres');
  hit!.focus();
  pressMark(root, hit!);
  expect(camera).toHaveBeenCalledWith({ longitude: 1, latitude: 2 });
  expect(document.activeElement).toBe(
    root.querySelector('.opening-feature [data-close]'),
  );
  onePlace(root, 'health_centres');
});

it('T4 Escape after zoom returns to the field and clears the place', async () => {
  const root = await mount();
  choose(root, 'rail_plan');
  const zoom = root.querySelector<HTMLButtonElement>('[data-camera="zoomIn"]')!;
  zoom.focus();
  fireEvent.click(zoom);
  fireEvent.keyDown(zoom, { key: 'Escape' });
  expect(root.querySelector('.opening-feature')).toBeNull();
  clearMap(root);
  expect(document.activeElement).toBe(screen.getByRole('combobox'));
});

for (const action of ['Close', 'Escape'])
  it(`T4 returns from the chain to the card, then to the field on ${action}`, async () => {
    const root = await mount();
    choose(root, 'health_centres');
    const close = root.querySelector<HTMLButtonElement>(
      '.opening-feature [data-close]',
    )!;
    expect(document.activeElement).toBe(close);
    const terms = root.querySelector<HTMLDialogElement>(
      '.stage-credits dialog',
    )!;
    terms.open = true;
    fireEvent.keyDown(terms, { key: 'Escape' });
    expect(root.querySelector('.opening-feature [data-close]')).toBe(close);
    terms.open = false;
    const chain = root.querySelector<HTMLButtonElement>(
      '.opening-feature [data-action="source-chain"]',
    )!;
    chain.focus();
    fireEvent.click(chain);
    expect(root.querySelector('.drawer')?.textContent).toContain(
      'INVENTED-health_centres',
    );
    fireEvent.keyDown(document.activeElement!, { key: 'Escape' });
    expect(root.querySelector('.drawer')).toBeNull();
    expect(document.activeElement).toBe(chain);
    if (action === 'Escape') fireEvent.keyDown(chain, { key: 'Escape' });
    else fireEvent.click(close);
    clearMap(root);
    expect(document.activeElement).toBe(screen.getByRole('combobox'));
  });

for (const scene of ['card', 'health_centres', 'planned_rail', 'guided'])
  it(`T5 Start over from ${scene} returns to a clear map and an empty field`, async () => {
    const root = await mount();
    if (scene === 'card') {
      choose(root, 'rail_plan');
      expect(root.querySelector('.opening-feature')).not.toBeNull();
      fireEvent.change(screen.getByRole('combobox'), {
        target: { value: 'INVENTED' },
      });
    } else {
      openTopics(root);
      const control =
        scene === 'guided'
          ? '[data-action="guided-story"]'
          : `[data-topic="${scene}"]`;
      await act(async () => {
        fireEvent.click(root.querySelector(control)!);
      });
      expect(
        root.querySelector(
          scene === 'guided' ? '[data-part="guided"]' : '[data-scene="area"]',
        ),
      ).not.toBeNull();
    }
    load.mockClear();
    overlay.mockClear();
    await act(async () => {
      fireEvent.click(root.querySelector('[data-control="reset"]')!);
    });
    clearMap(root);
    noOverlayFeatures();
    expect(load.mock.calls.map(([key]) => key)).toEqual(
      scene === 'card' ? [] : keys,
    );
    expect(camera).toHaveBeenCalledWith('recentre');
  });

function missingLists(root: ParentNode, missing: readonly Key[]) {
  const notices = [...root.querySelectorAll('[data-missing-layer]')];
  expect(
    notices.map((node) => node.getAttribute('data-missing-layer')),
  ).toEqual(missing);
  for (const [index, key] of missing.entries()) {
    const notice = notices[index]!;
    expect(notice.closest('.address-search')).not.toBeNull();
    expect(notice.getAttribute('role')).toBe('status');
    expect(notice.textContent).toBe(
      key === 'rail_plan'
        ? 'Planned rail data is unavailable.'
        : 'Health centre data is unavailable.',
    );
  }
}

async function checkMissing(root: ParentNode, missing: readonly Key[]) {
  missingLists(root, []);
  const good = keys.filter((key) => !missing.includes(key));
  expect(search(root, 'INVENTED').map((hit) => hit.textContent)).toEqual(
    good.map((key) => `INVENTED-${key}`),
  );
  missingLists(root, missing);
  if (!good.length) {
    expect(root.querySelector('[data-mark]')).toBeNull();
    expect(root.querySelector('.stage-credits [data-source]')).toBeNull();
    await act(async () => {});
    missingLists(root, missing);
  }
  const field = screen.getByRole('combobox');
  fireEvent.change(field, { target: { value: 'changed' } });
  missingLists(root, []);
  if (good.length) {
    choose(root, good[0]!);
    onePlace(root, good[0]!);
    missingLists(root, []);
  }
  expect(root.querySelector('.stage-host')).not.toBeNull();
  expect(screen.queryAllByRole('combobox')).toHaveLength(1);
}

for (const missing of [keys.slice(0, 1), keys.slice(1), keys])
  for (const fault of ['failed', 'empty', 'refused', 'outlines'])
    it(`T6 reports ${missing.join(' and ')} ${fault} only for a submitted text`, async () => {
      const root = await mount(
        fault === 'failed' ? missing : [],
        fault === 'empty' ? missing : [],
        (row, key) => {
          if (!missing.some((item) => item === key)) return;
          const layer = row.payload.layers[0]!;
          if (fault === 'refused') layer.features[1]!.display_rule = 'withheld';
          if (fault === 'outlines')
            layer.features = layer.features.filter(
              (f) => f.geometry_kind === 'outline',
            );
        },
      );
      await checkMissing(root, missing);
    });

function mixedOpening() {
  return mount([], [], (row, key) => {
    if (key === 'rail_plan')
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

it('T6 a rail line by itself is no list of planned stations', async () => {
  const root = await mount([], [], (row, key) => {
    if (key === 'rail_plan') {
      const layer = row.payload.layers[0]!;
      layer.features = layer.features.filter((f) => f.geometry_kind === 'line');
    }
  });
  await checkMissing(root, ['rail_plan']);
});

it('T6 a point without a position cannot be shown for a search', async () => {
  const root = await mount([], [], (row, key) => {
    if (key === 'health_centres')
      delete row.payload.layers[0]!.features[0]!.position;
  });
  await checkMissing(root, ['health_centres']);
});

it('T6 a record code without a published name cannot be searched', async () => {
  const root = await mount([], [], (row, key) => {
    if (key === 'health_centres') {
      const point = row.payload.layers[0]!.features[0]!;
      point.feature_id = 'health_centres:INVENTED-health_centres';
      delete point.name_ar;
    }
  });
  await checkMissing(root, ['health_centres']);
});

it('T6 finds no place in conflicting chains and names no list as missing', async () => {
  const root = await mixedOpening();
  expect(search(root, 'INVENTED')).toEqual([]);
  await act(async () => {});
  missingLists(root, []);
  expect(root.querySelector('[data-mark], .opening-feature')).toBeNull();
  expect(
    screen
      .queryByText('The data was updated while this page was open.')
      ?.getAttribute('role'),
  ).toBe('status');
});

it('T6 Start over removes notices and the submitted text', async () => {
  const root = await mount(['rail_plan']);
  search(root, 'INVENTED');
  expect(root.querySelector('[data-missing-layer]')?.textContent).toBe(
    'Planned rail data is unavailable.',
  );
  fireEvent.click(root.querySelector('[data-control="reset"]')!);
  clearMap(root);
});

for (const [question, key] of [
  ['health_centres', 'health_centres'],
  ['planned_rail', 'rail_plan'],
] as const)
  for (const empty of [false, true])
    it(`T7 opens ${question} in the area with ${empty ? 'its missing sentence' : 'its key and credit'}`, async () => {
      vi.stubGlobal('innerWidth', 1440);
      vi.stubGlobal('innerHeight', 900);
      const root = await mount([], empty ? [key] : []);
      openTopics(root);
      await act(async () => {
        fireEvent.click(root.querySelector(`[data-topic="${question}"]`)!);
      });
      expect(root.querySelector('.layer-chooser select')).toHaveProperty(
        'value',
        key,
      );
      if (empty) {
        expect(
          root.querySelector('.layer-chooser + [role="status"]')?.textContent,
        ).toBe(text('en', 'draw.reason.noData'));
      } else {
        expect(root.querySelector('.mark-legend strong')?.textContent).toBe(
          text('en', `layers.name.${key}`),
        );
        expect(
          root.querySelector(`[data-credit="${key}"][data-source="${key}"]`),
        ).not.toBeNull();
      }
    });

it('T8 keeps the selected station and switches its words with the language', async () => {
  const root = await mount();
  choose(root, 'rail_plan');
  expect(root.querySelector('.opening-feature h2')?.textContent).toBe(
    'INVENTED-rail_plan',
  );
  await act(async () => {
    fireEvent.click(root.querySelector('[data-control="language"]')!);
  });
  expect(root.querySelector('.opening-feature h2')?.textContent).toBe(
    arabic.rail_plan,
  );
  onePlace(root, 'rail_plan', 'ar');
  expect(load.mock.calls.map(([key]) => key)).toEqual(keys);
});

it('T6 includes an empty opening response in the release check', async () => {
  const root = await mount([], ['rail_plan'], (row, key) => {
    if (key !== 'rail_plan') return;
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

it.each(['en', 'ar'] as const)(
  'T2 T3 opens a published local name before any request and keeps plans on a later miss (%s)',
  async (language) => {
    history.replaceState(null, '', '/?lang=' + language);
    const root = await mount();
    const request = vi.fn(async () => new Response(null, { status: 404 }));
    vi.stubGlobal('fetch', request);
    const field = screen.getByRole('combobox');
    const name =
      language === 'en' ? 'INVENTED-health_centres' : arabic.health_centres;
    fireEvent.change(field, { target: { value: name } });
    fireEvent.submit(field.closest('form')!);
    expect(request).not.toHaveBeenCalled();
    const hit = root.querySelector('[data-local-hit]');
    expect(hit).not.toBeNull();
    pressMark(root, hit!);
    onePlace(root, 'health_centres', language);
    expect(request).not.toHaveBeenCalled();
    fireEvent.change(field, { target: { value: 'SYN?NoName' } });
    fireEvent.submit(field.closest('form')!);
    expect(screen.queryByText(text(language, 'draw.noMatch'))).not.toBeNull();
    expect(root.querySelectorAll('button[data-question]')).toHaveLength(3);
    expect(document.activeElement).toBe(field);
    expect(request).not.toHaveBeenCalled();
  },
);
