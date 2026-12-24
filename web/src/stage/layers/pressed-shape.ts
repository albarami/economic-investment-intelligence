/**
 * The shape of an open layer around a pressed place.
 *
 * A layer drawn as lines holds nothing inside its shapes that the graphics
 * card could name, and a building can stand in front of one. The place itself
 * is then compared with the drawn shapes. The rule at an edge is the one of
 * `eii_core.shapes.point_in_polygon`: a place on a line belongs to the shape.
 */
import type { Layer } from '@deck.gl/core';

type Position = readonly number[];
type Ring = readonly Position[];
type Polygon = readonly Ring[];

interface DrawnShape {
  properties?: { featureId?: string } | null;
  geometry:
    | { type: 'Polygon'; coordinates: Polygon }
    | { type: 'MultiPolygon'; coordinates: readonly Polygon[] };
}

interface PressedObject {
  featureId?: string;
  properties?: { featureId?: string } | null;
  /** The footprint of a drawn building part. */
  ring?: Ring;
}

export interface Press {
  object?: PressedObject | null;
  coordinate?: Position;
}

/** West, south, east and north of each shape, made once for each payload. */
const boxesOf = new WeakMap<readonly DrawnShape[], Float64Array>();

function polygonsOf({ geometry }: DrawnShape): readonly Polygon[] {
  return geometry.type === 'Polygon'
    ? [geometry.coordinates]
    : geometry.coordinates;
}

function boxes(shapes: readonly DrawnShape[]): Float64Array {
  const kept = boxesOf.get(shapes);
  if (kept) return kept;
  const made = new Float64Array(shapes.length * 4);
  shapes.forEach((shape, index) => {
    let [west, south] = [Infinity, Infinity];
    let [east, north] = [-Infinity, -Infinity];
    for (const [outer] of polygonsOf(shape)) {
      for (const [x, y] of outer ?? []) {
        west = Math.min(west, x!);
        south = Math.min(south, y!);
        east = Math.max(east, x!);
        north = Math.max(north, y!);
      }
    }
    made.set([west, south, east, north], index * 4);
  });
  boxesOf.set(shapes, made);
  return made;
}

type Side = 'inside' | 'line' | 'outside';

function sideOf(ring: Ring, x: number, y: number): Side {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i, i += 1) {
    const [ax, ay] = ring[i]! as [number, number];
    const [bx, by] = ring[j]! as [number, number];
    const turn = (bx - ax) * (y - ay) - (by - ay) * (x - ax);
    if (
      turn === 0 &&
      x >= Math.min(ax, bx) &&
      x <= Math.max(ax, bx) &&
      y >= Math.min(ay, by) &&
      y <= Math.max(ay, by)
    )
      return 'line';
    if (ay > y !== by > y && turn > 0 === by > ay) inside = !inside;
  }
  return inside ? 'inside' : 'outside';
}

function holds([outer, ...holes]: Polygon, x: number, y: number): boolean {
  if (!outer || sideOf(outer, x, y) === 'outside') return false;
  return holes.every((hole) => sideOf(hole, x, y) !== 'inside');
}

function ringArea(ring: Ring): number {
  const [ox, oy] = (ring[0] ?? [0, 0]) as [number, number];
  let twice = 0;
  for (let i = 1; i < ring.length; i += 1) {
    const [ax, ay] = ring[i - 1]! as [number, number];
    const [bx, by] = ring[i]! as [number, number];
    twice += (ax - ox) * (by - oy) - (bx - ox) * (ay - oy);
  }
  return Math.abs(twice);
}

/** Only for the order of nested shapes; never shown and never a figure. */
function sizeOf(shape: DrawnShape): number {
  let size = 0;
  for (const [outer, ...holes] of polygonsOf(shape)) {
    size += ringArea(outer ?? []);
    for (const hole of holes) size -= ringArea(hole);
  }
  return size;
}

function shapesOf({ props }: Layer): readonly DrawnShape[] {
  const { data, visible, pickable } = props as {
    data?: { features?: unknown };
    visible?: boolean;
    pickable?: unknown;
  };
  return visible !== false && pickable && Array.isArray(data?.features)
    ? (data.features as DrawnShape[])
    : [];
}

/** The drawn rings of a layer, each with the id of its feature. */
export function drawnRings(layer: Layer): [string, Ring][] {
  return shapesOf(layer).flatMap((shape) => {
    const id = shape.properties?.featureId;
    if (!id) return [];
    return polygonsOf(shape).flatMap((rings) =>
      rings.map((ring): [string, Ring] => [id, ring]),
    );
  });
}

/** The ids of the drawn shapes that hold the place, the smallest first. */
export function shapesAt(layers: readonly Layer[], [x, y]: Position): string[] {
  if (x === undefined || y === undefined) return [];
  const found: { id: string; size: number }[] = [];
  for (const layer of layers) {
    const shapes = shapesOf(layer);
    const box = boxes(shapes);
    for (let index = 0; index < shapes.length; index += 1) {
      const at = index * 4;
      if (x < box[at]! || y < box[at + 1]!) continue;
      if (x > box[at + 2]! || y > box[at + 3]!) continue;
      const shape = shapes[index]!;
      const id = shape.properties?.featureId;
      if (!id || !polygonsOf(shape).some((one) => holds(one, x, y))) continue;
      found.push({ id, size: sizeOf(shape) });
    }
  }
  return found.sort((a, b) => a.size - b.size).map(({ id }) => id);
}

/** The id of the smallest drawn shape that holds the place, or null. */
export function shapeAt(
  layers: readonly Layer[],
  place: Position,
): string | null {
  return shapesAt(layers, place)[0] ?? null;
}

interface Stretch {
  place: Position;
  width: number;
}

/** The widest stretch of a closed ring on one latitude, by its middle. */
function widestAt(ring: Ring, y: number): Stretch {
  const crossings = ring
    .slice(1)
    .flatMap((corner, index) => {
      const [ax, ay] = ring[index]! as [number, number];
      const [bx, by] = corner as [number, number];
      return ay > y !== by > y ? [ax + ((y - ay) / (by - ay)) * (bx - ax)] : [];
    })
    .sort((a, b) => a - b);
  let widest: Stretch = { place: [NaN, y], width: 0 };
  for (let i = 1; i < crossings.length; i += 2) {
    const [west, east] = [crossings[i - 1]!, crossings[i]!];
    if (east - west > widest.width) {
      widest = { place: [(west + east) / 2, y], width: east - west };
    }
  }
  return widest;
}

/** A tenth of a millimetre on the ground, far above the rounding of a place. */
const CLEAR_OF_A_LINE = 1e-9;

/** Inside a ring, and not so near its line that rounding could decide it. */
function clearlyInside(ring: Ring, [x, y]: Position): boolean {
  return [0, CLEAR_OF_A_LINE, -CLEAR_OF_A_LINE].every(
    (step) =>
      sideOf(ring, x! + step, y!) === 'inside' &&
      sideOf(ring, x!, y! + step) === 'inside',
  );
}

/**
 * A place strictly inside a closed footprint: the mean of its corners. An
 * angled footprint can leave that outside, on the ground of a neighbour. Then
 * it is the middle of the widest stretch on the same latitude. Where that
 * meets a side or a corner, the latitudes halfway between two neighbouring
 * corner latitudes meet none, and the widest stretch of them all counts.
 */
function insideOf(ring: Ring): Position | undefined {
  const corners = ring.slice(1);
  const mean = [0, 1].map(
    (axis) =>
      corners.reduce((sum, corner) => sum + corner[axis]!, 0) / corners.length,
  );
  const latitudes = [...new Set(corners.map((corner) => corner[1]!))].sort(
    (a, b) => a - b,
  );
  const bands = latitudes
    .slice(1)
    .map((north, index) => widestAt(ring, (latitudes[index]! + north) / 2))
    .sort((a, b) => b.width - a.width);
  return [
    mean,
    widestAt(ring, mean[1]!).place,
    ...bands.map(({ place }) => place),
  ].find((place) => clearlyInside(ring, place));
}

/** A tall building hides the ground behind it: its own place answers. */
function placeOf({ object, coordinate }: Press): Position | undefined {
  return object?.ring?.length
    ? (insideOf(object.ring) ?? coordinate)
    : coordinate;
}

/** The shape for a press that names no feature of an open layer itself. */
export function pressedShape(
  press: Press,
  layers: readonly Layer[],
): string | null {
  const { object } = press;
  if (object?.featureId ?? object?.properties?.featureId) return null;
  const place = placeOf(press);
  return place ? shapeAt(layers, place) : null;
}
