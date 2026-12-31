// @vitest-environment jsdom
import { act, cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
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
  refused,
  residents,
  salaries,
  type sheet,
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
  p: ReturnType<typeof sheet>,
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
