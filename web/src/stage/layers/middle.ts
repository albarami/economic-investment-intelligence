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

/**
 * How far a place is from the middle of the map, right and down in pixels, by
 * the scale, the turn and the lean of the map in its middle.
 */
function offsetsFrom(map: View) {
  const { lng, lat } = map.getCenter();
  const { x, y } = map.project([lng, lat]);
  const right = map.unproject([x + CENTRE_REACH_PX, y]);
  const down = map.unproject([x, y + CENTRE_REACH_PX]);
  const [a, b] = [right.lng - lng, down.lng - lng];
  const [c, d] = [right.lat - lat, down.lat - lat];
  const scale = CENTRE_REACH_PX / (a * d - b * c);
  return ([placeLng, placeLat]: Place): [number, number] => {
    const [east, north] = [placeLng! - lng, placeLat! - lat];
    return [(d * east - b * north) * scale, (a * north - c * east) * scale];
  };
}

/** The distance of a point or of the nearest part of a line from the middle. */
function distance(places: readonly [number, number][]): number {
  let nearest = Infinity;
  places.forEach(([x, y], index) => {
    const [fromX, fromY] = places[Math.max(0, index - 1)]!;
    const [dx, dy] = [x - fromX, y - fromY];
    const length = dx * dx + dy * dy;
    const along = length ? -(fromX * dx + fromY * dy) / length : 0;
    const at = Math.min(1, Math.max(0, along));
    nearest = Math.min(nearest, Math.hypot(fromX + at * dx, fromY + at * dy));
  });
  return nearest;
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
  const offset = offsetsFrom(map);
  const near = layers
    .flatMap(drawnOf)
    .map(([id, places]) => ({ id, away: distance(places.map(offset)) }))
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
