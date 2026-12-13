/**
 * Synthetic extruded buildings with shadows on, measured on the spike's
 * invented extent. The inventory count is a run-time input. There is no default.
 */
import { LightingEffect, _SunLight as SunLight } from '@deck.gl/core';
import { SolidPolygonLayer } from '@deck.gl/layers';
import {
  BUILDINGS_LAYER_SET,
  BUILDINGS_TRACE_VERSION,
  PERFORMANCE_CONTRACT,
  PERFORMANCE_PROVENANCE,
  ladderFromInventory,
  type BuildingStepTrace,
} from '../../src/stage/frame-budget.ts';
import { profileDuration, ROAD_EXTENT, SCENE_CENTER, SEED } from './config.mjs';
import { recordOrbit } from './recorder.ts';

export { BUILDINGS_LAYER_SET, BUILDINGS_TRACE_VERSION };

const INVENTORY_QUERY = 'inventory';
/** Shadows stay on for this set. The plant that clears this flag fails the contract test. */
const BUILDING_SHADOWS_ON = true;
/** {m} Invented extrusion. Not a height of any place. */
const SYNTHETIC_EXTRUSION_M = 12;
/** {ms} Invented sun timestamp for the spike light. Not a measurement. */
const SYNTHETIC_SUN_TIMESTAMP_MS = 1_700_000_000_000;
const FILL: [number, number, number, number] = [32, 96, 112, 230];

type Footprint = { ring: [number, number][] };

export type BuildingsDraw = {
  layers: SolidPolygonLayer<Footprint>[];
  effects: LightingEffect[];
  shadowsOn: boolean;
};

export type BuildingsTrace = {
  contract: string;
  version: number;
  provenance: string;
  seed: number;
  layerSet: string;
  profile: string;
  codeCommit: string;
  lockSha256: string;
  userAgent: string;
  webglRenderer: string;
  inventoryCount: number;
  steps: BuildingStepTrace[];
};

type Read =
  | { ok: true; count: number }
  | {
      ok: false;
      reason: 'inventory_count_required' | 'inventory_count_invalid';
    };

type FrameRequest = (callback: (now: number) => void) => number;

export function readInventoryCount(params: URLSearchParams): Read {
  const values = params.getAll(INVENTORY_QUERY);
  if (values.length === 0)
    return { ok: false, reason: 'inventory_count_required' };
  if (values.length !== 1)
    return { ok: false, reason: 'inventory_count_invalid' };
  const token = values[0] ?? '';
  if (token === '') return { ok: false, reason: 'inventory_count_required' };
  if (!/^[1-9][0-9]*$/.test(token))
    return { ok: false, reason: 'inventory_count_invalid' };
  const count = Number(token);
  if (!Number.isSafeInteger(count))
    return { ok: false, reason: 'inventory_count_invalid' };
  return { ok: true, count };
}

function square(lng: number, lat: number, half: number): [number, number][] {
  return [
    [lng - half, lat - half],
    [lng + half, lat - half],
    [lng + half, lat + half],
    [lng - half, lat + half],
  ];
}

function syntheticFootprints(count: number): Footprint[] {
  const columns = Math.ceil(Math.sqrt(count));
  const rows = Math.ceil(count / columns);
  const span = (ROAD_EXTENT * 2) / (Math.max(columns, rows) + 1);
  const half = span / 4;
  const footprints: Footprint[] = [];
  for (let index = 0; index < count; index += 1) {
    const column = index % columns;
    const row = Math.floor(index / columns);
    const lng = SCENE_CENTER[0] - ROAD_EXTENT + (column + 1) * span;
    const lat = SCENE_CENTER[1] - ROAD_EXTENT + (row + 1) * span;
    footprints.push({ ring: square(lng, lat, half) });
  }
  return footprints;
}

export function drawBuildingsStep(buildingCount: number): BuildingsDraw {
  if (!Number.isSafeInteger(buildingCount) || buildingCount < 1) {
    throw new Error('inventory_count_invalid');
  }
  const layer = new SolidPolygonLayer<Footprint>({
    id: BUILDINGS_LAYER_SET,
    data: syntheticFootprints(buildingCount),
    extruded: true,
    elevationScale: 1,
    getPolygon: (row) => row.ring,
    getElevation: () => SYNTHETIC_EXTRUSION_M,
    getFillColor: FILL,
    ...({ shadowEnabled: BUILDING_SHADOWS_ON } as object),
  });
  // Same sun the stage passes to LightingEffect: a timestamp and experimental _shadow.
  const sun = new SunLight({
    timestamp: SYNTHETIC_SUN_TIMESTAMP_MS,
    _shadow: BUILDING_SHADOWS_ON,
  });
  return {
    layers: [layer],
    effects: [new LightingEffect({ sun })],
    shadowsOn: sun.shadow === true,
  };
}

function takeOrbit(
  durationMs: number,
  requestFrame: FrameRequest | undefined,
  onFrame: (elapsed: number) => void,
): Promise<number[]> {
  return new Promise((resolve) => {
    recordOrbit({
      durationMs,
      onFrame,
      onDone: resolve,
      requestFrame,
    });
  });
}

export async function measureBuildings(input: {
  inventoryCount: number;
  profile: string;
  userAgent: string;
  webglRenderer: string;
  codeCommit: string;
  lockSha256: string;
  requestFrame?: FrameRequest;
  apply: (drawn: BuildingsDraw) => void;
  onFrame?: (elapsed: number, durationMs: number) => void;
}): Promise<BuildingsTrace> {
  const durationMs = profileDuration(input.profile);
  if (durationMs === null) throw new Error('unknown-profile');
  const ladder = ladderFromInventory(input.inventoryCount);
  const steps: BuildingStepTrace[] = [];
  for (const buildingCount of ladder) {
    const drawn = drawBuildingsStep(buildingCount);
    input.apply(drawn);
    const timestamps = await takeOrbit(
      durationMs,
      input.requestFrame,
      (elapsed) => {
        input.onFrame?.(elapsed, durationMs);
      },
    );
    steps.push({
      buildingCount,
      shadowsOn: drawn.shadowsOn,
      timestamps,
    });
  }
  return {
    contract: PERFORMANCE_CONTRACT,
    version: BUILDINGS_TRACE_VERSION,
    provenance: PERFORMANCE_PROVENANCE,
    seed: SEED,
    layerSet: BUILDINGS_LAYER_SET,
    profile: input.profile,
    codeCommit: input.codeCommit,
    lockSha256: input.lockSha256,
    userAgent: input.userAgent,
    webglRenderer: input.webglRenderer,
    inventoryCount: input.inventoryCount,
    steps,
  };
}
