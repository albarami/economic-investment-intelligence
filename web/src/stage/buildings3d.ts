/**
 * All of Qatar in 3D: each building extruded to its own height only, and the
 * clock's shadows for the buildings in view that have a height, under a cap
 * (FE-50, FE-52, FE-143; decision 0048 items 1 to 4). The heights come only
 * from the fixed read `GET /api/building-heights` of the S2-T20 asset.
 */
import type { Layer, PickingInfo } from '@deck.gl/core';
import { SolidPolygonLayer } from '@deck.gl/layers';

import { closed, FACT_KEYS, sourceFields, text } from '../api/release';
import { isRecord } from '../guards';
import { createHeightRegistry, type FactRegistry } from '../facts/registry';
import type {
  Fact,
  FactBinding,
  HeightSourceRow,
  LineageRow,
} from '../facts/types';
import { buildingColor } from './layers/ramp';
import {
  calendarAccepted,
  landingPageAccepted,
  type HeightCredit,
} from './map-credits';

export const HEIGHT_SOURCES = [
  'recorded',
  'floor_count',
  '3dglobfp',
  'wsf3d',
  'none',
] as const;
export type HeightSource = (typeof HEIGHT_SOURCES)[number];
export const FALLBACK_SOURCES = ['floor_count', '3dglobfp', 'wsf3d'] as const;
export type FallbackSource = (typeof FALLBACK_SOURCES)[number];

/** One building of the S2-T20 heights asset, as the API's read returns it. */
export interface BuildingRow {
  building_key: string;
  footprint: [number, number][][];
  /** The written height's own decimal text in metres, or null for none. */
  height_m: string | null;
  height_source: HeightSource;
}

/** Each statistic slot's fact field, metric key and unit (C47, MTH-125). */
export const FALLBACK_SLOTS = [
  ['pairs_fact_id', 'building_height_pairs', 'count'],
  ['mean_signed_fact_id', 'building_height_mean_signed_error', 'metres'],
  ['mean_abs_fact_id', 'building_height_mean_abs_error', 'metres'],
  ['median_abs_fact_id', 'building_height_median_abs_error', 'metres'],
] as const;
export type FallbackSlot = (typeof FALLBACK_SLOTS)[number][0];
export const HEIGHTS_TABLE = 'asset_heights';
export const HEIGHTS_METHOD = 'MTH-125';

/** Fact ids of one fallback's measured error, or its no-pairs reason. */
export type FallbackError =
  | ({ source: FallbackSource } & Record<FallbackSlot, string>)
  | { source: FallbackSource; reason: 'no_pairs' };

/** A read accepted whole: its slots are bound to facts of its own chain. */
export interface BuildingHeightsRead {
  buildings: BuildingRow[];
  fallback_errors: FallbackError[];
  registry: FactRegistry;
  /** The read's own Public source rows; the map credits read their dates. */
  sources: HeightSourceRow[];
  /** Record-level footprint datasets with a kept footprint (PUB-110). */
  footprint_datasets: string[];
  height_credits: HeightCredit[];
}

export type HeightsRefusal =
  | 'heights_shape'
  | 'height_source_unknown'
  | 'height_source_mismatch'
  | 'height_not_positive'
  | 'duplicate_building_key'
  | 'fallback_error_shape'
  | 'fallback_reason_unknown'
  | 'heights_chain'
  | 'footprint_datasets_shape'
  | 'height_credits_shape'
  | 'fallback_fact_binding';

export type HeightsRead =
  | { ok: true; read: BuildingHeightsRead }
  | { ok: false; reason: HeightsRefusal };

const HEIGHT_TEXT = /^\d+(\.\d{1,2})?$/;
const READ_KEYS = [
  'buildings',
  'facts',
  'fallback_errors',
  'lineage',
  'release_id',
  'sources',
  'footprint_datasets',
  'height_credits',
] as const;
const LINEAGE_KEYS = [
  'lineageId',
  'releaseId',
  'tableName',
  'method',
  'methodVersion',
  'sourceIds',
  'inputClasses',
] as const;

class Refused extends Error {
  constructor(readonly reason: HeightsRefusal) {
    super(reason);
  }
}

function ring(value: unknown): value is [number, number][] {
  return (
    Array.isArray(value) &&
    value.length >= 3 &&
    value.every(
      (point) =>
        Array.isArray(point) &&
        point.length === 2 &&
        point.every(
          (part) => typeof part === 'number' && Number.isFinite(part),
        ),
    )
  );
}

function footprint(value: unknown): value is [number, number][][] {
  return Array.isArray(value) && value.length > 0 && value.every(ring);
}

/** Decimal text of metres that the renderer holds as positive and finite. */
function usableHeight(height: unknown): boolean {
  if (typeof height !== 'string' || !HEIGHT_TEXT.test(height)) return false;
  const metres = Number(height);
  return Number.isFinite(metres) && metres > 0;
}

function rowRefusal(row: unknown): HeightsRefusal | null {
  if (!isRecord(row)) return 'heights_shape';
  const key = row.building_key;
  if (typeof key !== 'string' || key === '' || !footprint(row.footprint))
    return 'heights_shape';
  const source = row.height_source;
  if (!HEIGHT_SOURCES.includes(source as HeightSource))
    return 'height_source_unknown';
  const height = row.height_m;
  if ((source === 'none') !== (height === null))
    return 'height_source_mismatch';
  if (height !== null && !usableHeight(height)) return 'height_not_positive';
  return null;
}

function sameKeys(entry: Record<string, unknown>, keys: readonly string[]) {
  return (
    Object.keys(entry).length === keys.length &&
    keys.every((key) => Object.hasOwn(entry, key))
  );
}

/** Exactly the no-pairs variant or exactly the statistics variant. */
function entryRefusal(entry: unknown): HeightsRefusal | null {
  if (!isRecord(entry)) return 'fallback_error_shape';
  if (Object.hasOwn(entry, 'reason')) {
    if (!sameKeys(entry, ['source', 'reason'])) return 'fallback_error_shape';
    return entry.reason === 'no_pairs' ? null : 'fallback_reason_unknown';
  }
  const slots = FALLBACK_SLOTS.map(([field]) => field);
  if (!sameKeys(entry, ['source', ...slots])) return 'fallback_error_shape';
  return slots.every((field) => typeof entry[field] === 'string')
    ? null
    : 'fallback_error_shape';
}

function errorsRefusal(errors: unknown[]): HeightsRefusal | null {
  const seen = errors.map((entry) => (isRecord(entry) ? entry.source : null));
  const complete =
    errors.length === FALLBACK_SOURCES.length &&
    FALLBACK_SOURCES.every((source) => seen.includes(source));
  if (!complete) return 'fallback_error_shape';
  for (const entry of errors) {
    const reason = entryRefusal(entry);
    if (reason) return reason;
  }
  return null;
}

function factBinding(value: unknown): FactBinding {
  const item = closed(value, ['fact', 'binding']);
  const fact = closed(item.fact, FACT_KEYS) as unknown as Fact;
  const binding = closed(item.binding, ['metricKey', 'qualifiers']);
  const qualifiers = closed(binding.qualifiers, ['height_source']);
  return {
    fact,
    metricKey: text(binding.metricKey),
    presentation: 'ordinary',
    qualifiers: { height_source: text(qualifiers.height_source) },
  };
}

function lineageRow(value: unknown, releaseId: string): LineageRow {
  const row = closed(value, LINEAGE_KEYS);
  if (
    row.releaseId !== releaseId ||
    !Array.isArray(row.sourceIds) ||
    JSON.stringify(row.inputClasses) !== JSON.stringify(['public'])
  )
    throw new Error('chain_refused');
  return {
    lineageId: text(row.lineageId),
    releaseId,
    tableName: text(row.tableName),
    method: text(row.method),
    methodVersion: text(row.methodVersion),
    sourceIds: row.sourceIds.map(text),
    inputClasses: ['public'],
  };
}

function heightSourceRow(value: unknown): HeightSourceRow {
  const source = sourceFields(value);
  if (
    source.sourceId.startsWith('landmark_heights/') &&
    source.termsWords === null &&
    source.termsReadOn === null
  )
    return { ...source, termsWords: null, termsReadOn: null };
  const termsReadOn = text(source.termsReadOn);
  if (
    termsReadOn !== 'pending' &&
    !calendarAccepted(termsReadOn, 'calendar_date')
  )
    throw new Error('chain_refused');
  return { ...source, termsWords: text(source.termsWords), termsReadOn };
}

/** The read's own chain as a registry; a malformed part refuses it. */
function chainRegistry(value: Record<string, unknown>) {
  try {
    const releaseId = text(value.release_id);
    if (!Array.isArray(value.facts) || !Array.isArray(value.sources))
      throw new Error('chain_refused');
    const facts = value.facts.map(factBinding);
    const lineage = lineageRow(value.lineage, releaseId);
    const sources = value.sources.map(heightSourceRow);
    const registry = createHeightRegistry({
      facts,
      releases: [{ releaseId }],
      tables: [{ releaseId, tableName: lineage.tableName }],
      lineages: [lineage],
      sources,
    });
    return { releaseId, facts, registry, sources };
  } catch {
    throw new Refused('heights_chain');
  }
}

function slotBound(
  chain: ReturnType<typeof chainRegistry>,
  id: string,
  source: FallbackSource,
  metric: string,
  unit: string,
): boolean {
  const binding = chain.facts.find((item) => item.fact.fact_id === id);
  if (!binding) return false;
  const { fact } = binding;
  const resolved = chain.registry.resolve(id);
  return (
    binding.metricKey === metric &&
    binding.qualifiers?.height_source === source &&
    fact.unit === unit &&
    typeof fact.value === 'number' &&
    Number.isFinite(fact.value) &&
    (unit !== 'count' || Number.isInteger(fact.value)) &&
    fact.release_id === chain.releaseId &&
    resolved.status === 'ready' &&
    resolved.display === 'value' &&
    resolved.lineage.tableName === HEIGHTS_TABLE &&
    resolved.lineage.method === HEIGHTS_METHOD
  );
}

/** Every slot names its own statistic of its own fallback; no fact is spare. */
function bindingRefusal(
  errors: readonly FallbackError[],
  chain: ReturnType<typeof chainRegistry>,
): HeightsRefusal | null {
  const used: string[] = [];
  for (const entry of errors) {
    if ('reason' in entry) continue;
    for (const [field, metric, unit] of FALLBACK_SLOTS) {
      const id = entry[field];
      if (
        used.includes(id) ||
        !slotBound(chain, id, entry.source, metric, unit)
      )
        return 'fallback_fact_binding';
      used.push(id);
    }
  }
  return used.length === chain.facts.length ? null : 'fallback_fact_binding';
}

function readHeightCredits(value: unknown): HeightCredit[] {
  if (!Array.isArray(value) || value.length > 1)
    throw new Refused('height_credits_shape');
  if (value.length === 0) return [];
  const entry: unknown = value[0];
  if (
    !isRecord(entry) ||
    !sameKeys(entry, ['source', 'edition_year', 'landing_page']) ||
    entry.source !== 'wsf3d' ||
    typeof entry.edition_year !== 'string' ||
    !calendarAccepted(entry.edition_year, 'calendar_year') ||
    !landingPageAccepted(entry.landing_page)
  )
    throw new Refused('height_credits_shape');
  return [
    {
      source: entry.source,
      edition_year: entry.edition_year,
      landing_page: entry.landing_page,
    },
  ];
}

function readOrRefuse(value: unknown): BuildingHeightsRead {
  if (
    !isRecord(value) ||
    !sameKeys(value, READ_KEYS) ||
    !Array.isArray(value.buildings) ||
    !Array.isArray(value.fallback_errors)
  )
    throw new Refused('heights_shape');
  const keys = new Set<string>();
  for (const row of value.buildings) {
    const reason = rowRefusal(row);
    if (reason) throw new Refused(reason);
    const key = (row as BuildingRow).building_key;
    if (keys.has(key)) throw new Refused('duplicate_building_key');
    keys.add(key);
  }
  const reason = errorsRefusal(value.fallback_errors);
  if (reason) throw new Refused(reason);
  const errors = value.fallback_errors as FallbackError[];
  const datasets = value.footprint_datasets;
  // The product read refuses an inventory with no counted dataset, so an
  // empty list is a malformed read here too (PUB-110, decision 0077).
  if (
    !Array.isArray(datasets) ||
    datasets.length === 0 ||
    datasets.some((name) => typeof name !== 'string' || name.trim() === '') ||
    new Set(datasets).size !== datasets.length
  )
    throw new Refused('footprint_datasets_shape');
  const chain = chainRegistry(value);
  const unbound = bindingRefusal(errors, chain);
  if (unbound) throw new Refused(unbound);
  return {
    buildings: value.buildings as BuildingRow[],
    fallback_errors: errors,
    registry: chain.registry,
    sources: chain.sources,
    footprint_datasets: [...(datasets as string[])],
    height_credits: readHeightCredits(value.height_credits),
  };
}

/** Accepts the read of the heights asset only whole; refuses with one reason. */
export function readBuildingHeights(value: unknown): HeightsRead {
  try {
    return { ok: true, read: readOrRefuse(value) };
  } catch (error) {
    if (error instanceof Refused) return { ok: false, reason: error.reason };
    throw error;
  }
}

/** The building's own height in metres, or null; never any other value. */
export function ownHeight(row: BuildingRow): number | null {
  if (row.height_m === null) return null;
  const metres = Number(row.height_m);
  return Number.isFinite(metres) && metres > 0 ? metres : null;
}

export interface ShadowView {
  /** Longitude and latitude of the view centre, degrees. */
  centre: [number, number];
  /** West, south, east and north edges of the view, degrees. */
  bounds: [number, number, number, number];
  /** Zoom of the view; a map that reports none has its buildings raised. */
  zoom?: number;
}

/** DES-57: buildings are raised from this zoom on and stay flat below it. */
export const RAISED_FROM_ZOOM = 14;

export function raisedAt(view: ShadowView): boolean {
  return view.zoom === undefined || view.zoom >= RAISED_FROM_ZOOM;
}

export interface ShadowSelection {
  casting: BuildingRow[];
  limited: boolean;
  shadowsOff?: boolean;
}

type Point = readonly [number, number];

/** Even-odd test; a closed ring's repeated vertex adds a zero-length edge. */
function insideRing(point: Point, ring: readonly Point[]): boolean {
  const [x, y] = point;
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i, i += 1) {
    const [xi, yi] = ring[i] as Point;
    const [xj, yj] = ring[j] as Point;
    if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi)
      inside = !inside;
  }
  return inside;
}

function cross(o: Point, a: Point, b: Point): number {
  return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
}

function onSegment(p: Point, a: Point, b: Point): boolean {
  return (
    Math.min(a[0], b[0]) <= p[0] &&
    p[0] <= Math.max(a[0], b[0]) &&
    Math.min(a[1], b[1]) <= p[1] &&
    p[1] <= Math.max(a[1], b[1])
  );
}

/** Two closed segments meet, touching included. */
function segmentsMeet(a: Point, b: Point, c: Point, d: Point): boolean {
  const d1 = cross(c, d, a);
  const d2 = cross(c, d, b);
  const d3 = cross(a, b, c);
  const d4 = cross(a, b, d);
  if (
    ((d1 > 0 && d2 < 0) || (d1 < 0 && d2 > 0)) &&
    ((d3 > 0 && d4 < 0) || (d3 < 0 && d4 > 0))
  )
    return true;
  return (
    (d1 === 0 && onSegment(a, c, d)) ||
    (d2 === 0 && onSegment(b, c, d)) ||
    (d3 === 0 && onSegment(c, a, b)) ||
    (d4 === 0 && onSegment(d, a, b))
  );
}

function edges(ring: readonly Point[]): [Point, Point][] {
  return ring.map((point, i) => [point, ring[(i + 1) % ring.length] as Point]);
}

/** A footprint is in view when any part of it meets the view rectangle. */
function ringInView(
  ring: readonly Point[],
  bounds: ShadowView['bounds'],
): boolean {
  const [west, south, east, north] = bounds;
  const corners: Point[] = [
    [west, south],
    [east, south],
    [east, north],
    [west, north],
  ];
  if (ring.some(([x, y]) => x >= west && x <= east && y >= south && y <= north))
    return true;
  if (corners.some((corner) => insideRing(corner, ring))) return true;
  const sides = edges(corners);
  return edges(ring).some(([a, b]) =>
    sides.some(([c, d]) => segmentsMeet(a, b, c, d)),
  );
}

function segmentDistance(p: Point, a: Point, b: Point): number {
  const dx = b[0] - a[0];
  const dy = b[1] - a[1];
  const length = dx * dx + dy * dy;
  const t =
    length === 0
      ? 0
      : Math.max(
          0,
          Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length),
        );
  return (p[0] - a[0] - t * dx) ** 2 + (p[1] - a[1] - t * dy) ** 2;
}

/**
 * The reference point of a footprint is its point nearest the view centre:
 * squared distance zero when the centre lies inside it. Longitude is scaled
 * by cos(latitude) so both axes are comparable; the value orders only.
 */
function ringDistance(ring: readonly Point[], centre: Point): number {
  const shrink = Math.cos((centre[1] * Math.PI) / 180);
  const scaled = (point: Point): Point => [point[0] * shrink, point[1]];
  const origin = scaled(centre);
  const shape = ring.map(scaled);
  if (insideRing(origin, shape)) return 0;
  return Math.min(
    ...edges(shape).map(([a, b]) => segmentDistance(origin, a, b)),
  );
}

export function footprintInView(
  rings: readonly (readonly Point[])[],
  bounds: ShadowView['bounds'],
): boolean {
  return rings.some((ring) => ringInView(ring, bounds));
}

export function footprintDistance(
  rings: readonly (readonly Point[])[],
  centre: Point,
): number {
  return rings.reduce(
    (distance, ring) => Math.min(distance, ringDistance(ring, centre)),
    Infinity,
  );
}

function checkCap(cap: number): void {
  if (!Number.isInteger(cap) || cap < 1) throw new Error('shadow_cap_invalid');
}

function checkView(view: ShadowView): void {
  const [west, south, east, north] = view.bounds;
  const numbers = [...view.centre, ...view.bounds];
  if (!numbers.every(Number.isFinite) || west > east || south > north)
    throw new Error('shadow_view_invalid');
}

/**
 * The buildings in view with a height; over the cap, the nearest to the view
 * centre keep their shadows (ties by building key) and the view is limited.
 */
export function shadowSelection(
  rows: readonly BuildingRow[],
  view: ShadowView,
  cap: number,
): ShadowSelection {
  checkCap(cap);
  checkView(view);
  const ranked = rows.flatMap((row) => {
    if (ownHeight(row) === null) return [];
    if (!footprintInView(row.footprint, view.bounds)) return [];
    return [{ row, distance: footprintDistance(row.footprint, view.centre) }];
  });
  ranked.sort(
    (a, b) =>
      a.distance - b.distance ||
      (a.row.building_key < b.row.building_key ? -1 : 1),
  );
  return {
    casting: ranked.slice(0, cap).map((item) => item.row),
    limited: ranked.length > cap,
  };
}

/** Ground behind one unit of height at the widest pitch of the map, 60 degrees. */
const REACH_PER_HEIGHT = Math.tan(Math.PI / 3);
const METRES_PER_DEGREE = 111_320;

/**
 * The buildings with a height that the view shows: a footprint inside its
 * bounds, or a top that a tilted view sees from beyond its edge. The bounds
 * grow by each building's own reach, so no building is missing at an edge
 * and no other is raised. Nothing here is a displayed number.
 */
export function buildingsInView(
  rows: readonly BuildingRow[],
  view: ShadowView,
): BuildingRow[] {
  checkView(view);
  const [west, south, east, north] = view.bounds;
  const shrink = Math.max(Math.cos((view.centre[1] * Math.PI) / 180), 0.01);
  return rows.filter((row) => {
    const height = ownHeight(row);
    if (height === null) return false;
    const reach = (height * REACH_PER_HEIGHT) / METRES_PER_DEGREE;
    const wide = reach / shrink;
    return footprintInView(row.footprint, [
      west - wide,
      south - reach,
      east + wide,
      north + reach,
    ]);
  });
}

/** Three quarters of the colour in the even light, no shine (decision 0225). */
const BUILDING_MATERIAL = {
  ambient: 0.75,
  diffuse: 0.45,
  shininess: 1,
  specularColor: [0, 0, 0] as [number, number, number],
};
/** DES-57: the fill of a building over the map; `basemap.ts` holds the same. */
const BUILDING_OPACITY = 0.9;

function ownElevation(row: BuildingRow): number {
  const height = ownHeight(row);
  if (height === null) throw new Error('extrusion_not_own_height');
  return height;
}

/** One rendered polygon part, retaining the building selected by a pick. */
export interface BuildingPart {
  row: BuildingRow;
  ring: [number, number][];
}

function buildingLayer(
  id: string,
  data: BuildingRow[],
  shadowEnabled: boolean,
  onPick?: (row: BuildingRow) => void,
): Layer {
  return new SolidPolygonLayer<BuildingPart>({
    id,
    data: data.flatMap((row) => row.footprint.map((ring) => ({ row, ring }))),
    extruded: true,
    elevationScale: 1,
    getPolygon: (part) => part.ring,
    getElevation: (part) => ownElevation(part.row),
    getFillColor: buildingColor(),
    opacity: BUILDING_OPACITY,
    material: BUILDING_MATERIAL,
    pickable: true,
    // The building answers with its own height and source and leaves the
    // press unhandled: the layer open below it answers for the same point.
    onClick: (info: PickingInfo<BuildingPart>) => {
      if (info.object) onPick?.(info.object.row);
      return false;
    },
    // deck.gl's shadow pass draws every layer whose shadowEnabled is not false.
    ...({ shadowEnabled } as object),
  });
}

/**
 * ASSUMPTION: a provisional building cap until the owner's native trace
 * exists. capFromTrace replaces this value from that trace (decision 0048
 * item 2). The value is unchanged here and is never a displayed number.
 */
export const PROVISIONAL_BUILDING_CAP = 2000;
export const NO_SHADOWS: ShadowSelection = { casting: [], limited: false };

export const BUILDINGS_LAYER = 'buildings:heights';
export const SHADOWS_LAYER = 'buildings:shadows';
const BUILDING_LAYER_IDS: readonly string[] = [BUILDINGS_LAYER, SHADOWS_LAYER];

/** Heightless buildings stay flat on the basemap and are never extruded. */
export function buildingLayers(
  rows: readonly BuildingRow[],
  selection: ShadowSelection,
  onPick?: (row: BuildingRow) => void,
): Layer[] {
  const casting = new Set(selection.casting);
  const rest = rows.filter(
    (row) => ownHeight(row) !== null && !casting.has(row),
  );
  return [
    buildingLayer(BUILDINGS_LAYER, rest, false, onPick),
    buildingLayer(SHADOWS_LAYER, [...selection.casting], true, onPick),
  ];
}

function checkLayer(layer: Layer, seen: Set<string>): void {
  if (!BUILDING_LAYER_IDS.includes(layer.id) || seen.has(layer.id))
    throw new Error('building_layer_unexpected');
  if (!(layer instanceof SolidPolygonLayer))
    throw new Error('building_layer_type');
  seen.add(layer.id);
}

/** Refuses a building layer that breaks FE-50 or decision 0048 items 1 and 2. */
export function verifyBuildingLayers(layers: readonly Layer[], cap: number) {
  checkCap(cap);
  const seen = new Set<string>();
  const shadows = new Set<BuildingRow>();
  for (const layer of layers) {
    checkLayer(layer, seen);
    const props = layer.props as unknown as {
      data: BuildingPart[];
      elevationScale: number;
      getElevation: (part: BuildingPart) => number;
      shadowEnabled?: boolean;
    };
    const casts = props.shadowEnabled !== false;
    for (const part of props.data) {
      const { row } = part;
      if (casts && ownHeight(row) === null)
        throw new Error('shadow_without_height');
      let elevation: number | null;
      try {
        elevation = props.getElevation(part) * props.elevationScale;
      } catch {
        elevation = null;
      }
      if (ownHeight(row) === null || elevation !== ownHeight(row))
        throw new Error('extrusion_not_own_height');
    }
    if (casts) for (const part of props.data) shadows.add(part.row);
  }
  if (shadows.size > cap) throw new Error('shadow_over_cap');
}

/** Refuses a legend that omits the words decision 0048 items 2 and 4 require. */
export function verifyBuildingWords(
  root: ParentNode,
  selection: ShadowSelection,
) {
  const words = (name: string) =>
    (root.querySelector(`[data-words="${name}"]`)?.textContent ?? '') !== '';
  if (!words('heights-estimates')) throw new Error('heights_words_missing');
  if (selection.shadowsOff && !words('shadow-off'))
    throw new Error('shadow_off_words_missing');
  if (selection.casting.length > 0 && !words('shadow-estimated'))
    throw new Error('estimated_heights_words_missing');
  if (selection.limited && !words('shadow-limited'))
    throw new Error('shadow_limit_words_missing');
}
