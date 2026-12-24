// @vitest-environment jsdom
import { MapLibreOverlay } from '@deck.gl/maplibre';
import type { Map as LibreMap } from 'maplibre-gl';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { deckLayers, overlayFor } from '../../src/stage/layers/overlay';
import type { DrawnLayer } from '../../src/stage/layers/refuse';
import { bindSelection, pressCentre } from '../../src/stage/layers/selection';

interface Info {
  x: number;
  y: number;
  object?: object;
  coordinate?: number[];
  layer?: object;
}
type Handler = (info: Info) => unknown;

beforeEach(() => {
  vi.spyOn(MapLibreOverlay.prototype, 'onAdd').mockReturnValue(
    document.createElement('div'),
  );
  vi.spyOn(MapLibreOverlay.prototype, 'onRemove').mockReturnValue();
});

afterEach(() => {
  bindSelection(null);
  vi.restoreAllMocks();
});

/** Two invented parcels, drawn as lines only, on the overlay of the map. */
function pressable() {
  const parcel = (id: string, west: number) => ({
    feature_id: id,
    geometry_kind: 'outline',
    ring: [
      [west, 25.3],
      [west + 0.1, 25.3],
      [west + 0.1, 25.4],
      [west, 25.4],
      [west, 25.3],
    ],
  });
  const drawn = {
    key: 'parcels',
    hexes: [],
    marks: [],
    notRanked: [],
    features: [parcel('SYN-west', 51.4), parcel('SYN-east', 51.5)],
  } as unknown as DrawnLayer;
  const layers = deckLayers([drawn], null);
  // As the map does it: one empty overlay stays mounted, and the layers of a
  // payload are handed to it later.
  const mounted = overlayFor(null, null, undefined, true);
  if (!('setPayloadLayers' in mounted)) throw new Error('no mounted overlay');
  mounted.setPayloadLayers(layers);
  const pick = vi.spyOn(mounted, 'pickObject').mockReturnValue(null);
  const selected: string[] = [];
  bindSelection((id) => selected.push(id));
  const { _props: props } = mounted as unknown as {
    _props: { onClick?: Handler };
  };
  const press = (info: Omit<Info, 'x' | 'y'>) =>
    props.onClick?.({ x: 40, y: 50, ...info });
  return { layers, mounted, pick, press, selected };
}

it('a press inside a parcel that is drawn as a line selects it', () => {
  const { layers, press, selected } = pressable();
  expect(layers[0]!.props).toMatchObject({ filled: false });
  press({ coordinate: [51.45, 25.35] });
  press({ coordinate: [51.55, 25.35] });
  press({ coordinate: [51.75, 25.35] });
  expect(selected, 'pressed_parcels').toEqual(['SYN-west', 'SYN-east']);
});

it('a press on a building over a parcel selects the parcel it stands on', () => {
  const { press, selected } = pressable();
  const ring = [
    [51.41, 25.31],
    [51.42, 25.31],
    [51.42, 25.32],
    [51.41, 25.32],
    [51.41, 25.31],
  ];
  press({ object: { row: {}, ring }, coordinate: [51.55, 25.35] });
  expect(selected, 'parcel_under_building').toEqual(['SYN-west']);
});

it('a press beside the line of a neighbour selects the parcel that holds it', () => {
  const { layers, selected } = pressable();
  const [layer] = layers;
  const { onClick } = layer!.props as unknown as { onClick: Handler };
  const handled = onClick({
    x: 40,
    y: 50,
    layer,
    object: { properties: { featureId: 'SYN-east' } },
    coordinate: [51.4999, 25.35],
  });
  expect(selected, 'holds_the_place').toEqual(['SYN-west']);
  expect(handled).toBe(true);
});

/** An invented layer that draws one set of areas in two parts. */
function twoParts(features: object[]) {
  const area = (west: number) => ({
    type: 'Polygon',
    coordinates: [
      [
        [west, 25.3],
        [west + 0.1, 25.3],
        [west + 0.1, 25.4],
        [west, 25.4],
        [west, 25.3],
      ],
    ],
  });
  const drawn = {
    key: 'construction_pipeline',
    hexes: [],
    marks: [],
    notRanked: [{ feature_id: 'SYN-missing', geometry: area(51.5) }],
    features: [
      {
        feature_id: 'SYN-ranked',
        geometry_kind: 'polygon',
        geometry: area(51.4),
      },
      ...features,
    ],
  } as unknown as DrawnLayer;
  const layers = deckLayers([drawn], null);
  const selected: string[] = [];
  bindSelection((id) => selected.push(id));
  const press = (part: string, object: object, coordinate: number[]) => {
    const layer = layers.find(({ id }) => id.endsWith(`:${part}`))!;
    const { onClick } = layer.props as unknown as { onClick: Handler };
    return onClick({ x: 40, y: 50, layer, object, coordinate });
  };
  return { press, selected };
}

it.each([
  ['without a figure', 'GeoJsonLayer', 'SYN-ranked', 51.5001, 'SYN-missing'],
  ['with a figure', 'not_ranked', 'SYN-missing', 51.4999, 'SYN-ranked'],
])(
  'a press just inside an area %s answers for it, not for the neighbour in the other part',
  (_, part, featureId, east, holder) => {
    const { press, selected } = twoParts([]);
    const handled = press(part, { properties: { featureId } }, [east, 25.35]);
    expect(selected, 'holds_the_place').toEqual([holder]);
    expect(handled).toBe(true);
  },
);

it.each([
  [
    'point',
    'ScatterplotLayer',
    { geometry_kind: 'point', position: [51.55, 25.35] },
  ],
  [
    'line',
    'PathLayer',
    {
      geometry_kind: 'line',
      path: [
        [51.41, 25.35],
        [51.59, 25.35],
      ],
    },
  ],
])('a pressed %s over an area answers for itself', (_, part, drawn) => {
  const { press, selected } = twoParts([{ feature_id: 'SYN-over', ...drawn }]);
  expect(press(part, { featureId: 'SYN-over' }, [51.55, 25.35])).toBe(true);
  expect(selected, 'over_an_area').toEqual(['SYN-over']);
});

it('the layers of the payload that is open now are asked, also from the keyboard', () => {
  const { layers, mounted, pick, press, selected } = pressable();
  const target = {
    getCenter: () => ({ lng: 51.45, lat: 25.35 }),
    getZoom: () => 15,
    project: () => ({ x: 320, y: 240 }),
    unproject: () => ({ lng: 51.45, lat: 25.35 }),
  } as unknown as LibreMap;
  mounted.onAdd(target);
  pressCentre();
  expect(selected, 'middle_of_the_map').toEqual(['SYN-west']);
  press({ coordinate: [51.75, 25.35] });
  expect(pick).toHaveBeenCalledWith(
    expect.objectContaining({ layerIds: layers.map((layer) => layer.id) }),
  );
  mounted.onRemove(target);
  pressCentre();
  expect(selected, 'after_the_map').toHaveLength(1);
});
