// @vitest-environment jsdom
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { StrictMode, useState } from 'react';
import { act, cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import {
  loadChanges,
  loadPay,
  loadResidents,
  occupations,
} from '../../src/api/sheets';
import * as sheets from '../../src/api/sheets';
import { formatFactValue } from '../../src/facts/formatters';
import { SourceChainDrawer } from '../../src/facts/SourceChainDrawer';
import * as registries from '../../src/facts/registry';
import { direction, text } from '../../src/i18n';
import type { AnswerPartProps } from '../../src/journeys/answer/contract';
import { ResidentsPart } from '../../src/journeys/answer/market/Residents';
import * as choices from '../../src/journeys/answer/market/choices';
import cases from '../fixtures/residents-sources.json';
import { PayPart } from '../../src/journeys/answer/market/Pay';
import answers from '../fixtures/sheet-answers.json';
import { medicine, packet } from '../support/market';
import { ages, captionShows, pay, salaries } from '../support/sheets';

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

type Case = keyof typeof answers;

// Reuse the offline transport, with the server's body and every opened chain.
function mount({ body, chains }: (typeof answers)[Case] | Population) {
  const p = packet(body.tool, body.release_id);
  Object.assign(p.body, body);
  expect(p.body).toEqual(body);
  const names = new Set(chains.map((c) => c.lineage.tableName));
  p.summary.tables = [...names].map((tableName) => ({
    tableName,
    releaseId: body.release_id,
  }));
  const byId: Map<string, unknown> = p.chains;
  for (const chain of chains) byId.set(chain.fact_id, chain);
  return p.mount();
}

const readers = {
  pay: () => loadPay(),
  'pay of a group': () => loadPay('clerks'),
  residents: () => loadResidents(),
  'residents here': () => loadResidents('SYN-m1'),
  changes: () => loadChanges(medicine),
  'changes here': () => loadChanges(medicine, 'SYN-m1'),
  transit: () => sheets.loadRiders(),
  'transit of a mode': () => sheets.loadRiders('metro'),
  'marked transit': () => sheets.loadRiders('bus'),
  'sizes of a pair': () => sheets.loadSizes('561'),
  'visits of centres': () => sheets.loadVisits('health_centres'),
  'visits of museums': () => sheets.loadVisits('museums'),
  'visits of a centre': () =>
    sheets.loadVisits('health_centres', 'venue:visits_phcc:2'),
  'visits of a museum with gaps': () =>
    sheets.loadVisits('museums', 'venue:visits_museum:9'),
  'visits of a noted museum': () =>
    sheets.loadVisits('museums', 'venue:visits_museum:3'),
  'visits of incomplete museums': () => sheets.loadVisits('museums'),
  'visits of an incomplete museum': () =>
    sheets.loadVisits('museums', 'venue:visits_museum:7'),
};

it.each(Object.keys(answers) as Case[])(
  'T1 reads every server fact and chain for %s',
  async (name) => {
    const answer = answers[name];
    if (answer.body.tool === 'transit_sheet')
      expect(sheets).toHaveProperty('loadRiders');
    if (answer.body.tool === 'business_size_sheet')
      expect(sheets).toHaveProperty('loadSizes');
    if (answer.body.tool === 'visits_sheet')
      expect(sheets).toHaveProperty('loadVisits');
    mount(answer);
    // FactRegistry only exposes lookup. Count its inputs without replacing it.
    const create = vi.spyOn(registries, 'createRegistry');
    const response = readers[name]();
    await expect(response).resolves.toHaveProperty(
      'payload',
      answer.body.payload,
    );
    const { registry } = await response;
    expect(create.mock.lastCall?.[0].facts).toHaveLength(
      answer.body.facts.length,
    );
    const resolved = new Set<string>();
    for (const [i, fact] of answer.body.facts.entries()) {
      const chain = answer.chains[i]!;
      expect(chain.fact_id).toBe(fact.fact_id);
      expect(registry.resolve(fact.fact_id)).toMatchObject({
        status: 'ready',
        binding: { fact, metricKey: chain.binding.metricKey },
        lineage: chain.lineage,
        sources: chain.sources,
      });
      resolved.add(fact.fact_id);
    }
    expect(resolved.size).toBe(answer.body.facts.length);
  },
);

it('the invented activity mean uses the server breakdown', () => {
  const p = salaries(null, 'OK');
  const id = p.entries.find((r) => r.kind === 'other_table')!.fact_id;
  expect(p.chains.get(String(id))?.binding.qualifiers.breakdown_key).toBe(
    'all_activities',
  );
});

// Reissue just this figure under the wrong key, including its ID and binding.
function wrongBreakdown(kind: string, field: string, breakdown_key: string) {
  const p = salaries(null, kind === 'other_table' ? 'OK' : undefined);
  const row = p.entries.find((r) => r.kind === kind)!;
  const index = p.facts.findIndex((f) => f.fact_id === row[field]);
  const fact = p.facts.splice(index, 1)[0]!;
  const { binding, lineage } = p.chains.get(fact.fact_id)!;
  p.chains.delete(fact.fact_id);
  row[field] = p.add(
    lineage.tableName,
    binding.metricKey,
    fact.period,
    fact.unit,
    Number(fact.value),
    { table_code: binding.qualifiers.table_code!, breakdown_key },
    fact.caveat_keys,
  );
  p.mount();
}

it.each(['all_occupations', ...occupations, 'all_activities_extra', ''])(
  'T2 refuses an activity mean under "%s"',
  async (key) => {
    wrongBreakdown('other_table', 'fact_id', key);
    await expect(loadPay()).rejects.toThrow(/^identity$/);
  },
);

for (const kind of ['country', 'occupation']) {
  it.each(['fact_id', 'exact_fact_id'])(
    'T2 refuses all_activities on ' + kind + ' %s',
    async (field) => {
      wrongBreakdown(kind, field, 'all_activities');
      await expect(loadPay()).rejects.toThrow(/^identity$/);
    },
  );
}

it.each([
  ['wage_act', 'all_occupations'],
  ['wage_occ', 'all_activities'],
] as const)('T2 refuses a crossed binding alone on %s', async (table, key) => {
  const answer = structuredClone(answers.pay);
  const first = answer.chains.find(
    (c) => c.binding.qualifiers.table_code === table,
  )!;
  first.binding.qualifiers.breakdown_key = key;
  mount(answer);
  await expect(loadPay()).rejects.toThrow(/^binding$/);
});

const payCases = [
  ['pay', 'en'],
  ['pay', 'ar'],
  ['pay of a group', 'en'],
  ['pay of a group', 'ar'],
] as const;

async function payDrawer(
  name: (typeof payCases)[number][0],
  language: AnswerPartProps['language'],
) {
  const answer = answers[name];
  mount(answer);
  const open = vi.fn<AnswerPartProps['onOpen']>();
  const subject = answer.body.payload.occupation ?? undefined;
  await act(async () => {
    render(
      <PayPart
        asked={{ key: pay, values: {}, subject }}
        language={language}
        onAsk={vi.fn()}
        onOpen={open}
        onMap={vi.fn()}
        picked={null}
      />,
    );
  });
  return (kind: string, variant: 'reference' | 'value', id: string) => {
    const chip = document.querySelector(
      `[data-row="${kind}"] button[data-fact-chip="${variant}"][data-fact-id="${id}"]`,
    );
    expect(chip).not.toBeNull();
    expect(chip?.getAttribute('data-state')).toBe('ready');
    open.mockClear();
    fireEvent.click(chip!);
    expect(open).toHaveBeenCalledTimes(1);
    const [factId, registry] = open.mock.lastCall!;
    expect(factId).toBe(id);
    return render(
      <SourceChainDrawer
        {...{ factId, registry, language }}
        onClose={vi.fn()}
      />,
    );
  };
}

it.each(payCases)(
  'T4 opens the matching activity mean or reason for each national year of %s in %s',
  async (name, language) => {
    const { body, chains } = answers[name];
    const drawer = await payDrawer(name, language);
    const entries = body.payload.entries;
    const other = entries.filter((r) => r.kind === 'other_table');
    expect(other.map((r) => r.status)).toEqual(
      expect.arrayContaining(['OK', 'NO_DATA']),
    );
    for (const row of other) {
      const national = entries.find(
        (r) => r.kind === 'country' && r.period === row.period,
      )!;
      const view = drawer('country', 'value', national.fact_id!);
      const part = view.container.querySelector('[data-other-table]');
      expect(part).not.toBeNull();
      expect(part?.getAttribute('dir')).toBe(direction(language));
      expect(part?.querySelector('h3')?.textContent).toBe(
        text(language, 'market.sheet.other'),
      );
      expect(part?.textContent).not.toContain('all_activities');
      const value = part?.querySelector('[data-fact-chip="value"]');
      if (row.status === 'OK') {
        const chain = chains.find((c) => c.fact_id === row.fact_id)!;
        expect(
          captionShows(
            part!,
            { fact_id: chain.fact_id, period: row.period },
            language,
          ),
        ).toBe(true);
        expect(value?.getAttribute('data-fact-id')).toBe(row.fact_id);
        expect(chain.lineage.sourceIds).toEqual(['wage_act']);
        expect(
          part?.querySelector('[data-part="source"]')?.textContent,
        ).toContain(chain.sources[0]!.datasetOrPage);
      } else {
        expect(value).toBeNull();
        expect(
          part?.querySelector('[data-record="' + row.period + '"]'),
        ).not.toBeNull();
        expect(row.reason_key).toBe('not_published');
        expect(part?.textContent).toContain(
          text(language, 'market.sheet.not_published'),
        );
      }
      view.unmount();
    }
  },
);

it.each(payCases)(
  'T1 shows the same evidence for every country year and average of %s in %s',
  async (name, language) => {
    const drawer = await payDrawer(name, language);
    const rows = answers[name].body.payload.entries.filter(
      (row) => row.kind === 'country',
    );
    expect(rows.length).toBeGreaterThan(0);
    for (const row of rows) {
      const average = drawer('country', 'value', row.fact_id!);
      expect(
        average.container.querySelector('[data-other-table]'),
      ).not.toBeNull();
      const content = average.container.textContent;
      average.unmount();

      const year = drawer('country', 'reference', row.fact_id!);
      expect(year.container.querySelector('[data-other-table]')).not.toBeNull();
      expect(year.container.textContent).toBe(content);
      year.unmount();
    }
  },
);

it.each(payCases)(
  'T2 keeps the second table off paid workers and occupation years of %s in %s',
  async (name, language) => {
    const drawer = await payDrawer(name, language);
    for (const row of answers[name].body.payload.entries) {
      if (row.kind === 'other_table') continue;
      const view =
        row.kind === 'country'
          ? drawer(row.kind, 'value', row.exact_fact_id!)
          : drawer(row.kind, 'reference', row.fact_id!);
      expect(
        view.container.querySelector('[data-part="source"]'),
      ).not.toBeNull();
      expect(view.container.querySelector('[data-other-table]')).toBeNull();
      view.unmount();
    }
  },
);

// Independent source expectations in the order of the published rows, count
// then share. The denominator includes the oldest group in every share.
type Place = keyof typeof cases;
type Population = (typeof cases)[Place];
const places = Object.keys(cases) as Place[];
const count = ['SYN-count', '3', 'SYN-dataset-SYN-count'] as const;
const late = ['SYN-count-late', '8', 'SYN-dataset-SYN-count-late'] as const;
const age = ['SYN-age', '2', 'SYN-dataset-SYN-age'] as const;
const old = ['SYN-age-old', '9', 'SYN-dataset-SYN-age-old'] as const;
const women = ['SYN-women', '6', 'SYN-dataset-SYN-women'] as const;
const local = ['SYN-women-m2', '7', 'SYN-dataset-SYN-women-m2'] as const;
const men = ['SYN-men', '4', 'SYN-dataset-SYN-men'] as const;
const totals = { plain: 19, split: 19, 'split, one place': 16 };
const splitAges = [[age], [age, old], [age], [age, old], [old], [age, old]];
const expected = {
  plain: [
    [count],
    [count],
    [count],
    [count],
    [count],
    [count],
    [count],
    [age],
    [age],
    [age],
    [age],
    [age],
    [age],
    [women],
    [men],
    [women],
    [men],
    [women],
    [men],
  ],
  split: [
    [count],
    [count],
    [count],
    [late],
    [late],
    [late],
    [late],
    ...splitAges,
    [women, local],
    [men],
    [women, local],
    [men],
    [women, local],
    [men],
  ],
  'split, one place': [
    [count],
    [count],
    [count],
    [late],
    ...splitAges,
    [local],
    [men],
    [local],
    [men],
    [local],
    [men],
  ],
};

function population(name: Place) {
  const raw = readFileSync('tests/fixtures/residents-sources.json', 'utf8');
  expect(createHash('sha256').update(raw).digest('hex')).toBe(
    '761cb58fe318c2e01a8e815a12e16319ae7c65516f5375a19732e6c779295156',
  );
  expect(raw).toBe(JSON.stringify(cases, null, 2) + '\n');
  expect(cases[name].body.facts).toHaveLength(totals[name]);
  return structuredClone(cases[name]);
}

const code = (name: Place) =>
  name === 'split, one place' ? 'SYN-m2' : undefined;

it.each(places)('G1 checks every residents chain in %s', async (name) => {
  const sample = population(name);
  mount(sample);
  const { registry } = await loadResidents(code(name));
  const compared = new Set<string>();
  for (const [i, fact] of sample.body.facts.entries()) {
    const result = registry.resolve(fact.fact_id);
    const pin = expected[name][i]!;
    expect.soft(result, fact.fact_id).toMatchObject({
      status: 'ready',
      binding: { fact },
      lineage: { factId: fact.fact_id, sourceIds: pin.map(([id]) => id) },
      sources: pin.map(([sourceId, digit, datasetOrPage]) => ({
        sourceId,
        sha256: digit.repeat(64),
        datasetOrPage,
      })),
    });
    compared.add(fact.fact_id);
  }
  expect(compared.size).toBe(totals[name]);
});

it.each(places)('G7 keeps the entire payload of %s', async (name) => {
  const sample = population(name);
  mount(sample);
  const answer = await loadResidents(code(name));
  expect(answer.payload).toEqual(sample.body.payload);
});

type Language = AnswerPartProps['language'];
function Card({ language }: { language: Language }) {
  const [panel, setPanel] = useState<Parameters<AnswerPartProps['onOpen']>>();
  return (
    <>
      <ResidentsPart
        language={language}
        asked={{ key: ages, values: {} }}
        onAsk={vi.fn()}
        onOpen={(...args) => setPanel(args)}
        onMap={vi.fn()}
        picked={null}
      />
      {panel && (
        <SourceChainDrawer
          language={language}
          factId={panel[0]}
          registry={panel[1]}
          onClose={() => setPanel(undefined)}
        />
      )}
    </>
  );
}

function showCard(name: Place, language: Language) {
  // Only the test town code is outside the picker's list of public codes.
  if (code(name))
    vi.spyOn(choices, 'municipalityOf').mockReturnValue(code(name) as never);
  return render(<Card language={language} />);
}

async function draw(name: Place, language: Language = 'en') {
  await act(async () => {
    showCard(name, language);
  });
}

const figures = '.market [data-fact-chip="value"]';
const ready = figures + '[data-state="ready"]';
const loading = figures + '[data-state="loading"]';
const all = (selector: string) => [
  ...document.querySelectorAll<HTMLElement>(selector),
];
const dialog = () => document.querySelector('[role="dialog"]');

function panelFiles(language: Language) {
  return all('[data-part="source"]').map((source) => {
    const field = [...source.querySelectorAll('.chain-pair')].find(
      (pair) =>
        pair.firstElementChild?.textContent ===
        text(language, 'drawer.dataset'),
    );
    return field?.querySelector('.chain-value')?.textContent;
  });
}

for (const language of ['en', 'ar'] as const) {
  it.each(places)(
    'G2 opens every figure of %s in ' + language,
    async (name) => {
      const sample = population(name);
      mount(sample);
      await draw(name, language);
      const pressed = new Set<string>();
      expect(all(figures)).toHaveLength(totals[name]);
      for (const [i, chip] of all(figures).entries()) {
        const id = sample.body.facts[i]!.fact_id;
        expect(chip.dataset.factId).toBe(id);
        fireEvent.click(chip);
        expect(dialog()?.getAttribute('data-fact-id')).toBe(id);
        expect
          .soft(panelFiles(language), id)
          .toEqual(expected[name][i]!.map(([, , title]) => title));
        pressed.add(id);
        fireEvent.click(document.querySelector('.drawer-close')!);
      }
      expect(pressed.size).toBe(totals[name]);
    },
  );
}

type Reply = Awaited<ReturnType<ReturnType<typeof mount>>>;
type ChangeReply = (response: Reply) => Reply;
function hold(sample: Population) {
  const fetch = mount(sample);
  const waiting: {
    id: string;
    answer: (change?: ChangeReply) => Promise<void>;
  }[] = [];
  vi.stubGlobal('fetch', async (path: string, init: RequestInit) => {
    const response = await fetch(path, init);
    if (!path.endsWith('/lineage')) return response;
    const gate = Promise.withResolvers<ChangeReply | undefined>();
    const request = {
      id: path.split('/')[3]!,
      answer: async (change?: ChangeReply) => {
        waiting.splice(waiting.indexOf(request), 1);
        await act(async () => {
          gate.resolve(change);
        });
      },
    };
    waiting.push(request);
    const change = await gate.promise;
    return change ? change(response) : response;
  });
  const paths = () => fetch.mock.calls.map(([path]) => path);
  async function drain(keep?: string) {
    // Keep a bound even if a faulty reader keeps scheduling duplicates.
    for (let i = 0; i <= sample.body.facts.length; i++) {
      const next = waiting.find((r) => r.id !== keep);
      if (!next) return;
      await next.answer();
    }
    expect.fail('extra chain requests');
  }
  return { fetch, paths, waiting, drain };
}

const pathOf = (id: string) => '/api/facts/' + id + '/lineage';

it.each(['en', 'ar'] as const)(
  'G12 names the first repeated year only beside a figure whose source is there in %s',
  async (language) => {
    const sample = answers['residents'];
    const { waiting } = hold(sample as unknown as Population);
    const rows = (kind: string) =>
      sample.body.payload.entries.flatMap((e) =>
        e.kind === kind && 'fact_id' in e && e.fact_id ? [e.fact_id] : [],
      );
    const [first, second, ...others] = rows('age_sex');
    const late = [first!, second!, ...others];
    await act(async () => {
      render(<Card language={language} />);
    });
    const remarks = () => all('[data-repeated-since]');
    expect(remarks()).toHaveLength(0);
    for (let i = 0; i <= sample.body.facts.length; i++)
      await waiting.find((r) => !late.includes(r.id))?.answer();
    // The table by age has its sources; the one by age and sex still waits.
    expect(waiting.map((r) => r.id)).toContain(first);
    expect(remarks()).toHaveLength(1);
    await waiting.find((r) => r.id === second)!.answer();
    expect(waiting.map((r) => r.id)).toContain(first);
    expect(remarks()).toHaveLength(2);
    const year = remarks()[1]!.querySelector('[data-record]')!;
    expect(year.getAttribute('data-record')).toBe(
      sample.body.payload.sex_since,
    );
    fireEvent.click(year.closest('button')!);
    expect(dialog()?.getAttribute('data-fact-id')).toBe(second);
  },
);

it.each(['en', 'ar'] as const)(
  'G12 names the first repeated year beside a share when no count of the table loads in %s',
  async (language) => {
    const sample = answers['residents'];
    const { waiting } = hold(sample as unknown as Population);
    const ages = sample.body.payload.entries.flatMap((e) =>
      e.kind === 'age' && 'share_fact_id' in e && e.share_fact_id
        ? [{ count: e.fact_id, share: e.share_fact_id }]
        : [],
    );
    expect(ages.length).toBeGreaterThan(1);
    const counts = sample.body.payload.entries.flatMap((e) =>
      e.kind === 'age' && 'fact_id' in e && e.fact_id ? [e.fact_id] : [],
    );
    const shares = ages.map((a) => a.share);
    await act(async () => {
      render(<Card language={language} />);
    });
    const remark = () =>
      all('[data-repeated-since]').find(
        (r) =>
          r.querySelector('[data-record]')!.getAttribute('data-record') ===
            sample.body.payload.age_since &&
          r.closest('.market-group')?.querySelector('[data-row="age"]'),
      );
    for (let i = 0; i <= sample.body.facts.length; i++) {
      const next = waiting.find((r) => !shares.includes(r.id));
      await next?.answer(counts.includes(next.id) ? offline : undefined);
    }
    expect(waiting.map((r) => r.id)).toContain(shares[0]);
    expect(remark()).toBeUndefined();
    await waiting.find((r) => r.id === shares[1])!.answer();
    const year = remark()!.querySelector('[data-record]')!;
    fireEvent.click(year.closest('button')!);
    expect(dialog()?.getAttribute('data-fact-id')).toBe(shares[1]);
  },
);

it.each(places)(
  'G3 requests each figure once, four in flight in %s',
  async (name) => {
    const sample = population(name);
    const { fetch, paths, waiting } = hold(sample);
    await draw(name);
    expect.soft(waiting).toHaveLength(4);
    expect
      .soft(paths().slice(2))
      .toEqual(
        sample.body.facts.slice(0, 4).map((fact) => pathOf(fact.fact_id)),
      );
    let completed = 0;
    while (waiting.length && completed <= totals[name]) {
      expect(waiting.length).toBeLessThanOrEqual(4);
      expect(paths().length - 2).toBe(completed + waiting.length);
      await waiting.at(-1)!.answer();
      completed++;
      if (completed === 1) expect.soft(paths()).toHaveLength(7);
    }
    expect(completed).toBe(totals[name]);
    expect(paths().slice(0, 2)).toEqual([
      '/api/tools/residents_sheet',
      '/api/release',
    ]);
    expect(paths().slice(2).sort()).toEqual(
      sample.body.facts.map(({ fact_id }) => pathOf(fact_id)).sort(),
    );
    const [[, post], ...gets] = fetch.mock.calls;
    expect(post.method).toBe('POST');
    expect(post.body).toBe(JSON.stringify({ municipality_code: code(name) }));
    for (const [, init] of gets) {
      expect(init.method).toBe('GET');
      expect(init.body).toBeUndefined();
    }
  },
);

it('G3 prioritises the visible lines across columns', async () => {
  const sample = population('plain');
  const { waiting, drain } = hold(sample);
  const first = [0, 4, 7, 8].map((i) => sample.body.facts[i]!.fact_id);
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockImplementation(
    function (this: HTMLElement) {
      const top = first.includes(this.dataset.factId ?? '') ? 20 : 2000;
      return new DOMRect(0, top, 100, 44);
    },
  );
  await draw('plain');
  expect(waiting.map((r) => r.id)).toEqual(first);
  await drain();
});

const refused: ChangeReply = (response) => ({
  ...response,
  ok: false,
  status: 500,
});
const broken: ChangeReply = (response) => ({
  ...response,
  json: async () => {
    throw new TypeError('broken_body');
  },
});
type Fault = [string, string, (p: Population) => void, ChangeReply?];
const faults: Fault[] = [
  ['server refusal', 'transport', () => {}, refused],
  [
    'foreign release',
    'chain_identity',
    (p) => {
      p.chains[0]!.release_id = 'e'.repeat(64);
    },
  ],
  [
    'foreign binding',
    'binding',
    (p) => {
      p.chains[0]!.binding.metricKey = 'residents_share';
    },
  ],
  [
    'foreign table',
    'lineage',
    (p) => {
      p.chains[0]!.lineage.tableName = 'pub_population_age';
    },
  ],
  [
    'another figure',
    'chain_identity',
    () => {},
    (r) => ({
      ...r,
      json: async () => structuredClone(cases.plain.chains[1]),
    }),
  ],
  [
    'missing record',
    'sources',
    (p) => {
      p.chains[0]!.lineage.sourceIds.push('SYN-men');
    },
  ],
  [
    'extra record',
    'sources',
    (p) => {
      p.chains[0]!.sources.push(p.chains.at(-1)!.sources[0]!);
    },
  ],
  [
    'edition changed',
    'edition_changed',
    () => {},
    () => {
      throw new Error('edition_changed');
    },
  ],
  [
    'duplicate id and record',
    'sources',
    (p) => {
      const first = p.chains[0]!;
      first.lineage.sourceIds.push(first.lineage.sourceIds[0]!);
      first.sources.push(first.sources[0]!);
    },
  ],
  ['broken body', 'broken_body', () => {}, broken],
  [
    'partial HTTP response',
    'transport',
    () => {},
    (r) => ({ ...r, status: 206 }),
  ],
];
// One chain alone cannot show these: nothing in the answer states the method or
// the source record. Two chains that disagree do.
const conflicts: Fault[] = [
  [
    'another method',
    'lineage_conflict',
    (p) => {
      p.chains[0]!.lineage.method = 'invented.other';
    },
  ],
  [
    'another digest',
    'source_conflict',
    (p) => {
      p.chains[0]!.sources[0]!.sha256 = '5'.repeat(64);
    },
  ],
  [
    'another version',
    'lineage_conflict',
    (p) => {
      p.chains[0]!.lineage.methodVersion = 'v2';
    },
  ],
  [
    'another publisher',
    'source_conflict',
    (p) => {
      p.chains[0]!.sources[0]!.publisher = 'SYN-other';
    },
  ],
];

function outcome(reader: ReturnType<typeof vi.spyOn>) {
  const result = reader.mock.results[0]!.value as ReturnType<
    typeof loadResidents
  >;
  return result.then(
    () => 'accepted',
    (error: Error) => error.message,
  );
}

function expectEmpty() {
  expect(all('[data-market-state="failed"]')).toHaveLength(1);
  expect(
    all(
      '[data-fact-chip="value"], .market-bar, .market-sources, [data-part="source"]',
    ),
  ).toEqual([]);
  expect(dialog()).toBeNull();
}

for (const position of ['first', 'last']) {
  it.each(position === 'last' ? [...faults, ...conflicts] : faults)(
    'G5 refuses ' + position + ' %s as %s',
    async (_, reason, damage, change) => {
      const sample = population('plain');
      damage(sample);
      const reader = vi.spyOn(sheets, 'loadResidents');
      const { waiting, drain } = hold(sample);
      await draw('plain');
      const result = outcome(reader);
      const target = waiting[0]!;
      if (position === 'last') {
        await drain(target.id);
        expect(all(ready)).toHaveLength(totals.plain - 1);
        fireEvent.click(all(ready)[0]!);
        expect(panelFiles('en')).toEqual([count[2]]);
      }
      await target.answer(change);
      expectEmpty();
      await drain();
      expect(await result).toBe(reason);
      expectEmpty();
    },
  );
}

it.each(conflicts)(
  'G5 draws one chain with %s and refuses the next as %s',
  async (_, reason, damage) => {
    const sample = population('plain');
    damage(sample);
    const reader = vi.spyOn(sheets, 'loadResidents');
    const { waiting, drain } = hold(sample);
    await draw('plain');
    const result = outcome(reader);
    const [changed, next] = waiting;
    await changed!.answer();
    expect(all(ready).map((chip) => chip.dataset.factId)).toEqual([
      changed!.id,
    ]);
    await next!.answer();
    expectEmpty();
    await drain();
    expect(await result).toBe(reason);
    expectEmpty();
  },
);

it('G5 checks the order of the named source records', async () => {
  const sample = population('split');
  sample.chains[8]!.sources.reverse();
  mount(sample);
  await expect(loadResidents()).rejects.toThrow(/^sources$/);
});

async function finishInOrder(order: readonly number[]) {
  const sample = population('plain');
  const { waiting } = hold(sample);
  const reader = vi.spyOn(sheets, 'loadResidents');
  await draw('plain');
  // Pop the latest available request for reverse order, or rotate the slots.
  let step = 0;
  while (waiting.length && step < totals.plain) {
    const slot = order[step++ % order.length]! % waiting.length;
    await waiting.at(slot)!.answer();
  }
  const { registry } = await reader.mock.results[0]!.value;
  const card = document.querySelector('.market')!.innerHTML;
  const chains = sample.body.facts.map(({ fact_id }) =>
    registry.resolve(fact_id),
  );
  expect(all(ready)).toHaveLength(totals.plain);
  cleanup();
  reader.mockRestore();
  return { card, chains };
}

it('G6 keeps both registry and card independent of completion order', async () => {
  const normal = await finishInOrder([0]);
  expect(await finishInOrder([-1])).toEqual(normal);
  // A reproducible mixed schedule over all four slots.
  const mixed = Array.from({ length: totals.plain }, (_, i) => (i * 3 + 2) % 4);
  expect(await finishInOrder(mixed)).toEqual(normal);
});

it('G6 refuses once, ignoring later successes and failures', async () => {
  const { paths, waiting, drain } = hold(population('plain'));
  const unhandled = vi.fn();
  window.addEventListener('unhandledrejection', unhandled);
  try {
    await draw('plain');
    const started = paths();
    await waiting[0]!.answer(refused);
    expectEmpty();
    const failure = all('[data-market-state="failed"]')[0];
    await waiting[0]?.answer(broken);
    await drain();
    expectEmpty();
    expect(all('[data-market-state="failed"]')[0]).toBe(failure);
    expect(paths()).toEqual(started);
    expect(unhandled).not.toHaveBeenCalled();
  } finally {
    window.removeEventListener('unhandledrejection', unhandled);
  }
});

const offline = () => {
  throw new TypeError('connection lost');
};

function checkRowLabels(sample: Population, language: Language) {
  const rows = all('.market tr');
  expect(rows).toHaveLength(sample.body.payload.entries.length);
  for (const [i, row] of rows.entries()) {
    const item = sample.body.payload.entries[i]!;
    const label = row.querySelector('th')!;
    expect(row.dataset.row).toBe(item.kind);
    expect(label.textContent).toContain(item.period);
    if ('age_group' in item)
      expect(label.textContent).toContain(item.age_group);
    if ('sex' in item)
      expect(label.textContent).toContain(
        text(
          language,
          item.sex === 'male' ? 'market.sheet.male' : 'market.sheet.female',
        ),
      );
    expect(label.querySelector('button, [data-fact-id]')).toBeNull();
    for (const node of label.querySelectorAll('[data-record]'))
      fireEvent.click(node);
  }
  expect(dialog()).toBeNull();
}

function checkFigures(
  sample: Population,
  checked: Set<string>,
  language: Language,
) {
  expect(all(ready)).toHaveLength(checked.size);
  expect(all(loading)).toHaveLength(sample.body.facts.length - checked.size);
  for (const [i, chip] of all(figures).entries()) {
    const fact = sample.body.facts[i]!;
    const done = checked.has(fact.fact_id);
    expect(chip.dataset.factId).toBe(fact.fact_id);
    expect(chip.dataset.state).toBe(done ? 'ready' : 'loading');
    if (done) {
      const shown = formatFactValue(fact.value, fact.unit, language);
      expect(shown.ok).toBe(true);
      expect(chip.querySelector('.chip-num')?.textContent).toBe(
        shown.ok && shown.text,
      );
    } else {
      expect(chip.querySelector('.chip-skeleton')).toBeTruthy();
      expect(chip.textContent).toBe('');
      expect(chip.getAttribute('aria-label')).toBe(
        text(language, 'chip.loading'),
      );
      expect(
        chip.querySelector('[aria-label]')?.getAttribute('aria-label'),
      ).toBe(text(language, 'chip.loading'));
    }
    if (fact.unit === 'percent') continue;
    const row = chip.closest('tr')!;
    const entry = sample.body.payload.entries.find(
      (r) => r.fact_id === fact.fact_id,
    )!;
    expect(row.querySelector('.market-bar rect')?.getAttribute('width')).toBe(
      done ? String(entry.bar) : undefined,
    );
    const labels = [...row.querySelectorAll('th button')];
    expect(labels.map((label) => label.getAttribute('data-fact-id'))).toEqual(
      done
        ? 'age_group' in entry
          ? [fact.fact_id, fact.fact_id]
          : [fact.fact_id]
        : [],
    );
  }
}

for (const language of ['en', 'ar'] as const) {
  it(
    'G8 checks one figure at a time, including shares in ' + language,
    async () => {
      const sample = population('split');
      const { waiting } = hold(sample);
      await draw('split', language);
      const done = new Set<string>();
      expect(all('.market caption').map((c) => c.textContent)).toEqual(
        (['survey', 'municipalities', 'age', 'age_sex'] as const).map((part) =>
          text(language, `market.sheet.${part}`),
        ),
      );
      checkRowLabels(sample, language);
      expect(all('.market-bar, .market-sources, .market td [title]')).toEqual(
        [],
      );
      expect(all('.market td').every((cell) => !cell.textContent)).toBe(true);
      checkFigures(sample, done, language);
      for (const chip of all(loading)) fireEvent.click(chip);
      expect(dialog()).toBeNull();
      while (waiting.length && done.size < totals.split) {
        const next = waiting.at(-1)!;
        await next.answer();
        done.add(next.id);
        checkFigures(sample, done, language);
      }
      expect(done.size).toBe(totals.split);
    },
  );

  it('G9 retries only the unanswered figure in ' + language, async () => {
    const { waiting, paths, drain } = hold(population('plain'));
    await draw('plain', language);
    const first = waiting[0]!;
    await first.answer(offline);
    await drain();
    expect(all(ready)).toHaveLength(totals.plain - 1);
    expect(all(loading)).toHaveLength(1);
    expect(all(loading)[0]!.dataset.factId).toBe(first.id);
    expect(all('.market [role="status"]').map((s) => s.textContent)).toEqual([
      text(language, 'mapModes.network'),
    ]);
    expect(all('.market tr')[0]!.querySelector('.market-bar')).toBeNull();
    const retry = all('.market button').find(
      (b) => b.textContent === text(language, 'places.retry'),
    );
    expect(retry).toBeTruthy();
    const before = paths();
    expect(before).toHaveLength(totals.plain + 2);
    const others = all(ready);
    retry!.focus();
    await act(async () => {
      fireEvent.click(retry!);
    });
    expect(waiting.map((r) => r.id)).toEqual([first.id]);
    expect(paths()).toEqual([...before, pathOf(first.id)]);
    expect(all(ready)).toEqual(others);
    expect(dialog()).toBeNull();
    await drain();
    expect(all(ready)).toHaveLength(totals.plain);
    expect(all(ready)[0]).toBe(document.activeElement);
    expect(paths()).toEqual([...before, pathOf(first.id)]);
    expect(document.querySelector('.market')?.textContent).not.toContain(
      text(language, 'mapModes.network'),
    );
    fireEvent.click(all(ready)[0]!);
    expect(panelFiles(language)).toEqual([count[2]]);
  });

  it.each(places)(
    'G12 announces the whole card for %s in ' + language,
    async (name) => {
      const { waiting } = hold(population(name));
      const spoken: string[] = [];
      const live = () => all('.market [role="status"], .market [aria-live]');
      const view = showCard(name, language);
      const region = live()[0]!;
      spoken.push(region.textContent!);
      const observer = new MutationObserver((changes) => {
        for (const change of changes) spoken.push(change.target.textContent!);
      });
      observer.observe(region, {
        subtree: true,
        childList: true,
        characterData: true,
      });
      const control = view.container.querySelector('select')!;
      control.focus();
      try {
        await act(async () => {});
        while (waiting.length) {
          await waiting[0]!.answer();
          expect(document.activeElement).toBe(control);
          expect(live()).toHaveLength(1);
          expect(live()[0]).toBe(region);
        }
      } finally {
        observer.disconnect();
      }
      expect(spoken).toEqual([
        text(language, 'market.loading'),
        language === 'en' ? 'Figures ready.' : 'الأرقام جاهزة.',
      ]);
    },
  );
}

function checkCredits(name: Place, done: Set<string>) {
  const facts = cases[name].body.facts;
  for (const group of all('.market-group')) {
    const files = new Map<string, string[]>();
    for (const chip of group.querySelectorAll<HTMLElement>(figures)) {
      const id = chip.dataset.factId!;
      if (!done.has(id)) continue;
      for (const [, , title] of expected[name][
        facts.findIndex((f) => f.fact_id === id)
      ]!) {
        files.set(title, [...(files.get(title) ?? []), id]);
      }
    }
    const credits = [...group.querySelectorAll('.market-sources p')];
    const names = credits.map(
      (p) => p.querySelectorAll('[data-kind="published_text"]')[1]?.textContent,
    );
    expect(names.sort()).toEqual([...files.keys()].sort());
    for (const p of credits) {
      const title = p.querySelectorAll('[data-kind="published_text"]')[1]!
        .textContent!;
      expect(files.get(title)).toContain(
        p
          .querySelector('[data-kind="calendar_date"]')
          ?.getAttribute('data-fact-id'),
      );
    }
  }
}

it.each(places)(
  'G10 credits exactly the visible counts and shares in %s',
  async (name) => {
    const sample = population(name);
    const { waiting } = hold(sample);
    await draw(name);
    const done = new Set<string>();
    expect(all('.market-group')).toHaveLength(
      name === 'split, one place' ? 3 : 4,
    );
    checkCredits(name, done);
    while (waiting.length && done.size < totals[name]) {
      // Allow a share to supply credit while its count is still loading.
      const next =
        waiting.find((item) =>
          sample.body.facts.some(
            (f) => f.fact_id === item.id && f.unit === 'percent',
          ),
        ) ??
        waiting[1] ??
        waiting[0]!;
      await next.answer();
      done.add(next.id);
      checkCredits(name, done);
    }
    expect(done.size).toBe(totals[name]);
  },
);

it('G8 draws the checked outline even while the release is in flight', async () => {
  const sample = population('plain');
  const fetch = mount(sample);
  const release = Promise.withResolvers<void>();
  vi.stubGlobal('fetch', async (path: string, init: RequestInit) => {
    if (path === '/api/release') await release.promise;
    return fetch(path, init);
  });
  await act(async () => {
    render(
      <StrictMode>
        <Card language="en" />
      </StrictMode>,
    );
  });
  expect(all(loading)).toHaveLength(totals.plain);
  checkRowLabels(sample, 'en');
  expect(fetch.mock.calls).toHaveLength(1);
  await act(async () => {
    release.resolve();
  });
  expect(all(ready)).toHaveLength(totals.plain);
  expect(fetch.mock.calls).toHaveLength(totals.plain + 2);
});

it('G5 never shows a chain from a table absent on the mount', async () => {
  const fetch = mount(population('plain'));
  vi.stubGlobal('fetch', async (path: string, init: RequestInit) => {
    const response = await fetch(path, init);
    if (path !== '/api/release') return response;
    const summary = await response.json();
    return {
      ...response,
      json: async () => ({ ...summary, tables: summary.tables.slice(1) }),
    };
  });
  await expect(loadResidents()).rejects.toThrow(/^unresolved$/);
  await draw('plain');
  expectEmpty();
});

it('G9 retries stay within four and cannot double-submit or mask a refusal', async () => {
  const { waiting, paths, drain } = hold(population('plain'));
  await draw('plain');
  const first = waiting[0]!;
  await first.answer(offline);
  expect(waiting).toHaveLength(4);
  const retry = all(loading)[0]!;
  expect(retry.textContent).toBe(text('en', 'places.retry'));
  await act(async () => {
    fireEvent.click(retry);
    fireEvent.click(retry);
  });
  expect(waiting).toHaveLength(4);
  await waiting[0]!.answer();
  expect(waiting).toHaveLength(4);
  expect(paths().filter((p) => p === pathOf(first.id))).toHaveLength(2);
  await waiting.find((item) => item.id === first.id)!.answer(refused);
  expectEmpty();
  await drain();
  expectEmpty();
});

it('G7 keeps a tool-level chain_refused gap beside verified figures', async () => {
  const sample = population('plain');
  const first = sample.body.payload.entries[0]!;
  Object.assign(first, { status: 'NO_DATA', reason_key: 'chain_refused' });
  Reflect.deleteProperty(first, 'bar');
  Reflect.deleteProperty(first, 'fact_id');
  const omitted = sample.body.facts.shift()!;
  sample.chains.shift();
  const fetch = mount(sample);
  await draw('plain');
  expect(all('.market-gap').map((g) => g.textContent)).toEqual([
    text('en', 'market.sheet.chain_refused'),
  ]);
  expect(all(ready)).toHaveLength(totals.plain - 1);
  expect(fetch.mock.calls.map(([path]) => path)).not.toContain(
    pathOf(omitted.fact_id),
  );
});

it.each(['/api/tools/residents_sheet', '/api/release'])(
  'G11 leaving during %s cannot start any later read',
  async (stage) => {
    const fetch = mount(population('plain'));
    const gate = Promise.withResolvers<void>();
    vi.stubGlobal('fetch', async (path: string, init: RequestInit) => {
      const response = await fetch(path, init);
      if (path === stage) await gate.promise;
      return response;
    });
    await draw('plain');
    const started = fetch.mock.calls.length;
    expect(fetch.mock.calls.at(-1)![0]).toBe(stage);
    cleanup();
    await act(async () => {
      gate.resolve();
    });
    expect(fetch.mock.calls).toHaveLength(started);
    expect(all(figures)).toEqual([]);
  },
);

const invalidFacts: [string, (p: Population) => void][] = [
  ['duplicate_fact', (p) => p.body.facts.push(p.body.facts[0]!)],
  ['missing_fact', (p) => p.body.facts.pop()],
  ['unused_fact', (p) => p.body.payload.entries.pop()],
  [
    'reused_fact',
    (p) => {
      p.body.payload.entries[1]!.fact_id = p.body.payload.entries[0]!.fact_id;
    },
  ],
];

it.each(invalidFacts)(
  'G5 refuses %s before any amount can stand',
  async (reason, damage) => {
    const sample = population('plain');
    damage(sample);
    const fetch = mount(sample);
    const reader = vi.spyOn(sheets, 'loadResidents');
    await draw('plain');
    expectEmpty();
    expect(await outcome(reader)).toBe(reason);
    expect(
      fetch.mock.calls.filter(([path]) => path.endsWith('/lineage')),
    ).toEqual([]);
  },
);

it('G8 shows no orphan when a share arrives before its count', async () => {
  const sample = population('split');
  const { waiting, drain } = hold(sample);
  await draw('split');
  const countId = sample.body.facts[7]!.fact_id;
  const shareId = sample.body.facts[8]!.fact_id;
  await drain(countId);
  expect(all('tr[data-row="age"]')).toHaveLength(3);
  const row = all('tr[data-row="age"]')[0]!;
  expect(row.querySelectorAll('.chip-skeleton')).toHaveLength(1);
  expect(row.querySelector('th button, .market-bar')).toBeNull();
  const share = row.querySelector(ready)!;
  expect(share.getAttribute('data-fact-id')).toBe(shareId);
  fireEvent.click(share);
  expect(panelFiles('en')).toEqual([age[2], old[2]]);
  expect(waiting.map((r) => r.id)).toEqual([countId]);
  await drain();
  expect(row.querySelectorAll('.market-bar')).toHaveLength(1);
  expect(panelFiles('en')).toEqual([age[2], old[2]]);
});

it('G9 consumes a retry action once even before the card repaints', async () => {
  const { waiting, paths, drain } = hold(population('plain'));
  const show =
    vi.fn<NonNullable<Parameters<typeof loadResidents>[1]>['show']>();
  const result = loadResidents(undefined, {
    signal: new AbortController().signal,
    show,
    visible: () => new Set(),
  }).then(
    () => 'ready',
    (error: Error) => error.message,
  );
  await act(async () => {});
  const first = waiting[0]!;
  await first.answer(offline);
  const retry = show.mock.lastCall?.[0].retries?.get(first.id);
  expect(typeof retry).toBe('function');
  retry!();
  retry!();
  await drain();
  expect(paths().filter((path) => path === pathOf(first.id))).toHaveLength(2);
  expect(await result).toBe('ready');
});
