// @vitest-environment jsdom
import { readFileSync, existsSync } from 'node:fs';
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { matchQuestion } from '../../src/journeys/question-match';
import * as choices from '../../src/journeys/answer/market/choices';
import { AnswerPage } from '../../src/journeys/answer/AnswerPage';
import { ReadingLine } from '../../src/journeys/answer/ReadingLine';
import { ask, getTurns, startOver } from '../../src/journeys/answer/turns';
import { SourceChainDrawer } from '../../src/facts/SourceChainDrawer';
import { pick, seeded } from '../support/answer-page';
import {
  importsPacket,
  hotelsPacket,
  licencesPacket,
  devices,
  equipment,
  missingPacket,
  withhold,
  origins,
  type Packet,
} from '../support/market';
import {
  questionRow,
  sentenceText,
  valueKeys,
} from '../../src/journeys/answer/questions';
import { PARTS } from '../../src/journeys/answer/parts';
import type {
  Asked,
  AnswerPartProps,
} from '../../src/journeys/answer/contract';

type Market = typeof import('../../src/journeys/answer/market');
const found = import.meta.glob<Market>(
  '../../src/journeys/answer/market/index.ts',
  { eager: true },
);
const market = Object.values(found).at(0);
const table = { ...PARTS, ...market?.marketParts };

const routes: Record<string, Record<string, string>> = {
  imports_by_origin: { medical: 'medical_equipment' },
  licences: {
    medical: 'medical_equipment',
    cafe: 'cafes',
    restaurant: 'restaurants',
    shop: 'food_shops',
    food_shop: 'food_shops',
  },
  hotel_season: { hotel: 'occupancy' },
};

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  delete document.documentElement.dataset.theme;
});

it('T8 every business has exactly its own answer or the sentence of the list', () => {
  const fetch = vi.fn();
  vi.stubGlobal('fetch', fetch);
  for (const [key, choices] of Object.entries(routes)) {
    expect(questionRow(key)?.question_key).toBe(key);
    for (const business of [...valueKeys('business'), undefined]) {
      const asked: Asked = { key, values: { business } };
      const expected = business
        ? choices[business]
        : key === 'hotel_season'
          ? 'occupancy'
          : key === 'imports_by_origin'
            ? // The question itself names medical equipment.
              'medical_equipment'
            : undefined;
      expect(market?.marketChoice(asked) ?? null, key + '/' + business).toBe(
        expected ?? null,
      );
      if (!expected) {
        const { Part } = table[key]!;
        for (const language of ['ar', 'en'] as const) {
          const view = render(<Part {...props(asked, language)} />);
          expect(view.container.textContent).toContain(
            sentenceText(key, language),
          );
          view.unmount();
        }
      }
    }
  }
  expect(fetch).not.toHaveBeenCalled();
  expect(Object.keys(market?.marketParts ?? {})).toEqual(Object.keys(routes));
  expect(market?.imports.room).toBe('sheet');
  expect(market?.licences.room).toBe('column');
  expect(market?.hotels.room).toBe('column');
});

function props(asked: Asked, language: AnswerPartProps['language'] = 'en') {
  return {
    asked,
    language,
    onAsk: vi.fn(),
    onOpen: vi.fn(),
    onMap: vi.fn(),
    picked: null,
  };
}

const medical = { key: 'imports_by_origin', values: { business: 'medical' } };
const active = { key: 'licences', values: { business: 'medical' } };
const hotel = { key: 'hotel_season', values: { business: 'hotel' } };
const numbers = '[data-fact-chip="value"], [data-fact-chip="compact"]';
const mark = 'svg.market-bar';

function show(p: Packet, asked: Asked, language: 'en' | 'ar' = 'en') {
  const fetch = p.mount();
  const { Part } = table[asked.key]!;
  const actions = props(asked, language);
  const view = render(<Part {...actions} />);
  const change = (next: Asked, lang = language) =>
    view.rerender(<Part {...actions} asked={next} language={lang} />);
  return { fetch, ...view, ...actions, change };
}
async function settled() {
  await waitFor(() =>
    expect(document.querySelector('[data-market-state="loading"]')).toBeNull(),
  );
}

function ids(element: ParentNode) {
  return [...element.querySelectorAll(numbers)].map((n) =>
    n.getAttribute('data-fact-id'),
  );
}
function bars(element: ParentNode) {
  return [...element.querySelectorAll(mark)].map((n) => [
    n.getAttribute('viewBox'),
    n.querySelector('rect')?.getAttribute('width'),
  ]);
}
function columns(element: ParentNode) {
  return [...element.querySelectorAll('tbody tr')].map((row) => [
    row.querySelector('th')?.textContent,
    ids(row),
    bars(row),
  ]);
}

for (const lang of ['en', 'ar'] as const) {
  it(`T1 the licence button keeps a named trade in ${lang}`, async () => {
    // Isolate the button. The live sheet accepts medical goods only.
    const goods = vi
      .spyOn(choices, 'marketChoice')
      .mockReturnValue('medical_equipment');
    try {
      const values = { business: 'cafe', municipality: 'doha' };
      const { onAsk } = show(importsPacket(), { ...medical, values }, lang);
      await settled();
      fireEvent.click(document.querySelector('.market-next')!);
      expect(onAsk).toHaveBeenCalledExactlyOnceWith({
        key: 'licences',
        values,
      });
    } finally {
      goods.mockRestore();
    }
  });

  it(`T2 imports in server order with the same scale and the named origin year ${lang}`, async () => {
    const p = importsPacket();
    const { container, change, fetch, onAsk } = show(p, medical, lang);
    await settled();
    const rows = container.querySelectorAll('table');
    expect(rows).toHaveLength(2);
    const names =
      lang === 'en'
        ? [
            'United States',
            'Germany',
            'China',
            'Mexico',
            'United Kingdom',
            'Switzerland',
            'Japan',
            'France',
            'South Korea',
            'ZZZ',
            'Other origins',
          ]
        : [
            'الولايات المتحدة',
            'ألمانيا',
            'الصين',
            'المكسيك',
            'المملكة المتحدة',
            'سويسرا',
            'اليابان',
            'فرنسا',
            'كوريا الجنوبية',
            'ZZZ',
            'بلدان أخرى',
          ];
    const expected = p.entries.map((entry, i) => [
      i < 3 ? entry.period : names[i - 3],
      entry.fact_id ? [entry.fact_id] : [],
      entry.fact_id ? [['0 0 1000 10', String(entry.bar)]] : [],
    ]);
    expect(columns(container)).toEqual(expected);
    expect(rows[1]!.caption?.textContent).toContain('2024');
    expect(
      container.querySelector(
        '[data-part="market-lead"] [data-fact-chip="value"] .chip-num',
      ),
    ).not.toBeNull();
    expect(ids(container.querySelector('[data-part="market-lead"]')!)).toEqual([
      p.entries[1]!.fact_id,
    ]);
    expect(container.textContent).toContain('100.0');
    for (const code of p.payload.headings as string[])
      expect(container.textContent).toContain(code);
    expect(container.textContent).toContain('Earlier file');
    expect(container.textContent).toContain('Sample pub_customs_import');
    expect(
      [...container.querySelectorAll('[data-kind="calendar_date"]')].map(
        (n) => n.textContent,
      ),
    ).toEqual(
      lang === 'en'
        ? ['March 14, 2024', 'November 1, 2023']
        : ['14 مارس 2024', '1 نوفمبر 2023'],
    );
    const before = fetch.mock.calls.length;
    const previous = {
      ...medical,
      period: '2023',
      areaId: 'SYN-area',
      districts: ['SYN-district'],
    };
    change(previous);
    expect(ids(container.querySelector('[data-part="market-lead"]')!)).toEqual([
      p.entries[0]!.fact_id,
    ]);
    expect(rows[1]!.caption?.textContent).toContain('2024');
    const trade = screen.queryByRole('button', {
      name:
        lang === 'en'
          ? 'Who trades in this equipment locally?'
          : 'من يتاجر بهذه المعدات محليًا؟',
    });
    expect(trade).not.toBeNull();
    fireEvent.click(trade!);
    expect(onAsk).toHaveBeenCalledWith({ ...previous, key: 'licences' });
    expect(fetch.mock.calls).toHaveLength(before);
  });

  it(`T3 incomplete year names its months without a figure or bar ${lang}`, async () => {
    const { container } = show(
      importsPacket(),
      { ...medical, period: '2025' },
      lang,
    );
    await settled();
    const row = container.querySelectorAll('tbody tr')[2];
    expect(row?.textContent ?? '').toContain(
      lang === 'ar' ? 'سنة غير مكتملة' : 'Incomplete year',
    );
    expect(row?.textContent).toContain(lang === 'ar' ? 'فبراير' : 'February');
    expect(row?.textContent).toContain(lang === 'ar' ? 'أغسطس' : 'August');
    expect(row!.querySelector('svg')).toBeNull();
    expect(ids(row!)).toEqual([]);
    expect(
      container.querySelector('[data-part="market-lead"]')?.textContent,
    ).toContain('2024');
  });

  it(`T4 separate headings, counts and absent municipalities with no total ${lang}`, async () => {
    const p = licencesPacket();
    const { container, onAsk, onMap, change } = show(p, active, lang);
    await settled();
    const tables = screen.queryAllByRole('table');
    expect(tables).toHaveLength(2);
    const headings = screen.getAllByRole('heading', { level: 3 });
    expect(headings).toHaveLength(2);
    expect(
      headings.map((h) => h.querySelector('[lang="ar"]')?.textContent),
    ).toEqual([devices, equipment]);
    if (lang === 'en') {
      expect(headings[0]?.textContent).toContain(
        'Translation · Trade in medical devices',
      );
      expect(headings[1]?.textContent).toContain(
        'Translation · Trade in medical equipment',
      );
    }
    expect(container.textContent).toContain(
      lang === 'en' ? 'May 2024' : 'مايو 2024',
    );
    expect(container.textContent).toContain(
      lang === 'en' ? 'Reference month' : 'الشهر المرجعي',
    );
    expect(container.textContent).toContain(
      lang === 'en' ? 'proof of trading' : 'مزاولة النشاط',
    );
    expect(ids(container)).toEqual(p.facts.map((f) => f.fact_id));
    expect(container.textContent).not.toMatch(/total|مجموع|إجمالي/i);
    for (const [i, t] of tables.entries()) {
      const rows = within(t).getAllByRole('row');
      expect(rows).toHaveLength(5);
      expect(rows[4]!.querySelector('td')!.textContent).toBe(
        lang === 'en'
          ? 'Not published for this municipality'
          : 'لم يُنشر عدد لهذه البلدية',
      );
      expect(rows[4]?.textContent).not.toMatch(/\p{Nd}/u);
      expect(
        rows
          .slice(0, 4)
          .map((row) => row.querySelector('.chip-num')?.textContent),
      ).toEqual(i ? ['21', '22', '27', '35'] : ['1', '2', '7', '15']);
      expect(t.getAttribute('aria-labelledby')).toBe(headings[i]?.id);
      if (lang === 'ar')
        for (const row of rows.slice(0, 4)) {
          expect(row.querySelector('td')?.textContent).toMatch(
            /^عدد الرخص السارية:\s*\d+/,
          );
        }
    }
    const selected = {
      ...active,
      values: { ...active.values, municipality: 'doha' },
    };
    fireEvent.click(
      within(tables[0]!).getByRole('button', {
        name: lang === 'en' ? 'Doha' : 'الدوحة',
      }),
    );
    expect(onAsk).toHaveBeenCalledWith(selected);
    const single = licencesPacket('1');
    const fetch = single.mount();
    change(selected);
    await settled();
    expect(JSON.parse(fetch.mock.calls[0]![1].body as string)).toEqual({
      trade: 'medical_equipment',
      municipality_code: '1',
    });
    expect(ids(container)).toEqual(single.facts.map((f) => f.fact_id));
    fireEvent.click(
      screen.getByRole('button', {
        name: lang === 'en' ? 'All municipalities' : 'كل البلديات',
      }),
    );
    expect(onAsk).toHaveBeenLastCalledWith(active);
    expect(onMap.mock.calls.flat().every((v) => v === null)).toBe(true);
  });

  it(`T4 rejects activity codes exchanged against the unchanged titles ${lang}`, async () => {
    const p = licencesPacket('1');
    [p.entries[0]!.activity_code, p.entries[1]!.activity_code] = [
      p.entries[1]!.activity_code!,
      p.entries[0]!.activity_code!,
    ];
    const { container } = show(
      p,
      { ...active, values: { business: 'medical', municipality: 'doha' } },
      lang,
    );
    await settled();
    expect(container.textContent).toBe(
      lang === 'en'
        ? 'We could not read these figures.'
        : 'تعذّرت قراءة هذه الأرقام.',
    );
    expect(ids(container)).toEqual([]);
  });

  it(`T5 one measure, separate classes and gaps, then facilities by type ${lang}`, async () => {
    const p = hotelsPacket();
    const { container, onAsk, fetch } = show(p, hotel, lang);
    await settled();
    const scope = screen.getByText(lang === 'en' ? /no forecast/ : /ولا تتنبأ/);
    expect(scope.nextElementSibling?.className).toBe('market-measures');
    const tables = screen.queryAllByRole('table');
    expect(tables).toHaveLength(4);
    expect(tables[0]?.textContent).toContain(
      lang === 'en' ? 'Three-star hotels' : 'فنادق ثلاث نجوم',
    );
    expect(tables[1]?.textContent).toContain(
      lang === 'en' ? 'Five-star hotels' : 'فنادق خمس نجوم',
    );
    expect(tables[1]?.textContent).not.toMatch(/\+|above|فأعلى/);
    expect(
      container.querySelector('details [data-kind="published_text"]')
        ?.textContent,
    ).toBe('3 Star Hotels+');
    expect(container.textContent).toContain(
      lang === 'en' ? 'no forecast' : 'ولا تتنبأ',
    );
    const first = within(tables[0]!).getAllByRole('row');
    expect(first).toHaveLength(12);
    expect(first[0]?.textContent).toContain(
      lang === 'en' ? 'January 2024' : 'يناير 2024',
    );
    expect(first[0]?.textContent).toContain('43.0%');
    expect(first[1]?.textContent).toContain(
      lang === 'en' ? 'February 2024' : 'فبراير 2024',
    );
    expect(first[1]?.textContent).toContain(
      lang === 'en' ? 'Month not published' : 'شهر غير منشور',
    );
    expect(first[1]!.querySelector('svg')).toBeNull();
    expect(first[11]?.textContent).toContain(
      lang === 'en' ? 'December 2024' : 'ديسمبر 2024',
    );
    expect(tables[1]?.textContent).toContain('78.5%');
    expect(bars(tables[0]!)).toEqual(Array(11).fill(['0 0 1000 10', '430']));
    expect(bars(tables[1]!)).toEqual(Array(12).fill(['0 0 1000 10', '785']));
    expect(tables[2]?.textContent).toContain(
      lang === 'en' ? 'Hotel apartments' : 'الشقق الفندقية',
    );
    expect(tables[3]?.textContent).toContain(
      lang === 'en' ? 'Hotels' : 'الفنادق',
    );
    expect(tables[2]?.textContent).toContain(
      lang === 'en'
        ? 'Hotel apartment establishments:'
        : 'عدد منشآت الشقق الفندقية:',
    );
    expect(tables[2]?.querySelector('.chip-num')?.textContent).toBe('4');
    expect(tables[3]?.querySelector('.chip-num')?.textContent).toBe('12');
    const facilities = container.querySelector(
      '[data-part="market-facilities"]',
    );
    expect(facilities?.textContent).toContain('2023');
    expect(facilities?.textContent).toContain('Sample pub_hotels_municipality');
    expect(facilities?.textContent).not.toContain('Sample pub_hotel_monthly');
    const before = fetch.mock.calls.length;
    fireEvent.click(
      screen.getByRole('button', {
        name: lang === 'en' ? 'Show all months' : 'عرض كل الأشهر',
      }),
    );
    expect(ids(container)).toEqual(p.facts.map((f) => f.fact_id));
    expect(fetch.mock.calls).toHaveLength(before);
    fireEvent.click(
      screen.getByRole('button', {
        name: lang === 'en' ? 'Average daily rate' : 'متوسط السعر اليومي',
      }),
    );
    expect(onAsk).toHaveBeenCalledWith({ ...hotel, subject: 'adr' });
  });
}

it('T6 every figure opens its own registry and the exact riyals in the drawer', async () => {
  for (const [p, asked] of [
    [importsPacket(), medical],
    [licencesPacket(), active],
    [hotelsPacket(), hotel],
  ] as const) {
    const { container, onOpen, unmount } = show(p, asked);
    await settled();
    const chips = container.querySelectorAll<HTMLElement>(numbers);
    expect(chips.length).toBeGreaterThan(0);
    for (const chip of chips) {
      const id = chip.dataset.factId!;
      const row = p.entries.find((row) => row.fact_id === id)!;
      fireEvent.click(chip);
      const [shown, registry] = onOpen.mock.lastCall!;
      expect(shown).toBe(row.exact_fact_id ?? id);
      expect(registry.resolve(shown)).toMatchObject({
        status: 'ready',
        binding: { fact: p.facts.find((f) => f.fact_id === shown) },
      });
      if (id === p.entries[0]!.fact_id && asked === medical) {
        const drawer = render(
          <SourceChainDrawer
            language="en"
            factId={shown}
            registry={registry}
            onClose={vi.fn()}
          />,
        );
        expect(
          drawer.container.querySelector('[data-part="chip"]')?.textContent,
        ).toContain('24,121,234.52');
        expect(
          drawer.container.querySelectorAll('[data-part="source"]'),
        ).toHaveLength(2);
        drawer.unmount();
      }
    }
    expect(onOpen).toHaveBeenCalledTimes(chips.length);
    unmount();
  }
});

it('T7 withdraws the old answer on a new read and ignores late replies', async () => {
  const first = hotelsPacket();
  const { change, container, fetch } = show(first, hotel);
  await settled();
  expect(ids(container)).toContain(first.facts[1]!.fact_id);
  const before = fetch.mock.calls.length;
  document.documentElement.dataset.theme = 'dark';
  change(hotel, 'ar');
  expect(ids(container)).toContain(first.facts[1]!.fact_id);
  expect(fetch.mock.calls).toHaveLength(before);
  let release!: () => void;
  const paused = new Promise<void>((resolve) => {
    release = resolve;
  });
  vi.stubGlobal('fetch', async () => {
    await paused;
    return { ok: false };
  });
  change({ ...hotel, subject: 'adr' });
  expect(container.querySelector('[role="status"]')?.textContent).toBe(
    'Reading the figures…',
  );
  expect(
    screen
      .getByRole('button', { name: 'Average daily rate' })
      .getAttribute('aria-pressed'),
  ).toBe('true');
  expect(container.querySelector('table')).toBeNull();
  expect(ids(container)).toEqual([]);
  const next = hotelsPacket('revpar', 'dc'.repeat(32));
  next.mount();
  change({ ...hotel, subject: 'revpar' });
  await settled();
  await act(async () => release());
  expect(ids(container)).toContain(next.facts[1]!.fact_id);
  expect(container.textContent).not.toContain('%');
  expect(container.textContent).toContain('QAR');
  expect(ids(container)).not.toContain(first.facts[1]!.fact_id);
});

it('T7 distinguishes an absent table, a failed read, denied lineage and true zero', async () => {
  const none = show(missingPacket('imports_sheet'), medical);
  await settled();
  expect(none.container.textContent).toBe(
    'These figures are not available here.',
  );
  expect(ids(none.container)).toEqual([]);
  none.unmount();
  const bad = importsPacket();
  bad.entries[3]!.origin = 'KWT';
  const refused = show(bad, medical);
  await settled();
  expect(refused.container.textContent).toBe(
    'We could not read these figures.',
  );
  expect(ids(refused.container)).toEqual([]);
  refused.unmount();
  const p = licencesPacket(undefined, [0, 2, 7, 15]);
  withhold(p, 1);
  const { container } = show(p, active);
  await settled();
  expect(container.querySelector('td .chip-num')?.textContent).toBe('0');
  expect(container.querySelectorAll('td')[1]?.textContent).toBe(
    'Source could not be verified',
  );
});

it('T9 generated rows keep each label, chip and decorative length together', async () => {
  const random = seeded(397);
  for (let pass = 0; pass < 8; pass++) {
    const choices = [...origins];
    const order = origins.map(() => {
      const name = pick(random, choices);
      choices.splice(choices.indexOf(name), 1);
      return name;
    });
    const lengths = order.map(() => Math.floor(random() * 1001));
    const p = importsPacket(order, lengths);
    const { container, unmount } = show(p, medical, pass % 2 ? 'ar' : 'en');
    await settled();
    const rows = container.querySelectorAll('tbody tr');
    expect(
      [...rows].map((row) => [
        row.getAttribute('data-row'),
        ids(row),
        bars(row),
      ]),
    ).toEqual(
      p.entries.map((row) => [
        row.origin ?? (row.kind === 'others' ? 'others' : row.period),
        row.fact_id ? [row.fact_id] : [],
        row.status === 'OK' ? [['0 0 1000 10', String(row.bar)]] : [],
      ]),
    );
    unmount();
  }
});

it('T10 table labels, hidden bars, script direction, focus and keyboard source access', async () => {
  const p = importsPacket();
  const { container, onOpen } = show(p, medical, 'ar');
  await settled();
  expect(screen.queryByRole('table', { name: /السنوات/ })).not.toBeNull();
  expect(screen.queryByRole('table', { name: /المنشأ/ })).not.toBeNull();
  expect(screen.getByText('ZZZ').closest('bdi')?.dir).toBe('ltr');
  expect(container.firstElementChild?.getAttribute('dir')).toBe('rtl');
  const svgs = container.querySelectorAll(mark);
  expect(svgs).toHaveLength(13);
  for (const bar of svgs) {
    expect(bar.getAttribute('aria-hidden')).toBe('true');
    expect(bar.getAttribute('focusable')).toBe('false');
  }
  const first = container.querySelector<HTMLButtonElement>(
    'tbody [data-fact-chip="value"]',
  )!;
  first.focus();
  expect(document.activeElement).toBe(first);
  expect(first.getAttribute('aria-label')).toMatch(/24\.1/);
  fireEvent.keyDown(first, { key: 'Enter' });
  expect(onOpen.mock.calls[0]?.[0]).toBe(p.entries[0]!.exact_fact_id);
  expect(
    [...container.querySelectorAll('button')].every(
      (b) =>
        b.tabIndex === 0 && !!(b.textContent || b.getAttribute('aria-label')),
    ),
  ).toBe(true);
});

it('T10 the frame returns the map without another request and keeps the goods', async () => {
  const p = importsPacket();
  const fetch = p.mount();
  ask(medical);
  const view = () => (
    <AnswerPage
      language="en"
      turn={getTurns().present!}
      table={table}
      onOpen={vi.fn()}
    />
  );
  const { rerender } = render(view());
  await settled();
  expect(screen.queryByRole('button', { name: 'See the map' })).not.toBeNull();
  const before = fetch.mock.calls.length;
  fireEvent.click(screen.getByRole('button', { name: 'See the map' }));
  rerender(view());
  expect(getTurns().present?.mapForward).toBe(true);
  expect(fetch.mock.calls).toHaveLength(before);
  fireEvent.click(
    screen.getByRole('button', {
      name: 'Who trades in this equipment locally?',
    }),
  );
  expect(getTurns().present?.asked).toEqual(active);
  startOver();
});

it('T5 market precision keeps the decimal even for a whole share without changing other metrics', async () => {
  const { makeBinding, makeFact, completeInput } =
    await import('../fixtures/facts');
  const { createRegistry } = await import('../../src/facts/registry');
  const { FactChip } = await import('../../src/facts/FactChip');
  for (const [unit, metricKey, shown] of [
    ['percent', 'hotel_occupancy', '43.0%'],
    ['qar_million', 'customs_import_million', '43.0'],
    ['percent', 'change_percent', '43%'],
    ['qar', 'hotel_adr', '43'],
  ] as const) {
    const fact = makeFact({ unit, value: 43 });
    const registry = createRegistry({
      ...completeInput(),
      facts: [makeBinding({ fact, metricKey })],
    });
    const v = render(
      <FactChip
        variant="value"
        size="standard"
        factId={fact.fact_id}
        registry={registry}
        language="en"
        onOpen={vi.fn()}
      />,
    );
    expect(v.container.querySelector('.chip-num')?.textContent).toBe(shown);
    v.unmount();
  }
});

it('T8 a foreign municipality or hotel measure never selects a default', () => {
  const fetch = vi.fn();
  vi.stubGlobal('fetch', fetch);
  expect(market?.marketChoice({ ...hotel, subject: 'absent' })).toBeNull();
  expect(
    market?.marketChoice({
      ...active,
      values: { ...active.values, municipality: 'absent' },
    }),
  ).toBeNull();
  expect(
    market?.marketChoice({ key: 'toString', values: { business: 'medical' } }),
  ).toBeNull();
  expect(
    market?.marketChoice({ key: 'absent', values: { business: 'medical' } }),
  ).toBeNull();
  expect(fetch).not.toHaveBeenCalled();
});

it('T7 a partial-only sheet, missing class and missing facilities have their own words', async () => {
  const p = importsPacket();
  p.body.status = 'NO_DATA';
  p.body.caveat_keys = ['missing_input'];
  p.payload.period = '';
  p.payload.entries = [p.entries[2]!];
  p.body.facts = [];
  const view = show(p, medical);
  await settled();
  expect(view.container.textContent).toContain('Incomplete year');
  expect(view.container.textContent).toContain(
    'No complete year is available.',
  );
  expect(view.container.querySelectorAll('table')).toHaveLength(1);
  expect(ids(view.container)).toEqual([]);
  view.unmount();
  const h = hotelsPacket();
  h.entries.splice(-2);
  h.facts.splice(-2);
  const next = show(h, hotel);
  await settled();
  expect(next.container.textContent).toContain(
    'Municipality counts are unavailable.',
  );
  next.unmount();
  const facilities = hotelsPacket();
  facilities.payload.entries = facilities.entries.slice(-2);
  facilities.body.facts = facilities.facts.slice(-2);
  const last = show(facilities, hotel);
  await settled();
  expect(last.container.textContent).toContain(
    'No monthly figures are available.',
  );
  expect(ids(last.container)).toHaveLength(2);
});

it('T7 refuses a source note for an unresolved figure', () => {
  type Views = typeof import('../../src/journeys/answer/market/Market');
  const modules = import.meta.glob<Views>(
    '../../src/journeys/answer/market/Market.tsx',
    { eager: true },
  );
  const Sources = Object.values(modules).at(0)?.Sources;
  const resolve = vi.fn(() => ({
    status: 'refused' as const,
    missing: 'fact' as const,
  }));
  const registry = { resolve, directionReferencers: () => [] };
  const view = render(
    Sources ? (
      <Sources
        d={{ language: 'en', onOpen: vi.fn(), registry }}
        rows={[{ status: 'OK', fact_id: 'missing' }]}
        sourceClass="Sample"
      />
    ) : null,
  );
  expect(resolve).toHaveBeenCalledWith('missing');
  expect(view.container.textContent).toBe('');
});

it('T10 count buttons use the stated unit and never announce people', async () => {
  const css = 'src/styles/answer-market.css';
  const style = document.createElement('style');
  if (existsSync(css)) style.textContent = readFileSync(css, 'utf8');
  document.head.append(style);
  try {
    for (const [p, asked, word] of [
      [licencesPacket(), active, 'Active licences'],
      [hotelsPacket(), hotel, 'Hotel apartment establishments:'],
    ] as const) {
      const v = show(p, asked);
      await settled();
      const button = screen.queryAllByRole('button', {
        name: new RegExp(word),
      })[0];
      expect(button).toBeDefined();
      expect(button?.textContent).toContain(word);
      const unit = button!.querySelector('.chip-unit');
      if (unit) expect(getComputedStyle(unit).display).toBe('none');
      expect(screen.queryByRole('button', { name: /people/i })).toBeNull();
      fireEvent.click(button!);
      const [id, registry] = v.onOpen.mock.lastCall!;
      const drawer = render(
        <SourceChainDrawer
          language="en"
          factId={id}
          registry={registry}
          onClose={vi.fn()}
        />,
      );
      const sourceUnit = drawer.container.querySelector(
        '[data-part="chip"] .chip-unit',
      );
      if (sourceUnit) expect(getComputedStyle(sourceUnit).display).toBe('none');
      drawer.unmount();
      v.unmount();
    }
  } finally {
    style.remove();
  }
});

for (const language of ['en', 'ar'] as const) {
  const en = language === 'en';
  const label = en ? 'Hypermarkets' : 'متاجر الهايبرماركت';
  const scope = en
    ? 'This count covers the activity of running hypermarkets only. It is not a count of all food shops.'
    : 'يشمل هذا العدد نشاط إدارة وتشغيل متاجر الهايبرماركت فقط، ولا يمثل عدد جميع متاجر الأغذية.';
  const cafeScope = en
    ? 'Two published activities are shown: serving hot and cold drinks, and cafés serving hot drinks. The first is not a count of cafés.'
    : 'يظهر هنا نشاطان منشوران: تقديم المشروبات الساخنة والباردة، والمقاهي التي تقدّم المشروبات الساخنة. والأول ليس عددًا للمقاهي.';
  const { Part } = table.licences!;

  function expectCafeScope(container: HTMLElement) {
    const notes = within(container).queryAllByText(cafeScope);
    expect(notes).toHaveLength(1);
    expect(notes[0]!.matches('.market-column > p')).toBe(true);
    const first = container.querySelector('[data-fact-chip], .market-gap');
    expect(first).not.toBeNull();
    expect(notes[0]!.compareDocumentPosition(first!)).toBe(
      Node.DOCUMENT_POSITION_FOLLOWING,
    );
    const titles = [...container.querySelectorAll('h3 bdi')];
    expect(titles.map((title) => title.textContent)).toEqual([
      'تقديم المشروبات الساخنة و الباردة',
      'مقهى (تقديم المشروبات الساخنة)',
    ]);
  }

  for (const town of [undefined, '1']) {
    const municipality = town ? 'doha' : undefined;
    it.each(['button', 'typed'])(
      `Cafés T1 explains both activities once via %s for ${municipality ?? 'all'} in ${language}`,
      async (route) => {
        const p = licencesPacket(town, undefined, 'cafes');
        const key = 'licences';
        const cafe = en ? 'Cafés' : 'المقاهي';
        const view = show(p, { key, values: { municipality } }, language);
        if (route === 'button') {
          fireEvent.click(screen.getByRole('button', { name: cafe }));
          expect(view.onAsk).toHaveBeenCalledWith({
            key,
            values: { municipality, business: 'cafe' },
          });
          view.change(view.onAsk.mock.calls[0]![0]);
        } else {
          const place = en ? 'in Doha' : 'في الدوحة';
          const match = matchQuestion(town ? `${cafe} ${place}` : cafe);
          expect(match.keys).toContain(key);
          view.change({ key, values: match.values });
        }
        await settled();
        const body = view.fetch.mock.calls[0]![1].body as string;
        expect(JSON.parse(body)).toEqual({
          trade: 'cafes',
          municipality_code: town,
        });
        expect(ids(view.container)).toEqual(p.facts.map((f) => f.fact_id));
        expect(view.container.textContent).toContain(
          'Sample pub_licence_active',
        );
        expectCafeScope(view.container);
      },
    );
  }

  it.each([
    [0, 'not_published'],
    [1, 'not_published'],
    [0, 'chain_refused'],
    [1, 'chain_refused'],
  ] as const)(
    `Cafés T2 keeps the explanation with activity %i missing (%s) in ${language}`,
    async (missing, reason) => {
      const p = licencesPacket('1', undefined, 'cafes');
      withhold(p, missing);
      p.entries[missing]!.reason_key = reason;
      const values = { business: 'cafe', municipality: 'doha' };
      const { container } = show(p, { key: 'licences', values }, language);
      await settled();
      const tables = screen.getAllByRole('table');
      expect(tables).toHaveLength(2);
      const gap = tables[missing]!.querySelector('.market-gap');
      const unpublished = en
        ? 'Not published for this municipality'
        : 'لم يُنشر عدد لهذه البلدية';
      const refused = en
        ? 'Source could not be verified'
        : 'تعذّر التحقق من المصدر';
      expect(gap?.textContent).toBe(
        reason === 'not_published' ? unpublished : refused,
      );
      expect(ids(tables[1 - missing]!)).toEqual([p.facts[0]!.fact_id]);
      expectCafeScope(container);
    },
  );

  it.each(['restaurant', 'medical', 'food_shop', 'shop'])(
    `Cafés T3 keeps the correct explanation for %s in ${language}`,
    async (business) => {
      const trade = routes.licences![business];
      const p = licencesPacket('1', undefined, trade);
      const values = { business, municipality: 'doha' };
      const { container } = show(p, { key: 'licences', values }, language);
      await settled();
      expect(ids(container)).toEqual(p.facts.map((f) => f.fact_id));
      if (trade === 'food_shops')
        expect(container.textContent).toContain(scope);
      expect(container.textContent).not.toContain(cafeScope);
    },
  );

  it(`Hypermarkets T1 names the four licence trades in ${language}`, () => {
    const actions = props({ key: 'licences', values: {} }, language);
    render(<Part {...actions} />);
    const buttons = screen.getAllByRole('button');
    expect(buttons.map((button) => button.textContent)).toEqual(
      en
        ? ['Cafés', 'Restaurants', label, 'Medical equipment']
        : ['المقاهي', 'المطاعم', label, 'المعدات الطبية'],
    );
    fireEvent.click(screen.getByRole('button', { name: label }));
    expect(actions.onAsk).toHaveBeenCalledWith({
      key: 'licences',
      values: { business: 'food_shop' },
    });
  });

  it.each([undefined, 'hotel'])(
    `Hypermarkets T2 explains licence coverage for %s in ${language}`,
    (business) => {
      const asked = { key: 'licences', values: { business } };
      const { container } = render(<Part {...props(asked, language)} />);
      expect(
        container.querySelector('fieldset p, .answer-lead')?.textContent,
      ).toBe(
        en
          ? 'The active licence count covers cafés, restaurants, hypermarkets and medical equipment in the listed municipalities. Change the activity or municipality to see a covered group.'
          : 'تشمل أعداد الرخص السارية المقاهي والمطاعم ومتاجر الهايبرماركت والمعدات الطبية في البلديات المدرجة. يمكن تغيير النشاط أو البلدية لعرض فئة مشمولة.',
      );
    },
  );

  for (const business of ['food_shop', 'shop']) {
    it.each([
      [undefined, undefined],
      ['1', 'doha'],
      ['5', 'daayen'],
    ] as const)(
      `Hypermarkets T3 scopes ${business} before figures or gaps for %s in ${language}`,
      async (town, municipality) => {
        const p = licencesPacket(town, undefined, 'food_shops');
        if (town === '5') {
          p.body.status = 'NO_DATA';
          p.payload.period = '';
        }
        const asked = { key: 'licences', values: { business, municipality } };
        const { container, fetch } = show(p, asked, language);
        await settled();
        expect(JSON.parse(fetch.mock.calls[0]![1].body as string)).toEqual({
          trade: 'food_shops',
          municipality_code: town,
        });
        expect(ids(container)).toEqual(p.facts.map((fact) => fact.fact_id));
        const first = container.querySelector('[data-fact-chip], .market-gap');
        expect(first).not.toBeNull();
        if (town === '5')
          expect(first?.classList.contains('market-gap')).toBe(true);
        const notes = screen.queryAllByText(scope, { selector: 'p' });
        expect(notes).toHaveLength(1);
        expect(notes[0]!.compareDocumentPosition(first!)).toBe(
          Node.DOCUMENT_POSITION_FOLLOWING,
        );
      },
    );

    it(`Hypermarkets T5 no broader label on the ${business} answer in ${language}`, async () => {
      licencesPacket(undefined, undefined, 'food_shops').mount();
      ask({ key: 'licences', values: { business } });
      try {
        const { container } = render(
          <AnswerPage
            turn={getTurns().present!}
            language={language}
            onOpen={vi.fn()}
          />,
        );
        await settled();
        expect(container.querySelector('.market-count')).not.toBeNull();
        fireEvent.click(container.querySelector('[data-action="change"]')!);
        const labels = [
          ...container.querySelectorAll('[aria-label], [title]'),
        ].flatMap((node) => [
          node.getAttribute('aria-label'),
          node.getAttribute('title'),
        ]);
        const words = [container.textContent?.replace(scope, ''), ...labels];
        expect(words.join(' ')).not.toMatch(
          /food shop|grocery|متاجر الأغذية|بقالة/iu,
        );
      } finally {
        startOver();
      }
    });
  }

  it(`Hypermarkets T3 keeps the other trades separate in ${language}`, async () => {
    for (const business of ['cafe', 'restaurant', 'medical']) {
      const p = licencesPacket('1', undefined, routes.licences![business]);
      const values = { business, municipality: 'doha' };
      const view = show(p, { key: 'licences', values }, language);
      await settled();
      expect(ids(view.container)).toEqual(p.facts.map((fact) => fact.fact_id));
      expect(view.container.textContent, business).not.toContain(scope);
      view.unmount();
    }
  });

  it.each([
    ['licences', label],
    ['places_nearby', en ? 'grocery' : 'بقالة'],
  ])(
    `Hypermarkets T4 reads and offers the right trade for %s in ${language}`,
    (key, word) => {
      const onChange = vi.fn();
      const line = (business: string) => (
        <ReadingLine
          asked={{ key, values: { business } }}
          language={language}
          onChange={onChange}
        />
      );
      const { container, rerender } = render(line('food_shop'));
      const name = en ? `Business: ${word}` : `النشاط: ${word}`;
      const change = container.querySelector('[data-action="change"]');
      expect(change?.textContent).toBe(word);
      expect(
        screen.getByRole('button', {
          name: `${en ? 'Change' : 'تغيير'} · ${name}`,
        }),
      ).toBe(change);
      expect(
        screen.getByRole('button', {
          name: `${en ? 'Remove' : 'حذف'} · ${name}`,
        }),
      ).toBe(container.querySelector('[data-action="remove"]'));
      rerender(line('shop'));
      const shop = screen.getByRole('button', {
        name: en ? 'Change · Business: shop' : 'تغيير · النشاط: متجر',
      });
      expect(shop.textContent).toBe(en ? 'shop' : 'متجر');
      fireEvent.click(shop);
      const choice = screen.getByRole('button', { name: word });
      expect(choice.textContent).toBe(word);
      fireEvent.click(choice);
      expect(onChange).toHaveBeenCalledWith(
        { key, values: { business: 'food_shop' } },
        'change:business',
      );
    },
  );
}
