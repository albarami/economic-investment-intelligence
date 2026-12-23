// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import type { Fact, FactRegistry } from '../../src/facts/registry';
import {
  COMPANY_POINT_RADIUS_PX,
  deckLayers,
} from '../../src/stage/layers/overlay';
import type { LayerPayload } from '../../src/stage/layers/payload';
import {
  boundaryColor,
  fillColor,
  pointRadiusPx,
} from '../../src/stage/layers/ramp';
import { acceptPayload } from '../../src/stage/layers/refuse';
import { fcPayload, fcRegistry } from '../fixtures/fc-firms';
import { layerRegistry } from '../fixtures/layer-registry';
import { basePayload, CHAIN_ID, GAZETTEER_POINT } from '../fixtures/layers';
import responses from '../fixtures/public-layer-responses.json';
import { routeRegistry } from '../fixtures/public-route-registry';
import { sourceGeometries } from '../fixtures/source-geometries';

type Body = { payload: LayerPayload; facts: Fact[] };
const routes = structuredClone(responses) as unknown as Record<string, Body>;
// The rail route has a station only. Add the LineString fixture to it.
const rail = routes.rail_plan!.payload.layers[0]!;
rail.features.push({
  feature_id: 'rail_plan:invented-line',
  metric_key: 'rail_feature',
  subject: 'geometry',
  provenance: 'public',
  geometry_kind: 'line',
  geometry: sourceGeometries[1],
});
const projects = routes.fdi_projects!.payload;
projects.gazetteer_points = [GAZETTEER_POINT];
projects.layers[0]!.features[0]!.place_key = GAZETTEER_POINT;

function marks(payload: LayerPayload, facts: FactRegistry, id: string) {
  const result = acceptPayload(payload, facts);
  if (!result.ok) throw new Error(result.code);
  const layer = deckLayers(result.draw.layers, null).find((l) => l.id === id);
  expect(layer?.props.pickable).toBe(true);
  expect(layer?.props.data).not.toHaveLength(0);
  return layer!.props;
}

describe.each([
  ['dark', '#66758a', [0x66, 0x75, 0x8a, 255]],
  ['light', '#75716a', [0x75, 0x71, 0x6a, 255]],
] as const)('D marks in %s', (_theme, token, colour) => {
  beforeEach(() => {
    document.documentElement.style.setProperty('--eii-map-boundary', token);
    expect(boundaryColor()).toEqual(colour);
  });

  afterEach(() => {
    document.documentElement.style.removeProperty('--eii-map-boundary');
  });

  for (const { payload, facts } of Object.values(routes)) {
    for (const { key, features } of payload.layers) {
      const kinds = new Set(features.map((row) => row.geometry_kind));
      if (kinds.has('point')) {
        it(`draws ${key} points at the neutral pixel radius`, () => {
          const registry = routeRegistry({ payload, facts });
          const props = marks(payload, registry, `${key}:ScatterplotLayer`);
          expect(props.getRadius).toBe(COMPANY_POINT_RADIUS_PX);
          expect(props.radiusUnits).toBe('pixels');
          expect(props.getFillColor).toEqual(boundaryColor());
        });
      }
      if (kinds.has('line')) {
        it(`draws ${key} paths at a uniform two-pixel width`, () => {
          const registry = routeRegistry({ payload, facts });
          const props = marks(payload, registry, `${key}:PathLayer`);
          expect(props.getWidth).toBe(2);
          expect(props.widthUnits).toBe('pixels');
          expect(props.getColor).toEqual(boundaryColor());
        });
      }
    }
  }

  it('keeps the company point style', () => {
    const payload = basePayload();
    const layer = payload.layers[0]!;
    layer.key = 'company_points';
    const metric = 'register_company_point';
    Object.assign(layer.features[0]!, {
      feature_id: 'company_points:invented',
      metric_key: metric,
      subject: 'business',
      position: [1, 2],
    });
    const facts = layerRegistry([
      { id: CHAIN_ID, metric, table: 'pub_register_company' },
    ]);
    const props = marks(payload, facts, 'company_points:ScatterplotLayer');
    expect(props.getRadius).toBe(COMPANY_POINT_RADIUS_PX);
    expect(props.radiusUnits).toBe('pixels');
    expect(props.getFillColor()).toEqual(boundaryColor());
  });

  it('keeps the tower point classes', () => {
    const props = marks(
      fcPayload(),
      fcRegistry(),
      'fc_firms_per_tower:ScatterplotLayer',
    );
    expect(props.radiusUnits).toBe('pixels');
    for (const classId of ['band_low', 'band_mid_low']) {
      expect(props.getRadius({ classId })).toBe(pointRadiusPx(classId));
      expect(props.getFillColor({ classId })).toEqual(fillColor(classId));
    }
  });
});
