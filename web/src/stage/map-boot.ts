/**
 * MapLibre starts only when an extract address is injected.
 * Bundled worker and RTL plugin addresses; named imports.
 */
import {
  Map,
  addProtocol,
  setWorkerUrl,
  setRTLTextPlugin,
  type StyleSpecification,
} from 'maplibre-gl';
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url';
import rtlPluginUrl from '../../node_modules/@mapbox/mapbox-gl-rtl-text/dist/mapbox-gl-rtl-text.js?url';
import { Protocol } from 'pmtiles';
import type { MapMode } from './map-modes';
import { modeRenderer } from './mode-renderer';
import { overlayFor } from './layers/overlay';

export interface OverlayMount {
  setClock?(timestamp: number): void;
  onAdd(map: Map): HTMLElement;
  onRemove(map: Map): void;
}

export interface MapHandle {
  onModeError?(listener: (mode: MapMode) => void): () => void;
  setMode?(mode: MapMode, credit: (text: string) => void): Promise<void>;
  setClock?(timestamp: number): void;
  remove(): void;
  mountOverlay(overlay: OverlayMount): void;
}

let bootReady: Promise<void> | null = null;

/** Shared with the host scan: neither attribution nor the logo control is mounted. */
export const MAP_OPTIONS = {
  attributionControl: false,
  maplibreLogo: false,
} as const;

export async function startMap(
  container: HTMLElement,
  style: StyleSpecification,
): Promise<MapHandle> {
  if (!bootReady) {
    setWorkerUrl(workerUrl);
    const protocol = new Protocol();
    addProtocol('pmtiles', protocol.tile);
    // REFERENCE_NOTES: MapLibre S25–S26; retained by decision 0042 item 7.
    bootReady = setRTLTextPlugin(rtlPluginUrl, true);
  }
  await bootReady;
  const map = new Map({
    container,
    style,
    interactive: true,
    ...MAP_OPTIONS,
  });
  const mounted: OverlayMount[] = [];
  let modeListener: ((mode: MapMode) => void) | null = null;
  const modes = modeRenderer(map, style, (mode) => modeListener?.(mode));
  let clockOverlay: OverlayMount = overlayFor(null, null, undefined, true);
  clockOverlay.onAdd(map);
  let timestamp: number | null = null;
  return {
    onModeError(listener) {
      modeListener = listener;
      return () => {
        modeListener = null;
      };
    },
    async setMode(mode, credit) {
      await modes.setMode(mode, credit);
      if (timestamp !== null) clockOverlay.setClock?.(timestamp);
    },
    setClock(value) {
      timestamp = value;
      clockOverlay.setClock?.(value);
    },
    mountOverlay(overlay) {
      clockOverlay.onRemove(map);
      clockOverlay = overlay;
      overlay.onAdd(map);
      if (timestamp !== null) overlay.setClock?.(timestamp);
      mounted.push(overlay);
    },
    remove() {
      modes.remove();
      if (!mounted.includes(clockOverlay)) clockOverlay.onRemove(map);
      for (const overlay of mounted) overlay.onRemove(map);
      mounted.length = 0;
      map.remove();
    },
  };
}
