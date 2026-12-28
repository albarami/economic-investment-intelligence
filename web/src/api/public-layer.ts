import type { Fact } from '../facts/types';
import {
  createRegistry,
  type FactRegistry,
  type RegistryInput,
} from '../facts/registry';
import {
  guideSlots,
  type LayerPayload,
  type TextSegment,
} from '../stage/layers/payload';
import { editionFetch } from './edition';
import { loadRegistryInput } from './release';

export type PublicLayerKey =
  | 'zone_electricity_growth'
  | 'parcels'
  | 'night_lights'
  | 'land_prices'
  | 'public_places'
  | 'rail_plan'
  | 'health_centres'
  | 'zoning'
  | 'commercial_points'
  | 'address_points'
  | 'landmarks'
  | 'fdi_projects'
  | 'property_prices'
  | 'construction_pipeline'
  | 'company_points';

/** Mirror the mounted layer's companion slots. A conflict stays ambiguous. */
function layerGroups(facts: readonly Fact[], payload: LayerPayload) {
  const slots = new Map<string, string | null>();
  function name(id: string | undefined, metric: string) {
    if (!id) return;
    const previous = slots.get(id);
    slots.set(
      id,
      previous === undefined || previous === metric ? metric : null,
    );
  }
  function references(segments: readonly TextSegment[]) {
    for (const part of segments)
      if (part.kind === 'reference') name(part.recordId, 'fdi_field');
  }
  for (const layer of payload.layers) {
    if (layer.key === 'land_prices' && Array.isArray(layer.not_ranked))
      for (const zone of layer.not_ranked) {
        if (!Array.isArray(zone?.use_states)) continue;
        for (const state of zone.use_states)
          if (state?.reason_key === 'range_published')
            for (const slot of guideSlots(state)) name(slot.id, slot.metric);
      }
    for (const feature of layer.features) {
      name(feature.fact_id, feature.metric_key);
      name(feature.capex_fact_id, 'fdi_capex');
      name(feature.jobs_fact_id, 'fdi_jobs');
      name(feature.deal_count_fact_id, 'district_sale_count');
      name(feature.published_price_fact_id, 'guide_price_published');
      name(feature.lon_fact_id, 'fdi_location');
      name(feature.lat_fact_id, 'fdi_location');
      if (
        'source_zone_fact_id' in feature &&
        typeof feature.source_zone_fact_id === 'string'
      )
        name(feature.source_zone_fact_id, 'accident_source_zone');
      for (const segments of Object.values(feature.field_segments ?? {}))
        references(segments);
      name(feature.announced?.recordId, 'fdi_field');
    }
  }
  for (const options of Object.values(payload.filter_options ?? {}))
    for (const option of options)
      if (typeof option !== 'string') references(option.label);

  const groups = new Map<Fact, { key: string; metricKey: string }>();
  for (const fact of facts) {
    const metricKey = slots.get(fact?.fact_id);
    // These two keep one request for each fact: a row's own date, and the firms' own chains.
    if (
      !metricKey ||
      metricKey === 'venue_busyness_index' ||
      metricKey === 'firms_per_tower'
    )
      continue;
    groups.set(fact, {
      key: JSON.stringify([fact.lineage_ref, metricKey]),
      metricKey,
    });
  }
  return groups;
}

export function loadPublicLayer(
  key: PublicLayerKey | 'fc_firms_per_tower',
  selection?: { month_key?: string; area_id?: string },
) {
  const controller = new AbortController();
  const query = new URLSearchParams(selection).toString();
  const path = '/api/layers/' + key + (query ? '?' + query : '');
  return Object.assign(readLayer(path, controller.signal), {
    abort: () => controller.abort(),
  });
}

async function readLayer(
  path: string,
  signal: AbortSignal,
): Promise<{
  payload: LayerPayload;
  registry: FactRegistry;
  input: RegistryInput;
  status: 'ok' | 'NO_DATA';
}> {
  const response = await editionFetch(path, {
    credentials: 'same-origin',
    redirect: 'error',
    signal,
  });
  if (!response.ok) throw new Error('layer_refused');
  const body = (await response.json()) as {
    facts: Fact[];
    payload: LayerPayload;
    status: 'ok' | 'NO_DATA';
    coverage_report: unknown;
  };
  if (
    Object.keys(body).sort().join() !==
      ['coverage_report', 'facts', 'payload', 'status'].join() ||
    !Array.isArray(body.facts) ||
    !['ok', 'NO_DATA'].includes(body.status)
  )
    throw new Error('layer_refused');
  const input = await loadRegistryInput(
    body.facts,
    layerGroups(body.facts, body.payload),
    'layer',
    signal,
  );
  const registry = createRegistry(input);
  return { payload: body.payload, registry, input, status: body.status };
}
