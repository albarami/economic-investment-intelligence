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
import { basePayload, CHAIN_ID, plain } from '../fixtures/layers';
import { plainPort } from '../fixtures/plain-port';
import { listedRows, plantedName, pressedRows } from '../fixtures/press';

type AreaResponse = Awaited<ReturnType<FetchLike>>;

/** Beside each named point stands one without a published name: no button. */
const bare = (id: string) => `${id}-bare`;

function layers(...featureIds: string[]): LayerPayload {
  return basePayload({
    layers: [
      {
        key: 'public_places',
        visible: true,
        source_chain_fact_id: CHAIN_ID,
        source_id: 'src_places',
        features: featureIds.flatMap((id) => {
          const point = {
            feature_id: bare(id),
            metric_key: 'place_listing',
            provenance: 'public',
            subject: 'place',
            geometry_kind: 'point',
            position: [0.5, 0.5],
          } as const;
          const name_segments = [plain(plantedName(id))];
          return [{ ...point, feature_id: id, name_segments }, point];
        }),
      },
    ],
  });
}

function response(...featureIds: string[]): AreaResponse {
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
        point_feature_ids: {
          public_places: featureIds.flatMap((id) => [id, bare(id)]),
        },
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

function immediateClient(...featureIds: string[]): FetchLike {
  return async () => response(...featureIds);
}

function shell(
  client: FetchLike,
  sourceLayers: LayerPayload | null,
  language: 'en' | 'ar' = 'en',
) {
  return (
    <AnswerShell
      language={language}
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

const PLANTED = ['feature-a', 'feature-b', 'feature-c'];

/** The planted points that answer to a press on the map, named or not. */
function pressed(container: HTMLElement) {
  return pressedRows(
    container,
    PLANTED.flatMap((id) => [id, bare(id)]),
  );
}

function expectSelected(container: HTMLElement, featureId: string) {
  expect(container.querySelector('[data-part="outline"]')).not.toBeNull();
  expect(container.querySelector('[data-part="area-summary"]')).not.toBeNull();
  expect(
    container.querySelector(`[data-feature="${featureId}"]`),
  ).not.toBeNull();
  expect(pressed(container)).toEqual([featureId, bare(featureId)]);
  expect(getArea().filtered).not.toBeNull();
  expect(getArea().ownPin).not.toBeNull();
}

/** The area stays: its outline, its summary, its answer and its pin. */
function expectKept(container: HTMLElement) {
  expect(container.querySelector('[data-part="outline"]')).not.toBeNull();
  expect(container.querySelector('[data-part="area-summary"]')).not.toBeNull();
  expect(getArea().presented?.showLayers).toBe(true);
  expect(getArea().ownPin).not.toBeNull();
}

// Decision 0224 amends the clearing of S3-T13 F2: a layer payload that
// arrives, is replaced or is withdrawn keeps the chosen area, and the points
// are chosen again from the new payload by the identifiers the answer named.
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

  it('keeps the selected area when payload A is withdrawn, and draws none of its points', async () => {
    const client = immediateClient('feature-a');
    const view = render(shell(client, layers('feature-a')));
    selectRadius();
    await act(async () => submitArea());
    expectSelected(view.container, 'feature-a');
    const presented = getArea().presented;

    view.rerender(shell(client, null));

    expectKept(view.container);
    expect(getArea().presented).toBe(presented);
    expect(getArea().filtered).toBeNull();
    expect(listedRows(view.container)).toEqual([]);
    expect(pressed(view.container)).toEqual([]);
  });

  it('keeps the selected area when payload B replaces payload A, and draws only the points the answer named', async () => {
    const client = immediateClient('feature-a', 'feature-c');
    const view = render(shell(client, layers('feature-a')));
    selectRadius();
    await act(async () => submitArea());
    expectSelected(view.container, 'feature-a');
    const presented = getArea().presented;

    view.rerender(shell(client, layers('feature-b', 'feature-c')));

    expectKept(view.container);
    expect(getArea().presented).toBe(presented);
    // Not the point of payload A, and not the unnamed point of payload B.
    expect(listedRows(view.container)).toEqual(['feature-c']);
    expect(pressed(view.container)).toEqual(['feature-c', bare('feature-c')]);
  });

  it('presents the late answer over payload B and never restores a point of payload A', async () => {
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

    expectKept(view.container);
    expect(getArea().filtered).not.toBeNull();
    expect(listedRows(view.container)).toEqual([]);
    expect(pressed(view.container)).toEqual([]);
  });

  it.each(['en', 'ar'] as const)(
    'keeps the area when the first payload arrives after it, and draws the named points (%s)',
    async (language) => {
      const client = immediateClient('feature-a');
      const view = render(shell(client, null, language));
      selectRadius();
      await act(async () => submitArea());
      expectKept(view.container);
      const presented = getArea().presented;
      // While no payload is held, no filtered layer is shown.
      expect(getArea().filtered).toBeNull();
      expect(listedRows(view.container)).toEqual([]);
      expect(pressed(view.container)).toEqual([]);

      view.rerender(shell(client, layers('feature-a', 'feature-b'), language));

      expectKept(view.container);
      expect(getArea().presented).toBe(presented);
      expect(listedRows(view.container)).toEqual(['feature-a']);
      expect(pressed(view.container)).toEqual(['feature-a', bare('feature-a')]);
    },
  );
});
