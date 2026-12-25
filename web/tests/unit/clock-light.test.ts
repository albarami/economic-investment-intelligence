// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  _SunLight as SunLight,
  WebMercatorViewport,
  type Layer,
} from '@deck.gl/core';
import { ScatterplotLayer } from '@deck.gl/layers';
import { clockTimestamp } from '../../src/stage/clock';
import {
  ClockLight,
  lightPosition,
  nightVisible,
} from '../../src/stage/clock-light';

it('converts incoming sun direction to map-anchored angles and uses the horizon without a dusk threshold', () => {
  expect(lightPosition([0, 0, -1])).toEqual([1, 180, 0]);
  expect(lightPosition([-1, 0, 0])).toEqual([1, 90, 90]);
  expect(lightPosition([0, 1, 0])).toEqual([1, 180, 90]);
  expect(nightVisible([0, 0, -1])).toBe(false);
  expect(nightVisible([0, 0, 0])).toBe(false);
  expect(nightVisible([0, 0, Number.EPSILON])).toBe(true);
});
it('uses the pinned sun calculation on the supplied day and fraction, at any viewport', () => {
  const layer = new ScatterplotLayer({ id: 'SYN-fixture' });
  // Fixture context exercises the actual pinned sun calculation without WebGL.
  layer.context = {
    ...layer.context,
    viewport: new WebMercatorViewport({ longitude: 0, latitude: 0 }),
  };
  const report = vi.fn();
  for (const fraction of [0, 0.25, 0.5, 1]) {
    const timestamp = clockTimestamp('2026-06-01', fraction)!;
    const sun = new ClockLight(timestamp, report);
    const result = sun.getProjectedLight({ layer });
    const expected = new SunLight({ timestamp }).getProjectedLight({ layer });
    expect(result.direction).toEqual(expected.direction);
    expect(report).toHaveBeenLastCalledWith(result.direction);
  }
  expect(report.mock.calls[0]).not.toEqual(report.mock.calls[2]);
});

it('drives light and sky without a data-hour setter, and toggles just the existing night layer', async () => {
  const { attachClock } = await import('../../src/stage/layers/overlay');
  const { MapLibreOverlay } = await import('@deck.gl/maplibre');
  const night = new ScatterplotLayer({ id: 'night_lights:fixture', data: [] });
  const other = new ScatterplotLayer({ id: 'public_places:fixture', data: [] });
  const overlay = new MapLibreOverlay({
    interleaved: true,
    layers: [night, other],
  });
  const setProps = vi.spyOn(overlay, 'setProps');
  const setLight = vi.fn();
  const setSky = vi.fn();
  const clock = attachClock(overlay, [night, other]);
  const originalAdd = vi
    .spyOn(overlay, 'onAdd')
    .mockReturnValue({} as HTMLDivElement);
  // Drive the geometry-only hook with the actual pinned calculation's vector.
  clock.applySun([0, 0, 1], { setLight, setSky });
  expect(setLight).toHaveBeenCalledWith(
    expect.objectContaining({
      anchor: 'map',
      'position-transition': { duration: 0, delay: 0 },
    }),
  );
  expect(setSky).toHaveBeenCalledWith(
    expect.objectContaining({ 'atmosphere-blend': 0 }),
  );
  expect(setProps.mock.lastCall![0].layers[0].props.visible).toBe(true);
  expect(setProps.mock.lastCall![0].layers[1]).toBe(other);
  clock.applySun([0, 0, -1], { setLight, setSky });
  expect(setProps.mock.lastCall![0].layers[0].props.opacity).toBe(0);
  expect(setProps.mock.lastCall![0].layers[1]).toBe(other);
  expect(setSky).toHaveBeenLastCalledWith(
    expect.objectContaining({ 'atmosphere-blend': 1 }),
  );
  originalAdd.mockRestore();
});

it('fades only radiance with the documented scene token and disables the fade under reduced motion', async () => {
  const { readFileSync } = await import('node:fs');
  const style = document.createElement('style');
  style.textContent = readFileSync('src/styles/tokens.css', 'utf8');
  document.head.append(style);
  const { attachClock } = await import('../../src/stage/layers/overlay');
  const { MapLibreOverlay } = await import('@deck.gl/maplibre');
  const layer = new ScatterplotLayer({ id: 'night_lights:fixture', data: [] });
  for (const reduced of [false, true]) {
    vi.stubGlobal('matchMedia', () => ({ matches: reduced }));
    const overlay = new MapLibreOverlay({ layers: [layer] });
    const props = vi.spyOn(overlay, 'setProps');
    const clock = attachClock(overlay, [layer]);
    const target = { setLight: vi.fn(), setSky: vi.fn() };
    clock.applySun([0, 0, 1], target);
    expect(props.mock.lastCall![0].layers[0].props.transitions).toEqual({
      opacity: reduced ? 0 : 800,
    });
    expect(props.mock.lastCall![0].layers[0].props.opacity).toBe(1);
    clock.applySun([0, 0, -1], target);
    expect(props.mock.lastCall![0].layers[0].props.opacity).toBe(0);
    expect(props.mock.lastCall![0].layers[0].props.pickable).toBe(false);
    expect(props.mock.lastCall![0].layers[0].props.visible).toBe(true);
    clock.setClock(clockTimestamp('2026-06-01', 0)!);
    expect(props.mock.lastCall![0].layers[0].props.opacity).toBe(0);
    clock.applySun([0, 0, -1], target);
    expect(target.setLight).toHaveBeenCalledTimes(3);
  }
  style.remove();
  vi.unstubAllGlobals();
});

/**
 * S3-T16, decision 0225: the lights of the clock. An even light and a weak
 * light from above reach the buildings alone, the sun casts a shadow only
 * while it is above the horizon, and no other layer takes or casts one.
 */
describe('the lights of the clock on the buildings (decision 0225)', () => {
  const PLACE = { longitude: 51.5, latitude: 25.3 };
  const NIGHT = 0;
  const HOURS = [NIGHT, 0.5, 0.75] as const;
  type Light = {
    type: string;
    intensity: number;
    color: number[];
    direction?: number[];
    shadow?: boolean;
  };
  interface Effect {
    props: { sun: { shadow: boolean } };
    shadowColor: number[];
    shadowPasses: { render: (options: { layers: Layer[] }) => void }[];
    useInPicking?: boolean;
    preRender(options: {
      layers: Layer[];
      viewports: unknown[];
      isPicking?: boolean;
    }): void;
    getShaderModuleProps(
      layer: Layer,
      other: object,
    ): {
      lighting: { lights: Light[] };
      shadow: { shadowEnabled?: boolean; shadowColor?: number[] };
    };
  }

  function placed<T extends Layer>(layer: T): T {
    layer.context = {
      ...layer.context,
      viewport: new WebMercatorViewport(PLACE),
    };
    return layer;
  }

  async function litClock(theme: 'dark' | 'light') {
    document.documentElement.dataset.theme = theme;
    const { attachClock } = await import('../../src/stage/layers/overlay');
    const { MapLibreOverlay } = await import('@deck.gl/maplibre');
    const { buildingLayers, readBuildingHeights, shadowSelection } =
      await import('../../src/stage/buildings3d');
    const { heightsBody } = await import('../fixtures/building-heights');
    const read = readBuildingHeights(heightsBody());
    if (!read.ok) throw new Error(read.reason);
    const rows = read.read.buildings;
    const data = placed(
      new ScatterplotLayer({ id: 'public_places:fixture', data: [] }),
    );
    const overlay = new MapLibreOverlay({ interleaved: true, layers: [data] });
    vi.spyOn(overlay, 'onAdd').mockReturnValue({} as HTMLDivElement);
    const clock = attachClock(overlay, [data]);
    const centre = { lng: PLACE.longitude, lat: PLACE.latitude };
    clock.onAdd({
      getCenter: () => centre,
      setLight: vi.fn(),
      setSky: vi.fn(),
      getContainer: () => document.documentElement,
    } as never);
    const buildings = buildingLayers(
      rows,
      shadowSelection(
        rows,
        { centre: [51.5015, 25.30025], bounds: [51.49, 25.29, 51.51, 25.31] },
        2000,
      ),
    ).map(placed);
    clock.setBuildings(buildings, 2000);
    const effect = () =>
      (overlay as unknown as { _props: { effects: Effect[] } })._props
        .effects[0]!;
    /** Moves the centre of the map and draws one more picture. */
    const drawAt = (lng: number) => {
      centre.lng = lng;
      (
        overlay as unknown as { _props: { onAfterRender: () => void } }
      )._props.onAfterRender();
    };
    return { clock, effect, data, buildings, drawAt };
  }

  afterEach(() => {
    delete document.documentElement.dataset.theme;
    vi.restoreAllMocks();
  });

  it.each(['dark', 'light'] as const)(
    'a building is lit by an even light and a weak light from above at every hour, and by the sun only while it is up (%s)',
    async (theme) => {
      const { clock, effect, buildings } = await litClock(theme);
      for (const fraction of HOURS) {
        clock.setClock(clockTimestamp('2026-06-01', fraction)!);
        for (const building of buildings) {
          const { lights } = effect().getShaderModuleProps(
            building,
            {},
          ).lighting;
          const even = lights.filter((light) => light.type === 'ambient');
          expect(even, `even_light_${fraction}`).toHaveLength(1);
          expect(even[0]!.intensity, 'even_light_intensity').toBe(1);
          expect(even[0]!.color, 'even_light_colour').toEqual([255, 255, 255]);
          const directional = lights.filter(
            (light) => light.type === 'directional',
          );
          const sky = directional.at(-1);
          const suns = directional.slice(0, -1);
          expect(suns, `sun_count_${fraction}`).toHaveLength(
            fraction === NIGHT ? 0 : 1,
          );
          for (const sun of suns) expect(sun).toBeInstanceOf(ClockLight);
          expect(sky?.intensity, `sky_light_${fraction}`).toBe(0.5);
          expect(sky?.color, 'sky_light_colour').toEqual([255, 255, 255]);
          expect(sky?.direction, 'sky_light_from_above').toEqual([0, 0, -1]);
          expect(sky?.shadow, 'sky_light_casts_no_shadow').toBe(false);
        }
      }
    },
  );

  it.each(['dark', 'light'] as const)(
    'the sun casts a shadow by day and at dusk and none by night (%s)',
    async (theme) => {
      const { clock, effect } = await litClock(theme);
      for (const fraction of HOURS) {
        clock.setClock(clockTimestamp('2026-06-01', fraction)!);
        const sun = effect().props.sun;
        expect(sun, `sun_${fraction}`).toBeInstanceOf(ClockLight);
        expect(sun.shadow, `sun_shadow_${fraction}`).toBe(fraction !== NIGHT);
      }
    },
  );

  it('a move over the horizon at a fixed hour takes the sun and its shadow away and brings them back', async () => {
    const { clock, effect, drawAt } = await litClock('dark');
    clock.setClock(clockTimestamp('2026-06-01', 0.5)!);
    const day = effect();
    drawAt(PLACE.longitude);
    expect(effect(), 'same_picture').toBe(day);
    drawAt(PLACE.longitude - 180);
    expect(effect().props.sun.shadow, 'shadow_in_the_dark').toBe(false);
    drawAt(PLACE.longitude);
    expect(effect().props.sun.shadow, 'shadow_in_the_light').toBe(true);
  });

  it('the effect that the renderer keeps follows the hour of each later one', async () => {
    const { clock, effect, buildings } = await litClock('dark');
    clock.setClock(clockTimestamp('2026-06-01', NIGHT)!);
    // deck.gl keeps the first effect of an id and gives it the later props.
    const kept = effect() as Effect & { setProps(props: object): void };
    const suns = () =>
      kept
        .getShaderModuleProps(buildings[1]!, {})
        .lighting.lights.filter((light) => light instanceof ClockLight);
    expect(suns(), 'kept_sun_by_night').toHaveLength(0);
    clock.setClock(clockTimestamp('2026-06-01', 0.5)!);
    kept.setProps(effect().props);
    expect(suns(), 'kept_sun_by_day').toHaveLength(1);
    clock.setClock(clockTimestamp('2026-06-01', NIGHT)!);
    kept.setProps(effect().props);
    expect(suns(), 'kept_sun_by_night_again').toHaveLength(0);
  });

  it('a shaded face keeps three quarters of its colour', async () => {
    const { clock, effect } = await litClock('dark');
    clock.setClock(clockTimestamp('2026-06-01', 0.5)!);
    expect(effect().shadowColor, 'shadow_colour').toEqual([0, 0, 0, 0.25]);
  });

  it('no layer but the buildings takes the shadow, and its light stays the sun alone', async () => {
    const { clock, effect, data, buildings } = await litClock('dark');
    clock.setClock(clockTimestamp('2026-06-01', 0.5)!);
    const other = effect().getShaderModuleProps(data, { project: {} });
    expect(other.shadow.shadowEnabled, 'data_layer_takes_shadow').toBe(false);
    expect(
      other.lighting.lights.map((light) => light.type),
      'data_layer_lights',
    ).toEqual(['directional']);
    for (const building of buildings) {
      const own = effect().getShaderModuleProps(building, { project: {} });
      expect(own.shadow.shadowEnabled, 'building_takes_shadow').not.toBe(false);
      expect(own.shadow.shadowColor).toEqual([0, 0, 0, 0.25]);
    }
  });

  it('no layer but the buildings is drawn into the shadow of the sun', async () => {
    const { clock, effect, data, buildings } = await litClock('dark');
    clock.setClock(clockTimestamp('2026-06-01', 0.5)!);
    const render = vi.fn();
    const lit = effect();
    lit.shadowPasses = [{ render }];
    lit.preRender({ layers: [data, ...buildings], viewports: [] });
    expect(render).toHaveBeenCalledTimes(1);
    expect(
      render.mock.calls[0]![0].layers.map((layer: Layer) => layer.id),
      'shadow_casters',
    ).toEqual(buildings.map((layer) => layer.id));
  });

  it('a press on the map asks the light and draws no second shadow', async () => {
    const { clock, effect, data, buildings } = await litClock('dark');
    clock.setClock(clockTimestamp('2026-06-01', 0.5)!);
    const render = vi.fn();
    const lit = effect();
    lit.shadowPasses = [{ render }];
    // The renderer keeps only the effects with this mark for a press.
    expect([lit].filter((one) => one.useInPicking)).toEqual([lit]);
    const picture = { layers: [data, ...buildings], viewports: [] };
    lit.preRender({ ...picture, isPicking: true });
    expect(render, 'shadow_of_a_press').not.toHaveBeenCalled();
    lit.preRender({ ...picture, isPicking: false });
    expect(render, 'shadow_of_a_picture').toHaveBeenCalledTimes(1);
  });
});
