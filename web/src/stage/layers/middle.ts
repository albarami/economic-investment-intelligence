/**
 * Everything of the open layers in the middle of the map, for the keyboard's
 * one control. No pointer aims there, so the reach is wider than a press.
 */
import type { Layer } from '@deck.gl/core';
import type { Map as LibreMap } from 'maplibre-gl';

import { drawnRings, shapesAt } from './pressed-shape';

/** Reach around the middle of the map, in pixels: a style, never a value. */
export const CENTRE_REACH_PX = 24;
/**
 * The cells that one pick names: the one in the middle and its six
 * neighbours. Cells lie side by side, so a closer view reaches every other.
 */
export const CENTRE_CELLS = 7;

type View = Pick<LibreMap, 'getCenter' | 'getZoom' | 'project' | 'unproject'>;
type Place = readonly number[];
/** A drawn thing with its places: a point has one, a line has more. */
type Drawn = readonly [featureId: string, places: readonly Place[]];

interface Query {
  x: number;
  y: number;
  radius: number;
  depth: number;
  layerIds: string[];
}

interface DrawnRow {
  featureId?: string;
  position?: Place;
  path?: readonly Place[];
}

/** Two presses belong together while neither the place nor the zoom moved. */
export function viewOf(map: View): string {
  const { lng, lat } = map.getCenter();
  return [lng, lat, map.getZoom()].join();
}

/** The points, lines or outlines of a layer, in the fixed order of its rows. */
function drawnOf(layer: Layer): Drawn[] {
  const { data } = layer.props as { data?: unknown };
  if (!Array.isArray(data)) return drawnRings(layer);
  return (data as DrawnRow[]).flatMap(({ featureId, position, path }) => {
    const places = path ?? (position ? [position] : []);
    return featureId && places.length ? [[featureId, places] as const] : [];
  });
}

/** Whether a layer is neither points nor lines nor shapes. */
function hasCells(layer: Layer): boolean {
  const { data } = layer.props as { data?: unknown };
  return (
    Array.isArray(data) &&
    (data as DrawnRow[]).some(({ position, path }) => !position && !path)
  );
}

/** The ground around the middle that holds everything in reach, as a box. */
function groundInReach(map: View): { low: Place; high: Place } {
  const { lng, lat } = map.getCenter();
  const { x, y } = map.project([lng, lat]);
  // One pixel more on each side, so rounding cuts nothing off at the edge.
  const sides = [-CENTRE_REACH_PX - 1, CENTRE_REACH_PX + 1];
  const corners = sides.flatMap((right) =>
    sides.map((down) => map.unproject([x + right, y + down])),
  );
  const lngs = corners.map((corner) => corner.lng);
  const lats = corners.map((corner) => corner.lat);
  return {
    low: [Math.min(...lngs), Math.min(...lats)],
    high: [Math.max(...lngs), Math.max(...lats)],
  };
}

const DEGREE = Math.PI / 180;

/** A place on the flat plane of the map, on which a drawn line is straight. */
function onPlane([lng, lat]: Place): Place {
  return [lng!, Math.asinh(Math.tan(lat! * DEGREE))];
}

function fromPlane([lng, y]: Place): Place {
  return [lng!, Math.atan(Math.sinh(y!)) / DEGREE];
}

/** The ends of the part of a stretch that lies in a box; none beside it. */
function partIn(low: Place, high: Place, from: Place, to: Place): Place[] {
  for (const axis of [0, 1]) {
    const [a, b] = [from[axis]!, to[axis]!];
    if (Math.max(a, b) < low[axis]! || Math.min(a, b) > high[axis]!) return [];
  }
  const [first, last] = [onPlane(from), onPlane(to)];
  const box = [onPlane(low), onPlane(high)];
  let [start, end] = [0, 1];
  for (const axis of [0, 1]) {
    const [a, b] = [first[axis]!, last[axis]!];
    if (a === b) continue;
    const edges = box.map((edge) => (edge[axis]! - a) / (b - a));
    start = Math.max(start, Math.min(...edges));
    end = Math.min(end, Math.max(...edges));
  }
  if (start > end) return [];
  return [start, end].map((part) =>
    fromPlane(
      [0, 1].map((axis) => first[axis]! + part * (last[axis]! - first[axis]!)),
    ),
  );
}

/**
 * The distance on the screen from the middle of the map to a point or to the
 * nearest part of a line, by the map's own projection. Only the part near the
 * middle is projected: on a leaning map the rest can lie behind the viewer.
 */
function distanceOn(map: View): (places: readonly Place[]) => number {
  const { lng, lat } = map.getCenter();
  const middle = map.project([lng, lat]);
  const { low, high } = groundInReach(map);
  return (places) => {
    let nearest = Infinity;
    places.forEach((place, index) => {
      const part = partIn(low, high, places[Math.max(0, index - 1)]!, place);
      if (!part.length) return;
      const [from, to] = part.map(([east, north]) => {
        const at = map.project([east!, north!]);
        return { x: at.x - middle.x, y: at.y - middle.y };
      }) as [{ x: number; y: number }, { x: number; y: number }];
      const [dx, dy] = [to.x - from.x, to.y - from.y];
      const length = dx * dx + dy * dy;
      const along = length ? -(from.x * dx + from.y * dy) / length : 0;
      const at = Math.min(1, Math.max(0, along));
      nearest = Math.min(
        nearest,
        Math.hypot(from.x + at * dx, from.y + at * dy),
      );
    });
    return nearest;
  };
}

/**
 * Each feature once, in an order that stays while the view stays: the shapes
 * that hold the place, the smallest first; the points, lines and outlines in
 * reach, the nearest first; then the cells. All but the cells are compared
 * with their own places: a pick draws the layers again for each feature it
 * names and has to stop somewhere, and features can lie on one another.
 */
export function inTheMiddle(
  map: View,
  layers: readonly Layer[],
  pick: (query: Query) => string[],
): string[] {
  const { lng, lat } = map.getCenter();
  const distance = distanceOn(map);
  const near = layers
    .flatMap(drawnOf)
    .map(([id, places]) => ({ id, away: distance(places) }))
    .filter(({ away }) => away <= CENTRE_REACH_PX)
    .sort((a, b) => a.away - b.away)
    .map(({ id }) => id);
  const cells = layers.filter(hasCells);
  const { x, y } = map.project([lng, lat]);
  const picked = cells.length
    ? pick({
        x,
        y,
        radius: CENTRE_REACH_PX,
        depth: CENTRE_CELLS,
        layerIds: cells.map(({ id }) => id),
      })
    : [];
  return [...new Set([...shapesAt(layers, [lng, lat]), ...near, ...picked])];
}
