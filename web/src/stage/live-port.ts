/**
 * Narrow port built inside the Stage from the live map handle.
 * Only projection, gestures and camera commands cross.
 * The map object stays on the stage side of the handle.
 * There is no screen-fraction projection in production.
 */
import type { MapPort } from '../controls/draw-session';
import type { MapHandle } from './map-boot';

export function portFromHandle(handle: MapHandle): MapPort {
  return {
    recentre() {
      handle.camera?.('recentre');
    },
    preview(point) {
      const previous = handle.cameraState?.();
      if (previous) handle.camera?.(point);
      return () => {
        if (previous) handle.restoreCamera?.(previous);
      };
    },
    project(vertex) {
      return handle.project(vertex);
    },
    unproject(point) {
      return handle.unproject(point);
    },
    suspendGestures() {
      handle.suspendGestures();
    },
    restoreGestures() {
      handle.restoreGestures();
    },
    centre() {
      return handle.centre();
    },
  };
}
