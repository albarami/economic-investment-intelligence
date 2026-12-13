// @vitest-environment jsdom
import { act, cleanup, render } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';

import type { FetchLike } from '../../src/api/areas';
import { AnswerShell } from '../../src/shell/AnswerShell';
import {
  dispatch,
  registerLayers,
  registerPort,
  releaseAreaClient,
  releasePort,
  submitArea,
} from '../../src/state/area-actions';
import { clearArea, getArea } from '../../src/state/store';
import type { LayerPayload } from '../../src/stage/layers/payload';
import { sceneRegistry } from '../fixtures/layer-registry';
import { basePayload, CHAIN_ID } from '../fixtures/layers';
import { plainPort } from '../fixtures/plain-port';

type AreaResponse = Awaited<ReturnType<FetchLike>>;

function layers(featureId: string): LayerPayload {
  return basePayload({
    layers: [
      {
        key: 'public_places',
        visible: true,
        source_chain_fact_id: CHAIN_ID,
        source_id: 'src_places',
        features: [
          {
            feature_id: featureId,
            metric_key: 'place_listing',
            provenance: 'public',
            subject: 'place',
            geometry_kind: 'point',
            position: [0.5, 0.5],
          },
        ],
      },
    ],
  });
}

function response(featureId: string): AreaResponse {
  return {
    status: 200,
    json: async () => ({
      tool: 'make_area',
      call_id: 'INVENTED-call',
      engine: 'embedded',
      blocks: [],
      facts: [],
      caveat_keys: [],
      status: 'OK',
      release_id: 'rel-draw',
      payload: {
        area_id: 'area-draw',
        point_feature_ids: { public_places: [featureId] },
        outline: {
          type: 'Circle',
          coordinates: [0.5, 0.5],
          radius_m: 250,
        },
        units: {},
        snap_report: null,
        record: {
          anchor_cell: null,
          traffic: 'free_flow',
          shape: 'circle',
        },
      },
    }),
  };
}

function immediateClient(featureId: string): FetchLike {
  return async () => response(featureId);
}

function shell(client: FetchLike, sourceLayers: LayerPayload | null) {
  return (
    <AnswerShell
      language="en"
      theme="dark"
      extractUrl={null}
      registry={sceneRegistry()}
      sourceLayers={sourceLayers}
      areaClient={client}
    />
  );
}

function selectRadius() {
  dispatch({ type: 'select-tool', tool: 'radius' });
  dispatch({ type: 'pointer', x: 160, y: 160, pointerType: 'mouse' });
  dispatch({ type: 'preset', mode: 'distance', cutoff: 250 });
}

function expectSelected(container: HTMLElement, featureId: string) {
  expect(container.querySelector('[data-part="outline"]')).not.toBeNull();
  expect(container.querySelector('[data-part="area-summary"]')).not.toBeNull();
  expect(
    container.querySelector(`[data-feature="${featureId}"]`),
  ).not.toBeNull();
  expect(getArea().filtered).not.toBeNull();
  expect(getArea().ownPin).not.toBeNull();
}

function expectCleared(container: HTMLElement, featureId: string) {
  expect(container.querySelector('[data-part="outline"]')).toBeNull();
  expect(container.querySelector('[data-part="area-summary"]')).toBeNull();
  expect(container.querySelector(`[data-feature="${featureId}"]`)).toBeNull();
  expect(getArea().presented).toBeNull();
  expect(getArea().filtered).toBeNull();
  expect(getArea().ownPin).toBeNull();
}

describe('area source payload identity', () => {
  let token = 0;

  beforeEach(() => {
    clearArea();
    registerLayers(null);
    token = registerPort(plainPort(320, 320));
  });

  afterEach(() => {
    cleanup();
    registerLayers(null);
    clearArea();
    releasePort(token);
    releaseAreaClient();
  });

  it('clears the selected area when payload A is withdrawn', async () => {
    const client = immediateClient('feature-a');
    const view = render(shell(client, layers('feature-a')));
    selectRadius();
    await act(async () => submitArea());
    expectSelected(view.container, 'feature-a');

    view.rerender(shell(client, null));

    expectCleared(view.container, 'feature-a');
  });

  it('clears selected payload A when payload B replaces it', async () => {
    const client = immediateClient('feature-a');
    const view = render(shell(client, layers('feature-a')));
    selectRadius();
    await act(async () => submitArea());
    expectSelected(view.container, 'feature-a');

    view.rerender(shell(client, layers('feature-b')));

    expectCleared(view.container, 'feature-a');
    expect(
      view.container.querySelector('[data-feature="feature-b"]'),
    ).not.toBeNull();
  });

  it('does not restore payload A when its late answer arrives after B', async () => {
    let resolve!: (value: AreaResponse) => void;
    const pendingResponse = new Promise<AreaResponse>((done) => {
      resolve = done;
    });
    const client: FetchLike = async () => pendingResponse;
    const view = render(shell(client, layers('feature-a')));
    selectRadius();
    let submission!: Promise<void>;
    act(() => {
      submission = submitArea();
    });

    view.rerender(shell(client, layers('feature-b')));
    await act(async () => {
      resolve(response('feature-a'));
      await submission;
    });

    expectCleared(view.container, 'feature-a');
    expect(
      view.container.querySelector('[data-feature="feature-b"]'),
    ).not.toBeNull();
  });
});
