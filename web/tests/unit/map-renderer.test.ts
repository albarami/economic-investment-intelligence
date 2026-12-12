// @vitest-environment jsdom
/** Renderer fixtures only: no WebGL or provider request. */
import { createElement } from 'react';
import { cleanup, fireEvent, render, waitFor } from '@testing-library/react';
import { Stage } from '../../src/stage/Stage';
import { afterEach, expect, it, vi } from 'vitest';
const state = vi.hoisted(() => ({
  maps: [] as object[],
  events: [] as string[],
  protocols: new Map(),
  overlays: [] as object[],
}));
vi.mock('maplibre-gl', () => ({
  Map: class {
    dragPan = { enable: vi.fn(), disable: vi.fn() };
    scrollZoom = { enable: vi.fn(), disable: vi.fn() };
    boxZoom = { enable: vi.fn(), disable: vi.fn() };
    dragRotate = { enable: vi.fn(), disable: vi.fn() };
    doubleClickZoom = { enable: vi.fn(), disable: vi.fn() };
    touchZoomRotate = { enable: vi.fn(), disable: vi.fn() };
    touchPitch = { enable: vi.fn(), disable: vi.fn() };
    keyboard = { enable: vi.fn(), disable: vi.fn() };
    camera = { center: [0, 0], zoom: 0, bearing: 0, pitch: 0 };
    jumpTo(camera: Partial<typeof this.camera>) {
      this.camera = { ...this.camera, ...camera };
    }
    getCenter() {
      return this.camera.center;
    }
    getZoom() {
      return this.camera.zoom;
    }
    getBearing() {
      return this.camera.bearing;
    }
    getPitch() {
      return this.camera.pitch;
    }
    style: unknown;
    constructor(options: { style: unknown }) {
      state.events.push('map');
      this.style = options.style;
      state.maps.push(this);
    }
    setStyle(style: unknown) {
      this.style = style;
    }
    on() {}
    off() {}
    remove() {}
    isStyleLoaded() {
      return true;
    }
  },
  setWorkerUrl: vi.fn(),
  setRTLTextPlugin: vi.fn(() => {
    state.events.push('rtl');
    return Promise.resolve();
  }),
  addProtocol: (name: string, fn: unknown) => state.protocols.set(name, fn),
  removeProtocol: (name: string) => state.protocols.delete(name),
}));
vi.mock('@deck.gl/maplibre', () => ({
  MapLibreOverlay: class {
    props: unknown;
    constructor(props: unknown) {
      this.props = props;
      state.overlays.push(this);
    }
    onAdd() {}
    onRemove() {}
    setProps() {}
  },
}));
import { startMap } from '../../src/stage/map-boot';
const style = {
  version: 8,
  sources: { fixture: { type: 'vector', url: '/SYN-map' } },
  layers: [],
} as const;
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  state.maps.length = 0;
  state.overlays.length = 0;
});

it('initialises the lazy plugin once before either map', async () => {
  const first = await startMap({} as HTMLElement, style);
  const second = await startMap({} as HTMLElement, style);
  expect(state.events[0]).toBe('rtl');
  expect(state.events.filter((event) => event === 'rtl')).toHaveLength(1);
  expect(state.events.slice(-2)).toEqual(['map', 'map']);
  first.remove();
  second.remove();
});

it('refuses the deferred photoreal renderer without fetching or replacing open', async () => {
  const fetcher = vi.fn();
  vi.stubGlobal('fetch', fetcher);
  const handle = await startMap({} as HTMLElement, style);
  await expect(handle.setMode!('photoreal', vi.fn())).rejects.toThrow(
    'renderer unavailable',
  );
  expect(fetcher).not.toHaveBeenCalled();
  expect((state.maps[0] as { style: unknown }).style).toEqual(style);
  handle.remove();
});

it('fetches satellite bytes with no cache and passes runtime credit, then removes the protocol', async () => {
  const raw = new ArrayBuffer(4);
  const fetcher = vi.fn().mockResolvedValue({
    ok: true,
    headers: new Headers({ 'x-attribution': 'SYN-tile-credit' }),
    arrayBuffer: async () => raw,
  });
  vi.stubGlobal('fetch', fetcher);
  const credit = vi.fn();
  const handle = await startMap({} as HTMLElement, style);
  await handle.setMode!('satellite', credit);
  const raster = (
    state.maps[0] as { style: { sources: { imagery: { tiles: string[] } } } }
  ).style.sources.imagery;
  const uri = raster.tiles[0]!.replace('{z}', '0')
    .replace('{x}', '0')
    .replace('{y}', '0');
  const protocol = uri.split(':')[0];
  const response = await state.protocols.get(protocol)(
    { url: uri },
    new AbortController(),
  );
  expect(response.data).toBe(raw);
  expect(response.cacheControl).toBe('no-store');
  expect(fetcher).toHaveBeenCalledWith(
    '/api/imagery/tiles/0/0/0',
    expect.objectContaining({ cache: 'no-store' }),
  );
  expect(credit).toHaveBeenCalledWith('SYN-tile-credit');
  handle.remove();
  expect(state.protocols.has(protocol)).toBe(false);
});

it('mounted Stage replaces the basemap, scopes satellite credit and keeps every tile request no-store', async () => {
  const store = vi.spyOn(Storage.prototype, 'setItem');
  const cache = vi.fn();
  vi.stubGlobal('caches', { open: cache });
  const fetcher = vi.fn(async (path) => {
    if (path === '/api/map-modes')
      return {
        ok: true,
        json: async () => ({
          open: { available: true, reason: null },
          satellite: { available: true, reason: null },
          photoreal: { available: true, reason: null },
        }),
      };
    if (path === '/api/photoreal/views')
      return { ok: true, json: async () => ({ view_id: 'abc' }) };
    return {
      ok: true,
      headers: new Headers({ 'x-attribution': 'SYN-integrated-credit' }),
      arrayBuffer: async () => new ArrayBuffer(1),
    };
  });
  vi.stubGlobal('fetch', fetcher);
  const view = render(
    createElement(Stage, {
      language: 'en',
      theme: 'dark',
      extractUrl: '/SYN-map.pmtiles',
      mapStarter: startMap,
    }),
  );
  await waitFor(() =>
    expect(
      view.getByRole('radio', { name: 'Satellite' }).hasAttribute('disabled'),
    ).toBe(false),
  );
  fireEvent.click(view.getByRole('radio', { name: 'Satellite' }));
  await waitFor(() =>
    expect(state.maps.at(-1).style.sources.imagery).toBeTruthy(),
  );
  const uri = state.maps
    .at(-1)
    .style.sources.imagery.tiles[0].replace('{z}', '0')
    .replace('{x}', '0')
    .replace('{y}', '0');
  await state.protocols.get(uri.split(':')[0])(
    { url: uri },
    new AbortController(),
  );
  await waitFor(() =>
    expect(view.queryByText('SYN-integrated-credit')).not.toBeNull(),
  );
  expect(view.getByText('SYN-integrated-credit').closest('details')?.open).toBe(
    false,
  );
  fireEvent.click(view.getByRole('radio', { name: /Photorealistic/ }));
  expect(
    view
      .getByRole('radio', { name: /Photorealistic/ })
      .hasAttribute('disabled'),
  ).toBe(true);
  expect(state.maps.at(-1).style.sources.imagery).toBeTruthy();
  expect(view.queryByText('SYN-integrated-credit')).not.toBeNull();
  expect(view.getByText('Renderer unavailable')).toBeTruthy();
  for (const [, options] of fetcher.mock.calls)
    expect(options.cache).toBe('no-store');
  expect(store).not.toHaveBeenCalled();
  expect(cache).not.toHaveBeenCalled();
  store.mockRestore();
  fireEvent.click(view.getByRole('radio', { name: 'Open map' }));
  await waitFor(() =>
    expect(state.maps.at(-1).style.sources.protomaps).toBeTruthy(),
  );
  expect(view.queryByText('SYN-integrated-credit')).toBeNull();
});

it('reapplies the chosen clock when replacing a basemap', async () => {
  const handle = await startMap({} as HTMLElement, style);
  const clock = { onAdd: vi.fn(), onRemove: vi.fn(), setClock: vi.fn() };
  handle.mountOverlay(clock);
  const timestamp = Date.parse('2026-06-01T03:00:00Z');
  handle.setClock!(timestamp);
  clock.setClock.mockClear();
  await handle.setMode!('satellite', vi.fn());
  expect(clock.setClock).toHaveBeenCalledWith(timestamp);
  handle.remove();
});

it('replaces only the overlay and removes each mounted overlay exactly once', async () => {
  const handle = await startMap({} as HTMLElement, style);
  const first = { onAdd: vi.fn(), onRemove: vi.fn(), setClock: vi.fn() };
  const second = { onAdd: vi.fn(), onRemove: vi.fn(), setClock: vi.fn() };
  const timestamp = Date.parse('2026-06-01T03:00:00Z');
  handle.setClock!(timestamp);
  handle.mountOverlay(first);
  handle.mountOverlay(second);
  expect(state.maps).toHaveLength(1);
  expect(first.onRemove).toHaveBeenCalledTimes(1);
  expect(second.setClock).toHaveBeenCalledWith(timestamp);
  handle.remove();
  expect(first.onRemove).toHaveBeenCalledTimes(1);
  expect(second.onRemove).toHaveBeenCalledTimes(1);
});

it('preserves every non-default camera property across open satellite open', async () => {
  const handle = await startMap({} as HTMLElement, style);
  const map = state.maps.at(-1) as {
    jumpTo: (camera: object) => void;
    getCenter: () => number[];
    getZoom: () => number;
    getBearing: () => number;
    getPitch: () => number;
  };
  const camera = { center: [51.3, 25.4], zoom: 12, bearing: 37, pitch: 48 };
  map.jumpTo(camera);
  for (const mode of ['open', 'satellite', 'open'] as const) {
    await handle.setMode!(mode, vi.fn());
    expect(map.getCenter()).toEqual(camera.center);
    expect(map.getZoom()).toBe(camera.zoom);
    expect(map.getBearing()).toBe(camera.bearing);
    expect(map.getPitch()).toBe(camera.pitch);
  }
  handle.remove();
});
