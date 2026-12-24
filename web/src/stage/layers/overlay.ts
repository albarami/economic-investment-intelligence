/**
 * Interleaved deck overlay. Layers sit before the first label layer.
 * Nothing here requests a tile or a layer route.
 */
import type { Layer } from '@deck.gl/core';
import { insideRing, verifyBuildingLayers } from '../buildings3d';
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
import type { LayerFeature, LayerPayload } from './payload';
import {
  boundaryColor,
  fillColor,
  OUTLINE_WIDTH_PX,
  pointRadiusPx,
} from './ramp';
import { geometryDeckType } from './checks';
import { pressedShape } from './pressed-shape';
import { motionPaused, ownAnimation } from '../../state/motion';
import { getArea } from '../../state/store';
import { acceptPayload, OUTLINE_LAYER_KEYS, type DrawnLayer } from './refuse';
import { bindCentre, publishSelection } from './selection';
import {
  activeUse,
  forUse,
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
  // The layers of the open payload as they are drawn now: a press asks them.
  let open: readonly DrawnLayer[] = [];
  let openLayers: Layer[] = [];
  const buildLayers = () => {
    open = saleView(forUse(drawn, activeUse(groups, readUseChoice()))).layers;
    openLayers = deckLayers(open, beforeId);
    return openLayers;
  };
  const layers = buildLayers();
  const press = (at: Press, radius: number) =>
    pressBelow((query) => base.pickObject(query), openLayers, open, at, radius);
  const base: MapLibreOverlay = new MapLibreOverlay({
    interleaved: true,
    layers,
    pickingRadius: PRESS_RADIUS_PX,
    onClick: (info) => press(info, PRESS_RADIUS_PX),
  });
  const overlay = clockEnabled
    ? attachClock(base, layers)
    : Object.assign(base, {
        replaceLayers(next: Layer[]) {
          base.setProps({ layers: next });
        },
      });
  const unsubscribe = groups.length
    ? subscribeUseChoice(() => overlay.replaceLayers(buildLayers()))
    : () => {};
  const hasSales = drawn.some((layer) => layer.key === 'property_prices');
  const unsubscribeSales = hasSales
    ? subscribeSales(() => overlay.replaceLayers(buildLayers()))
    : undefined;
  const add = overlay.onAdd.bind(overlay);
  const remove = overlay.onRemove.bind(overlay);
  let releaseCentre: (() => void) | undefined;
  return Object.assign(overlay, {
    onAdd(target: LibreMap) {
      // The keyboard's one control chooses what is in the middle of the map
      // through the same pick as a press (FE-80).
      releaseCentre = bindCentre(() => {
        const centre = target.getCenter();
        const { x, y } = target.project(centre);
        press({ x, y, coordinate: [centre.lng, centre.lat] }, CENTRE_REACH_PX);
      });
      return add(target);
    },
    onRemove(target: LibreMap) {
      releaseCentre?.();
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
/** Reach of the pick in the middle of the map, which no pointer aims. */
export const CENTRE_REACH_PX = 24;

interface Press {
  x: number;
  y: number;
  /** Longitude and latitude of the pressed point of the map. */
  coordinate?: number[];
}

interface PickQuery {
  x: number;
  y: number;
  radius: number;
  layerIds: string[];
}

function rowId(object: DeckRow | undefined): string | undefined {
  return object?.featureId ?? object?.properties?.featureId;
}

/** While an area is drawn or edited, a press belongs to the drawing. */
function drawing(): boolean {
  const { phase } = getArea().session;
  return phase === 'drawing' || phase === 'editing';
}

/** A press on a feature of an open layer chooses it, and ends there. */
function pickedId(info: { object?: DeckRow }): boolean {
  const id = rowId(info.object);
  if (!id || drawing()) return false;
  publishSelection(id);
  return true;
}

/** Whether a polygon feature holds a point, by the even-odd rule over its rings. */
function holds(
  feature: Pick<LayerFeature, 'geometry' | 'ring'>,
  point: readonly [number, number],
): boolean {
  const { geometry, ring } = feature;
  const polygons =
    geometry?.type === 'Polygon'
      ? [geometry.coordinates]
      : geometry?.type === 'MultiPolygon'
        ? geometry.coordinates
        : ring
          ? [[ring]]
          : [];
  return polygons.some(
    (rings) => rings.filter((part) => insideRing(point, part)).length % 2 === 1,
  );
}

/** The outline or excluded zone of the open layers that holds a point. */
function holderOf(
  layers: readonly DrawnLayer[],
  coordinate: number[] | undefined,
): string | undefined {
  const [x, y] = coordinate ?? [];
  if (x === undefined || y === undefined) return undefined;
  for (const layer of layers)
    for (const row of [...layer.features, ...layer.notRanked])
      if (holds(row, [x, y])) return row.feature_id;
  return undefined;
}

/**
 * A press that no open layer took: a building stands over the place, or the
 * pointer missed a thin outline. The open layers answer for the same point:
 * a second pick limited to them, then the outline that holds the point. A
 * press where they have nothing leaves the present choice as it is.
 */
function pressBelow(
  pick: (query: PickQuery) => { object?: DeckRow } | null,
  layers: readonly Layer[],
  drawn: readonly DrawnLayer[],
  at: Press,
  radius: number,
): void {
  if (layers.length === 0 || drawing()) return;
  const found = pick({
    x: at.x,
    y: at.y,
    radius,
    layerIds: layers.map((layer) => layer.id),
  });
  const id = rowId(found?.object) ?? holderOf(drawn, at.coordinate);
  if (id) publishSelection(id);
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

/** Display radius of a register establishment point; a style, never a value. */
export const COMPANY_POINT_RADIUS_PX = 4;
const PATH_WIDTH_PX = 2;
/** Districts with facts but no class, on purpose: one neutral fill for all. */
const NEUTRAL_FILL_LAYERS = new Set([
  'construction_pipeline',
  'property_prices',
]);

export function deckLayers(
  layers: readonly DrawnLayer[],
  beforeId: string | null,
) {
  return layers.flatMap((layer) => [
    ...(layer.notRanked.length
      ? [
          new GeoJsonLayer({
            id: `${layer.key}:not_ranked`,
            beforeId: beforeId ?? undefined,
            loadOptions: NO_WORKER_LOAD,
            pickable: true,
            onClick: pickedId,
            filled: false,
            stroked: true,
            getLineColor: () => boundaryColor(),
            lineWidthMinPixels: OUTLINE_WIDTH_PX,
            data: {
              type: 'FeatureCollection',
              features: layer.notRanked.map((zone) => ({
                type: 'Feature' as const,
                properties: { featureId: zone.feature_id },
                geometry: mutablePolygon(
                  zone.geometry ?? {
                    type: 'Polygon',
                    coordinates: [zone.ring!],
                  },
                ),
              })),
            },
          }),
        ]
      : []),
    ...partition(layer).map((part) => {
      const common = {
        id: part.id,
        beforeId: beforeId ?? undefined,
        loadOptions: NO_WORKER_LOAD,
        pickable: true,
        onClick: pickedId,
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
                    feature.properties?.featureId === drawing ? 0 : 64,
                  ] as [number, number, number, number];
                },
              }
            : part.outline
              ? {
                  getLineColor: () => boundaryColor(),
                  getLineWidth: OUTLINE_WIDTH_PX,
                  lineWidthUnits: 'pixels' as const,
                }
              : {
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
              }
            : {
                getRadius: COMPANY_POINT_RADIUS_PX,
                getFillColor: boundaryColor(),
                radiusUnits: 'pixels' as const,
              }),
      });
    }),
  ]);
}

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
  const shownLayers = () => [
    ...layers.map((layer) => {
      const visible =
        layer.id.startsWith('night_lights:') && night !== null
          ? nightLayer(layer, night)
          : layer;
      const props = { ...visible.props, beforeId: undefined };
      return photoreal ? visible.clone(props) : visible;
    }),
    ...buildings,
    ...(photoreal ? [photoreal] : []),
    anchor,
  ];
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
  overlay.setProps({
    onClick(info) {
      // While a drawing tool holds the map, its presses belong to the drawing.
      if (map?.dragPan.isEnabled() === false) return;
      const id = pressedShape(info, layers);
      if (id) publishSelection(id);
    },
  });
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
          ({ props }) =>
            (props as { shadowEnabled?: boolean }).shadowEnabled !== false &&
            Array.isArray(props.data) &&
            props.data.length > 0,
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
