// @vitest-environment jsdom
import { cleanup, fireEvent, render, within } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';

import { SourceChainDrawer } from '../../src/facts/SourceChainDrawer';
import { text, type Language } from '../../src/i18n';
import { PublicLayers } from '../../src/stage/layers/PublicLayers';
import { unimplementedReason } from '../../src/stage/layers/checks';
import type { LayerPayload } from '../../src/stage/layers/payload';
import { acceptPayload } from '../../src/stage/layers/refuse';
import {
  LAYER_ENTRIES,
  type LayerEntry,
} from '../../src/stage/layers/registry';
import {
  makeBinding,
  makeFact,
  makeLineage,
  makeSource,
  registryFrom,
} from '../fixtures/facts';
import { CHAIN_ID, SAMPLE_CREDITS, category } from '../fixtures/layers';
import { numeralsOutsideChips } from '../fixtures/numerals';

afterEach(cleanup);

it('covers the complete, distinct layer registry', () => {
  expect(LAYER_ENTRIES).toHaveLength(26);
  expect(new Set(LAYER_ENTRIES.map(({ key }) => key)).size).toBe(26);
  expect(LAYER_ENTRIES.filter((entry) => entry.implemented)).toHaveLength(16);
  expect(LAYER_ENTRIES.filter((entry) => !entry.implemented)).toHaveLength(10);
});

function oneLayer({ key, table, metricKeys }: LayerEntry, day: number) {
  // Distinguish every chain, including layers backed by the same table.
  const suffix = String(day).padStart(2, '0');
  const fact = makeFact({ fact_id: CHAIN_ID.slice(0, -2) + suffix });
  const source = makeSource({
    sourceId: `src_${key}`,
    datasetOrPage: `Sample ${key}`,
    retrievalDate: `2024-04-${suffix}`,
  });
  const { sourceId, datasetOrPage, licenceOrTerms, retrievalDate } = source;
  const tableName = table.split(',')[0]!;
  const releaseId = fact.release_id;
  const input = {
    facts: [makeBinding({ fact, metricKey: metricKeys[0] ?? 'people' })],
    releases: [{ releaseId }],
    tables: [{ releaseId, tableName }],
    lineages: [makeLineage({ tableName, sourceIds: [sourceId] })],
    sources: [source],
  };
  const layer = {
    key,
    visible: true,
    source_chain_fact_id: fact.fact_id,
    source_id: sourceId,
    features: [],
  };
  const payload: LayerPayload = {
    layers: [layer],
    sources: [
      {
        sourceId,
        datasetOrPage,
        licenceOrTerms,
        retrievalDate,
        publisher: category(source.publisher),
        attribution: category(datasetOrPage),
      },
    ],
    gazetteer_points: [],
  };
  if (key === 'fdi_projects') payload.credits = SAMPLE_CREDITS;
  if (key === 'night_lights') {
    payload.night = {
      month: fact.period,
      direction: 'lower',
      class_id: 'band_mid',
      unit: 'radiance_nw_cm2_sr',
      caveat_key: 'night_lights_not_activity',
    };
  }
  return { input, payload, layer, source };
}

function expectRetrieval(
  drawer: HTMLElement,
  language: Language,
  sourceId: string,
  day: number,
) {
  const rows = drawer.querySelectorAll<HTMLElement>('[data-part="source"]');
  expect(rows).toHaveLength(1);
  const label = within(rows[0]!).queryByText(
    text(language, 'drawer.retrieved'),
  );
  const chip = label
    ?.closest('.chain-pair')
    ?.querySelector(
      '[data-fact-chip="reference"][data-kind="calendar_date"][data-state="ready"]',
    );
  const date = language === 'ar' ? `${day} أبريل 2024` : `April ${day}, 2024`;
  expect(chip?.querySelector(`bdi[lang="${language}"]`)?.textContent).toBe(
    date,
  );
  expect(chip?.getAttribute('data-record')).toBe(sourceId);
  expect(numeralsOutsideChips(drawer)).toEqual([]);
}

for (const [index, entry] of LAYER_ENTRIES.entries()) {
  const { key, implemented } = entry;
  const day = index + 1;
  for (const language of ['en', 'ar'] as const) {
    it(`${key} in ${language} — ${implemented ? 'source chain' : 'not_implemented'}`, () => {
      const { input, payload, layer, source } = oneLayer(entry, day);
      const registry = registryFrom(input);
      const onOpenChain = vi.fn<(id: string) => void>();
      const accepted = acceptPayload(payload, registry);
      const { container } = render(
        <PublicLayers
          payload={payload}
          registry={registry}
          language={language}
          onOpenChain={onOpenChain}
        />,
      );
      if (!implemented) {
        expect(accepted).toStrictEqual({
          ok: false,
          code: 'not_implemented',
          layerKey: key,
        });
        const refusals = container.querySelectorAll(
          '[data-part="layer-refusal"][data-refusal="not_implemented"]',
        );
        expect(refusals).toHaveLength(1);
        expect(refusals[0]!.textContent).toBe(
          text(language, unimplementedReason(key)),
        );
        expect(
          container.querySelector('[data-action="source-chain"]'),
        ).toBeNull();
        return;
      }

      expect(accepted).toMatchObject({
        ok: true,
        draw: { layers: [{ key, retrievalDate: source.retrievalDate }] },
      });
      const buttons = container.querySelectorAll(
        `button[data-action="source-chain"][data-scope="layer"][data-layer="${key}"]`,
      );
      expect(buttons).toHaveLength(1);
      fireEvent.click(buttons[0]!);
      expect(onOpenChain.mock.calls).toStrictEqual([
        [layer.source_chain_fact_id],
      ]);
      const drawer = render(
        <SourceChainDrawer
          factId={onOpenChain.mock.calls[0]![0]}
          registry={registry}
          language={language}
          onClose={vi.fn()}
        />,
      );
      expectRetrieval(drawer.container, language, layer.source_id, day);
      expect(numeralsOutsideChips(container)).toEqual([]);
    });
  }
}

const implementedEntry = LAYER_ENTRIES.find((entry) => entry.implemented)!;

it('I-a refuses an empty layer chain id before registry lookup', () => {
  const { payload, layer } = oneLayer(implementedEntry, 1);
  layer.source_chain_fact_id = '';
  expect(acceptPayload(payload)).toStrictEqual({
    ok: false,
    code: 'incomplete_source_chain',
  });
});

it('I-b names the missing retrieval date instead of showing a chain', () => {
  const { input, layer, source } = oneLayer(implementedEntry, 1);
  source.retrievalDate = '';
  const { container } = render(
    <SourceChainDrawer
      factId={layer.source_chain_fact_id}
      registry={registryFrom(input)}
      language="en"
      onClose={vi.fn()}
    />,
  );
  const missing = container.querySelector('[data-part="missing"]');
  expect(
    missing?.querySelector('[data-missing="retrieval_date"]'),
  ).toBeTruthy();
  expect(missing?.textContent).toBe(text('en', 'drawer.link.retrieval_date'));
  expect(container.querySelector('[data-part="source"]')).toBeNull();
});
