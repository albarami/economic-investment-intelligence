import type { Layer } from '@deck.gl/core';
import { expect, it, vi } from 'vitest';
import {
  CENTRE_CELLS,
  CENTRE_REACH_PX,
  inTheMiddle,
  viewOf,
} from '../../src/stage/layers/middle';
import { projectionOver } from '../fixtures/projection-over';

const CENTRE = { lng: 10, lat: 20 };

const MAP = projectionOver(() => CENTRE);

function layer(id: string, data: unknown): Layer {
  return { id, props: { pickable: true, data } } as unknown as Layer;
}

/** An invented square around a place, `half` thousandths to each side. */
function square(id: string, half: number, east = 0) {
  const [x, y, d] = [CENTRE.lng + east / 1000, CENTRE.lat, half / 1000];
  return {
    properties: { featureId: id },
    geometry: {
      type: 'Polygon',
      coordinates: [
        [
          [x - d, y - d],
          [x + d, y - d],
          [x + d, y + d],
          [x - d, y + d],
          [x - d, y - d],
        ],
      ],
    },
  };
}

function point(featureId: string, east: number, north = 0) {
  return {
    featureId,
    position: [CENTRE.lng + east / 1000, CENTRE.lat + north / 1000],
  };
}

const none = () => vi.fn(() => [] as string[]);

it('names the shapes that hold the place, then the points in reach', () => {
  const shapes = layer('zones', {
    features: [
      square('SYN-wide', 90),
      square('SYN-far', 5, 60),
      square('SYN-small', 30),
    ],
  });
  const points = layer('places', [
    point('SYN-beyond', CENTRE_REACH_PX + 1),
    point('SYN-corner', CENTRE_REACH_PX - 1, CENTRE_REACH_PX - 1),
    point('SYN-near', 12),
    point('SYN-here-a', 0),
    point('SYN-here-b', 0),
  ]);
  const pick = none();
  const expected = [
    'SYN-small',
    'SYN-wide',
    'SYN-here-a',
    'SYN-here-b',
    'SYN-near',
  ];
  expect(inTheMiddle(MAP, [shapes, points], pick)).toEqual(expected);
  // The same view gives the same order again, and no pick was needed.
  expect(inTheMiddle(MAP, [shapes, points], pick)).toEqual(expected);
  expect(pick).not.toHaveBeenCalled();
});

/** A line through places given as `point` gives them. */
function line(featureId: string, ...at: [number, number][]) {
  return {
    featureId,
    path: at.map(([east, north]) => point('', east, north).position),
  };
}

it('names every line in reach, however many lie on one another', () => {
  // The ends are far outside the reach; the course decides.
  const ids = Array.from({ length: 101 }, (_, index) => `SYN-line-${index}`);
  const lines = layer('rail', [
    line('SYN-beyond', [-900, 25], [900, 25]),
    ...ids.map((id) => line(id, [-900, 10], [900, 10])),
    line('SYN-near', [-900, -5], [0, -5], [900, 400]),
  ]);
  const pick = none();
  expect(inTheMiddle(MAP, [lines], pick)).toEqual(['SYN-near', ...ids]);
  expect(pick).not.toHaveBeenCalled();
});

it('names a neighbour whose outline is near, also from the same layer', () => {
  const pick = none();
  const shapes = layer('parcels', {
    features: [
      square('SYN-far', 10, 60),
      square('SYN-neighbour', 10, 30),
      square('SYN-own', 15),
    ],
  });
  expect(inTheMiddle(MAP, [shapes], pick)).toEqual([
    'SYN-own',
    'SYN-neighbour',
  ]);
  expect(pick).not.toHaveBeenCalled();
});

it('measures on a map that is turned and leaning, in order', () => {
  // A quarter turn, and a pixel up the map covers three times the ground.
  const turned = {
    ...MAP,
    project: ([lng, lat]: [number, number]) => ({
      x: 320 + (lat - CENTRE.lat) * 1000,
      y: 240 + ((lng - CENTRE.lng) * 1000) / 3,
    }),
    unproject: ([x, y]: [number, number]) => ({
      lng: CENTRE.lng + (3 * (y - 240)) / 1000,
      lat: CENTRE.lat + (x - 320) / 1000,
    }),
  } as unknown as typeof MAP;
  const points = layer('places', [
    point('SYN-east', 60),
    point('SYN-north', 0, 20),
    point('SYN-north-beyond', 0, 30),
  ]);
  expect(inTheMiddle(MAP, [points], none())).toEqual(['SYN-north']);
  expect(inTheMiddle(turned, [points], none())).toEqual([
    'SYN-north',
    'SYN-east',
  ]);
});

it.each([0, 1, 2, 3] as const)(
  'reaches the same distance to every side of a leaning map: %i quarters',
  (quarters) => {
    const map = projectionOver(() => CENTRE, quarters);
    // Places all around, given by where they stand on the screen.
    const ring = (name: string, reach: number) =>
      Array.from({ length: 24 }, (_, index) => {
        const angle = (index * Math.PI) / 12;
        const { lng, lat } = map.unproject([
          320 + reach * Math.cos(angle),
          240 + reach * Math.sin(angle),
        ]);
        return { featureId: `SYN-${name}-${index}`, position: [lng, lat] };
      });
    const inside = ring('inside', CENTRE_REACH_PX - 0.1);
    const outside = ring('outside', CENTRE_REACH_PX + 0.1);
    const places = layer('places', [...outside, ...inside]);
    expect(inTheMiddle(map, [places], none()).sort()).toEqual(
      inside.map(({ featureId }) => featureId).sort(),
    );
  },
);

it.each([-23, 24])(
  'names every line in reach on a leaning map: %i pixels down',
  (down) => {
    const map = projectionOver(() => CENTRE, 1);
    const course = (pixels: number): [number, number][] => {
      const east = (map.unproject([320, 240 + pixels]).lng - CENTRE.lng) * 1000;
      return [
        [east, -100],
        [east, 100],
      ];
    };
    const beyond = Math.sign(down) * (CENTRE_REACH_PX + 0.1);
    const ids = Array.from({ length: 101 }, (_, index) => `SYN-line-${index}`);
    const lines = layer('rail', [
      line('SYN-beyond', ...course(beyond)),
      ...ids.map((id) => line(id, ...course(down))),
    ]);
    expect(inTheMiddle(map, [lines], none())).toEqual(ids);
  },
);

it('names a line through the middle that ends far behind the viewer', () => {
  const map = projectionOver(() => CENTRE, 1);
  const lines = layer('rail', [
    line('SYN-through', [-9000, -90], [9000, 90]),
    line('SYN-beside', [-9000, 100], [9000, 100]),
  ]);
  expect(inTheMiddle(map, [lines], none())).toEqual(['SYN-through']);
});

it('picks only in a layer of cells, each name once', () => {
  const cells = layer('night', [{ cell: 'SYN', classId: 'SYN' }]);
  const points = layer('places', [point('SYN-here', 0)]);
  const pick = vi.fn(() => ['SYN-cell', 'SYN-here', 'SYN-cell']);
  expect(inTheMiddle(MAP, [cells, points], pick)).toEqual([
    'SYN-here',
    'SYN-cell',
  ]);
  expect(pick).toHaveBeenCalledExactlyOnceWith({
    x: 320,
    y: 240,
    radius: CENTRE_REACH_PX,
    depth: CENTRE_CELLS,
    layerIds: ['night'],
  });
});

it('asks nothing where no layer is open', () => {
  const pick = none();
  expect(inTheMiddle(MAP, [], pick)).toEqual([]);
  expect(pick).not.toHaveBeenCalled();
});

it('takes another place or another zoom for another view', () => {
  const at = (lng: number, zoom: number) =>
    viewOf({
      getCenter: () => ({ lng, lat: 20 }),
      getZoom: () => zoom,
    } as unknown as Parameters<typeof viewOf>[0]);
  expect(at(10, 15)).toBe(at(10, 15));
  expect(at(10, 15)).not.toBe(at(11, 15));
  expect(at(10, 15)).not.toBe(at(10, 16));
});
