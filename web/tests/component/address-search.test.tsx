// @vitest-environment jsdom
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from '@testing-library/react';
import { PMTiles, type Header } from 'pmtiles';
import { afterEach, expect, it, vi } from 'vitest';
import { areaIdOf, MARK_SPOT, placeService } from '../fixtures/pressed-place';
import { addressAnswer, building } from '../fixtures/address';
import * as areas from '../../src/api/areas';
import { MountedPublicShell } from '../../src/app/MountedPublicShell';
import {
  AddressSearch,
  AddressCameraContext,
} from '../../src/controls/AddressSearch';
import { text, type Language } from '../../src/i18n';
import {
  DISTANCE_PRESETS,
  DRIVE_PRESETS,
  WALK_PRESETS,
} from '../../src/controls/presets';
import { shownName } from '../../src/journeys/CandidateName';
import { PublicOpening } from '../../src/journeys/PublicOpening';
import type { OpeningView } from '../../src/stage/layers/opening';
import {
  resetArea,
  selectedAreaRequest,
  submitPlaceArea,
} from '../../src/state/area-actions';
import { getTurns } from '../../src/journeys/answer/turns';
import { getArea } from '../../src/state/store';
import { setMotionPaused } from '../../src/state/motion';

// Exercise the real shell, Stage, camera adapter, picker, control and poster.
// Only the browser transport, tile header and WebGL renderers are doubles.
const renderer = vi.hoisted(() => ({
  maps: [] as object[],
  overlays: [] as object[],
  flyTo: vi.fn(),
}));
vi.mock('maplibre-gl', async () => {
  const { mapLibreDouble } = await import('../fixtures/renderer-doubles');
  const library = mapLibreDouble(renderer);
  return {
    ...library,
    Map: class extends library.Map {
      flyTo = renderer.flyTo;
      // An area that is made draws its outline on the map.
      project = () => ({ x: 0, y: 0 });
      unproject = () => ({ lng: 0, lat: 0 });
    },
    // It also frames that outline; the double only holds the points.
    LngLatBounds: class {
      points: unknown[] = [];
      extend(point: unknown) {
        this.points.push(point);
        return this;
      }
      isEmpty() {
        return this.points.length === 0;
      }
    },
  };
});
vi.mock('@deck.gl/maplibre', async () => {
  const { overlayDouble } = await import('../fixtures/renderer-doubles');
  return overlayDouble(renderer);
});

const electricity = {
  en: 'I’m planning a factory. Where has power use grown?',
  ar: 'أخطط لإنشاء مصنع. أين زاد استهلاك الكهرباء؟',
};
const query = 'SYN-query';
const triple = { zone: '07', street: '045', building: '0012' };
const addressText = '07 045 0012';
const hit = {
  label: 'SYN-Citrine 714',
  point: { longitude: 51.23467, latitude: 25.87654 },
};
const other = {
  point: { longitude: 51.56789, latitude: 25.32109 },
};
const results = () =>
  Response.json(
    addressAnswer('ambiguous', [
      building('other', other.point),
      building('hit', hit.point),
    ]),
  );
const addressLabel = {
  en: 'Zone, street and building numbers',
  ar: 'أرقام المنطقة والشارع والمبنى',
};
const path = '/api/address-search/structured';
const addressRequest = [
  path,
  {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify(triple),
  },
];
const gazetteer = {
  tool: 'resolve',
  status: 'OK',
  call_id: 'SYN-call',
  engine: 'embedded',
  release_id: 'SYN-release',
  facts: [],
  blocks: [],
  caveat_keys: [],
  payload: {
    candidates: [
      {
        kind: 'place',
        key: 'district:SYN-grove',
        label_en: 'SYN-Grove',
        label_ar: 'بستان افتراضي',
        place_kind: 'district',
        within: null,
        source: 'gazetteer',
        match: 'exact',
        source_id: 'src-invented',
      },
    ],
    sources: [
      {
        sourceId: 'src-invented',
        kind: 'public_dataset' as const,
        inputClass: 'public' as const,
        publisher: 'INVENTED-publisher',
        datasetOrPage: 'INVENTED-dataset',
        licenceOrTerms: 'INVENTED-licence',
        licenceBasis: 'dataset' as const,
        termsWords: 'INVENTED terms',
        termsReadOn: '2026-04-05',
        retrievalDate: '2026-01-02',
        sha256: 'ab'.repeat(32),
      },
    ],
  },
};

/** The one entry of the stand-in place list. */
const listed = gazetteer.payload.candidates[0]!;
const noEntry = { ...gazetteer, status: 'NO_DATA', payload: null };
type ListReply = (init?: RequestInit) => Response | Promise<Response>;
/** The stand-in place list answers by the text: its one entry, by either name. */
const placeList: ListReply = (init) => {
  const typed = (JSON.parse(String(init?.body)) as { text: string }).text;
  return Response.json(
    typed === listed.label_en || typed === listed.label_ar
      ? gazetteer
      : noEntry,
  );
};
const listPath = '/api/tools/resolve';
const firstReach = { mode: 'distance', cutoff: 500 };
const firstId = areaIdOf(MARK_SPOT, firstReach);
const pointRequest = [
  '/api/tools/point_context',
  {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ area_id: firstId }),
  },
];
const cardName = () =>
  document.querySelector('[data-part="place-card"] h1 bdi');
/** What the opening sends to the page's own place list for one text. */
const listRequest = (typed: string, language: Language) => [
  listPath,
  {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ text: typed, lang: language, kind: 'place' }),
  },
];
const outline = { type: 'Circle', coordinates: [51.5, 25.3], radius_m: 250 };
const made = {
  tool: 'make_area',
  call_id: 'SYN-call',
  engine: 'embedded',
  status: 'OK',
  blocks: [],
  facts: [],
  caveat_keys: [],
  release_id: 'SYN-release',
  payload: {
    area_id: 'SYN-area',
    outline,
    units: {},
    snap_report: null,
    point_feature_ids: { public_places: [] },
    record: { anchor_cell: null, traffic: 'free_flow', shape: 'radius' },
  },
};

afterEach(() => {
  cleanup();
  resetArea();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  renderer.maps.length = renderer.overlays.length = 0;
  renderer.flyTo.mockClear();
  setMotionPaused(false);
  localStorage.clear();
  sessionStorage.clear();
  history.replaceState(null, '', '/');
});

async function mount(
  reason: string | null = null,
  language: Language = 'en',
  reply: () => Response | Promise<Response> = results,
  extractUrl: string | null = '/SYN-map.pmtiles',
  list: ListReply = placeList,
) {
  history.replaceState({ kept: 'SYN-state' }, '', '/?lang=' + language);
  vi.spyOn(PMTiles.prototype, 'getHeader').mockResolvedValue({
    minLon: 50,
    maxLon: 52,
    minLat: 24,
    maxLat: 26,
  } as Header);
  // The picker and card read the same invented release, including on Back.
  const service = placeService({ release: gazetteer.release_id });
  const transport = vi.fn(async (url: string, init?: RequestInit) => {
    if (url === '/api/map-modes')
      return Response.json({
        open: { available: true, reason: null },
        satellite: { available: reason === null, reason },
        photoreal: { available: false, reason: 'no_key', meter: null },
      });
    if (url === path && init?.method === 'POST') return reply();
    if (url === listPath) return list(init);
    if (
      url === '/api/tools/point_context' ||
      (url === '/api/tools/make_area' &&
        (JSON.parse(String(init?.body)) as { cutoff: number }).cutoff ===
          firstReach.cutoff)
    ) {
      const response = await service.fetchLike(url, {
        body: String(init?.body),
      });
      return Response.json(await response.json(), { status: response.status });
    }
    if (url === '/api/release' || url.startsWith('/api/facts/')) {
      const response = await service.chainFetch(url);
      return Response.json((await response.json()) ?? null, {
        status: response.ok ? 200 : 404,
      });
    }
    if (url === '/api/tools/make_area') return Response.json(made);
    return new Response(null, { status: 404 });
  });
  vi.stubGlobal('fetch', transport);
  await import('../../src/stage/map-boot');
  const { container } = render(<MountedPublicShell extractUrl={extractUrl} />);
  await waitFor(() =>
    expect(container.querySelector('.stage')?.getAttribute('data-state')).toBe(
      extractUrl ? 'ready' : 'asset-absent',
    ),
  );
  await act(async () => undefined);
  return {
    bar: within(container),
    transport,
    /** Every request, of any address, that holds this text anywhere. */
    holding: (typed: string) =>
      transport.mock.calls.filter((call) =>
        JSON.stringify(call).includes(typed),
      ),
    calls: () =>
      transport.mock.calls.filter(
        ([url]) =>
          ![
            '/api/map-modes',
            '/api/building-heights',
            '/api/layers/zone_electricity_growth',
            '/api/layers/health_centres',
            '/api/layers/rail_plan',
          ].includes(url),
      ),
  };
}

type Controls = ReturnType<typeof within>;

function chooseElectricity(
  language: Language,
  controls: Pick<Controls, 'queryByRole'> = screen,
) {
  const example = controls.queryByRole('button', {
    name: electricity[language],
  });
  expect(example).not.toBeNull();
  fireEvent.click(example!);
  const details = document.querySelector<HTMLDetailsElement>(
    '.public-story details.story-selection',
  );
  if (details && !details.open)
    fireEvent.click(details.querySelector('summary')!);
}

function picker() {
  return within(document.querySelector<HTMLElement>('[data-picker="place"]')!);
}

function searchInput(controls: Controls, language: Language = 'en') {
  const field = controls.queryByRole('combobox');
  if (field) {
    expect(
      controls.queryByRole('combobox', {
        name: language === 'en' ? 'Search for a place' : 'البحث عن مكان',
      }),
    ).toBe(field);
    expect(field.getAttribute('dir')).toBe('auto');
    expect(field.getAttribute('autocomplete')).toBe('off');
    return field;
  }
  return openNumbers(controls, language);
}

function openNumbers(controls: Controls, language: Language) {
  const toggle = controls.queryByRole('button', {
    name: addressLabel[language],
  });
  expect(toggle, 'the mounted control offers structured search').not.toBeNull();
  fireEvent.click(toggle!);
  const input = controls.getByRole('textbox', {
    name: language === 'en' ? 'Zone' : 'المنطقة',
  });
  expect(input.getAttribute('dir')).toBe('ltr');
  expect(input.getAttribute('autocomplete')).toBe('off');
  return input;
}

function submit(input: HTMLElement, value = query) {
  fireEvent.change(input, { target: { value } });
  fireEvent.click(
    input.closest('form')!.querySelector('button[type="submit"]')!,
  );
}

function numbers(input: HTMLElement) {
  fireEvent.paste(input, { clipboardData: { getData: () => addressText } });
}

async function enterAddress(controls: Controls, language: Language = 'en') {
  const zone = openNumbers(controls, language);
  numbers(zone);
  await act(async () => fireEvent.submit(zone.closest('form')!));
  return zone;
}

function choices(controls: Controls) {
  const options = controls.queryAllByRole('button', { name: addressText });
  expect(options).toHaveLength(2);
  return options[1]!;
}

function browserState() {
  return {
    localStorage: { ...window.localStorage },
    sessionStorage: { ...window.sessionStorage },
    cookie: document.cookie,
    href: location.href,
    history: JSON.stringify(history.state),
  };
}

it.each([
  ['ask bar', 'en', null],
  ['place picker', 'ar', null],
  ['ask bar', 'ar', 'no_key'],
  ['place picker', 'en', 'no_key'],
  ['ask bar without an imagery tile address', 'ar', 'no_address'],
] as const)(
  '%s sends only the query body and flies without storing a hit (%s)',
  async (surface, language, reason) => {
    const { bar, calls } = await mount(reason, language);
    const inPicker = surface === 'place picker';
    if (inPicker) chooseElectricity(language);
    const controls = inPicker ? picker() : bar;
    const before = browserState();
    const writes = vi.spyOn(Storage.prototype, 'setItem');
    const input = openNumbers(controls, language);
    if (inPicker) {
      expect(document.querySelector('[data-picker="activity"]')).toBeNull();
      fireEvent.click(
        bar.getByRole('button', { name: text(language, 'motion.pause') }),
      );
    }
    numbers(input);
    await act(async () => fireEvent.submit(input.closest('form')!));
    const choice = choices(controls);
    expect(
      choice.querySelector('[data-fact-chip="reference"]')?.textContent,
    ).toBe(addressText);
    expect(choice.querySelector('[data-record="fea-hit"]')).not.toBeNull();
    expect(renderer.flyTo).not.toHaveBeenCalled();
    expect(browserState()).toEqual(before);
    fireEvent.click(choice);
    expect(renderer.flyTo).toHaveBeenCalledExactlyOnceWith({
      center: [hit.point.longitude, hit.point.latitude],
      animate: !inPicker,
    });
    expect(renderer.maps).toHaveLength(1);
    expect(getArea().ownPin).toBeNull();
    expect(browserState()).toEqual(before);
    if (inPicker)
      fireEvent.click(
        controls.getByRole('button', { name: text(language, 'drawer.close') }),
      );
    else fireEvent.keyDown(input, { key: 'Escape' });
    expect(controls.queryAllByText(addressText)).toHaveLength(0);
    expect(browserState()).toEqual(before);
    expect(openNumbers(controls, language)).toHaveProperty('value', '');
    expect(controls.queryAllByText(addressText)).toHaveLength(0);
    expect(browserState()).toEqual(before);
    expect(writes).not.toHaveBeenCalled();
    expect(calls()).toEqual([addressRequest]);
  },
);

it.each(['no_key', 'offline', 'network', 'unknown'])(
  '%s keeps the gazetteer alongside building numbers in the opening and picker',
  async (reason) => {
    const { bar, calls } = await mount(reason);
    const numbers = { name: addressLabel.en };
    expect(bar.queryByRole('button', numbers)).not.toBeNull();
    submit(searchInput(bar));
    const local = await bar.findByRole('button', {
      name: text('en', 'atlas.list'),
    });
    expect(local, 'the ask bar offers the offline place list').not.toBeNull();
    fireEvent.click(local!);
    expect(picker().queryByRole('button', numbers)).not.toBeNull();
    expect(screen.queryByRole('searchbox')).toBeNull();
    expect(picker().queryByText(text('en', 'draw.searchScope'))).toBeTruthy();
    const field = picker().getByLabelText(text('en', 'draw.namedPlace'));
    expect(document.activeElement).toBe(field);
    submit(field, 'SYN-Grove');
    fireEvent.click(await picker().findByRole('button', { name: 'SYN-Grove' }));
    expect(screen.getByText('SYN-Grove')).toBeTruthy();
    expect(calls()).toEqual([
      listRequest(query, 'en'),
      [
        '/api/tools/resolve',
        expect.objectContaining({
          body: JSON.stringify({
            text: 'SYN-Grove',
            lang: 'en',
            kind: 'place',
          }),
        }),
      ],
    ]);
    expect(renderer.flyTo).not.toHaveBeenCalled();
  },
);

it('keeps the gazetteer when the stage has no camera', async () => {
  const { bar, calls } = await mount(null, 'en', results, null);
  expect(bar.queryByRole('button', { name: addressLabel.en })).toBeNull();
  submit(searchInput(bar));
  expect(await bar.findByText(text('en', 'atlas.list'))).not.toBeNull();
  expect(calls()).toEqual([listRequest(query, 'en')]);
});

it.each([
  [
    'not found',
    () =>
      Response.json(
        { error: { code: 'NOT_FOUND', message: 'SYN-private' } },
        { status: 404 },
      ),
  ],
  ['transport error', () => Promise.reject(new Error('SYN-private'))],
  ['empty', () => Response.json({ results: [] })],
  ['too many results', () => Response.json({ results: Array(6).fill(hit) })],
  ['wrong shape', () => Response.json({ results: 'SYN-private' })],
  [
    'array-like object',
    () => Response.json({ results: { 0: hit, length: 1 } }),
  ],
  ['non-text label', () => Response.json({ results: [{ ...hit, label: 23 }] })],
  ['blank label', () => Response.json({ results: [{ ...hit, label: ' ' }] })],
  [
    'missing point',
    () => Response.json({ results: [hit, { label: 'SYN-private' }] }),
  ],
  [
    'invalid point',
    () =>
      Response.json({
        results: [{ ...hit, point: { ...hit.point, latitude: 91 } }],
      }),
  ],
] as const)(
  'keeps the name field after %s without upstream text',
  async (_, reply) => {
    const { bar, calls } = await mount(null, 'en', reply);
    const input = searchInput(bar);
    await act(async () => submit(input));
    await enterAddress(bar);
    expect(
      bar
        .queryByText(text('en', 'field.failed'))
        ?.closest('[role="status"]')
        ?.getAttribute('role'),
    ).toBe('status');
    expect(bar.queryByText(text('en', 'field.failed'))?.textContent).toBe(
      text('en', 'field.failed'),
    );
    expect(document.body.textContent).not.toContain('SYN-private');
    expect(bar.queryAllByText(addressText)).toHaveLength(0);
    expect(bar.queryByRole('combobox')).toBe(input);
    expect(input).toHaveProperty('value', query);
    await act(async () => submit(input));
    fireEvent.click(
      bar.getByRole('button', { name: text('en', 'atlas.list') }),
    );
    expect(document.activeElement).toBe(
      picker().getByLabelText(text('en', 'draw.namedPlace')),
    );
    expect(calls().map(([url]) => url)).toEqual([listPath, path, listPath]);
    expect(renderer.flyTo).not.toHaveBeenCalled();
  },
);

it('keeps a picker miss separate from the named-place request', async () => {
  const { bar, calls } = await mount(
    null,
    'en',
    () => new Response('SYN-private', { status: 404 }),
  );
  chooseElectricity('en');
  await enterAddress(picker());
  expect(picker().getByRole('status').textContent).toBe(
    text('en', 'field.failed'),
  );
  expect(picker().queryByText('SYN-private')).toBeNull();
  expect(picker().queryByRole('searchbox')).toBeNull();
  expect(picker().queryByText(text('en', 'draw.searchScope'))).toBeTruthy();
  const field = picker().getByLabelText(text('en', 'draw.namedPlace'));
  expect(field).toHaveProperty('value', '');
  expect(calls().map(([url]) => url)).toEqual([path]);
  submit(field, 'SYN-Grove');
  await picker().findByText('SYN-Grove');
  expect(calls().map(([url]) => url)).toEqual([path, '/api/tools/resolve']);
  expect(bar.queryByRole('searchbox')).toBeNull();
  expect(
    bar.queryByRole('combobox', { name: text('en', 'opening.search') }),
  ).toBeNull();
});

it('removes hits when edited and when the containing picker closes', async () => {
  await mount();
  chooseElectricity('en');
  const input = await enterAddress(picker());
  choices(picker());
  fireEvent.change(input, { target: { value: '09' } });
  expect(picker().queryAllByText(addressText)).toHaveLength(0);
  numbers(input);
  await act(async () => fireEvent.submit(input.closest('form')!));
  choices(picker());
  const details = input.closest('details')!;
  details.open = false;
  fireEvent(details, new Event('toggle'));
  expect(picker().queryAllByText(addressText)).toHaveLength(0);
  await waitFor(() =>
    expect(picker().queryAllByText(addressText)).toHaveLength(0),
  );
});

it('drops an outstanding search on close and clears the ask bar on reset', async () => {
  let complete!: (response: Response) => void;
  const pending = new Promise<Response>((resolve) => {
    complete = resolve;
  });
  const { bar, calls } = await mount(null, 'en', async () =>
    (await pending).clone(),
  );
  const input = searchInput(bar);
  const find = bar.getByRole('button', { name: 'Find' });
  fireEvent.change(input, { target: { value: '   ' } });
  expect(find).toHaveProperty('disabled', true);
  submit(input);
  expect(find).toHaveProperty('disabled', true);
  expect(input).toHaveProperty('readOnly', true);
  await act(async () => undefined);
  const zone = await enterAddress(bar);
  // The list missed and an explicit structured search is on its way.
  await waitFor(() =>
    expect(calls().map(([url]) => url)).toEqual([listPath, path]),
  );
  expect(
    zone.closest('form')!.querySelector('button[type=submit]'),
  ).toHaveProperty('disabled', true);
  expect(zone).toHaveProperty('readOnly', false);
  fireEvent.keyDown(zone, { key: 'Escape' });
  expect(input).toHaveProperty('value', query);
  fireEvent.keyDown(input, { key: 'Escape' });
  expect(bar.getByRole('combobox')).toHaveProperty('value', '');
  const next = searchInput(bar);
  await act(async () => complete(results()));
  expect(bar.queryAllByText(addressText)).toHaveLength(0);
  await act(async () => submit(next));
  await enterAddress(bar);
  choices(bar);
  fireEvent.click(
    screen.getByRole('button', { name: text('en', 'opening.reset') }),
  );
  expect(screen.queryAllByText(addressText)).toHaveLength(0);
  expect(calls().map(([url]) => url)).toEqual([listPath, path, listPath, path]);
});

const languages = ['en', 'ar'] as const;
const publicEntries = ['opening', 'picker', 'bar', 'single field'] as const;
it.each(
  languages.flatMap((language) =>
    publicEntries.map((surface) => [language, surface] as const),
  ),
)(
  'both maps off: one structured request in %s from the %s',
  async (language, surface) => {
    let reply = addressAnswer('missing-source');
    const { bar, transport } = await mount('no_key', language, () =>
      Response.json(reply),
    );
    if (surface === 'picker' || surface === 'bar')
      chooseElectricity(language, bar);
    const controls =
      surface === 'picker'
        ? picker()
        : surface === 'bar'
          ? within(
              document.querySelector<HTMLElement>('[data-part="ask-bar"]')!,
            )
          : bar;
    const before = browserState();
    transport.mockClear();
    const input =
      surface === 'single field'
        ? controls.getByRole('searchbox')
        : openNumbers(controls, language);
    if (surface !== 'single field') numbers(input);
    expect(transport.mock.calls).toEqual([]);
    const one = building('hit', hit.point);
    for (const [answer, message] of [
      [addressAnswer('found', [one]), null],
      [
        addressAnswer('ambiguous', [one, building('other', other.point)]),
        'field.address.ambiguous',
      ],
      [addressAnswer('not-found'), 'field.address.none'],
      [addressAnswer('missing-source'), 'field.address.unavailable'],
    ] as const) {
      transport.mockClear();
      reply = answer;
      await act(async () => {
        if (surface === 'single field') enter(input, addressText);
        else fireEvent.submit(input.closest('form')!);
      });
      expect(transport.mock.calls, answer.status).toEqual([addressRequest]);
      expect(
        controls.queryAllByRole('button', { name: addressText }),
      ).toHaveLength(answer.candidates.length);
      if (message)
        expect(
          controls.queryByText(text(language, message)),
          answer.status,
        ).not.toBeNull();
      else
        expect(
          input
            .closest('.address-search')
            ?.querySelector(
              '[data-source="gis_address"] > [data-credit-publisher]',
            )?.textContent,
        ).toBe(one.publisher);
      expect(renderer.flyTo).not.toHaveBeenCalled();
      expect(browserState()).toEqual(before);
    }
  },
);

// A miss keeps the name field, with or without a working camera.
const ways = [
  ['no camera', 'offline', results, 0],
  ['offline with a camera', 'offline', results, 1],
  [
    'an answer with nothing usable',
    null,
    () => Response.json({ results: [{ label: 'SYN-private' }] }),
    1,
  ],
  ['a failed service', null, () => Promise.reject(new Error('SYN-private')), 1],
] as const;
// OI-560: the page's own place list is asked first, and it misses in its own ways.
const unlisted = [
  ['no entry', placeList],
  [
    'an entry of another kind',
    () =>
      Response.json({
        ...gazetteer,
        payload: {
          ...gazetteer.payload,
          candidates: [
            {
              ...listed,
              kind: 'activity',
              key: 'activity:SYN-craft',
              source: 'activity_spine',
              commerce_code: 'SYN-code',
              isic_class: 'SYN-class',
              place_category: 'SYN-category',
              not_mappable: false,
            },
          ],
        },
      }),
  ],
  [
    'an entry without a name',
    () =>
      Response.json({
        ...gazetteer,
        payload: {
          ...gazetteer.payload,
          candidates: [{ ...listed, label_en: ' ', label_ar: '' }],
        },
      }),
  ],
  [
    'a refusal',
    () =>
      Response.json(
        {
          error: {
            code: 'INVALID_ARGUMENT',
            message_key: 'SYN-private',
            error_id: 'SYN-private',
          },
        },
        { status: 422 },
      ),
  ],
  ['an unreadable answer', () => new Response('SYN-private', { status: 500 })],
  ['a failed request', () => Promise.reject(new Error('SYN-private'))],
] as const satisfies readonly (readonly [string, ListReply])[];
const misses = languages.flatMap((language) =>
  ways.flatMap(([way, ...rest]) =>
    unlisted.map(
      ([listWay, list]) =>
        [
          `${way} and ${listWay} in the place list`,
          language,
          ...rest,
          list,
        ] as const,
    ),
  ),
);
const drawnName = 'SYN-Harbour';

/** Enter in the field: the form's own submit, with the focus left there. */
function enter(input: HTMLElement, value = query) {
  input.focus();
  fireEvent.change(input, { target: { value } });
  fireEvent.submit(input.closest('form')!);
}

it.each(misses)(
  'keeps the opening field and its text above the sentence and the place list after %s (%s)',
  async (_, language, reason, reply, hasCamera, list) => {
    const { bar, calls } = await mount(
      reason,
      language,
      reply,
      hasCamera ? undefined : null,
      list,
    );
    const before = browserState();
    const writes = vi.spyOn(Storage.prototype, 'setItem');
    const logs = (['debug', 'log', 'info', 'warn', 'error'] as const).map(
      (level) => vi.spyOn(console, level),
    );
    const input = searchInput(bar, language);
    await act(async () => enter(input));
    if (!hasCamera)
      expect(
        bar.queryByRole('button', { name: addressLabel[language] }),
      ).toBeNull();
    else
      expect(
        bar.queryByRole('button', { name: addressLabel[language] }),
      ).not.toBeNull();
    await bar.findByText(text(language, 'draw.noMatch'));
    expect(bar.queryByRole('combobox'), 'the field stays').toBe(input);
    expect(input).toHaveProperty('value', query);
    const sentence = input.closest('form')!.nextElementSibling;
    expect(sentence?.getAttribute('role')).toBe('status');
    expect(sentence?.textContent).toBe(text(language, 'draw.noMatch'));
    expect(sentence?.nextElementSibling).toBe(
      bar.getByRole('button', { name: text(language, 'atlas.list') }),
    );
    expect(document.body.textContent).not.toContain('SYN-private');
    // The place list alone saw the name.
    expect(calls()).toEqual([listRequest(query, language)]);
    expect(browserState()).toEqual(before);
    expect(writes).not.toHaveBeenCalled();
    expect(
      logs.flatMap((spy) => spy.mock.calls.flat().map(String)).join('\n'),
    ).not.toContain(query);
  },
);

it.each(
  misses.flatMap(([way, language, reason, reply, hasCamera, list]) =>
    (['Enter', 'Find'] as const).map(
      (press) =>
        [press, way, language, reason, reply, hasCamera, list] as const,
    ),
  ),
)(
  'leaves the focus in the opening field when %s meets %s (%s)',
  async (press, _, language, reason, reply, hasCamera, list) => {
    const { bar, calls } = await mount(
      reason,
      language,
      reply,
      hasCamera ? undefined : null,
      list,
    );
    const input = searchInput(bar, language);
    const find = input
      .closest('form')!
      .querySelector<HTMLElement>('button[type="submit"]')!;
    fireEvent.change(input, { target: { value: query } });
    // A pointer press puts the focus on the button; Enter leaves it in the field.
    (press === 'Find' ? find : input).focus();
    await act(async () => {
      if (press === 'Find') fireEvent.click(find);
      else fireEvent.submit(input.closest('form')!);
    });
    expect(document.activeElement).toBe(input);
    expect(calls()).toEqual([listRequest(query, language)]);
    expect(await bar.findByText(text(language, 'draw.noMatch'))).not.toBeNull();
    expect(document.activeElement).toBe(input);
  },
);

it.each(languages)(
  'takes the sentence and the place list away when the text changes, and Escape clears the field (%s)',
  async (language) => {
    const { bar } = await mount('offline', language);
    const input = searchInput(bar, language);
    const noMatch = text(language, 'draw.noMatch');
    const list = { name: text(language, 'atlas.list') };
    await act(async () => enter(input));
    expect(await bar.findByText(noMatch)).not.toBeNull();
    fireEvent.change(input, { target: { value: 'SYN-other' } });
    expect(bar.queryByText(noMatch), 'the sentence goes').toBeNull();
    expect(bar.queryByRole('button', list)).toBeNull();
    expect(bar.queryByRole('combobox')).toBe(input);
    expect(input).toHaveProperty('value', 'SYN-other');
    await act(async () => enter(input, 'SYN-other'));
    expect(await bar.findByText(noMatch)).not.toBeNull();
    fireEvent.keyDown(input, { key: 'Escape' });
    const cleared = bar.getByRole('combobox');
    expect(cleared).toHaveProperty('value', '');
    expect(document.activeElement).toBe(cleared);
    expect(bar.queryByText(noMatch)).toBeNull();
    expect(bar.queryByRole('button', list)).toBeNull();
  },
);

it.each(languages)(
  'shows the hit of a local name on the next search, with no further request (%s)',
  async (language) => {
    const transport = vi.fn(async (url: string) =>
      Response.json(url === listPath ? noEntry : { results: [] }),
    );
    vi.stubGlobal('fetch', transport);
    const onPlace = vi.fn();
    const opening = {
      points: [
        {
          feature: {
            feature_id: 'SYN-centre',
            name_segments: [{ kind: 'plain', text: drawnName }],
          },
        },
      ],
      missing: [],
    } as unknown as OpeningView;
    const { container } = render(
      <AddressCameraContext.Provider value={{ flyTo: vi.fn() }}>
        <PublicOpening
          language={language}
          opening={opening}
          onOpen={vi.fn()}
          onClose={vi.fn()}
          onAsk={vi.fn()}
          onStart={vi.fn()}
          onGuided={vi.fn()}
          onGazetteer={vi.fn()}
          onPlace={onPlace}
        />
      </AddressCameraContext.Provider>,
    );
    const bar = within(container);
    const input = searchInput(bar, language);
    await act(async () => enter(input));
    expect(document.activeElement).toBe(input);
    expect(await bar.findByText(text(language, 'draw.noMatch'))).not.toBeNull();
    await enterAddress(bar, language);
    expect(bar.queryByText(text(language, 'field.failed'))).not.toBeNull();
    enter(input, 'yN-hArB');
    expect(
      [...container.querySelectorAll('[data-local-hit]')].map(
        (found) => found.textContent,
      ),
    ).toEqual([drawnName]);
    expect(bar.queryByText(text(language, 'draw.noMatch'))).toBeNull();
    expect(bar.queryByRole('combobox')).toBe(input);
    // The text of the local name went nowhere: both requests are of the miss.
    await act(async () => undefined);
    expect(transport.mock.calls).toEqual([
      listRequest(query, language),
      [
        path,
        {
          method: 'POST',
          headers: { 'content-type': 'application/json' },
          body: JSON.stringify(triple),
        },
      ],
    ]);
    expect(onPlace).not.toHaveBeenCalled();
  },
);

it.each(languages)(
  'keeps the top bar editable with a link to the gazetteer after a miss (%s)',
  async (language) => {
    const { calls } = await mount(null, language, () =>
      Response.json(addressAnswer('not-found')),
    );
    chooseElectricity(language);
    const top = within(
      document.querySelector<HTMLElement>('[data-part="ask-bar"]')!,
    );
    const input = searchInput(top, language);
    const find = input
      .closest('form')!
      .querySelector<HTMLElement>('button[type="submit"]')!;
    numbers(input);
    // No focus is stolen from the button on a miss.
    find.focus();
    expect(document.activeElement, 'the press leaves the field').toBe(find);
    const refocused = vi.fn();
    input.addEventListener('focus', refocused);
    await act(async () => {
      fireEvent.click(find);
    });
    expect(top.getByRole('status').textContent).toBe(
      text(language, 'field.address.none'),
    );
    expect(input.isConnected).toBe(true);
    expect(refocused, 'the field does not steal focus').not.toHaveBeenCalled();
    expect(
      top.queryByRole('button', {
        name: text(language, 'atlas.list'),
        description: text(language, 'atlas.scope'),
      }),
    ).not.toBeNull();
    expect(calls().map(([url]) => url)).toEqual([path]);
  },
);

// OI-560: the opening asks the page's own place list for a text that finds no
// drawn mark. The stand-in answers in an order that is not alphabetical, with
// the three forms of key that the build makes.
const pavilion = {
  ...listed,
  key: 'landmark:0',
  place_kind: 'landmark',
  label_en: 'SYN-Pavilion',
  label_ar: '',
};
const offered = [
  {
    ...listed,
    key: 'building:7',
    place_kind: 'building',
    label_en: 'SYN-Tower',
    label_ar: 'برج افتراضي',
  },
  pavilion,
  {
    ...listed,
    key: 'lm-aaaa-bbbb-cccc-dddd_2',
    place_kind: 'landmark',
    label_en: '',
    label_ar: 'جناح افتراضي',
  },
  listed,
];
const found: ListReply = () =>
  Response.json({
    ...gazetteer,
    payload: {
      ...gazetteer.payload,
      candidates: [
        ...offered.slice(0, 3),
        // An entry without a name is not offered.
        { ...listed, key: 'district:SYN-unnamed', label_en: ' ', label_ar: '' },
        listed,
      ],
    },
  });
const typedName = 'SYN-pavilion';
const entries = () => [
  ...document.querySelectorAll<HTMLElement>('[data-candidate]'),
];
const sizes = () => [
  ...document.querySelectorAll<HTMLElement>(
    '[data-part="named-presets"] [data-place-preset]',
  ),
];
const areaRequest = (key: string, cutoff = 250) => [
  '/api/tools/make_area',
  {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ place_key: key, mode: 'distance', cutoff }),
  },
];

function expectFirstReach() {
  const reaches = [
    ...document.querySelectorAll<HTMLElement>('.place-reach [data-reach]'),
  ];
  expect(reaches.map((size) => size.dataset.reach)).toEqual(
    [...DISTANCE_PRESETS, ...WALK_PRESETS, ...DRIVE_PRESETS].map(
      (preset) => preset.id,
    ),
  );
  expect(reaches[0]?.closest('details')).toHaveProperty('open', false);
  expect(reaches[1]?.getAttribute('aria-pressed')).toBe('true');
  expect(document.activeElement).toBe(cardName()?.closest('h1'));
  expect(getArea().presented).toMatchObject({
    outline: {
      type: 'Circle',
      coordinates: [MARK_SPOT.longitude, MARK_SPOT.latitude],
      radius_m: firstReach.cutoff,
    },
    namedPlace: true,
    showRefusal: false,
  });
  expect(document.querySelector('[data-part="summary-reason"]')).toBeNull();
}

it.each(
  languages.flatMap((language) =>
    (['on', 'off'] as const).map((live) => [language, live] as const),
  ),
)(
  'T7 offers the entries of the place list under the opening field and opens the card on a press (%s, satellite %s)',
  async (language, live) => {
    const { bar, calls, holding } = await mount(
      live === 'on' ? null : 'offline',
      language,
      results,
      undefined,
      found,
    );
    const before = browserState();
    const writes = vi.spyOn(Storage.prototype, 'setItem');
    const logs = (['debug', 'log', 'info', 'warn', 'error'] as const).map(
      (level) => vi.spyOn(console, level),
    );
    const input = searchInput(bar, language);
    await act(async () => enter(input, typedName));
    await waitFor(() => expect(entries()).not.toHaveLength(0));
    // Under the field, in the order of the answer, named as the picker names them.
    const form = input.closest('form')!;
    expect(entries().every((entry) => form.contains(entry))).toBe(true);
    expect(entries().map((entry) => entry.dataset.candidate)).toEqual(
      offered.map((entry) => entry.key),
    );
    expect(
      entries().map((entry) => {
        const name = entry.querySelector('bdi')!;
        return [
          entry.textContent,
          name.getAttribute('lang'),
          name.getAttribute('dir'),
        ];
      }),
    ).toEqual(
      offered.map((entry) => {
        const shown = shownName(language, entry)!;
        const other = shown.language !== language;
        return [
          shown.name,
          other ? shown.language : null,
          other ? (shown.language === 'ar' ? 'rtl' : 'ltr') : null,
        ];
      }),
    );
    // With the credit of their source.
    expect(
      [...form.querySelectorAll('[data-part="view-credit"]')].map((credit) => [
        credit.getAttribute('data-source'),
        credit.querySelector('[data-credit-publisher]')?.textContent,
      ]),
    ).toEqual([['src-invented', 'INVENTED-publisher']]);
    // The field, its text and the focus stay; no sentence and no list button.
    expect(bar.queryByRole('combobox')).toBe(input);
    expect(input).toHaveProperty('value', typedName);
    expect(input).toHaveProperty('readOnly', false);
    expect(document.activeElement).toBe(input);
    expect(bar.queryByText(text(language, 'draw.noMatch'))).toBeNull();
    expect(
      bar.queryByRole('button', { name: text(language, 'atlas.list') }),
    ).toBeNull();
    // One request: the address search is not asked, and no area is asked.
    expect(calls()).toEqual([listRequest(typedName, language)]);
    expect(browserState()).toEqual(before);
    await act(async () => fireEvent.click(entries()[1]!));
    expect(cardName()?.textContent).toBe(pavilion.label_en);
    expect(cardName()?.getAttribute('lang')).toBe('en');
    expect(input).toHaveProperty('value', '');
    expect(document.querySelector('[data-scene="opening"]')).not.toBeNull();
    expect(document.querySelector('[data-scene="area"]')).toBeNull();
    expectFirstReach();
    expect(calls().slice(0, 3)).toEqual([
      listRequest(typedName, language),
      areaRequest(pavilion.key, firstReach.cutoff),
      pointRequest,
    ]);
    expect(
      calls()
        .slice(3)
        .every(
          ([url]) =>
            url === '/api/release' ||
            /^\/api\/facts\/[^/]+\/lineage$/.test(url),
        ),
    ).toBe(true);
    // The typed text stood in the body of that one request and nowhere else.
    expect(holding(typedName)).toEqual([listRequest(typedName, language)]);
    expect(browserState()).toEqual(before);
    expect(writes).not.toHaveBeenCalled();
    expect(
      logs.flatMap((spy) => spy.mock.calls.flat().map(String)).join('\n'),
    ).not.toContain(typedName);
  },
);

it.each(languages)(
  'leaves the area that stood when an entry of the place list is pressed (%s)',
  async (language) => {
    const { bar, calls } = await mount(
      null,
      language,
      results,
      undefined,
      found,
    );
    await act(async () => {
      await submitPlaceArea(listed.key, 'distance-a');
    });
    expect(getArea().presented).toMatchObject({ outline, showLayers: true });
    expect(selectedAreaRequest()).not.toBeNull();
    const input = searchInput(bar, language);
    await act(async () => enter(input, typedName));
    await waitFor(() => expect(entries()).not.toHaveLength(0));
    expect(getArea().presented, 'finding leaves nothing').not.toBeNull();
    fireEvent.click(entries()[0]!);
    expect(cardName()?.textContent).toBe(
      shownName(language, offered[0]!)?.name,
    );
    expect(getArea().presented).toBeNull();
    expect(getArea().filtered).toBeNull();
    expect(selectedAreaRequest()).toBeNull();
    expect(document.querySelector('[data-part="summary-reason"]')).toBeNull();
    expect(calls()).toEqual([
      areaRequest(listed.key),
      listRequest(typedName, language),
      areaRequest(offered[0]!.key, firstReach.cutoff),
    ]);
    await act(async () => undefined);
    expect(getArea().pointAreaId).toBe(firstId);
  },
);

it.each(languages)(
  'forgets the place of the list after Reset (%s)',
  async (language) => {
    const { bar } = await mount('offline', language, results, undefined, found);
    const input = searchInput(bar, language);
    await act(async () => enter(input, typedName));
    await waitFor(() => expect(entries()).not.toHaveLength(0));
    await act(async () => fireEvent.click(entries()[0]!));
    expect(cardName()?.textContent).toBe(
      shownName(language, offered[0]!)?.name,
    );
    fireEvent.click(document.querySelector('[data-control="reset"]')!);
    expect(cardName()).toBeNull();
    await waitFor(() =>
      expect(document.querySelector('[data-scene="opening"]')).not.toBeNull(),
    );
    // Another way into the area scene finds no place chosen.
    chooseElectricity(language);
    expect(document.querySelector('[data-scene="area"]')).not.toBeNull();
    expect(document.querySelector('[data-part="place-selected"]')).toBeNull();
    expect(sizes()).toEqual([]);
  },
);

it.each(
  languages.flatMap((language) =>
    unlisted.map(([way, list]) => [way, language, list] as const),
  ),
)(
  'asks the address service on a separate press after %s in the place list (%s)',
  async (_, language, list) => {
    const { bar, calls } = await mount(
      null,
      language,
      results,
      undefined,
      list,
    );
    const input = searchInput(bar, language);
    await act(async () => enter(input));
    await enterAddress(bar, language);
    const choice = choices(bar);
    expect(entries()).toEqual([]);
    expect(bar.queryByText(text(language, 'draw.noMatch'))).toBeNull();
    expect(document.body.textContent).not.toContain('SYN-private');
    fireEvent.click(choice);
    expect(renderer.flyTo).toHaveBeenCalledExactlyOnceWith({
      center: [hit.point.longitude, hit.point.latitude],
      animate: true,
    });
    expect(calls()).toEqual([
      listRequest(query, language),
      [
        path,
        {
          method: 'POST',
          headers: { 'content-type': 'application/json' },
          body: JSON.stringify(triple),
        },
      ],
    ]);
  },
);

// A late answer of the place list: what the visitor did meanwhile stands.
const leaves = [
  [
    'the text has changed',
    (input: HTMLElement) =>
      fireEvent.change(input, { target: { value: 'SYN-other' } }),
  ],
  [
    'Escape was pressed',
    (input: HTMLElement) => fireEvent.keyDown(input, { key: 'Escape' }),
  ],
  [
    'the language has changed',
    () => fireEvent.click(document.querySelector('[data-action="language"]')!),
  ],
  [
    'a question without figures was chosen',
    () => {
      fireEvent.click(document.querySelector('[data-topics]')!);
      fireEvent.click(document.querySelector('[data-topic="people_by_hour"]')!);
      expect(document.querySelector('[data-sentence] p')).not.toBeNull();
    },
  ],
  [
    'the scene has changed',
    () =>
      fireEvent.click(
        document.querySelector('[data-question="electricity_growth"]')!,
      ),
  ],
] as const;
const lateAnswers = [
  ['an entry', found],
  ['no entry', placeList],
] as const;

it.each(
  languages.flatMap((language) =>
    leaves.flatMap(([left, leave]) =>
      lateAnswers.map(
        ([answer, list]) => [answer, left, language, leave, list] as const,
      ),
    ),
  ),
)(
  'draws nothing and sends nothing more when %s of the place list comes after %s (%s)',
  async (_, left, language, leave, list) => {
    let complete!: () => void;
    const held = new Promise<void>((resolve) => {
      complete = resolve;
    });
    const { bar, calls } = await mount(
      null,
      language,
      results,
      undefined,
      async (init) => {
        await held;
        return list(init);
      },
    );
    const input = searchInput(bar, language);
    enter(input, typedName);
    expect(input).toHaveProperty('readOnly', true);
    expect(calls()).toEqual([listRequest(typedName, language)]);
    leave(input);
    await act(async () => complete());
    await act(async () => undefined);
    expect(entries(), 'no entry is drawn').toEqual([]);
    expect(document.querySelector('[data-part="place-selected"]')).toBeNull();
    expect(screen.queryAllByText(addressText)).toHaveLength(0);
    for (const page of languages)
      expect(screen.queryByText(text(page, 'draw.noMatch'))).toBeNull();
    // Nothing more is sent: no address search and no area.
    expect(calls()).toEqual([listRequest(typedName, language)]);
    if (left === 'the scene has changed') {
      expect(document.querySelector('[data-scene="opening"]')).toBeNull();
      expect(document.querySelector('[data-scene="area"]')).not.toBeNull();
      return;
    }
    const field = bar.getByRole('combobox');
    expect(field).toHaveProperty('readOnly', false);
    expect(field).toHaveProperty(
      'value',
      left === 'the text has changed'
        ? 'SYN-other'
        : left === 'Escape was pressed'
          ? ''
          : typedName,
    );
  },
);

for (const language of languages) {
  const scope =
    language === 'en'
      ? 'Place search covers names on this map.'
      : 'يشمل البحث أسماء الأماكن الواردة في الخريطة.';
  it.each([
    ['offline', 'offline', undefined],
    ['no key', 'no_key', undefined],
    ['available', null, undefined],
    ['no map', 'offline', null],
  ] as const)(
    `explains the saved list before typing on the opening and top bar (${language}, %s)`,
    async (_, reason, extract) => {
      const { bar, calls } = await mount(reason, language, results, extract);
      const field = bar.getByRole('combobox');
      expect(field).toHaveProperty('value', '');
      expect(bar.queryByText(scope), 'opening scope').not.toBeNull();
      expect(
        bar.queryByRole('combobox', {
          name: language === 'en' ? 'Search for a place' : 'البحث عن مكان',
          description: scope,
        }),
        'opening field scope',
      ).toBe(field);
      chooseElectricity(language, bar);
      const top = within(
        document.querySelector<HTMLElement>('[data-part="ask-bar"]')!,
      );
      expect(top.queryByText(scope), 'bar scope').not.toBeNull();
      const name = text(language, 'atlas.list');
      const button = top.getByRole('button', { name });
      expect.soft(button.textContent, 'bar button text').toBe(name);
      expect.soft(top.getByText(scope).hidden, 'no extra line').toBe(true);
      expect(
        top.queryByRole('button', { name, description: scope }),
        'bar button scope',
      ).toBe(button);
      const toggle = top.queryByRole('button', {
        name: addressLabel[language],
        description: '',
      });
      if (extract === null) expect(toggle).toBeNull();
      else {
        expect(toggle?.textContent).toBe(addressLabel[language]);
        expect(searchInput(top, language)).toHaveProperty('value', '');
      }
      expect(calls()).toEqual([]);
    },
  );
}

const sharedPlace = {
  ...listed,
  kind: 'place',
  source: 'gazetteer',
  match: 'exact',
  place_kind: 'landmark',
  key: 'lm-SYN-arch',
  within: {
    source_id: listed.source_id,
    label_en: 'SYN-Arch',
    label_ar: 'قوس مبتكر',
  },
} as const;

for (const language of languages) {
  it.each(['opening', 'picker'])(
    `T11 reads the name then its location and opens that key in %s (${language})`,
    async (surface) => {
      const { bar, calls } = await mount('offline', language);
      const inPicker = surface === 'picker';
      if (inPicker) chooseElectricity(language);
      const chosen = {
        ...sharedPlace,
        key: 'lm-SYN-quay',
        within: {
          source_id: listed.source_id,
          label_en: language === 'ar' ? 'SYN-Quay' : '',
          label_ar: language === 'en' ? 'رصيف مبتكر' : '',
        },
      };
      const alone = {
        ...sharedPlace,
        key: 'district:SYN-cloud',
        label_en: 'SYN-Cloud',
        label_ar: 'سحابة مبتكرة',
        place_kind: 'district',
        within: null,
      } as const;
      // Exercise the two consumers independently of the envelope reader.
      vi.spyOn(areas, 'postResolve').mockResolvedValueOnce({
        kind: 'envelope',
        envelope: {
          ...gazetteer,
          tool: 'resolve',
          engine: 'embedded',
          status: 'OK',
          payload: {
            candidates: [sharedPlace, chosen, alone],
            sources: gazetteer.payload.sources,
          },
        },
      });
      const input = inPicker
        ? picker().getByLabelText(text(language, 'draw.namedPlace'))
        : searchInput(bar, language);
      await act(async () => submit(input, typedName));
      const name = language === 'ar' ? listed.label_ar : listed.label_en;
      const line = language === 'ar' ? 'SYN-Quay' : 'رصيف مبتكر';
      const firstLine = language === 'ar' ? 'قوس مبتكر' : 'SYN-Arch';
      expect(entries()).toHaveLength(3);
      expect(
        entries()[1]!.querySelector('[data-part="place-line"]')?.textContent,
      ).toBe(line);
      const role = inPicker ? 'button' : 'option';
      const button = bar.getByRole(role, { name: name + ' ' + line });
      expect(button.dataset.candidate).toBe(chosen.key);
      expect(bar.getByRole(role, { name: name + ' ' + firstLine })).toBe(
        entries()[0],
      );
      const mark = button.querySelector('[data-part="place-line"] bdi');
      expect(mark?.getAttribute('lang')).toBe(language === 'ar' ? 'en' : 'ar');
      expect(mark?.getAttribute('dir')).toBe(language === 'ar' ? 'ltr' : 'rtl');
      expect(
        entries()[2]!.querySelector('[data-part="place-line"]'),
      ).toBeNull();
      expect(entries()[2]!.textContent).toBe(
        language === 'ar' ? alone.label_ar : alone.label_en,
      );
      if (!inPicker) {
        await act(async () => fireEvent.click(button));
        expect(cardName()?.textContent).toBe(name);
        expect(calls()).toContainEqual(
          areaRequest(chosen.key, firstReach.cutoff),
        );
        expect(getArea().choice?.centre).toEqual(MARK_SPOT);
        return;
      }
      fireEvent.click(button);
      expect(sizes().length).toBeGreaterThan(0);
      fireEvent.click(sizes()[0]!);
      await waitFor(() =>
        expect(getArea().presented?.outline).toEqual(outline),
      );
      expect(calls()).toContainEqual(areaRequest(chosen.key));
    },
  );
}
for (const language of languages) {
  it(`T7 searches invented names of one through four words and opens the result (${language})`, async () => {
    const { bar, calls } = await mount(
      'offline',
      language,
      results,
      undefined,
      found,
    );
    const input = searchInput(bar, language);
    const parts =
      language === 'en'
        ? ['SYN-Pale', 'Violet', 'Stone', 'Grove']
        : ['روضة', 'السحاب', 'البنفسجي', 'المخترعة'];
    for (let count = 1; count <= parts.length; count++) {
      const value = parts.slice(0, count).join(count % 2 ? ' ' : '  ');
      await act(async () => enter(input, value));
      expect(calls()).toHaveLength(count);
      expect(calls().at(-1)).toEqual(listRequest(value, language));
      expect(entries().map((entry) => entry.dataset.candidate)).toEqual(
        offered.map((entry) => entry.key),
      );
    }
    await act(async () => fireEvent.click(entries()[1]!));
    expect(cardName()?.textContent).toBe(pavilion.label_en);
    expect(
      calls().filter(([url]) => url.startsWith('/api/tools/')),
    ).toHaveLength(6);
    expect(
      calls()
        .slice(0, 4)
        .map(([path]) => path),
    ).toEqual([listPath, listPath, listPath, listPath]);
    expect(calls()[4]).toEqual(areaRequest(offered[1]!.key, firstReach.cutoff));
    expect(calls()[5]).toEqual(pointRequest);
  });
}

it('T10 drops a late address when a topic has replaced the search', async () => {
  const { promise, resolve } = Promise.withResolvers<Response>();
  const { bar, calls } = await mount(null, 'en', () => promise);
  await act(async () => submit(searchInput(bar)));
  await enterAddress(bar);
  await waitFor(() =>
    expect(calls().map(([url]) => url)).toEqual([listPath, path]),
  );
  fireEvent.click(document.querySelector('[data-topics]')!);
  fireEvent.click(document.querySelector('[data-topic="verdict"]')!);
  expect(document.querySelector('[data-sentence]')).not.toBeNull();
  await act(async () => resolve(results()));
  expect(bar.queryAllByText(addressText)).toHaveLength(0);
  expect(searchInput(bar)).toHaveProperty('value', query);
  expect(searchInput(bar)).toHaveProperty('readOnly', false);
});

it.each([1, 2])(
  'asks for confirmation before using a listed place (%s candidates)',
  async (count) => {
    const { bar } = await mount('offline', 'en', results, undefined, () =>
      Response.json({
        ...gazetteer,
        payload: { ...gazetteer.payload, candidates: offered.slice(0, count) },
      }),
    );
    await act(async () => enter(searchInput(bar), typedName));
    expect(entries()).toHaveLength(count);
    expect(document.querySelector('[data-place-confirm]')?.textContent).toBe(
      count === 1 ? 'Did you mean this?' : 'Which place do you mean?',
    );
    expect(sizes()).toHaveLength(0);
  },
);

it.each(['hit', 'miss', 'failure'] as const)(
  'discards a late address after a different draft (%s)',
  async (response) => {
    const pending = Promise.withResolvers<Response>();
    const { bar, calls } = await mount(null, 'en', () => pending.promise);
    const input = searchInput(bar);
    await act(async () => submit(input));
    await enterAddress(bar);
    await waitFor(() =>
      expect(calls().map(([url]) => url)).toEqual([listPath, path]),
    );
    fireEvent.change(input, { target: { value: 'SYN-New' } });
    await act(async () => {
      if (response === 'failure') pending.reject(new Error('unavailable'));
      else
        pending.resolve(
          response === 'hit' ? results() : new Response(null, { status: 404 }),
        );
    });
    expect(input).toHaveProperty('value', 'SYN-New');
    expect(bar.queryAllByText(addressText)).toHaveLength(0);
    expect(bar.queryByText(text('en', 'field.failed'))).toBeNull();
    expect(bar.queryByText(text('en', 'draw.noMatch'))).toBeNull();
    expect(bar.queryByText(text('en', 'atlas.list'))).toBeNull();
  },
);

for (const language of languages) {
  it(
    'T2 names a place search and keeps the list and plans on a miss ' +
      language,
    async () => {
      const { bar, calls } = await mount(null, language);
      const field = bar.getByRole('combobox');
      expect(
        bar.queryByRole('combobox', {
          name: text(language, 'opening.search'),
        }),
      ).toBe(field);
      expect(field.closest('form')?.querySelector('label')?.textContent).toBe(
        text(language, 'opening.search'),
      );
      expect(document.querySelector('.atlas-intro')?.textContent).toBe(
        language === 'en'
          ? 'Choose a ready question or find a place on the map.'
          : 'يمكن اختيار سؤال جاهز أو البحث عن مكان على الخريطة.',
      );
      await act(async () => submit(field));
      expect(bar.getByText(text(language, 'draw.noMatch'))).toBeTruthy();
      expect(
        bar.getByRole('button', { name: text(language, 'atlas.list') }),
      ).toBeTruthy();
      expect(document.querySelectorAll('button[data-question]')).toHaveLength(
        3,
      );
      expect(field).toHaveProperty('value', query);
      expect(document.activeElement).toBe(field);
      await enterAddress(bar, language);
      fireEvent.click(choices(bar));
      expect(renderer.flyTo).toHaveBeenCalledExactlyOnceWith({
        center: [hit.point.longitude, hit.point.latitude],
        animate: true,
      });
      const name = language === 'en' ? listed.label_en : listed.label_ar;
      await act(async () => enter(field, name));
      expect(
        bar.queryByRole('button', { name: addressLabel[language] }),
      ).not.toBeNull();
      expect(bar.queryAllByText(addressText)).toHaveLength(0);
      await act(async () => fireEvent.click(entries()[0]!));
      expect(cardName()?.textContent).toBe(name);
      expect(
        calls()
          .slice(0, 3)
          .map(([url]) => url),
      ).toEqual([listPath, path, listPath]);
      expect(calls().slice(3, 5)).toEqual([
        areaRequest(listed.key, firstReach.cutoff),
        pointRequest,
      ]);
    },
  );

  it('T3 limits each request to its own press ' + language, async () => {
    const { bar, transport } = await mount(null, language);
    const input = bar.getByRole('combobox');
    const before = browserState();
    const records = [
      vi.spyOn(history, 'pushState'),
      vi.spyOn(history, 'replaceState'),
      vi.spyOn(Storage.prototype, 'setItem'),
      ...(['debug', 'log', 'info', 'warn', 'error'] as const).map((level) =>
        vi.spyOn(console, level),
      ),
    ];
    const addressButton = () =>
      bar.queryByRole('button', { name: addressLabel[language] });
    const handoff = () =>
      bar.queryByRole('button', {
        name: text(language, 'opening.placeInstead'),
      });
    const check = (value: string) => {
      expect(browserState()).toEqual(before);
      for (const spy of records)
        expect(JSON.stringify(spy.mock.calls)).not.toContain(value);
      expect(input).toHaveProperty('value', value);
      expect(document.activeElement).toBe(input);
    };
    vi.useFakeTimers();
    try {
      for (const value of [
        'homes for sale',
        'بيع المنازل',
        'homes للبيع',
        'SYN one two three',
      ]) {
        transport.mockClear();
        await act(async () => enter(input, value));
        await act(async () => vi.advanceTimersByTimeAsync(3000));
        expect(transport.mock.calls, value).toEqual([
          listRequest(value, language),
        ]);
        expect(handoff()).toBeNull();
        expect(addressButton()).not.toBeNull();
        check(value);
      }
      await enterAddress(bar, language);
      expect(transport.mock.calls).toEqual([
        listRequest('SYN one two three', language),
        [
          path,
          {
            method: 'POST',
            headers: { 'content-type': 'application/json' },
            body: JSON.stringify(triple),
          },
        ],
      ]);
      expect(addressButton()).toBeNull();
      input.focus();
      check('SYN one two three');
      for (const value of [
        'SYN?Court',
        'ساحة؟مخترعة',
        'SYN one two three four',
        'How many new houses are for sale in this district',
        'كم عدد المنازل الجديدة المعروضة للبيع في هذا الحي اليوم',
      ]) {
        transport.mockClear();
        await act(async () => submit(input, value));
        expect(transport.mock.calls, value).toEqual([]);
        await act(async () => vi.advanceTimersByTimeAsync(3000));
        expect(transport.mock.calls, value).toEqual([]);
        expect(addressButton()).not.toBeNull();
        expect(handoff()).not.toBeNull();
        check(value);
        await act(async () => fireEvent.click(handoff()!));
        expect(transport.mock.calls).toEqual([listRequest(value, language)]);
        expect(addressButton()).not.toBeNull();
        expect(handoff()).toBeNull();
        check(value);
      }
    } finally {
      vi.useRealTimers();
    }
  });
}

for (const language of languages) {
  it(
    'T4 T8 offers every plan below a listed place after a hotel plan, Back keeps that place ' +
      language,
    async () => {
      const { bar } = await mount('offline', language);
      const get = (selector: string) =>
        document.querySelector<HTMLElement>(selector);
      fireEvent.click(get('button[data-question=hotel_season]')!);
      expect(get('[data-check]')?.dataset.check).toBe('atlas.check.hotels');
      fireEvent.click(get('[data-action=answer-back]')!);
      const name = language === 'en' ? listed.label_en : listed.label_ar;
      await act(async () => enter(bar.getByRole('combobox'), name));
      await act(async () => fireEvent.click(entries()[0]!));
      expect(cardName()?.textContent).toBe(name);
      expect(getArea().pointAreaId).toBe(firstId);
      const keys = ['electricity_growth', 'land_prices', 'hotel_season'];
      for (const key of keys) {
        expect(cardName()?.textContent).toBe(name);
        expect(get('[data-follow], .atlas-follow')).toBeNull();
        const nav = get('nav[aria-label="' + text(language, 'pick.ask') + '"]');
        expect(nav).not.toBeNull();
        expect(
          [...nav!.querySelectorAll('button')].map((b) => b.dataset.question),
        ).toEqual([
          ...new Set([
            ...keys.slice(0, keys.indexOf(key)).reverse(),
            'electricity_growth',
            'hotel_season',
            'land_prices',
            'places_nearby',
          ]),
        ]);
        // The general card questions have no business topic. The ready plans
        // still carry one, including after a miss below an accepted place.
        await act(async () =>
          enter(bar.getByRole('combobox'), 'SYN?Elsewhere'),
        );
        const plans = get(
          'nav[aria-label="' + text(language, 'opening.examples') + '"]',
        );
        expect(
          [...plans!.querySelectorAll('button')].map((b) => b.dataset.question),
        ).toEqual(['electricity_growth', 'hotel_season', 'land_prices']);
        fireEvent.click(plans!.querySelector('[data-question=' + key + ']')!);
        expect(get('[data-part=answer-page]')?.dataset.question).toBe(key);
        expect(getTurns().present?.asked.areaId).toBe(firstId);
        if (key !== 'hotel_season') {
          expect(get('[data-check]')?.dataset.check).toBe(
            key === 'land_prices' ? 'atlas.check.shop' : 'atlas.check.factory',
          );
          expect(get('[data-next=hotel_season]')).toBeNull();
        }
        expect(get('[data-follow], [data-part=answer-field]')).toBeNull();
        await act(async () =>
          fireEvent.click(
            get('[data-action=back-to-place],[data-action=answer-back]')!,
          ),
        );
        expect(getTurns().present).toBeNull();
        expect(getArea().pointAreaId).toBe(firstId);
      }
    },
  );
}

it.each(languages)(
  'T3 an address needs the current camera and has its own status (%s)',
  async (language) => {
    const camera = { flyTo: vi.fn() };
    const pending = Promise.withResolvers<Response>();
    const transport = vi.fn(() => pending.promise);
    vi.stubGlobal('fetch', transport);
    const listed = vi.fn(async () => null);
    const local = vi.fn(() => null);
    const search = (enabled: boolean) => (
      <AddressCameraContext.Provider value={enabled ? camera : null}>
        <AddressSearch language={language} local={local} listed={listed}>
          <button>{text(language, 'atlas.list')}</button>
        </AddressSearch>
      </AddressCameraContext.Provider>
    );
    const view = render(search(true));
    const input = screen.getByRole('searchbox');
    const addressButton = () =>
      screen.queryByRole('button', { name: addressLabel[language] });
    await act(async () => submit(input));
    expect(transport).not.toHaveBeenCalled();
    expect(addressButton()).not.toBeNull();
    view.rerender(search(false));
    expect(addressButton()).toBeNull();
    expect(screen.getByText(text(language, 'draw.noMatch'))).toBeTruthy();
    expect(transport).not.toHaveBeenCalled();
    view.rerender(search(true));
    await act(async () => submit(input));
    await enterAddress(within(view.container), language);
    expect(view.container.querySelector('[data-searching]')?.textContent).toBe(
      text(language, 'atlas.addressSearching'),
    );
    expect(transport).toHaveBeenCalledOnce();
    await act(async () => pending.resolve(results()));
    expect(view.container.querySelector('[data-searching]')).toBeNull();
    local.mockClear();
    listed.mockClear();
    enter(input, 'SYN?Court');
    await act(async () =>
      fireEvent.click(
        screen.getByRole('button', {
          name: text(language, 'opening.placeInstead'),
        }),
      ),
    );
    expect(local).toHaveBeenCalledOnce();
    expect(listed).toHaveBeenCalledExactlyOnceWith('SYN?Court');
    expect(transport).toHaveBeenCalledOnce();
  },
);

it.each(languages)(
  'T3 no fallback to addresses when the opening has no list (%s)',
  async (language) => {
    const transport = vi.fn(async () => results());
    vi.stubGlobal('fetch', transport);
    render(
      <AddressCameraContext.Provider value={{ flyTo: vi.fn() }}>
        <AddressSearch language={language} local={() => null}>
          <button>{text(language, 'atlas.list')}</button>
        </AddressSearch>
      </AddressCameraContext.Provider>,
    );
    const input = screen.getByRole('searchbox');
    await act(async () => submit(input));
    expect(transport).not.toHaveBeenCalled();
    expect(
      screen.queryByText(text(language, 'draw.noMatch'))?.getAttribute('role'),
    ).toBe('status');
    expect(screen.queryByText(addressLabel[language])).not.toBeNull();
  },
);
