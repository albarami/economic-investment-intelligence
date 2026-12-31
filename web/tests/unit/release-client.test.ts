import { describe, expect, it, vi } from 'vitest';
import { loadRegistryInput, sourceRow } from '../../src/api/release';
import { createRegistry } from '../../src/facts/registry';
import { readBuildingHeights } from '../../src/stage/buildings3d';
import { heightsBody } from '../fixtures/building-heights';
import { completeInput, makeSource, twoSourceInput } from '../fixtures/facts';

function transport() {
  const input = completeInput();
  const fact = input.facts[0]!.fact;
  // HTTP projections use the same existing registry types, no manufactured links.
  const release: Record<string, unknown> = {
    release_id: fact.release_id,
    release_kind: 'public_only',
    rules_version_id: 'INVENTED-rules',
    tables: input.tables,
    artefacts: [
      {
        releaseId: fact.release_id,
        path: 'INVENTED/artefact.bin',
        sha256: 'ab'.repeat(32),
      },
    ],
    hour_keys: [],
    day_keys: [],
    month_keys: [],
    basemap_url: null,
  };
  const binding = input.facts[0]!;
  const chain = {
    fact_id: fact.fact_id,
    release_id: fact.release_id,
    lineage: input.lineages[0],
    sources: input.sources.map((row) => ({ ...row, publisherPage: null })),
    binding: {
      metricKey: binding.metricKey,
      presentation: binding.presentation,
      qualifiers: {},
    },
  };
  const requests: string[] = [];
  vi.stubGlobal('fetch', async (path: string) => {
    requests.push(path);
    return {
      ok: true,
      json: async () => (path === '/api/release' ? release : chain),
    };
  });
  return { input, fact, release, chain, requests };
}

describe('mounted registry transport', () => {
  it.each([null, 'https://publisher.invalid/guide'])(
    'T6 keeps a lineage page %s',
    async (publisherPage) => {
      const { fact, chain } = transport();
      Object.assign(chain.sources[0]!, { publisherPage });
      try {
        expect((await loadRegistryInput([fact])).sources).toEqual(
          chain.sources,
        );
      } finally {
        vi.unstubAllGlobals();
      }
    },
  );

  it.each([
    undefined,
    'javascript:alert()',
    'http://publisher.invalid/guide',
    'https://name@[2001:db8::1]/',
    'https://:pwd@[2001:db8::1]/',
    'https://@publisher.invalid/',
    'https://publisher.invalid/page here',
    'https://publisher.invalid:0/guide',
    'https:///guide',
    '',
    false,
  ])('T6 refuses a missing or invalid page %s', async (publisherPage) => {
    const { fact, chain } = transport();
    const source = chain.sources[0]!;
    if (publisherPage === undefined)
      Reflect.deleteProperty(source, 'publisherPage');
    else Object.assign(source, { publisherPage });
    try {
      await expect(loadRegistryInput([fact])).rejects.toThrow(
        /^chain_refused$/,
      );
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it('T6 refuses publisherPage on ordinary credit rows', () => {
    const row = { ...makeSource(), publisherPage: null };
    expect(() => sourceRow(row)).toThrow(/^chain_refused$/);
    const heights = heightsBody();
    Object.assign(heights.sources[0]!, { publisherPage: null });
    expect(readBuildingHeights(heights)).toEqual({
      ok: false,
      reason: 'heights_chain',
    });
  });

  it('gets each chain from the two same-origin paths with its emitted binding', async () => {
    const { fact, requests } = transport();
    const input = await loadRegistryInput([fact]);
    expect(createRegistry(input).resolve(fact.fact_id).status).toBe('ready');
    expect(requests).toEqual([
      '/api/release',
      '/api/facts/' + fact.fact_id + '/lineage',
    ]);
    vi.unstubAllGlobals();
  });
  it.each([
    'unknown',
    'foreign',
    'metric',
    'table',
    'method',
    'version',
    'source',
    'publisher',
    'dataset',
    'licence',
    'date',
    'hash',
    'kind',
    'class',
    'fact',
    'fact_extra',
    'release_extra',
    'source_extra',
    'lineage_extra',
    'binding_extra',
  ] as const)(
    'refuses a %s violation without a guessed source or zero',
    async (cut) => {
      const { fact, chain, release } = transport();
      if (cut === 'fact_extra') Object.assign(fact, { extra: 'INVENTED' });
      if (cut === 'release_extra')
        Object.assign(release, { extra: 'INVENTED' });
      if (cut === 'source_extra')
        Object.assign(chain.sources[0]!, { extra: 'INVENTED' });
      if (cut === 'lineage_extra')
        Object.assign(chain.lineage!, { extra: 'INVENTED' });
      if (cut === 'binding_extra')
        Object.assign(chain.binding, { extra: 'INVENTED' });
      if (cut === 'unknown') Object.assign(chain, { unknown: 'INVENTED' });
      if (cut === 'foreign') chain.release_id = 'INVENTED-foreign';
      if (cut === 'metric') chain.binding.metricKey = '';
      if (cut === 'table')
        chain.lineage = { ...chain.lineage!, tableName: 'INVENTED-foreign' };
      if (cut === 'method') chain.lineage = { ...chain.lineage!, method: '' };
      if (cut === 'version')
        chain.lineage = { ...chain.lineage!, methodVersion: '' };
      if (cut === 'source') chain.sources = [];
      if (cut === 'publisher')
        chain.sources = chain.sources.map((s) => ({ ...s, publisher: '' }));
      if (cut === 'dataset')
        chain.sources = chain.sources.map((s) => ({ ...s, datasetOrPage: '' }));
      if (cut === 'licence')
        chain.sources = chain.sources.map((s) => ({
          ...s,
          licenceOrTerms: '',
        }));
      if (cut === 'date')
        chain.sources = chain.sources.map((s) => ({ ...s, retrievalDate: '' }));
      if (cut === 'hash')
        chain.sources = chain.sources.map((s) => ({ ...s, sha256: '' }));
      if (cut === 'kind')
        chain.sources = chain.sources.map((s) => ({
          ...s,
          kind: 'synthetic_feed',
        }));
      if (cut === 'class') fact.input_classes = ['synthetic'];
      if (cut === 'fact') fact.fact_id = '../INVENTED';
      void release;
      await expect(loadRegistryInput([fact])).rejects.toThrow();
      vi.unstubAllGlobals();
    },
  );
});

it.each(['lineage', 'source'] as const)(
  'refuses conflicting %s records with the same identity',
  async (kind) => {
    const { fact, chain, release } = transport();
    const second = { ...fact, fact_id: 'f_' + 'cd'.repeat(16) };
    vi.stubGlobal('fetch', async (path: string) => {
      const next = structuredClone(chain);
      if (path.includes(second.fact_id)) {
        next.fact_id = second.fact_id;
        if (kind === 'lineage')
          next.lineage = { ...next.lineage!, method: 'INVENTED-other' };
        else
          next.sources = next.sources.map((s) => ({
            ...s,
            sha256: 'ef'.repeat(32),
          }));
      }
      return {
        ok: true,
        json: async () => (path === '/api/release' ? release : next),
      };
    });
    await expect(loadRegistryInput([fact, second])).rejects.toThrow();
    vi.unstubAllGlobals();
  },
);

it('keeps row citations bound to each fact when a stored lineage is shared', async () => {
  const { fact, chain, release } = transport();
  const second = { ...fact, fact_id: 'f_' + 'cd'.repeat(16) };
  vi.stubGlobal('fetch', async (path: string) => {
    const next = structuredClone(chain);
    const other = path.includes(second.fact_id);
    next.fact_id = other ? second.fact_id : fact.fact_id;
    next.lineage = {
      ...next.lineage!,
      rowRetrievalDate: other ? '2026-02-02' : '2026-01-02',
      providerUpdatedOn: null,
    };
    return {
      ok: true,
      json: async () => (path === '/api/release' ? release : next),
    };
  });
  const registry = createRegistry(await loadRegistryInput([fact, second]));
  const left = registry.resolve(fact.fact_id);
  const right = registry.resolve(second.fact_id);
  expect(left.status === 'ready' && left.lineage.rowRetrievalDate).toBe(
    '2026-01-02',
  );
  expect(right.status === 'ready' && right.lineage.rowRetrievalDate).toBe(
    '2026-02-02',
  );
  vi.unstubAllGlobals();
});

const BASEMAP_TILES = '/tiles/basemap.pmtiles';

function artefact(release: Record<string, unknown>): Record<string, unknown> {
  const rows = release.artefacts;
  if (!Array.isArray(rows) || rows[0] === undefined) throw new Error('fixture');
  return rows[0] as Record<string, unknown>;
}

async function expectChainRefused(
  change: (release: Record<string, unknown>) => void,
): Promise<void> {
  const { fact, release } = transport();
  change(release);
  await expect(loadRegistryInput([fact])).rejects.toThrow('chain_refused');
  vi.unstubAllGlobals();
}

describe('nine-key release summary', () => {
  it('accepts a nine-key release summary with an artefact row and basemap_url null', async () => {
    const { fact } = transport();
    const input = await loadRegistryInput([fact]);
    expect(createRegistry(input).resolve(fact.fact_id).status).toBe('ready');
    vi.unstubAllGlobals();
  });

  it('accepts a nine-key release summary when basemap_url is the basemap tile path', async () => {
    const { fact, release } = transport();
    release.basemap_url = BASEMAP_TILES;
    const input = await loadRegistryInput([fact]);
    expect(createRegistry(input).resolve(fact.fact_id).status).toBe('ready');
    vi.unstubAllGlobals();
  });

  it('accepts a nine-key release summary with an empty artefacts list', async () => {
    const { fact, release } = transport();
    release.artefacts = [];
    const input = await loadRegistryInput([fact]);
    expect(createRegistry(input).resolve(fact.fact_id).status).toBe('ready');
    vi.unstubAllGlobals();
  });

  it('refuses a release summary with one unexpected tenth key', async () => {
    await expectChainRefused((release) => {
      release.unexpected = 'INVENTED';
    });
  });

  it('refuses a release summary that omits basemap_url', async () => {
    await expectChainRefused((release) => {
      delete release.basemap_url;
    });
  });

  it('refuses a release summary that omits artefacts', async () => {
    await expectChainRefused((release) => {
      delete release.artefacts;
    });
  });

  it('refuses a release summary whose artefacts value is not a list', async () => {
    await expectChainRefused((release) => {
      release.artefacts = 'INVENTED';
    });
  });

  it('refuses an artefact row with an unexpected key', async () => {
    await expectChainRefused((release) => {
      artefact(release).extra = 'INVENTED';
    });
  });

  it('refuses an artefact row that omits path', async () => {
    await expectChainRefused((release) => {
      delete artefact(release).path;
    });
  });

  it('refuses an artefact row whose path is empty', async () => {
    await expectChainRefused((release) => {
      artefact(release).path = '';
    });
  });

  it('refuses an artefact row whose releaseId is not the summary release', async () => {
    await expectChainRefused((release) => {
      artefact(release).releaseId = 'INVENTED-other-release';
    });
  });

  it('refuses an artefact sha256 of 63 lowercase hex characters', async () => {
    await expectChainRefused((release) => {
      artefact(release).sha256 = 'ab'.repeat(32).slice(0, 63);
    });
  });

  it('refuses an artefact sha256 of 64 uppercase hex characters', async () => {
    await expectChainRefused((release) => {
      artefact(release).sha256 = 'ab'.repeat(32).toUpperCase();
    });
  });

  it('refuses an artefact sha256 that is empty', async () => {
    await expectChainRefused((release) => {
      artefact(release).sha256 = '';
    });
  });

  it('refuses a basemap_url other than the basemap tile path', async () => {
    await expectChainRefused((release) => {
      release.basemap_url = 'INVENTED-basemap';
    });
  });
});

const creditLinks = [
  ['licenceBasis', 'licence_basis'],
  ['termsWords', 'terms_words'],
  ['termsReadOn', 'terms_read_on'],
] as const;

describe('mounted Public credit', () => {
  it('P3 keeps the full credit of each emitted source', async () => {
    const { chain, fact } = transport();
    const input = twoSourceInput();
    const { lineages } = input;
    const sources = input.sources.map((row) => ({
      ...row,
      publisherPage: null,
    }));
    chain.sources = sources;
    chain.lineage = lineages[0];
    try {
      const result = await loadRegistryInput([fact]);
      expect(result.sources).toEqual(sources);
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it('requires eleven keys for heights and ordinary credits', () => {
    const body = heightsBody();
    expect(readBuildingHeights(body).ok).toBe(true);
    const source = body.sources[0]!;
    expect(sourceRow(source)).toEqual(source);
    for (const key of ['licenceBasis', 'termsWords', 'termsReadOn'])
      Reflect.deleteProperty(source, key);
    expect(Object.keys(source)).toHaveLength(8);
    expect(() => sourceRow(source)).toThrow(/^chain_refused$/);
    expect(readBuildingHeights(body)).toEqual({
      ok: false,
      reason: 'heights_chain',
    });
    Object.assign(source, { termsReadOn: 'pending' });
    expect(readBuildingHeights(body)).toEqual({
      ok: false,
      reason: 'heights_chain',
    });
  });

  it.each([
    [0, { termsWords: null, termsReadOn: null }],
    [1, { termsWords: null, termsReadOn: null }],
    [0, { extra: 'unknown' }],
    [0, { termsReadOn: '2026-02-29' }],
    [3, { termsWords: null }],
    [3, { termsReadOn: null }],
    [3, { termsWords: '  ' }],
    [3, { termsReadOn: '2026-09-11'.replaceAll('-', '') }],
    [3, { licenceBasis: null }],
    [3, { licenceBasis: 'dataset_extra' }],
  ] as const)('refuses height source %i with %j', (index, change) => {
    const body = heightsBody();
    expect(readBuildingHeights(body).ok).toBe(true);
    Object.assign(body.sources[index]!, change);
    expect(readBuildingHeights(body)).toEqual({
      ok: false,
      reason: 'heights_chain',
    });
  });

  it('keeps older landmark nulls out of ordinary mounted lineage', () => {
    const body = heightsBody();
    const landmark = body.sources[3]!;
    Object.assign(landmark, { termsWords: null, termsReadOn: null });
    expect(readBuildingHeights(body).ok).toBe(true);
    expect(() => sourceRow(landmark)).toThrow(/^chain_refused$/);
  });

  it('P8 keeps unread terms and pending as text', () => {
    const row = makeSource({
      licenceBasis: 'owner_decision',
      termsWords: 'terms to be read',
      termsReadOn: 'pending',
    });
    expect(sourceRow(row)).toEqual(row);
  });

  it('P7 admits the closed credit and refuses an extra property', () => {
    const row = makeSource({ licenceBasis: 'portal_terms' });
    expect(sourceRow(row)).toEqual(row);
    expect(() => sourceRow({ ...row, credit: 'INVENTED' })).toThrow(
      /^chain_refused$/,
    );
  });

  it('refuses an unknown licence basis', () => {
    const row = makeSource();
    expect(sourceRow(row)).toEqual(row);
    expect(() => sourceRow({ ...row, licenceBasis: 'dataset_extra' })).toThrow(
      /^chain_refused$/,
    );
  });

  it('P1 refuses an unknown contributor without its key', () => {
    const input = twoSourceInput();
    input.lineages[0]!.sourceIds[1] = 'INVENTED-absent';
    expect(
      createRegistry(input).resolve(input.facts[0]!.fact.fact_id),
    ).toStrictEqual({ status: 'refused', missing: 'source' });
  });

  it('P1 refuses a blank publisher without a contributor key', () => {
    const input = twoSourceInput();
    input.sources[1]!.publisher = '  ';
    expect(
      createRegistry(input).resolve(input.facts[0]!.fact.fact_id),
    ).toStrictEqual({ status: 'refused', missing: 'publisher' });
  });

  it('P1 refuses missing terms on a non-Public source without its key', () => {
    const input = twoSourceInput();
    const source = input.sources[1]!;
    source.kind = 'synthetic_feed';
    source.inputClass = 'synthetic';
    const fact = input.facts[0]!.fact;
    fact.input_classes.push('synthetic');
    fact.provenance = 'synthetic';
    input.lineages[0]!.inputClasses.push('synthetic');
    expect(createRegistry(input).resolve(fact.fact_id).status).toBe('ready');
    Reflect.deleteProperty(source, 'termsWords');
    expect(createRegistry(input).resolve(fact.fact_id)).toStrictEqual({
      status: 'refused',
      missing: 'terms_words',
    });
  });

  for (const [field, missing] of creditLinks) {
    it.each(['absent', null, '  ', 17])(
      'P1 refuses ' + field + ' %s',
      (value) => {
        const input = twoSourceInput();
        const source = input.sources[1]!;
        if (value === 'absent') Reflect.deleteProperty(source, field);
        else Object.assign(source, { [field]: value });
        const resolution = createRegistry(input).resolve(
          input.facts[0]!.fact.fact_id,
        );
        expect(resolution).toStrictEqual(
          missing === 'terms_words'
            ? { status: 'refused', missing, sourceId: source.sourceId }
            : { status: 'refused', missing },
        );
        expect(() => sourceRow(source)).toThrow(/^chain_refused$/);
      },
    );
  }
});
