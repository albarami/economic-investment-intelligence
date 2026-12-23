// @vitest-environment jsdom
import { execFileSync } from 'node:child_process';
import { cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, expect, it } from 'vitest';

import { createRegistry, type RegistryInput } from '../../src/facts/registry';
import ar from '../../src/i18n/ar.json';
import { PublicLayers } from '../../src/stage/layers/PublicLayers';
import { deckLayers } from '../../src/stage/layers/overlay';
import type {
  LayerFeature,
  LayerPayload,
} from '../../src/stage/layers/payload';
import { acceptPayload } from '../../src/stage/layers/refuse';
import { fcPayload, fcRegistry } from '../fixtures/fc-firms';

type Route = { body: { payload: LayerPayload }; registry: RegistryInput };
const fixture = execFileSync(
  'uv',
  [
    'run',
    '--locked',
    '--offline',
    'python',
    '-m',
    'product.tests.public_layer_render_fixture',
  ],
  {
    cwd: '..',
    env: { ...process.env, PYTHONPATH: 'scripts:scripts/tests' },
    encoding: 'utf8',
  },
);
const { undated, fdi } = JSON.parse(fixture.trim().split('\n').at(-1)!) as {
  undated: Route;
  fdi: Route;
};
const project = undated.body.payload.layers[0]!.features[0]!;
const dated = fdi.body.payload.layers[0]!.features.find(
  (row) => row.feature_id !== project.feature_id && row.lon_fact_id,
)!;
const registry = createRegistry({
  ...fdi.registry,
  facts: [...undated.registry.facts, ...fdi.registry.facts],
});
const missing = '[data-label="year-not-published"]';
const yearChip = '[data-fact-chip="reference"][data-kind="calendar_year"]';

afterEach(cleanup);

function mount(payload: LayerPayload, language: 'en' | 'ar') {
  return render(
    <PublicLayers
      language={language}
      registry={registry}
      payload={payload}
      onOpenChain={() => undefined}
    />,
  ).container;
}

for (const [language, message] of [
  ['en', 'The source gives no year'],
  ['ar', 'لم يذكر المصدر السنة'],
] as const) {
  it(`A draws and lists the undated project with one notice in ${language}`, () => {
    const payload = undated.body.payload;
    const result = acceptPayload(payload, registry);
    expect(result).toMatchObject({ ok: true });
    if (!result.ok) throw new Error(result.code);
    expect(result.draw.fdiListed).toEqual([project.feature_id]);
    const points = deckLayers(result.draw.layers, null)[0]!;
    expect(points.props.data).toMatchObject([
      { featureId: project.feature_id },
    ]);
    const view = mount(payload, language);
    for (const attr of ['data-project-card', 'data-project']) {
      const row = view.querySelector(`[${attr}="${project.feature_id}"]`);
      expect(row?.querySelectorAll(missing)).toHaveLength(1);
      expect(row?.querySelector(missing)?.textContent).toBe(message);
      expect(row?.querySelector(yearChip)).toBeNull();
      expect(
        row?.querySelector('[data-field="lon"] [data-state="ready"]'),
      ).toBeTruthy();
    }
    expect(ar.review['fdi.yearNotPublished']).toBe('pending-native-review');
  });

  it(`B filters projects and preserves the dated year in ${language}`, () => {
    const payload = structuredClone(fdi.body.payload);
    payload.layers[0]!.features = [project, dated];
    const view = mount(payload, language);
    const line = `[data-project="${project.feature_id}"]`;
    expect(view.querySelector(line)).toBeTruthy();
    const period = view.querySelector(
      `[data-filter="period"] [data-choice="${dated.year}"]`,
    )!;
    fireEvent.click(period);
    expect(view.querySelector(line)).toBeNull();
    for (const attr of ['data-project-card', 'data-project']) {
      const row = view.querySelector(`[${attr}="${dated.feature_id}"]`);
      expect(row?.querySelector(missing)).toBeNull();
      const year = row?.querySelector(`[data-field="lon"] ${yearChip}`);
      expect(year?.textContent).toBe(dated.year);
    }
    fireEvent.click(period);
    expect(view.querySelector(line)?.querySelector(missing)?.textContent).toBe(
      message,
    );
    const filters = ['sector', 'source_country', 'stated_location'] as const;
    for (const key of filters) {
      const buttons = view.querySelectorAll(`[data-filter="${key}"] button`);
      expect(buttons.length).toBeGreaterThan(1);
      for (const button of buttons) {
        fireEvent.click(button);
        expect(view.querySelector(line) !== null).toBe(
          button.getAttribute('data-choice') === project.filter?.[key],
        );
        fireEvent.click(button);
      }
    }
  });
}

const refused = { ok: false, code: 'fdi_year_missing' };

const faults: Record<string, (row: LayerFeature) => void> = {
  'absent year': (row) => delete row.year,
  'null year': (row) => Object.assign(row, { year: null }),
  omit_year: (row) => {
    row.omit_year = true;
  },
  announced: (row) => {
    row.announced = dated.announced;
  },
  'project_year in field segments': (row) => {
    row.field_segments!.project_year = dated.field_segments!.project_year;
  },
  'project_year in words': (row) => {
    row.words!.project_year = 'Invented year';
  },
  'project_year on the feature': (row) =>
    Object.assign(row, { project_year: dated.year }),
};

it.each(Object.entries(faults))('C refuses %s', (_name, change) => {
  const payload = structuredClone(undated.body.payload);
  change(payload.layers[0]!.features[0]!);
  expect(acceptPayload(payload, registry)).toEqual(refused);
});

it('C refuses omit_year even on a dated project', () => {
  const payload = structuredClone(fdi.body.payload);
  expect(acceptPayload(payload, registry).ok).toBe(true);
  payload.layers[0]!.features[0]!.omit_year = true;
  expect(acceptPayload(payload, registry)).toEqual(refused);
});

it('C refuses a legend count without a year', () => {
  const payload = fcPayload();
  const facts = fcRegistry();
  expect(acceptPayload(payload, facts).ok).toBe(true);
  payload.count_facts![0]!.year = '';
  expect(acceptPayload(payload, facts)).toEqual(refused);
});
