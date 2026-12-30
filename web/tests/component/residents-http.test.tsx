// @vitest-environment jsdom
/**
 * The residents card, server and page together: the page's own card asks the
 * real routes over HTTP, and every figure is pressed. What a figure must open
 * and its value are worked out here from the invented rows alone
 * (product/tests/fixtures/residents-amounts.json), never from an answer.
 *
 * Not shown here: a live PostgreSQL (both kinds of store are invented ones in
 * memory) and a real browser (jsdom has no layout).
 */
import { spawn, type ChildProcess } from 'node:child_process';
import { once } from 'node:events';
import { webcrypto } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { createInterface } from 'node:readline';
import { useState } from 'react';
import {
  act,
  cleanup,
  fireEvent,
  render,
  waitFor,
} from '@testing-library/react';
import { afterAll, afterEach, beforeAll, expect, it, vi } from 'vitest';
import { SourceChainDrawer } from '../../src/facts/SourceChainDrawer';
import type { Fact } from '../../src/facts/types';
import { text } from '../../src/i18n';
import type { AnswerPartProps } from '../../src/journeys/answer/contract';
import { ResidentsPart } from '../../src/journeys/answer/market/Residents';
import * as choices from '../../src/journeys/answer/market/choices';
import { ages } from '../support/sheets';

type Row = {
  place: string;
  year: string;
  amount: number;
  'published in': string;
  'age group'?: string;
  sex?: string;
};
type Entry = {
  kind: 'country_year' | 'year' | 'municipality' | 'age' | 'age_sex';
  period: string;
  fact_id: string;
  share_fact_id?: string;
  municipality_code?: string;
  age_group?: string;
  sex?: string;
};
type Body = { facts: Fact[]; payload: { entries: Entry[] } };
type Language = AnswerPartProps['language'];

const LIMIT = 30_000;
const root = resolve(import.meta.dirname, '../../..');
const rows = (
  JSON.parse(
    readFileSync(
      resolve(root, 'product/tests/fixtures/residents-amounts.json'),
      'utf8',
    ),
  ) as { split: { 'amounts, persons': Record<string, Row[]> } }
).split['amounts, persons'];
const town = 'SYN-m2';
let server: ChildProcess;
let address: string;

beforeAll(async () => {
  server = spawn(
    '.venv/bin/python',
    ['-m', 'product.tests.residents_http_server'],
    {
      cwd: root,
      env: {
        ...process.env,
        PYTHONPATH: '.:core/src:custodian/src:product/src',
      },
      stdio: ['pipe', 'pipe', 'inherit'],
    },
  );
  const [port] = (await Promise.race([
    once(createInterface({ input: server.stdout! }), 'line'),
    once(server, 'exit').then(() => {
      throw new Error('the server ended before it was ready');
    }),
  ])) as [string];
  address = `http://127.0.0.1:${Number(port)}`;
}, LIMIT);

afterAll(async () => {
  if (!server || server.exitCode !== null) return;
  const ended = once(server, 'exit');
  server.stdin!.end(); // it ends with its input, also when this process dies
  expect(await ended).toEqual([0, null]);
}, LIMIT);

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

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

/** The files and the value of every figure, from the invented rows. */
function wanted(entries: Entry[], place?: string) {
  const figures = new Map<string, { files: string[]; value: number }>();
  const files = (own: Row[]) =>
    [...new Set(own.map((row) => row['published in']))].sort();
  const sum = (own: Row[]) => own.reduce((n, row) => n + row.amount, 0);
  for (const entry of entries) {
    const table =
      entry.kind === 'age' || entry.kind === 'age_sex'
        ? 'pub_population_' + entry.kind
        : 'pub_population_municipality';
    const chosen = entry.municipality_code ?? place;
    const everyAge = rows[table]!.filter(
      (row) =>
        row.year === entry.period &&
        (!chosen || row.place === chosen) &&
        (!entry.sex || row.sex === entry.sex),
    );
    const own = everyAge.filter(
      (row) => !entry.age_group || row['age group'] === entry.age_group,
    );
    figures.set(entry.fact_id, { files: files(own), value: sum(own) });
    if (entry.share_fact_id)
      figures.set(entry.share_fact_id, {
        files: files(everyAge),
        value: (100 * sum(own)) / sum(everyAge),
      });
  }
  return figures;
}

const all = (selector: string) => [
  ...document.querySelectorAll<HTMLElement>(selector),
];

function panelFiles(language: Language) {
  return all('[data-part="source"]').map(
    (source) =>
      [...source.querySelectorAll('.chain-pair')]
        .find(
          (pair) =>
            pair.firstElementChild?.textContent ===
            text(language, 'drawer.dataset'),
        )
        ?.querySelector('.chain-value')?.textContent,
  );
}

/** Press every figure; give back what opened something else than its files. */
async function pressAll(site: string, language: Language, place?: string) {
  let body: Body | undefined;
  // The guarded one of tests/setup/no-provider.ts: it lets loopback pass.
  const ask = Reflect.get(globalThis, 'fetch') as typeof globalThis.fetch;
  vi.stubGlobal('crypto', webcrypto);
  vi.stubGlobal('fetch', async (path: string, init: RequestInit) => {
    const response = await ask(address + site + path, init);
    if (path.startsWith('/api/tools/'))
      body = (await response.clone().json()) as Body;
    return response;
  });
  // Only the invented town is outside the picker's list of public codes.
  if (place)
    vi.spyOn(choices, 'municipalityOf').mockReturnValue(place as never);
  await act(async () => {
    render(<Card language={language} />);
  });
  const state = () =>
    document.querySelector<HTMLElement>('[data-market-state]')?.dataset
      .marketState;
  await waitFor(() => expect(state()).not.toBe('loading'), { timeout: LIMIT });
  expect(state()).toBe('ready');

  const { entries } = body!.payload;
  const want = wanted(entries, place);
  const chips = all('.market [data-fact-chip="value"]');
  expect(chips).toHaveLength(place ? 16 : 19);
  expect(new Set(chips.map((chip) => chip.dataset.factId))).toEqual(
    new Set(want.keys()),
  );
  const wrong: string[] = [];
  for (const chip of chips) {
    const id = chip.dataset.factId!;
    const { files, value } = want.get(id)!;
    const fact = body!.facts.find((one) => one.fact_id === id)!;
    // A count is exact; a share is published with one decimal.
    expect(Math.abs(Number(fact.value) - value)).toBeLessThanOrEqual(
      fact.unit === 'count' ? 0 : 0.0501,
    );
    fireEvent.click(chip);
    const opened = panelFiles(language);
    if (opened.join() !== files.map((file) => 'SYN-dataset-' + file).join()) {
      const entry = entries.find(
        (one) => one.fact_id === id || one.share_fact_id === id,
      )!;
      wrong.push(
        [entry.kind, entry.age_group, entry.sex].filter(Boolean).join(' '),
      );
    }
    fireEvent.click(document.querySelector('.drawer-close')!);
  }
  return wrong;
}

const cards = (['en', 'ar'] as const).flatMap((language) =>
  [undefined, town].map((place) => ({ language, place })),
);

for (const engine of ['embedded', 'postgres'])
  it.each(cards)(
    `each figure opens the files of its own rows: ${engine}, $language, $place`,
    async ({ language, place }) => {
      expect(await pressAll(`/${engine}/sound`, language, place)).toEqual([]);
    },
    LIMIT,
  );

// Each fault passes every check of the server and of the page: the wrong file
// is a declared file of the same table. Only the rows tell that it is wrong.
const men = ['0 - 14', '15 - 64', '65 +'].map((age) => `age_sex ${age} male`);
const women = men.map((figure) => figure.replace('male', 'female'));
const counts = ['0 - 14', '15 - 64', '65 +'].map((age) => `age ${age}`);
it.each([
  ['rows-relabelled', [men[1]]],
  ['chain-relabelled', men],
  ['whole-table', [...counts, ...women, ...men]],
])(
  'planted: %s is seen at its own figures',
  async (fault, figures) => {
    const wrong = await pressAll(`/embedded/${fault}`, 'en');
    // The years of the published counts are wrong as well for a whole table.
    const named = wrong.filter((figure) => figure.startsWith('age'));
    expect(named.sort()).toEqual([...figures].sort());
    expect(wrong.length > named.length).toBe(fault === 'whole-table');
  },
  LIMIT,
);
