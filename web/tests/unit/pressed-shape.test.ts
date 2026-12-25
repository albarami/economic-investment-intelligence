import type { Layer } from '@deck.gl/core';
import { describe, expect, it } from 'vitest';
import { pressedShape, shapeAt } from '../../src/stage/layers/pressed-shape';

type Ring = [number, number][];

/** An invented square of `side` hundredths of a degree from its low corner. */
function square(x: number, y: number, side: number): Ring {
  const [east, north] = [x + side, y + side];
  return [
    [x, y],
    [east, y],
    [east, north],
    [x, north],
    [x, y],
  ];
}

function shape(id: string, ...polygons: Ring[][]) {
  return {
    type: 'Feature',
    properties: { featureId: id },
    geometry:
      polygons.length === 1
        ? { type: 'Polygon', coordinates: polygons[0] }
        : { type: 'MultiPolygon', coordinates: polygons },
  };
}

function layer(features: unknown[], props: object = {}): Layer {
  const data = { type: 'FeatureCollection', features };
  return { props: { pickable: true, visible: true, data, ...props } } as Layer;
}

const PLAIN = shape('SYN-plain', [square(0, 0, 4)]);
const HOLED = shape('SYN-holed', [square(10, 0, 8), square(12, 2, 4)]);
const PARTS = shape('SYN-parts', [square(30, 0, 2)], [square(40, 0, 2)]);
const OUTER = shape('SYN-outer', [square(50, 0, 8)]);
const INNER = shape('SYN-inner', [square(52, 2, 2)]);

describe('the shape around a pressed place', () => {
  it.each([
    ['inside', [1, 3], 'SYN-plain'],
    ['on a side', [4, 2], 'SYN-plain'],
    ['on a corner', [0, 0], 'SYN-plain'],
    ['outside its box', [5, 2], null],
    ['inside a holed shape', [11, 1], 'SYN-holed'],
    ['in the hole', [14, 4], null],
    ['on the line of the hole', [12, 3], 'SYN-holed'],
    ['in the second part', [41, 1], 'SYN-parts'],
    ['between the parts', [35, 1], null],
    ['in the inner of two shapes', [53, 3], 'SYN-inner'],
    ['in the outer of two shapes', [51, 1], 'SYN-outer'],
  ] as const)('%s', (_name, place, id) => {
    const rows = [PLAIN, HOLED, PARTS, OUTER, INNER];
    expect(shapeAt([layer(rows)], place)).toBe(id);
    // The order of the rows and their layers decides nothing.
    const turned = [...rows].reverse().map((row) => layer([row]));
    expect(shapeAt(turned, place)).toBe(id);
  });

  it('follows a slanted side and not only the box', () => {
    const slanted: Ring = [
      [0, 0],
      [4, 0],
      [0, 4],
      [0, 0],
    ];
    const rows = [layer([shape('SYN-slanted', [slanted])])];
    expect(shapeAt(rows, [1, 1])).toBe('SYN-slanted');
    expect(shapeAt(rows, [2, 2])).toBe('SYN-slanted');
    expect(shapeAt(rows, [3, 3])).toBeNull();
  });

  it('asks no hidden layer and none without shapes', () => {
    expect(shapeAt([layer([PLAIN], { visible: false })], [1, 1])).toBeNull();
    expect(shapeAt([layer([PLAIN], { pickable: false })], [1, 1])).toBeNull();
    expect(shapeAt([layer([], { data: [{ id: 'SYN' }] })], [1, 1])).toBeNull();
  });

  it.each<[string, Ring]>([
    [
      'an angle',
      [
        [0, 0],
        [4, 0],
        [4, 1],
        [1, 1],
        [1, 4],
        [0, 4],
        [0, 0],
      ],
    ],
    [
      'a yard open to the north, its western wing the wider one',
      [
        [0, 0],
        [8, 0],
        [8, 6],
        [7, 6],
        [7, 1],
        [3, 1],
        [3, 6],
        [0, 6],
        [0, 0],
      ],
    ],
  ])('reads the ground of a building and not of its notch: %s', (_, ring) => {
    // The notch is a parcel of its own, and the mean of the corners is in it.
    const corners = ring.slice(1);
    const mean = [0, 1].map(
      (axis) =>
        corners.reduce((sum, corner) => sum + corner[axis]!, 0) /
        corners.length,
    );
    const notch: Ring =
      corners.length === 6
        ? square(1, 1, 3)
        : [
            [3, 1],
            [7, 1],
            [7, 6],
            [3, 6],
            [3, 1],
          ];
    const layers = [
      layer([shape('SYN-own', [ring]), shape('SYN-notch', [notch])]),
    ];
    expect(shapeAt(layers, mean)).toBe('SYN-notch');
    const press = { object: { ring }, coordinate: [90, 90] };
    expect(pressedShape(press, layers)).toBe('SYN-own');
    // The direction of the ring decides nothing.
    const turned = { ring: [...ring].reverse() };
    expect(pressedShape({ object: turned }, layers)).toBe('SYN-own');
  });

  it('takes the middle of the box where the line of the mean only touches', () => {
    // A bar over a yard open to the south: the mean of the corners lies on
    // the southern side of the bar, which is the northern side of the yard.
    const ring: Ring = [
      [0, 0],
      [2, 0],
      [2, 4],
      [6, 4],
      [6, 0],
      [8, 0],
      [8, 12],
      [0, 12],
      [0, 0],
    ];
    const yard: Ring = [
      [2, 0],
      [6, 0],
      [6, 4],
      [2, 4],
      [2, 0],
    ];
    const layers = [
      layer([shape('SYN-own', [ring]), shape('SYN-yard', [yard])]),
    ];
    expect(shapeAt(layers, [4, 4])).toBe('SYN-yard');
    expect(pressedShape({ object: { ring } }, layers)).toBe('SYN-own');
  });

  it('finds the ground of a building whose mean meets a corner', () => {
    const ring: Ring = [
      [0, 0],
      [2, 0],
      [2, 2],
      [4, 2],
      [4, 4],
      [0, 4],
      [0, 0],
    ];
    const layers = [
      layer([shape('SYN-own', [ring]), shape('SYN-notch', [square(2, 0, 2)])]),
    ];
    expect(shapeAt(layers, [2, 2])).toBe('SYN-notch');
    for (const turned of [ring, [...ring].reverse()]) {
      const press = { object: { ring: turned }, coordinate: [3, 1] };
      expect(pressedShape(press, layers)).toBe('SYN-own');
    }
  });

  it.each<[string, [number, number][]]>([
    [
      'L',
      [
        [0, 0],
        [2, 0],
        [2, 2],
        [4, 2],
        [4, 4],
        [0, 4],
      ],
    ],
    [
      'T',
      [
        [2, 0],
        [4, 0],
        [4, 4],
        [6, 4],
        [6, 6],
        [0, 6],
        [0, 4],
        [2, 4],
      ],
    ],
    [
      'U',
      [
        [0, 0],
        [6, 0],
        [6, 6],
        [4, 6],
        [4, 2],
        [2, 2],
        [2, 6],
        [0, 6],
      ],
    ],
    [
      'comb',
      [
        [0, 0],
        [10, 0],
        [10, 5],
        [8, 5],
        [8, 2],
        [6, 2],
        [6, 5],
        [4, 5],
        [4, 2],
        [2, 2],
        [2, 5],
        [0, 5],
      ],
    ],
  ])('is strictly inside in every turn and mirror: %s', (_, corners) => {
    for (const mirror of [1, -1])
      for (const [a, b] of [
        [1, 0],
        [0, 1],
        [-1, 0],
        [0, -1],
      ] as const) {
        const ring: Ring = [...corners, corners[0]!].map(([x, y]) => [
          a * mirror * x - b * y,
          b * mirror * x + a * y,
        ]);
        const own = layer([shape('SYN-own', [ring])]);
        // Everything around it, the line of the footprint included.
        const around = layer([
          shape('SYN-around', [square(-20, -20, 40), ring]),
        ]);
        const turn = `${mirror} ${a} ${b}`;
        const press = { object: { ring } };
        expect(pressedShape(press, [own]), turn).toBe('SYN-own');
        expect(pressedShape(press, [around]), turn).toBeNull();
      }
  });

  it('leaves a named feature alone and reads the ground under a building', () => {
    const layers = [layer([PLAIN, HOLED])];
    const named = { featureId: 'SYN-point' };
    expect(pressedShape({ object: named, coordinate: [1, 1] }, layers)).toBe(
      null,
    );
    expect(
      pressedShape(
        { object: { properties: named }, coordinate: [1, 1] },
        layers,
      ),
    ).toBeNull();
    // The press meets the roof; the ground behind it is another shape's.
    const roof = { ring: square(1, 1, 1) };
    expect(pressedShape({ object: roof, coordinate: [11, 1] }, layers)).toBe(
      'SYN-plain',
    );
    expect(pressedShape({ coordinate: [11, 1] }, layers)).toBe('SYN-holed');
    expect(pressedShape({}, layers)).toBeNull();
  });
});
