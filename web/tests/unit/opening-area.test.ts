import { afterEach, expect, it } from 'vitest';
import {
  registerFetch,
  registerLayers,
  releaseAreaClient,
  resetArea,
  submitPlaceArea,
  dispatch,
  selectedAreaRequest,
} from '../../src/state/area-actions';
import { getArea, replaceArea } from '../../src/state/store';
import type { LayerPayload } from '../../src/stage/layers/payload';

afterEach(() => {
  resetArea();
  registerLayers(null);
  releaseAreaClient();
});

// The chosen area belongs to the visitor (decision 0224, which amends the
// clearing that S3-T13 F2 asked for). A layer payload that arrives first, is
// replaced or is withdrawn keeps the area, and its points are chosen again
// from the new payload by the identifiers the server gave with the area.
// Nothing is resubmitted.
function places(ids: readonly string[]): LayerPayload {
  return {
    sources: [],
    gazetteer_points: [],
    layers: [
      {
        key: 'public_places',
        source_chain_fact_id: 'f-INVENTED',
        source_id: 'src-INVENTED',
        visible: true,
        features: ids.map((feature_id) => ({
          feature_id,
          geometry_kind: 'point',
          metric_key: 'place_listing',
          provenance: 'public',
          subject: 'place',
          position: [0.5, 0.5],
        })),
      },
    ],
  };
}

/** An accepted answer that names its points, from the named release. */
function named(ids: readonly string[], release = 'INVENTED-release') {
  return {
    status: 200,
    json: async () => {
      const body = await accepted().json();
      return {
        ...body,
        release_id: release,
        payload: {
          ...body.payload,
          point_feature_ids: { public_places: [...ids] },
        },
      };
    },
  };
}

/** The identifiers of the points shown for the area; null with no layer. */
function shown() {
  return (
    getArea().filtered?.layers[0]?.features.map((row) => row.feature_id) ?? null
  );
}

const PLACE = { place_key: 'INVENTED-place', mode: 'walk', cutoff: 5 };

it('a changed layer keeps the selected area and chooses its points again without resubmission', async () => {
  let calls = 0;
  registerFetch(async () => {
    calls += 1;
    return named(['inside']);
  });
  registerLayers(places(['inside', 'before-only']));
  await submitPlaceArea('INVENTED-place', 'walk-a');
  const presented = getArea().presented;
  expect(presented?.showLayers).toBe(true);
  expect(shown()).toEqual(['inside']);
  const layer = places(['inside', 'outside']);
  registerLayers(layer);
  expect(getArea().presented).toBe(presented);
  expect(getArea().presented?.outline).not.toBeNull();
  // The very row of the new payload, not the row of the payload before.
  expect(getArea().filtered?.layers[0]?.features).toHaveLength(1);
  expect(getArea().filtered?.layers[0]?.features[0]).toBe(
    layer.layers[0]!.features[0],
  );
  expect(selectedAreaRequest()).toEqual(PLACE);
  expect(calls).toBe(1);
});

it('the first payload after the answer keeps the area and shows the points the answer named', async () => {
  registerFetch(async () => named(['inside']));
  await submitPlaceArea('INVENTED-place', 'walk-a');
  const presented = getArea().presented;
  expect(presented?.showLayers).toBe(true);
  // While no payload is held, no filtered layer is shown.
  expect(shown()).toBeNull();
  registerLayers(places(['inside', 'outside']));
  expect(getArea().presented).toBe(presented);
  expect(shown()).toEqual(['inside']);
  expect(selectedAreaRequest()).toEqual(PLACE);
});

it('the first payload while the request is on its way keeps the request and its answer', async () => {
  let finish!: (reply: ReturnType<typeof named>) => void;
  registerFetch(
    () =>
      new Promise((resolve) => {
        finish = resolve;
      }),
  );
  const pending = submitPlaceArea('INVENTED-place', 'walk-a');
  registerLayers(places(['inside', 'outside']));
  finish(named(['inside']));
  await pending;
  expect(getArea().presented?.showLayers).toBe(true);
  expect(shown()).toEqual(['inside']);
  expect(selectedAreaRequest()).toEqual(PLACE);
});

it('a withdrawn payload keeps the area and shows no filtered layer', async () => {
  registerLayers(places(['inside', 'outside']));
  registerFetch(async () => named(['inside']));
  await submitPlaceArea('INVENTED-place', 'walk-a');
  const presented = getArea().presented;
  expect(shown()).toEqual(['inside']);
  registerLayers(null);
  expect(getArea().presented).toBe(presented);
  expect(getArea().presented?.showLayers).toBe(true);
  expect(getArea().filtered).toBeNull();
  expect(selectedAreaRequest()).toEqual(PLACE);
});

it('a payload withdrawn and then replaced shows the named points of the new payload', async () => {
  registerLayers(places(['inside', 'outside']));
  registerFetch(async () => named(['inside', 'late']));
  await submitPlaceArea('INVENTED-place', 'walk-a');
  const presented = getArea().presented;
  expect(shown()).toEqual(['inside']);
  registerLayers(null);
  expect(getArea().filtered).toBeNull();
  const next = places(['late', 'outside', 'other']);
  registerLayers(next);
  expect(getArea().presented).toBe(presented);
  // Neither the whole new layer nor the point of the layer before.
  expect(shown()).toEqual(['late']);
  expect(getArea().filtered?.layers[0]?.features[0]).toBe(
    next.layers[0]!.features[0],
  );
});

it('a payload of the release of the answer keeps the area', async () => {
  registerLayers(places(['inside', 'outside']), 'INVENTED-release');
  registerFetch(async () => named(['inside']));
  await submitPlaceArea('INVENTED-place', 'walk-a');
  const presented = getArea().presented;
  registerLayers(places(['inside', 'outside']), 'INVENTED-release');
  expect(getArea().presented).toBe(presented);
  expect(shown()).toEqual(['inside']);
});

it('a payload of another release clears the area', async () => {
  registerLayers(places(['inside', 'outside']), 'INVENTED-release');
  registerFetch(async () => named(['inside']));
  await submitPlaceArea('INVENTED-place', 'walk-a');
  expect(getArea().presented?.showLayers).toBe(true);
  expect(shown()).toEqual(['inside']);
  registerLayers(places(['inside', 'outside']), 'INVENTED-release-b');
  expect(getArea().presented).toBeNull();
  expect(getArea().filtered).toBeNull();
  expect(getArea().ownPin).toBeNull();
});

it('a payload of another release than an answer the visitor left keeps the request on its way', async () => {
  registerLayers(places(['inside', 'outside']), 'INVENTED-release');
  registerFetch(async () => named(['inside']));
  await submitPlaceArea('INVENTED-place', 'walk-a');
  resetArea();
  expect(getArea().presented).toBeNull();
  let finish!: (reply: ReturnType<typeof named>) => void;
  registerFetch(
    () =>
      new Promise((resolve) => {
        finish = resolve;
      }),
  );
  const pending = submitPlaceArea('INVENTED-place', 'walk-a');
  // The answer that was left is of another release than this payload.
  registerLayers(places(['inside', 'outside']), 'INVENTED-release-b');
  finish(named(['inside'], 'INVENTED-release-b'));
  await pending;
  expect(getArea().presented?.showLayers).toBe(true);
  expect(shown()).toEqual(['inside']);
  expect(selectedAreaRequest()).toEqual(PLACE);
});

it('an answer of another release than the held payload shows none of its points', async () => {
  registerLayers(places(['inside', 'outside']), 'INVENTED-release-b');
  registerFetch(async () => named(['inside']));
  await submitPlaceArea('INVENTED-place', 'walk-a');
  const presented = getArea().presented;
  expect(presented?.showLayers).toBe(true);
  expect(getArea().filtered).toBeNull();
  // The payload of the answer's own release then shows the named point.
  registerLayers(places(['inside', 'outside']), 'INVENTED-release');
  expect(getArea().presented).toBe(presented);
  expect(shown()).toEqual(['inside']);
});

it('a presented area that no answer named gets no point of a new payload', async () => {
  registerFetch(async () => named(['inside']));
  await submitPlaceArea('INVENTED-place', 'walk-a');
  const area = getArea();
  // The same words in another object: the answer above did not name this one.
  replaceArea({ ...area, presented: { ...area.presented! } });
  registerLayers(places(['inside', 'outside']));
  expect(getArea().presented?.showLayers).toBe(true);
  expect(shown()).toEqual([]);
});

it('a layer payload never brings back an answer that the visitor left', async () => {
  let finish!: (reply: ReturnType<typeof named>) => void;
  registerFetch(
    () =>
      new Promise((resolve) => {
        finish = resolve;
      }),
  );
  const pending = submitPlaceArea('INVENTED-place', 'walk-a');
  dispatch({ type: 'escape' });
  registerLayers(places(['inside', 'outside']));
  finish(named(['inside']));
  await pending;
  expect(getArea().presented).toBeNull();
  expect(getArea().filtered).toBeNull();
  expect(selectedAreaRequest()).toBeNull();
});

function accepted() {
  return {
    status: 200,
    json: async () => ({
      tool: 'make_area',
      status: 'OK',
      call_id: 'INVENTED-call',
      engine: 'embedded',
      release_id: 'INVENTED-release',
      blocks: [],
      facts: [],
      caveat_keys: [],
      payload: {
        area_id: 'area-INVENTED',
        units: {},
        snap_report: null,
        record: { anchor_cell: null, traffic: 'free_flow', shape: 'polygon' },
        outline: {
          type: 'Polygon',
          coordinates: [
            [
              [0, 0],
              [1, 0],
              [1, 1],
              [0, 0],
            ],
          ],
        },
        point_feature_ids: {},
      },
    }),
  };
}

it.each(['escape', 'select-tool'] as const)(
  '%s forgets the request of an accepted area',
  async (type) => {
    registerFetch(async () => accepted());
    await submitPlaceArea('INVENTED-place-a', 'walk-a');
    expect(selectedAreaRequest()).toEqual({
      place_key: 'INVENTED-place-a',
      mode: 'walk',
      cutoff: 5,
    });
    dispatch(type === 'escape' ? { type } : { type, tool: 'polygon' });
    expect(selectedAreaRequest()).toBeNull();
  },
);

it('a late area answer cannot remember an escaped selection before the next accepted area', async () => {
  let finish!: (reply: ReturnType<typeof accepted>) => void;
  registerFetch(
    () =>
      new Promise((resolve) => {
        finish = resolve;
      }),
  );
  const pendingA = submitPlaceArea('INVENTED-place-a', 'walk-a');
  dispatch({ type: 'escape' });
  finish(accepted());
  await pendingA;
  expect(selectedAreaRequest()).toBeNull();
  // Submissions are serialized by the existing lock: B is accepted after A settles.
  registerFetch(async () => accepted());
  await submitPlaceArea('INVENTED-place-b', 'walk-a');
  expect(selectedAreaRequest()).toEqual({
    place_key: 'INVENTED-place-b',
    mode: 'walk',
    cutoff: 5,
  });
});
