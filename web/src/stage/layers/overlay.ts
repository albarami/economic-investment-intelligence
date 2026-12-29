/**
 * Interleaved deck overlay. Layers sit before the first label layer.
 * Nothing here requests a tile or a layer route.
 */
import { LayerExtension, type Layer } from '@deck.gl/core';
import { verifyBuildingLayers } from '../buildings3d';
import {
  ClockLight,
  ClockLightingEffect,
  lightPosition,
  nightVisible,
  sunAbove,
} from '../clock-light';
import { MapLibreOverlay } from '@deck.gl/maplibre';
import { H3HexagonLayer } from '@deck.gl/geo-layers';
import { GeoJsonLayer, PathLayer, ScatterplotLayer } from '@deck.gl/layers';
import type {
  Map as LibreMap,
  LayerSpecification,
  StyleSpecification,
} from 'maplibre-gl';

import type { FactRegistry } from '../../facts/registry';
import type { SourceGeometry } from './source-geometry';
import type {
  GuidePosition,
  LayerFeature,
  LayerPayload,
  NotRankedZone,
} from './payload';
import {
  boundaryColor,
  COMPANY_POINT_RADIUS_PX,
  fillColor,
  guideColor,
  landColor,
  missingColor,
  NEUTRAL_FILL_ALPHA,
  NEUTRAL_FILL_LAYERS,
  OUTLINE_WIDTH_PX,
  PATH_WIDTH_PX,
  pointRadiusPx,
} from './ramp';
import { geometryDeckType } from './checks';
import { inTheMiddle, viewOf } from './middle';
import { pressedShape, shapesAt, type Press } from './pressed-shape';
import { motionPaused, ownAnimation } from '../../state/motion';
import { getArea } from '../../state/store';
import { acceptPayload, OUTLINE_LAYER_KEYS, type DrawnLayer } from './refuse';
import { bindCentre, publishSelection } from './selection';
import {
  activeUse,
  forUse,
  guideState,
  landGroupKeys,
  readUseChoice,
  subscribeUseChoice,
} from './land-use';
import { saleView, subscribeSales } from './property-sales';

export interface DrawnPoint {
  position: readonly [number, number];
  featureId: string;
  classId: string;
}

export interface DrawnPath {
  path: readonly (readonly [number, number])[];
  featureId: string;
}

export interface DrawnPolygon {
  type: 'Feature';
  properties: { id: string; featureId: string; classId: string };
  geometry:
    | { type: 'Polygon'; coordinates: number[][][] }
    | { type: 'MultiPolygon'; coordinates: number[][][][] };
}

export function firstLabelLayerId(style: StyleSpecification): string | null {
  for (const layer of style.layers) {
    if (isSymbol(layer)) return layer.id;
  }
  return null;
}

function isSymbol(layer: LayerSpecification): boolean {
  return layer.type === 'symbol';
}

/**
 * What counts as a press. deck.gl gives a press 250 ms, counted while the page
 * looks for what lies under the pointer, and takes two pixels of movement for
 * a drag: a heavy layer or a calm hand then lost the press without a word.
 * Here a press has no time limit, like the click of a browser, and it becomes
 * a drag after three pixels, where the map itself starts to move.
 */
const PRESS_GESTURE = {
  click: { time: Infinity, threshold: 4 },
  pan: { threshold: 3 },
};

export function overlayFor(
  payload: LayerPayload | null,
  beforeId: string | null,
  registry?: FactRegistry,
  clockEnabled = false,
) {
  const accepted =
    payload && registry ? acceptPayload(payload, registry) : null;
  const drawn = accepted?.ok ? accepted.draw.layers : [];
  const groups = landGroupKeys(drawn);
  const buildLayers = () =>
    deckLayers(
      saleView(forUse(drawn, activeUse(groups, readUseChoice()))).layers,
      beforeId,
    );
  const layers = buildLayers();
  let plain: Layer[] = layers;
  const base = new MapLibreOverlay({
    interleaved: true,
    layers,
    pickingRadius: PRESS_RADIUS_PX,
    eventRecognizerOptions: PRESS_GESTURE,
  });
  const clock = clockEnabled ? attachClock(base, layers) : null;
  const overlay = answerPresses(
    clock ??
      Object.assign(base, {
        replaceLayers(next: Layer[]) {
          plain = next;
          base.setProps({ layers: next });
        },
      }),
    () => clock?.getPayloadLayers() ?? plain,
  );
  const unsubscribe = groups.length
    ? subscribeUseChoice(() => overlay.replaceLayers(buildLayers()))
    : () => {};
  const hasSales = drawn.some((layer) => layer.key === 'property_prices');
  const unsubscribeSales = hasSales
    ? subscribeSales(() => overlay.replaceLayers(buildLayers()))
    : undefined;
  const remove = overlay.onRemove.bind(overlay);
  return Object.assign(overlay, {
    onRemove(target: LibreMap) {
      unsubscribe();
      unsubscribeSales?.();
      remove(target);
    },
  });
}

export function pointRows(features: readonly LayerFeature[]): DrawnPoint[] {
  return features.flatMap((feature) => {
    const position =
      feature.geometry?.type === 'Point'
        ? feature.geometry.coordinates
        : feature.position;
    return position
      ? [
          {
            position,
            featureId: feature.feature_id,
            classId: feature.class_id ?? '',
          },
        ]
      : [];
  });
}
export function pathRows(features: readonly LayerFeature[]): DrawnPath[] {
  return features.flatMap((feature) => {
    const path =
      feature.geometry?.type === 'LineString'
        ? feature.geometry.coordinates
        : feature.path;
    return path ? [{ path, featureId: feature.feature_id }] : [];
  });
}
function mutablePolygon(
  geometry: Extract<SourceGeometry, { type: 'Polygon' | 'MultiPolygon' }>,
): DrawnPolygon['geometry'] {
  const polygon = (
    rings: Extract<SourceGeometry, { type: 'Polygon' }>['coordinates'],
  ) => rings.map((ring) => ring.map((point) => [point[0], point[1]]));
  return geometry.type === 'Polygon'
    ? { type: 'Polygon', coordinates: polygon(geometry.coordinates) }
    : { type: 'MultiPolygon', coordinates: geometry.coordinates.map(polygon) };
}
export function polygonRows(features: readonly LayerFeature[]): DrawnPolygon[] {
  return features.flatMap((feature) => {
    const geometry = feature.geometry;
    const polygon =
      geometry?.type === 'Polygon' || geometry?.type === 'MultiPolygon'
        ? geometry
        : feature.ring
          ? { type: 'Polygon' as const, coordinates: [feature.ring] }
          : null;
    return polygon
      ? [
          {
            type: 'Feature' as const,
            properties: {
              id: feature.feature_id,
              featureId: feature.feature_id,
              classId: feature.class_id ?? '',
            },
            geometry: mutablePolygon(polygon),
          },
        ]
      : [];
  });
}

const NO_WORKER_LOAD = { worker: false };

interface DeckRow {
  featureId?: string;
  classId?: string;
  properties?: { featureId?: string; classId?: string };
}

/** Reach of a press around the pointer, in pixels: a style, never a value. */
export const PRESS_RADIUS_PX = 6;

function rowId(object: DeckRow | undefined): string | undefined {
  return object?.featureId ?? object?.properties?.featureId;
}

/** While an area is drawn or edited, a press belongs to the drawing. */
function drawing(): boolean {
  const { phase } = getArea().session;
  return phase === 'drawing' || phase === 'editing';
}

/**
 * A press on a feature of an open layer chooses it, and ends there. The reach
 * of a press can meet the line of a neighbour: the shape that holds the place
 * goes first. One layer can draw its areas in two parts, with and without a
 * class, so both are asked. A pressed point or line answers for itself, also
 * over an area.
 */
function pickedIn(parts: () => readonly Layer[]) {
  return (info: {
    object?: DeckRow;
    layer?: Layer | null;
    coordinate?: number[];
  }): boolean => {
    if (drawing()) return false;
    const held =
      info.layer instanceof GeoJsonLayer && info.coordinate
        ? shapesAt(parts(), info.coordinate)
        : [];
    const hit = rowId(info.object);
    // A shared edge belongs to both districts. Honour the visible outline
    // there, but never a nearby stroke outside the district that was hit.
    const id =
      info.layer?.id === 'land_prices:not_ranked' && hit && held.includes(hit)
        ? hit
        : (held[0] ?? hit);
    if (!id) return false;
    publishSelection(id);
    return true;
  };
}

/**
 * The presses that no open layer took: a building stands over the place, or
 * the pointer is inside a shape that is drawn as a line. The open layers
 * answer for the same place: the shape that holds it, then a second pick
 * limited to them. Where they have nothing the present choice stays.
 *
 * The map keeps one overlay and hands it the layers of each payload
 * (`map-boot.ts`), so they are asked for at the press itself.
 */
function answerPresses<Overlay extends MapLibreOverlay>(
  overlay: Overlay,
  open: () => readonly Layer[],
) {
  const answer = (at: Press & { x: number; y: number }) => {
    const layers = open();
    if (layers.length === 0 || drawing()) return;
    const { x, y } = at;
    const layerIds = layers.map((layer) => layer.id);
    const id =
      pressedShape(at, layers) ??
      rowId(
        overlay.pickObject({ x, y, radius: PRESS_RADIUS_PX, layerIds })
          ?.object as DeckRow | undefined,
      );
    if (id) publishSelection(id);
  };
  overlay.setProps({
    onClick: (info) => answer(info),
  });
  const onAdd = overlay.onAdd.bind(overlay);
  const onRemove = overlay.onRemove.bind(overlay);
  let releaseCentre: (() => void) | undefined;
  return Object.assign(overlay, {
    onAdd(target: LibreMap) {
      // The keyboard's one control chooses what is in the middle of the map
      // (FE-80). Pressed again over the same view it takes the next, and
      // after the last the first, so features on one point are all reached.
      let last: { view: string; id: string } | null = null;
      releaseCentre = bindCentre(() => {
        if (drawing()) return;
        const ids = inTheMiddle(target, open(), (query) =>
          overlay
            .pickMultipleObjects(query)
            .flatMap(({ object }) => rowId(object as DeckRow) ?? []),
        );
        const view = viewOf(target);
        const after = last?.view === view ? ids.indexOf(last.id) + 1 : 0;
        const id = ids[after] ?? ids[0];
        if (!id) return;
        last = { view, id };
        publishSelection(id);
      });
      return onAdd(target);
    },
    onRemove(target: LibreMap) {
      releaseCentre?.();
      onRemove(target);
    },
  });
}

function partition(layer: DrawnLayer): {
  id: string;
  layerType: string;
  features: LayerFeature[];
  outline: boolean;
}[] {
  if (layer.hexes.length > 0) {
    return [
      {
        id: `${layer.key}:H3HexagonLayer`,
        layerType: 'H3HexagonLayer',
        features: layer.features,
        outline: false,
      },
    ];
  }
  const groups = new Map<string, LayerFeature[]>();
  for (const feature of layer.features) {
    const layerType = geometryDeckType(feature.geometry_kind);
    const rows = groups.get(layerType) ?? [];
    rows.push(feature);
    groups.set(layerType, rows);
  }
  return [...groups.entries()].map(([layerType, features]) => ({
    id: `${layer.key}:${layerType}`,
    layerType,
    features:
      layerType === 'ScatterplotLayer' && layer.key === 'fdi_projects'
        ? features.filter((feature) => layer.marks.includes(feature.feature_id))
        : features,
    outline:
      layerType === 'GeoJsonLayer' &&
      (OUTLINE_LAYER_KEYS.has(layer.key) ||
        features.some((feature) => feature.geometry_kind === 'outline')),
  }));
}

export { COMPANY_POINT_RADIUS_PX };

const PIXEL_EDGE = {
  getLineWidth: OUTLINE_WIDTH_PX,
  lineWidthUnits: 'pixels' as const,
};

/** The edge of a neutral round mark: one pixel in the colour of the ground. */
function markEdge() {
  return { stroked: true, getLineColor: landColor(), ...PIXEL_EDGE };
}

// Screen-space masks stay legible on small districts and at every zoom.
// The thin light/dark seam survives identical limits and either map theme.
class GuideTexture extends LayerExtension<{ mask: string }> {
  static extensionName = 'GuideTexture';

  getShaders(extension: GuideTexture) {
    return { inject: { 'fs:DECKGL_FILTER_COLOR': extension.opts.mask } };
  }
}

const stripe = new GuideTexture({
  mask: `
  float guideX = mod(gl_FragCoord.x - gl_FragCoord.y, 16.0);
  if (guideX >= 8.0) discard;
  if (guideX < 2.0) color.rgb = vec3(0.06);
  else if (guideX >= 6.0) color.rgb = vec3(1.0);
`,
});
const dots = new GuideTexture({
  mask: `
  float guideR = distance(mod(gl_FragCoord.xy, 10.0), vec2(5.0));
  if (guideR > 2.5) discard;
  color.rgb = vec3(guideR > 1.5 ? 1.0 : 0.06);
`,
});
const bars = new GuideTexture({
  mask: `
  if (mod(gl_FragCoord.y, 12.0) >= 2.0) discard;
`,
});

function zonePolygon(zone: NotRankedZone) {
  return {
    type: 'Feature' as const,
    properties: { featureId: zone.feature_id },
    geometry: mutablePolygon(
      zone.geometry ?? { type: 'Polygon', coordinates: [zone.ring!] },
    ),
  };
}

/** Paint below the original, sole pickable outline, including its holes. */
function guideFills(layer: DrawnLayer, beforeId: string | null) {
  const ranges = [];
  const withheld = [];
  const absent = [];
  for (const zone of layer.notRanked) {
    const state = guideState(layer, zone);
    if (state?.reason_key === 'range_published') {
      const feature = zonePolygon(zone);
      ranges.push({
        ...feature,
        properties: {
          ...feature.properties,
          low: state.low_position,
          high: state.high_position,
        },
      });
    } else if (state?.reason_key === 'price_withheld')
      withheld.push(zonePolygon(zone));
    else if (state?.reason_key === 'no_price_in_release')
      absent.push(zonePolygon(zone));
  }
  const common = {
    beforeId: beforeId ?? undefined,
    loadOptions: NO_WORKER_LOAD,
    pickable: false,
    filled: true,
    stroked: false,
  };
  const parts: Layer[] = [];
  if (ranges.length) {
    for (const end of ['low', 'high'] as const) {
      parts.push(
        new GeoJsonLayer({
          ...common,
          id: 'land_prices:range-' + end,
          data: { type: 'FeatureCollection', features: ranges },
          getFillColor: (row: {
            properties: Record<typeof end, GuidePosition | undefined>;
          }) => guideColor(row.properties[end]),
          extensions: end === 'high' ? [stripe] : [],
        }),
      );
    }
  }
  for (const [id, rows, texture] of [
    ['withheld', withheld, dots],
    ['absent', absent, bars],
  ] as const)
    if (rows.length)
      parts.push(
        new GeoJsonLayer({
          ...common,
          id: 'land_prices:' + id,
          data: { type: 'FeatureCollection', features: rows },
          getFillColor: missingColor,
          extensions: [texture],
        }),
      );
  return parts;
}

/** The drawn parts of one layer; `onClick` is the press on each of them. */
function partsOf(
  layer: DrawnLayer,
  beforeId: string | null,
  onClick: ReturnType<typeof pickedIn>,
) {
  return [
    ...partition(layer).map((part) => {
      const common = {
        id: part.id,
        beforeId: beforeId ?? undefined,
        loadOptions: NO_WORKER_LOAD,
        pickable: true,
        onClick,
      };
      if (part.layerType === 'H3HexagonLayer') {
        return new H3HexagonLayer({
          ...common,
          data: layer.hexes,
          getHexagon: (row: { cell: string }) => row.cell,
          getFillColor: (row: { classId: string }) => fillColor(row.classId),
          extruded: false,
          filled: true,
          stroked: false,
        });
      }
      if (part.layerType === 'PathLayer') {
        return new PathLayer({
          ...common,
          widthMinPixels: OUTLINE_WIDTH_PX,
          widthUnits: 'pixels',
          getWidth: PATH_WIDTH_PX,
          getColor: boundaryColor(),
          data: pathRows(part.features).map((row) => ({
            path: row.path.map((pair) => [pair[0], pair[1]]),
            featureId: row.featureId,
          })),
        });
      }
      if (part.layerType === 'GeoJsonLayer') {
        const drawing = part.features.find(
          (row) => row.apportioned_from,
        )?.feature_id;
        return new GeoJsonLayer({
          ...common,
          data: {
            type: 'FeatureCollection',
            features: polygonRows(part.features),
          },
          filled: !part.outline,
          stroked: true,
          lineWidthMinPixels: OUTLINE_WIDTH_PX,
          ...(NEUTRAL_FILL_LAYERS.has(layer.key)
            ? {
                getLineColor: () => boundaryColor(),
                getFillColor: (feature: DeckRow) => {
                  const [red, green, blue] = boundaryColor();
                  return [
                    red,
                    green,
                    blue,
                    feature.properties?.featureId === drawing
                      ? 0
                      : NEUTRAL_FILL_ALPHA,
                  ] as [number, number, number, number];
                },
              }
            : part.outline
              ? {
                  getLineColor: () => boundaryColor(),
                  ...PIXEL_EDGE,
                }
              : {
                  ...PIXEL_EDGE,
                  getLineColor: landColor,
                  getFillColor: (feature: DeckRow) =>
                    fillColor(feature.properties?.classId ?? ''),
                }),
        });
      }
      return new ScatterplotLayer<DrawnPoint>({
        ...common,
        data: pointRows(part.features),
        getPosition: (row: DrawnPoint) => row.position,
        filled: true,
        stroked: false,
        ...(layer.key === 'fc_firms_per_tower'
          ? {
              getRadius: (row: DrawnPoint) => pointRadiusPx(row.classId),
              getFillColor: (row: DrawnPoint) => fillColor(row.classId),
              radiusUnits: 'pixels' as const,
            }
          : layer.key === 'company_points'
            ? {
                // One size and one neutral colour: an establishment point
                // carries no class, figure or origin meaning (S3-T12).
                getRadius: COMPANY_POINT_RADIUS_PX,
                getFillColor: () => boundaryColor(),
                radiusUnits: 'pixels' as const,
                ...markEdge(),
              }
            : {
                getRadius: COMPANY_POINT_RADIUS_PX,
                getFillColor: boundaryColor(),
                radiusUnits: 'pixels' as const,
                ...markEdge(),
              }),
      });
    }),
    ...(layer.key === 'land_prices' ? guideFills(layer, beforeId) : []),
    // Keep the missing outline above a priced neighbour’s ground separator.
    ...(layer.notRanked.length
      ? [
          new GeoJsonLayer({
            id: `${layer.key}:not_ranked`,
            beforeId: beforeId ?? undefined,
            loadOptions: NO_WORKER_LOAD,
            pickable: true,
            onClick,
            filled: false,
            stroked: true,
            getLineColor: missingColor,
            ...PIXEL_EDGE,
            data: {
              type: 'FeatureCollection',
              features: layer.notRanked.map(zonePolygon),
            },
          }),
        ]
      : []),
  ];
}

export function deckLayers(
  layers: readonly DrawnLayer[],
  beforeId: string | null,
) {
  return layers.flatMap((layer) => {
    const parts: ReturnType<typeof partsOf> = partsOf(
      layer,
      beforeId,
      pickedIn(() => parts),
    );
    return parts;
  });
}

/** A layer that draws at least one row. */
function hasRows({ props }: Layer): boolean {
  return Array.isArray(props.data) && props.data.length > 0;
}

/** The depth rule of a mark above the roofs: a nearer roof does not hide it. */
const ABOVE_ROOFS = { depthCompare: 'always' } as const;
/** No layer of names to stand before: the last group of the map, as the buildings. */
const WITH_BUILDINGS = { beforeId: undefined };

/** Attach geometry clock to the existing overlay, preserving payload and facts. */
export function attachClock(overlay: MapLibreOverlay, layers: Layer[]) {
  let photoreal: Layer | null = null;
  const anchor = new ScatterplotLayer({ id: 'clock-anchor', data: [] });
  let map: LibreMap | null = null;
  let previous = '';
  let night: boolean | null = null;
  let sun: ClockLight | null = null;
  let buildings: Layer[] = [];
  let timestamp: number | null = null;
  /** DES-51: Pause motion shortens the fade as the system preference does. */
  const nightLayer = (layer: Layer, visible: boolean) => {
    const paused = motionPaused();
    const duration =
      paused ||
      globalThis.matchMedia?.('(prefers-reduced-motion: reduce)').matches
        ? 0
        : Number.parseFloat(
            getComputedStyle(document.documentElement).getPropertyValue(
              '--eii-dur-scene',
            ),
          ) || 0;
    return layer.clone({
      // deck.gl keeps a running fade when only its duration changes; the
      // paused layer's own id drops it, so a pause mid-fade lands at once.
      id: paused ? `${layer.id}:still` : layer.id,
      visible: true,
      opacity: visible ? 1 : 0,
      pickable: visible,
      transitions: { opacity: duration },
    });
  };
  /**
   * The mark in the group of the buildings, where no roof hides it. Its press
   * was the roof's before: the building under the pressed pixel still answers
   * with its own height and source, and then the mark answers for itself.
   */
  const overRoofs = (mark: Layer) =>
    mark.clone({
      ...WITH_BUILDINGS,
      parameters: { ...mark.props.parameters, ...ABOVE_ROOFS },
      onClick: (info, event) => {
        const { x, y } = info;
        const layerIds = buildings.map(({ id }) => id);
        const roof = overlay.pickObject({ x, y, layerIds });
        roof?.layer?.props.onClick?.(roof, event);
        return mark.props.onClick?.(info, event);
      },
    });
  /**
   * While a raised building is drawn, the round marks of the open layers
   * stand above the roofs (DES-212): after the buildings and in their group.
   * Areas, lines and hexagons stay below the names of the map, and with the
   * photorealistic tiles the payload keeps its order.
   */
  const shownLayers = () => {
    const shown = layers.map((layer) => {
      const visible =
        layer.id.startsWith('night_lights:') && night !== null
          ? nightLayer(layer, night)
          : layer;
      const props = { ...visible.props, beforeId: undefined };
      return photoreal ? visible.clone(props) : visible;
    });
    const raised = !photoreal && buildings.some(hasRows);
    const isMark = (layer: Layer) =>
      raised && layer instanceof ScatterplotLayer;
    return [
      ...shown.filter((layer) => !isMark(layer)),
      ...buildings,
      ...shown.filter(isMark).map(overRoofs),
      ...(photoreal ? [photoreal] : []),
      anchor,
    ];
  };
  const applySun = (
    direction: number[],
    target: Pick<LibreMap, 'setLight' | 'setSky'>,
  ) => {
    const signature = direction.join();
    if (signature === previous) return;
    previous = signature;
    target.setLight({
      anchor: 'map',
      position: lightPosition(direction),
      'position-transition': { duration: 0, delay: 0 },
    });
    const colors = map ? getComputedStyle(map.getContainer()) : null;
    target.setSky({
      ...(colors
        ? {
            'sky-color': colors.getPropertyValue('--eii-map-water').trim(),
            'horizon-color': colors.getPropertyValue('--eii-map-land').trim(),
          }
        : {}),
      'atmosphere-blend': Math.max(0, -(direction[2] ?? 0)),
      'atmosphere-blend-transition': { duration: 0, delay: 0 },
    });
    const visible = nightVisible(direction);
    if (visible !== night) {
      night = visible;
      overlay.setProps({ layers: shownLayers() });
    }
  };
  const refreshNight = () => {
    if (night !== null) overlay.setProps({ layers: shownLayers() });
  };
  let releaseMotion: (() => void) | null = null;
  const followMotion = () => {
    releaseMotion ??= ownAnimation({
      pause: refreshNight,
      resume: refreshNight,
    });
  };
  followMotion();
  const onAdd = overlay.onAdd.bind(overlay);
  const onRemove = overlay.onRemove.bind(overlay);
  return Object.assign(overlay, {
    applySun,
    replaceLayers(next: Layer[]) {
      layers = next;
      overlay.setProps({ layers: shownLayers() });
    },
    getPayloadLayers() {
      return layers;
    },
    setPayloadLayers(next: Layer[]) {
      layers = next;
      overlay.setProps({ layers: shownLayers() });
    },
    setPhotoreal(layer: Layer | null) {
      photoreal = layer;
      overlay.setProps({ layers: shownLayers() });
    },
    onAdd(target: LibreMap) {
      map = target;
      followMotion();
      return onAdd(target);
    },
    onRemove(target: LibreMap) {
      map = null;
      releaseMotion?.();
      releaseMotion = null;
      onRemove(target);
    },
    /** Verified building layers; their shadows switch the sun's shadow on. */
    setBuildings(next: Layer[], cap: number) {
      verifyBuildingLayers(next, cap);
      buildings = next;
      if (timestamp === null) overlay.setProps({ layers: shownLayers() });
      else this.setClock(timestamp);
    },
    setClock(next: number) {
      previous = '';
      timestamp = next;
      // The sun lights a building and casts its shadow only above the horizon
      // of the map's centre; an overlay not yet on a map keeps the day.
      const centre = map?.getCenter();
      const sunUp = centre
        ? sunAbove(next, { longitude: centre.lng, latitude: centre.lat })
        : true;
      const shadow =
        sunUp &&
        buildings.some(
          (layer) =>
            (layer.props as { shadowEnabled?: boolean }).shadowEnabled !==
              false && hasRows(layer),
        );
      sun = new ClockLight(
        next,
        (direction) => {
          if (map) applySun(direction, map);
        },
        shadow,
        sunUp,
      );
      overlay.setProps({
        layers: shownLayers(),
        effects: [new ClockLightingEffect(sun)],
        onAfterRender: () => {
          if (sun && anchor.context) sun.getProjectedLight({ layer: anchor });
          // A move can take the centre over the horizon at a fixed hour.
          const now = map?.getCenter();
          if (
            now &&
            timestamp === next &&
            sunAbove(next, { longitude: now.lng, latitude: now.lat }) !== sunUp
          )
            this.setClock(next);
        },
      });
    },
  });
}
