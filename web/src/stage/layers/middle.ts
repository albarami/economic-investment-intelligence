/**
 * Everything of the open layers in the middle of the map, for the keyboard's
 * one control. No pointer aims there, so the reach is wider than a press.
 */
import type { Layer } from '@deck.gl/core';
import type { Map as LibreMap } from 'maplibre-gl';

import { shapesAt } from './pressed-shape';

/** Reach around the middle of the map, in pixels: a style, never a value. */
export const CENTRE_REACH_PX = 24;
/** The most lines and cells one pick names; each costs a drawing of its own. */
export const CENTRE_DEPTH = 64;

type View = Pick<LibreMap, 'getCenter' | 'getZoom' | 'project' | 'unproject'>;

interface Query {
  x: number;
  y: number;
  radius: number;
  depth: number;
  layerIds: string[];
}

interface PointRow {
  featureId?: string;
  position?: readonly [number, number];
}

/** Two presses belong together while neither the place nor the zoom moved. */
export function viewOf(map: View): string {
  const { lng, lat } = map.getCenter();
  return [lng, lat, map.getZoom()].join();
}

/** The rows of a layer drawn as points within the reach, the nearest first. */
function pointsNear(map: View, layer: Layer): string[] {
  const centre = map.getCenter();
  const { x, y } = map.project([centre.lng, centre.lat]);
  const corners = [-CENTRE_REACH_PX, CENTRE_REACH_PX].flatMap((dx) =>
    [-CENTRE_REACH_PX, CENTRE_REACH_PX].map((dy) =>
      map.unproject([x + dx, y + dy]),
    ),
  );
  const west = Math.min(...corners.map(({ lng }) => lng));
  const east = Math.max(...corners.map(({ lng }) => lng));
  const south = Math.min(...corners.map(({ lat }) => lat));
  const north = Math.max(...corners.map(({ lat }) => lat));
  const { data } = layer.props as { data?: unknown };
  return (Array.isArray(data) ? (data as PointRow[]) : [])
    .flatMap(({ featureId, position }) => {
      if (!featureId || !position) return [];
      const [lng, lat] = position;
      if (lng < west || lng > east || lat < south || lat > north) return [];
      const at = map.project([lng, lat]);
      const away = Math.hypot(at.x - x, at.y - y);
      return away <= CENTRE_REACH_PX ? [{ featureId, away }] : [];
    })
    .sort((a, b) => a.away - b.away)
    .map(({ featureId }) => featureId);
}

/**
 * Each feature once, in an order that stays while the view stays: the shapes
 * that hold the place, the smallest first; the points in reach, the nearest
 * first; then what a pick finds of the layers that gave neither. Points and
 * shapes are compared with their own places, because a pick draws the layers
 * again for each feature it names.
 */
export function inTheMiddle(
  map: View,
  layers: readonly Layer[],
  pick: (query: Query) => string[],
): string[] {
  const { lng, lat } = map.getCenter();
  const shapes = layers.map((layer) => shapesAt([layer], [lng, lat]));
  const points = layers.map((layer) => pointsNear(map, layer));
  const rest = layers.filter(
    (_, index) => !shapes[index]!.length && !points[index]!.length,
  );
  const { x, y } = map.project([lng, lat]);
  const picked = rest.length
    ? pick({
        x,
        y,
        radius: CENTRE_REACH_PX,
        depth: CENTRE_DEPTH,
        layerIds: rest.map(({ id }) => id),
      })
    : [];
  const held = shapesAt(layers, [lng, lat]);
  return [...new Set([...held, ...points.flat(), ...picked])];
}
