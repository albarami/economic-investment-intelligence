import { MapLibreOverlay } from '@deck.gl/maplibre';
import type { Map as LibreMap } from 'maplibre-gl';
import { vi } from 'vitest';

/**
 * A map of one pixel for each thousandth of a degree, over one place, for the
 * keyboard control on the overlay. The library part of the mount is left out,
 * so this comes before the overlay is made.
 */
export function middleOf(lng: number, lat: number) {
  vi.spyOn(MapLibreOverlay.prototype, 'onAdd').mockReturnValue(
    document.createElement('div'),
  );
  vi.spyOn(MapLibreOverlay.prototype, 'onRemove').mockReturnValue();
  let centre = { lng, lat };
  const target = {
    getCenter: () => centre,
    getZoom: () => 15,
    project: (at: [number, number] | typeof centre) => {
      const [x, y] = Array.isArray(at) ? at : [at.lng, at.lat];
      return {
        x: 320 + (x - centre.lng) * 1000,
        y: 240 - (y - centre.lat) * 1000,
      };
    },
    unproject: ([x, y]: [number, number]) => ({
      lng: centre.lng + (x - 320) / 1000,
      lat: centre.lat - (y - 240) / 1000,
    }),
  } as unknown as LibreMap;
  return {
    target,
    move: (east: number, north: number) => {
      centre = { lng: east, lat: north };
    },
  };
}
