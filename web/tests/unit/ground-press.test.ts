/**
 * A press on the ground and what the page asks for it (S3-T31, S3-T32): the
 * exact requests, the reach, the second place, Back, Start over, and the
 * answers that come back late. Every point, key and figure is invented.
 */
import { afterEach, beforeEach, expect, it, vi } from 'vitest';

import {
  DISTANCE_PRESETS,
  DRIVE_PRESETS,
  WALK_PRESETS,
} from '../../src/controls/presets';
import { SINGLE_PRESS_MS, watchGround } from '../../src/journeys/press/ground';
import type { DrawingEvent } from '../../src/stage/map-boot';
import {
  activePort,
  backPlace,
  cancelSecond,
  changeToSecond,
  choosePlace,
  chooseReach,
  compareSecond,
  dispatch,
  holdArea,
  keepQuestion,
  leaveArea,
  pressPlace,
  registerFetch,
  registerLayers,
  registerPageRelease,
  registerPort,
  releaseAreaClient,
  releasePort,
  resetArea,
  restoreArea,
  retryPlace,
  submitPlaceArea,
} from '../../src/state/area-actions';
import { getArea, holdsCoordinateText } from '../../src/state/store';
import { plainPort } from '../fixtures/plain-port';
import {
  PLACE_KEY,
  RELEASE,
  SECOND_SPOT,
  SPOT,
  THIRD_SPOT,
  areaIdOf,
  placeService,
  settle,
  spotAnswer,
} from '../fixtures/pressed-place';

const MAKE = '/api/tools/make_area';
const POINT = '/api/tools/point_context';
const FIRST = { mode: 'distance', cutoff: 500 };
const REACHES = [...DISTANCE_PRESETS, ...WALK_PRESETS, ...DRIVE_PRESETS];
const pin = (spot: typeof SPOT) => ({ kind: 'pin', pin: spot }) as const;

let service: ReturnType<typeof placeService>;
let port = 0;

function begin(options: Parameters<typeof placeService>[0] = {}) {
  service = placeService(options);
  registerFetch(service.fetchLike as never);
  vi.stubGlobal('fetch', service.chainFetch);
  return service;
}

/** Lets every answer that waits go, oldest first, until none is left. */
async function letAllGo() {
  await settle();
  while (service.waiting) {
    service.letGo(0);
    await settle();
  }
}

async function accepted(spot = SPOT) {
  pressPlace(pin(spot));
  await letAllGo();
  expect(getArea().choice?.answer?.read.kind).toBe('held');
  return getArea();
}

const made = () => service.posted.filter((item) => item.path === MAKE);
const read = () => service.posted.filter((item) => item.path === POINT);

beforeEach(() => {
  port = registerPort(plainPort(320, 320));
  registerPageRelease(RELEASE);
});

afterEach(() => {
  vi.useRealTimers();
  resetArea();
  registerLayers(null);
  releasePort(port);
  releaseAreaClient();
  registerPageRelease(null);
  vi.unstubAllGlobals();
});

it('T1 a press on land asks for its area and for what is held there, and stands on the centre of the service', async () => {
  begin();
  const own = { latitude: 0.5000004, longitude: 0.4999996 };
  pressPlace(pin(own));
  expect(getArea().choice).toMatchObject({
    phase: 'pending',
    centre: null,
    answer: null,
  });
  expect(getArea().presented).toBeNull();
  await settle();
  expect(service.posted).toStrictEqual([
    { path: MAKE, body: { ...own, ...FIRST } },
    { path: POINT, body: { area_id: areaIdOf(SPOT, FIRST) } },
  ]);
  const area = getArea();
  expect(area.choice).toMatchObject({
    phase: 'accepted',
    centre: SPOT,
    presetId: 'distance-b',
    release: RELEASE,
  });
  expect(area.choice?.answer?.read.kind).toBe('held');
  expect(area.presented).toMatchObject({
    showLayers: true,
    mode: 'distance',
    cutoff: 500,
    outline: { type: 'Circle', radius_m: 500 },
  });
  // The answer page keeps only an area that holds its identifier.
  expect(area.areaId).toBe(areaIdOf(SPOT, FIRST));
  expect(area.pointAreaId).toBe(areaIdOf(SPOT, FIRST));
});

it.each([
  ['the sea or abroad', 'sea', 'outside'],
  ['a place without data', 'empty', 'no_data'],
  ['a request that failed', 'broken', 'failed'],
] as const)(
  'T1 %s has its own state, and no pin, no reach and no answer',
  async (_name, option, phase) => {
    begin({ [option]: [SPOT] });
    pressPlace(pin(SPOT));
    await settle();
    expect(service.posted).toStrictEqual([
      { path: MAKE, body: { ...SPOT, ...FIRST } },
    ]);
    const area = getArea();
    expect(area.choice).toMatchObject({ phase, centre: null, answer: null });
    expect(area.presented).toBeNull();
    expect(area.ownPin).toBeNull();
    expect(area).not.toHaveProperty('areaId');
    expect(area).not.toHaveProperty('pointAreaId');
  },
);

it('T1 a point in the sea never keeps the card of the place before it', async () => {
  begin({ sea: [SECOND_SPOT] });
  const first = await accepted();
  pressPlace(pin(SECOND_SPOT));
  changeToSecond();
  await settle();
  const area = getArea();
  expect(area.choice).toMatchObject({
    phase: 'outside',
    origin: pin(SECOND_SPOT),
    centre: null,
    answer: null,
  });
  expect(area.choice?.answer).not.toBe(first.choice?.answer);
  expect(area.presented).toBeNull();
  expect(area).not.toHaveProperty('areaId');
  expect(read()).toHaveLength(1);
});

it('T1 Retry asks again with the same body, and the answer is shown', async () => {
  begin({ broken: [SPOT] });
  pressPlace(pin(SPOT));
  await settle();
  expect(getArea().choice?.phase).toBe('failed');
  service.state.broken = [];
  void retryPlace();
  expect(getArea().choice).toMatchObject({ phase: 'pending', answer: null });
  await settle();
  expect(made().map((item) => item.body)).toStrictEqual([
    { ...SPOT, ...FIRST },
    { ...SPOT, ...FIRST },
  ]);
  expect(getArea().choice?.phase).toBe('accepted');
  expect(getArea().choice?.answer).not.toBeNull();
});

it.each([
  [
    'an answer that is not the closed shape',
    (areaId: string, first: number) => {
      const answer = spotAnswer(areaId, { first });
      (answer.body as { tool: string }).tool = 'make_area';
      return answer;
    },
  ],
  [
    'a figure whose chain is refused',
    (areaId: string, first: number) => {
      const answer = spotAnswer(areaId, { first });
      answer.book.chains.get(answer.ids.area)!.method_key = 'INVENTED-method';
      return answer;
    },
  ],
])(
  'T1 %s is a failed read: no pin, no reach, no figure',
  async (_n, answer) => {
    begin({ answer });
    pressPlace(pin(SPOT));
    await settle();
    const area = getArea();
    expect(area.choice).toMatchObject({ phase: 'failed', answer: null });
    expect(area.presented).toBeNull();
    expect(area).not.toHaveProperty('areaId');
  },
);

/** A map that says what a visitor did, and nothing else. */
function ground() {
  const listeners = new Map<string, Set<(event: DrawingEvent) => void>>();
  const target = {
    bind(type: string, listener: (event: DrawingEvent) => void) {
      listeners.set(type, (listeners.get(type) ?? new Set()).add(listener));
    },
    unbind(type: string, listener: (event: DrawingEvent) => void) {
      listeners.get(type)?.delete(listener);
    },
  };
  const stop = watchGround(target, (at) =>
    pressPlace(pin(activePort()!.unproject(at))),
  );
  return {
    stop,
    say(type: string, x = 224, y = 96) {
      const event = { type, x, y, longitude: 0, latitude: 0, key: '' };
      for (const listener of listeners.get(type) ?? []) listener(event);
    },
    bound: () =>
      [...listeners.values()].reduce((sum, set) => sum + set.size, 0),
  };
}

it('T2 one press on the ground chooses the point of that pixel, after the wait', () => {
  vi.useFakeTimers();
  begin();
  const map = ground();
  map.say('click');
  vi.advanceTimersByTime(SINGLE_PRESS_MS - 1);
  expect(service.posted).toStrictEqual([]);
  vi.advanceTimersByTime(1);
  // The point of that pixel, through the same port as the keyboard target.
  const point = activePort()!.unproject({ x: 224, y: 96 });
  expect(point).not.toStrictEqual(activePort()!.centre());
  expect(service.posted).toStrictEqual([
    { path: MAKE, body: { ...point, ...FIRST } },
  ]);
});

it.each([
  ['a drag', ['click', 'dragstart']],
  ['a drag that the map moves with', ['click', 'movestart']],
  ['a pinch', ['click', 'zoomstart']],
  ['a wheel zoom', ['zoomstart', 'click', 'zoomstart']],
  ['a turn of the map', ['click', 'rotatestart']],
  ['a tilt of the map', ['click', 'pitchstart']],
  ['a double press', ['click', 'click', 'dblclick']],
  ['a double press that the map names late', ['click', 'click']],
])('T2 %s chooses nothing', (_name, said) => {
  vi.useFakeTimers();
  begin();
  const map = ground();
  for (const type of said) map.say(type);
  vi.advanceTimersByTime(10 * SINGLE_PRESS_MS);
  expect(service.posted).toStrictEqual([]);
  expect(getArea().choice).toBeUndefined();
  // The control of this case: the same map takes one plain press.
  map.say('click');
  vi.advanceTimersByTime(SINGLE_PRESS_MS);
  expect(service.posted).toHaveLength(1);
});

it('T2 a press while a shape is drawn chooses nothing', () => {
  vi.useFakeTimers();
  begin();
  const map = ground();
  dispatch({ type: 'select-tool', tool: 'polygon' });
  map.say('click');
  vi.advanceTimersByTime(SINGLE_PRESS_MS);
  expect(service.posted).toStrictEqual([]);
  dispatch({ type: 'escape' });
  map.say('click');
  vi.advanceTimersByTime(SINGLE_PRESS_MS);
  expect(service.posted).toHaveLength(1);
});

it('T2 a watch that ended hears nothing and leaves no listener', () => {
  vi.useFakeTimers();
  begin();
  const map = ground();
  expect(map.bound()).toBeGreaterThan(0);
  map.say('click');
  map.stop();
  vi.advanceTimersByTime(SINGLE_PRESS_MS);
  map.say('click');
  vi.advanceTimersByTime(SINGLE_PRESS_MS);
  expect(service.posted).toStrictEqual([]);
  expect(map.bound()).toBe(0);
});

it('T7 nine reaches from one point: the body holds the same point each time and no other field', async () => {
  begin();
  expect(REACHES.map((reach) => [reach.mode, reach.cutoff])).toStrictEqual([
    ['distance', 250],
    ['distance', 500],
    ['distance', 1000],
    ['walk', 5],
    ['walk', 10],
    ['walk', 15],
    ['drive', 5],
    ['drive', 10],
    ['drive', 15],
  ]);
  await accepted(SECOND_SPOT);
  for (const reach of REACHES) {
    const asked = chooseReach(reach.id);
    // The old answer goes at once.
    expect(getArea().choice).toMatchObject({ phase: 'pending', answer: null });
    expect(getArea().presented).toBeNull();
    await asked;
    expect(getArea().choice).toMatchObject({
      phase: 'accepted',
      presetId: reach.id,
      origin: pin(SECOND_SPOT),
    });
    expect(getArea().presented).toMatchObject({
      mode: reach.mode,
      cutoff: reach.cutoff,
    });
  }
  expect(
    made()
      .slice(1)
      .map((item) => item.body),
  ).toStrictEqual(
    REACHES.map((reach) => ({
      ...SECOND_SPOT,
      mode: reach.mode,
      cutoff: reach.cutoff,
    })),
  );
  expect(read().map((item) => item.body)).toStrictEqual(
    [FIRST, ...REACHES].map((reach) => ({
      area_id: areaIdOf(SECOND_SPOT, reach),
    })),
  );
});

it('T7 nine reaches from one key: the body holds the same key each time, and the key never becomes a point', async () => {
  begin();
  await choosePlace({ kind: 'key', placeKey: PLACE_KEY });
  for (const reach of REACHES) await chooseReach(reach.id);
  expect(made().map((item) => item.body)).toStrictEqual(
    [FIRST, ...REACHES].map((reach) => ({
      place_key: PLACE_KEY,
      mode: reach.mode,
      cutoff: reach.cutoff,
    })),
  );
  expect(getArea().ownPin).toBeNull();
  expect(getArea().choice?.origin).toStrictEqual({
    kind: 'key',
    placeKey: PLACE_KEY,
  });
});

it('T9 a second press asks nothing, and compare asks for the second place at the reach of the first', async () => {
  begin();
  await accepted();
  await chooseReach('walk-a');
  const first = getArea();
  const asked = service.posted.length;
  pressPlace(pin(SECOND_SPOT));
  await settle();
  expect(service.posted).toHaveLength(asked);
  expect(getArea().second).toStrictEqual({
    origin: pin(SECOND_SPOT),
    named: null,
    phase: 'offered',
    centre: null,
    answer: null,
  });
  expect(getArea().choice).toBe(first.choice);
  await compareSecond();
  expect(service.posted.slice(asked)).toStrictEqual([
    { path: MAKE, body: { ...SECOND_SPOT, mode: 'walk', cutoff: 5 } },
    {
      path: POINT,
      body: { area_id: areaIdOf(SECOND_SPOT, { mode: 'walk', cutoff: 5 }) },
    },
  ]);
  expect(getArea().second).toMatchObject({
    phase: 'compared',
    centre: SECOND_SPOT,
  });
  expect(getArea().second?.answer?.read.kind).toBe('held');
  // The first place is untouched: it is still the accepted area.
  expect(getArea().choice).toBe(first.choice);
  expect(getArea().areaId).toBe(first.areaId);
});

it('T9 two reaches are never mixed: another reach takes the answer of both places at once', async () => {
  begin();
  await accepted();
  pressPlace(pin(SECOND_SPOT));
  await compareSecond();
  expect(getArea().second?.phase).toBe('compared');
  const asked = chooseReach('distance-c');
  expect(getArea().choice).toMatchObject({ phase: 'pending', answer: null });
  expect(getArea().second).toMatchObject({ phase: 'pending', answer: null });
  await asked;
  expect(getArea().choice).toMatchObject({ presetId: 'distance-c' });
  expect(getArea().second?.phase).toBe('compared');
  expect(
    made()
      .slice(-2)
      .map((item) => item.body),
  ).toStrictEqual([
    { ...SPOT, mode: 'distance', cutoff: 1000 },
    { ...SECOND_SPOT, mode: 'distance', cutoff: 1000 },
  ]);
});

it.each(['area', 'evidence'])(
  'cancel during the first place %s wait keeps only its new reach',
  async (wait) => {
    begin({ manual: true });
    await accepted();
    pressPlace(pin(SECOND_SPOT));
    const comparing = compareSecond();
    await letAllGo();
    await comparing;
    expect(getArea().second?.phase).toBe('compared');

    const before = service.posted.length;
    const changing = chooseReach('distance-c');
    if (wait === 'evidence') {
      service.letGo(0);
      await settle();
    }
    expect(getArea().choice?.phase).toBe(
      wait === 'area' ? 'pending' : 'accepted',
    );
    expect(getArea().second?.phase).toBe('pending');
    cancelSecond();
    await letAllGo();
    await changing;

    expect(getArea().choice?.answer?.read.kind).toBe('held');
    expect(getArea().choice?.presetId).toBe('distance-c');
    const reach = { mode: 'distance', cutoff: 1000 };
    expect(service.posted.slice(before)).toStrictEqual([
      { path: MAKE, body: { ...SPOT, ...reach } },
      { path: POINT, body: { area_id: areaIdOf(SPOT, reach) } },
    ]);
    expect(getArea().second).toBeNull();
  },
);

it('T9 cancel leaves the first place and its answer as they were', async () => {
  begin();
  const first = await accepted();
  pressPlace(pin(SECOND_SPOT));
  cancelSecond();
  expect(getArea().second).toBeNull();
  expect(getArea().choice).toBe(first.choice);
  expect(getArea().presented).toBe(first.presented);
  expect(getArea().areaId).toBe(first.areaId);
  expect(made()).toHaveLength(1);
});

it('T9 change to this place asks for the second spot as a first place, at the same reach', async () => {
  begin();
  await accepted();
  await chooseReach('walk-b');
  pressPlace(pin(SECOND_SPOT));
  changeToSecond();
  await settle();
  expect(made().at(-1)?.body).toStrictEqual({
    ...SECOND_SPOT,
    mode: 'walk',
    cutoff: 10,
  });
  expect(getArea().choice).toMatchObject({
    phase: 'accepted',
    origin: pin(SECOND_SPOT),
  });
  expect(getArea().second).toBeNull();
});

it.each(['area', 'evidence', 'comparison'])(
  'Back resumes the held %s at its own reach with its questions and comparison',
  async (wait) => {
    begin({ manual: true });
    void choosePlace({ kind: 'key', placeKey: PLACE_KEY }, null, 'walk-b');
    await letAllGo();
    keepQuestion('places_nearby');
    pressPlace(pin(SECOND_SPOT));
    void compareSecond();
    if (wait !== 'comparison') {
      await letAllGo();
      void chooseReach('drive-a');
      if (wait === 'evidence') {
        service.letGo();
        await settle();
      }
    }
    const held = holdArea();
    const before = made().length;
    leaveArea();
    expect(restoreArea(held)).toBe(true);
    await letAllGo();
    const reach =
      wait === 'comparison'
        ? { mode: 'walk', cutoff: 10 }
        : { mode: 'drive', cutoff: 5 };
    expect(
      made()
        .slice(before)
        .map(({ body }) => body),
    ).toStrictEqual([
      ...(wait === 'comparison' ? [] : [{ place_key: PLACE_KEY, ...reach }]),
      { ...SECOND_SPOT, ...reach },
    ]);
    expect(getArea().choice?.questions).toEqual(['places_nearby']);
    expect(getArea().choice?.answer?.read.kind).toBe('held');
    expect(getArea().second?.phase).toBe('compared');
  },
);

it('Back refuses an unfinished place when another release is already known', async () => {
  begin({ manual: true });
  pressPlace(pin(SPOT));
  const held = holdArea();
  leaveArea();
  registerPageRelease('rel_other');
  expect(restoreArea(held)).toBe(false);
  await letAllGo();
  expect(getArea().releaseChanged).toBe(true);
  expect(getArea().choice).toBeUndefined();
  expect(service.posted).toHaveLength(1);
});

it('T10 Back from the comparison brings the first place as it was', async () => {
  begin();
  const first = await accepted();
  pressPlace(pin(SECOND_SPOT));
  await compareSecond();
  backPlace();
  expect(getArea().second).toBeNull();
  expect(getArea().choice).toBe(first.choice);
  expect(getArea().areaId).toBe(first.areaId);
});

it('T10 Back from a place that replaced another brings that earlier place, and asks nothing', async () => {
  begin();
  const first = await accepted();
  pressPlace(pin(SECOND_SPOT));
  changeToSecond();
  await settle();
  expect(getArea().choice?.origin).toStrictEqual(pin(SECOND_SPOT));
  const asked = service.posted.length;
  backPlace();
  expect(getArea().choice).toBe(first.choice);
  expect(getArea().areaId).toBe(first.areaId);
  expect(getArea().presented).toBe(first.presented);
  expect(service.posted).toHaveLength(asked);
  // One more step leads to the opening.
  backPlace();
  expect(getArea().choice).toBeUndefined();
  expect(getArea().presented).toBeNull();
});

it('T10 Back from the first place leads to the opening', async () => {
  begin();
  await accepted();
  backPlace();
  const area = getArea();
  expect(area.choice).toBeUndefined();
  expect(area.presented).toBeNull();
  expect(area).not.toHaveProperty('areaId');
  expect(area).not.toHaveProperty('pointAreaId');
});

it('T10 Back gives up a choice that is still on its way', async () => {
  begin({ manual: true });
  pressPlace(pin(SPOT));
  expect(getArea().choice?.phase).toBe('pending');
  backPlace();
  expect(getArea().choice).toBeUndefined();
  await letAllGo();
  expect(getArea().choice).toBeUndefined();
  expect(getArea().presented).toBeNull();
});

it('T10 Start over clears both places, both answers and every request on its way', async () => {
  begin({ manual: true });
  await accepted();
  pressPlace(pin(SECOND_SPOT));
  void compareSecond();
  expect(getArea().second?.phase).toBe('pending');
  resetArea();
  await letAllGo();
  const area = getArea();
  expect(area.choice).toBeUndefined();
  expect(area.second).toBeUndefined();
  expect(area.presented).toBeNull();
  expect(area).not.toHaveProperty('areaId');
  // The earlier places are forgotten too: Back leads to the opening.
  pressPlace(pin(THIRD_SPOT));
  await letAllGo();
  pressPlace(pin(SECOND_SPOT));
  changeToSecond();
  resetArea();
  await letAllGo();
  pressPlace(pin(SPOT));
  await letAllGo();
  backPlace();
  expect(getArea().choice).toBeUndefined();
});

it('T10 Start over leaves no first press on its way that may still answer', async () => {
  begin({ manual: true });
  pressPlace(pin(SPOT));
  expect(made()).toHaveLength(1);
  resetArea();
  await letAllGo();
  expect(getArea().choice).toBeUndefined();
  expect(getArea().presented).toBeNull();
  expect(read()).toStrictEqual([]);
});

const ORDERS = [
  [0, 1, 2],
  [0, 2, 1],
  [1, 0, 2],
  [1, 2, 0],
  [2, 0, 1],
  [2, 1, 0],
];

it.each(ORDERS)(
  'T11 the answers of three presses that come back in the order %i, %i, %i leave the newest press alone',
  async (...order) => {
    begin({ manual: true });
    const spots = [SPOT, SECOND_SPOT, THIRD_SPOT];
    for (const spot of spots) pressPlace(pin(spot));
    expect(service.posted.map((item) => item.body)).toStrictEqual(
      spots.map((spot) => ({ ...spot, ...FIRST })),
    );
    const waiting = [0, 1, 2];
    for (const which of order) {
      service.letGo(waiting.indexOf(which));
      waiting.splice(waiting.indexOf(which), 1);
      await settle();
      const { choice, presented } = getArea();
      expect(choice?.origin).toStrictEqual(pin(THIRD_SPOT));
      if (waiting.includes(2)) {
        expect(choice?.phase).toBe('pending');
        expect(presented).toBeNull();
      }
    }
    await letAllGo();
    expect(getArea().choice).toMatchObject({
      phase: 'accepted',
      centre: THIRD_SPOT,
    });
    expect(getArea().choice?.answer).not.toBeNull();
    expect(read().map((item) => item.body)).toStrictEqual([
      { area_id: areaIdOf(THIRD_SPOT, FIRST) },
    ]);
  },
);

it('T11 a late answer of a comparison after Back changes nothing', async () => {
  begin({ manual: true });
  const first = await accepted();
  pressPlace(pin(SECOND_SPOT));
  void compareSecond();
  await settle();
  expect(service.waiting).toBe(1);
  backPlace();
  await letAllGo();
  expect(getArea().second).toBeNull();
  expect(getArea().choice).toBe(first.choice);
});

it('T11 a late answer after a change of reach changes nothing', async () => {
  begin({ manual: true });
  await accepted();
  void chooseReach('walk-a');
  void chooseReach('distance-c');
  expect(service.waiting).toBe(2);
  service.letGo(0);
  await settle();
  expect(getArea().choice).toMatchObject({
    phase: 'pending',
    presetId: 'distance-c',
    answer: null,
  });
  expect(getArea().presented).toBeNull();
  await letAllGo();
  expect(getArea().choice).toMatchObject({
    phase: 'accepted',
    presetId: 'distance-c',
  });
  expect(read().map((item) => item.body)).toStrictEqual([
    { area_id: areaIdOf(SPOT, FIRST) },
    { area_id: areaIdOf(SPOT, { mode: 'distance', cutoff: 1000 }) },
  ]);
});

it('T10 an answer of another release than the page clears the choice and says that the release changed', async () => {
  begin({ release: 'rel_other' });
  pressPlace(pin(SPOT));
  await settle();
  const area = getArea();
  expect(area.releaseChanged).toBe(true);
  expect(area.choice).toBeUndefined();
  expect(area.presented).toBeNull();
  expect(read()).toStrictEqual([]);
  // A page that is told so asks nothing more for a press.
  pressPlace(pin(SPOT));
  expect(made()).toHaveLength(1);
});

it('T10 a later answer of another release takes an accepted place away too', async () => {
  begin();
  await accepted();
  service.state.release = 'rel_other';
  await chooseReach('walk-a');
  expect(getArea().releaseChanged).toBe(true);
  expect(getArea().choice).toBeUndefined();
  expect(getArea()).not.toHaveProperty('areaId');
});

it('T14 an ordinary sentence is no coordinate, and an identifier of a point is one', () => {
  for (const sentence of [
    'What can I open near the old market, and how many people live there?',
    'ماذا يمكن أن أفتح قرب السوق القديم وكم عدد السكان هناك؟',
    'the schema1/part of a plan',
    'ma1 is a name',
  ])
    expect(holdsCoordinateText(sentence), sentence).toBe(false);
  const identifier = areaIdOf(SPOT, FIRST);
  for (const held of [
    identifier,
    `{"area_id":"${identifier}"}`,
    `at ${identifier}`,
  ])
    expect(holdsCoordinateText(held), held).toBe(true);
});

const PERMITS = {
  layers: [{ key: 'construction_pipeline', visible: true, features: [] }],
  sources: [],
  gazetteer_points: [],
} as never;

it('T14 the identifier of a named place stays when the permits of the same release arrive', async () => {
  begin();
  await submitPlaceArea(PLACE_KEY, 'distance-a');
  const identifier = getArea().pointAreaId;
  expect(identifier).toBe(
    made()[0] &&
      areaIdOf(
        { latitude: 0.61, longitude: 0.42 },
        { mode: 'distance', cutoff: 250 },
      ),
  );
  registerLayers(PERMITS, RELEASE);
  expect(getArea().pointAreaId).toBe(identifier);
  expect(getArea()).not.toHaveProperty('areaId');
  expect(getArea().presented?.showLayers).toBe(true);
});

it('T14 choosing another place takes the identifier of the first away', async () => {
  begin();
  await submitPlaceArea(PLACE_KEY, 'distance-a');
  const identifier = getArea().pointAreaId;
  expect(identifier).toContain('ma1/');
  await submitPlaceArea('INVENTED-other', 'walk-a');
  expect(getArea().pointAreaId).not.toBe(identifier);
  expect(getArea().pointAreaId).toContain('/walk/5/');
  service.state.empty = [{ latitude: 0.61, longitude: 0.42 }];
  await submitPlaceArea('INVENTED-third', 'distance-a');
  expect(getArea()).not.toHaveProperty('pointAreaId');
});

it('a pending reply preserves questions asked after area acceptance', async () => {
  begin({ manual: true });
  pressPlace(pin(SPOT));
  service.letGo();
  await settle();
  keepQuestion('places_nearby');
  await letAllGo();
  expect(getArea().choice?.questions).toEqual(['places_nearby']);
});

it('cancelling during the second evidence read ignores even a late change of release', async () => {
  begin({ manual: true });
  const first = await accepted();
  pressPlace(pin(SECOND_SPOT));
  void compareSecond();
  service.letGo();
  await settle();
  expect(read()).toHaveLength(2);
  cancelSecond();
  service.state.release = 'rel_other';
  await letAllGo();
  expect(getArea().choice).toBe(first.choice);
  expect(getArea().second).toBeNull();
});

it.each(['first', 'second'])(
  'a missing client leaves Retry for the unfinished %s place',
  async (which) => {
    begin({ manual: true });
    if (which === 'first') pressPlace(pin(SPOT));
    else {
      await accepted();
      pressPlace(pin(SECOND_SPOT));
      void compareSecond();
    }
    const held = holdArea();
    leaveArea();
    releaseAreaClient();
    restoreArea(held);
    expect(
      (which === 'first' ? getArea().choice : getArea().second)?.phase,
    ).toBe('failed');
    await letAllGo();
    registerFetch(service.fetchLike as never);
    service.state.manual = false;
    if (which === 'first') await retryPlace();
    else await compareSecond();
    expect(
      (which === 'first' ? getArea().choice : getArea().second)?.answer?.read
        .kind,
    ).toBe('held');
  },
);

it('Back cannot clear a release change already signalled by the old reply', async () => {
  begin({ manual: true });
  pressPlace(pin(SPOT));
  const held = holdArea();
  service.state.release = 'rel_other';
  await letAllGo();
  expect(getArea().releaseChanged).toBe(true);
  expect(restoreArea(held)).toBe(false);
  expect(getArea().releaseChanged).toBe(true);
  expect(service.posted).toHaveLength(1);
});

it('a different layer release blocks Back even at the first area wait', async () => {
  begin({ manual: true });
  pressPlace(pin(SPOT));
  const held = holdArea();
  leaveArea();
  registerLayers(PERMITS, 'rel_other');
  expect(restoreArea(held)).toBe(false);
  await letAllGo();
  expect(getArea().releaseChanged).toBe(true);
  expect(service.posted).toHaveLength(1);
  registerLayers(null);
  registerLayers(PERMITS, RELEASE);
});
