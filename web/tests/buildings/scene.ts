/**
 * Invented blocks, zones and flat footprints on the production map handle,
 * with the production style, hook, overlay and clock. Only the transport and
 * the geometry are invented: nothing here is a real place.
 */
import { createElement } from 'react';
import { createRoot } from 'react-dom/client';
import { WebMercatorViewport, type Layer } from '@deck.gl/core';
import type { LayerSpecification, Map, StyleSpecification } from 'maplibre-gl';

import { requestLocal } from '../../src/api/address-search.mjs';
import { extractStyle } from '../../src/stage/basemap';
import { clockTimestamp } from '../../src/stage/clock';
import { forUse } from '../../src/stage/layers/land-use';
import { deckLayers } from '../../src/stage/layers/overlay';
import {
  boundaryColor,
  fillColor,
  landColor,
} from '../../src/stage/layers/ramp';
import type { DrawnLayer } from '../../src/stage/layers/refuse';
import {
  startMap,
  type MapHandle,
  type OverlayMount,
} from '../../src/stage/map-boot';
import { useBuildings } from '../../src/stage/use-buildings';
import {
  ADDRESS,
  DAY,
  ORIGIN,
  ZONES,
  ZONE_CLASSES,
  type View,
} from './geometry';
import '../../src/styles/tokens.css';
// The five-class ramp of each theme (DES-19) is declared with the answer styles.
import '../../src/styles/answer.css';

const params = new URL(location.href).searchParams;
const theme = params.get('theme') === 'light' ? 'light' : 'dark';
const timed = params.get('time') === '1';
document.documentElement.dataset.theme = theme;
document.documentElement.lang = 'en';

const production = extractStyle({
  theme,
  language: 'en',
  extractUrl: '/fixture',
});

function productionLayer(id: string): LayerSpecification {
  const layer = production.layers.find((item) => item.id === id);
  if (!layer) throw new Error('scene_layer_missing');
  return layer;
}

/** The production paint and filter of a layer over an invented source. */
function own(id: string, source: string): LayerSpecification {
  const copy = { ...productionLayer(id), source } as Record<string, unknown>;
  delete copy['source-layer'];
  return copy as unknown as LayerSpecification;
}

function paintOf(id: string, key: string): string {
  const paint = productionLayer(id).paint as Record<string, unknown>;
  return String(paint[key]);
}

/**
 * The place of the first layer of names of the production map: the open
 * layers stand before it. The scene has no glyphs, so it draws nothing.
 */
const NAMES = 'SYN-names';

const marks = { arrival: 0, handed: 0, drawn: 0 };
const failures: string[] = [];
let raised: string[] = [];
let handed = 0;

async function footprints() {
  const response = await requestLocal('/api/building-heights', {
    cache: 'no-store',
  });
  const body = (await response.json()) as {
    buildings: { footprint: [number, number][][] }[];
  };
  return body.buildings.flatMap((row) =>
    row.footprint.map((part) => ({
      type: 'Feature' as const,
      properties: { kind: 'building' },
      geometry: { type: 'Polygon' as const, coordinates: [part] },
    })),
  );
}

function sceneStyle(
  features: Awaited<ReturnType<typeof footprints>>,
): StyleSpecification {
  return {
    version: 8,
    center: [ORIGIN[0], ORIGIN[1]],
    zoom: Number(params.get('zoom') ?? '16'),
    sources: {
      earth: {
        type: 'geojson',
        data: {
          type: 'Feature',
          properties: {},
          geometry: {
            type: 'Polygon',
            coordinates: [
              [
                [50, 24],
                [53, 24],
                [53, 27],
                [50, 27],
                [50, 24],
              ],
            ],
          },
        },
      },
      buildings: {
        type: 'geojson',
        data: { type: 'FeatureCollection', features },
      },
    },
    layers: [
      productionLayer('background'),
      own('earth', 'earth'),
      own('buildings', 'buildings'),
      { id: NAMES, type: 'background', paint: { 'background-opacity': 0 } },
    ],
  };
}

/** An invented open layer with nothing but its key and its features. */
function drawnLayer(key: string, features: object[]): DrawnLayer {
  return {
    key,
    hexes: [],
    marks: [],
    notRanked: [],
    features,
  } as unknown as DrawnLayer;
}

/** Five invented zones, one of each class, through the production drawing. */
function zoneLayers(): Layer[] {
  if (params.has('guide')) {
    const low = ZONES[0]!;
    const gap = ZONES[1]!;
    const guide = drawnLayer('land_prices', [
      {
        feature_id: low.id,
        geometry_kind: 'fill',
        class_group: 'CommercialPrices',
        class_id: low.classId,
        ring: low.ring,
      },
    ]);
    guide.classBreaks = [];
    guide.notRanked = [
      {
        feature_id: 'district:' + gap.id + ':CommercialPrices',
        district_code: 'district:' + gap.id,
        use_states: [
          {
            use_category: 'CommercialPrices',
            reason_key: 'no_price_in_release',
          },
        ],
        reason_key: 'no_single_price_here',
        ring: gap.ring,
        name_segments: [{ kind: 'plain', text: 'INVENTED' }],
        available_uses: [],
      },
    ];
    return deckLayers(forUse([guide], 'CommercialPrices'), null);
  }
  const drawn = drawnLayer(
    'SYN-zones',
    ZONES.map((zone) => ({
      feature_id: zone.id,
      geometry_kind: 'polygon',
      class_id: zone.classId,
      ring: zone.ring,
    })),
  );
  return deckLayers([drawn], null);
}

/**
 * One invented address under an invented roof, through the production
 * drawing and before the place of the names, as on the production map.
 */
function addressLayers(): Layer[] {
  const drawn = drawnLayer('address_points', [
    {
      feature_id: 'SYN-A-1',
      geometry_kind: 'point',
      position: [ADDRESS[0], ADDRESS[1]],
    },
  ]);
  return deckLayers([drawn], NAMES);
}

const pause = (ms: number) =>
  new Promise<void>((resolve) => setTimeout(resolve, ms));

async function start() {
  const container = document.getElementById('map');
  if (!container) throw new Error('scene_container_missing');
  const handle = await startMap(container, sceneStyle(await footprints()));
  const map = (globalThis as { eiiMap?: Map }).eiiMap;
  if (!map) throw new Error('scene_map_missing');
  map.on('error', (event) => failures.push(event.error.message));
  if (!map.loaded())
    await new Promise<void>((resolve) => map.once('load', () => resolve()));
  if (!timed) {
    const open = [...zoneLayers(), ...addressLayers()];
    handle.mountOverlay({
      getPayloadLayers: () => open,
    } as unknown as OverlayMount);
  }
  const watched: MapHandle = {
    ...handle,
    setBuildings(layers, cap) {
      handle.setBuildings?.(layers, cap);
      raised = layers.flatMap((layer) =>
        (layer.props.data as { row: { building_key: string } }[]).map(
          (part) => part.row.building_key,
        ),
      );
      handed += 1;
      if (marks.handed > 0) return;
      marks.handed = performance.now();
      // The heights of the hook are the last answer of their route.
      const answers = performance
        .getEntriesByType('resource')
        .filter((entry) => entry.name.endsWith('/api/building-heights'));
      marks.arrival =
        (answers.at(-1) as PerformanceResourceTiming | undefined)
          ?.responseEnd ?? 0;
      map.once('idle', () => {
        marks.drawn = performance.now();
      });
      map.triggerRepaint();
    },
  };
  const live = () => true;
  const Probe = ({ hidden }: { hidden: boolean }) => {
    useBuildings({ isLive: live, handle: watched, ready: true, hidden });
    return null;
  };
  const probe = document.getElementById('probe');
  if (!probe) throw new Error('scene_probe_missing');
  const root = createRoot(probe);
  const settle = async () => {
    // The hook applies a view change in a task of its own.
    await pause(80);
    await new Promise<void>((resolve) => {
      map.once('idle', () => resolve());
      map.triggerRepaint();
    });
    await new Promise<void>((resolve) =>
      requestAnimationFrame(() => resolve()),
    );
  };
  const project = (points: Record<string, [number, number, number]>) => {
    const canvas = map.getCanvas();
    const centre = map.getCenter();
    const viewport = new WebMercatorViewport({
      width: canvas.clientWidth,
      height: canvas.clientHeight,
      longitude: centre.lng,
      latitude: centre.lat,
      zoom: map.getZoom(),
      pitch: map.getPitch(),
      bearing: map.getBearing(),
    });
    return Object.fromEntries(
      Object.entries(points).map(([name, point]) => {
        const [x, y] = viewport.project(point);
        return [name, { x: x ?? -1, y: y ?? -1 }];
      }),
    );
  };
  /** One view at one hour of the invented day, with or without the buildings. */
  const show = async (
    view: View,
    fraction: number,
    points: Record<string, [number, number, number]>,
    buildings = true,
  ) => {
    root.render(createElement(Probe, { hidden: !buildings }));
    const timestamp = clockTimestamp(DAY, fraction);
    if (timestamp === null) throw new Error('scene_clock_refused');
    watched.setClock?.(timestamp);
    map.jumpTo({
      center: view.centre,
      zoom: view.zoom,
      pitch: view.pitch,
      bearing: view.bearing,
    });
    await settle();
    return { raised, handed, failures, points: project(points) };
  };
  root.render(createElement(Probe, { hidden: false }));
  const deadline = performance.now() + 20_000;
  while (handed === 0) {
    if (performance.now() > deadline) throw new Error('scene_heights_missing');
    await pause(20);
  }
  await settle();
  return { show };
}

/** Decode one capture and read the colour of each named pixel. */
async function pixels(
  encoded: string,
  points: Record<string, { x: number; y: number }>,
): Promise<Record<string, string>> {
  const image = new Image();
  image.src = 'data:image/png;base64,' + encoded;
  await image.decode();
  const canvas = document.createElement('canvas');
  canvas.width = image.width;
  canvas.height = image.height;
  const context = canvas.getContext('2d', { willReadFrequently: true });
  if (!context) throw new Error('scene_canvas_missing');
  context.drawImage(image, 0, 0);
  return Object.fromEntries(
    Object.entries(points).map(([name, point]) => [
      name,
      '#' +
        [
          ...context.getImageData(
            Math.round(point.x),
            Math.round(point.y),
            1,
            1,
          ).data,
        ]
          .slice(0, 3)
          .map((byte) => byte.toString(16).padStart(2, '0'))
          .join(''),
    ]),
  );
}

const token = (name: string) =>
  getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const hex = (colour: readonly number[]) =>
  '#' +
  colour
    .slice(0, 3)
    .map((byte) => byte.toString(16).padStart(2, '0'))
    .join('');
const started = start();
const scene = {
  ready: started.then(() => undefined),
  show: async (...request: Parameters<Awaited<typeof started>['show']>) =>
    (await started).show(...request),
  pixels,
  marks,
  raisedCount: () => raised.length,
  colours: {
    token: token('--eii-map-building'),
    // The colour that the production drawing gives each class and its key.
    ramp: ZONE_CLASSES.map((classId) => hex(fillColor(classId))),
    // The colours that it gives a neutral round mark and the edge of one.
    mark: hex(boundaryColor()),
    edge: hex(landColor()),
    flatFill: paintOf('buildings', 'fill-color'),
    flatOpacity: (
      productionLayer('buildings').paint as Record<string, unknown>
    )['fill-opacity'],
    label: paintOf('roads_labels_major', 'text-color'),
    halo: paintOf('roads_labels_major', 'text-halo-color'),
  },
};
export type BuildingsScene = typeof scene;
declare global {
  var buildingsScene: BuildingsScene;
}
globalThis.buildingsScene = scene;
