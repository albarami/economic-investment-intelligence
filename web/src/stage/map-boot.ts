/**
 * MapLibre starts only when an extract address is injected.
 * One worker address, named imports, no text-plugin call.
 */
import {
  Map,
  addProtocol,
  setWorkerUrl,
  type StyleSpecification,
} from 'maplibre-gl';
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url';
import { Protocol } from 'pmtiles';

export interface OverlayMount {
  onAdd(map: Map): HTMLElement;
  onRemove(map: Map): void;
}

export interface MapHandle {
  remove(): void;
  mountOverlay(overlay: OverlayMount): void;
}

let booted = false;

/** Shared with the host scan: neither attribution nor the logo control is mounted. */
export const MAP_OPTIONS = {
  attributionControl: false,
  maplibreLogo: false,
} as const;

export function startMap(
  container: HTMLElement,
  style: StyleSpecification,
): MapHandle {
  if (!booted) {
    setWorkerUrl(workerUrl);
    const protocol = new Protocol();
    addProtocol('pmtiles', protocol.tile);
    booted = true;
  }
  const map = new Map({
    container,
    style,
    interactive: true,
    ...MAP_OPTIONS,
  });
  const mounted: OverlayMount[] = [];
  return {
    mountOverlay(overlay) {
      overlay.onAdd(map);
      mounted.push(overlay);
    },
    remove() {
      for (const overlay of mounted) overlay.onRemove(map);
      mounted.length = 0;
      map.remove();
    },
  };
}
