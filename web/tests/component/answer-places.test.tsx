// @vitest-environment jsdom
import { afterEach, expect, it, vi } from 'vitest';

import questions from '../../src/journeys/map-questions.generated.json';

const parts = Object.values(
  import.meta.glob<typeof import('../../src/journeys/answer/places')>(
    '../../src/journeys/answer/places/index.ts',
    { eager: true },
  ),
)[0];

it('T9 routes only supported requests and clarifies a broad or unknown trade', () => {
  expect(parts?.placeParts.places_nearby).toMatchObject({
    room: 'column',
    needs: ['area'],
  });
  expect(parts?.placeParts.places_nearby).toBe(parts?.listedNear);
  expect(parts?.placeParts.districts_listed).toBe(parts?.districtsListed);
  expect(parts?.placeParts.districts_residents).toBe(parts?.districtsResidents);
  for (const part of [parts?.districtsListed, parts?.districtsResidents]) {
    expect(part).toMatchObject({ room: 'column', needs: ['districts'] });
  }
  expect(parts?.placeParts).not.toHaveProperty('residents_by_age');
  expect(parts?.placeParts).not.toHaveProperty('residents_per_place');
  const supported = new Map([
    ['cafe', 'cafes'],
    ['restaurant', 'restaurants'],
    ['hotel', 'hotels'],
    ['gym', 'gyms'],
    ['mall', 'shopping_malls'],
    ['pharmacy', 'pharmacies'],
    ['food_shop', 'food_shops'],
  ]);
  for (const { key } of questions.values.business) {
    expect(
      parts?.placeKind({ values: { business: key }, key: 'places_nearby' }),
      key,
    ).toBe(supported.get(key) ?? null);
  }
  for (const subject of ['food_shops', 'clothes_shops', 'banks']) {
    expect(
      parts?.placeKind({ key: 'places_nearby', subject, values: {} }),
    ).toBe(subject);
  }
  for (const key of ['__proto__', 'constructor', 'toString', '']) {
    expect(
      parts?.placeKind({
        key: 'places_nearby',
        subject: key,
        values: { business: key },
      }),
    ).toBeNull();
  }
});

import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from '@testing-library/react';

import { clearArea, getArea, replaceArea } from '../../src/state/store';
import { SentencePart } from '../../src/journeys/answer/SentencePart';
import type {
  AnswerPartProps,
  Asked,
  MapSubject,
} from '../../src/journeys/answer/contract';
import { acceptArea } from '../support/answer-shell';
import { seeded } from '../support/answer-page';
import { areaId, feed, keys, sample, search } from '../support/place-reads';

const near: Asked = {
  key: 'places_nearby',
  areaId,
  values: { business: 'cafe' },
};
const pair = keys.slice(0, 2);
const compare: Asked = {
  key: 'districts_listed',
  districts: pair,
  values: near.values,
};
const residents: Asked = {
  ...compare,
  key: 'districts_residents',
  districts: keys,
};
type Part =
  'listedNear' | 'districtsListed' | 'districtsResidents' | 'DistrictChoices';

function show(
  asked = near,
  part: Part = 'listedNear',
  language: 'ar' | 'en' = 'en',
) {
  if (asked.areaId) {
    acceptArea(asked.areaId);
    const area = getArea();
    replaceArea({
      ...area,
      presented: {
        ...area.presented!,
        shapeKind: 'radius',
        mode: 'distance',
        cutoff: 500,
      },
    });
  }
  const onMap = vi.fn<(data: MapSubject | null) => void>();
  const onAsk = vi.fn<AnswerPartProps['onAsk']>();
  const onOpen = vi.fn<AnswerPartProps['onOpen']>();
  let props: AnswerPartProps = {
    asked,
    onMap,
    onAsk,
    onOpen,
    language,
    picked: null,
  };
  const Component =
    (part === 'DistrictChoices'
      ? parts?.DistrictChoices
      : parts?.[part].Part) ?? SentencePart;
  const view = render(<Component {...props} />);
  function change(next: Partial<AnswerPartProps>) {
    props = { ...props, ...next };
    view.rerender(<Component {...props} />);
  }
  return {
    ...view,
    change,
    onAsk,
    onOpen,
    onMap,
    subject: () => onMap.mock.calls.at(-1)?.[0],
  };
}
function rows() {
  return [
    ...document.querySelectorAll<HTMLButtonElement>('button[data-place-id]'),
  ];
}
const rowIds = () => rows().map((el) => el.dataset.placeId);
function columns() {
  return [...document.querySelectorAll<HTMLElement>('[data-district]')];
}
function button(name: RegExp) {
  return screen.getByRole('button', { name });
}
async function loaded() {
  await waitFor(() =>
    expect(document.querySelector('[data-places-state="loading"]')).toBeNull(),
  );
}

afterEach(() => {
  cleanup();
  clearArea();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  delete document.documentElement.dataset.theme;
});

it('T2 all listed identities in answer order, including namesakes and overlaps', async () => {
  const random = seeded(261);
  for (const size of [
    13,
    ...Array.from({ length: 4 }, () => 13 + Math.floor(random() * 37)),
  ]) {
    const data = sample({ size });
    const expected = data.body.payload.entries
      .slice(1)
      .map((p) => ({ id: p.id, position: p.position }));
    feed(data);
    const view = show();
    await loaded();
    expect(view.subject()?.listed).toEqual(expected);
    expect(rowIds()).toEqual(expected.slice(0, 12).map((point) => point.id));
    expect(screen.getAllByText('INVENTED Same')).toHaveLength(2);
    expect(
      rows().map((row) => row.querySelector('.places-mark')?.textContent),
    ).toEqual([...'ABCDEFGHIJKL']);
    fireEvent.click(button(/show all listings/i));
    expect(rowIds()).toEqual(expected.map((point) => point.id));
    expect(rows()[12]?.querySelector('.places-mark')?.textContent).toBe('');
    const tally = document.querySelector('[data-tally] [data-fact-id]');
    expect(tally?.getAttribute('data-fact-id')).toBe(
      data.body.facts[0]?.fact_id,
    );
    expect(tally?.querySelector('.chip-num')?.textContent).toBe(
      String(expected.length),
    );
    view.unmount();
  }
});

it('T3 links rows, a ring, a different member and a hidden mark with focus and speech', async () => {
  feed(sample({ size: 15 }));
  const scroll = vi.fn();
  const old = HTMLElement.prototype.scrollIntoView;
  HTMLElement.prototype.scrollIntoView = scroll;
  try {
    const view = show();
    await loaded();
    expect(rows().map((r) => r.getAttribute('aria-pressed'))).toEqual(
      Array(12).fill('false'),
    );
    fireEvent.click(rows()[3]!);
    expect(view.subject()?.selected).toBe('INVENTED-3');
    view.change({ picked: 'INVENTED-0' });
    expect(view.subject()?.selected).toBe('INVENTED-0');
    const group = screen.getByRole('group', { name: /at this point/i });
    expect(within(group).getAllByRole('button')).toHaveLength(2);
    expect(
      within(group)
        .getAllByRole('button')
        .map((b) => b.querySelector('.places-mark')?.textContent),
    ).toEqual(['A', 'B']);
    const announced = () =>
      document.querySelector('[aria-live="polite"]')?.textContent;
    expect(announced()).toContain('INVENTED Same');
    const firstAnnouncement = announced();
    fireEvent.click(within(group).getAllByRole('button')[1]!);
    expect(view.subject()?.selected).toBe('INVENTED-1');
    expect(rows()[1]?.getAttribute('aria-pressed')).toBe('true');
    expect(document.activeElement).toBe(rows()[1]);
    expect(announced()).toContain('INVENTED Same');
    expect(announced()).not.toBe(firstAnnouncement);
    view.change({ picked: 'INVENTED-14' });
    expect(view.subject()?.selected).toBe('INVENTED-14');
    expect(document.activeElement).toBe(rows()[14]);
    expect(scroll.mock.contexts.at(-1)).toBe(rows()[14]);
    expect(
      document.querySelector('[aria-live="polite"]')?.textContent,
    ).toContain('INVENTED Cafe 14');
    expect(screen.queryByRole('group', { name: /at this point/i })).toBeNull();
    fireEvent.click(rows()[14]!);
    expect(view.subject()?.selected).toBeNull();
    expect(rows()).toHaveLength(15);
    expect(document.querySelector('[aria-live="polite"]')?.textContent).toMatch(
      /selection cleared/i,
    );
    view.change({ picked: 'unknown' });
    expect(view.subject()?.selected).toBeNull();
  } finally {
    if (old) HTMLElement.prototype.scrollIntoView = old;
    else Reflect.deleteProperty(HTMLElement.prototype, 'scrollIntoView');
  }
});

it('T3 hears the same mark again after another row was chosen', async () => {
  feed(sample({ size: 15 }));
  const view = show();
  await loaded();
  view.change({ picked: 'INVENTED-0', presses: 1 });
  expect(view.subject()?.selected).toBe('INVENTED-0');
  fireEvent.click(rows()[3]!);
  expect(view.subject()?.selected).toBe('INVENTED-3');
  view.change({ picked: 'INVENTED-0', presses: 2 });
  expect(view.subject()?.selected).toBe('INVENTED-0');
  expect(document.activeElement).toBe(rows()[0]);
});

it('T4 clears the map on leaving the question and on changing kind, area or a failed read', async () => {
  feed(sample());
  const view = show();
  await loaded();
  expect(view.subject()?.listed ?? []).toHaveLength(3);
  fireEvent.click(button(/compare districts/i));
  expect(view.onAsk).toHaveBeenCalledWith({ ...near, key: 'districts_listed' });
  const hotel = { ...near, values: { business: 'hotel' } };
  feed(sample({ kind: 'hotels', size: 1 }));
  view.change({ asked: hotel });
  expect(view.subject()).toBeNull();
  expect(rows()).toHaveLength(0);
  await loaded();
  expect(view.subject()?.listed).toHaveLength(1);
  const bad = sample();
  bad.body.facts[0]!.value = 8;
  feed(bad);
  view.change({ asked: { ...near, areaId: 'INVENTED-next' } });
  expect(view.subject()).toBeNull();
  await loaded();
  expect(screen.getByRole('alert').textContent).toMatch(/could not/i);
  expect(view.subject()).toBeNull();
  expect(document.querySelector('[data-fact-chip]')).toBeNull();
  feed(sample());
  view.change({ asked: near });
  await loaded();
  expect(view.subject()?.listed ?? []).toHaveLength(3);
  view.unmount();
  expect(view.subject()).toBeNull();
});

it('T4 discards a late reply even when transport completes after cancellation', async () => {
  const old = sample({ size: 5 });
  const now = sample({ area: 'INVENTED-next', size: 1 });
  const { promise, resolve } = Promise.withResolvers<void>();
  const { promise: started, resolve: startedOld } =
    Promise.withResolvers<void>();
  const request = feed(({ area_id }) => (area_id === areaId ? old : now));
  const fetcher = request.getMockImplementation()!;
  request.mockImplementation(async (path, init) => {
    const response = await fetcher(path, init);
    if (path.includes(old.body.facts[2]!.fact_id)) {
      startedOld();
      await promise;
    }
    return response;
  });
  const view = show();
  expect(request.mock.calls[0]?.[0]).toBe('/api/tools/listed_near');
  await started;
  view.change({ asked: { ...near, areaId: 'INVENTED-next' } });
  await loaded();
  expect(rowIds()).toEqual(['INVENTED-0']);
  await act(async () => resolve());
  expect(rowIds()).toEqual(['INVENTED-0']);
  expect(view.subject()?.listed).toHaveLength(1);
});

function checkDistricts(order: string[]) {
  expect(columns().map((item) => item.dataset.district)).toEqual(order);
  expect(
    rows().map((row) => row.querySelector('.places-mark')?.textContent),
  ).toEqual([...'ABCDEFGHIJKL'].slice(0, rows().length));
  for (const [index, key] of order.entries()) {
    const column = columns()[index]!;
    expect(column.querySelector('[lang="en"]')?.textContent).toBe(key);
    expect(column.querySelector('[lang="ar"]')?.textContent).toMatch(/مختلقة/u);
    const count = keys.indexOf(key) + 1;
    expect(column.querySelector('[data-tally] .chip-num')?.textContent).toBe(
      String(count),
    );
    expect(
      [...column.querySelectorAll<HTMLElement>('[data-place-id]')].map(
        (row) => row.dataset.placeId,
      ),
    ).toEqual(
      Array.from({ length: count }, (_, i) => 'INVENTED-' + key + '-' + i),
    );
  }
}

async function selectDistrict(key: string) {
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: key } });
  fireEvent.submit(screen.getByRole('searchbox').closest('form')!);
  await act(async () => {});
  expect(screen.queryByText('INVENTED Zone')).toBeNull();
  fireEvent.click(screen.getByText(key).closest('button')!);
}

it('T5 swaps, adds, exchanges and removes whole districts through onAsk', async () => {
  let found = keys[2]!;
  const respond = ({ districts }: { districts: string[] }) =>
    sample({ districts });
  feed(respond, search(found));
  const view = show(compare, 'districtsListed');
  async function follow(order: string[]) {
    const next = view.onAsk.mock.calls.at(-1)?.[0];
    expect(next).toEqual({ ...compare, districts: order });
    view.change({ asked: next });
    await loaded();
    checkDistricts(order);
    expect(view.subject()?.districts).toEqual(order);
    expect(view.subject()?.listed.map((item) => item.id)).toEqual(rowIds());
  }
  await loaded();
  checkDistricts(pair);
  fireEvent.click(screen.getAllByRole('button', { name: /swap/i })[0]!);
  const swapped = pair.slice().reverse();
  await follow(swapped);
  fireEvent.click(button(/add a district/i));
  await selectDistrict(found);
  await follow([...swapped, found]);
  found = keys[3]!;
  feed(respond, search(found));
  fireEvent.click(button(/add a district/i));
  await selectDistrict(found);
  await follow([...swapped, keys[2]!, found]);
  expect(screen.queryByRole('button', { name: /add a district/i })).toBeNull();
  fireEvent.click(
    within(columns()[2]!).getByRole('button', { name: /remove/i }),
  );
  await follow([...swapped, found]);
  feed(respond, search(keys[2]!));
  fireEvent.click(
    within(columns()[0]!).getByRole('button', { name: /replace/i }),
  );
  await selectDistrict(keys[2]!);
  await follow([keys[2]!, keys[0]!, found]);
  fireEvent.click(button(/^residents$/i));
  expect(view.onAsk.mock.calls.at(-1)?.[0]).toEqual({
    ...compare,
    key: 'districts_residents',
    districts: [keys[2], keys[0], found],
  });
});

it('T5 finds only a published district, strips the search namespace and excludes duplicates', async () => {
  const request = feed(sample(), search(keys[0]!));
  const view = show({ ...compare, districts: [] }, 'DistrictChoices');
  expect(screen.queryByRole('searchbox')?.getAttribute('dir')).toBe('auto');
  await selectDistrict(keys[0]!);
  expect(view.onAsk).toHaveBeenCalledWith({ ...compare, districts: [keys[0]] });
  expect(JSON.parse(String(request.mock.calls[0]![1].body))).toEqual({
    text: keys[0],
    lang: 'en',
    kind: 'place',
  });
  view.unmount();
  show(compare, 'DistrictChoices');
  fireEvent.change(screen.getByRole('searchbox'), {
    target: { value: 'already' },
  });
  await act(async () => fireEvent.click(button(/^search$/i)));
  expect(screen.getByRole('status').textContent).toMatch(/no other district/i);
});

it('T6 each year, absence, zero and context date stay with their own district on one scale', async () => {
  feed(sample({ districts: keys }));
  const view = show(residents, 'districtsResidents');
  await loaded();
  expect(columns()).toHaveLength(4);
  const years = columns().map(
    (d) => d.querySelector('[data-kind="calendar_year"]')?.textContent,
  );
  expect(years).toEqual(['2020', '2015', undefined, '2020']);
  expect(
    columns().map(
      (d) => d.querySelector('[data-residents] .chip-num')?.textContent,
    ),
  ).toEqual(['100', '300', undefined, '0']);
  expect(columns()[2]!.textContent).toMatch(/no census figure/i);
  expect(
    columns().map((d) => d.querySelector('progress')?.getAttribute('value')),
  ).toEqual(['333', '1000', undefined, '0']);
  for (const bar of document.querySelectorAll('progress'))
    expect(bar.max).toBe(1000);
  for (const [index, column] of columns().entries()) {
    expect(
      column.querySelector('[data-context] [data-kind="calendar_date"]')
        ?.textContent,
    ).toContain('2025');
    expect(
      column.querySelector('[data-context] [data-tally] .chip-num')
        ?.textContent,
    ).toBe(String(index + 1));
  }
  expect(view.subject()).toMatchObject({
    districts: keys,
    listed: [],
    selected: null,
  });
  expect(view.container.textContent).toMatch(/passing the site/i);
  expect(view.container.textContent).toMatch(/do not divide/i);
  expect(rows()).toHaveLength(0);
  fireEvent.click(button(/^cafés/i));
  expect(view.onAsk).toHaveBeenCalledWith({
    ...residents,
    key: 'districts_listed',
  });
});

for (const [part, asked] of [
  ['listedNear', near],
  ['districtsListed', compare],
  ['districtsResidents', residents],
] as const) {
  it('T7 exact chains for every figure and credits for ' + part, async () => {
    const data = sample({ districts: asked.districts });
    feed(data);
    const view = show(asked, part);
    await loaded();
    expect(view.subject()?.sources).toEqual(data.body.payload.sources);
    const shown = new Set<string>();
    for (const element of document.querySelectorAll<HTMLElement>(
      '[data-fact-id]',
    )) {
      const id = element.dataset.factId!;
      const action = element.closest('button');
      expect(action).toBeTruthy();
      fireEvent.click(action!);
      const [opened, registry] = view.onOpen.mock.calls.at(-1)!;
      expect(opened).toBe(id);
      const fact = data.body.facts.find((f) => f.fact_id === id)!;
      expect(registry.resolve(id)).toMatchObject({
        status: 'ready',
        binding: { fact },
      });
      shown.add(id);
    }
    const expected = data.body.facts.filter(
      (f) =>
        f.unit === 'metres' ||
        (f.unit === 'count' &&
          (part === 'districtsResidents' || f.period.includes('.'))),
    );
    expect([...shown]).toEqual(
      expect.arrayContaining(expected.map((f) => f.fact_id)),
    );
    if (part === 'listedNear') {
      expect(
        view.container.querySelector('[data-fact-chip="input"]')?.textContent,
      ).toContain('500');
      expect(button(/source.*A.*INVENTED Same/i)).toBeDefined();
      fireEvent.click(button(/source.*A.*INVENTED Same/i));
      expect(view.onOpen.mock.calls.at(-1)?.[0]).toBe(
        data.body.facts[1]?.fact_id,
      );
    }
  });
}

it('T8 distinguishes dated zero from absent directory, loading, refusal and no point', async () => {
  feed(sample({ size: 0 }));
  const view = show();
  expect(screen.queryByRole('status')?.textContent ?? '').toMatch(/loading/i);
  await loaded();
  expect(view.container.textContent).toMatch(/no listings/i);
  expect(view.container.textContent).toMatch(/directory edition/i);
  expect(view.container.textContent).toMatch(/straight-line/i);
  expect(view.container.textContent).toMatch(/owners or your branches/i);
  expect(view.container.textContent).toMatch(/short visit/i);
  expect(view.container.textContent).not.toContain('2025-03-19.0');
  expect(
    view.container.querySelector('[data-tally] .chip-num')?.textContent,
  ).toBe('0');
  expect(
    view.container.querySelector('[data-kind="calendar_date"]')?.textContent,
  ).toContain('2025');
  feed(sample({ absent: true, kind: 'hotels' }));
  view.change({ asked: { ...near, values: { business: 'hotel' } } });
  await loaded();
  expect(view.container.textContent).toMatch(/directory is unavailable/i);
  expect(view.container.textContent).not.toMatch(/no listings/i);
  expect(view.container.querySelector('[data-fact-chip]')).toBeNull();
  view.change({ asked: { key: near.key, values: near.values } });
  expect(view.container.textContent).toMatch(/choose a point/i);
  expect(view.subject()).toBeNull();
  vi.stubGlobal(
    'fetch',
    vi.fn().mockRejectedValue(new Error('INVENTED-private')),
  );
  view.change({ asked: near });
  await loaded();
  expect(screen.getByRole('alert').textContent).toMatch(/could not/i);
  expect(view.container.textContent).not.toContain('INVENTED-private');
  feed(sample({ size: 1 }));
  fireEvent.click(button(/try again/i));
  await loaded();
  expect(rows()).toHaveLength(1);
});

it('T8 draws an outline without distances and preserves a partial district answer', async () => {
  feed(sample({ drawn: true }));
  const view = show();
  act(() =>
    replaceArea({
      ...getArea(),
      presented: {
        ...getArea().presented!,
        mode: null,
        cutoff: null,
        shapeKind: 'polygon',
      },
    }),
  );
  await loaded();
  expect(view.container.textContent).toMatch(/outline/i);
  expect(rows()).toHaveLength(3);
  expect(view.container.textContent).toMatch(/no straight distance/i);
  view.unmount();
  feed(sample({ districts: pair, absent: true }));
  const partial = show(compare, 'districtsListed');
  await loaded();
  expect(columns()).toHaveLength(2);
  expect(partial.container.textContent).toMatch(/directory is unavailable/i);
  expect(partial.container.querySelector('[data-tally]')).toBeNull();
  partial.unmount();
  feed(sample({ districts: [] }));
  const empty = show(compare, 'districtsResidents');
  await loaded();
  expect(empty.container.textContent).toMatch(/districts are unavailable/i);
  expect(empty.subject()).toBeNull();
});

it('T9 offers every kind as an explicit choice and keeps unrelated values', () => {
  const request = feed(sample());
  const asked = { ...near, values: { business: 'factory', when: 'evening' } };
  const view = show(asked);
  expect(screen.queryByRole('group', { name: /which kind/i })).toBeTruthy();
  const choices = screen.getAllByRole('button');
  expect(choices).toHaveLength(9);
  for (const choice of choices) fireEvent.click(choice);
  const selections = view.onAsk.mock.calls.map(([next]) => next);
  expect(selections.map((next) => parts?.placeKind(next))).toEqual([
    'cafes',
    'restaurants',
    'food_shops',
    'hotels',
    'clothes_shops',
    'shopping_malls',
    'banks',
    'pharmacies',
    'gyms',
  ]);
  for (const next of selections) {
    expect(next.values.when).toBe('evening');
    expect(next.values.business).not.toBe('factory');
    expect(next.areaId).toBe(areaId);
  }
  expect(request).not.toHaveBeenCalled();
});

it('T10 keyboard, long list, Arabic fallback and a language change keep the same identities', async () => {
  const request = feed(sample({ size: 200 }));
  const view = show();
  await loaded();
  expect(rows()).toHaveLength(12);
  const first = rows()[0]!;
  act(() => first.focus());
  expect(document.activeElement).toBe(first);
  fireEvent.click(first);
  expect(view.subject()?.selected).toBe('INVENTED-0');
  const before = request.mock.calls.length;
  document.documentElement.dataset.theme = 'dark';
  view.change({ language: 'ar' });
  expect(view.container.querySelector('[dir="rtl"]')).toBeTruthy();
  expect(
    rows()[0]!.querySelector('bdi[lang="en"][dir="ltr"]')?.textContent,
  ).toContain('INVENTED Same');
  expect(
    rows()[1]!.querySelector('bdi[lang="ar"][dir="rtl"]')?.textContent,
  ).toContain('مقهى مختلق');
  expect(rows()[0]!.getAttribute('aria-pressed')).toBe('true');
  expect(screen.getByRole('list').children).toHaveLength(12);
  expect(screen.getByRole('list').getAttribute('aria-label')).toMatch(
    /الدليل/u,
  );
  fireEvent.click(button(/عرض كل/u));
  expect(rows()).toHaveLength(200);
  expect(rows()[199]!.textContent).toContain('INVENTED Cafe 199');
  expect(request.mock.calls.length).toBe(before);
  const metres = document.querySelector<HTMLButtonElement>(
    'button[data-fact-chip="compact"]',
  )!;
  fireEvent.keyDown(metres, { key: 'Enter' });
  expect(view.onOpen.mock.calls.at(-1)?.[0]).toBe(metres.dataset.factId);
});

for (const size of [1, 2, 7, 15]) {
  it('T10 Arabic count label comes before the figure for ' + size, async () => {
    feed(sample({ size }));
    const view = show(near, 'listedNear', 'ar');
    await loaded();
    const label = view.container.querySelector('[data-tally]');
    expect(label?.textContent ?? '').toMatch(/^عدد إدخالات المقاهي/u);
    expect(label?.querySelector('.chip-num')?.textContent).toBe(String(size));
    expect(label?.textContent).not.toMatch(/مقهىً|مقهيان/u);
  });
}

it('T11 keeps choices out of storage, addresses, logs and requests other than the closed bodies', async () => {
  const storage = vi.spyOn(Storage.prototype, 'setItem');
  const address = location.href;
  const writes = [
    vi.spyOn(history, 'pushState'),
    vi.spyOn(history, 'replaceState'),
  ];
  const logs = (['log', 'info', 'error', 'warn', 'debug'] as const).map(
    (name) => vi.spyOn(console, name),
  );
  const request = feed(({ districts }) => sample({ districts }));
  const view = show();
  await loaded();
  expect(rows()).toHaveLength(3);
  fireEvent.click(rows()[0]!);
  view.unmount();
  const other = show(compare, 'districtsListed');
  await loaded();
  expect(columns()).toHaveLength(2);
  fireEvent.click(button(/add a district/i));
  await selectDistrict(keys[2]!);
  other.unmount();
  expect(storage).not.toHaveBeenCalled();
  for (const spy of [...writes, ...logs]) expect(spy).not.toHaveBeenCalled();
  expect(location.href).toBe(address);
  for (const [url, init] of request.mock.calls) {
    expect(url).toMatch(
      /^\/api\/(?:tools\/(?:listed_near|district_compare|resolve)|release|facts\/f_[a-f0-9]+\/lineage)$/,
    );
    if (init.method === 'GET') expect(init.body).toBeUndefined();
  }
});

for (const [label, patch] of [
  ['kind', { place_kind: 'zone' }],
  ['namespace', { key: 'zone:INVENTED' }],
  ['invalid key', { key: 'district:bad key' }],
] as const) {
  it('T5 omits a district result with the wrong ' + label, async () => {
    const result = search(keys[0]!);
    Object.assign(result.payload.candidates[0]!, patch);
    feed(sample(), result);
    const view = show({ ...compare, districts: [] }, 'DistrictChoices');
    expect(screen.queryByRole('searchbox')).toBeTruthy();
    fireEvent.change(screen.getByRole('searchbox'), {
      target: { value: 'INVENTED' },
    });
    await act(async () => fireEvent.click(button(/^search$/i)));
    expect(screen.queryByRole('status')?.textContent ?? '').toMatch(
      /no other district/i,
    );
    expect(view.onAsk).not.toHaveBeenCalled();
  });
}
it('T5 ignores a late search after editing and offers no fifth district', async () => {
  const request = feed(sample(), search(keys[0]!));
  const { promise, resolve } = Promise.withResolvers<void>();
  const send = request.getMockImplementation()!;
  request.mockImplementationOnce(async (path, init) => {
    await promise;
    return send(path, init);
  });
  const view = show({ ...compare, districts: [] }, 'DistrictChoices');
  expect(screen.queryByRole('searchbox')).toBeTruthy();
  const field = screen.getByRole('searchbox');
  fireEvent.change(field, { target: { value: 'INVENTED' } });
  fireEvent.click(button(/^search$/i));
  expect(screen.getByRole('status').textContent).toMatch(/loading/i);
  fireEvent.change(field, { target: { value: 'changed' } });
  await act(async () => resolve());
  expect(view.container.textContent).not.toContain(keys[0]);
  expect(screen.queryByRole('status')).toBeNull();
  view.change({ asked: residents });
  expect(screen.queryByRole('searchbox')).toBeNull();
});

it('T6 shows only census context without a kind and preserves the turn in Arabic', async () => {
  const req = feed(sample({ districts: pair, kind: null }));
  const view = show(
    { ...compare, key: residents.key, values: {} },
    'districtsResidents',
  );
  await loaded();
  expect(columns()).toHaveLength(2);
  const before = req.mock.calls.length;
  expect(view.container.querySelector('[data-context]')).toBeNull();
  expect(view.container.querySelector('[data-tally]')).toBeNull();
  expect(view.container.textContent).not.toMatch(/directory may miss/i);
  view.change({ language: 'ar' });
  expect(columns()[0]?.querySelector('h3 bdi')?.lang).toBe('ar');
  expect(req.mock.calls.length).toBe(before);
});

it('T5 rejects a blank district search without contacting the resolver', () => {
  const request = feed(sample());
  const view = show({ ...compare, districts: [] }, 'DistrictChoices');
  expect(screen.queryByRole('searchbox')).toBeTruthy();
  const field = screen.getByRole('searchbox');
  fireEvent.change(field, { target: { value: '   ' } });
  expect(button(/^search$/i).hasAttribute('disabled')).toBe(true);
  fireEvent.submit(field.closest('form')!);
  expect(request).not.toHaveBeenCalled();
  expect(view.onAsk).not.toHaveBeenCalled();
});
it('T5 draws the listed bars in response order on the same scale', async () => {
  const data = sample({ districts: pair });
  feed(data);
  const view = show(compare, 'districtsListed');
  await loaded();
  expect(columns().map((col) => col.querySelector('progress')?.value)).toEqual([
    500, 1000,
  ]);
  expect(columns().map((col) => col.querySelector('progress')?.max)).toEqual([
    1000, 1000,
  ]);
  fireEvent.click(button(/add a district/i));
  fireEvent.keyDown(screen.getByRole('searchbox'), { key: 'Escape' });
  expect(screen.queryByRole('searchbox')).toBeNull();
  expect(view.onAsk).not.toHaveBeenCalled();
});
it('T8 withholds the reach of another accepted area and of an unrecognised preset', async () => {
  feed(sample());
  const view = show();
  await loaded();
  expect(
    view.container.querySelector('[data-fact-chip="input"]')?.textContent ?? '',
  ).toContain('500');
  const area = getArea();
  act(() => replaceArea({ ...area, areaId: 'INVENTED-elsewhere' }));
  expect(view.container.querySelector('[data-fact-chip="input"]')).toBeNull();
  act(() =>
    replaceArea({ ...area, presented: { ...area.presented!, cutoff: 777 } }),
  );
  expect(view.container.querySelector('[data-fact-chip="input"]')).toBeNull();
  act(() =>
    replaceArea({
      ...area,
      presented: {
        ...area.presented!,
        shapeKind: 'walk',
        mode: 'walk',
        cutoff: 10,
      },
    }),
  );
  expect(view.container.textContent).toMatch(/walking time/i);
  expect(
    view.container.querySelector('[data-fact-chip="input"]')?.textContent,
  ).toContain('10');
});
it('T10 withholds a record code instead of reading it as a name', async () => {
  const value = sample();
  const id = 'INVENTED-2';
  Object.assign(value.body.payload.entries[3]!, {
    name_segments: [
      {
        kind: 'reference',
        referenceKind: 'published_text',
        recordId: id,
        value: id,
      },
    ],
  });
  value.body.facts[5]!.value = id;
  feed(value);
  const view = show();
  await loaded();
  expect(rows()[2]?.textContent ?? '').toMatch(/name unavailable/i);
  expect(rows()[2]?.textContent).not.toContain(id);
  expect(view.subject()?.listed[2]?.id).toBe(id);
});
it('T10 omits an Arabic record code and falls back to the published name', async () => {
  const value = sample();
  const id = 'INVENTED-0';
  Object.assign(value.body.payload.entries[1]!, {
    name_ar: [
      {
        kind: 'reference',
        referenceKind: 'published_text',
        recordId: id,
        value: id,
      },
    ],
  });
  feed(value);
  show(near, 'listedNear', 'ar');
  await loaded();
  expect(rows()[0]?.textContent ?? '').toContain('INVENTED Same');
  expect(rows()[0]?.textContent).not.toContain(id);
  expect(rows()[0]?.querySelector('bdi')?.lang).toBe('en');
  expect(rows()[0]?.textContent?.match(/INVENTED Same/g)).toHaveLength(1);
});

it('T5 offers only the new district when a search also returns one already displayed', async () => {
  const response = search(keys[2]!);
  response.payload.candidates.push(search(keys[0]!).payload.candidates[0]!);
  feed(sample(), response);
  const view = show(compare, 'DistrictChoices');
  expect(screen.queryByRole('searchbox')).toBeTruthy();
  fireEvent.change(screen.getByRole('searchbox'), {
    target: { value: 'INVENTED' },
  });
  await act(async () => fireEvent.click(button(/^search$/i)));
  expect(view.container.textContent).toContain(keys[2]);
  expect(view.container.textContent).not.toContain(keys[0]);
  expect(view.onAsk).not.toHaveBeenCalled();
});
it('T9 refuses an unsupported subject when no business was supplied', () => {
  for (const subject of [
    '__proto__',
    'constructor',
    'toString',
    'not_a_kind',
    '',
  ]) {
    expect(parts?.placeKind({ key: near.key, values: {}, subject })).toBeNull();
  }
});
