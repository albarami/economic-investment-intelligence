// @vitest-environment jsdom
import { MapLibreOverlay } from '@deck.gl/maplibre';
import type { Map as LibreMap } from 'maplibre-gl';
import { afterEach, expect, it, vi } from 'vitest';
import { attachClock, deckLayers } from '../../src/stage/layers/overlay';
import type { DrawnLayer } from '../../src/stage/layers/refuse';
import { bindSelection } from '../../src/stage/layers/selection';

afterEach(() => bindSelection(null));

/** Two invented parcels, drawn as lines only, on the mounted overlay. */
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
  const overlay = new MapLibreOverlay({ interleaved: true, layers: [] });
  vi.spyOn(overlay, 'onAdd').mockReturnValue({} as HTMLDivElement);
  const props = vi.spyOn(overlay, 'setProps');
  const clock = attachClock(overlay, []);
  // The map keeps one overlay; the layers of a payload reach it later.
  clock.setPayloadLayers(layers);
  const selected: string[] = [];
  bindSelection((id) => selected.push(id));
  type Press = { object?: object; coordinate: number[] };
  const press = (info: Press) => {
    for (const [next] of props.mock.calls)
      (next.onClick as ((info: Press) => void) | undefined)?.(info);
  };
  return { clock, layers, press, selected };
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

it('a named feature is selected once and a drawing keeps its presses', () => {
  const { clock, press, selected } = pressable();
  press({ object: { featureId: 'SYN-east' }, coordinate: [51.45, 25.35] });
  expect(selected, 'named_by_its_own_layer').toEqual([]);
  let free = false;
  const map = { dragPan: { isEnabled: () => free } };
  clock.onAdd(map as unknown as LibreMap);
  press({ coordinate: [51.45, 25.35] });
  expect(selected, 'while_drawing').toEqual([]);
  free = true;
  press({ coordinate: [51.45, 25.35] });
  expect(selected, 'after_drawing').toEqual(['SYN-west']);
});
