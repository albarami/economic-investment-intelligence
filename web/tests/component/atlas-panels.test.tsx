// @vitest-environment jsdom
import { cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { text, type Language } from '../../src/i18n';
import { FDI_WORD_FIELDS } from '../../src/stage/layers/fdi';
import { FdiBlock } from '../../src/stage/layers/FdiPanel';
import { PublicLayers } from '../../src/stage/layers/PublicLayers';
import { factId } from '../fixtures/facts';
import { fcPayload, fcRegistry } from '../fixtures/fc-firms';
import { sceneRegistry } from '../fixtures/layer-registry';

afterEach(cleanup);

function projects(language: Language) {
  const features = ['Sample East', 'Sample West'].map((name) => ({
    feature_id: name,
    metric_key: 'fdi_company',
    words: { company: name },
    filter: { sector: name, stated_location: name },
    capex_fact_id: factId(2),
    jobs_fact_id: factId(3),
    year: '2024',
    caveat_keys: ['fdi_estimates'],
  }));
  const keys = features.map((row) => row.feature_id);
  return render(
    <FdiBlock
      language={language}
      registry={sceneRegistry()}
      listed={keys}
      marks={keys}
      credits={null}
      features={features}
      countFacts={[]}
      filterOptions={{
        sector: keys,
        stated_location: keys,
        source_country: [],
        period: [],
      }}
      selectedId="Sample West"
      onOpenChain={vi.fn()}
    />,
  ).container;
}

describe.each(['en', 'ar'] as const)('layer details in %s', (language) => {
  it('labels every project field beside its own value on both surfaces', () => {
    const view = projects(language);
    expect(view.querySelector('[data-part="fdi-panel"] > p')?.textContent).toBe(
      text(language, 'atlas.fdi.filters'),
    );
    expect([...view.querySelectorAll('h3')].map((h) => h.textContent)).toEqual([
      text(language, 'atlas.fdi.card'),
      text(language, 'atlas.fdi.list'),
    ]);
    const rows = view.querySelectorAll('[data-fdi-fields]');
    expect(rows).toHaveLength(3);
    const fields = [
      ...FDI_WORD_FIELDS,
      'capex_value',
      'jobs',
      'lon',
      'lat',
      'announced',
    ] as const;
    for (const row of rows) {
      expect(row.querySelectorAll('dt')).toHaveLength(fields.length);
      for (const field of fields) {
        const cell = row.querySelector(`dd[data-field="${field}"]`)!;
        expect(cell.previousElementSibling?.textContent).toBe(
          text(language, `atlas.fdi.field.${field}`),
        );
      }
      expect(
        [...row.querySelectorAll('dd')].map((cell) =>
          cell.getAttribute('data-field'),
        ),
      ).toEqual(fields);
      expect(row.querySelector('[data-field="lat"]')?.textContent).toBe(
        text(language, 'layers.fdi.unstated'),
      );
      expect(row.querySelector('[data-field="sector"]')?.textContent).toBe(
        text(language, 'layers.fdi.unstated'),
      );
      expect(
        row
          .querySelector('[data-field="jobs"] [data-fact-id]')
          ?.getAttribute('data-fact-id'),
      ).toBe(factId(3));
      expect(
        row
          .querySelector('[data-field="capex_value"] [data-fact-id]')
          ?.getAttribute('data-fact-id'),
      ).toBe(factId(2));
    }
  });

  it('withdraws the project when the next filter excludes the last match', () => {
    const view = projects(language);
    const card = () =>
      view
        .querySelector('[data-project-card]')
        ?.getAttribute('data-project-card');
    const select = (filter: string, choice: string) =>
      fireEvent.click(
        view.querySelector(
          `[data-filter="${filter}"] [data-choice="${choice}"]`,
        )!,
      );
    expect(card()).toBe('Sample West');
    select('sector', 'Sample East');
    expect(card()).toBe('Sample East');
    select('stated_location', 'Sample West');
    expect(view.querySelector('[data-project]')).toBeNull();
    expect(card()).toBeUndefined();
    expect(view.querySelector('[data-fdi-fields]')).toBeNull();
    expect(view.querySelector('[data-part="fdi-card"]')).toBeNull();
    expect(
      view.querySelector('[data-part="fdi-credits"][data-surface="list"]'),
    ).not.toBeNull();
    expect(
      view.querySelector('[data-part="fdi-credits"][data-surface="legend"]'),
    ).not.toBeNull();
    expect(view.querySelector('[role="status"]')?.textContent).toBe(
      text(language, 'atlas.fdi.empty'),
    );
    select('stated_location', 'Sample West');
    expect(card()).toBe('Sample East');
    expect(view.querySelector('[role="status"]')).toBeNull();
  });

  it('opens and closes the firms key as a table with the same sources', () => {
    const payload = fcPayload();
    const onOpen = vi.fn();
    const view = render(
      <PublicLayers
        language={language}
        registry={fcRegistry()}
        payload={payload}
        onOpenChain={onOpen}
      />,
    );
    const legend = view.container.querySelector(
      '[data-part="fc-firms-legend"]',
    )!;
    const toggle = legend.querySelector('[data-action="show-as-table"]')!;
    fireEvent.click(toggle);
    const rows = [...legend.querySelectorAll('tbody tr')];
    expect(
      rows.map((row) =>
        row.querySelector('[data-fact-id]')?.getAttribute('data-fact-id'),
      ),
    ).toEqual(payload.fc_firms!.breaks.map((band) => band.fact_id));
    expect(toggle.getAttribute('aria-expanded')).toBe('true');
    expect(rows[0]!.querySelector('th')?.textContent).toBe(
      text(language, 'layers.night.class.band_low'),
    );
    fireEvent.click(rows[0]!.querySelector('button[data-fact-id]')!);
    expect(onOpen).toHaveBeenCalledWith(payload.fc_firms!.breaks[0]!.fact_id);
    fireEvent.click(toggle);
    expect(toggle.getAttribute('aria-expanded')).toBe('false');
    expect(
      [...legend.querySelectorAll('li [data-fact-id]')].map((chip) =>
        chip.getAttribute('data-fact-id'),
      ),
    ).toEqual(payload.fc_firms!.breaks.map((band) => band.fact_id));
    expect(legend.querySelector('table')).toBeNull();
  });

  it('omits the firms key toggle when no bands are available', () => {
    const payload = fcPayload();
    payload.fc_firms!.breaks = [];
    const view = render(
      <PublicLayers
        language={language}
        registry={fcRegistry()}
        payload={payload}
        onOpenChain={vi.fn()}
      />,
    );
    const legend = view.container.querySelector(
      '[data-part="fc-firms-legend"]',
    );
    expect(legend).not.toBeNull();
    expect(legend!.querySelector('[data-action="show-as-table"]')).toBeNull();
    expect(
      legend!.querySelector('[data-action="source-chain"]'),
    ).not.toBeNull();
  });
});
