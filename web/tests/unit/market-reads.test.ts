import { afterEach, expect, it, vi } from 'vitest';
import { loadChanges, loadPay } from '../../src/api/sheets';
import { changes, salaries } from '../support/sheets';
import { formatFactValue } from '../../src/facts/formatters';
import {
  hotelsPacket,
  importsPacket,
  licencesPacket,
  medicine,
  missingPacket,
  packet,
  withhold,
  type Packet,
} from '../support/market';

type Reader = typeof import('../../src/api/market-reads');
const modules = import.meta.glob<Reader>('../../src/api/market-reads.ts', {
  eager: true,
});
const reader = Object.values(modules).at(0);
const loads = {
  imports_sheet: () => reader?.loadImports(medicine),
  licence_table: () => reader?.loadLicences(medicine),
  hotel_sheet: () => reader?.loadHotels('occupancy'),
};

afterEach(() => vi.unstubAllGlobals());

const invent = {
  imports_sheet: () => importsPacket(),
  licence_table: () => licencesPacket(),
  hotel_sheet: () => hotelsPacket(),
};
// The other cards still read one chain for each measure and publication.
const requests = [
  {
    name: 'pay_sheet',
    make: () => salaries(null, 'OK'),
    read: () => loadPay(),
    args: {},
    ids: [
      'f_8d2315a5e39dc3f78b6d61a3a3a2ae86',
      'f_c5e2e5452f4bdfb17a63fbba211f8c34',
      'f_99cb771e3686fc289d6b7bdc68929236',
    ],
  },
  {
    name: 'licence_changes',
    make: () => changes(),
    read: () => loadChanges('restaurants', '1'),
    args: { trade: 'restaurants', municipality_code: '1' },
    ids: [
      'f_7cafb588cc759f1d87159b2f4b15de05',
      'f_0ddf961d63c06326aee6ccc83e102c1f',
      'f_16b2c551172334fc11d493520b23dd9b',
      'f_c60840cf6e9fe8686ebd3520f1a0c652',
      'f_f5114ac7a8199ccebccbe90c1eb34220',
    ],
  },
  {
    name: 'imports_sheet',
    make: invent.imports_sheet,
    read: loads.imports_sheet,
    args: { goods: medicine },
    ids: [
      'f_6388f1d4270f823e1de7e8e3e8230720',
      'f_40dc2fd6a7e43a0dd202912f46946b3b',
    ],
  },
  {
    name: 'licence_table',
    make: invent.licence_table,
    read: loads.licence_table,
    args: { trade: medicine },
    ids: ['f_6954f8bcc088b98ea32f84ecbcde4b1d'],
  },
  {
    name: 'hotel_sheet',
    make: invent.hotel_sheet,
    read: loads.hotel_sheet,
    args: { indicator: 'occupancy' },
    ids: [
      'f_eb8ae0a2b45b526d290eb17d9bb03f61',
      'f_885c9fdb5f762fc9327859e43dc208f0',
    ],
  },
];

it.each(requests)(
  'G4 keeps the ordered requests of $name',
  async ({ name, make, read, args, ids }) => {
    const fetch = make().mount();
    await read();
    const options = { credentials: 'same-origin', redirect: 'error' };
    const get = { method: 'GET', ...options };
    expect(fetch.mock.calls).toEqual([
      [
        '/api/tools/' + name,
        {
          ...options,
          method: 'POST',
          headers: { 'content-type': 'application/json' },
          body: JSON.stringify(args),
        },
      ],
      ['/api/release', get],
      ...ids.map((id) => ['/api/facts/' + id + '/lineage', get]),
    ]);
  },
);

for (const tool of Object.keys(loads) as (keyof typeof loads)[]) {
  for (const language of ['ar', 'en'] as const)
    it(`T1 ${tool} has exactly the offered rows and ready facts in ${language}`, async () => {
      const p = invent[tool]();
      const fetch = p.mount();
      const answer = await loads[tool]();
      expect(answer?.payload).toEqual(p.payload);
      const body =
        tool === 'imports_sheet'
          ? { goods: medicine }
          : tool === 'licence_table'
            ? { trade: medicine }
            : { indicator: 'occupancy' };
      expect(fetch.mock.calls[0]).toEqual([
        '/api/tools/' + tool,
        expect.objectContaining({
          method: 'POST',
          body: JSON.stringify(body),
          credentials: 'same-origin',
          headers: { 'content-type': 'application/json' },
        }),
      ]);
      for (const f of p.facts) {
        const resolved = answer!.registry.resolve(f.fact_id);
        expect(resolved).toMatchObject({
          status: 'ready',
          binding: { fact: f },
        });
        expect(formatFactValue(f.value, f.unit, language)).toMatchObject({
          ok: true,
        });
      }
      expect(
        fetch.mock.calls.filter(([path]) => path.endsWith('/lineage')).length,
      ).toBeLessThanOrEqual(2);
    });

  it(`T1 ${tool} accepts an absent table and a refused chain without a value`, async () => {
    missingPacket(tool).mount();
    expect((await loads[tool]())?.payload).toBeNull();
    const p = invent[tool]();
    withhold(p, 0);
    p.mount();
    expect((await loads[tool]())?.payload).toEqual(p.payload);
  });
}

it('T1 serves each named measure, activity and municipality from its own read', async () => {
  for (const trade of ['food_shops', 'cafes', 'restaurants'] as const) {
    const p = licencesPacket('1', [0], trade);
    const fetch = p.mount();
    expect((await reader?.loadLicences(trade, '1'))?.payload).toEqual(
      p.payload,
    );
    expect(JSON.parse(fetch.mock.calls[0]![1].body as string)).toEqual({
      trade,
      municipality_code: '1',
    });
  }
  for (const indicator of ['adr', 'revpar'] as const) {
    const p = hotelsPacket(indicator);
    p.mount();
    expect((await reader?.loadHotels(indicator))?.payload).toEqual(p.payload);
  }
});

it('T1 accepts partial years, empty inputs and withheld rows without a complete year', async () => {
  const p = packet('imports_sheet');
  p.body.status = 'NO_DATA';
  p.body.caveat_keys = ['missing_input'];
  Object.assign(p.payload, {
    goods: medicine,
    headings: importsPacket().payload.headings,
    period: '',
  });
  p.mount();
  expect((await reader?.loadImports(medicine))?.payload).toEqual(p.payload);
  p.entries.push(importsPacket().entries[2]!);
  expect((await reader?.loadImports(medicine))?.payload).toEqual(p.payload);
  const none = licencesPacket('5');
  none.body.status = 'NO_DATA';
  none.mount();
  expect((await reader?.loadLicences(medicine, '5'))?.payload).toEqual(
    none.payload,
  );
});

it('T1 keeps a published occupancy above one hundred per cent as published', async () => {
  const p = hotelsPacket('occupancy');
  p.facts[0]!.value = 102.8;
  p.mount();
  const read = await reader?.loadHotels('occupancy');
  expect(read?.payload).toEqual(p.payload);
  const id = p.facts[0]!.fact_id as string;
  expect(read?.registry.resolve(id)).toMatchObject({
    status: 'ready',
    binding: { fact: { value: 102.8 } },
  });
});

type Fault = [string, string, (p: Packet) => void];
const common: Fault[] = [
  [
    'blank figure id',
    'chain_refused',
    (p) => {
      p.entries[0]!.fact_id = '';
    },
  ],
  [
    'unrenderable magnitude',
    'fact_value',
    (p) => {
      p.facts[0]!.value = Number.MIN_VALUE;
    },
  ],
  [
    'envelope extra',
    'chain_refused',
    (p) => {
      Object.assign(p.body, { extra: true });
    },
  ],
  [
    'envelope missing',
    'chain_refused',
    (p) => {
      Reflect.deleteProperty(p.body, 'engine');
    },
  ],
  [
    'engine',
    'envelope',
    (p) => {
      p.body.engine = 'unknown';
    },
  ],
  [
    'call',
    'envelope',
    (p) => {
      p.body.call_id = '';
    },
  ],
  [
    'tool',
    'envelope',
    (p) => {
      p.body.tool = 'foreign';
    },
  ],
  [
    'status',
    'status',
    (p) => {
      p.body.status = 'NO_DATA';
    },
  ],
  [
    'blocks',
    'envelope',
    (p) => {
      p.body.blocks = ['foreign'];
    },
  ],
  [
    'caveat',
    'caveats',
    (p) => {
      p.body.caveat_keys = ['surprise'];
    },
  ],
  [
    'facts type',
    'envelope',
    (p) => {
      Object.assign(p.body, { facts: {} });
    },
  ],
  [
    'payload extra',
    'chain_refused',
    (p) => {
      p.payload.extra = true;
    },
  ],
  [
    'payload missing',
    'chain_refused',
    (p) => {
      Reflect.deleteProperty(
        p.payload,
        Object.keys(p.payload).find((k) => k !== 'entries')!,
      );
    },
  ],
  [
    'entries',
    'entries',
    (p) => {
      Object.assign(p.payload, { entries: null });
    },
  ],
  [
    'unknown kind',
    'kind',
    (p) => {
      p.entries[0]!.kind = 'neighbour';
    },
  ],
  [
    'malformed entry',
    'kind',
    (p) => {
      Object.assign(p.entries, { 0: null });
    },
  ],
  [
    'entry extra',
    'chain_refused',
    (p) => {
      p.entries[0]!.extra = 'extra';
    },
  ],
  [
    'entry missing',
    'chain_refused',
    (p) => {
      delete p.entries[0]!.fact_id;
    },
  ],
  [
    'wrong status',
    'row_status',
    (p) => {
      p.entries[0]!.status = 'MAYBE';
    },
  ],
  [
    'repeated row',
    'duplicate_row',
    (p) => {
      p.entries.push(p.entries[0]!);
    },
  ],
  [
    'fact extra',
    'chain_refused',
    (p) => {
      Object.assign(p.facts[0]!, { extra: 'extra' });
    },
  ],
  [
    'fact missing',
    'chain_refused',
    (p) => {
      Reflect.deleteProperty(p.facts[0]!, 'coverage_keys');
    },
  ],
  [
    'duplicate fact',
    'duplicate_fact',
    (p) => {
      p.facts.push(p.facts[0]!);
    },
  ],
  [
    'foreign fact',
    'unused_fact',
    (p) => {
      p.facts.push({ ...p.facts[0]!, fact_id: 'f_' + 'e'.repeat(32) });
    },
  ],
  [
    'absent fact',
    'missing_fact',
    (p) => {
      p.facts.shift();
    },
  ],
  [
    'entry fact absent',
    'missing_fact',
    (p) => {
      p.entries[0]!.fact_id = 'f_' + 'f'.repeat(32);
    },
  ],
  [
    'period',
    'fact_period',
    (p) => {
      p.facts[0]!.period = '1990';
    },
  ],
  [
    'unit',
    'fact_unit',
    (p) => {
      p.facts[0]!.unit = 'rank';
    },
  ],
  [
    'value',
    'fact_value',
    (p) => {
      p.facts[0]!.value = '7';
    },
  ],
  [
    'bad value',
    'fact_value',
    (p) => {
      p.facts[0]!.value = -1;
    },
  ],
  [
    'provenance',
    'fact_fields',
    (p) => {
      p.facts[0]!.provenance = 'synthetic';
    },
  ],
  [
    'class',
    'fact_fields',
    (p) => {
      p.facts[0]!.input_classes = ['synthetic'];
    },
  ],
  [
    'label',
    'fact_fields',
    (p) => {
      p.facts[0]!.label_en = 'invented 99';
    },
  ],
  [
    'fact release',
    'fact_release',
    (p) => {
      p.facts[0]!.release_id = 'bc'.repeat(32);
    },
  ],
  [
    'wrong release',
    'mounted_release',
    (p) => {
      p.summary.release_id = 'dd'.repeat(32);
      p.summary.tables = [];
    },
  ],
  [
    'bad reason',
    'reason',
    (p) => {
      withhold(p, 0);
      p.entries[0]!.reason_key = 'unknown';
    },
  ],
  [
    'value on refused row',
    'chain_refused',
    (p) => {
      withhold(p, 0);
      p.entries[0]!.value = 0;
    },
  ],
];

const years: Fault[] = [
  [
    'blank exact id',
    'chain_refused',
    (p) => {
      p.entries[0]!.exact_fact_id = '';
    },
  ],
  [
    'goods',
    'goods',
    (p) => {
      p.payload.goods = 'wrong';
    },
  ],
  [
    'headings',
    'headings',
    (p) => {
      p.payload.headings = ['9018'];
    },
  ],
  [
    'full year',
    'year',
    (p) => {
      p.entries[0]!.period = '2023-03';
    },
  ],
  [
    'other year',
    'fact_period',
    (p) => {
      p.entries[0]!.period = '2022';
    },
  ],
  [
    'origin period',
    'origin_period',
    (p) => {
      p.entries[3]!.period = '2023';
    },
  ],
  [
    'origin code',
    'origin',
    (p) => {
      p.entries[3]!.origin = 'USA!';
    },
  ],
  [
    'substitute origin',
    'identity',
    (p) => {
      p.entries[3]!.origin = 'ITA';
    },
  ],
  [
    'last full year',
    'last_year',
    (p) => {
      p.payload.period = '1999';
    },
  ],
  [
    'partial from another year',
    'partial',
    (p) => {
      p.entries[2]!.first = '2023-01';
    },
  ],
  [
    'partial invalid month',
    'partial',
    (p) => {
      p.entries[2]!.last = '2025-13';
    },
  ],
  [
    'partial reason',
    'partial',
    (p) => {
      p.entries[2]!.reason_key = 'chain_refused';
    },
  ],
  [
    'partial with bar',
    'chain_refused',
    (p) => {
      p.entries[2]!.bar = 0;
    },
  ],
  [
    'wrong exact unit',
    'fact_unit',
    (p) => {
      p.facts[0]!.unit = 'qar_million';
    },
  ],
  [
    'exact of neighbour',
    'identity',
    (p) => {
      p.entries[3]!.exact_fact_id = p.entries[4]!.exact_fact_id!;
    },
  ],
  [
    'year for others',
    'reused_fact',
    (p) => {
      p.entries.at(-1)!.fact_id = p.entries[1]!.fact_id!;
    },
  ],
  [
    'year geography',
    'geography',
    (p) => {
      p.facts[0]!.geography = { kind: 'public', public_code: 'elsewhere' };
    },
  ],
];
const towns: Fault[] = [
  [
    'trade',
    'trade',
    (p) => {
      p.payload.trade = 'cafes';
    },
  ],
  [
    'activity',
    'activity',
    (p) => {
      p.entries[0]!.activity_code = '745870';
    },
  ],
  [
    'wrong title',
    'title',
    (p) => {
      p.entries[0]!.name_ar = p.entries.at(-1)!.name_ar!;
    },
  ],
  [
    'unknown municipality',
    'municipality',
    (p) => {
      p.entries[0]!.municipality_code = 'unknown';
    },
  ],
  [
    'other municipality',
    'geography',
    (p) => {
      p.facts[0]!.geography.public_code = 'municipality:8';
    },
  ],
  [
    'wrong reference month',
    'reference_month',
    (p) => {
      p.payload.period = '2024-13';
    },
  ],
  [
    'fractional count',
    'fact_value',
    (p) => {
      p.facts[0]!.value = 1.5;
    },
  ],
  [
    'neighbouring activity',
    'identity',
    (p) => {
      p.entries[0]!.fact_id = p.entries[5]!.fact_id!;
    },
  ],
];
const series: Fault[] = [
  [
    'blank facilities id',
    'chain_refused',
    (p) => {
      p.entries.at(-1)!.fact_id = '';
    },
  ],
  [
    'indicator',
    'indicator',
    (p) => {
      p.payload.indicator = 'adr';
    },
  ],
  [
    'month',
    'month',
    (p) => {
      p.entries[0]!.period = '2023-16';
    },
  ],
  [
    'blank class',
    'class',
    (p) => {
      p.entries[0]!.star_class = '';
    },
  ],
  [
    'different class',
    'identity',
    (p) => {
      p.entries[0]!.star_class = '4 Star Hotels+';
    },
  ],
  [
    'hotel type',
    'facility',
    (p) => {
      p.entries.at(-1)!.facility_type = 'Unknown';
    },
  ],
  [
    'other type',
    'identity',
    (p) => {
      p.entries.at(-2)!.fact_id = p.entries.at(-1)!.fact_id!;
    },
  ],
  [
    'facility year',
    'facility_year',
    (p) => {
      p.entries.at(-1)!.period = '2024';
    },
  ],
  [
    'facility town',
    'geography',
    (p) => {
      p.entries.at(-1)!.municipality_code = '1';
    },
  ],
  [
    'missing month with bar',
    'chain_refused',
    (p) => {
      p.entries[2]!.bar = 0;
    },
  ],
];
const bars: Fault[] = [-1, 1001, 2.5, '30'].map((value) => [
  'bar ' + value,
  'bar',
  (p) => {
    p.entries[0]!.bar = value;
  },
]);
const chainFaults: Fault[] = [
  [
    'binding extra',
    'chain_refused',
    (p) => {
      Object.assign(first(p).binding, { extra: 1 });
    },
  ],
  [
    'lineage extra',
    'chain_refused',
    (p) => {
      Object.assign(first(p).lineage, { extra: 1 });
    },
  ],
  [
    'blank source id',
    'chain_refused',
    (p) => {
      first(p).lineage.sourceIds = ['', 'earlier'];
    },
  ],
  [
    'blank method version',
    'chain_refused',
    (p) => {
      first(p).lineage.methodVersion = '';
    },
  ],
  [
    'same lineage with two methods',
    'lineage_conflict',
    (p) => {
      first(p).lineage.methodVersion = 'v2';
    },
  ],
  [
    'chain fact',
    'chain_identity',
    (p) => {
      first(p).fact_id = 'f_' + 'd'.repeat(32);
    },
  ],
  [
    'chain extra',
    'chain_refused',
    (p) => {
      Object.assign(first(p), { extra: 1 });
    },
  ],
  [
    'chain metric',
    'binding',
    (p) => {
      first(p).binding.metricKey = 'wrong';
    },
  ],
  [
    'chain selection',
    'binding',
    (p) => {
      first(p).binding.qualifiers = { origin: 'ABC' };
    },
  ],
  [
    'wrong table',
    'lineage',
    (p) => {
      first(p).lineage.tableName = 'other';
    },
  ],
  [
    'missing method',
    'chain_refused',
    (p) => {
      first(p).lineage.method = '';
    },
  ],
  [
    'broken source',
    'sources',
    (p) => {
      first(p).sources = [];
    },
  ],
  [
    'empty hash',
    'chain_refused',
    (p) => {
      first(p).sources[0]!.sha256 = '';
    },
  ],
  [
    'wrong hash',
    'sources',
    (p) => {
      first(p).sources[0]!.sha256 = 'x'.repeat(64);
    },
  ],
  [
    'inconsistent citation',
    'source_conflict',
    (p) => {
      first(p).sources[0]!.publisher = 'Other';
    },
  ],
  [
    'unlisted table',
    'unresolved',
    (p) => {
      p.summary.tables = [];
    },
  ],
];

function first(p: Packet) {
  return p.chains.get(p.facts[0]!.fact_id)!;
}

async function outcome(load: () => unknown) {
  try {
    return (await load()) ? 'accepted' : 'unserved';
  } catch (error) {
    return (error as Error).message;
  }
}

for (const [tool, extra] of [
  ['imports_sheet', [...years, ...bars, ...chainFaults]],
  ['licence_table', towns],
  ['hotel_sheet', [...series, ...bars]],
] as const) {
  for (const [label, reason, change] of [...common, ...extra]) {
    it(`T1 ${tool} refuses ${label} [${reason}]`, async () => {
      const p = invent[tool]();
      change(p);
      // Route by the requested tool, even if the response declares another.
      p.mount();
      expect(await outcome(loads[tool])).toBe(reason);
    });
  }
}
it('T1 rejects an answer for another selected municipality', async () => {
  licencesPacket('2').mount();
  expect(await outcome(() => reader?.loadLicences(medicine, '1'))).toBe(
    'selection',
  );
});
it('T1 rejects a missing-table answer that names another reason', async () => {
  const p = missingPacket('imports_sheet');
  p.entries[0]!.reason_key = 'chain_refused';
  p.mount();
  expect(await outcome(loads.imports_sheet)).toBe('missing_input');
});
it('T1 refuses a transport failure', async () => {
  vi.stubGlobal('fetch', async () => ({ ok: false }));
  expect(await outcome(loads.hotel_sheet)).toBe('transport');
});

it('T1 only closed requests can be posted', async () => {
  const fetch = vi.fn();
  vi.stubGlobal('fetch', fetch);
  for (const load of [
    () => reader?.loadImports('other' as never),
    () => reader?.loadLicences('other' as never),
    () => reader?.loadLicences(['cafes'] as never),
    () => reader?.loadLicences(medicine, 1 as never),
    () => reader?.loadLicences(medicine, 'other' as never),
    () => reader?.loadHotels('other' as never),
  ])
    expect(await outcome(load)).toBe('request');
  expect(fetch).not.toHaveBeenCalled();
});

it('T1 exact field closure also holds when the whole card is missing', async () => {
  const p = missingPacket('hotel_sheet');
  p.entries[0]!.extra = 'extra';
  p.mount();
  expect(await outcome(loads.hotel_sheet)).toBe('chain_refused');
});

it('T1 no extra payload field is allowed on a missing table', async () => {
  const p = missingPacket('imports_sheet');
  p.payload.extra = 'extra';
  p.mount();
  expect(await outcome(loads.imports_sheet)).toBe('chain_refused');
});

it('T1 a market source needs its exact retrieval date', async () => {
  const p = hotelsPacket();
  first(p).sources[0]!.retrievalDate = 'unknown';
  p.mount();
  expect(await outcome(loads.hotel_sheet)).toBe('sources');
});

it('T1 dates for partial years must run forward', async () => {
  const p = importsPacket();
  p.entries[2]!.first = '2025-09';
  p.mount();
  expect(await outcome(loads.imports_sheet)).toBe('partial');
});

it('T1 refuses another measurement when the bar is zero and accepts a published zero', async () => {
  const p = hotelsPacket();
  p.entries[0]!.bar = 0;
  p.facts[0]!.value = 0;
  p.mount();
  expect((await loads.hotel_sheet())?.payload).toEqual(p.payload);
  p.facts[0]!.unit = 'count';
  expect(await outcome(loads.hotel_sheet)).toBe('fact_unit');
});
