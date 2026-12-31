import { afterEach, expect, it, vi } from 'vitest';
import {
  ages,
  changes,
  issued,
  pay,
  refused,
  residents,
  salaries,
  sheet,
} from '../support/sheets';
import { missingPacket } from '../support/market';

type Readers = typeof import('../../src/api/sheets');
const api = Object.values(
  import.meta.glob<Readers>('../../src/api/sheets.ts', { eager: true }),
)[0];
afterEach(() => vi.unstubAllGlobals());

const read = {
  [issued]: () => api?.loadChanges('restaurants', '1'),
  [ages]: () => api?.loadResidents(),
  [pay]: () => api?.loadPay(),
};
const make = {
  [issued]: () => changes(),
  [ages]: () => residents(),
  [pay]: () => salaries(null, 'OK'),
};
type Packet = ReturnType<typeof sheet>;
type Key = keyof typeof read;
type Fault = [string, (p: Packet) => void];

const faults: Record<Key, Fault[]> = {
  [issued]: [
    [
      'trade',
      (p) => {
        p.payload.trade = 'cafes';
      },
    ],
    [
      'span',
      (p) => {
        p.payload.last = '2024-13';
      },
    ],
    [
      'activity',
      (p) => {
        p.entries[0]!.activity_code = '745870';
      },
    ],
    [
      'selection',
      (p) => {
        p.entries[0]!.municipality_code = '2';
      },
    ],
    [
      'series',
      (p) => {
        p.entries[0]!.series = 'cancelled';
      },
    ],
    [
      'month',
      (p) => {
        p.entries.at(-1)!.period = '2024-13';
      },
    ],
    [
      'bulk',
      (p) => {
        p.entries.at(-1)!.bulk = 1;
      },
    ],
    [
      'basis',
      (p) => {
        p.entries[0]!.basis = 'active';
      },
    ],
    [
      'total',
      (p) => {
        p.entries[0]!.first = '2023-11';
      },
    ],
    [
      'months',
      (p) => {
        p.entries[0]!.months = [null];
      },
    ],
    [
      'bulk_months',
      (p) => {
        p.entries[2]!.bulk_months = [];
      },
    ],
    [
      'bar',
      (p) => {
        p.entries.at(-1)!.bar = -1;
      },
    ],
    [
      'reason',
      (p) => {
        p.entries[4]!.reason_key = 'unknown';
      },
    ],
  ],
  [ages]: [
    [
      'fact_value',
      (p) => {
        p.facts.find((f) => f.unit === 'percent')!.value = 100.2;
      },
    ],
    [
      'fact_value',
      (p) => {
        p.facts.find((f) => f.unit === 'percent')!.value = 9.15;
      },
    ],
    [
      'selection',
      (p) => {
        p.payload.municipality_code = '1';
      },
    ],
    [
      'years',
      (p) => {
        p.payload.period = 2025;
      },
    ],
    [
      'since',
      (p) => {
        p.payload.age_since = 2020;
      },
    ],
    [
      'since',
      (p) => {
        p.payload.sex_since = 'SYN-year';
      },
    ],
    [
      'chain_refused',
      (p) => {
        p.entries[2]!.share_fact_id = '';
      },
    ],
    [
      'age_period',
      (p) => {
        p.entries[2]!.period = '2025';
      },
    ],
    [
      'sex',
      (p) => {
        p.entries[3]!.sex = 'unspecified';
      },
    ],
    [
      'age_group',
      (p) => {
        p.entries[2]!.age_group = 'free text';
      },
    ],
    [
      'bounds',
      (p) => {
        p.entries[2]!.to_age = false;
      },
    ],
    [
      'municipality',
      (p) => {
        p.entries[1]!.municipality_code = 'missing';
      },
    ],
    [
      'survey',
      (p) => {
        p.entries[1]!.period = '2022';
      },
    ],
    [
      'year',
      (p) => {
        p.entries[0]!.period = 'unknown';
      },
    ],
    [
      'bar',
      (p) => {
        p.entries[0]!.bar = 1001;
      },
    ],
    [
      'chain_refused',
      (p) => {
        delete p.entries[2]!.share_fact_id;
      },
    ],
  ],
  [pay]: [
    [
      'year',
      (p) => {
        p.entries[0]!.period = 'date';
      },
    ],
    [
      'chain_refused',
      (p) => {
        p.entries[0]!.exact_fact_id = '';
      },
    ],
    [
      'pay_table',
      (p) => {
        p.payload.table = 'wage_act';
      },
    ],
    [
      'occupation',
      (p) => {
        p.entries[1]!.occupation = 'unknown';
      },
    ],
    [
      'selection',
      (p) => {
        p.payload.occupation = 'clerks';
      },
    ],
    [
      'pay_period',
      (p) => {
        p.payload.period = '2025-02';
      },
    ],
    [
      'occupation_period',
      (p) => {
        p.entries[1]!.period = '2021';
      },
    ],
    [
      'other_table',
      (p) => {
        p.entries.at(-1)!.table = 'wage_occ';
      },
    ],
    [
      'other_year',
      (p) => {
        p.entries.at(-1)!.period = '2020';
      },
    ],
    [
      'pay_source',
      (p) => {
        p.chains.get(p.facts[0]!.fact_id)!.lineage.sourceIds = ['wage_act'];
      },
    ],
    [
      'pay_source',
      (p) => {
        const c = p.chains.get(p.facts[0]!.fact_id)!;
        c.sources[0]!.sourceId = 'wage_act';
        c.lineage.sourceIds = ['wage_act'];
      },
    ],
    [
      'chain_refused',
      (p) => {
        p.entries.at(-1)!.bar = 3;
      },
    ],
    [
      'fact_value',
      (p) => {
        p.facts[0]!.value = 9.5;
      },
    ],
    [
      'bar',
      (p) => {
        p.entries[0]!.bar = 0.5;
      },
    ],
  ],
};
const common: Fault[] = [
  [
    'chain_refused',
    (p) => {
      Object.assign(p.payload, { unknown: true });
    },
  ],
  [
    'chain_refused',
    (p) => {
      p.entries[0]!.fact_id = '';
    },
  ],
  [
    'status',
    (p) => {
      p.body.status = 'NO_DATA';
    },
  ],
  [
    'caveats',
    (p) => {
      p.body.caveat_keys = ['unknown'];
    },
  ],
  [
    'binding',
    (p) => {
      Object.assign(p.chains.get(p.facts[0]!.fact_id)!.binding.qualifiers, {
        foreign: 'claim',
      });
    },
  ],
  [
    'kind',
    (p) => {
      p.entries[0]!.kind = 'unexpected';
    },
  ],
  [
    'chain_refused',
    (p) => {
      p.entries[0]!.extra = true;
    },
  ],
  [
    'row_status',
    (p) => {
      p.entries[0]!.status = 'missing';
    },
  ],
  [
    'fact_unit',
    (p) => {
      p.facts[0]!.unit = 'usd';
    },
  ],
  [
    'fact_period',
    (p) => {
      p.facts[0]!.period = '2011';
    },
  ],
  [
    'duplicate_row',
    (p) => {
      p.entries.push({ ...p.entries[0] });
    },
  ],
  [
    'entries',
    (p) => {
      p.payload.entries = null as never;
    },
  ],
  [
    'fact_fields',
    (p) => {
      Object.assign(p.facts[0]!, { caveat_keys: ['other'] });
    },
  ],
  [
    'identity',
    (p) => {
      const id = 'f_' + 'c'.repeat(32);
      p.entries[0]!.fact_id = id;
      Object.assign(p.facts[0]!, { fact_id: id });
    },
  ],
  [
    'lineage',
    (p) => {
      p.chains.get(p.facts[0]!.fact_id)!.lineage.tableName = 'foreign';
    },
  ],
  [
    'binding',
    (p) => {
      p.chains.get(p.facts[0]!.fact_id)!.binding.qualifiers = {};
    },
  ],
];
for (const key of Object.keys(read) as Key[]) {
  it('T2 reads every entry, source and variant of ' + key, async () => {
    const p = make[key]();
    p.mount();
    const answer = await read[key]();
    expect(answer?.payload).toEqual(p.payload);
    for (const f of p.facts)
      expect(answer?.registry.resolve(f.fact_id)).toMatchObject({
        status: 'ready',
        binding: { fact: f },
      });
    missingPacket(p.body.tool).mount();
    expect((await read[key]())?.payload).toBeNull();
    const r = refused(key);
    r.mount();
    expect(
      (await (key === issued ? api?.loadChanges('restaurants') : read[key]()))
        ?.payload,
    ).toEqual(r.payload);
    r.entries[0]!.extra = 'unlisted';
    await expect(
      key === issued ? api!.loadChanges('restaurants') : read[key](),
    ).rejects.toThrow(/^chain_refused$/);
    delete r.entries[0]!.extra;
    const expectedCaveats = r.body.caveat_keys;
    r.body.caveat_keys = [];
    await expect(
      key === issued ? api!.loadChanges('restaurants') : read[key](),
    ).rejects.toThrow(/^caveats$/);
    r.body.caveat_keys = expectedCaveats;
    if (key === ages) {
      r.payload.age_period = '2024';
      await expect(read[key]()).rejects.toThrow(/^survey$/);
      r.payload.age_period = '';
      r.payload.age_since = '2020';
      await expect(read[key]()).rejects.toThrow(/^since$/);
      r.payload.age_since = '';
    }
    if (key === pay) {
      r.payload.period = '2025';
      await expect(read[key]()).rejects.toThrow(/^pay_period$/);
      r.payload.period = null;
      const malformed = refused(pay);
      malformed.entries[0] = null as never;
      malformed.mount();
      await expect(read[key]()).rejects.toThrow(/^kind$/);
      r.mount();
    }
    r.entries[0]!.reason_key = 'alien';
    await expect(
      key === issued ? api!.loadChanges('restaurants') : read[key](),
    ).rejects.toThrow(/^reason$/);
  });
  it('T2 rejects malformed ' + key + ' with the specific reason', async () => {
    const p = make[key]();
    p.mount();
    expect((await read[key]())?.payload).toEqual(p.payload);
    for (const [reason, mutate] of [...common, ...faults[key]]) {
      const bad = make[key]();
      mutate(bad);
      bad.mount();
      await expect(read[key](), reason).rejects.toThrow(
        new RegExp('^' + reason + '$'),
      );
    }
    for (let index = 0; index < p.entries.length; index++) {
      const bad = make[key]();
      bad.entries[index]!.kind = 'unlisted';
      bad.mount();
      await expect(read[key]()).rejects.toThrow(/^kind$/);
    }
  });
}

it.each(['country_year', 'year', 'municipality', 'age', 'age_sex'])(
  'admits only the two source refusals for a dated residents %s figure',
  async (kind) => {
    const p = refused(ages);
    const period = '2025';
    const code = kind === 'year' ? '1' : undefined;
    const local = kind === 'year' || kind === 'municipality';
    const byAge = kind === 'age' || kind === 'age_sex';
    Object.assign(p.payload, {
      municipality_code: code ?? null,
      period,
      age_period: period,
      sex_period: period,
      age_since: '',
      sex_since: '',
    });
    p.entries.splice(0, p.entries.length, {
      kind,
      period,
      status: 'NO_DATA',
      ...(local ? { municipality_code: '1' } : {}),
      ...(byAge ? { age_group: '0 +' } : {}),
      ...(kind === 'age_sex' ? { sex: 'female' } : {}),
    });
    p.mount();
    for (const reason of ['chain_refused', 'source_missing']) {
      p.entries[0]!.reason_key = reason;
      expect((await api!.loadResidents(code)).payload).toEqual(p.payload);
      for (const bad of ['unknown', reason + '_extra', '', null, [reason]]) {
        p.entries[0]!.reason_key = bad;
        await expect(api!.loadResidents(code)).rejects.toThrow(/^reason$/);
      }
    }
  },
);

it('refuses source_missing on a whole publication and on a pay figure', async () => {
  const p = refused(ages);
  p.entries[0]!.reason_key = 'source_missing';
  p.mount();
  await expect(api!.loadResidents()).rejects.toThrow(/^reason$/);
  const s = salaries(null, 'chain_refused');
  s.mount();
  expect((await api!.loadPay()).payload).toEqual(s.payload);
  s.entries.at(-1)!.reason_key = 'source_missing';
  await expect(api!.loadPay()).rejects.toThrow(/^reason$/);
});

it('T2 binds the chosen municipality and occupation and permits only exact repeats', async () => {
  const town = residents('SYN-m1');
  town.mount();
  expect((await api?.loadResidents('SYN-m1'))?.payload).toEqual(town.payload);
  town.entries[0]!.municipality_code = 'SYN-m2';
  await expect(api!.loadResidents('SYN-m1')).rejects.toThrow(/^survey$/);
  const p = salaries('managers');
  p.mount();
  expect((await api?.loadPay('managers'))?.payload).toEqual(p.payload);
  const repeat = p.entries.find((r) => r.kind === 'occupation_year')!;
  repeat.occupation = 'clerks';
  await expect(api!.loadPay('managers')).rejects.toThrow(/^occupation_period$/);
  repeat.occupation = 'managers';
  repeat.bar = 1;
  await expect(api!.loadPay('managers')).rejects.toThrow(/^repeat$/);
  expect(() => api!.loadPay('invented' as never)).toThrow(/^request$/);
  expect(() => api!.loadResidents('invented' as never)).toThrow(/^request$/);
  expect(() => api!.loadChanges('invented' as never)).toThrow(/^request$/);
});

it('T2 covers cancellation-only totals, refused months, survey gaps and different pay gaps', async () => {
  const c = changes();
  c.mount();
  expect((await api?.loadChanges('restaurants', '1'))?.payload).toEqual(
    c.payload,
  );
  const absent = refused(issued);
  Object.assign(absent.entries[0]!, {
    basis: 'cancelled_only',
    reason_key: 'openings_not_published_for_activity',
  });
  Object.assign(absent.entries[1]!, {
    basis: 'cancelled_only',
    series: 'cancelled',
  });
  absent.mount();
  expect((await api!.loadChanges('restaurants')).payload).toEqual(
    absent.payload,
  );
  const period = '2025',
    status = 'NO_DATA';
  const r = refused(ages);
  r.entries[0] = {
    kind: 'country_year',
    period,
    status,
    reason_key: 'period_incomplete',
  };
  r.mount();
  expect((await api!.loadResidents()).payload).toEqual(r.payload);
  for (const reason_key of [
    'missing_input',
    'no_workers_published',
    'chain_refused',
  ]) {
    const s = refused(pay);
    s.payload.period = period;
    s.entries[0] = {
      kind: 'country',
      period,
      status,
      reason_key: 'no_workers_published',
    };
    s.entries.push({
      kind: 'occupation',
      period,
      occupation: 'clerks',
      status,
      reason_key,
    });
    s.body.caveat_keys = ['no_workers_published'];
    s.mount();
    expect((await api!.loadPay()).payload).toEqual(s.payload);
  }
});
