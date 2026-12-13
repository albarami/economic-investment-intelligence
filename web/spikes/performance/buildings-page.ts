/**
 * Page runner for the buildings-shadows set. Each ladder step gets the slice S1
 * gate profile: one scripted orbit, shadows on, then the next step.
 */
import { MapLibreOverlay } from '@deck.gl/maplibre';
import { Map, type Map as MapLibreMap } from 'maplibre-gl';
import { SCENE_CENTER, SCENE_ZOOM } from './config.mjs';
import { measureBuildings, type BuildingsDraw } from './buildings';
import { extentRing, whenIdle } from './layers';

/** {deg} Bearing swept during one orbit, the same turn the spike already uses. */
const ORBIT_BEARING_DEGREES = 120;
const LAND = '#c5d0c8';

function mountMap(container: HTMLElement, cap: number): MapLibreMap {
  return new Map({
    container,
    style: {
      version: 8,
      name: 'Synthetic extent',
      sources: {
        extent: {
          type: 'geojson',
          data: {
            type: 'Feature',
            properties: {},
            geometry: { type: 'Polygon', coordinates: [extentRing()] },
          },
        },
      },
      layers: [
        {
          id: 'extent',
          type: 'fill',
          source: 'extent',
          paint: { 'fill-color': LAND },
        },
      ],
    },
    center: SCENE_CENTER,
    zoom: SCENE_ZOOM,
    bearing: 0,
    pitch: 0,
    interactive: false,
    attributionControl: false,
    maplibreLogo: false,
    fadeDuration: 0,
    pixelRatio: cap,
    canvasContextAttributes: {
      preserveDrawingBuffer: true,
      contextType: 'webgl2',
    },
  });
}

export async function runBuildingsPage(input: {
  inventoryCount: number;
  profile: string;
  userAgent: string;
  webglRenderer: string;
  container: HTMLElement;
  cap: number;
  codeCommit: string;
  lockSha256: string;
  post: (
    payload: string,
  ) => Promise<{ failure: string; path: string; qualification: string }>;
  showResult: (text: string) => void;
}): Promise<void> {
  const map = mountMap(input.container, input.cap);
  const overlay = new MapLibreOverlay({ interleaved: true, layers: [] });
  await whenIdle(map, () => map.addControl(overlay));
  const trace = await measureBuildings({
    inventoryCount: input.inventoryCount,
    profile: input.profile,
    userAgent: input.userAgent,
    webglRenderer: input.webglRenderer,
    codeCommit: input.codeCommit,
    lockSha256: input.lockSha256,
    apply(drawn: BuildingsDraw) {
      overlay.setProps({ layers: drawn.layers, effects: drawn.effects });
    },
    onFrame(elapsed, durationMs) {
      const bearing =
        durationMs <= 0 ? 0 : (elapsed / durationMs) * ORBIT_BEARING_DEGREES;
      map.jumpTo({
        center: SCENE_CENTER,
        zoom: SCENE_ZOOM,
        bearing: Math.min(bearing, ORBIT_BEARING_DEGREES),
        pitch: 0,
      });
    },
  });
  const posted = await input.post(JSON.stringify(trace));
  input.showResult(
    `native frame-rate gate pending\n${posted.path || posted.failure}`,
  );
}
