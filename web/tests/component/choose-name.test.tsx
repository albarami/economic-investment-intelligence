// @vitest-environment jsdom
import {
  act,
  cleanup,
  fireEvent,
  isInaccessible,
  render,
  screen,
  within,
} from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { text, type Language } from '../../src/i18n';
import { startOver } from '../../src/journeys/answer/turns';
import { fold } from '../../src/journeys/fold';
import { PublicOpening } from '../../src/journeys/PublicOpening';
import type { OpeningView } from '../../src/stage/layers/opening';
import { resetArea } from '../../src/state/area-actions';
import { getArea } from '../../src/state/store';
import { plain } from '../fixtures/layers';
import { map, mapBoot } from '../fixtures/pressed-map';
import {
  card,
  flush,
  MARK_NAME,
  MARK_NAME_AR,
  mountPage,
  press,
} from '../fixtures/pressed-page';
import {
  areaIdOf,
  credit,
  MARK_SPOT,
  PLACE_KEY,
  placeService,
  RELEASE,
} from '../fixtures/pressed-place';

vi.mock(
  '../../src/api/public-layer',
  async () => (await import('../fixtures/pressed-map')).publicLayer,
);
vi.mock(
  '../../src/stage/layers/overlay',
  async () => (await import('../fixtures/pressed-map')).overlay,
);
vi.mock(
  '../../src/stage/map-boot',
  async () => (await import('../fixtures/pressed-map')).mapBoot,
);

const languages = ['en', 'ar'] as const;
const drawn = { en: MARK_NAME, ar: MARK_NAME_AR };
const listed = { en: 'INVENTED-Orchid', ar: 'حي السحلب المخترع' };
const typed = { en: 'SYN-orch', ar: 'سحلب خاص' };

beforeEach(() => {
  vi.useFakeTimers();
});
afterEach(() => {
  cleanup();
  act(() => {
    startOver();
    resetArea();
  });
  map.forget();
  vi.restoreAllMocks();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  history.replaceState(null, '', '/');
});

function input() {
  const field = document.querySelector<HTMLInputElement>(
    '.public-opening input[type=search]',
  )!;
  field.focus();
  return field;
}
function typeInto(field: HTMLInputElement, value: string) {
  fireEvent.change(field, { target: { value } });
}
function key(field: HTMLInputElement, value: string) {
  return fireEvent.keyDown(field, { key: value });
}
function options() {
  return screen.queryAllByRole('option').map((row) => row.textContent);
}

type Names = { en: string; ar: string };
function opening(centres: Names[], stations: Names[] = []) {
  function group(names: Names[], key: string) {
    return names.map(({ en, ar }, index) => ({
      key,
      feature: {
        feature_id: key + index,
        name_segments: [plain(en)],
        name_ar: [plain(ar)],
      },
    }));
  }
  return {
    points: [
      ...group(centres, 'health_centres'),
      ...group(stations, 'rail_plan'),
    ],
    missing: [],
    select: vi.fn(),
  } as unknown as OpeningView;
}
function search(view: OpeningView, language: Language) {
  return (
    <PublicOpening
      language={language}
      opening={view}
      onOpen={vi.fn()}
      onClose={vi.fn()}
      onAsk={vi.fn()}
      onStart={vi.fn()}
      onGuided={vi.fn()}
      onGazetteer={vi.fn()}
      onPlace={vi.fn()}
    />
  );
}

it.each(languages)(
  'T1 %s offers only matching drawn names in their groups from the second letter',
  (language) => {
    const request = vi.fn(async () => new Response(null, { status: 404 }));
    vi.stubGlobal('fetch', request);
    const name = { en: 'SYN-Zahra', ar: 'زَهْرَة الأمل' };
    const question = { en: 'SYN-Rose?', ar: 'وردة؟' };
    const long = {
      en: 'SYN name with four more words',
      ar: 'نص طويل جدا من خمس كلمات',
    };
    const sharp = { en: 'SYN-Straße', ar: 'حقل' };
    render(search(opening([name, question, long, sharp], [name]), language));
    const field = input();
    for (const part of ['zAhRa', 'زهره', 'الأمل', 'الامـل']) {
      for (let end = 1; end <= part.length; end++) {
        const query = part.slice(0, end);
        typeInto(field, query);
        expect(request).not.toHaveBeenCalled();
        if (fold(query).length < 2) {
          expect(screen.queryByRole('listbox')).toBeNull();
          continue;
        }
        const list = screen.queryByRole('listbox');
        expect(list, query).not.toBeNull();
        for (const group of ['opening.health', 'opening.station'] as const) {
          const row = within(list!).getByRole('group', {
            name: text(language, group),
          });
          expect(within(row).getByRole('option').textContent).toBe(
            name[language],
          );
        }
      }
    }
    for (const value of [
      'زَ',
      'زـ',
      'ß',
      'unknown',
      '',
      'زه؟',
      'za?',
      question.en,
      question.ar,
      long.en,
      long.ar,
      'words that form a question',
    ]) {
      typeInto(field, value);
      expect(screen.queryByRole('listbox')).toBeNull();
      expect(screen.queryByText(text(language, 'draw.noMatch'))).toBeNull();
      expect(document.querySelector('.name-search [role=status]')).toBeNull();
    }
    expect(request).not.toHaveBeenCalled();
    for (const exact of [question, long]) {
      typeInto(field, exact[language]);
      enter(field);
      expect(options()).toEqual([exact[language]]);
    }
    expect(request).not.toHaveBeenCalled();
  },
);

it('T2 generated bilingual matches keep point order and tell when any are omitted', () => {
  const view = render(search(opening([]), 'en'));
  // Cross the exact boundary in each language, with non-matches interleaved.
  for (const count of [1, 0, 8, 9, 7, 13, 2, 5]) {
    const names = Array.from({ length: count * 2 }, (_, index) => ({
      en:
        (index % 2 ? 'SYN-WaVe ' : 'SYN-Plain ') +
        String.fromCharCode(65 + index),
      ar:
        (index % 2 ? 'مَدْرَسَة ' : 'بستان ') +
        String.fromCharCode(0x621 + index),
    }));
    for (const language of languages) {
      view.rerender(search(opening(names), language));
      const field = input();
      for (const query of ['av', 'مدرسه', 'SYN', 'تان', 'none']) {
        typeInto(field, query);
        const matches = names.filter(({ en, ar }) =>
          [en, ar].some((word) => fold(word).includes(fold(query))),
        );
        expect(options()).toEqual(
          matches.slice(0, 8).map((name) => name[language]),
        );
        const more = document.querySelector('[data-more-names]');
        expect(!!more).toBe(matches.length > 8);
        if (more) {
          expect(more.textContent).toBe(text(language, 'atlas.moreNames'));
          expect(more.textContent).not.toMatch(/\p{N}/u);
        }
      }
    }
  }
});

function enter(field: HTMLInputElement) {
  if (key(field, 'Enter')) fireEvent.submit(field.form!);
}
function active(field: HTMLInputElement) {
  expect(document.activeElement).toBe(field);
  const id = field.getAttribute('aria-activedescendant');
  const current = id ? document.getElementById(id) : null;
  expect(screen.queryAllByRole('option', { selected: true })).toEqual(
    current ? [current] : [],
  );
  return current?.textContent;
}
it.each(languages)(
  'T3 %s walks both ways, composes, dismisses, submits and chooses',
  async (language) => {
    const { root, service } = await mountPage({ language });
    const field = input();
    expect(
      screen.queryByRole('combobox', {
        name: text(language, 'opening.search'),
      }),
    ).toBe(field);
    expect(field.getAttribute('aria-expanded')).toBe('false');
    expect(field.getAttribute('aria-autocomplete')).toBe('list');
    typeInto(field, 'unknown');
    expect(key(field, 'ArrowDown')).toBe(true);
    expect(screen.queryByRole('listbox')).toBeNull();
    typeInto(field, 'inv');
    expect(field.getAttribute('aria-expanded')).toBe('true');
    expect(field.getAttribute('aria-controls')).toBe(
      screen.getByRole('listbox').id,
    );
    expect(active(field)).toBeUndefined();
    const station = language === 'en' ? 'INVENTED-Halt' : 'موقف مخترع';
    for (const direction of ['ArrowDown', 'ArrowUp']) {
      const sequence = [drawn[language], station];
      if (direction === 'ArrowUp') sequence.reverse();
      for (const name of [...sequence, undefined]) {
        key(field, direction);
        expect(active(field)).toBe(name);
      }
    }
    key(field, 'ArrowDown');
    expect(fireEvent.keyDown(field, { key: 'Enter', isComposing: true })).toBe(
      false,
    );
    expect(field.value).toBe('inv');
    expect(fireEvent.keyDown(field, { key: 'Enter', keyCode: 229 })).toBe(
      false,
    );
    expect(field.value).toBe('inv');
    fireEvent.compositionStart(field);
    key(field, 'ArrowDown');
    expect(active(field)).toBe(drawn[language]);
    expect(key(field, 'Enter')).toBe(false);
    expect(field.value).toBe('inv');
    fireEvent.submit(field.form!);
    expect(fireEvent.keyDown(field, { key: 'Enter', isComposing: true })).toBe(
      false,
    );
    fireEvent.compositionEnd(field);
    await flush();
    expect(service.posted).toEqual([]);
    expect(card(root)).toBeNull();
    key(field, 'Escape');
    expect(field.value).toBe('inv');
    expect(field.getAttribute('aria-expanded')).toBe('false');
    expect(field.hasAttribute('aria-activedescendant')).toBe(false);
    expect(screen.queryByRole('listbox')).toBeNull();
    key(field, 'Escape');
    expect(field.value).toBe('');
    typeInto(field, 'zuh');
    enter(field);
    expect(options()).toEqual([drawn[language]]);
    expect(service.posted).toEqual([]);
    key(field, 'ArrowDown');
    enter(field);
    await flush();
    expect(card(root)?.querySelector('h1 bdi')?.textContent).toBe(
      drawn[language],
    );
    expect(field.value).toBe('');
    expect(document.activeElement).toBe(card(root)?.querySelector('h1'));
  },
);

it('T4 shows just the active mark and its credit, moves only for a hidden mark and leaves the camera on close', async () => {
  const handle = mapBoot.startMap();
  vi.spyOn(mapBoot, 'startMap').mockReturnValue(handle);
  const { root } = await mountPage();
  const request = vi.spyOn(globalThis, 'fetch');
  let covered = false;
  let frame = new DOMRect(0, 0, 260, 260);
  const bounds = HTMLElement.prototype.getBoundingClientRect;
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockImplementation(
    function (this: HTMLElement) {
      if (this.classList.contains('opening-marks')) return frame;
      if (covered && this.classList.contains('answer-sheet'))
        return new DOMRect(100, 100, 140, 140);
      return bounds.call(this);
    },
  );
  const field = input();
  typeInto(field, 'inv');
  const check = (kind?: string) => {
    expect(
      [...root.querySelectorAll<HTMLElement>('[data-mark]')].map(
        (mark) => mark.dataset.mark,
      ),
    ).toEqual(kind ? [kind] : []);
    expect(
      [
        ...root.querySelectorAll<HTMLElement>('.stage-credits [data-source]'),
      ].map((credit) => credit.dataset.source),
    ).toEqual(kind ? [kind] : []);
    expect(card(root)).toBeNull();
    expect(root.querySelector('.opening-feature')).toBeNull();
    expect(request).not.toHaveBeenCalled();
  };
  check();
  key(field, 'ArrowDown');
  check('health_centres');
  expect(handle.camera).not.toHaveBeenCalled();
  fireEvent.pointerMove(screen.getAllByRole('option')[1]!);
  expect(active(field)).toBe('INVENTED-Halt');
  check('rail_plan');
  expect(handle.camera).toHaveBeenCalledExactlyOnceWith({
    longitude: 0.9,
    latitude: 0.9,
  });
  key(field, 'Escape');
  check();
  expect(handle.camera).toHaveBeenCalledTimes(1);
  // The clipped part of a wide map and the sheet both hide a point inside the frame.
  vi.stubGlobal('innerWidth', 110);
  key(field, 'ArrowDown');
  expect(handle.camera).toHaveBeenCalledTimes(2);
  key(field, 'ArrowUp');
  vi.stubGlobal('innerWidth', 320);
  vi.stubGlobal('innerHeight', 180);
  key(field, 'ArrowDown');
  expect(handle.camera).toHaveBeenCalledTimes(3);
  key(field, 'ArrowUp');
  vi.stubGlobal('innerHeight', 320);
  frame = new DOMRect(-150, 0, 260, 260);
  key(field, 'ArrowDown');
  expect(handle.camera).toHaveBeenCalledTimes(4);
  key(field, 'ArrowUp');
  frame = new DOMRect(0, -210, 260, 260);
  key(field, 'ArrowDown');
  expect(handle.camera).toHaveBeenCalledTimes(5);
  key(field, 'ArrowUp');
  frame = new DOMRect(0, 0, 260, 260);
  covered = true;
  key(field, 'ArrowDown');
  expect(handle.camera).toHaveBeenCalledTimes(6);
  covered = false;
  key(field, 'ArrowUp');
  check();
  key(field, 'ArrowDown');
  check('health_centres');
  typeInto(field, 'xxx');
  check();
  typeInto(field, 'inv');
  key(field, 'ArrowDown');
  check('health_centres');
  fireEvent.blur(field, {
    relatedTarget: root.querySelector('.opening-camera button'),
  });
  check();
  expect(screen.queryByRole('listbox')).toBeNull();
});

const first = { mode: 'distance', cutoff: 500 };
const resolvePath = '/api/tools/resolve';
const make = '/api/tools/make_area';
function listedReply() {
  const source = credit('names');
  return Response.json({
    tool: 'resolve',
    status: 'OK',
    call_id: 'INVENTED-call',
    engine: 'embedded',
    release_id: RELEASE,
    facts: [],
    blocks: [],
    caveat_keys: [],
    payload: {
      candidates: [
        {
          kind: 'place',
          key: PLACE_KEY,
          label_en: listed.en,
          label_ar: listed.ar,
          place_kind: 'district',
          within: null,
          source: 'gazetteer',
          match: 'exact',
          source_id: source.sourceId,
        },
      ],
      sources: [source],
    },
  });
}
async function page(language: Language, refused = false) {
  const view = await mountPage({
    language,
    service: placeService(refused ? { empty: [MARK_SPOT] } : {}),
  });
  const send = view.service.fetchLike;
  vi.spyOn(view.service, 'fetchLike').mockImplementation((url, init) =>
    url === resolvePath ? Promise.resolve(listedReply()) : send(url, init),
  );
  const request = vi.spyOn(globalThis, 'fetch');
  return { ...view, request, field: input() };
}
async function selectName(
  field: HTMLInputElement,
  language: Language,
  source: 'drawn' | 'listed',
) {
  typeInto(field, source === 'listed' ? typed[language] : 'Zuhra');
  enter(field);
  await flush();
  const option = document.querySelector(
    source === 'listed' ? '[data-candidate]' : '[data-local-hit]',
  );
  expect(option?.textContent).toBe(
    source === 'listed' ? listed[language] : drawn[language],
  );
  await press(option);
}

for (const source of ['drawn', 'listed'] as const) {
  it.each(languages)(
    'T5 %s chooses the ' +
      source +
      ' name and offers the other without leaving it',
    async (language) => {
      const { root, service, field } = await page(language);
      const byKey = source === 'listed';
      await selectName(field, language, source);
      expect(service.posted).toEqual([
        {
          path: make,
          body: { ...first, ...(byKey ? { place_key: PLACE_KEY } : MARK_SPOT) },
        },
        {
          path: '/api/tools/point_context',
          body: { area_id: areaIdOf(MARK_SPOT, first) },
        },
      ]);
      expect(field.value).toBe('');
      expect(card(root)?.dataset.phase).toBe('accepted');
      expect(card(root)?.querySelector('h1 bdi')?.textContent).toBe(
        (byKey ? listed : drawn)[language],
      );
      expect(document.activeElement).toBe(card(root)?.querySelector('h1'));
      expect(
        root.querySelector('.opening-feature,[data-scene="area"]'),
      ).toBeNull();
      const accepted = getArea().choice;
      const draft = input();
      typeInto(draft, 'inv');
      key(draft, 'ArrowDown');
      key(draft, 'Escape');
      expect(draft.value).toBe('inv');
      key(draft, 'Escape');
      expect(draft.value).toBe('');
      expect(getArea().choice?.phase).toBe('accepted');
      await selectName(input(), language, byKey ? 'drawn' : 'listed');
      expect(getArea().choice).toBe(accepted);
      expect(getArea().second?.origin).toEqual(
        byKey
          ? { kind: 'pin', pin: MARK_SPOT }
          : { kind: 'key', placeKey: PLACE_KEY },
      );
      expect(
        root
          .querySelector('[data-part="second-place"]')
          ?.getAttribute('data-phase'),
      ).toBe('offered');
      expect(root.querySelector('.place-second h2 bdi')?.textContent).toBe(
        (byKey ? drawn : listed)[language],
      );
      expect(document.activeElement).toBe(
        root.querySelector('[data-action="second-compare"]'),
      );
      expect(service.posted).toHaveLength(2);
      expect(field.value).toBe('');
    },
  );
}
it('T5 a refused reviewed key gives the present sentence without a pin', async () => {
  const { root, service, field } = await page('en', true);
  await selectName(field, 'en', 'listed');
  expect(
    card(root)?.querySelector('[data-part="place-status"]')?.textContent,
  ).toBe(text('en', 'pick.noData'));
  expect(service.posted).toEqual([
    { path: make, body: { ...first, place_key: PLACE_KEY } },
  ]);
  expect(root.querySelector('[data-part="pin"]')).toBeNull();
});

it.each(languages)(
  'T6 %s keeps the entire walk out of history, storage, errors and console',
  async (language) => {
    const { root, request, field } = await page(language);
    const state = () => [
      location.href,
      history.length,
      history.state,
      { ...localStorage },
      { ...sessionStorage },
    ];
    const before = state();
    const writes = [
      vi.spyOn(history, 'pushState'),
      vi.spyOn(history, 'replaceState'),
      vi.spyOn(Storage.prototype, 'setItem'),
      ...(['debug', 'info', 'log', 'warn', 'error'] as const).map((level) =>
        vi.spyOn(console, level),
      ),
    ];
    typeInto(field, 'Zuhra');
    key(field, 'ArrowDown');
    key(field, 'Escape');
    await selectName(field, language, 'listed');
    const outside = () =>
      JSON.stringify([
        state(),
        writes.map((spy) => spy.mock.calls),
        request.mock.calls.map(([url, init]) => [
          url,
          { ...init, body: undefined },
        ]),
        [...root.querySelectorAll('[role=alert]')].map(
          (node) => node.textContent,
        ),
      ]);
    const check = () => {
      for (const privateValue of [
        'Zuhra',
        ...Object.values(typed),
        ...Object.values(drawn),
        ...Object.values(listed),
        PLACE_KEY,
        'ma1/',
        ...Object.values(MARK_SPOT).map(String),
      ]) {
        expect(outside()).not.toContain(privateValue);
        expect(outside()).not.toContain(encodeURIComponent(privateValue));
      }
      expect(state()).toEqual(before);
    };
    check();
    expect(card(root)?.dataset.phase).toBe('accepted');
    await selectName(input(), language, 'drawn');
    expect(getArea().second?.phase).toBe('offered');
    check();
    expect(
      request.mock.calls.filter(([url]) => url === resolvePath),
    ).toHaveLength(1);
  },
);

it.each(languages)(
  'T3 %s Enter at the end of composition cannot resolve a draft or choose a listed option',
  async (language) => {
    const { root, request, field } = await page(language);
    typeInto(field, typed[language]);
    fireEvent.compositionStart(field);
    fireEvent.submit(field.form!);
    await flush();
    expect(request).not.toHaveBeenCalled();
    fireEvent.compositionEnd(field);
    enter(field);
    await flush();
    expect(request).toHaveBeenCalledTimes(1);
    expect(options()).toEqual([listed[language]]);
    key(field, 'ArrowUp');
    expect(active(field)).toBe(listed[language]);
    expect(root.querySelector('[data-mark]')).toBeNull();
    fireEvent.keyDown(field, { key: 'Enter', isComposing: true });
    expect(request).toHaveBeenCalledTimes(1);
    enter(field);
    await flush();
    expect(card(root)?.querySelector('h1 bdi')?.textContent).toBe(
      listed[language],
    );
  },
);

it('T4 keeps the list in the visible part of the opening as the keyboard rises', async () => {
  const viewport = Object.assign(new EventTarget(), {
    height: 500,
    offsetTop: 0,
  });
  vi.stubGlobal('visualViewport', viewport);
  await mountPage();
  const field = input();
  typeInto(field, 'inv');
  const list = screen.queryByRole('listbox');
  expect(list).not.toBeNull();
  vi.spyOn(list!, 'getBoundingClientRect').mockReturnValue(
    new DOMRect(0, 160, 320, 200),
  );
  const column = field.closest('.brief-column')!;
  const columnBounds = vi.spyOn(column, 'getBoundingClientRect');
  columnBounds.mockReturnValue(new DOMRect(0, 0, 320, 500));
  field.scrollIntoView = vi.fn();
  viewport.height = 300;
  fireEvent(window, new Event('resize'));
  viewport.dispatchEvent(new Event('resize'));
  const room = () => list!.style.getPropertyValue('--name-room');
  expect(room()).toMatch(/^\d+px$/);
  expect(parseFloat(room())).toBeLessThanOrEqual(viewport.height - 160);
  expect(parseFloat(room())).toBeGreaterThanOrEqual(44);
  viewport.height = 500;
  viewport.dispatchEvent(new Event('resize'));
  expect(parseFloat(room())).toBeGreaterThan(200);
  expect(field.scrollIntoView).not.toHaveBeenCalled();
  viewport.height = 210;
  viewport.dispatchEvent(new Event('resize'));
  expect(field.scrollIntoView).toHaveBeenCalledExactlyOnceWith({
    block: 'start',
  });
  viewport.height = 500;
  columnBounds.mockReturnValue(new DOMRect(0, 0, 320, 210));
  viewport.dispatchEvent(new Event('resize'));
  expect(field.scrollIntoView).toHaveBeenCalledTimes(2);
});

async function listBounds() {
  const viewport = Object.assign(new EventTarget(), {
    height: 400,
    offsetTop: 10,
  });
  vi.stubGlobal('visualViewport', viewport);
  await mountPage();
  const field = input();
  typeInto(field, 'inv');
  const list = screen.getByRole('listbox');
  const column = field.closest('.brief-column')!;
  const paper = vi.spyOn(column, 'getBoundingClientRect');
  const bounds = vi.spyOn(list, 'getBoundingClientRect');
  const room = () => parseFloat(list.style.getPropertyValue('--name-room'));
  return { viewport, field, paper, bounds, room };
}

it.each([
  [370, 120],
  [450, 160],
  [280, 44],
])('T1 caps room at the nearer edge (paper %i)', async (end, expected) => {
  const { viewport, paper, bounds, room } = await listBounds();
  paper.mockReturnValue(new DOMRect(0, 100, 360, end - 100));
  bounds.mockReturnValue(new DOMRect(0, 250, 360, 200));
  viewport.dispatchEvent(new Event('resize'));
  expect(room()).toBe(expected);
});

it('T2 measures again after scrolling the field and after the paper resizes', async () => {
  const { viewport, field, paper, bounds, room } = await listBounds();
  paper.mockReturnValue(new DOMRect(0, 100, 360, 360));
  bounds.mockReturnValue(new DOMRect(0, 350, 360, 200));
  field.scrollIntoView = vi.fn(() => {
    bounds.mockReturnValue(new DOMRect(0, 280, 360, 200));
  });
  viewport.dispatchEvent(new Event('resize'));
  expect(field.scrollIntoView).toHaveBeenCalledExactlyOnceWith({
    block: 'start',
  });
  expect(room()).toBe(130);
  viewport.height = 500;
  paper.mockReturnValue(new DOMRect(0, 100, 360, 290));
  fireEvent(window, new Event('resize'));
  expect(room()).toBe(110);
});

it.each(languages)(
  'T3 %s keeps the offered names and their context accessible in a low window',
  async (language) => {
    vi.stubGlobal(
      'visualViewport',
      Object.assign(new EventTarget(), { height: 410, offsetTop: 0 }),
    );
    const { field } = await page(language);
    const form = within(field.form!);
    const hint = text(language, 'atlas.scope');
    const heading = text(language, 'opening.health');
    typeInto(field, drawn[language]);
    const group = form.getByRole('group', { name: heading });
    expect(isInaccessible(within(group).getByText(heading))).toBe(false);
    expect(within(group).getByRole('option').textContent).toBe(drawn[language]);
    expect(isInaccessible(form.getByText(hint))).toBe(false);
    typeInto(field, typed[language]);
    enter(field);
    await flush();
    expect(form.getByRole('option').textContent).toBe(listed[language]);
    const sentence = form.getByText(text(language, 'atlas.confirmPlace'));
    expect(isInaccessible(sentence)).toBe(false);
    expect(isInaccessible(form.getByText(hint))).toBe(false);
  },
);

// Model the paper scroll separately from panning the visual viewport. Native
// block-start alignment leaves the paper's scroll padding above the field.
async function phoneSearch(language: Language = 'en', height = 640) {
  const viewport = Object.assign(new EventTarget(), { height, offsetTop: 0 });
  vi.stubGlobal('visualViewport', viewport);
  const { field } = await page(language);
  const column = field.closest<HTMLElement>('.brief-column')!;
  const button = field.form!.querySelector('button[type=submit]')!;
  const paper = new DOMRect(0, 220, 360, 172);
  column.scrollTop = 70;
  const top = () => 300 - column.scrollTop;
  field.scrollIntoView = vi.fn(() => {
    column.scrollTop += top() - paper.top - 8;
  });
  const bounds = HTMLElement.prototype.getBoundingClientRect;
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockImplementation(
    function (this: HTMLElement) {
      if (this === column) return paper;
      if (this === field || this === button)
        return new DOMRect(0, top(), 48, 44);
      const listed = this.hasAttribute('data-candidate');
      if (this.role === 'listbox') {
        const gap = this.querySelector('[data-candidate]') ? 88 : 48;
        const room = parseFloat(this.style.getPropertyValue('--name-room'));
        return new DOMRect(0, top() + gap, 320, Math.min(96, room || 96));
      }
      if (this.role === 'option') {
        const list = this.closest('[role=listbox]')!;
        const y = list.getBoundingClientRect().top - list.scrollTop;
        return new DOMRect(0, y + (listed ? 1 : 32), 320, 44);
      }
      return bounds.call(this);
    },
  );
  function inView() {
    const list = screen.getByRole('listbox');
    const first = within(list).getAllByRole('option')[0]!;
    for (const target of [field, button, first]) {
      const rect = target.getBoundingClientRect();
      expect(rect.top).toBeGreaterThanOrEqual(paper.top);
      expect(rect.top).toBeGreaterThanOrEqual(viewport.offsetTop);
      expect(rect.bottom).toBeLessThanOrEqual(paper.bottom);
      expect(rect.bottom).toBeLessThanOrEqual(
        viewport.offsetTop + viewport.height,
      );
    }
    const box = list.getBoundingClientRect();
    expect(first.getBoundingClientRect().top).toBeGreaterThanOrEqual(box.top);
    expect(first.getBoundingClientRect().bottom).toBeLessThanOrEqual(
      box.bottom,
    );
    expect(document.activeElement).toBe(field);
  }
  return { column, field, viewport, inView };
}

it('V1 recovers a field above the paper even with ample list room', async () => {
  const { column, field, viewport, inView } = await phoneSearch();
  typeInto(field, 'inv');
  column.scrollTop = 140;
  viewport.height = 410;
  fireEvent(window, new Event('resize'));
  inView();
});

it('V2 respects the top of a panned visual viewport inside the paper', async () => {
  const { field, viewport, inView } = await phoneSearch();
  typeInto(field, 'inv');
  viewport.offsetTop = 250;
  viewport.height = 160;
  viewport.dispatchEvent(new Event('resize'));
  inView();
});

it.each([
  [410, 12],
  [354, 0],
])('V3 leaves visible targets still at height %i', async (height, scroll) => {
  const { column, field, viewport, inView } = await phoneSearch();
  typeInto(field, 'inv');
  const list = screen.getByRole('listbox');
  list.scrollTop = scroll;
  viewport.height = height;
  viewport.dispatchEvent(new Event('resize'));
  expect(field.scrollIntoView).not.toHaveBeenCalled();
  expect(column.scrollTop).toBe(70);
  expect(list.scrollTop).toBe(scroll);
  inView();
});

it('V4 leaves hand scrolling alone until the next resize', async () => {
  const { column, field, viewport, inView } = await phoneSearch();
  typeInto(field, 'inv');
  const list = screen.getByRole('listbox');
  column.scrollTop = 140;
  fireEvent.scroll(column);
  expect(column.scrollTop).toBe(140);
  list.scrollTop = 12;
  fireEvent.scroll(list);
  expect(list.scrollTop).toBe(12);
  viewport.offsetTop = 20;
  viewport.dispatchEvent(new Event('scroll'));
  expect(column.scrollTop).toBe(140);
  expect(field.scrollIntoView).not.toHaveBeenCalled();
  viewport.height = 390;
  viewport.dispatchEvent(new Event('resize'));
  inView();
});

it('V4 a hand pan can cover a name until resize but still updates its room', async () => {
  const { column, field, viewport, inView } = await phoneSearch('en', 350);
  viewport.offsetTop = 30;
  typeInto(field, 'inv');
  expect(column.scrollTop).toBe(70);
  const list = screen.getByRole('listbox');
  viewport.offsetTop = 0;
  viewport.dispatchEvent(new Event('scroll'));
  expect(column.scrollTop).toBe(70);
  expect(list.style.getPropertyValue('--name-room')).toBe('72px');
  viewport.height = 353;
  viewport.dispatchEvent(new Event('resize'));
  inView();
});

it('V4 resize recovers a first name scrolled out of the list', async () => {
  const { field, viewport, inView } = await phoneSearch();
  typeInto(field, 'inv');
  const list = screen.getByRole('listbox');
  list.scrollTop = 52;
  fireEvent.scroll(list);
  expect(list.scrollTop).toBe(52);
  viewport.height = 410;
  viewport.dispatchEvent(new Event('resize'));
  inView();
});

it('V4 leaves the list with the lit name during the keyboard walk', async () => {
  const { field, viewport } = await phoneSearch();
  typeInto(field, 'inv');
  const list = screen.getByRole('listbox');
  key(field, 'ArrowUp');
  expect(active(field)).toBe('INVENTED-Halt');
  list.scrollTop = 52;
  viewport.height = 410;
  viewport.dispatchEvent(new Event('resize'));
  expect(list.scrollTop).toBe(52);
});

it.each(languages)(
  'V5 %s shows a listed name first offered in a low window',
  async (language) => {
    const { column, field, inView } = await phoneSearch(language, 410);
    typeInto(field, typed[language]);
    column.scrollTop = 140;
    enter(field);
    await flush();
    expect(options()).toEqual([listed[language]]);
    inView();
  },
);

it('T4 keeps the preview inside the form and dismisses it when Tab leaves the form', async () => {
  const handle = mapBoot.startMap();
  vi.spyOn(mapBoot, 'startMap').mockReturnValue(handle);
  const { root } = await mountPage();
  const field = input();
  typeInto(field, 'inv');
  key(field, 'ArrowDown');
  const submit = field.form!.querySelector<HTMLButtonElement>(
    'button[type=submit]',
  )!;
  const outside = root.querySelector<HTMLButtonElement>(
    '[data-action="guided-story"]',
  )!;
  const mark = root.querySelector<HTMLButtonElement>('[data-mark]')!;
  expect(mark).not.toBeNull();
  act(() => mark.focus());
  expect(root.querySelector('[data-mark]')).toBe(mark);
  act(() => field.focus());
  act(() => submit.focus());
  expect(root.querySelector('[data-mark]')).not.toBeNull();
  act(() => outside.focus());
  expect(document.activeElement).toBe(outside);
  expect(root.querySelector('[data-mark]')).toBeNull();
  expect(screen.queryByRole('listbox')).toBeNull();
  expect(field.value).toBe('inv');
  // A second draft over a dated source must not move the camera back on dismissal.
  act(() => field.focus());
  key(field, 'ArrowDown');
  await press(root.querySelector('[data-mark]'));
  const source = root.querySelector('.opening-feature');
  expect(source).not.toBeNull();
  expect(field.value).toBe('');
  typeInto(input(), 'Halt');
  key(field, 'ArrowDown');
  expect(root.querySelector('[data-mark="rail_plan"]')).not.toBeNull();
  handle.camera.mockClear();
  key(field, 'Escape');
  expect(root.querySelector('.opening-feature')).toBe(source);
  expect(root.querySelector('[data-mark="health_centres"]')).not.toBeNull();
  expect(handle.camera).not.toHaveBeenCalled();
});

it('T4 clears a preview if an arriving group displaces that name from the visible list', () => {
  const view = opening([], [drawn]);
  view.stopPreview = vi.fn();
  view.showPreview = vi.fn();
  const ui = render(search(view, 'en'));
  const field = input();
  typeInto(field, 'Zuhra');
  key(field, 'ArrowDown');
  expect(view.showPreview).toHaveBeenCalledOnce();
  vi.mocked(view.stopPreview).mockClear();
  const filled = opening(
    Array.from({ length: 8 }, () => drawn),
    [drawn],
  );
  ui.rerender(search({ ...view, points: filled.points }, 'en'));
  expect(field.getAttribute('aria-expanded')).toBe('true');
  expect(active(field)).toBeUndefined();
  expect(view.stopPreview).toHaveBeenCalledOnce();
  key(field, 'ArrowDown');
  vi.mocked(view.stopPreview).mockClear();
  ui.unmount();
  expect(view.stopPreview).toHaveBeenCalledOnce();
});
