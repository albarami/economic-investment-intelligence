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
import { MountedPublicShell } from '../../src/app/MountedPublicShell';
import { AddressCameraContext } from '../../src/controls/AddressSearch';
import { text, type Language } from '../../src/i18n';
import { PublicOpening } from '../../src/journeys/PublicOpening';
import type { OpeningView } from '../../src/stage/layers/opening';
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
    },
  };
});
vi.mock('@deck.gl/maplibre', async () => {
  const { overlayDouble } = await import('../fixtures/renderer-doubles');
  return overlayDouble(renderer);
});

const query = 'SYN-query';
const hit = {
  label: 'SYN-Citrine 714',
  point: { longitude: 51.23467, latitude: 25.87654 },
};
const other = {
  label: 'SYN-Willow',
  point: { longitude: 51.56789, latitude: 25.32109 },
};
const results = () => Response.json({ results: [other, hit] });
const liveLabel = { en: 'Search live addresses', ar: 'بحث مباشر عن عنوان' };
const path = '/api/address-search';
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
        source: 'gazetteer',
        match: 'exact',
        source_id: 'src-invented',
      },
    ],
    sources: [
      {
        sourceId: 'src-invented',
        kind: 'public_dataset',
        inputClass: 'public',
        publisher: 'INVENTED-publisher',
        datasetOrPage: 'INVENTED-dataset',
        licenceOrTerms: 'INVENTED-licence',
        licenceBasis: 'dataset',
        termsWords: 'INVENTED terms',
        termsReadOn: '2026-04-05',
        retrievalDate: '2026-01-02',
        sha256: 'ab'.repeat(32),
      },
    ],
  },
};

afterEach(() => {
  cleanup();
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
) {
  history.replaceState({ kept: 'SYN-state' }, '', '/?lang=' + language);
  vi.spyOn(PMTiles.prototype, 'getHeader').mockResolvedValue({
    minLon: 50,
    maxLon: 52,
    minLat: 24,
    maxLat: 26,
  } as Header);
  const transport = vi.fn(async (url: string, init?: RequestInit) => {
    if (url === '/api/map-modes')
      return Response.json({
        open: { available: true, reason: null },
        satellite: { available: reason === null, reason },
        photoreal: { available: false, reason: 'no_key', meter: null },
      });
    if (url === path && init?.method === 'POST') return reply();
    if (url === '/api/tools/resolve') return Response.json(gazetteer);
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

function picker() {
  return within(document.querySelector<HTMLElement>('[data-picker="place"]')!);
}

function openLive(controls: Controls, language: Language = 'en') {
  const field = controls.queryByRole('searchbox');
  if (field) {
    expect(
      controls.getByRole('searchbox', {
        name: text(language, 'opening.search'),
      }),
    ).toBe(field);
    expect(field.getAttribute('dir')).toBe('auto');
    expect(field.getAttribute('autocomplete')).toBe('off');
    return field;
  }
  const toggle = controls.queryByRole('button', { name: liveLabel[language] });
  expect(
    toggle,
    'the mounted control offers live address search',
  ).not.toBeNull();
  fireEvent.click(toggle!);
  const input = controls.getByRole('searchbox', { name: liveLabel[language] });
  expect(input.getAttribute('dir')).toBe('auto');
  expect(input.getAttribute('autocomplete')).toBe('off');
  return input;
}

function submit(input: HTMLElement, value = query) {
  fireEvent.change(input, { target: { value } });
  fireEvent.click(
    input.closest('form')!.querySelector('button[type="submit"]')!,
  );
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
  ['ask bar without an imagery tile address', 'ar', 'no_address'],
] as const)(
  '%s sends only the query body and flies without storing a hit (%s)',
  async (surface, language, reason) => {
    const { bar, calls } = await mount(reason, language);
    const inPicker = surface === 'place picker';
    if (inPicker)
      fireEvent.click(
        screen.getByRole('button', {
          name: text(language, 'opening.ask.site'),
        }),
      );
    const controls = inPicker ? picker() : bar;
    const before = browserState();
    const writes = vi.spyOn(Storage.prototype, 'setItem');
    const input = openLive(controls, language);
    if (inPicker) {
      const activity = document.querySelector<HTMLElement>(
        '[data-picker="activity"]',
      )!;
      expect(within(activity).queryByText(liveLabel[language])).toBeNull();
      fireEvent.click(
        bar.getByRole('button', { name: text(language, 'motion.pause') }),
      );
    }
    submit(input);
    const choice = await controls.findByRole('button', { name: hit.label });
    expect(
      choice.querySelector('[data-fact-chip="reference"]')?.textContent,
    ).toBe(hit.label);
    expect(controls.getByRole('button', { name: other.label })).toBeTruthy();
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
    expect(controls.queryByText(hit.label)).toBeNull();
    expect(browserState()).toEqual(before);
    expect(openLive(controls, language)).toHaveProperty('value', '');
    expect(controls.queryByText(hit.label)).toBeNull();
    expect(browserState()).toEqual(before);
    expect(writes).not.toHaveBeenCalled();
    expect(calls()).toEqual([
      [
        path,
        {
          method: 'POST',
          headers: { 'content-type': 'application/json' },
          body: JSON.stringify({ text: query, lang: language }),
        },
      ],
    ]);
  },
);

it.each(['no_key', 'offline', 'network', 'unknown'])(
  '%s leaves only the gazetteer in the ask bar and picker',
  async (reason) => {
    const { bar, calls } = await mount(reason);
    expect(bar.queryByRole('button', { name: liveLabel.en })).toBeNull();
    submit(openLive(bar));
    const local = bar.queryByRole('button', {
      name: text('en', 'draw.gazetteerOnly'),
    });
    expect(local, 'the ask bar offers the offline place list').not.toBeNull();
    fireEvent.click(local!);
    expect(screen.queryByRole('button', { name: liveLabel.en })).toBeNull();
    expect(screen.queryByRole('searchbox')).toBeNull();
    expect(picker().getByText(text('en', 'draw.gazetteerOnly'))).toBeTruthy();
    const field = picker().getByLabelText(text('en', 'draw.namedPlace'));
    expect(document.activeElement).toBe(field);
    submit(field, 'SYN-Grove');
    fireEvent.click(await picker().findByRole('button', { name: 'SYN-Grove' }));
    expect(screen.getByText('SYN-Grove')).toBeTruthy();
    expect(calls()).toEqual([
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
  expect(bar.queryByRole('button', { name: liveLabel.en })).toBeNull();
  submit(openLive(bar));
  expect(bar.queryByText(text('en', 'draw.gazetteerOnly'))).not.toBeNull();
  expect(calls()).toEqual([]);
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
  'closes %s to the gazetteer without upstream text',
  async (_, reply) => {
    const { bar, calls } = await mount(null, 'en', reply);
    const input = openLive(bar);
    await act(async () => submit(input));
    expect(bar.getByText(text('en', 'draw.noMatch')).getAttribute('role')).toBe(
      'status',
    );
    expect(bar.getByText(text('en', 'draw.noMatch')).textContent).toBe(
      text('en', 'draw.noMatch'),
    );
    expect(document.body.textContent).not.toContain('SYN-private');
    expect(bar.queryByText(hit.label)).toBeNull();
    expect(bar.queryByRole('searchbox')).toBe(input);
    expect(input).toHaveProperty('value', query);
    fireEvent.click(
      bar.getByRole('button', { name: text('en', 'draw.gazetteerOnly') }),
    );
    expect(document.activeElement).toBe(
      picker().getByLabelText(text('en', 'draw.namedPlace')),
    );
    expect(calls().map(([url]) => url)).toEqual([path]);
    expect(renderer.flyTo).not.toHaveBeenCalled();
  },
);

it('keeps a picker miss separate from the named-place request', async () => {
  const { bar, calls } = await mount(
    null,
    'en',
    () => new Response('SYN-private', { status: 404 }),
  );
  fireEvent.click(
    screen.getByRole('button', {
      name: 'What is around a place I have in mind?',
    }),
  );
  submit(openLive(picker()));
  expect((await picker().findByRole('status')).textContent).toBe(
    text('en', 'draw.noMatch'),
  );
  expect(picker().queryByText('SYN-private')).toBeNull();
  expect(picker().queryByRole('searchbox')).toBeNull();
  expect(picker().getByText(text('en', 'draw.gazetteerOnly'))).toBeTruthy();
  const field = picker().getByLabelText(text('en', 'draw.namedPlace'));
  expect(field).toHaveProperty('value', '');
  expect(calls().map(([url]) => url)).toEqual([path]);
  submit(field, 'SYN-Grove');
  await picker().findByText('SYN-Grove');
  expect(calls().map(([url]) => url)).toEqual([path, '/api/tools/resolve']);
  expect(bar.queryByRole('searchbox')).toBeNull();
});

it('removes hits when edited and when the containing picker closes', async () => {
  await mount();
  fireEvent.click(
    screen.getByRole('button', {
      name: 'What is around a place I have in mind?',
    }),
  );
  const input = openLive(picker());
  submit(input);
  await picker().findByText(hit.label);
  fireEvent.change(input, { target: { value: 'SYN-replacement' } });
  expect(picker().queryByText(hit.label)).toBeNull();
  submit(input);
  await picker().findByText(hit.label);
  const details = input.closest('details')!;
  details.open = false;
  await waitFor(() => expect(picker().queryByText(hit.label)).toBeNull());
});

it('drops an outstanding search on close and clears the ask bar on reset', async () => {
  let complete!: (response: Response) => void;
  const pending = new Promise<Response>((resolve) => {
    complete = resolve;
  });
  const { bar, calls } = await mount(null, 'en', async () =>
    (await pending).clone(),
  );
  const input = openLive(bar);
  const find = bar.getByRole('button', { name: 'Find' });
  fireEvent.change(input, { target: { value: '   ' } });
  expect(find).toHaveProperty('disabled', true);
  submit(input);
  expect(find).toHaveProperty('disabled', true);
  expect(input).toHaveProperty('readOnly', true);
  fireEvent.keyDown(input, { key: 'Escape' });
  expect(bar.getByRole('searchbox')).toHaveProperty('value', '');
  const next = openLive(bar);
  await act(async () => complete(results()));
  expect(bar.queryByText(hit.label)).toBeNull();
  submit(next);
  await bar.findByText(hit.label);
  fireEvent.click(
    screen.getByRole('button', { name: text('en', 'opening.reset') }),
  );
  expect(screen.queryByText(hit.label)).toBeNull();
  expect(calls()).toHaveLength(2);
});

// S3-T10: the opening keeps its field after a miss. A miss comes three ways.
const languages = ['en', 'ar'] as const;
const ways = [
  ['no address service', 'offline', results, 0],
  [
    'an answer with nothing usable',
    null,
    () => Response.json({ results: [{ label: 'SYN-private' }] }),
    1,
  ],
  ['a failed service', null, () => Promise.reject(new Error('SYN-private')), 1],
] as const;
const misses = languages.flatMap((language) =>
  ways.map(([way, ...rest]) => [way, language, ...rest] as const),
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
  async (_, language, reason, reply, sent) => {
    const { bar, calls } = await mount(reason, language, reply);
    const before = browserState();
    const writes = vi.spyOn(Storage.prototype, 'setItem');
    const logs = (['debug', 'log', 'info', 'warn', 'error'] as const).map(
      (level) => vi.spyOn(console, level),
    );
    const input = openLive(bar, language);
    await act(async () => enter(input));
    expect(bar.queryByRole('searchbox'), 'the field stays').toBe(input);
    expect(input).toHaveProperty('value', query);
    const sentence = input.closest('form')!.nextElementSibling;
    expect(sentence?.getAttribute('role')).toBe('status');
    expect(sentence?.textContent).toBe(text(language, 'draw.noMatch'));
    expect(sentence?.nextElementSibling).toBe(
      bar.getByRole('button', { name: text(language, 'draw.gazetteerOnly') }),
    );
    expect(document.body.textContent).not.toContain('SYN-private');
    expect(calls()).toEqual(
      Array(sent).fill([
        path,
        {
          method: 'POST',
          headers: { 'content-type': 'application/json' },
          body: JSON.stringify({ text: query, lang: language }),
        },
      ]),
    );
    expect(browserState()).toEqual(before);
    expect(writes).not.toHaveBeenCalled();
    expect(
      logs.flatMap((spy) => spy.mock.calls.flat().map(String)).join('\n'),
    ).not.toContain(query);
  },
);

it.each(
  misses.flatMap(([way, language, reason, reply]) =>
    (['Enter', 'Find'] as const).map(
      (press) => [press, way, language, reason, reply] as const,
    ),
  ),
)(
  'leaves the focus in the opening field when %s meets %s (%s)',
  async (press, _, language, reason, reply) => {
    const { bar } = await mount(reason, language, reply);
    const input = openLive(bar, language);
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
    expect(bar.queryByText(text(language, 'draw.noMatch'))).not.toBeNull();
    expect(document.activeElement).toBe(input);
  },
);

it.each(languages)(
  'takes the sentence and the place list away when the text changes, and Escape clears the field (%s)',
  async (language) => {
    const { bar } = await mount('offline', language);
    const input = openLive(bar, language);
    const noMatch = text(language, 'draw.noMatch');
    const list = { name: text(language, 'draw.gazetteerOnly') };
    await act(async () => enter(input));
    expect(bar.queryByText(noMatch)).not.toBeNull();
    fireEvent.change(input, { target: { value: 'SYN-other' } });
    expect(bar.queryByText(noMatch), 'the sentence goes').toBeNull();
    expect(bar.queryByRole('button', list)).toBeNull();
    expect(bar.queryByRole('searchbox')).toBe(input);
    expect(input).toHaveProperty('value', 'SYN-other');
    await act(async () => enter(input, 'SYN-other'));
    expect(bar.queryByText(noMatch)).not.toBeNull();
    fireEvent.keyDown(input, { key: 'Escape' });
    const cleared = bar.getByRole('searchbox');
    expect(cleared).toHaveProperty('value', '');
    expect(document.activeElement).toBe(cleared);
    expect(bar.queryByText(noMatch)).toBeNull();
    expect(bar.queryByRole('button', list)).toBeNull();
  },
);

it.each(languages)(
  'shows the hit of a drawn name on the next search, with no further request (%s)',
  async (language) => {
    const transport = vi.fn(async () => Response.json({ results: [] }));
    vi.stubGlobal('fetch', transport);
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
          onStart={vi.fn()}
          onGuided={vi.fn()}
          onGazetteer={vi.fn()}
        />
      </AddressCameraContext.Provider>,
    );
    const bar = within(container);
    const input = openLive(bar, language);
    await act(async () => enter(input));
    expect(bar.queryByText(text(language, 'draw.noMatch'))).not.toBeNull();
    enter(input, 'yN-hArB');
    expect(
      [...container.querySelectorAll('[data-local-hit]')].map(
        (found) => found.textContent,
      ),
    ).toEqual([drawnName]);
    expect(bar.queryByText(text(language, 'draw.noMatch'))).toBeNull();
    expect(bar.queryByRole('searchbox')).toBe(input);
    expect(transport.mock.calls).toEqual([
      [
        path,
        {
          method: 'POST',
          headers: { 'content-type': 'application/json' },
          body: JSON.stringify({ text: query, lang: language }),
        },
      ],
    ]);
  },
);

it.each(languages)(
  'closes a miss in the top bar of the area page to the gazetteer, without its field (%s)',
  async (language) => {
    const { calls } = await mount(null, language, () =>
      Response.json({ results: [] }),
    );
    fireEvent.click(
      screen.getByRole('button', { name: text(language, 'opening.ask.site') }),
    );
    const top = within(
      document.querySelector<HTMLElement>('[data-part="ask-bar"]')!,
    );
    const input = openLive(top, language);
    const find = input
      .closest('form')!
      .querySelector<HTMLElement>('button[type="submit"]')!;
    fireEvent.change(input, { target: { value: query } });
    // A pointer press leaves the field, and a field that goes gets no focus.
    find.focus();
    expect(document.activeElement, 'the press leaves the field').toBe(find);
    const refocused = vi.fn();
    input.addEventListener('focus', refocused);
    await act(async () => {
      fireEvent.click(find);
    });
    expect(top.getByRole('status').textContent).toBe(
      text(language, 'draw.noMatch'),
    );
    expect(top.queryByRole('searchbox'), 'the field goes').toBeNull();
    expect(refocused, 'no focus for a field that goes').not.toHaveBeenCalled();
    expect(
      top.queryByRole('button', { name: text(language, 'draw.gazetteerOnly') }),
    ).not.toBeNull();
    expect(calls().map(([url]) => url)).toEqual([path]);
  },
);
