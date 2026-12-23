import {
  Component,
  createElement,
  type ComponentProps,
  type ReactNode,
} from 'react';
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

class StageBoundary extends Component<{
  children?: ReactNode;
  onError: (error: unknown) => void;
}> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidCatch(error: unknown) {
    this.props.onError(error);
  }

  render() {
    return this.state.failed ? null : this.props.children;
  }
}

export async function mountedStage(
  language: Language = 'en',
  pending?: Promise<void>,
) {
  serve(null);
  const { handle, listeners } = fakeMap();
  const chain = vi.fn();
  const makeOverlay = () => ({ onAdd: vi.fn(), onRemove: vi.fn() });
  const props: ComponentProps<typeof Stage> = {
    language,
    theme: 'dark',
    dayBasis: '2026-06-01',
    compactControls: true,
    mapStarter: () => handle,
    // Stage types the factory synchronously but its promise chain awaits thenables.
    overlayFactory: pending
      ? vi.fn(() => {
          const overlay = makeOverlay();
          const ready = pending.then(() => overlay);
          return Object.assign(ready, overlay);
        })
      : makeOverlay,
    onOpenChain: chain,
    extractUrl: '/SYN-map.pmtiles',
    ...fixture('zone_electricity_growth'),
  };
  let error: unknown = null;
  const onError = (caught: unknown) => {
    error = caught;
  };
  function stage(input: typeof props) {
    const element = createElement(Stage, input);
    return pending
      ? createElement(StageBoundary, { onError }, element)
      : element;
  }
  const view = render(stage(props));
  async function change(update: Partial<typeof props>) {
    await act(async () => {
      view.rerender(stage({ ...props, ...update }));
    });
  }
  await change({});
  const plate = () =>
    view.container.querySelector<HTMLElement>('.stage > .active-legend');
  const caught = () => error;
  return { ...view, plate, change, props, chain, handle, listeners, caught };
}
