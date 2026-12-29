// @vitest-environment jsdom
import { act, cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import {
  loadChanges,
  loadPay,
  loadResidents,
  occupations,
} from '../../src/api/sheets';
import { SourceChainDrawer } from '../../src/facts/SourceChainDrawer';
import * as registries from '../../src/facts/registry';
import { direction, text } from '../../src/i18n';
import type { AnswerPartProps } from '../../src/journeys/answer/contract';
import { PayPart } from '../../src/journeys/answer/market/Pay';
import answers from '../fixtures/sheet-answers.json';
import { medicine, packet } from '../support/market';
import { captionShows, pay, salaries } from '../support/sheets';

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

type Case = keyof typeof answers;

// Reuse the offline transport, with the server's body and every opened chain.
function mount({ body, chains }: (typeof answers)[Case]) {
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
  p.mount();
}

const readers = {
  pay: () => loadPay(),
  'pay of a group': () => loadPay('clerks'),
  residents: () => loadResidents(),
  'residents here': () => loadResidents('SYN-m1'),
  changes: () => loadChanges(medicine),
  'changes here': () => loadChanges(medicine, 'SYN-m1'),
};

it.each(Object.keys(answers) as Case[])(
  'T1 reads every server fact and chain for %s',
  async (name) => {
    const answer = answers[name];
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

it.each([
  ['pay', 'en'],
  ['pay', 'ar'],
  ['pay of a group', 'en'],
  ['pay of a group', 'ar'],
] as const)(
  'T4 opens the matching activity mean or reason for each national year of %s in %s',
  async (name, language) => {
    const { body, chains } = answers[name];
    mount(answers[name]);
    const open = vi.fn<AnswerPartProps['onOpen']>();
    const subject = body.payload.occupation ?? undefined;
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
    const entries = body.payload.entries;
    const other = entries.filter((r) => r.kind === 'other_table');
    expect(other.map((r) => r.status)).toEqual(
      expect.arrayContaining(['OK', 'NO_DATA']),
    );
    for (const row of other) {
      const national = entries.find(
        (r) => r.kind === 'country' && r.period === row.period,
      )!;
      // The year reference and the mean share an ID. Open the value chip.
      const chip = document.querySelector(
        `[data-fact-chip="value"][data-fact-id="${national.fact_id}"]`,
      );
      expect(chip).not.toBeNull();
      expect(chip?.getAttribute('data-state')).toBe('ready');
      fireEvent.click(chip!);
      const [factId, registry] = open.mock.lastCall!;
      expect(factId).toBe(national.fact_id);
      const view = render(
        <SourceChainDrawer
          {...{ factId, registry, language }}
          onClose={vi.fn()}
        />,
      );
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
