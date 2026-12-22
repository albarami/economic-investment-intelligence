import { createElement, type ComponentProps } from 'react';
import { act, render } from '@testing-library/react';
import { vi } from 'vitest';

import type { Language } from '../../src/i18n';
import { Stage } from '../../src/stage/Stage';
import type { LayerPayload } from '../../src/stage/layers/payload';
import type { Fact } from '../../src/facts/types';
import { fakeMap, serve } from '../fixtures/building-stage';
import responses from '../fixtures/public-layer-responses.json';
import { routeRegistry } from '../fixtures/public-route-registry';

export function fixture(key: keyof typeof responses) {
  const body = structuredClone(responses[key]) as unknown as {
    facts: Fact[];
    payload: LayerPayload;
  };
  return { layerPayload: body.payload, registry: routeRegistry(body) };
}

export async function mountedStage(language: Language = 'en') {
  serve(null);
  const { handle, listeners } = fakeMap();
  const chain = vi.fn();
  const props: ComponentProps<typeof Stage> = {
    language,
    theme: 'dark',
    dayBasis: '2026-06-01',
    compactControls: true,
    mapStarter: () => handle,
    overlayFactory: () => ({ onAdd: vi.fn(), onRemove: vi.fn() }),
    onOpenChain: chain,
    extractUrl: '/SYN-map.pmtiles',
    ...fixture('zone_electricity_growth'),
  };
  const view = render(createElement(Stage, props));
  async function change(update: Partial<typeof props>) {
    await act(async () => {
      view.rerender(createElement(Stage, { ...props, ...update }));
    });
  }
  await change({});
  const plate = () =>
    view.container.querySelector<HTMLElement>('.stage > .active-legend');
  return { ...view, plate, change, props, chain, handle, listeners };
}
