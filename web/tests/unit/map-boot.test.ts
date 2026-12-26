// @vitest-environment jsdom
/** Invented header and camera fixtures; no archive, WebGL or network. */
import { afterEach, expect, it, vi } from 'vitest';
import type { Header } from 'pmtiles';
import type { StyleSpecification } from 'maplibre-gl';

const state = vi.hoisted(() => ({
  maps: [] as object[],
  overlays: [] as object[],
  fit: vi.fn(),
}));
vi.mock('maplibre-gl', async () => {
  const { mapLibreDouble } = await import('../fixtures/renderer-doubles');
  const double = mapLibreDouble(state);
  return {
    ...double,
    Map: class extends double.Map {
      fitBounds = (...args: unknown[]) => {
        state.fit(...args);
        // A sentinel computed-camera result, not a reimplementation of MapLibre.
        this.camera = { center: [7, 9], zoom: 6, bearing: 0, pitch: 0 };
      };
    },
  };
});
vi.mock('@deck.gl/maplibre', async () => {
  const { overlayDouble } = await import('../fixtures/renderer-doubles');
  return overlayDouble(state);
});

import { PMTiles, Protocol } from 'pmtiles';
import { startMap } from '../../src/stage/map-boot';

const bounds = { minLon: 10, minLat: 20, maxLon: 12, maxLat: 24 };
const style: StyleSpecification = {
  version: 8,
  sources: { protomaps: { type: 'vector', url: 'pmtiles:///SYN-map' } },
  layers: [],
};
const home = { center: [7, 9], zoom: 6, bearing: 0, pitch: 0 };
const world = { center: [0, 0], zoom: 0, bearing: 0, pitch: 0 };
const coversBay = { minLon: 51, minLat: 25, maxLon: 52, maxLat: 26 };
const bay = { center: [51.5, 25.3], zoom: 11.6, bearing: 0, pitch: 0 };

function container(width = 1000, height = 500): HTMLElement {
  const element = document.createElement('div');
  Object.defineProperties(element, {
    clientWidth: { value: width, configurable: true },
    clientHeight: { value: height },
  });
  return element;
}

afterEach(() => {
  vi.restoreAllMocks();
  state.maps.length = 0;
  state.fit.mockClear();
});

it('fits the archive bounds at boot with Stage-relative padding and shares its protocol instance', async () => {
  const header = vi
    .spyOn(PMTiles.prototype, 'getHeader')
    .mockResolvedValue(bounds as Header);
  const add = vi.spyOn(Protocol.prototype, 'add');
  const handle = await startMap(container(), style);
  expect(handle.cameraState!()).toEqual(home);
  expect(header).toHaveBeenCalledOnce();
  expect(add).toHaveBeenCalledWith(header.mock.contexts[0]);
  expect(state.fit).toHaveBeenCalledExactlyOnceWith(
    [
      [10, 20],
      [12, 24],
    ],
    {
      padding: { left: 80, right: 80, top: 40, bottom: 40 },
      pitch: 0,
      bearing: 0,
      duration: 0,
    },
  );
  handle.remove();
});

it('recentres on the computed Country camera after moving away', async () => {
  vi.spyOn(PMTiles.prototype, 'getHeader').mockResolvedValue(bounds as Header);
  const handle = await startMap(container(), style);
  handle.restoreCamera!({ center: [30, 40], zoom: 12, bearing: 35, pitch: 45 });
  handle.camera!('recentre');
  expect(handle.cameraState!()).toEqual(home);
  handle.remove();
});

it('opens on the bay, refits All Qatar to the current window and returns home', async () => {
  vi.spyOn(PMTiles.prototype, 'getHeader').mockResolvedValue(
    coversBay as Header,
  );
  const node = container();
  const handle = await startMap(node, style);
  expect(handle.canFrameCountry).toBe(true);
  expect(handle.cameraState!()).toEqual(bay);
  Object.defineProperty(node, 'clientWidth', { value: 500 });
  handle.camera!('country');
  expect(state.fit).toHaveBeenLastCalledWith(
    [
      [51, 25],
      [52, 26],
    ],
    {
      padding: { left: 40, right: 40, top: 40, bottom: 40 },
      pitch: 0,
      bearing: 0,
      duration: 0,
    },
  );
  expect(handle.cameraState!()).toEqual(home);
  handle.camera!('recentre');
  expect(handle.cameraState!()).toEqual(bay);
  handle.remove();
});

it.each([
  ['minLon', 51.51],
  ['maxLon', 51.49],
  ['minLat', 25.31],
  ['maxLat', 25.29],
] as const)(
  'opens on the archive when %s excludes the bay',
  async (key, edge) => {
    vi.spyOn(PMTiles.prototype, 'getHeader').mockResolvedValue({
      ...coversBay,
      [key]: edge,
    } as Header);
    const handle = await startMap(container(), style);
    expect(handle.cameraState!()).toEqual(home);
    handle.remove();
  },
);

it('north up restores direction alone at the current location and zoom', async () => {
  vi.spyOn(PMTiles.prototype, 'getHeader').mockResolvedValue(bounds as Header);
  const handle = await startMap(container(), style);
  const tilted = { ...home, zoom: 13, bearing: -20, pitch: 30 };
  handle.restoreCamera!(tilted);
  Object.assign(state.maps[0]!, { panBy: vi.fn() });
  handle.camera!('northUp');
  expect(handle.cameraState!()).toEqual({ ...tilted, bearing: 0 });
  handle.remove();
});

it('All Qatar still works after panning on an archive that excludes the bay', async () => {
  vi.spyOn(PMTiles.prototype, 'getHeader').mockResolvedValue(bounds as Header);
  const handle = await startMap(container(), style);
  handle.restoreCamera!({ ...world });
  Object.assign(state.maps[0]!, { panBy: vi.fn() });
  handle.camera!('country');
  expect(handle.cameraState!()).toEqual(home);
  handle.remove();
});

it('measures its frame before it flies to a place', async () => {
  vi.spyOn(PMTiles.prototype, 'getHeader').mockResolvedValue(bounds as Header);
  const handle = await startMap(container(), style);
  const calls: string[] = [];
  Object.assign(state.maps[0]!, {
    resize: () => calls.push('resize'),
    flyTo: () => calls.push('flyTo'),
  });
  handle.camera!({ longitude: 51.5, latitude: 25.3 });
  // The flight keeps the middle of the frame it starts with. On a phone the
  // frame grows with the card of the chosen place.
  expect(calls).toEqual(['resize', 'flyTo']);
  handle.remove();
});

it('retains world camera and records one closed reason if the header read fails', async () => {
  vi.spyOn(PMTiles.prototype, 'getHeader').mockRejectedValue(
    new Error('SYN-private-error'),
  );
  const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
  const handle = await startMap(container(), style);
  expect(state.fit).not.toHaveBeenCalled();
  expect(handle.canFrameCountry).toBe(false);
  expect(handle.cameraState!()).toEqual(world);
  handle.restoreCamera!({ ...home });
  handle.camera!('recentre');
  expect(handle.cameraState!()).toEqual(world);
  expect(warn).toHaveBeenCalledExactlyOnceWith('operation_failed');
  // The web reason registry (S3-P02) is not on this base; 'operation_failed'
  // is in core/src/eii_core/reason_codes.py.
  handle.remove();
});

it.each([
  ['minLon', NaN],
  ['minLat', NaN],
  ['maxLon', NaN],
  ['maxLat', NaN],
  ['minLon', -Infinity],
  ['minLat', -Infinity],
  ['maxLon', Infinity],
  ['maxLat', Infinity],
  ['minLon', 12],
  ['maxLon', 9],
  ['minLat', 24],
  ['maxLat', 19],
] as const)(
  'withholds Country framing for %s=%s with its closed reason',
  async (key, value) => {
    vi.spyOn(PMTiles.prototype, 'getHeader').mockResolvedValue({
      ...bounds,
      [key]: value,
    } as Header);
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
    const handle = await startMap(container(), style);
    expect(state.fit).not.toHaveBeenCalled();
    expect(handle.cameraState!()).toEqual(world);
    expect(warn).toHaveBeenCalledExactlyOnceWith('operation_failed');
    handle.remove();
  },
);

it.each([
  {},
  { protomaps: { type: 'raster', url: 'pmtiles:///SYN-map' } },
  { protomaps: { type: 'vector', tiles: ['/SYN/{z}/{x}/{y}'] } },
  { protomaps: { type: 'vector', url: '/SYN-map' } },
] as StyleSpecification['sources'][])(
  'keeps the existing camera when there is no vector archive source: %o',
  async (sources) => {
    const header = vi
      .spyOn(PMTiles.prototype, 'getHeader')
      .mockResolvedValue(bounds as Header);
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
    const handle = await startMap(container(), {
      version: 8,
      sources,
      layers: [],
    });
    expect(header).not.toHaveBeenCalled();
    expect(state.fit).not.toHaveBeenCalled();
    expect(handle.cameraState!()).toEqual(world);
    expect(warn).not.toHaveBeenCalled();
    handle.remove();
  },
);

it.each(
  Array.from({ length: 8 }, (_, index) => ({
    minLon: index - 10,
    minLat: index - 20,
    maxLon: index + 10,
    maxLat: index + 20,
  })),
)(
  'uses each generated archive extent unchanged and makes its fitted camera home: %o',
  async (extent) => {
    vi.spyOn(PMTiles.prototype, 'getHeader').mockResolvedValue(
      extent as Header,
    );
    const handle = await startMap(container(500, 1000), style);
    expect(state.fit).toHaveBeenCalledExactlyOnceWith(
      [
        [extent.minLon, extent.minLat],
        [extent.maxLon, extent.maxLat],
      ],
      {
        padding: { left: 40, right: 40, top: 80, bottom: 80 },
        pitch: 0,
        bearing: 0,
        duration: 0,
      },
    );
    handle.restoreCamera!({
      center: [30, 40],
      zoom: 12,
      bearing: 35,
      pitch: 45,
    });
    handle.camera!('recentre');
    expect(handle.cameraState!()).toEqual(home);
    handle.remove();
  },
);
