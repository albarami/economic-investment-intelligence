import { MapLibreOverlay } from '@deck.gl/maplibre';
import { vi } from 'vitest';

import { projectionOver } from './projection-over';

/**
 * A map over one place, for the keyboard control on the overlay. The library
 * part of the mount is left out, so this comes before the overlay is made.
 */
export function middleOf(lng: number, lat: number, turned?: 0 | 1 | 2 | 3) {
  vi.spyOn(MapLibreOverlay.prototype, 'onAdd').mockReturnValue(
    document.createElement('div'),
  );
  vi.spyOn(MapLibreOverlay.prototype, 'onRemove').mockReturnValue();
  let centre = { lng, lat };
  return {
    target: projectionOver(() => centre, turned),
    move: (east: number, north: number) => {
      centre = { lng: east, lat: north };
    },
  };
}
