import { afterEach, expect, it } from 'vitest';
import {
  registerFetch,
  registerLayers,
  releaseAreaClient,
  registerPort,
  releasePort,
  resetArea,
  submitArea,
  submitPlaceArea,
  submitUseClick,
  submitUsePointer,
  dispatch,
  selectedAreaRequest,
} from '../../src/state/area-actions';
import { getArea, replaceArea } from '../../src/state/store';
import type { LayerPayload } from '../../src/stage/layers/payload';
import { plainPort } from '../fixtures/plain-port';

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
  '%s leaves the accepted area and its request',
  async (type) => {
    registerLayers(places(['inside', 'outside']));
    registerFetch(async () => named(['inside']));
    await submitPlaceArea('INVENTED-place-a', 'walk-a');
    expect(getArea().presented?.showLayers).toBe(true);
    expect(shown()).toEqual(['inside']);
    expect(selectedAreaRequest()).toEqual({
      place_key: 'INVENTED-place-a',
      mode: 'walk',
      cutoff: 5,
    });
    dispatch(type === 'escape' ? { type } : { type, tool: 'polygon' });
    expect(selectedAreaRequest()).toBeNull();
    expect(getArea().presented).toBeNull();
    expect(shown()).toBeNull();
    expect(getArea().ownPin).toBeNull();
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
  registerFetch(async () => accepted());
  await submitPlaceArea('INVENTED-place-b', 'walk-a');
  expect(selectedAreaRequest()).toEqual({
    place_key: 'INVENTED-place-b',
    mode: 'walk',
    cutoff: 5,
  });
});

/** Holds every area request back; each is answered when the test says so. */
function held() {
  const asked: {
    body: unknown;
    answer: (reply: ReturnType<typeof named>) => void;
  }[] = [];
  registerFetch(
    (_path, init) =>
      new Promise((resolve) => {
        asked.push({ body: JSON.parse(String(init.body)), answer: resolve });
      }),
  );
  return asked;
}

it('another place is asked at once while the first is on its way', async () => {
  registerLayers(places(['of-a', 'of-b']));
  const asked = held();
  const first = submitPlaceArea('INVENTED-place-a', 'walk-a');
  const second = submitPlaceArea('INVENTED-place-b', 'walk-a');
  expect(asked.map((row) => row.body)).toEqual([
    { place_key: 'INVENTED-place-a', mode: 'walk', cutoff: 5 },
    { place_key: 'INVENTED-place-b', mode: 'walk', cutoff: 5 },
  ]);
  asked[1]!.answer(named(['of-b']));
  await second;
  const presented = getArea().presented;
  expect(shown()).toEqual(['of-b']);
  asked[0]!.answer(named(['of-a']));
  await first;
  expect(getArea().presented).toBe(presented);
  expect(shown()).toEqual(['of-b']);
  expect(selectedAreaRequest()).toEqual({
    place_key: 'INVENTED-place-b',
    mode: 'walk',
    cutoff: 5,
  });
});

it('the last preset counts, and the same press again asks once', async () => {
  const asked = held();
  const first = submitPlaceArea('INVENTED-place', 'walk-a');
  void submitPlaceArea('INVENTED-place', 'walk-a');
  expect(asked).toHaveLength(1);
  const last = submitPlaceArea('INVENTED-place', 'distance-a');
  expect(asked).toHaveLength(2);
  asked[0]!.answer(named(['inside']));
  await first;
  // The answer that was overtaken shows nothing and frees nothing.
  expect(getArea().presented).toBeNull();
  void submitPlaceArea('INVENTED-place', 'distance-a');
  expect(asked).toHaveLength(2);
  asked[1]!.answer(named(['inside']));
  await last;
  expect(getArea().presented?.shapeKind).toBe('radius');
  expect(selectedAreaRequest()).toEqual({
    place_key: 'INVENTED-place',
    mode: 'distance',
    cutoff: 250,
  });
});

it('a request that Escape left does not hold the same press back', async () => {
  const asked = held();
  const left = submitPlaceArea('INVENTED-place', 'walk-a');
  dispatch({ type: 'escape' });
  const next = submitPlaceArea('INVENTED-place', 'walk-a');
  expect(asked).toHaveLength(2);
  asked[1]!.answer(named(['inside']));
  await next;
  asked[0]!.answer(named(['inside']));
  await left;
  expect(getArea().presented?.showLayers).toBe(true);
  expect(selectedAreaRequest()).toEqual(PLACE);
});

/** Selects the polygon tool and closes a square on an invented map. */
function drawSquare() {
  dispatch({ type: 'select-tool', tool: 'polygon' });
  for (const [x, y] of [
    [20, 20],
    [150, 20],
    [150, 150],
    [20, 20],
  ] as const)
    dispatch({ type: 'pointer', x, y, pointerType: 'mouse' });
}

/** The stored shape of the drawing that was asked for as number `index`. */
const stored = (index: number) => ({
  status: 201,
  json: async () => ({ shape_id: String(index).repeat(64) }),
});

/** Answers each area request by its shape and holds every shape back. */
function heldShapes() {
  const asked: ((reply: ReturnType<typeof stored>) => void)[] = [];
  registerFetch((path) =>
    path.endsWith('/shapes')
      ? new Promise((resolve) => {
          asked.push(resolve);
        })
      : Promise.resolve(named(['inside'])),
  );
  return asked;
}

it.each(['first', 'last'] as const)(
  'a drawing changed on its way is asked again, the %s one answered first',
  async (early) => {
    const token = registerPort(plainPort(320, 320));
    const asked = heldShapes();
    drawSquare();
    const first = submitArea();
    dispatch({ type: 'drag-knob', index: 1, x: 200, y: 40 });
    const last = submitArea();
    // The same drawing pressed once more is asked once.
    void submitArea();
    expect(asked).toHaveLength(2);
    const answers = [
      async () => {
        asked[0]!(stored(1));
        await first;
      },
      async () => {
        asked[1]!(stored(2));
        await last;
      },
    ];
    if (early === 'last') answers.reverse();
    for (const answer of answers) await answer();
    expect(selectedAreaRequest()).toEqual({ shape_id: '2'.repeat(64) });
    expect(getArea().presented?.showLayers).toBe(true);
    releasePort(token);
  },
);

it('a drawing used while a preset is on its way is asked at once', async () => {
  const token = registerPort(plainPort(320, 320));
  const shapes: string[] = [];
  let finish!: (reply: ReturnType<typeof named>) => void;
  registerFetch((path, init) => {
    const body = JSON.parse(String(init.body)) as { place_key?: string };
    if (body.place_key)
      return new Promise((resolve) => {
        finish = resolve;
      });
    if (!path.endsWith('/shapes')) return Promise.resolve(named(['inside']));
    shapes.push(path);
    return Promise.resolve(stored(1));
  });
  drawSquare();
  const preset = submitPlaceArea('INVENTED-place', 'walk-a');
  await submitArea();
  expect(shapes).toHaveLength(1);
  finish(named(['inside']));
  await preset;
  expect(selectedAreaRequest()).toEqual({ shape_id: '1'.repeat(64) });
  releasePort(token);
});

it('a tool chosen while no map is there takes the old drawing away', async () => {
  const first = registerPort(plainPort(320, 320));
  const asked = heldShapes();
  drawSquare();
  const left = submitArea();
  releasePort(first);
  dispatch({ type: 'select-tool', tool: 'radius' });
  const next = registerPort(plainPort(320, 320));
  expect(getArea().session.vertices).toEqual([]);
  expect(getArea().session.phase).toBe('idle');
  asked[0]!(stored(1));
  await left;
  expect(getArea().session.vertices).toEqual([]);
  expect(getArea().presented).toBeNull();
  releasePort(next);
});

it.each(['touch', 'pen'] as const)(
  'a preset pressed before the late click of a %s on Use stays the last press',
  async (pointer) => {
    const token = registerPort(plainPort(320, 320));
    const shapes: ((reply: ReturnType<typeof stored>) => void)[] = [];
    let finish!: (reply: ReturnType<typeof named>) => void;
    registerFetch((path) =>
      path.endsWith('/shapes')
        ? new Promise((resolve) => {
            shapes.push(resolve);
          })
        : new Promise((resolve) => {
            finish = resolve;
          }),
    );
    drawSquare();
    submitUsePointer(pointer);
    const preset = submitPlaceArea('INVENTED-place', 'walk-a');
    submitUseClick(1);
    expect(shapes).toHaveLength(1);
    finish(named(['inside']));
    await preset;
    shapes[0]!(stored(1));
    await Promise.resolve();
    expect(selectedAreaRequest()).toEqual(PLACE);
    expect(getArea().presented?.showLayers).toBe(true);
    releasePort(token);
  },
);
