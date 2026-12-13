/**
 * Hand-written area client.
 * Shapes route: docs/08_BACKEND.md row `POST /api/areas/shapes`.
 * make_area: docs/08_BACKEND.md section "make_area" and the tool route row.
 * The shapes route is called against a stand-in. This module builds no route.
 */

export interface ShapeGeometryBody {
  geometry: {
    type: 'Polygon';
    coordinates: readonly [readonly (readonly [number, number])[]];
  };
}

/** Flat, matching make_area `_PIN_KEYS`: latitude, longitude, mode, cutoff. */
export interface PinBody {
  latitude: number;
  longitude: number;
  mode: string;
  cutoff: number;
}

export interface ShapeIdBody {
  shape_id: string;
}

export const SHAPES_PATH = '/api/areas/shapes';
export const MAKE_AREA_PATH = '/api/tools/make_area';

export type AreaOutline =
  | {
      type: 'Polygon';
      coordinates: readonly (readonly (readonly [number, number])[])[];
    }
  | {
      type: 'Circle';
      coordinates: readonly [number, number];
      radius_m: number;
    };

/** Identifier lists by partition key. The client never counts them. */
export type UnitLists = Readonly<Record<string, readonly string[]>>;
export type PublicPointIds = Readonly<Record<string, readonly string[]>>;

export interface AreaPayload {
  area_id: string;
  outline: AreaOutline;
  /** Server-owned exact-shape membership. Null means the snapshot is unavailable. */
  point_feature_ids: PublicPointIds | null;
  units: UnitLists;
  /** Opaque. This task never renders it (FE-109). */
  snap_report: unknown;
  record: {
    anchor_cell: string | null;
    traffic: string;
    shape: string;
  };
}

export type AreaStatus = 'OK' | 'SUPPRESSED' | 'OUT_OF_SCOPE' | 'NO_DATA';

export interface MakeAreaEnvelope {
  tool: 'make_area';
  status: AreaStatus;
  call_id: string;
  engine: 'embedded' | 'postgres';
  blocks: readonly unknown[];
  facts: readonly unknown[];
  caveat_keys: readonly string[];
  release_id: string;
  payload: AreaPayload | null;
}

export type AreaAnswer =
  | { kind: 'envelope'; envelope: MakeAreaEnvelope }
  | { kind: 'refused'; httpStatus: number; code: string };

export type FetchLike = (
  input: string,
  init: {
    method: string;
    headers: { 'content-type': string };
    body: string;
  },
) => Promise<{
  status: number;
  json: () => Promise<unknown>;
}>;

/** Same-origin fetch. Callers outside `src/api` never name fetch. */
export function createSameOriginFetch(): FetchLike {
  return (input, init) => fetch(input, init);
}

export async function postShape(
  body: ShapeGeometryBody,
  fetchImpl: FetchLike,
): Promise<{ ok: true; shapeId: string } | { ok: false; status: number }> {
  const response = await fetchImpl(SHAPES_PATH, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (response.status !== 201) return { ok: false, status: response.status };
  const payload = (await response.json()) as { shape_id?: unknown };
  if (typeof payload.shape_id !== 'string') return { ok: false, status: 201 };
  return { ok: true, shapeId: payload.shape_id };
}

export async function postMakeArea(
  body: PinBody | ShapeIdBody,
  fetchImpl: FetchLike,
): Promise<AreaAnswer> {
  const response = await fetchImpl(MAKE_AREA_PATH, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify(body),
  });
  const payload = await response.json();
  return readEnvelope(payload, response.status);
}

export function readEnvelope(value: unknown, httpStatus = 200): AreaAnswer {
  const malformed: AreaAnswer = {
    kind: 'refused',
    httpStatus,
    code: 'malformed',
  };
  if (!isRecord(value)) return malformed;
  if (
    isRecord(value.error) &&
    Object.keys(value).length === 1 &&
    Object.keys(value.error).sort().join(',') === 'code,error_id,message_key' &&
    typeof value.error.code === 'string' &&
    typeof value.error.error_id === 'string' &&
    typeof value.error.message_key === 'string'
  ) {
    return { kind: 'refused', httpStatus, code: value.error.code };
  }
  if (
    httpStatus !== 200 ||
    Object.keys(value).sort().join(',') !==
      'blocks,call_id,caveat_keys,engine,facts,payload,release_id,status,tool'
  )
    return malformed;
  if (
    value.tool !== 'make_area' ||
    typeof value.call_id !== 'string' ||
    typeof value.release_id !== 'string' ||
    (value.engine !== 'embedded' && value.engine !== 'postgres') ||
    !Array.isArray(value.blocks) ||
    !Array.isArray(value.facts) ||
    !Array.isArray(value.caveat_keys) ||
    value.caveat_keys.some((k) => typeof k !== 'string') ||
    !readStatus(value.status)
  )
    return malformed;
  const payload = value.status === 'OK' ? readPayload(value.payload) : null;
  if (value.status === 'OK' && !payload) return malformed;
  if (value.status !== 'OK' && value.payload !== null) return malformed;
  return {
    kind: 'envelope',
    envelope: {
      tool: 'make_area',
      call_id: value.call_id,
      engine: value.engine,
      release_id: value.release_id,
      status: value.status as AreaStatus,
      blocks: value.blocks,
      facts: value.facts,
      caveat_keys: value.caveat_keys,
      payload,
    },
  };
}

/** A null anchor_cell stays OK. It is not a refusal. */
export function nullAnchorIsOk(answer: AreaAnswer): boolean {
  if (answer.kind !== 'envelope') return false;
  const envelope = answer.envelope;
  if (envelope.status !== 'OK' || envelope.payload === null) return false;
  return envelope.payload.record.anchor_cell === null;
}

function readStatus(value: unknown): value is AreaStatus {
  return (
    value === 'OK' ||
    value === 'SUPPRESSED' ||
    value === 'OUT_OF_SCOPE' ||
    value === 'NO_DATA'
  );
}

function readPayload(value: unknown): AreaPayload | null {
  if (!isRecord(value)) return null;
  const outline = readOutline(value.outline);
  const areaId = typeof value.area_id === 'string' ? value.area_id : '';
  if (!outline || areaId === '') return null;
  const record = isRecord(value.record) ? value.record : {};
  const anchor = record.anchor_cell;
  return {
    area_id: areaId,
    outline,
    point_feature_ids: readPublicPointIds(value.point_feature_ids),
    units: readUnits(value.units),
    snap_report: value.snap_report ?? null,
    record: {
      anchor_cell: typeof anchor === 'string' ? anchor : null,
      traffic: typeof record.traffic === 'string' ? record.traffic : '',
      shape: typeof record.shape === 'string' ? record.shape : '',
    },
  };
}

function readOutline(value: unknown): AreaOutline | null {
  if (!isRecord(value)) return null;
  if (value.type === 'Polygon') {
    const coordinates = readPolygonCoordinates(value.coordinates);
    return coordinates ? { type: 'Polygon', coordinates } : null;
  }
  if (
    value.type === 'Circle' &&
    Array.isArray(value.coordinates) &&
    typeof value.radius_m === 'number'
  ) {
    const pair = value.coordinates;
    const lon = pair[0];
    const lat = pair[1];
    if (typeof lon !== 'number' || typeof lat !== 'number') return null;
    return {
      type: 'Circle',
      coordinates: [lon, lat],
      radius_m: value.radius_m,
    };
  }
  return null;
}

function readPolygonCoordinates(
  value: unknown,
): Extract<AreaOutline, { type: 'Polygon' }>['coordinates'] | null {
  if (!Array.isArray(value) || value.length === 0) return null;
  if (!value.every(isClosedRing)) return null;
  return value as Extract<AreaOutline, { type: 'Polygon' }>['coordinates'];
}

function isClosedRing(value: unknown): boolean {
  if (!Array.isArray(value) || value.length < 4) return false;
  if (!value.every(isPosition)) return false;
  const first = value[0] as readonly [number, number];
  const last = value[value.length - 1] as readonly [number, number];
  return first[0] === last[0] && first[1] === last[1];
}

function isPosition(value: unknown): value is readonly [number, number] {
  return (
    Array.isArray(value) &&
    value.length === 2 &&
    typeof value[0] === 'number' &&
    Number.isFinite(value[0]) &&
    typeof value[1] === 'number' &&
    Number.isFinite(value[1])
  );
}

function readUnits(value: unknown): UnitLists {
  if (!isRecord(value)) return {};
  const units: Record<string, readonly string[]> = {};
  for (const [key, list] of Object.entries(value)) {
    if (!Array.isArray(list)) continue;
    const ids: string[] = [];
    for (const item of list) {
      if (typeof item === 'string') ids.push(item);
    }
    units[key] = ids;
  }
  return units;
}

function readPublicPointIds(value: unknown): PublicPointIds | null {
  if (!isRecord(value)) return null;
  const memberships: Record<string, readonly string[]> = {};
  for (const [key, ids] of Object.entries(value)) {
    if (!Array.isArray(ids) || !ids.every((id) => typeof id === 'string'))
      return null;
    memberships[key] = ids;
  }
  return memberships;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}
