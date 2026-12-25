// @vitest-environment jsdom
/**
 * S3-T10, point A31 of OI-548: over raised buildings the round marks of an
 * open layer stand above the roofs, with a one-pixel edge in the colour of
 * the ground, and a press on such a mark still gives the building's own
 * answer. Invented places SYN-* only. No picture is drawn here: the cases
 * read the list of layers that the one mounted overlay was given.
 */
import fs from 'node:fs';
import type { Layer } from '@deck.gl/core';
import { ScatterplotLayer } from '@deck.gl/layers';
import { cleanup, render } from '@testing-library/react';
import { createElement } from 'react';
import {
  afterAll,
  afterEach,
  beforeAll,
  describe,
  expect,
  it,
  vi,
} from 'vitest';

import {
  BUILDINGS_LAYER,
  buildingLayers,
  SHADOWS_LAYER,
  type BuildingRow,
} from '../../src/stage/buildings3d';
import { clockTimestamp } from '../../src/stage/clock';
import { MarkLegend } from '../../src/stage/layers/MarkLegend';
import {
  COMPANY_POINT_RADIUS_PX,
  deckLayers,
  overlayFor,
  PRESS_RADIUS_PX,
  type attachClock,
} from '../../src/stage/layers/overlay';
import { fillColor, pointRadiusPx } from '../../src/stage/layers/ramp';
import type { DrawnLayer } from '../../src/stage/layers/refuse';
import { bindSelection } from '../../src/stage/layers/selection';
import type { MapHandle } from '../../src/stage/map-boot';
import { clearArea, getArea, replaceArea } from '../../src/state/store';
import { contrastRatio } from '../support/contrast';

/** The first layer of names on the invented map. */
const NAMES = 'SYN-names';
const CAP = 4;
const HOUR = clockTimestamp('2026-06-01', 0.5)!;
const ADDRESSES = 'address_points:ScatterplotLayer';
const TOWERS = 'fc_firms_per_tower:ScatterplotLayer';
const COMPANIES = 'company_points:ScatterplotLayer';
const ANCHOR = 'clock-anchor';

function square(west: number, south: number, size: number): [number, number][] {
  return [
    [west, south],
    [west + size, south],
    [west + size, south + size],
    [west, south + size],
    [west, south],
  ];
}

/** One invented raised building, and two invented addresses under its roof. */
const ROOF: BuildingRow = {
  building_key: 'SYN-B-ROOF',
  footprint: [square(51.5, 25.3, 0.001)],
  height_m: '30.00',
  height_source: 'recorded',
};
const ADDRESS: [number, number] = [51.5005, 25.3005];
const NEIGHBOUR: [number, number] = [51.50052, 25.3005];
const PRESSED = { featureId: 'SYN-address-1', position: ADDRESS, classId: '' };

/** Marks, a line, an outline and a cell, in an order that mixes them. */
function openSet(): DrawnLayer[] {
  const point = (id: string, position: [number, number], classId = '') => ({
    feature_id: id,
    geometry_kind: 'point',
    position,
    class_id: classId,
  });
  const drawn = (key: string, features: object[], hexes: object[] = []) => ({
    key,
    hexes,
    marks: [],
    notRanked: [],
    features,
  });
  return [
    drawn('address_points', [
      point('SYN-address-1', ADDRESS),
      point('SYN-address-2', NEIGHBOUR),
    ]),
    drawn('rail_plan', [
      {
        feature_id: 'SYN-line',
        geometry_kind: 'line',
        path: [
          [51.49, 25.3],
          [51.51, 25.3],
        ],
      },
    ]),
    drawn('fc_firms_per_tower', [
      point('SYN-tower', [51.5007, 25.3005], 'band_mid'),
    ]),
    drawn('parcels', [
      {
        feature_id: 'SYN-parcel',
        geometry_kind: 'outline',
        ring: square(51.499, 25.299, 0.003),
      },
    ]),
    drawn('company_points', [point('SYN-company', [51.5003, 25.3003])]),
    drawn(
      'night_lights',
      [],
      [
        {
          cell: '8843a13687fffff',
          factId: 'SYN-fact',
          classId: 'band_low',
          featureId: 'SYN-cell',
        },
      ],
    ),
  ] as unknown as DrawnLayer[];
}

/** The layers of the open payload in the order of `deckLayers`. */
const PAYLOAD_ORDER = [
  ADDRESSES,
  'rail_plan:PathLayer',
  TOWERS,
  'parcels:GeoJsonLayer',
  COMPANIES,
  'night_lights:H3HexagonLayer',
];
/** Areas, lines and hexagons under the names; the marks above the roofs. */
const OVER_ROOFS_ORDER = [
  'rail_plan:PathLayer',
  'parcels:GeoJsonLayer',
  'night_lights:H3HexagonLayer',
  BUILDINGS_LAYER,
  SHADOWS_LAYER,
  ADDRESSES,
  TOWERS,
  COMPANIES,
  ANCHOR,
];
const MARKS = [ADDRESSES, TOWERS, COMPANIES];

type Handler = (info: object, event: object) => unknown;
interface MarkProps {
  beforeId?: string;
  parameters?: Record<string, unknown>;
  onClick: Handler;
  data: { featureId: string; position: number[] }[];
  stroked: boolean;
  getLineColor: unknown;
  getLineWidth: unknown;
  lineWidthUnits: string;
  getFillColor: unknown;
  getRadius: unknown;
  radiusUnits: string;
  getPosition: (row: object) => number[];
}

const propsOf = (layer: Layer) => layer.props as unknown as MarkProps;

/** The raised building without its shadow, or under the shadow selection. */
function raised(onPick?: (row: BuildingRow) => void, casting = false) {
  return buildingLayers(
    [ROOF],
    { casting: casting ? [ROOF] : [], limited: false },
    onPick,
  );
}

/** The one overlay of the map with its clock, as `overlayFor` mounts it. */
type Mounted = ReturnType<typeof attachClock>;

/**
 * As the map does it: one empty overlay stays mounted, and the layers of a
 * payload, the buildings and the hour are handed to it later.
 */
function mountedMap(open = openSet()) {
  const made = overlayFor(null, null, undefined, true);
  if (!('setPayloadLayers' in made)) throw new Error('no mounted overlay');
  const overlay = made as unknown as Mounted;
  const payload = deckLayers(open, NAMES);
  overlay.setPayloadLayers(payload);
  const shown = () =>
    (overlay as unknown as { _props: { layers: Layer[] } })._props.layers;
  const layer = (id: string) => {
    const found = shown().find((one) => one.id === id);
    if (!found) throw new Error(`layer_not_shown: ${id}`);
    return found;
  };
  return { overlay, payload, shown, layer };
}

const sky = () => ({ setLight: vi.fn(), setSky: vi.fn() });

/** Each act that rebuilds the list of the mounted overlay. */
const ACTS: [string, (overlay: Mounted) => void][] = [
  ['the buildings and the hour alone', () => {}],
  [
    'a new payload',
    (overlay) => overlay.setPayloadLayers(deckLayers(openSet(), NAMES)),
  ],
  [
    'a new set of buildings',
    (overlay) => overlay.setBuildings(raised(undefined, true), CAP),
  ],
  [
    'a new hour of the clock',
    (overlay) => overlay.setClock(clockTimestamp('2026-06-01', 0.75)!),
  ],
  ['the change to night', (overlay) => overlay.applySun([0, 0, -1], sky())],
  [
    'the change back to day',
    (overlay) => {
      overlay.applySun([0, 0, -1], sky());
      overlay.applySun([0, 0, 1], sky());
    },
  ],
  [
    'a choice of land use or of the sale year',
    (overlay) => overlay.replaceLayers(deckLayers(openSet(), NAMES)),
  ],
];

afterEach(() => {
  bindSelection(null);
  clearArea();
  cleanup();
  vi.restoreAllMocks();
  delete document.documentElement.dataset.theme;
});

describe.each(ACTS)(
  'result 1: on a roof the mark is seen, after %s',
  (_name, act) => {
    function acted() {
      const map = mountedMap();
      map.overlay.setBuildings(raised(), CAP);
      map.overlay.setClock(HOUR);
      act(map.overlay);
      return map;
    }

    it('the round marks are drawn after the buildings, and the rest keeps its order', () => {
      const { shown } = acted();
      expect(
        shown().map(({ id }) => id),
        'marks_after_buildings',
      ).toEqual(OVER_ROOFS_ORDER);
    });

    it('the marks are in the group of the buildings; areas, lines and hexagons stay below the names', () => {
      const { shown, layer } = acted();
      for (const id of [BUILDINGS_LAYER, SHADOWS_LAYER])
        expect(propsOf(layer(id)).beforeId, `${id} group`).toBeUndefined();
      for (const id of MARKS)
        expect(
          propsOf(layer(id)).beforeId,
          `${id} same_group_as_buildings`,
        ).toBeUndefined();
      for (const one of shown().slice(0, 3))
        expect(propsOf(one).beforeId, `${one.id} below_names`).toBe(NAMES);
    });

    it('no roof hides a mark by depth, and nothing else loses its depth', () => {
      const { shown, layer } = acted();
      for (const id of MARKS)
        expect(
          propsOf(layer(id)).parameters?.depthCompare,
          `${id} depth_rule`,
        ).toBe('always');
      for (const one of shown().filter(({ id }) => !MARKS.includes(id)))
        expect(
          propsOf(one).parameters?.depthCompare,
          `${one.id} keeps_depth`,
        ).toBeUndefined();
    });

    it('a mark stays a round mark with its rows, at the place of its source', () => {
      const { layer, payload } = acted();
      for (const id of MARKS) {
        const before = payload.find((one) => one.id === id)!;
        expect(layer(id), `${id} round_mark`).toBeInstanceOf(ScatterplotLayer);
        expect(propsOf(layer(id)).data, `${id} rows`).toEqual(
          propsOf(before).data,
        );
        for (const row of propsOf(layer(id)).data)
          expect(propsOf(layer(id)).getPosition(row), `${id} place`).toEqual(
            row.position,
          );
      }
    });
  },
);

describe('result 2: without raised buildings nothing moves', () => {
  /** The payload as it was handed over, then what else the overlay shows. */
  function expectUntouched(
    { shown, payload }: ReturnType<typeof mountedMap>,
    rest: string[],
  ) {
    expect(
      shown().map(({ id }) => id),
      'payload_order',
    ).toEqual([...PAYLOAD_ORDER, ...rest]);
    payload.forEach((layer, index) => {
      expect(shown()[index], `${layer.id} untouched`).toBe(layer);
      expect(propsOf(layer).beforeId, `${layer.id} below_names`).toBe(NAMES);
      expect(
        propsOf(layer).parameters?.depthCompare,
        `${layer.id} keeps_depth`,
      ).toBeUndefined();
    });
  }

  it('with no building at all the marks lie under the names', () => {
    const map = mountedMap();
    map.overlay.setClock(HOUR);
    expectUntouched(map, [ANCHOR]);
  });

  it('with building layers that hold no building the marks lie under the names', () => {
    const map = mountedMap();
    map.overlay.setBuildings(
      buildingLayers([], { casting: [], limited: false }),
      CAP,
    );
    map.overlay.setClock(HOUR);
    expectUntouched(map, [BUILDINGS_LAYER, SHADOWS_LAYER, ANCHOR]);
  });

  it.each([
    [
      'the layers hold no building',
      () => buildingLayers([], { casting: [], limited: false }),
      [BUILDINGS_LAYER, SHADOWS_LAYER, ANCHOR],
    ],
    ['the map is below the raised zoom', () => [], [ANCHOR]],
  ])(
    'when the last raised building goes because %s, the marks go back under the names',
    (_name, gone, rest) => {
      const map = mountedMap();
      map.overlay.setBuildings(raised(), CAP);
      map.overlay.setClock(HOUR);
      map.overlay.setBuildings(gone(), CAP);
      expectUntouched(map, rest);
    },
  );

  it('with the photorealistic tiles the order stays as it is today', () => {
    const map = mountedMap();
    map.overlay.setBuildings(raised(), CAP);
    map.overlay.setClock(HOUR);
    const tiles = new ScatterplotLayer({ id: 'SYN-photoreal', data: [] });
    map.overlay.setPhotoreal(tiles);
    expect(
      map.shown().map(({ id }) => id),
      'photoreal_order',
    ).toEqual([
      ...PAYLOAD_ORDER,
      BUILDINGS_LAYER,
      SHADOWS_LAYER,
      'SYN-photoreal',
      ANCHOR,
    ]);
    for (const one of map.shown()) {
      expect(propsOf(one).beforeId, `${one.id} no_group`).toBeUndefined();
      expect(
        propsOf(one).parameters?.depthCompare,
        `${one.id} keeps_depth`,
      ).toBeUndefined();
    }
  });
});

const hex = (bytes: readonly number[]) =>
  '#' +
  bytes
    .slice(0, 3)
    .map((byte) => byte.toString(16).padStart(2, '0'))
    .join('');

/** The colour that an accessor gives: a constant, or its answer for a row. */
function colourOf(accessor: unknown, row?: object): string {
  return hex(
    typeof accessor === 'function'
      ? (accessor as (row?: object) => number[])(row)
      : (accessor as number[]),
  );
}

/** The colour of the edge that the layer draws, or null where it draws none. */
function edgeOf(layer: Layer): string | null {
  const props = propsOf(layer);
  return props.stroked ? colourOf(props.getLineColor, props.data[0]) : null;
}

const sheet = document.createElement('style');
beforeAll(() => {
  sheet.textContent = fs.readFileSync('src/styles/tokens.css', 'utf8');
  document.head.append(sheet);
});
afterAll(() => sheet.remove());

describe.each([
  ['dark', '#1e2630', '#828a96', '#66758a'],
  ['light', '#e4e1db', '#545350', '#75716a'],
] as const)(
  'result 3: a thin edge in the %s theme',
  (theme, land, roof, ink) => {
    /** The value of a token of the theme that is on, from the token file. */
    const token = (name: string) =>
      getComputedStyle(document.documentElement).getPropertyValue(name).trim();

    function themed() {
      document.documentElement.dataset.theme = theme;
      expect(token('--eii-map-land'), 'theme_is_on').toBe(land);
      expect(token('--eii-map-building'), 'theme_is_on').toBe(roof);
      expect(token('--eii-map-boundary'), 'theme_is_on').toBe(ink);
      const layers = deckLayers(openSet(), NAMES);
      return (id: string) => layers.find((layer) => layer.id === id)!;
    }

    it.each([ADDRESSES, COMPANIES])(
      'the neutral marks of %s get an edge of one pixel in the colour of the ground',
      (id) => {
        const props = propsOf(themed()(id));
        expect(props.stroked, 'mark_has_edge').toBe(true);
        expect(props.getLineWidth, 'edge_one_pixel').toBe(1);
        expect(props.lineWidthUnits, 'edge_one_pixel').toBe('pixels');
        expect(
          colourOf(props.getLineColor, props.data[0]),
          'edge_is_ground_colour',
        ).toBe(token('--eii-map-land'));
      },
    );

    it.each([ADDRESSES, COMPANIES])(
      'the neutral marks of %s keep their fill, radius and place',
      (id) => {
        const props = propsOf(themed()(id));
        expect(colourOf(props.getFillColor, props.data[0]), 'fill').toBe(ink);
        expect(props.getRadius, 'radius').toBe(COMPANY_POINT_RADIUS_PX);
        expect(props.radiusUnits, 'radius').toBe('pixels');
        expect(
          props.data.map((row) => props.getPosition(row)),
          'place',
        ).toEqual(
          id === ADDRESSES ? [ADDRESS, NEIGHBOUR] : [[51.5003, 25.3003]],
        );
      },
    );

    it('the towers keep their class colours and sizes and get no edge', () => {
      const props = propsOf(themed()(TOWERS));
      const row = { classId: 'band_mid' };
      expect(props.stroked, 'tower_no_edge').toBe(false);
      expect((props.getRadius as (row: object) => number)(row)).toBe(
        pointRadiusPx('band_mid'),
      );
      expect(colourOf(props.getFillColor, row)).toBe(
        hex(fillColor('band_mid')),
      );
      expect(props.radiusUnits).toBe('pixels');
    });

    it.each([ADDRESSES, COMPANIES])(
      'the edge of %s has a contrast of at least 3 beside the roof and beside the mark (DES-15)',
      (id) => {
        const mark = themed()(id);
        const [building] = raised();
        const edge = edgeOf(mark);
        expect(edge, 'mark_has_edge').not.toBeNull();
        const roofColour = colourOf(propsOf(building!).getFillColor);
        const markColour = colourOf(
          propsOf(mark).getFillColor,
          propsOf(mark).data[0],
        );
        expect(roofColour, 'roof_from_token').toBe(token('--eii-map-building'));
        expect(markColour, 'mark_from_token').toBe(token('--eii-map-boundary'));
        expect(
          contrastRatio(edge!, roofColour),
          'edge_to_roof',
        ).toBeGreaterThanOrEqual(3);
        expect(
          contrastRatio(edge!, markColour),
          'edge_to_mark',
        ).toBeGreaterThanOrEqual(3);
      },
    );
  },
);

describe('result 3: the sample of the key', () => {
  it('shows the mark as the map draws it, from the same values', () => {
    const [addresses] = openSet();
    const [mark] = deckLayers([addresses!], NAMES);
    const { container } = render(
      createElement(MarkLegend, {
        layer: addresses!,
        language: 'en',
        credits: null,
        handle: {} as MapHandle,
      }),
    );
    const sample = container.querySelector('.mark-legend svg circle');
    expect(sample?.getAttribute('fill'), 'sample_fill').toBe(
      'var(--eii-map-boundary)',
    );
    expect(sample?.getAttribute('r'), 'sample_radius').toBe(
      String(propsOf(mark!).getRadius),
    );
    expect(sample?.getAttribute('stroke'), 'sample_edge_colour').toBe(
      'var(--eii-map-land)',
    );
    expect(sample?.getAttribute('stroke-width'), 'sample_edge_width').toBe(
      String(propsOf(mark!).getLineWidth),
    );
    expect(propsOf(mark!).stroked, 'mark_has_edge').toBe(true);
  });
});

describe('result 4: a press answers as before', () => {
  /** The mounted map with a raised building whose own answer is recorded. */
  function pressable(building = true, open = openSet()) {
    const map = mountedMap(open);
    const answered = vi.fn<(row: BuildingRow) => void>();
    const roofs = raised(answered);
    if (building) map.overlay.setBuildings(roofs, CAP);
    map.overlay.setClock(HOUR);
    const selected: string[] = [];
    bindSelection((id) => selected.push(id));
    const pick = vi.spyOn(map.overlay, 'pickObject').mockReturnValue(null);
    /** The second pick finds the building under the pressed pixel. */
    const roofUnder = () =>
      pick.mockImplementation(((query: { layerIds?: string[] }) =>
        query.layerIds?.includes(BUILDINGS_LAYER)
          ? {
              x: 40,
              y: 50,
              layer: roofs[0],
              object: { row: ROOF, ring: ROOF.footprint[0] },
            }
          : null) as never);
    const pressMark = () =>
      propsOf(map.layer(ADDRESSES)).onClick(
        {
          x: 40,
          y: 50,
          layer: map.layer(ADDRESSES),
          object: PRESSED,
          coordinate: ADDRESS,
        },
        {},
      );
    return { ...map, answered, roofs, selected, pick, roofUnder, pressMark };
  }

  it('a press on a mark over a building gives the answer of the building and chooses the pressed mark', () => {
    const { answered, selected, roofUnder, pressMark } = pressable();
    roofUnder();
    const handled = pressMark();
    expect(answered, 'building_answers').toHaveBeenCalledTimes(1);
    expect(answered, 'building_answers').toHaveBeenCalledWith(ROOF);
    expect(selected, 'same_feature').toEqual(['SYN-address-1']);
    expect(handled, 'press_ends_at_the_mark').toBe(true);
  });

  it('the building is asked at the pressed pixel alone, and no open layer is asked again: never the neighbour', () => {
    const { pick, selected, roofUnder, pressMark } = pressable();
    roofUnder();
    pressMark();
    expect(pick, 'building_asked_once').toHaveBeenCalledTimes(1);
    const [query] = pick.mock.lastCall as unknown as [
      { x: number; y: number; radius?: number; layerIds: string[] },
    ];
    expect(query, 'roof_under_the_pressed_pixel').toMatchObject({
      x: 40,
      y: 50,
      layerIds: [BUILDINGS_LAYER, SHADOWS_LAYER],
    });
    expect(query.radius ?? 0, 'no_reach_to_a_neighbour').toBe(0);
    expect(selected, 'never_the_neighbour').toEqual(['SYN-address-1']);
  });

  it('while an area is drawn the building under the mark still answers and nothing is chosen', () => {
    const { answered, selected, roofUnder, pressMark } = pressable();
    roofUnder();
    const area = getArea();
    replaceArea({ ...area, session: { ...area.session, phase: 'drawing' } });
    const handled = pressMark();
    expect(answered, 'building_answers_while_drawing').toHaveBeenCalledWith(
      ROOF,
    );
    expect(selected, 'drawing_keeps_the_press').toEqual([]);
    expect(handled, 'drawing_keeps_the_press').toBe(false);
  });

  it('a press on a mark with no building under it chooses the mark alone', () => {
    const { answered, selected, pressMark } = pressable();
    expect(pressMark(), 'press_ends_at_the_mark').toBe(true);
    expect(answered, 'no_building_no_answer').not.toHaveBeenCalled();
    expect(selected, 'same_feature').toEqual(['SYN-address-1']);
  });

  it('without raised buildings a press on a mark asks for no building', () => {
    const { answered, pick, selected, pressMark } = pressable(false);
    expect(pressMark(), 'press_ends_at_the_mark').toBe(true);
    expect(pick, 'no_second_pick').not.toHaveBeenCalled();
    expect(answered).not.toHaveBeenCalled();
    expect(selected, 'same_feature').toEqual(['SYN-address-1']);
  });

  /** A press that the first pick gave to the roof: the building, then the map. */
  function pressRoof({ overlay, roofs }: ReturnType<typeof pressable>) {
    const info = {
      x: 40,
      y: 50,
      layer: roofs[0],
      object: { row: ROOF, ring: ROOF.footprint[0] },
      coordinate: ADDRESS,
    };
    const unhandled = propsOf(roofs[0]!).onClick(info, {});
    (overlay as unknown as { _props: { onClick: Handler } })._props.onClick(
      info,
      {},
    );
    return unhandled;
  }

  it('a press on a roof beside every mark gives the answer of the building and asks the open marks, as before', () => {
    const pressed = pressable(true, openSet().slice(0, 1));
    const { answered, pick, payload, shown, selected } = pressed;
    pick.mockReturnValue({ object: PRESSED } as never);
    expect(pressRoof(pressed), 'building_leaves_the_press').toBe(false);
    expect(answered, 'building_answers').toHaveBeenCalledTimes(1);
    expect(answered, 'building_answers').toHaveBeenCalledWith(ROOF);
    expect(pick, 'open_layers_asked_once').toHaveBeenCalledTimes(1);
    expect(pick, 'open_layers_asked').toHaveBeenCalledWith({
      x: 40,
      y: 50,
      radius: PRESS_RADIUS_PX,
      layerIds: [ADDRESSES],
    });
    expect(payload.map(({ id }) => id)).toEqual([ADDRESSES]);
    expect(
      shown().map(({ id }) => id),
      'asked_layer_is_shown',
    ).toContain(ADDRESSES);
    expect(selected, 'mark_under_the_roof').toEqual(['SYN-address-1']);
  });

  it('a press on a roof inside an area chooses the area that holds the building, as before', () => {
    const pressed = pressable();
    const { answered, pick, selected } = pressed;
    expect(pressRoof(pressed), 'building_leaves_the_press').toBe(false);
    expect(answered, 'building_answers').toHaveBeenCalledWith(ROOF);
    expect(pick, 'no_second_pick').not.toHaveBeenCalled();
    expect(selected, 'area_under_the_building').toEqual(['SYN-parcel']);
  });
});
