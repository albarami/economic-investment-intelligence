/**
 * T13 (S3-T31, S3-T32): the source chain of a figure of the pressed spot. A
 * chain of this read may carry a sixth key, `method_key`, of a closed list of
 * six, and the longer binding of a distance to a centre or a station. Each
 * refusal changes one field of a chain that passes. A chain of a layer is
 * read as before. Every key, figure and name is invented.
 */
import { afterEach, describe, expect, it, vi } from 'vitest';

import { pointGroups, readPointContext } from '../../src/api/point-context';
import { loadRegistryInput, POINT_METHOD_KEYS } from '../../src/api/release';
import { createRegistry } from '../../src/facts/registry';
import type { Fact, RegistryInput } from '../../src/facts/types';
import {
  areaIdOf,
  Book,
  credit,
  SPOT,
  spotAnswer,
} from '../fixtures/pressed-place';

type Row = Record<string, unknown>;
type Outcome =
  { ok: true; input: RegistryInput } | { ok: false; reason: string };

const AREA = areaIdOf(SPOT, { mode: 'distance', cutoff: 500 });
const METHODS = [
  'published_figure',
  'licences_added',
  'straight_line_distance',
  'places_in_reach',
  'centres_in_radius',
  'zone_electricity',
] as const;
/** One metric of the service for each method, with the table of its rows. */
const METRIC_OF = {
  licences_added: [
    'pub_licence_active',
    'municipality_licences_active',
    'count',
  ],
  published_figure: ['pub_parcel', 'parcel_area', 'square_metre'],
  straight_line_distance: ['pub_place', 'place_straight_distance', 'metres'],
  places_in_reach: ['pub_place', 'places_in_reach', 'count'],
  centres_in_radius: ['pub_health_centre', 'centres_in_radius', 'count'],
  zone_electricity: ['pub_zone_utility', 'ranked_ratio', 'ratio'],
} as const;

afterEach(() => vi.unstubAllGlobals());

/** The two same-origin reads of a chain, answered from the book. */
function serve(book: Book) {
  const paths: string[] = [];
  vi.stubGlobal('fetch', async (path: string) => {
    paths.push(path);
    const id = /^\/api\/facts\/(.+)\/lineage$/.exec(path)?.[1];
    const body =
      path === '/api/release' ? book.summary() : book.chains.get(id!);
    return { ok: body !== undefined, json: async () => body };
  });
  return paths;
}

function settle(reading: Promise<RegistryInput>): Promise<Outcome> {
  return reading.then(
    (input) => ({ ok: true as const, input }),
    (error: Error) => ({ ok: false as const, reason: error.message }),
  );
}

function readPoint(book: Book, facts: readonly Fact[] = book.facts) {
  serve(book);
  return settle(loadRegistryInput(facts, undefined, 'point'));
}

/** A book of one Fact with the given method; the control of each refusal. */
function one(method: (typeof METHODS)[number]) {
  const [table, metric, unit] = METRIC_OF[method];
  const book = new Book(AREA);
  const id = book.add(table, metric, 12, unit, '2024');
  return { book, id, chain: book.chains.get(id)!, fact: book.facts[0]! };
}

/** The distance to a centre: the longer binding, bound to its own row. */
function centre() {
  const book = new Book(AREA);
  const id = book.add(
    'pub_health_centre',
    'centre_distance',
    640,
    'metres',
    '2024',
    {
      feature: 'INVENTED-centre',
    },
  );
  const chain = book.chains.get(id)!;
  return {
    book,
    id,
    chain,
    binding: chain.binding as Row,
    fact: book.facts[0]!,
  };
}

describe('T13 the chain of a figure of the pressed spot', () => {
  it('names the closed list of six method keys', () => {
    expect(POINT_METHOD_KEYS).toEqual(METHODS);
  });

  it.each(METHODS)('reads a chain with the method key %s', async (method) => {
    const { book, id } = one(method);
    const outcome = await readPoint(book);
    expect(outcome).toMatchObject({ ok: true });
    if (!outcome.ok) return;
    const resolved = createRegistry(outcome.input).resolve(id);
    expect(resolved.status).toBe('ready');
    if (resolved.status !== 'ready') return;
    expect(resolved.lineage.methodKey).toBe(method);
    expect(resolved.binding.metricKey).toBe(METRIC_OF[method][1]);
  });

  it('reads the longer binding of a distance to a centre, with its feature', async () => {
    const { book, id } = centre();
    const outcome = await readPoint(book);
    expect(outcome).toMatchObject({ ok: true });
    if (!outcome.ok) return;
    const resolved = createRegistry(outcome.input).resolve(id);
    expect(resolved.status).toBe('ready');
    if (resolved.status !== 'ready') return;
    expect(resolved.lineage.methodKey).toBe('straight_line_distance');
    expect(resolved.binding.qualifiers).toEqual({
      feature_key: 'INVENTED-centre',
    });
    // The row of the centre and its date are the source's own.
    expect(resolved.sources.map((row) => row.sourceId)).toEqual([
      credit('pub_health_centre').sourceId,
    ]);
  });

  it('reads the longer binding of a count of centres, with no qualifier', async () => {
    const { book, id, chain } = one('centres_in_radius');
    expect((chain.binding as Row).calculation).toBe('MTH-127');
    const outcome = await readPoint(book);
    expect(outcome).toMatchObject({ ok: true });
    if (!outcome.ok) return;
    expect(createRegistry(outcome.input).resolve(id).status).toBe('ready');
  });

  it('reads a chain of this read that a layer has shown: five keys and no method', async () => {
    const { book, id, chain } = one('published_figure');
    delete chain.method_key;
    const outcome = await readPoint(book);
    expect(outcome).toMatchObject({ ok: true });
    if (!outcome.ok) return;
    const resolved = createRegistry(outcome.input).resolve(id);
    expect(resolved.status).toBe('ready');
    if (resolved.status === 'ready')
      expect('methodKey' in resolved.lineage).toBe(false);
  });

  const refusals: [string, (c: ReturnType<typeof centre>) => void][] = [
    ['a seventh method key', (c) => (c.chain.method_key = 'not_a_method')],
    ['a method key that is no text', (c) => (c.chain.method_key = null)],
    ['a foreign key of the chain', (c) => (c.chain.extra = 'INVENTED')],
    ['a foreign key of the binding', (c) => (c.binding.extra = 'INVENTED')],
    ['a binding without its calculation', (c) => delete c.binding.calculation],
    [
      'a binding without its version',
      (c) => delete c.binding.calculationVersion,
    ],
    [
      'a binding without the source of its row',
      (c) => delete c.binding.rowSourceId,
    ],
    [
      'a binding without the date of its row',
      (c) => delete c.binding.rowRetrievalDate,
    ],
    ['another calculation', (c) => (c.binding.calculation = 'MTH-999')],
    ['another version', (c) => (c.binding.calculationVersion = 'MTH-127-v2')],
    [
      'a wrong qualifier beside the feature',
      (c) =>
        (c.binding.qualifiers = {
          feature_key: 'INVENTED-centre',
          sex: 'female',
        }),
    ],
    [
      'a wrong qualifier in place of the feature',
      (c) => (c.binding.qualifiers = { utility: 'electricity' }),
    ],
    ['a distance without its feature', (c) => (c.binding.qualifiers = {})],
    [
      'a feature that is empty',
      (c) => (c.binding.qualifiers = { feature_key: '' }),
    ],
    [
      'the source of a neighbour as the source of the row',
      (c) => (c.binding.rowSourceId = credit('pub_rail_plan').sourceId),
    ],
    [
      'a date that is not its source’s',
      (c) => (c.binding.rowRetrievalDate = '2026-01-03'),
    ],
    [
      'a metric that has no longer binding',
      (c) => (c.binding.metricKey = 'parcel_area'),
    ],
    [
      'a method that is not the metric’s',
      (c) => (c.chain.method_key = 'published_figure'),
    ],
    ['a longer binding without a method key', (c) => delete c.chain.method_key],
    [
      'a distance whose Fact does not name the own point',
      (c) => (c.fact.input_classes = ['public']),
    ],
    [
      'a distance whose Fact names a third class',
      (c) => (c.fact.input_classes = ['public', 'user_input', 'synthetic']),
    ],
  ];

  it.each(refusals)('refuses %s', async (_, change) => {
    expect(await readPoint(centre().book)).toMatchObject({ ok: true });
    const changed = centre();
    change(changed);
    expect(await readPoint(changed.book)).toEqual({
      ok: false,
      reason: 'chain_refused',
    });
  });

  // A figure on the short binding has no row to refuse it: only the closed
  // list of the method keys stands between a foreign key and the drawer.
  it.each([
    'published_figure',
    'licences_added',
    'places_in_reach',
    'zone_electricity',
  ] as const)(
    'refuses a method key outside the closed list on a figure read as %s',
    async (method) => {
      expect(await readPoint(one(method).book)).toMatchObject({ ok: true });
      const changed = one(method);
      changed.chain.method_key = 'not_a_method';
      expect(await readPoint(changed.book)).toEqual({
        ok: false,
        reason: 'chain_refused',
      });
    },
  );

  it('refuses the qualifier of a distance on the short binding', async () => {
    expect(await readPoint(one('published_figure').book)).toMatchObject({
      ok: true,
    });
    const { book, chain } = one('published_figure');
    (chain.binding as Row).qualifiers = { feature_key: 'INVENTED-plot' };
    expect(await readPoint(book)).toEqual({
      ok: false,
      reason: 'chain_refused',
    });
  });

  it('refuses a published figure whose Fact names the own point', async () => {
    expect(await readPoint(one('published_figure').book)).toMatchObject({
      ok: true,
    });
    const { book, fact } = one('published_figure');
    fact.input_classes = ['public', 'user_input'];
    expect(await readPoint(book)).toEqual({
      ok: false,
      reason: 'chain_refused',
    });
  });

  describe('where a layer is read', () => {
    function readLayer(book: Book) {
      serve(book);
      return settle(loadRegistryInput(book.facts));
    }

    it('reads the chain of five keys as before', async () => {
      const { book, id, chain } = one('published_figure');
      delete chain.method_key;
      const outcome = await readLayer(book);
      expect(outcome).toMatchObject({ ok: true });
      if (outcome.ok)
        expect(createRegistry(outcome.input).resolve(id).status).toBe('ready');
    });

    it.each(METHODS)(
      'refuses a chain with the method key %s',
      async (method) => {
        const { book, chain, fact } = one(method);
        // The control: without the key this same chain is a layer’s.
        const plainBook = one(method);
        delete plainBook.chain.method_key;
        plainBook.fact.input_classes = ['public'];
        if (method !== 'centres_in_radius')
          expect(await readLayer(plainBook.book)).toMatchObject({ ok: true });
        fact.input_classes = ['public'];
        expect(chain.method_key).toBe(method);
        expect(await readLayer(book)).toEqual({
          ok: false,
          reason: 'chain_refused',
        });
      },
    );

    it('refuses the longer binding', async () => {
      const { book, chain, fact } = centre();
      delete chain.method_key;
      fact.input_classes = ['public'];
      expect(await readLayer(book)).toEqual({
        ok: false,
        reason: 'chain_refused',
      });
    });

    it('refuses a Fact that names the own point', async () => {
      const { book, chain } = one('straight_line_distance');
      delete chain.method_key;
      expect(await readLayer(book)).toEqual({
        ok: false,
        reason: 'chain_refused',
      });
    });
  });

  it('asks one chain for the distances of fifty places, not fifty', async () => {
    const answer = spotAnswer(AREA, { places: 50, directories: 1 });
    const read = readPointContext(answer.body);
    expect(read.kind).toBe('held');
    if (read.kind !== 'held') return;
    const groups = pointGroups(read);
    const distances = answer.ids.items.map((item) => item.distance_fact_id);
    expect(distances).toHaveLength(50);
    const paths = serve(answer.book);
    const input = await loadRegistryInput(read.facts, groups, 'point');
    const asked = paths.filter((path) =>
      distances.some((id) => path === '/api/facts/' + id + '/lineage'),
    );
    expect(asked).toEqual(['/api/facts/' + distances[0] + '/lineage']);
    const registry = createRegistry(input);
    for (const id of distances) {
      const resolved = registry.resolve(id);
      expect(resolved.status).toBe('ready');
      if (resolved.status === 'ready')
        expect(resolved.lineage.methodKey).toBe('straight_line_distance');
    }
    // One request for each pair of table and metric, and the release once.
    const pairs = new Set(
      read.facts.map((fact) => groups.get(fact)?.key ?? fact.fact_id),
    );
    expect(paths).toHaveLength(1 + pairs.size);
  });

  it('asks two chains for the distances of two directories', async () => {
    const answer = spotAnswer(AREA, { places: 50, directories: 2 });
    const read = readPointContext(answer.body);
    expect(read.kind).toBe('held');
    if (read.kind !== 'held') return;
    const distances = answer.ids.items.map((item) => item.distance_fact_id);
    const paths = serve(answer.book);
    await loadRegistryInput(read.facts, pointGroups(read), 'point');
    expect(
      paths.filter((path) =>
        distances.some((id) => path === '/api/facts/' + id + '/lineage'),
      ),
    ).toHaveLength(2);
  });

  it('keeps one chain for each distance to a centre or a station', async () => {
    const answer = spotAnswer(AREA);
    const read = readPointContext(answer.body);
    expect(read.kind).toBe('held');
    if (read.kind !== 'held') return;
    const groups = pointGroups(read);
    const own = read.facts.filter((fact) =>
      [answer.ids.centre, answer.ids.station].includes(fact.fact_id),
    );
    expect(own).toHaveLength(2);
    for (const fact of own) expect(groups.has(fact)).toBe(false);
  });
});

describe('T6 the two electricity bindings belong only to the holding zone', () => {
  const point = 'ranked_ratio';
  const layer = 'electricity_growth_class';
  function proof(
    metric: string,
    method: string | undefined,
    expected = point,
    qualifiers: Row = {},
    table = 'pub_zone_utility',
  ) {
    const book = new Book(AREA);
    const id = book.add(table, expected, 1.3, 'ratio', '2025');
    const fact = book.facts[0]!;
    const chain = book.chains.get(id)!;
    if (method === undefined) delete chain.method_key;
    else chain.method_key = method;
    Object.assign(chain.binding as Row, { metricKey: metric, qualifiers });
    serve(book);
    return settle(
      loadRegistryInput(
        [fact],
        new Map([[fact, { key: id, metricKey: expected }]]),
        'point',
      ),
    );
  }

  it.each([
    [point, 'zone_electricity', { utility: 'electricity' }],
    [layer, undefined, {}],
  ] as const)(
    'T6 opens %s with its own binding',
    async (metric, method, qualifiers) => {
      const outcome = await proof(metric, method, point, qualifiers);
      expect(outcome.ok).toBe(true);
      if (!outcome.ok) return;
      expect(outcome.input.facts[0]!.metricKey).toBe(metric);
      expect(outcome.input.lineages[0]!.methodKey).toBe(method);
      expect(outcome.input.lineages[0]!.tableName).toBe('pub_zone_utility');
    },
  );

  const refused = { ok: false, reason: 'chain_refused' };
  it.each([
    [point, undefined],
    [point, 'published_figure'],
    [layer, 'zone_electricity'],
    [layer, 'published_figure'],
    ['other', undefined],
  ] as const)('T6 refuses the wrong pair %s and %s', async (metric, method) => {
    expect(await proof(metric, method)).toEqual(refused);
  });

  it.each([
    [point, 'zone_electricity'],
    [layer, undefined],
  ] as const)('T6 refuses %s on another figure', async (metric, method) => {
    expect(
      await proof(metric, method, 'parcel_area', {}, 'pub_parcel'),
    ).toEqual(refused);
    expect(await proof(metric, method, 'parcel_area')).toEqual(refused);
  });
  it('T6 refuses the electricity method alone on a parcel', async () => {
    expect(
      await proof(
        'parcel_area',
        'zone_electricity',
        'parcel_area',
        {},
        'pub_parcel',
      ),
    ).toEqual(refused);
  });
  it('T6 refuses the outline as the table for the growth', async () => {
    expect(await proof(point, 'zone_electricity', point, {}, 'zone')).toEqual(
      refused,
    );
  });
  it.each([
    [point, 'zone_electricity', { utility: 'water' }],
    [point, 'zone_electricity', { utility: 'electricity', hour: 'eleven' }],
    [point, 'zone_electricity', { sex: 'male' }],
    [layer, undefined, { utility: 'electricity' }],
    [layer, undefined, { hour: 'eleven' }],
    ['parcel_area', 'published_figure', { utility: 'electricity' }],
  ] as const)(
    'T6 refuses unrelated qualifiers on %s (%j, %j)',
    async (metric, method, qualifiers) => {
      expect(
        await proof(
          metric,
          method,
          metric === 'parcel_area' ? metric : point,
          qualifiers,
        ),
      ).toEqual(refused);
    },
  );
});
