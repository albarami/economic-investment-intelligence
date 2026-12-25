// @vitest-environment jsdom
import { act, cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { overlayFor } from '../../src/stage/layers/overlay';
import { PublicLayers } from '../../src/stage/layers/PublicLayers';
import { LAYER_ENTRIES } from '../../src/stage/layers/registry';
import type { LayerPayload } from '../../src/stage/layers/payload';
import { sceneRegistry } from '../fixtures/layer-registry';
import { CHAIN_ID, SAMPLE_CREDITS, basePayload } from '../fixtures/layers';
import { middleOf } from '../fixtures/middle-of-map';
import { pressFeature } from '../fixtures/press';

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const NIGHT: NonNullable<LayerPayload['night']> = {
  month: '2024-03',
  direction: 'higher',
  class_id: 'band_low',
  unit: 'radiance_nw_cm2_sr',
  caveat_key: 'night_lights_not_activity',
};

function emptyLayer(key: string): LayerPayload {
  return basePayload({
    layers: [
      {
        key,
        visible: true,
        source_chain_fact_id: CHAIN_ID,
        source_id: 'src_places',
        features: [],
      },
    ],
    credits: key === 'fdi_projects' ? SAMPLE_CREDITS : undefined,
    night: key === 'night_lights' ? NIGHT : undefined,
  });
}

function fdiFeature(
  featureId: string,
  words?: Record<string, string>,
): LayerPayload['layers'][number]['features'][number] {
  return {
    feature_id: featureId,
    metric_key: 'fdi_sector',
    provenance: 'public',
    subject: 'fdi_project',
    geometry_kind: 'point',
    year: '2024',
    words,
  };
}

function fdiPayload(
  features: LayerPayload['layers'][number]['features'],
): LayerPayload {
  return basePayload({
    layers: [
      {
        key: 'fdi_projects',
        visible: true,
        source_chain_fact_id: CHAIN_ID,
        source_id: 'src_places',
        features,
      },
    ],
    credits: SAMPLE_CREDITS,
  });
}

describe('fix pass 4 screen', () => {
  it('F2 opens the source chain of an empty layer for every implemented key', () => {
    const implemented = LAYER_ENTRIES.filter((entry) => entry.implemented);
    expect(implemented.length).toBeGreaterThan(0);
    for (const entry of implemented) {
      cleanup();
      const open = { id: '' };
      const view = render(
        <PublicLayers
          payload={emptyLayer(entry.key)}
          language="en"
          registry={sceneRegistry()}
          onOpenChain={(id) => {
            open.id = id;
          }}
        />,
      );
      expect(
        view.container.querySelector('[data-part="layer-refusal"]'),
        entry.key,
      ).toBeNull();
      expect(
        view.container.querySelector('[data-part="feature-panel"]'),
        entry.key,
      ).toBeNull();
      const chain = view.container.querySelector(
        `[data-action="source-chain"][data-scope="layer"][data-layer="${entry.key}"]`,
      );
      expect(chain, entry.key).toBeTruthy();
      fireEvent.click(chain!);
      expect(open.id, entry.key).toBe(CHAIN_ID);
      const credit = view.container.querySelector(
        `[data-credit="${entry.key}"]`,
      );
      expect(credit?.getAttribute('data-retrieved'), entry.key).toBe(
        '2024-03-14',
      );
      expect(
        credit?.querySelector('[data-fact-chip="reference"]')?.textContent,
        entry.key,
      ).toContain('2024');
    }
  });

  it('F3 selects distinct company names from the keyboard', () => {
    const view = render(
      <PublicLayers
        payload={fdiPayload([
          fdiFeature('feat_north', { company: 'Sample North House' }),
          fdiFeature('feat_south', { company: 'Sample South House' }),
        ])}
        language="en"
        registry={sceneRegistry()}
        onOpenChain={() => undefined}
      />,
    );
    const north = view.container.querySelector('[data-feature="feat_north"]');
    const south = view.container.querySelector('[data-feature="feat_south"]');
    expect(north?.textContent).toContain('Sample North House');
    expect(south?.textContent).toContain('Sample South House');
    expect(north?.getAttribute('aria-label')).toBe('Sample North House');
    expect(south?.getAttribute('aria-label')).toBe('Sample South House');
    expect(north?.textContent).not.toContain('feat_north');
    expect(south?.textContent).not.toContain('feat_south');
    fireEvent.keyDown(north!, { key: 'Enter' });
    expect(
      view.container.querySelector('[data-label="name"]')?.textContent,
    ).toContain('Sample North House');
    fireEvent.keyDown(south!, { key: ' ' });
    expect(
      view.container.querySelector('[data-label="name"]')?.textContent,
    ).toContain('Sample South House');
    expect(view.container.textContent).not.toContain('feat_north');
    expect(view.container.textContent).not.toContain('feat_south');
  });

  it.each([
    ['en', 'Enter', 'Listed item'],
    ['ar', ' ', 'عنصر مدرج'],
  ] as const)(
    'F3 shows the unnamed catalogue name when a feature has no name (%s)',
    (language, key, name) => {
      const payload = basePayload();
      payload.layers[0]!.features[0]!.position = [0.5, 0.5];
      const { container } = render(
        <PublicLayers
          payload={payload}
          language={language}
          registry={sceneRegistry()}
          onOpenChain={() => undefined}
        />,
      );
      // A feature without a published name has no button of its own; the
      // control for the middle of the map chooses it from the keyboard, and
      // the catalogue name heads its answer.
      expect(
        container.querySelector('[data-feature="feat_place_aleph"]'),
      ).toBeNull();
      const { target } = middleOf(0.5, 0.5);
      const overlay = overlayFor(payload, null, sceneRegistry());
      act(() => void overlay.onAdd(target));
      expect(container.querySelector('[data-label="name"]')).toBeNull();
      const centre = container.querySelector('[data-action="press-centre"]')!;
      fireEvent.keyDown(centre, { key });
      expect(
        container.querySelector('[data-label="name"]')?.textContent,
      ).toContain(name);
      expect(container.textContent).not.toContain('feat_place_aleph');
    },
  );

  it.each([
    ['en', 'Listed item'],
    ['ar', 'عنصر مدرج'],
  ] as const)(
    'F3 a press on the map on a feature without a name shows it too (%s)',
    (language, name) => {
      const { container } = render(
        <PublicLayers
          payload={basePayload()}
          language={language}
          registry={sceneRegistry()}
          onOpenChain={() => undefined}
        />,
      );
      pressFeature('feat_place_aleph');
      expect(
        container.querySelector('[data-label="name"]')?.textContent,
      ).toContain(name);
      expect(container.textContent).not.toContain('feat_place_aleph');
    },
  );
});
