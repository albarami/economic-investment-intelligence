// @vitest-environment jsdom
import { createHash } from 'node:crypto';
import { act, cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import * as sheets from '../../src/api/sheets';
import answers from '../fixtures/sheet-answers.json';
import { SourceChainDrawer } from '../../src/facts/SourceChainDrawer';
import type { FactRegistry } from '../../src/facts/registry';
import { hasText, text, type Language } from '../../src/i18n';
import { AnswerPage } from '../../src/journeys/answer/AnswerPage';
import type { Asked } from '../../src/journeys/answer/contract';
import { ask, startOver, useTurns } from '../../src/journeys/answer/turns';
import {
  ages,
  captionShows,
  changes,
  first,
  issued,
  last,
  pay,
  recorded,
  refused,
  residents,
  salaries,
  sheet,
} from '../support/sheets';

afterEach(() => {
  cleanup();
  startOver();
  vi.unstubAllGlobals();
});
const chips = '[data-fact-chip="value"]';
const panel = () => document.querySelector('[data-part="answer-body"]')!;
const choices = (kind: string) =>
  panel().querySelector<HTMLSelectElement>(
    'select[data-choice="' + kind + '"]',
  );
const reasons = [
  'missing_input',
  'chain_refused',
  'source_missing',
  'period_incomplete',
  'not_published',
  'no_shared_month',
  'openings_not_published_for_activity',
  'no_workers_published',
  'table_form_unknown',
  'workers_differ',
  'age_groups_unknown',
];
const langs = ['en', 'ar'] as const;
const known: Record<string, Asked> = {
  [issued]: {
    key: issued,
    values: { business: 'restaurant', municipality: 'doha' },
  },
  [ages]: { key: ages, values: {} },
  [pay]: { key: pay, values: {} },
};
const open = vi.fn<(id: string, r: FactRegistry) => void>();
function Page({ language }: { language: Language }) {
  const turn = useTurns().present;
  return turn && <AnswerPage turn={turn} language={language} onOpen={open} />;
}
async function show(
  p: Pick<ReturnType<typeof sheet>, 'mount'>,
  key: string,
  language: Language,
  asked = known[key]!,
) {
  open.mockClear();
  const fetch = p.mount();
  ask(asked);
  await act(async () => {
    render(<Page language={language} />);
  });
  return fetch;
}
function word(lang: Language, suffix: string) {
  const key = 'market.sheet.' + suffix;
  expect(hasText(key), key).toBe(true);
  return hasText(key) ? text(lang, key) : '';
}
function row(kind: string) {
  return panel().querySelector('[data-row="' + kind + '"]');
}

for (const language of langs) {
  it('explains each residents source refusal in ' + language, async () => {
    const p = refused(ages);
    p.payload.period = '2025';
    Object.assign(p.entries[0]!, {
      period: '2025',
      reason_key: 'source_missing',
    });
    p.payload.age_period = '2024';
    Object.assign(p.entries[1]!, {
      period: '2024',
      age_group: '0 +',
      reason_key: 'chain_refused',
    });
    await show(p, ages, language);
    expect(row('country_year')?.querySelector('.market-gap')?.textContent).toBe(
      language === 'en'
        ? 'This figure has no source file of its own, so it is not shown.'
        : 'لا يوجد ملف مصدر خاص بهذا الرقم، لذلك لا يُعرض.',
    );
    expect(row('age')?.querySelector('.market-gap')?.textContent).toBe(
      word(language, 'chain_refused'),
    );
    expect(word(language, 'source_missing')).not.toBe(
      word(language, 'chain_refused'),
    );
    expect(panel().querySelector(chips)).toBeNull();
  });
  it('T3 gives every closed reason its sentence in ' + language, () => {
    for (const reason of reasons) {
      const sentence = word(language, reason);
      expect(sentence, reason).toMatch(
        language === 'ar' ? /\p{Script=Arabic}/u : /[A-Za-z]/,
      );
    }
  });
  it.each([issued, ages, pay])(
    'T3 keeps the subject and gaps on an entirely refused %s in ' + language,
    async (key) => {
      const p = refused(key);
      await show(p, key, language, {
        key,
        values: key === issued ? { business: 'restaurant' } : {},
      });
      expect(panel().querySelectorAll('.market-gap')).toHaveLength(
        p.entries.length,
      );
      for (const e of p.entries)
        expect(panel().textContent).toContain(
          word(language, e.reason_key as string),
        );
      expect(panel().querySelector('[data-sheet-lead]')?.textContent).toMatch(
        /\S/,
      );
      expect(panel().querySelector(chips)).toBeNull();
    },
  );
  it.each([issued, ages, pay])(
    'T4 one dated, traceable chip per fact on %s in ' + language,
    async (key) => {
      const p =
        key === issued
          ? changes()
          : key === pay
            ? salaries('managers')
            : residents();
      await show(
        p,
        key,
        language,
        key === pay ? { key, values: {}, subject: 'managers' } : known[key]!,
      );
      const list = [...panel().querySelectorAll(chips)];
      expect(list).toHaveLength(p.facts.length);
      const bars = [...panel().querySelectorAll('.market-bar rect')].map(
        (rect) => rect.getAttribute('width'),
      );
      expect(bars).toEqual(
        p.entries.flatMap((e) =>
          e.bar === undefined || e.kind === 'occupation_year'
            ? []
            : [String(e.bar)],
        ),
      );
      for (const f of p.facts) {
        const chip = list.find(
          (c) => c.getAttribute('data-fact-id') === f.fact_id,
        );
        expect(chip?.getAttribute('data-state')).toBe('ready');
        expect(
          chip
            ?.closest('tr')
            ?.querySelector('[data-record="' + f.period + '"]'),
        ).toBeTruthy();
        fireEvent.click(chip!);
        const [id, registry] = open.mock.lastCall!;
        expect(id).toBe(f.fact_id);
        const drawer = render(
          <SourceChainDrawer
            factId={id}
            registry={registry}
            language={language}
            onClose={vi.fn()}
          />,
        );
        expect(captionShows(drawer.container, f, language)).toBe(true);
        drawer.unmount();
        expect(registry.resolve(id)).toMatchObject({
          status: 'ready',
          binding: { fact: f },
        });
      }
      const copy = panel().cloneNode(true) as HTMLElement;
      copy
        .querySelectorAll('[data-fact-chip],select')
        .forEach((n) => n.remove());
      expect(copy.textContent).not.toMatch(/\p{Nd}|\bnet\b|صافي/u);
    },
  );
  it(
    'T5 keeps the two series, marked months and both cancellation totals distinct in ' +
      language,
    async () => {
      const p = changes();
      await show(p, issued, language);
      const rows = [...panel().querySelectorAll('tr[data-row]')];
      expect(rows.map((r) => r.getAttribute('data-row'))).toEqual(
        p.entries.map((e) => e.kind),
      );
      for (const [i, r] of rows.entries()) {
        const entry = p.entries[i]!;
        expect(r.textContent).toContain(word(language, entry.kind as string));
        if (entry.bulk === true)
          expect(r.textContent).toContain(word(language, 'bulk'));
        else if (entry.kind === 'cancelled_month')
          expect(r.textContent).not.toContain(word(language, 'bulk'));
        if (entry.status === 'NO_DATA')
          expect(r.textContent).toContain(word(language, 'not_published'));
        if (entry.months)
          for (const date of [first, last, '2024-07'])
            expect(
              r.querySelector('[data-record="' + date + '"]'),
            ).toBeTruthy();
      }
      expect(panel().querySelector('[data-record="5610101"]')).toBeTruthy();
      expect(panel().textContent).not.toMatch(
        /net|minus|less cancelled|صافي|الفرق بين|معدل الإغلاق/iu,
      );
    },
  );
  it(
    'opens the own count of a marked month, never the total without it, in ' +
      language,
    async () => {
      const p = changes();
      const own = p.entries.find((e) => e.bulk === true)!;
      const total = p.entries.find((e) => e.kind === 'cancelled_without_bulk')!;
      expect(own.period).toBe(last);
      expect(own.fact_id).not.toBe(total.fact_id);
      await show(p, issued, language);
      const marked = row('cancelled_without_bulk')!.querySelector(
        '.sheet-bulk [data-record="' + last + '"]',
      )!;
      fireEvent.click(marked.closest('button') ?? marked);
      expect(open.mock.calls.map(([id]) => id)).toEqual([own.fact_id]);
      open.mockClear();
      const left = [
        ...row('cancelled_without_bulk')!.querySelectorAll('details'),
      ].at(-1)!;
      const wanted = [];
      for (const date of total.missing as string[]) {
        const chip = left.querySelector('[data-record="' + date + '"]')!;
        fireEvent.click(chip.closest('button') ?? chip);
        const month = p.entries.find(
          (e) => e.kind === 'cancelled_month' && e.period === date,
        )!;
        if (month.status === 'OK') wanted.push(month.fact_id);
      }
      expect(wanted).toContain(own.fact_id);
      expect(open.mock.calls.map(([id]) => id)).toEqual(wanted);
    },
  );
  it(
    'gives a marked month no link where its own row is not in the answer in ' +
      language,
    async () => {
      const p = changes();
      const at = p.entries.findIndex((e) => e.bulk === true);
      const [own] = p.entries.splice(at, 1);
      p.facts.splice(
        p.facts.findIndex((f) => f.fact_id === own!.fact_id),
        1,
      );
      await show(p, issued, language);
      const marked = row('cancelled_without_bulk')!.querySelector(
        '.sheet-bulk [data-record="' + last + '"]',
      )!;
      fireEvent.click(marked.closest('button') ?? marked);
      expect(marked.textContent).not.toBe('');
      expect(open).not.toHaveBeenCalled();
    },
  );
  it(
    'T6 keeps the survey and both age publications on their own years in ' +
      language,
    async () => {
      await show(residents(), ages, language);
      for (const [kind, year] of [
        ['country_year', '2025'],
        ['age', '2024'],
        ['age_sex', '2023'],
      ] as const) {
        expect(
          row(kind)
            ?.querySelector('[data-kind="calendar_year"]')
            ?.getAttribute('data-record'),
        ).toBe(year);
      }
      expect(row('age')?.querySelector('[data-record="0 +"]')).toBeTruthy();
      expect(panel().textContent).toContain(word(language, 'independent'));
      expect(panel().textContent).not.toMatch(
        /district|drawn|حيّ|الحي|مرسوم/iu,
      );
    },
  );
  it(
    'T6 says of each age table since when the source repeats its count in ' +
      language,
    async () => {
      const remarks = () => [
        ...panel().querySelectorAll<HTMLElement>('[data-repeated-since]'),
      ];
      const p = residents();
      Object.assign(p.payload, { age_since: '2020', sex_since: '2021' });
      await show(p, ages, language);
      expect(remarks()).toHaveLength(2);
      for (const [index, kind, year, shown] of [
        [0, 'age', '2020', '2024'],
        [1, 'age_sex', '2021', '2023'],
      ] as const) {
        const remark = remarks()[index]!;
        const group = remark.closest('.market-group')!;
        expect(
          group.querySelector('[data-row]')?.getAttribute('data-row'),
        ).toBe(kind);
        const mark = remark.querySelector('[data-kind="calendar_year"]')!;
        expect(mark.getAttribute('data-record')).toBe(year);
        // One sentence and its year: equal figures prove no more than that.
        expect(remark.textContent).toBe(
          word(language, 'repeatedSince') + ' ' + year,
        );
        // The year of the rows stays the year the source gives.
        expect(
          row(kind)
            ?.querySelector('[data-kind="calendar_year"]')
            ?.getAttribute('data-record'),
        ).toBe(shown);
        const button = mark.closest('button') ?? mark.querySelector('button');
        fireEvent.click(button!);
        expect(open.mock.lastCall?.[0]).toBe(
          p.entries.find((e) => e.kind === kind)!.fact_id,
        );
      }
    },
  );
  it(
    'T6 stays silent when no year repeats or no age figure is shown in ' +
      language,
    async () => {
      await show(residents(), ages, language);
      expect(panel().querySelector('[data-repeated-since]')).toBeNull();
      cleanup();
      startOver();
      const p = residents();
      Object.assign(p.payload, { age_since: '2020', sex_since: '' });
      for (const e of p.entries)
        if (e.kind === 'age') {
          for (const key of [
            'fact_id',
            'share_fact_id',
            'bar',
            'from_age',
            'to_age',
          ])
            delete e[key];
          Object.assign(e, { status: 'NO_DATA', reason_key: 'chain_refused' });
        }
      const kept = new Set(p.entries.map((e) => e.fact_id));
      p.facts.splice(
        0,
        p.facts.length,
        ...p.facts.filter((f) => kept.has(f.fact_id)),
      );
      await show(p, ages, language);
      expect(row('age_sex')?.querySelector(chips)).toBeTruthy();
      expect(panel().querySelector('[data-repeated-since]')).toBeNull();
    },
  );
  it(
    'T7 puts the activity table only in the national pay drawer with its own evidence in ' +
      language,
    async () => {
      const p = salaries(null, 'OK');
      await show(p, pay, language);
      const other = p.facts.at(-1)!;
      expect(panel().textContent).toContain(
        language === 'en' ? 'Pay by occupation' : 'الأجور حسب المهنة',
      );
      expect(
        panel().querySelector('[data-fact-id="' + other.fact_id + '"]'),
      ).toBeNull();
      expect(panel().textContent).not.toMatch(
        /gender|female|male|company|district|municipality|رجال|نساء|الجنس|البلدية|شركة/iu,
      );
      fireEvent.click(row('country')!.querySelector(chips)!);
      const [factId, registry] = open.mock.lastCall!;
      const view = render(
        <SourceChainDrawer
          factId={factId}
          registry={registry}
          language={language}
          onClose={vi.fn()}
        />,
      );
      expect(view.container.textContent).toContain(
        word(language, 'disagreement'),
      );
      expect(
        view.container
          .querySelector('[data-other-table] ' + chips)
          ?.getAttribute('data-fact-id'),
      ).toBe(other.fact_id);
      expect(
        view.container.querySelector('[data-other-table] [data-part="source"]')
          ?.textContent,
      ).toContain('Sample wage_act');
      expect(
        captionShows(
          view.container.querySelector('[data-other-table]')!,
          { fact_id: other.fact_id, period: '2025' },
          language,
        ),
      ).toBe(true);
      view.rerender(
        <SourceChainDrawer
          factId={p.facts[1]!.fact_id}
          registry={registry}
          language={language}
          onClose={vi.fn()}
        />,
      );
      expect(view.container.querySelector('[data-other-table]')).toBeNull();
    },
  );
  it(
    'T7 explains each missing second table and stays silent if absent in ' +
      language,
    async () => {
      for (const reason of [
        'workers_differ',
        'chain_refused',
        'table_form_unknown',
        'missing_input',
        'not_published',
        undefined,
      ]) {
        const p = salaries(null, reason);
        await show(p, pay, language);
        expect(row('country')).toBeTruthy();
        fireEvent.click(row('country')!.querySelector(chips)!);
        const [factId, registry] = open.mock.lastCall!;
        const view = render(
          <SourceChainDrawer
            factId={factId}
            registry={registry}
            language={language}
            onClose={vi.fn()}
          />,
        );
        const other = view.container.querySelector('[data-other-table]');
        if (reason)
          expect(other?.textContent).toContain(word(language, reason));
        else expect(other).toBeNull();
        cleanup();
        startOver();
      }
    },
  );
}

it.each([issued, ages, pay])(
  'T8 changes %s in place and Back restores the last choice, even during loading',
  async (key) => {
    const occupation = key === pay;
    const kind = occupation
      ? 'occupation'
      : key === issued
        ? 'trade'
        : 'municipality';
    const initial = occupation
      ? salaries()
      : key === ages
        ? residents()
        : changes();
    await show(initial, key, 'en');
    expect(choices(kind)).toBeTruthy();
    const choose = (value: string) =>
      fireEvent.change(choices(kind)!, { target: { value } });
    const slow = occupation
      ? salaries('managers')
      : key === ages
        ? residents('1')
        : changes('1', 'food_shops');
    const held = slow.mount();
    let finish!: () => void;
    const gate = new Promise<void>((resolve) => {
      finish = resolve;
    });
    vi.stubGlobal('fetch', async (path: string, init: RequestInit) => {
      const result = await held(path, init);
      await gate;
      return result;
    });
    const earlier = occupation ? 'managers' : key === ages ? '1' : 'food_shop';
    choose(earlier);
    expect(panel().querySelector('[data-market-state="loading"]')).toBeTruthy();
    const last = occupation ? 'clerks' : key === ages ? '2' : 'restaurant';
    const quick = occupation
      ? salaries('clerks')
      : key === ages
        ? residents('2')
        : changes();
    const fetch = quick.mount();
    await act(async () => {
      choose(last);
    });
    expect(JSON.parse(fetch.mock.calls[0]![1].body as string)).toEqual(
      occupation
        ? { occupation: last }
        : key === ages
          ? { municipality_code: last }
          : { trade: 'restaurants', municipality_code: '1' },
    );
    const shown = () =>
      [...panel().querySelectorAll(chips)].map((c) =>
        c.getAttribute('data-fact-id'),
      );
    expect(shown()).toEqual(quick.facts.map((f) => f.fact_id));
    await act(async () => {
      finish();
    });
    expect(choices(kind)?.value).toBe(last);
    expect(shown()).toEqual(quick.facts.map((f) => f.fact_id));
    slow.mount();
    await act(async () => {
      fireEvent.click(document.querySelector('[data-action="answer-back"]')!);
    });
    expect(choices(kind)?.value).toBe(earlier);
    expect(shown()).toEqual(slow.facts.map((f) => f.fact_id));
  },
);

it.each(['success', 'refusal', 'leave'])(
  'G11 stops the previous card on a change or departure before a late %s',
  async (reply) => {
    const first = residents();
    const fetch = first.mount();
    const gate = Promise.withResolvers<void>();
    vi.stubGlobal('fetch', async (path: string, init: RequestInit) => {
      const response = await fetch(path, init);
      if (!path.endsWith('/lineage')) return response;
      await gate.promise;
      return reply === 'refusal' ? { ...response, ok: false } : response;
    });
    ask(known[ages]!);
    await act(async () => {
      render(<Page language="en" />);
    });
    const started = fetch.mock.calls.length;
    expect(started).toBeGreaterThan(2);
    const next = residents('2');
    const current = next.mount();
    if (reply === 'leave') cleanup();
    else {
      await act(async () => {
        fireEvent.change(choices('municipality')!, { target: { value: '2' } });
      });
      expect(choices('municipality')?.value).toBe('2');
      expect(
        [...panel().querySelectorAll(chips)].map((c) =>
          c.getAttribute('data-fact-id'),
        ),
      ).toEqual(next.facts.map((f) => f.fact_id));
    }
    const requests = current.mock.calls.length;
    const before = document.body.innerHTML;
    await act(async () => {
      gate.resolve();
    });
    expect(document.body.innerHTML).toBe(before);
    expect(fetch.mock.calls).toHaveLength(started);
    expect(current.mock.calls).toHaveLength(requests);
    for (const [, options] of fetch.mock.calls.slice(2)) {
      expect(options.signal?.aborted).toBe(true);
    }
  },
);

const sizes = 'sizes of a pair';
const marked = 'marked transit';
const examples = ['transit', 'transit of a mode', marked, sizes] as const;
type Example = (typeof examples)[number];
type Fields = Record<string, unknown>;

function sample(name: Example) {
  const answer = structuredClone(answers[name]);
  const body = answer.body;
  const payload: Fields = body.payload;
  const rows: Fields[] = body.payload.entries;
  const load = () => {
    if (name === sizes) {
      expect(sheets).toHaveProperty('loadSizes');
      return sheets.loadSizes('561');
    }
    expect(sheets).toHaveProperty('loadRiders');
    return sheets.loadRiders(
      name === marked ? 'bus' : name === 'transit' ? undefined : 'metro',
    );
  };
  return { answer, body, payload, rows, load };
}
type Sample = ReturnType<typeof sample>;

async function refuses(
  name: Example,
  reason: string,
  change: (packet: Sample) => void,
) {
  const p = sample(name);
  change(p);
  recorded(p.answer).mount();
  await expect(p.load(), name).rejects.toThrow(new RegExp('^' + reason + '$'));
}

// Enumerate the wire variants, including every field of every recorded row.
// A gap cannot have a figure, a flag or a bar. A change never has a bar.
it.each(examples)('T3 closed fields of %s', async (name) => {
  const { rows } = sample(name);
  for (const [i, r] of rows.entries()) {
    const extras = ['extra'];
    if (r.status === 'NO_DATA') extras.push('flag', 'bar', 'fact_id');
    if (r.kind === 'change') extras.push('bar');
    for (const extra of extras)
      await refuses(name, 'chain_refused', (p) => {
        p.rows[i]![extra] = extra === 'flag' ? 'far_from_neighbours' : 1;
      });
    for (const key of Object.keys(r))
      await refuses(
        name,
        key === 'kind'
          ? 'kind'
          : key === 'status'
            ? 'row_status'
            : key === 'reason_key'
              ? 'reason'
              : 'chain_refused',
        (p) => {
          delete p.rows[i]![key];
        },
      );
  }
  for (const key of Object.keys(sample(name).payload))
    await refuses(name, 'chain_refused', (p) => {
      delete p.payload[key];
    });
  await refuses(name, 'chain_refused', (p) => {
    p.payload.extra = null;
  });
});

it.each(examples)('T3 bars, kinds and chronology of %s', async (name) => {
  await refuses(name, 'entries', (p) => {
    p.payload.entries = [];
  });
  await refuses(name, 'kind', (p) => {
    p.rows[0]!.kind = 'other';
  });
  await refuses(name, 'row_status', (p) => {
    p.rows[0]!.status = 'ok';
  });
  for (const [i, row] of sample(name).rows.entries()) {
    if (row.status === 'NO_DATA')
      await refuses(name, 'reason', (p) => {
        p.rows[i]!.reason_key = 'other';
      });
    if ('bar' in row)
      for (const invalid of [-1, 1001, 0.5, null, '45'])
        await refuses(name, 'bar', (p) => {
          p.rows[i]!.bar = invalid;
        });
  }
  const start = name === sizes ? 2 : 0;
  await refuses(name, 'duplicate_row', (p) => {
    p.rows[start]!.period = p.rows[start + 1]!.period;
  });
  await refuses(name, 'period_order', (p) => {
    p.rows.splice(start + 1, 2, p.rows[start + 2]!, p.rows[start + 1]!);
  });
  await refuses(name, 'period_order', (p) => {
    p.rows.splice(start + 1, 1);
  });
  await refuses(name, 'period_order', (p) => {
    p.rows[start + 1]!.period = '2024-13';
  });
  await refuses(name, 'structure', (p) => {
    p.rows.pop();
  });
  await refuses(name, 'binding', ({ answer }) => {
    answer.chains[1]!.binding.qualifiers.period = 'other';
  });
  await refuses(name, 'identity', ({ rows, body }) => {
    rows[0]!.fact_id = body.facts[0]!.fact_id = 'f_' + 'a'.repeat(32);
  });
  await refuses(name, 'pay_source', ({ answer }) => {
    const first = answer.chains[0]!;
    first.lineage.sourceIds = ['other'];
    first.sources[0]!.sourceId = 'other';
  });
  await refuses(name, 'fact_fields', ({ body }) => {
    body.facts[0]!.caveat_keys = ['other'];
  });
});

it('T3 checks the requested mode, both ends, mark, years and change month', async () => {
  expect(sheets).toHaveProperty('loadRiders');
  recorded(answers.transit).mount();
  for (const bad of ['other', null, 1, ['bus']])
    await expect(async () => sheets.loadRiders(bad as 'bus')).rejects.toThrow(
      /^request$/,
    );
  await refuses(marked, 'period_order', (p) => {
    const gap = p.rows.find((r) => r.status === 'NO_DATA')!;
    gap.period = [gap.period];
  });
  await refuses(marked, 'selection', (p) => {
    p.payload.mode = 'metro';
  });
  await refuses(marked, 'span', (p) => {
    p.payload.first = '2024-02';
  });
  await refuses(marked, 'span', (p) => {
    p.payload.last = '2026-03';
  });
  await refuses(marked, 'mode', (p) => {
    p.rows[0]!.mode = 'other';
  });
  await refuses('transit', 'mode', (p) => {
    p.rows.find((r) => r.kind === 'mode')!.mode = 'other';
  });
  await refuses('transit', 'structure', (p) => {
    p.rows.splice(
      p.rows.findIndex((r) => r.kind === 'mode'),
      1,
    );
  });
  await refuses(marked, 'flag', (p) => {
    p.rows[0]!.flag = 'high';
  });
  await refuses(marked, 'fact_fields', (p) => {
    p.rows[0]!.flag = 'far_from_neighbours';
  });
  await refuses(marked, 'year_order', (p) => {
    p.rows.find((r) => r.kind === 'year')!.period = '2023';
  });
  await refuses(marked, 'last_month', (p) => {
    p.rows.at(-1)!.period = '2025-01';
  });
  await refuses(marked, 'against', (p) => {
    p.rows.at(-1)!.against = '2025-01';
  });
  await refuses(marked, 'reason', (p) => {
    p.rows.find((r) => r.status === 'NO_DATA')!.reason_key = 'no_earlier_month';
  });
});

it('T3 checks hotel survey table, selected activity, bands and year', async () => {
  expect(sheets).toHaveProperty('loadSizes');
  recorded(answers[sizes]).mount();
  for (const bad of ['other', null, undefined, 561, ['561']])
    await expect(async () => sheets.loadSizes(bad as '561')).rejects.toThrow(
      /^request$/,
    );
  await refuses(sizes, 'selection', (p) => {
    p.payload.table_code = 'other';
  });
  await refuses(sizes, 'selection', (p) => {
    p.payload.activity = 'other';
  });
  await refuses(sizes, 'selection', (p) => {
    p.payload.activity = '551';
  });
  await refuses(sizes, 'band', (p) => {
    p.rows[0]!.band = 'other';
  });
  await refuses(sizes, 'band', (p) => {
    p.rows.splice(0, 2, p.rows[1]!, p.rows[0]!);
  });
  await refuses(sizes, 'size_period', (p) => {
    p.rows[0]!.period = '2019';
  });
  await refuses(sizes, 'size_period', (p) => {
    p.rows.at(-1)!.period = '2019';
  });
  await refuses(sizes, 'size_period', (p) => {
    p.payload.period = '2031';
  });
  await refuses(sizes, 'chain_refused', (p) => {
    p.rows.at(-1)!.bar = 1;
  });
});

function emptySurvey(activity = '551') {
  const period = '2024';
  const table_code = 'sec_hr_size';
  const p = sheet('business_size_sheet', { activity, table_code, period });
  const gap = { status: 'NO_DATA', reason_key: 'no_denominator', period };
  for (const band of ['under_10', '10_or_more'])
    p.entries.push({ kind: 'size', band, ...gap });
  function count(metric: string) {
    const id = p.add(
      'pub_establishment_size',
      metric,
      period,
      'count',
      0,
      { activity, size_class: 'all', table_code },
      ['calculated', 'named_table'],
    );
    p.chains.get(id)!.sources[0]!.datasetOrPage = 'Invented hotel survey';
    return id;
  }
  p.entries.push(
    {
      kind: 'year',
      status: 'OK',
      period,
      bar: 0,
      fact_id: count('size_establishments'),
      exact_fact_id: count('size_employees'),
    },
    { kind: 'per_establishment', ...gap },
  );
  return p;
}

it('T3 rejects one unknown withheld band without relying on fact identities', async () => {
  const p = emptySurvey();
  p.entries[0]!.band = 'other';
  p.mount();
  expect(sheets).toHaveProperty('loadSizes');
  await expect(sheets.loadSizes('551')).rejects.toThrow(/^band$/);
});

it.each(['unit_unconfirmed', 'size_class_unknown', 'period_incomplete'])(
  'T3 keeps a whole survey failure %s out of a complete year',
  async (reason) => {
    const p = emptySurvey();
    p.entries[0]!.reason_key = reason;
    p.mount();
    expect(sheets).toHaveProperty('loadSizes');
    await expect(sheets.loadSizes('551')).rejects.toThrow(/^survey_gap$/);
  },
);

it('T3 rejects a completed year after the selected year', async () => {
  await refuses(sizes, 'survey_gap', (p) => {
    p.rows.splice(-1, 0, {
      kind: 'year',
      period: '2023',
      status: 'NO_DATA',
      reason_key: 'no_denominator',
    });
  });
});

it('T3 accepts the abbreviated missing transport result alone', async () => {
  const p = sheet('transit_sheet', {});
  Object.assign(p.body, { status: 'NO_DATA', caveat_keys: ['missing_input'] });
  p.entries.push({ status: 'NO_DATA', reason_key: 'missing_input' });
  p.mount();
  expect(sheets).toHaveProperty('loadRiders');
  await expect(sheets.loadRiders()).resolves.toHaveProperty('payload', null);
  p.entries[0]!.reason_key = 'table_form_unknown';
  await expect(sheets.loadRiders()).rejects.toThrow(/^missing_input$/);
});

it('T3 a fall belongs to transit_users_change alone', async () => {
  const p = sample(marked);
  recorded(p.answer).mount();
  expect(p.body.facts.at(-1)!.value).toBe(-13);
  await expect(p.load()).resolves.toHaveProperty('payload', p.payload);
  for (const [name, metric] of [
    [marked, 'transit_users'],
    [sizes, 'size_employees'],
    [sizes, 'size_establishments'],
    ['transit', 'transit_users_year'],
  ] as const) {
    await refuses(name, 'fact_value', ({ answer, body }) => {
      const index = answer.chains.findIndex(
        (c) => c.binding.metricKey === metric,
      );
      body.facts[index]!.value = -1;
    });
  }
  for (const value of [-101, 1.5, Number.MAX_SAFE_INTEGER + 1])
    await refuses(marked, 'fact_value', ({ body }) => {
      body.facts.at(-1)!.value = value;
    });
  for (const value of [100.1, 1.23, -1])
    await refuses(sizes, 'fact_value', ({ body }) => {
      body.facts[2]!.value = value;
    });
  await refuses(sizes, 'fact_value', ({ body }) => {
    body.facts.at(-1)!.value = 1.23;
  });
  await refuses(sizes, 'fact_value', ({ body }) => {
    body.facts[3]!.value = 101;
  });
  await refuses(sizes, 'fact_value', ({ body }) => {
    body.facts[1]!.value = 2.5;
  });
});

it('T3 still refuses negative pay', async () => {
  const p = salaries();
  p.facts[0]!.value = -1;
  p.mount();
  await expect(sheets.loadPay()).rejects.toThrow(/^fact_value$/);
});

it.each(examples)('T3 refuses malformed whole answers for %s', async (name) => {
  const survey = name === sizes;
  const bare = (p: Sample) => {
    Object.assign(p.body, {
      status: 'NO_DATA',
      facts: [],
      caveat_keys: ['missing_input'],
    });
    Object.assign(
      p.payload,
      survey
        ? { table_code: null, activity: null, period: null }
        : { first: '', last: '' },
    );
    p.payload.entries = [{ status: 'NO_DATA', reason_key: 'missing_input' }];
  };
  await refuses(name, 'reason', (p) => {
    bare(p);
    (p.payload.entries as Fields[])[0]!.reason_key = 'other';
  });
  await refuses(name, 'closed_sheet', (p) => {
    bare(p);
    if (survey) p.payload.activity = '561';
    else p.payload.last = '2023-04';
  });
  await refuses(name, 'caveats', (p) => {
    bare(p);
    p.body.caveat_keys = ['chain_refused'];
  });
  if (survey)
    await refuses(name, 'chain_refused', (p) => {
      bare(p);
      Object.assign(p.body, { payload: { entries: p.payload.entries } });
    });
  else {
    await refuses(name, 'span', (p) => {
      p.payload.first = 1;
    });
    await refuses(name, 'year_order', (p) => {
      p.rows.splice(-2, 1);
    });
  }
});

const ridersKey = 'transit_users';
const sizesKey = 'activity_profile';
const surveyChoice = (activity: string) => ({
  table_code: 'sec_hr_size',
  activity,
});

function checkUnit(chip: Element, unit: string, metric: string, ar: boolean) {
  if (unit === 'count') {
    const noun =
      metric === 'size_establishments'
        ? ar
          ? 'منشأة'
          : 'establishments'
        : metric === 'size_employees'
          ? ar
            ? 'موظفًا'
            : 'employees'
          : ar
            ? 'مستخدمًا'
            : 'users';
    expect(chip.textContent, metric).toContain(noun);
  }
  if (unit === 'ratio')
    expect(chip.textContent).toContain(
      ar ? 'لكل منشأة' : 'employees per establishment',
    );
}
function requestBodies(
  fetch: ReturnType<ReturnType<typeof recorded>['mount']>,
) {
  return fetch.mock.calls
    .filter(([url]) => url.startsWith('/api/tools/'))
    .map(([url, init]) => [url, JSON.parse(String(init.body))]);
}
function noCodes(root: Element) {
  const names = [...root.querySelectorAll('[aria-label],[title]')].flatMap(
    (el) => [el.getAttribute('aria-label'), el.getAttribute('title')],
  );
  expect([root.textContent, ...names].join(' ')).not.toMatch(
    /_|NO DATA|ratio|market size|customers|demand|حجم السوق|العملاء|الطلب/iu,
  );
  const copy = root.cloneNode(true) as Element;
  copy.querySelectorAll('[data-fact-chip]').forEach((el) => el.remove());
  expect(copy.textContent).not.toMatch(/\p{Nd}/u);
}

for (const language of langs) {
  const ar = language === 'ar';
  it.each([
    [marked, 'change', 'no_earlier_month'],
    [marked, 'month', 'chain_refused'],
    [sizes, 'size', 'no_denominator'],
    [sizes, 'year', 'not_published'],
  ] as const)(
    'T4 keeps the reason beside a withheld %s %s in ' + language,
    async (name, kind, reason) => {
      const { answer, body, rows } = sample(name);
      const entry = rows.find((r) => r.kind === kind && r.status === 'OK')!;
      const ids = Object.entries(entry)
        .filter(([field]) => field.endsWith('fact_id'))
        .map(([, id]) => id);
      for (let i = body.facts.length - 1; i >= 0; i--)
        if (ids.includes(body.facts[i]!.fact_id)) body.facts.splice(i, 1);
      for (const field of Object.keys(entry))
        if (field.endsWith('fact_id') || field === 'flag' || field === 'bar')
          delete entry[field];
      Object.assign(entry, { status: 'NO_DATA', reason_key: reason });
      const key = name === sizes ? sizesKey : ridersKey;
      await show(recorded(answer), key, language, {
        key,
        values: {},
        subject: name === sizes ? '561' : 'bus',
      });
      const gap = [
        ...panel().querySelectorAll('[data-row="' + kind + '"]'),
      ].find((line) =>
        line.querySelector('[data-record="' + entry.period + '"]'),
      );
      expect(gap).toBeTruthy();
      expect(gap!.textContent).toContain(word(language, reason));
      expect(gap!.querySelector(chips)).toBeNull();
      noCodes(panel());
    },
  );
  it.each(examples)(
    'T4 national figures, periods and units for %s in ' + language,
    async (name) => {
      const { answer, body, rows } = sample(name);
      const survey = name === sizes;
      const key = survey ? sizesKey : ridersKey;
      const subject =
        name === marked
          ? 'bus'
          : name === 'transit of a mode'
            ? 'metro'
            : undefined;
      const fetch = await show(recorded(answer), key, language, {
        key,
        values: survey ? { business: 'restaurant' } : {},
        subject,
      });
      expect(panel().querySelector('.publication')).toBeTruthy();
      expect(requestBodies(fetch)).toEqual([
        [
          '/api/tools/' + body.tool,
          survey ? surveyChoice('561') : subject ? { mode: subject } : {},
        ],
      ]);
      expect(panel().querySelector('[data-sheet-lead]')?.textContent).toContain(
        word(language, survey ? 'sizesLead' : 'ridersLead'),
      );
      const first = panel().querySelector('[data-headline]')!;
      expect(
        first.querySelector(
          '[data-record="' + (survey ? '2022' : '2026-02') + '"]',
        ),
      ).toBeTruthy();
      expect(first.querySelectorAll(chips)).toHaveLength(survey ? 2 : 1);
      expect(first.closest('details')).toBeNull();
      expect(panel().querySelector('.market-sources')?.textContent).toContain(
        'SYN-publisher',
      );
      if (survey) {
        for (const label of ['under_10', '10_or_more', 'activity561'])
          expect(panel().textContent).toContain(word(language, label));
      } else {
        const change = row('change')!;
        for (const value of ['2025-02', '2026-02'])
          expect(
            change.querySelector('[data-record="' + value + '"]'),
          ).toBeTruthy();
        const months = panel().querySelector('details[data-history]')!;
        expect(months.hasAttribute('open')).toBe(false);
        fireEvent.click(months.querySelector('summary')!);
        expect(months.hasAttribute('open')).toBe(true);
        expect(
          months.querySelectorAll('[data-row="month"],[data-row="all_modes"]'),
        ).toHaveLength(25);
        if (name === marked) {
          expect(first.textContent).toContain(word(language, 'farMonth'));
          expect(change.textContent).toContain(word(language, 'farIncluded'));
          expect(panel().textContent).toContain(
            word(language, 'not_published'),
          );
        } else
          expect(panel().textContent).not.toContain(word(language, 'farMonth'));
        expect(panel().textContent).toContain(
          word(language, 'period_incomplete'),
        );
      }
      expect(panel().querySelectorAll(chips)).toHaveLength(body.facts.length);
      for (const [i, f] of body.facts.entries()) {
        const chip = panel().querySelector(
          chips + '[data-fact-id="' + f.fact_id + '"]',
        )!;
        expect(chip?.getAttribute('data-state'), f.fact_id).toBe('ready');
        checkUnit(chip, f.unit, answer.chains[i]!.binding.metricKey, ar);
        fireEvent.click(chip);
        expect(open.mock.lastCall?.[0]).toBe(f.fact_id);
        expect(open.mock.lastCall?.[1].resolve(f.fact_id)).toMatchObject({
          status: 'ready',
          binding: { fact: f },
        });
      }
      for (const r of rows.filter((r) => r.bar !== undefined)) {
        const line = panel()
          .querySelector(chips + '[data-fact-id="' + r.fact_id + '"]')!
          .closest('[data-row]');
        expect(
          line?.querySelector('.market-bar rect')?.getAttribute('width'),
        ).toBe(String(r.bar));
      }
      noCodes(panel());
    },
  );

  it('T6 shows the matching hotel survey in ' + language, async () => {
    const p = emptySurvey();
    const fetch = await show(p, sizesKey, language, {
      key: sizesKey,
      values: { business: 'hotel' },
      subject: '561',
    });
    expect(requestBodies(fetch)).toEqual([
      ['/api/tools/business_size_sheet', surveyChoice('551')],
    ]);
    expect(panel().textContent).toContain(word(language, 'activity551'));
    expect(panel().querySelectorAll(chips)).toHaveLength(2);
    expect(row('per_establishment')?.textContent).toContain(
      word(language, 'no_denominator'),
    );
    noCodes(panel());
  });

  it.each([
    ['restaurant', '561'],
    ['hotel', '551'],
    ['cafe', null],
    ['clinic', null],
    ['constructor', null],
  ] as const)(
    'T6 respects a known %s business in ' + language,
    async (business, activity) => {
      const p = recorded(structuredClone(answers[sizes]));
      const fetch = await show(p, sizesKey, language, {
        key: sizesKey,
        values: { business },
      });
      if (!activity) {
        expect(panel().textContent).toContain(word(language, 'sizesOnly'));
        expect(fetch).not.toHaveBeenCalled();
        expect(panel().querySelector(chips)).toBeNull();
        expect(panel().querySelector('[data-choice="size"]')).toBeNull();
      } else {
        expect(requestBodies(fetch)).toEqual([
          ['/api/tools/business_size_sheet', surveyChoice(activity)],
        ]);
        expect(panel().textContent).toContain(
          word(language, 'activity' + activity),
        );
        // A restaurant answer must not cross into a hotel turn.
        expect(!!panel().querySelector(chips)).toBe(business === 'restaurant');
      }
      noCodes(panel());
    },
  );

  it.each(['551', '561', '562', '563'])(
    'T6 waits for an explicit %s choice in ' + language,
    async (activity) => {
      const fetch = await show(recorded(answers[sizes]), sizesKey, language, {
        key: sizesKey,
        values: {},
      });
      expect(
        panel().querySelectorAll('button[data-choice="size"]'),
      ).toHaveLength(4);
      expect(panel().textContent).toContain(word(language, 'sizesLead'));
      expect(fetch).not.toHaveBeenCalled();
      expect(panel().querySelector(chips)).toBeNull();
      noCodes(panel());
      const choice = [
        ...panel().querySelectorAll('button[data-choice="size"]'),
      ].find((b) => b.textContent === word(language, 'activity' + activity));
      await act(async () => {
        fireEvent.click(choice!);
      });
      expect(requestBodies(fetch)).toEqual([
        ['/api/tools/business_size_sheet', surveyChoice(activity)],
      ]);
      expect(!!panel().querySelector(chips)).toBe(activity === '561');
    },
  );

  it(
    'T4 selects a mode and clears it without sending null in ' + language,
    async () => {
      await show(recorded(answers.transit), ridersKey, language, {
        key: ridersKey,
        values: {},
      });
      const change = async (name: Example, mode: string) => {
        const fetch = recorded(answers[name]).mount();
        const select = choices('mode');
        expect(select).toBeTruthy();
        await act(async () => {
          fireEvent.change(select!, { target: { value: mode } });
        });
        expect(requestBodies(fetch)).toEqual([
          ['/api/tools/transit_sheet', mode ? { mode } : {}],
        ]);
        expect(panel().querySelector(chips)).toBeTruthy();
      };
      await change(marked, 'bus');
      await change('transit of a mode', 'metro');
      await change('transit', '');
    },
  );
}

const visitExamples = [
  'visits of centres',
  'visits of museums',
  'visits of a centre',
  'visits of a museum with gaps',
  'visits of a noted museum',
  'visits of incomplete museums',
  'visits of an incomplete museum',
] as const;
type VisitExample = (typeof visitExamples)[number];
const visitsKey = 'venue_visits';

/** The list that a venue is opened from: it holds the venue's own row. */
function visitList(name: VisitExample) {
  const { kind, venue_key } = answers[name].body.payload as Fields;
  const list = structuredClone(
    answers[
      kind === 'health_centres'
        ? 'visits of centres'
        : name === 'visits of an incomplete museum'
          ? 'visits of incomplete museums'
          : 'visits of museums'
    ],
  );
  const rows = list.body.payload.entries as Fields[];
  // The museum with gaps is of another recorded release than this list.
  if (!rows.some((row) => row.venue_key === venue_key))
    rows.push({
      kind: 'venue',
      venue_key,
      name_en: 'SYN-museum-9',
      name_ar: null,
      region: null,
      period: list.body.payload.period,
      status: 'NO_DATA',
      reason_key: 'period_incomplete',
      note: null,
    });
  return list;
}

function recordedVisitCard(name: VisitExample) {
  const answer = answers[name];
  const payload = answer.body.payload as Fields;
  if (payload.venue_key == null) return recorded(answer);
  const list = recorded(visitList(name));
  const series = recorded(answer);
  return {
    mount() {
      let current = list;
      const fetch = vi.fn(async (path: string, init: RequestInit) => {
        if (path === '/api/tools/visits_sheet') {
          const body = JSON.parse(String(init.body)) as Fields;
          current = body.venue_key ? series : list;
        }
        const reply =
          path === '/api/tools/visits_sheet'
            ? current.body
            : path === '/api/release'
              ? current.summary
              : current.chains.get(path.split('/')[3] ?? '');
        return {
          status: reply === undefined ? 404 : 200,
          ok:
            reply !== undefined &&
            init.credentials === 'same-origin' &&
            init.redirect === 'error',
          json: async () => structuredClone(reply),
        };
      });
      vi.stubGlobal('fetch', fetch);
      return fetch;
    },
  };
}

function visitSample(name: VisitExample) {
  const answer = structuredClone(answers[name]);
  const body = answer.body;
  const payload: Fields = body.payload;
  const rows: Fields[] = body.payload.entries;
  const kind = payload.kind as 'health_centres' | 'museums';
  const venue = payload.venue_key as string | null;
  const load = () => {
    expect(sheets).toHaveProperty('loadVisits');
    return venue ? sheets.loadVisits(kind, venue) : sheets.loadVisits(kind);
  };
  return { answer, body, payload, rows, load };
}
type VisitSample = ReturnType<typeof visitSample>;

async function visitRefuses(
  name: VisitExample,
  reason: string,
  change: (packet: VisitSample) => void,
) {
  const p = visitSample(name);
  change(p);
  recorded(p.answer).mount();
  await expect(p.load(), name).rejects.toThrow(new RegExp('^' + reason + '$'));
}

it.each(visitExamples)('T3 closed fields of %s', async (name) => {
  const { rows } = visitSample(name);
  for (const [i, r] of rows.entries()) {
    const extras = ['extra'];
    if (r.status === 'NO_DATA') extras.push('bar', 'fact_id');
    if (r.kind === 'change') extras.push('bar');
    for (const extra of extras)
      await visitRefuses(name, 'chain_refused', (p) => {
        p.rows[i]![extra] = 1;
      });
    for (const key of Object.keys(r))
      await visitRefuses(
        name,
        key === 'kind'
          ? 'kind'
          : key === 'status'
            ? 'row_status'
            : key === 'reason_key'
              ? 'reason'
              : 'chain_refused',
        (p) => {
          delete p.rows[i]![key];
        },
      );
  }
  for (const key of Object.keys(visitSample(name).payload))
    await visitRefuses(name, 'chain_refused', (p) => {
      delete p.payload[key];
    });
  await visitRefuses(name, 'chain_refused', (p) => {
    p.payload.extra = null;
  });
});

it.each(visitExamples)('T3 bars, kinds and chronology of %s', async (name) => {
  await visitRefuses(name, 'entries', (p) => {
    p.payload.entries = [];
  });
  await visitRefuses(name, 'kind', (p) => {
    p.rows[0]!.kind = 'other';
  });
  await visitRefuses(name, 'row_status', (p) => {
    p.rows[0]!.status = 'ok';
  });
  for (const [i, row] of visitSample(name).rows.entries()) {
    if (row.status === 'NO_DATA')
      await visitRefuses(name, 'reason', (p) => {
        p.rows[i]!.reason_key = 'other';
      });
    if ('bar' in row)
      for (const invalid of [-1, 1001, 0.5, null, '45'])
        await visitRefuses(name, 'bar', (p) => {
          p.rows[i]!.bar = invalid;
        });
  }
  // Without one whole year the list has no figure, so no chain to refuse.
  if (visitSample(name).body.facts.length === 0) {
    expect(name).toBe('visits of incomplete museums');
    return;
  }
  await visitRefuses(name, 'binding', ({ answer }) => {
    answer.chains[0]!.binding.qualifiers.period = 'other';
  });
  await visitRefuses(name, 'identity', ({ rows, body }) => {
    const figured = rows.find((r) => r.fact_id === body.facts[0]!.fact_id)!;
    figured.fact_id = body.facts[0]!.fact_id = 'f_' + 'a'.repeat(32);
  });
  await visitRefuses(name, 'pay_source', ({ answer }) => {
    const first = answer.chains[0]!;
    first.lineage.sourceIds = ['other'];
    first.sources[0]!.sourceId = 'other';
  });
  await visitRefuses(name, 'geography', ({ body }) => {
    body.facts[0]!.geography = { kind: 'national' };
  });
});

it('T3 checks the requested kind, venue key and the other kind', async () => {
  expect(sheets).toHaveProperty('loadVisits');
  recorded(answers['visits of centres']).mount();
  for (const bad of [undefined, null, 'other', 1, ['museums']])
    await expect(async () =>
      sheets.loadVisits(bad as 'museums'),
    ).rejects.toThrow(/^request$/);
  await expect(async () =>
    sheets.loadVisits('health_centres', 'venue:visits_museum:3'),
  ).rejects.toThrow(/^request$/);
  await expect(async () =>
    sheets.loadVisits('museums', 'venue:visits_phcc:2'),
  ).rejects.toThrow(/^request$/);
  await visitRefuses('visits of centres', 'selection', (p) => {
    p.payload.kind = 'museums';
  });
  await visitRefuses('visits of a centre', 'selection', (p) => {
    p.payload.venue_key = 'venue:visits_phcc:1';
  });
  await visitRefuses('visits of centres', 'kind', (p) => {
    p.rows[0]!.kind = 'year';
  });
  await visitRefuses('visits of a centre', 'kind', (p) => {
    p.rows[0]!.kind = 'venue';
  });
  await visitRefuses('visits of a centre', 'kind', (p) => {
    p.rows.splice(1, 0, {
      kind: 'month',
      period: '2020-01',
      status: 'NO_DATA',
      reason_key: 'not_published',
      note: null,
    });
  });
  await visitRefuses('visits of a noted museum', 'note', (p) => {
    p.rows[0]!.note = 'other';
  });
});

it('T3 a row without a year is an incomplete museum and nothing else', async () => {
  const list = 'visits of incomplete museums';
  const one = 'visits of an incomplete museum';
  for (const name of [list, one] as const) {
    const p = visitSample(name);
    recorded(p.answer).mount();
    await expect(p.load(), name).resolves.toHaveProperty('payload');
  }
  await visitRefuses(list, 'period_order', (p) => {
    p.rows[0]!.reason_key = 'not_published';
  });
  await visitRefuses(list, 'structure', (p) => {
    p.rows[0]!.period = '2024';
  });
  await visitRefuses('visits of museums', 'period_order', (p) => {
    p.payload.period = p.rows[0]!.period = '';
  });
  await visitRefuses('visits of centres', 'period_order', (p) => {
    p.payload.period = p.rows[0]!.period = '';
  });
  for (const [key, value] of [
    ['against', '2022'],
    ['period', '2023'],
  ] as const)
    await visitRefuses(
      one,
      key === 'period' ? 'against' : 'period_order',
      (p) => {
        p.rows.at(-1)![key] = value;
      },
    );
});

it('T3 the longest venue key is the longest that the server accepts', async () => {
  const key = (length: number) => 'venue:' + 'a'.repeat(length - 8) + ':1';
  expect(key(64)).toHaveLength(64);
  expect(sheets.visitKey('museums', key(64))).toBe(true);
  expect(sheets.visitKey('museums', key(65))).toBe(false);
  await expect(async () =>
    sheets.loadVisits('museums', key(65)),
  ).rejects.toThrow(/^request$/);
});

it('T3 a chain that names the source by its first word alone is refused', async () => {
  for (const name of ['visits of centres', 'visits of museums'] as const)
    await visitRefuses(name, 'pay_source', ({ answer }) => {
      for (const chain of answer.chains) {
        const short = chain.sources[0]!.sourceId.split('/')[0]!;
        expect(short).not.toBe(chain.sources[0]!.sourceId);
        chain.lineage.sourceIds = [short];
        chain.sources[0]!.sourceId = short;
      }
    });
});

it('T3 a venue key may name any source word that the server allows', async () => {
  // The release of the browser tests names its venues in this form.
  for (const name of visitExamples) {
    const p = visitSample(name);
    let words = JSON.stringify(p.answer);
    // The number of a fact is the digest of what it says, its venue included.
    for (const row of p.rows.filter((r) => r.status === 'OK')) {
      const change = row.kind === 'change';
      const id = (key: string) =>
        'f_' +
        createHash('sha256')
          .update(
            JSON.stringify({
              geography: { kind: 'public', public_code: 'place:' + key },
              metric_key: change ? 'venue_visits_change' : 'venue_visits',
              period: row.period,
              qualifiers: {
                indicator:
                  p.payload.kind === 'museums' ? 'visitors' : 'patient_visits',
              },
              release_id: p.body.release_id,
            }),
          )
          .digest('hex')
          .slice(0, 32);
      const key = String(row.venue_key ?? p.payload.venue_key);
      expect(row.fact_id).toBe(id(key));
      words = words.replaceAll(
        String(row.fact_id),
        id(key.replace(/visits_(?:phcc|museum)/, 'invented')),
      );
    }
    const renamed = JSON.parse(
      words.replaceAll(/venue:visits_(?:phcc|museum):/g, 'venue:invented:'),
    ) as typeof p.answer;
    recorded(renamed).mount();
    const { kind, venue_key: venue } = renamed.body.payload as Fields;
    const read = await sheets.loadVisits(
      kind as 'museums',
      (venue ?? undefined) as string | undefined,
    );
    expect(read.payload?.entries, name).toHaveLength(p.rows.length);
  }
  for (const bad of ['venue:Invented:1', 'venue:invented:0', 'venue::1'])
    await expect(async () => sheets.loadVisits('museums', bad)).rejects.toThrow(
      /^request$/,
    );
});

it('T3 a fall belongs to venue_visits_change alone', async () => {
  const p = visitSample('visits of a centre');
  recorded(p.answer).mount();
  expect(sheets).toHaveProperty('loadVisits');
  const change = p.body.facts.find((f) => f.unit === 'percent')!;
  change.value = -13;
  recorded(p.answer).mount();
  await expect(p.load()).resolves.toHaveProperty('payload');
  await visitRefuses('visits of a centre', 'fact_value', ({ body }) => {
    body.facts[0]!.value = -1;
  });
  await visitRefuses('visits of museums', 'fact_value', ({ body }) => {
    body.facts[0]!.value = -1;
  });
  for (const value of [-101, 1.5, Number.MAX_SAFE_INTEGER + 1])
    await visitRefuses('visits of a centre', 'fact_value', ({ body }) => {
      body.facts.find((f) => f.unit === 'percent')!.value = value;
    });
});

it('T3 accepts the abbreviated missing visits result alone', async () => {
  const p = sheet('visits_sheet', {});
  Object.assign(p.body, { status: 'NO_DATA', caveat_keys: ['missing_input'] });
  p.entries.push({ status: 'NO_DATA', reason_key: 'missing_input' });
  p.mount();
  expect(sheets).toHaveProperty('loadVisits');
  await expect(sheets.loadVisits('museums')).resolves.toHaveProperty(
    'payload',
    null,
  );
  p.entries[0]!.reason_key = 'table_form_unknown';
  await expect(sheets.loadVisits('museums')).rejects.toThrow(/^missing_input$/);
});

function visitName(
  row: Fields,
  language: Language,
): { text: string; lang?: string; dir?: string } {
  if (language === 'en') return { text: String(row.name_en) };
  if (row.name_ar) return { text: String(row.name_ar) };
  return { text: String(row.name_en), lang: 'en', dir: 'ltr' };
}

it('a venue name with a digit of either script is a reference chip', async () => {
  const list = structuredClone(answers['visits of museums']);
  const venues = (list.body.payload.entries as Fields[]).filter(
    (row) => row.kind === 'venue',
  );
  const names = ['متحف تجريبي ٣', 'متحف تجريبي 3', 'متحف تجريبي'];
  names.forEach((name, i) => (venues[i]!.name_ar = name));
  await show(recorded(list), visitsKey, 'ar', {
    key: visitsKey,
    values: {},
    subject: 'museums',
  });
  const lines = [...panel().querySelectorAll('[data-row="venue"]')];
  expect(
    names.map((name, i) => [
      lines[i]?.textContent?.includes(name),
      lines[i]?.querySelector(`[data-record="${name}"]`) != null,
    ]),
  ).toEqual([
    [true, true],
    [true, true],
    [true, false],
  ]);
});

function visitCodes(root: Element) {
  const card = root.querySelector('.publication') ?? root;
  const clone = card.cloneNode(true) as Element;
  clone.querySelectorAll('.market-sources').forEach((el) => el.remove());
  const cardNames = [...clone.querySelectorAll('[aria-label],[title]')].flatMap(
    (el) => [el.getAttribute('aria-label'), el.getAttribute('title')],
  );
  expect([clone.textContent, ...cardNames].join(' ')).not.toMatch(
    /_|NO DATA|patient_visits|name_may_continue|venue:visits|health_centres|\bmuseums\b|demand|popularity|capacity|waiting|quality|insurance|الطلب|الشعبية|السعة|الانتظار|الجودة|التأمين/iu,
  );
}

for (const language of langs) {
  const ar = language === 'ar';
  it.each(visitExamples)(
    'T4 visits figures, names, units and reasons for %s in ' + language,
    async (name) => {
      const { body, rows, payload } = visitSample(name);
      const listed = payload.venue_key == null;
      const subject = listed
        ? (payload.kind as string)
        : `${payload.kind as string}/${payload.venue_key as string}`;
      const fetch = await show(recordedVisitCard(name), visitsKey, language, {
        key: visitsKey,
        values: {},
        subject,
      });
      expect(panel().querySelector('.publication')).toBeTruthy();
      expect(requestBodies(fetch)).toEqual(
        listed
          ? [['/api/tools/visits_sheet', { kind: payload.kind }]]
          : [
              ['/api/tools/visits_sheet', { kind: payload.kind }],
              [
                '/api/tools/visits_sheet',
                { kind: payload.kind, venue_key: payload.venue_key },
              ],
            ],
      );
      const kinds = [...panel().querySelectorAll('button[data-choice="kind"]')];
      expect(kinds).toHaveLength(2);
      const chosen = kinds.find(
        (b) => b.getAttribute('aria-pressed') === 'true',
      );
      expect(chosen?.textContent).toBe(
        word(
          language,
          payload.kind === 'museums' ? 'museums' : 'healthCentres',
        ),
      );
      expect(panel().querySelector('[data-sheet-lead]')?.textContent).toContain(
        word(
          language,
          payload.kind === 'museums' ? 'museumsLead' : 'centresLead',
        ),
      );
      expect(panel().textContent).toContain(word(language, 'visitsNotPeople'));
      if (listed) {
        const venues = rows.filter((r) => r.kind === 'venue');
        expect(panel().querySelectorAll('[data-record=""]')).toHaveLength(0);
        if (payload.period) {
          // The year above the list opens the source of a figure of that year.
          const year = panel().querySelector(
            '[data-fact-chip="reference"][data-record="' +
              payload.period +
              '"]',
          );
          expect(year?.getAttribute('data-fact-id')).toBe(
            venues.find((r) => r.status === 'OK')!.fact_id,
          );
        } else
          expect(
            panel().querySelector('[data-kind="calendar_year"]'),
          ).toBeNull();
        const shown = venues.slice(0, 5);
        for (const [i, row] of shown.entries()) {
          const line = [...panel().querySelectorAll('[data-row="venue"]')][i];
          expect(line, String(row.venue_key)).toBeTruthy();
          const named = visitName(row, language);
          const label = [
            ...(line?.querySelectorAll('[lang],[dir]') ?? []),
          ].find((el) => el.textContent === named.text);
          expect(line?.textContent).toContain(named.text);
          expect(
            line?.querySelector('[data-record="' + named.text + '"]') != null,
            'a name with a digit is a reference chip',
          ).toBe(/\d/u.test(named.text));
          expect(line?.querySelector('button.sheet-venue')).toBeTruthy();
          if (named.lang) {
            expect(label?.getAttribute('lang')).toBe(named.lang);
            expect(label?.getAttribute('dir')).toBe(named.dir);
          }
          if (row.status === 'OK')
            expect(
              line?.querySelector(
                chips + '[data-fact-id="' + row.fact_id + '"]',
              ),
            ).toBeTruthy();
          else
            expect(line?.textContent).toContain(
              word(language, String(row.reason_key)),
            );
          if (row.note === 'name_may_continue')
            expect(line?.textContent).toContain(word(language, 'nameNote'));
        }
        if (venues.length > 5) {
          const rest = panel().querySelector('details[data-history]');
          expect(rest).toBeTruthy();
          expect(rest?.hasAttribute('open')).toBe(false);
        }
        const figures = venues
          .filter((r) => r.status === 'OK')
          .map((r) =>
            Number(body.facts.find((f) => f.fact_id === r.fact_id)?.value ?? 0),
          );
        const total = figures.reduce((a, b) => a + b, 0);
        expect(panel().textContent).not.toContain(String(total));
      } else {
        const years = rows.filter((r) => r.kind === 'year');
        const newest =
          [...years].reverse().find((r) => r.status === 'OK') ?? years.at(-1)!;
        const named = (visitList(name).body.payload.entries as Fields[]).find(
          (entry) => entry.venue_key === payload.venue_key,
        )!;
        expect(panel().textContent).toContain(visitName(named, language).text);
        const headline = panel().querySelector('[data-headline]')!;
        expect(
          headline.querySelector('[data-record="' + newest.period + '"]'),
        ).toBeTruthy();
        if (newest.status === 'OK')
          expect(
            headline.querySelector(
              chips + '[data-fact-id="' + newest.fact_id + '"]',
            ),
          ).toBeTruthy();
        else
          expect(headline.textContent).toContain(
            word(language, String(newest.reason_key)),
          );
        const change = row('change')!;
        const changeRow = rows.find((r) => r.kind === 'change')!;
        if (changeRow.period) {
          expect(change.textContent).toContain(word(language, 'change'));
          for (const year of [changeRow.against, changeRow.period])
            expect(
              change.querySelector('[data-record="' + year + '"]'),
            ).toBeTruthy();
        } else
          expect(change.textContent).toBe(
            word(language, String(changeRow.reason_key)),
          );
        if (changeRow.status === 'NO_DATA')
          expect(change.textContent).toContain(
            word(language, String(changeRow.reason_key)),
          );
        const history = panel().querySelector('details[data-history]')!;
        expect(history.hasAttribute('open')).toBe(false);
        fireEvent.click(history.querySelector('summary')!);
        for (const gap of rows.filter((r) => r.status === 'NO_DATA')) {
          const host = gap.kind === 'change' ? panel() : history;
          expect(host.textContent).toContain(
            word(language, String(gap.reason_key)),
          );
          if (gap.period)
            expect(
              host.querySelector('[data-record="' + gap.period + '"]'),
            ).toBeTruthy();
        }
        expect(history.querySelector('summary')?.textContent).toBe(
          word(
            language,
            payload.kind === 'museums' ? 'visitHistory' : 'visitYears',
          ),
        );
        if (payload.kind === 'health_centres')
          expect(panel().querySelector('[data-row="month"]')).toBeNull();
        else
          expect(
            history.querySelectorAll('[data-row="month"]').length,
          ).toBeGreaterThan(0);
        const missingMonth = rows.find(
          (r) => r.kind === 'month' && r.reason_key === 'not_published',
        );
        if (missingMonth) {
          expect(history.textContent).toContain(
            word(language, 'not_published'),
          );
          const monthLine = [
            ...history.querySelectorAll('[data-row="month"]'),
          ].find((el) =>
            el.querySelector('[data-record="' + missingMonth.period + '"]'),
          );
          expect(monthLine?.querySelector('td')?.textContent?.trim()).toBe(
            word(language, 'not_published'),
          );
        }
        expect(
          panel().querySelector('button[data-action="visits-back"]'),
        ).toBeTruthy();
        if (rows[0]!.note === 'name_may_continue')
          expect(panel().textContent).toContain(word(language, 'nameNote'));
      }
      const unit =
        payload.kind === 'museums'
          ? ar
            ? 'زائرًا'
            : 'visitors'
          : ar
            ? 'زيارة مريض'
            : 'patient visits';
      for (const f of body.facts.filter((fact) => fact.unit === 'count')) {
        const chip = panel().querySelector(
          chips + '[data-fact-id="' + f.fact_id + '"]',
        );
        expect(chip, f.fact_id).toBeTruthy();
        if (!chip) return;
        expect(chip.getAttribute('data-state'), f.fact_id).toBe('ready');
        expect(chip.textContent, f.fact_id).toContain(unit);
        expect(chip.textContent).not.toContain(ar ? 'أشخاص' : 'people');
        if (payload.kind === 'health_centres')
          expect(chip.textContent).not.toContain(ar ? 'زائرًا' : 'visitors');
        else
          expect(chip.textContent).not.toContain(
            ar ? 'زيارة مريض' : 'patient visits',
          );
      }
      visitCodes(panel());
    },
  );

  it(
    'T5 a pressed venue opens under its own kind, and the way back keeps the kind in ' +
      language,
    async () => {
      const kind = 'health_centres';
      const venue_key = answers['visits of a centre'].body.payload
        .venue_key as string;
      const fetch = await show(
        recordedVisitCard('visits of a centre'),
        visitsKey,
        language,
        { key: visitsKey, values: {}, subject: kind },
      );
      const listed = (
        answers['visits of centres'].body.payload.entries as Fields[]
      ).findIndex((entry) => entry.venue_key === venue_key);
      const press = async (button: Element | null | undefined) => {
        expect(button).toBeTruthy();
        await act(async () => {
          fireEvent.click(button!);
        });
      };
      await press(panel().querySelectorAll('button.sheet-venue')[listed]);
      expect(requestBodies(fetch).at(-1)).toEqual([
        '/api/tools/visits_sheet',
        { kind, venue_key },
      ]);
      await press(panel().querySelector('button[data-action="visits-back"]'));
      expect(requestBodies(fetch).at(-1)).toEqual([
        '/api/tools/visits_sheet',
        { kind },
      ]);
      expect(panel().querySelectorAll('button.sheet-venue')).not.toHaveLength(
        0,
      );
    },
  );

  it(
    'T5 asks one kind, a venue key only with its kind, and treats a foreign subject as none in ' +
      language,
    async () => {
      const museums = recorded(answers['visits of museums']);
      const fetch = await show(museums, visitsKey, language, {
        key: visitsKey,
        values: {},
      });
      expect(requestBodies(fetch)).toEqual([
        ['/api/tools/visits_sheet', { kind: 'museums' }],
      ]);
      cleanup();
      startOver();
      const clinic = recorded(answers['visits of centres']);
      const medical = await show(clinic, visitsKey, language, {
        key: visitsKey,
        values: { business: 'clinic' },
      });
      expect(requestBodies(medical)).toEqual([
        ['/api/tools/visits_sheet', { kind: 'health_centres' }],
      ]);
      cleanup();
      startOver();
      const one = recordedVisitCard('visits of a centre');
      const venue = await show(one, visitsKey, language, {
        key: visitsKey,
        values: {},
        subject: 'health_centres/venue:visits_phcc:2',
      });
      expect(requestBodies(venue)).toEqual([
        ['/api/tools/visits_sheet', { kind: 'health_centres' }],
        [
          '/api/tools/visits_sheet',
          { kind: 'health_centres', venue_key: 'venue:visits_phcc:2' },
        ],
      ]);
      cleanup();
      startOver();
      const foreign = recorded(answers['visits of museums']);
      const other = await show(foreign, visitsKey, language, {
        key: visitsKey,
        values: {},
        subject: 'SYN-museum-3',
      });
      expect(requestBodies(other)).toEqual([
        ['/api/tools/visits_sheet', { kind: 'museums' }],
      ]);
      expect(JSON.stringify(requestBodies(other))).not.toContain('SYN-');
      cleanup();
      startOver();
      for (const subject of [
        'museums/venue:visits_phcc:2',
        'museums/venue:visits_museum:03',
        'venue:visits_museum:3',
      ]) {
        const mixed = await show(
          recorded(answers['visits of museums']),
          visitsKey,
          language,
          { key: visitsKey, values: {}, subject },
        );
        expect(requestBodies(mixed), subject).toEqual([
          ['/api/tools/visits_sheet', { kind: 'museums' }],
        ]);
        cleanup();
        startOver();
      }
      const otherKind = recordedVisitCard('visits of a noted museum');
      const mismatch = await show(otherKind, visitsKey, language, {
        key: visitsKey,
        values: {},
        subject: 'museums/venue:visits_museum:3',
      });
      expect(requestBodies(mismatch)).toEqual([
        ['/api/tools/visits_sheet', { kind: 'museums' }],
        [
          '/api/tools/visits_sheet',
          { kind: 'museums', venue_key: 'venue:visits_museum:3' },
        ],
      ]);
      expect(JSON.stringify(requestBodies(mismatch))).not.toContain(
        'visits_phcc',
      );
      cleanup();
      startOver();
      // A well-formed key that the list does not hold is never asked for.
      const unknown = await show(
        recordedVisitCard('visits of a noted museum'),
        visitsKey,
        language,
        {
          key: visitsKey,
          values: {},
          subject: 'museums/venue:visits_museum:404',
        },
      );
      expect(requestBodies(unknown)).toEqual([
        ['/api/tools/visits_sheet', { kind: 'museums' }],
      ]);
      expect(panel().querySelector('button.sheet-venue')).toBeTruthy();
      expect(panel().querySelector('[data-action="visits-back"]')).toBeNull();
    },
  );
}
