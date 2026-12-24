/**
 * The 3D buildings of the live map (S3-T16): one fixed read of the heights,
 * the shadow selection again on every view change, building updates through
 * the persistent map handle, and the picked building for "More evidence".
 */
import { useEffect, useMemo, useState } from 'react';

import { requestLocal } from '../api/address-search.mjs';
import {
  buildingLayers,
  buildingsInView,
  NO_SHADOWS,
  PROVISIONAL_BUILDING_CAP,
  raisedAt,
  readBuildingHeights,
  shadowSelection,
  type BuildingHeightsRead,
  type BuildingRow,
  type ShadowSelection,
} from './buildings3d';
import {
  createFrameCollector,
  createFrameSampler,
  scaledCap,
} from './frame-budget';
import type { MapHandle } from './map-boot';
import { buildingDraw } from './building-draw';

export interface DrawnBuildings {
  heights: BuildingHeightsRead;
  selection: ShadowSelection;
  picked?: BuildingRow;
}

type HeightsState = BuildingHeightsRead | 'refused' | null;

/** The raised buildings and their shadows: a move redraws only on a change. */
function signature(
  seen: readonly BuildingRow[],
  selection: ShadowSelection,
): string {
  const keys = (rows: readonly BuildingRow[]) =>
    rows.map((row) => row.building_key);
  return JSON.stringify([
    keys(seen),
    keys(selection.casting),
    selection.limited,
    selection.shadowsOff,
  ]);
}

/** Drawn state below zoom 14: the basemap shows the footprints flat. */
const FLAT = 'flat';

const VIEW_IDLE_MS = 250;

/** Each burst starts with a fresh timestamp, so a pause is never an interval. */
function motionSampler(onFrame: (frameMs: number) => void) {
  let sampler: ReturnType<typeof createFrameSampler> | undefined;
  let idle: ReturnType<typeof setTimeout> | undefined;
  const stop = () => {
    clearTimeout(idle);
    sampler?.stop();
    sampler = undefined;
  };
  return {
    move() {
      sampler ??= createFrameSampler({
        requestFrame: (tick) => requestAnimationFrame(tick),
        cancelFrame: (id) => cancelAnimationFrame(id),
        onFrame,
      });
      clearTimeout(idle);
      idle = setTimeout(stop, VIEW_IDLE_MS);
    },
    stop,
  };
}

/** The heights read once the map is ready; a refused read draws nothing. */
function useHeights(
  ready: boolean,
): [HeightsState, (next: HeightsState) => void] {
  const [heights, setHeights] = useState<HeightsState>(null);
  useEffect(() => {
    if (!ready || heights !== null) return;
    const controller = new AbortController();
    void requestLocal('/api/building-heights', {
      cache: 'no-store',
      signal: controller.signal,
    })
      .then(async (response) =>
        response.ok ? readBuildingHeights(await response.json()) : null,
      )
      .then((result) => {
        if (controller.signal.aborted) return;
        setHeights(result?.ok ? result.read : 'refused');
      })
      .catch(() => {
        if (!controller.signal.aborted) setHeights('refused');
      });
    return () => controller.abort();
  }, [ready, heights]);
  return [heights, setHeights];
}

export function useBuildings({
  isLive,
  handle,
  ready,
  hidden,
  cap = PROVISIONAL_BUILDING_CAP,
}: {
  /** Whether a handle is still the stage's map; a removed map is never updated. */
  isLive: (handle: MapHandle) => boolean;
  handle: MapHandle | null;
  ready: boolean;
  hidden: boolean;
  cap?: number;
}): DrawnBuildings | null {
  // Read only for a map that can draw buildings and report its view.
  const drawable = !!handle?.setBuildings && !!handle.viewBounds;
  const [heights, setHeights] = useHeights(ready && drawable);
  const [selection, setSelection] = useState<ShadowSelection>(NO_SHADOWS);
  const [picked, setPicked] = useState<BuildingRow | undefined>(undefined);
  const read = typeof heights === 'object' ? heights : null;
  const collect = useMemo(() => handle && createFrameCollector(), [handle]);
  useEffect(() => {
    if (!handle || !collect || !isLive(handle) || !ready || !read || hidden)
      return;
    let sampledMs = collect();
    let budget =
      sampledMs === undefined
        ? { cap, shadowsOn: true }
        : scaledCap(cap, sampledMs);
    let rows: BuildingRow[] | undefined;
    let drawn: string | null = null;
    let frame: ReturnType<typeof setTimeout> | null = null;
    const apply = () => {
      frame = null;
      const view = handle.viewBounds?.();
      if (!view) return;
      try {
        // A fallback height without its credit never draws, and no footprint
        // draws while a contributor lacks its recorded notice (PUB-110). The
        // map credits read the same rows, so no credit names an undrawn source.
        rows ??= buildingDraw(read).rows;
        // Below zoom 14 no building layer is built or handed over (DES-57).
        if (!raisedAt(view)) {
          if (drawn === FLAT) return;
          handle.setBuildings?.([], budget.cap);
          drawn = FLAT;
          setSelection(NO_SHADOWS);
          return;
        }
        // Only the buildings in view are raised, with or without shadows.
        const seen = buildingsInView(rows, view);
        const next = budget.shadowsOn
          ? shadowSelection(seen, view, budget.cap)
          : { ...NO_SHADOWS, shadowsOff: true };
        const key = signature(seen, next);
        if (key === drawn) return;
        handle.setBuildings?.(
          buildingLayers(seen, next, setPicked),
          budget.cap,
        );
        drawn = key;
        setSelection(next);
      } catch {
        handle.setBuildings?.([], budget.cap);
        setHeights('refused');
      }
    };
    // One selection per task at most, however many view events arrive.
    const schedule = () => {
      if (frame === null) frame = setTimeout(apply, 0);
    };
    const sampler = motionSampler((frameMs) => {
      const measured = collect(frameMs);
      if (measured === undefined || measured === sampledMs) return;
      sampledMs = measured;
      const next = scaledCap(cap, measured);
      if (next.cap === budget.cap && next.shadowsOn === budget.shadowsOn)
        return;
      budget = next;
      schedule();
    });
    const onView = () => {
      if (rows?.length) sampler.move();
      schedule();
    };
    apply();
    handle.bindView(onView);
    return () => {
      sampler.stop();
      if (frame !== null) clearTimeout(frame);
      handle.unbindView(onView);
      if (isLive(handle)) handle.setBuildings?.([], budget.cap);
      setSelection(NO_SHADOWS);
    };
  }, [isLive, handle, ready, read, hidden, cap, collect, setHeights]);
  if (!read || hidden || !handle || !ready) return null;
  return { heights: read, selection, picked };
}
