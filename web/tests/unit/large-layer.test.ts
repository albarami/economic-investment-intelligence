import { afterEach, describe, expect, it, vi } from 'vitest';
import { loadPublicLayer } from '../../src/api/public-layer';
import { createRegistry } from '../../src/facts/registry';
import type { Fact } from '../../src/facts/types';
import type { LayerPayload } from '../../src/stage/layers/payload';
import { makeFact, makeLineage, makeSource } from '../fixtures/facts';
import { firmsChain } from '../fixtures/opening-firms-chain';
import responses from '../fixtures/public-layer-responses.json';

afterEach(() => {
  vi.unstubAllGlobals();
});

type Answer = { facts: Fact[]; payload: LayerPayload };
const source = makeSource();
const tableName = makeLineage().tableName;

function reply(fact: Fact, metricKey: string) {
  return {
    fact_id: fact.fact_id,
    release_id: fact.release_id,
    lineage: makeLineage({
      lineageId: fact.lineage_ref,
      releaseId: fact.release_id,
    }),
    sources: [{ ...source, publisherPage: null }],
    binding: { metricKey, presentation: 'ordinary', qualifiers: {} },
  };
}

function serve(
  body: Answer,
  chains: Map<string, ReturnType<typeof reply>>,
  onChain?: (count: number) => void,
) {
  const releaseId = body.facts[0]!.release_id;
  const release = {
    ...firmsChain().release,
    release_id: releaseId,
    tables: [{ releaseId, tableName }],
    artefacts: [],
  };
  const paths: string[] = [];
  const ids: string[] = [];
  vi.stubGlobal('fetch', async (path: string) => {
    paths.push(path);
    const id = /^\/api\/facts\/([^/]+)\/lineage$/.exec(path)?.[1];
    if (id) {
      ids.push(id);
      onChain?.(ids.length);
    }
    const value = id
      ? chains.get(id)
      : path === '/api/release'
        ? release
        : path.startsWith('/api/layers/')
          ? body
          : undefined;
    return { ok: value !== undefined, json: async () => value };
  });
  return { paths, ids };
}

async function fixture(key: keyof typeof responses) {
  const body = structuredClone(responses[key]) as unknown as Answer;
  const features = body.payload.layers[0]!.features;
  const chains = new Map(
    body.facts.map((fact) => {
      const feature = features.find((row) => row.fact_id === fact.fact_id);
      const count = features.some(
        (row) => row.deal_count_fact_id === fact.fact_id,
      );
      const published = features.some(
        (row) => row.published_price_fact_id === fact.fact_id,
      );
      return [
        fact.fact_id,
        reply(
          fact,
          feature?.metric_key ??
            (published
              ? 'guide_price_published'
              : count
                ? 'district_sale_count'
                : 'fdi_field'),
        ),
      ];
    }),
  );
  const { ids } = serve(body, chains);
  const result = await loadPublicLayer(key);
  if (key === 'land_prices') {
    expect(ids).toHaveLength(2);
    expect(ids).toEqual([
      features[0]!.fact_id,
      features[0]!.published_price_fact_id,
    ]);
  }
  const { registry, ...members } = result;
  Reflect.deleteProperty(members, 'status');
  return {
    ...members,
    registry: body.facts.map(({ fact_id }) => ({
      resolved: registry.resolve(fact_id),
      parents: registry.directionReferencers(fact_id),
    })),
  };
}

// The old client bindings, plus the published companion of each guide price.
const metrics = {
  public_places: Array(3).fill('place_listing'),
  land_prices: Array(12)
    .fill(['guide_price_class', 'guide_price_published'])
    .flat(),
  rail_plan: ['rail_feature'],
  health_centres: ['health_centre_name'],
  zoning: ['permitted_use'],
  commercial_points: ['poi_category'],
  address_points: ['address_zone'],
  parcels: ['parcel_area'],
  landmarks: ['landmark_name'],
  fdi_projects: ['fdi_field', 'fdi_company'],
  property_prices: Array(17)
    .fill(['district_sale', 'district_sale_count'])
    .flat(),
  night_lights: Array(4).fill('radiance_class'),
  zone_electricity_growth: Array(5).fill('electricity_growth_class'),
};
for (const key of Object.keys(responses) as (keyof typeof responses)[]) {
  it(`preserves every member and resolution of ${key}`, async () => {
    const { facts, payload } = responses[key];
    const releaseId = facts[0]!.release_id;
    const table = { releaseId, tableName: 'sample_counts' };
    const bindings = facts.map((fact, i) => ({
      fact,
      metricKey: metrics[key][i],
      presentation: 'ordinary',
      qualifiers: {},
    }));
    const lineages = facts.map((fact) =>
      makeLineage({
        factId: fact.fact_id,
        lineageId: fact.lineage_ref,
        releaseId,
      }),
    );
    const sources = [{ ...makeSource(), publisherPage: null }];
    expect(await fixture(key)).toStrictEqual({
      payload,
      input: {
        facts: bindings,
        releases: [{ releaseId }],
        tables: [table],
        lineages,
        sources,
      },
      registry: bindings.map((binding, i) => ({
        resolved: {
          status: 'ready',
          binding,
          lineage: lineages[i],
          sources,
          table,
          display: 'value',
        },
        parents: [],
      })),
    });
  });
}

const size = 10_000;

function invented(count: number, projects = false) {
  const body = structuredClone(
    projects ? responses.fdi_projects : responses.public_places,
  ) as unknown as Answer;
  const layer = body.payload.layers[0]!;
  const feature = layer.features[0]!;
  const chains = new Map<string, ReturnType<typeof reply>>();
  const facts: Fact[] = [];
  const first = new Map<string, string>();
  function add(metric: string) {
    const suffix = facts.length.toString(16).padStart(4, '0');
    const fact_id = 'f_' + 'ab'.repeat(14) + suffix;
    const fact = makeFact({ fact_id });
    facts.push(fact);
    chains.set(fact_id, reply(fact, metric));
    if (!first.has(metric)) first.set(metric, fact_id);
    return fact_id;
  }
  const reference = () => ({
    kind: 'reference' as const,
    recordId: add('fdi_field'),
    referenceKind: 'calendar_date' as const,
    value: '2025-01-02',
  });
  layer.features = Array.from({ length: count }, (_, index) => {
    const row = {
      ...feature,
      feature_id: 'INVENTED-feature-' + index,
      fact_id: add(feature.metric_key),
    };
    if (!projects) return row;
    return {
      ...row,
      capex_fact_id: add('fdi_capex'),
      jobs_fact_id: add('fdi_jobs'),
      lon_fact_id: add('fdi_location'),
      lat_fact_id: add('fdi_location'),
      source_zone_fact_id: add('accident_source_zone'),
      field_segments: { company: [reference()] },
      announced: { ...feature.announced!, recordId: add('fdi_field') },
    };
  });
  if (projects)
    body.payload.filter_options = {
      sector: [{ key: 'INVENTED-sector', label: [reference(), reference()] }],
      source_country: [],
      period: [],
      stated_location: [],
    };
  layer.source_chain_fact_id = facts[0]!.fact_id;
  body.facts = facts;
  return { body, layer, facts, chains, first };
}

it.each([
  ['public_places', size, 1],
  ['fdi_projects', 600, 6],
] as const)(
  'requests only the first fact of each group in %s',
  async (key, count, groups) => {
    const { body, chains, first, facts } = invented(
      count,
      key === 'fdi_projects',
    );
    const { paths, ids } = serve(body, chains, (n) => {
      // Stop at the first excess request, even on a quadratic implementation.
      expect(n).toBeLessThanOrEqual(groups);
    });
    const { input } = await loadPublicLayer(key);
    expect(paths.filter((p) => p === '/api/release')).toHaveLength(1);
    expect(ids).toHaveLength(groups);
    expect(ids).toEqual([...first.values()]);
    expect(input.lineages.map((line) => line.factId)).toEqual(
      facts.map((fact) => fact.fact_id),
    );
    expect(input.facts.map((row) => row.metricKey)).toEqual(
      facts.map((fact) => chains.get(fact.fact_id)!.binding.metricKey),
    );
  },
);

it('loads, indexes and resolves with fewer than forty reads per fact', async () => {
  const { body, facts, chains } = invented(size);
  let reads = 0;
  function count() {
    reads += 1;
    if (reads >= 40 * size) expect(reads).toBeLessThan(40 * size);
  }
  // Array.map preserves the subclass, so reads while comparing parsed
  // source ID lists count too. Track row reads even after shallow copies.
  class Counted<T> extends Array<T> {
    constructor(...args: T[]) {
      super(...args);
      return new Proxy(this, {
        get(target, key, receiver) {
          if (typeof key === 'string' && /^\d+$/.test(key)) count();
          return Reflect.get(target, key, receiver);
        },
      });
    }
  }
  for (const chain of chains.values())
    chain.lineage.sourceIds = new Counted(...chain.lineage.sourceIds);
  body.facts = new Counted(
    ...facts.map((fact) => ({
      ...fact,
      get fact_id() {
        count();
        return fact.fact_id;
      },
    })),
  );
  serve(body, chains);
  const { input } = await loadPublicLayer('public_places');
  const registry = createRegistry({
    ...input,
    facts: new Counted(...input.facts),
    lineages: new Counted(
      ...input.lineages.map((row) => ({
        ...row,
        get lineageId() {
          count();
          return row.lineageId;
        },
      })),
    ),
  });
  let resolved = 0;
  for (const fact of facts)
    if (registry.resolve(fact.fact_id).status === 'ready') resolved += 1;
  expect(resolved).toBe(size);
  expect(reads).toBeGreaterThan(0);
  expect(reads).toBeLessThan(40 * size);
}, 20_000);

it.each([
  'lineage',
  'release',
  'extra key',
  'id',
  'provenance',
  'input class',
  'empty classes',
  'metric',
  'source',
] as const)('refuses a group with a wrong %s', async (cut) => {
  const { body, facts, chains, layer } = invented(2);
  const other = facts[1]!;
  const first = chains.get(facts[0]!.fact_id)!;
  if (cut === 'lineage') other.lineage_ref = 'INVENTED-foreign';
  if (cut === 'release') other.release_id = 'INVENTED-other';
  if (cut === 'extra key') Object.assign(other, { unexpected: true });
  if (cut === 'id') {
    other.fact_id = 'INVENTED-invalid';
    layer.features[1]!.fact_id = other.fact_id;
  }
  if (cut === 'provenance') other.provenance = 'suppressed';
  if (cut === 'input class') other.input_classes = ['user_input'];
  if (cut === 'empty classes') other.input_classes = [];
  if (cut === 'metric') first.binding.metricKey = 'rail_feature';
  if (cut === 'source') first.sources = [];
  const { ids } = serve(body, chains);
  await expect(loadPublicLayer('public_places')).rejects.toThrow(
    /^chain_refused$/,
  );
  if (cut === 'id') expect(ids).not.toContain(other.fact_id);
});

describe('property sales', () => {
  function sales() {
    const body = structuredClone(
      responses.property_prices,
    ) as unknown as Answer;
    const rows = body.payload.layers[0]!.features;
    const chains = new Map(
      rows.flatMap((row) =>
        (
          [
            [row.fact_id, 'district_sale'],
            [row.deal_count_fact_id, 'district_sale_count'],
          ] as const
        ).map(([id, metric]) => {
          const fact = body.facts.find((item) => item.fact_id === id)!;
          return [fact.fact_id, reply(fact, metric)] as const;
        }),
      ),
    );
    return { body, rows, chains };
  }

  it('asks once for prices and once for counts per sale series', async () => {
    const { body, rows, chains } = sales();
    expect(rows.length).toBeGreaterThan(1);
    expect(new Set(body.facts.map((fact) => fact.lineage_ref)).size).toBe(2);
    const { ids } = serve(body, chains);
    const { registry } = await loadPublicLayer('property_prices');
    const monthly = rows.find(
      (row) => row.series === 'residential_unit_sales',
    )!;
    expect(ids).toEqual([
      rows[0]!.fact_id,
      rows[0]!.deal_count_fact_id,
      monthly.fact_id,
      monthly.deal_count_fact_id,
    ]);
    for (const row of rows) {
      const count = registry.resolve(row.deal_count_fact_id!);
      expect(count.status).toBe('ready');
      if (count.status === 'ready')
        expect(count.binding.metricKey).toBe('district_sale_count');
    }
  });

  it('refuses a deal count whose chain names the price', async () => {
    const { body, rows, chains } = sales();
    chains.get(rows[0]!.deal_count_fact_id!)!.binding.metricKey =
      'district_sale';
    serve(body, chains);
    await expect(loadPublicLayer('property_prices')).rejects.toThrow(
      /^chain_refused$/,
    );
  });
});

it('rechecks a changed group member before requesting another chain', async () => {
  const { body, facts, chains, layer } = invented(3);
  const last = facts[2]!.fact_id;
  layer.features.pop();
  const { ids } = serve(body, chains, () => {
    facts[1]!.lineage_ref = 'INVENTED-changed-while-awaiting';
  });
  await expect(loadPublicLayer('public_places')).rejects.toThrow(
    /^chain_refused$/,
  );
  expect(ids).not.toContain(last);
});

it.each(['unbound', 'ambiguous', 'venue_busyness_index'] as const)(
  'keeps a separate chain for each %s fact',
  async (kind) => {
    const { body, facts, chains, layer } = invented(2);
    if (kind === 'unbound') layer.features.splice(1);
    if (kind === 'ambiguous') {
      const id = facts[1]!.fact_id;
      Object.assign(layer.features[0]!, {
        capex_fact_id: id,
        jobs_fact_id: id,
      });
      layer.features[1]!.capex_fact_id = id;
    }
    if (kind === 'venue_busyness_index') {
      for (const feature of layer.features) feature.metric_key = kind;
      for (const chain of chains.values()) chain.binding.metricKey = kind;
    }
    const { ids } = serve(body, chains);
    await loadPublicLayer('public_places');
    expect(ids).toEqual(facts.map((f) => f.fact_id));
  },
);

it('refuses a chain whose source is absent from the whole answer', async () => {
  const { body, chains } = invented(1);
  chains.get(body.facts[0]!.fact_id)!.sources = [];
  serve(body, chains);
  await expect(loadPublicLayer('public_places')).rejects.toThrow(
    /^chain_refused$/,
  );
});

it.each(['lineage', 'source'] as const)(
  'refuses a conflicting %s across distinct groups',
  async (kind) => {
    const { body, facts, chains, layer } = invented(2);
    layer.features.pop();
    const next = chains.get(facts[1]!.fact_id)!;
    if (kind === 'lineage') next.lineage.method = 'INVENTED-other';
    else
      next.sources = [
        { ...makeSource({ publisher: 'INVENTED-other' }), publisherPage: null },
      ];
    serve(body, chains);
    await expect(loadPublicLayer('public_places')).rejects.toThrow(
      /^chain_refused$/,
    );
  },
);

it('prefers the first matching IDs and a fact-specific line over a default', () => {
  const fact = makeFact();
  const binding = { fact, presentation: 'ordinary' as const, metricKey: 'a' };
  const specific = makeLineage({ factId: fact.fact_id });
  const table = { tableName, releaseId: fact.release_id };
  const registry = createRegistry({
    facts: [binding, { ...binding, metricKey: 'b' }],
    releases: [{ releaseId: fact.release_id }],
    tables: [table],
    lineages: [
      makeLineage({ method: 'INVENTED-default' }),
      specific,
      { ...specific, method: 'INVENTED-later' },
    ],
    sources: [source, makeSource({ publisher: 'INVENTED-later' })],
  });
  expect(registry.resolve(fact.fact_id)).toStrictEqual({
    status: 'ready',
    binding,
    lineage: specific,
    sources: [source],
    table,
    display: 'value',
  });
});
