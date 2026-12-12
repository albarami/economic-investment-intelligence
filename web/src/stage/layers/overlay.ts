/**
 * Interleaved deck overlay. Layers sit before the first label layer.
 * Nothing here requests a tile or a layer route.
 */
import { MapLibreOverlay } from '@deck.gl/maplibre';
import { H3HexagonLayer } from '@deck.gl/geo-layers';
import { GeoJsonLayer, PathLayer, ScatterplotLayer } from '@deck.gl/layers';
import type { LayerSpecification, StyleSpecification } from 'maplibre-gl';

import type { FactRegistry } from '../../facts/registry';
import type { LayerFeature, LayerPayload } from './payload';
import { boundaryColor, fillColor, OUTLINE_WIDTH_PX } from './ramp';
import { geometryDeckType } from './checks';
import { acceptPayload, OUTLINE_LAYER_KEYS, type DrawnLayer } from './refuse';
import { publishSelection } from './selection';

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
  geometry: {
    type: 'Polygon';
    coordinates: readonly (readonly (readonly [number, number])[])[];
  };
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
  payload: LayerPayload,
  beforeId: string | null,
  registry?: FactRegistry,
) {
  if (!registry) return new MapLibreOverlay({ interleaved: true, layers: [] });
  const accepted = acceptPayload(payload, registry);
  const layers = accepted.ok ? deckLayers(accepted.draw.layers, beforeId) : [];
  return new MapLibreOverlay({ interleaved: true, layers });
}

export function pointRows(features: readonly LayerFeature[]): DrawnPoint[] {
  return features.flatMap((feature) =>
    feature.position
      ? [
          {
            position: feature.position,
            featureId: feature.feature_id,
            classId: feature.class_id ?? '',
          },
        ]
      : [],
  );
}

export function pathRows(features: readonly LayerFeature[]): DrawnPath[] {
  return features.flatMap((feature) =>
    feature.path ? [{ path: feature.path, featureId: feature.feature_id }] : [],
  );
}

export function polygonRows(features: readonly LayerFeature[]): DrawnPolygon[] {
  return features.flatMap((feature) =>
    feature.ring
      ? [
          {
            type: 'Feature' as const,
            properties: {
              id: feature.feature_id,
              featureId: feature.feature_id,
              classId: feature.class_id ?? '',
            },
            geometry: {
              type: 'Polygon' as const,
              coordinates: [feature.ring],
            },
          },
        ]
      : [],
  );
}

const NO_WORKER_LOAD = { worker: false };

interface DeckRow {
  featureId?: string;
  classId?: string;
  properties?: { featureId?: string; classId?: string };
}

function pickedId(info: { object?: DeckRow }): void {
  const object = info.object;
  const id = object?.featureId ?? object?.properties?.featureId;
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

function deckLayers(layers: readonly DrawnLayer[], beforeId: string | null) {
  return layers.flatMap((layer) =>
    partition(layer).map((part) => {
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
          data: pathRows(part.features).map((row) => ({
            path: row.path.map((pair) => [pair[0], pair[1]]),
            featureId: row.featureId,
          })),
        });
      }
      if (part.layerType === 'GeoJsonLayer') {
        return new GeoJsonLayer({
          ...common,
          data: {
            type: 'FeatureCollection',
            features: polygonRows(part.features).map((feature) => ({
              type: 'Feature' as const,
              properties: feature.properties,
              geometry: {
                type: 'Polygon' as const,
                coordinates: feature.geometry.coordinates.map((ring) =>
                  ring.map((pair) => [pair[0], pair[1]]),
                ),
              },
            })),
          },
          filled: !part.outline,
          stroked: true,
          lineWidthMinPixels: OUTLINE_WIDTH_PX,
          ...(part.outline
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
      return new ScatterplotLayer({
        ...common,
        data: pointRows(part.features),
        getPosition: (row: DrawnPoint) => row.position,
        filled: true,
        stroked: false,
      });
    }),
  );
}
