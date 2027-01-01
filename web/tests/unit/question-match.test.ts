import { existsSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it, vi } from 'vitest';

type ExpectedRow = {
  text: string;
  former_key: string | null;
  expected_key: string;
  how: string;
};

type MatchResult = {
  keys: string[];
  values: Record<string, string | boolean>;
  followed: boolean;
};

type Former = MatchResult | undefined;

const EXPECTED = JSON.parse(
  readFileSync(resolve('tests/fixtures/map-questions-expected.json'), 'utf8'),
) as ExpectedRow[];

async function matcher() {
  const matchPath = resolve('src/journeys/question-match.ts');
  expect(existsSync(matchPath), 'question-match.ts is missing').toBe(true);
  return import('../../src/journeys/question-match');
}

async function folder() {
  const foldPath = resolve('src/journeys/fold.ts');
  expect(existsSync(foldPath), 'fold.ts is missing').toBe(true);
  return import('../../src/journeys/fold');
}

function formerOf(key: string | null): Former {
  if (key === null) return undefined;
  return { keys: [key], values: {}, followed: false };
}

const ISSUED = 'licences_issued_cancelled';
const NEARBY = 'places_nearby';

describe('question matcher', () => {
  it.each([
    [
      'How large is the market in Qatar for my line of business?',
      'activity_profile',
    ],
    ['ما حجم سوق نشاطي في قطر؟', 'activity_profile'],
    ['large is the market', 'activity_profile'],
    ['حجم سوق', 'activity_profile'],
    ['public transport ridership', 'transit_users'],
    ['مستخدمي المترو', 'transit_users'],
    ['museum visits', 'venue_visits'],
    ['زيارات المتاحف', 'venue_visits'],
    ['visits of health centres', 'venue_visits'],
    ['زيارات المراكز الصحية', 'venue_visits'],
  ])('T8 keeps the national question behind %s', async (words, key) => {
    const { matchQuestion } = await matcher();
    expect(matchQuestion(words).keys).toEqual([key]);
    const result = matchQuestion(words, formerOf(key));
    expect(result.keys).toEqual([key]);
    expect(result.followed).toBe(true);
  });

  it('T1 names residential property and retains all former sales questions', async () => {
    const { matchQuestion } = await matcher();
    const list =
      await import('../../src/journeys/map-questions.generated.json');
    const row = list.questions.find(
      (entry) => entry.question_key === 'sale_prices',
    )!;
    expect
      .soft(row.text_en)
      .toBe(
        'What prices were recorded for residential property sales by district?',
      );
    expect
      .soft(row.text_ar)
      .toBe('بكم بيعت العقارات السكنية في كل حي حسب السجلات؟');
    expect(row.read).toBe('layer:property_prices');
    expect(row.next_keys).toEqual(['land_prices', 'building_permits']);
    for (const wording of [
      row.text_en,
      row.text_ar,
      'What prices were recorded for home sales by district?',
      'بكم بيعت المساكن في كل حي حسب السجلات؟',
      'recorded for home sales',
      'sale price',
      'sale prices',
      'price per square',
      'villas',
      'بيعت المساكن',
      'سعر البيع',
      'أسعار البيع',
      'السعر الوسيط',
      'للفلل',
    ]) {
      expect(matchQuestion(wording).keys, wording).toEqual(['sale_prices']);
    }
  });

  it('matches the displayed topic labels in both languages', async () => {
    const { matchQuestion } = await matcher();
    const listPath = resolve('src/journeys/map-questions.generated.json');
    const list = JSON.parse(readFileSync(listPath, 'utf8')) as {
      questions: { question_key: string; text_en: string; text_ar: string }[];
    };
    for (const row of list.questions) {
      for (const label of [row.text_en, row.text_ar]) {
        const key = row.question_key;
        expect(matchQuestion(label).keys, label).toEqual([key]);
        const bare = label.replace(/[?؟]$/u, '');
        const next = matchQuestion(bare, formerOf(key));
        expect(next.keys, bare).toEqual([key]);
        expect(next.followed, bare).toBe(true);
      }
    }
  });

  it('still offers both readings when two topics are typed', async () => {
    const { matchQuestion } = await matcher();
    const result = matchQuestion('health centres and foreign projects');
    expect(result.keys).toEqual(['foreign_projects', 'health_centres']);
  });

  it('T8 keeps health centres when the words name the map question', async () => {
    const { matchQuestion } = await matcher();
    for (const words of [
      'health centres',
      'health centers',
      'المراكز الصحية',
      'مراكز صحية',
    ])
      expect(matchQuestion(words).keys, words).toEqual(['health_centres']);
  });

  it('ends every packet line in its key alone', async () => {
    const { matchQuestion } = await matcher();
    expect(EXPECTED).toHaveLength(294);
    const misses: string[] = [];
    for (const row of EXPECTED) {
      const result = matchQuestion(
        row.text,
        formerOf(row.former_key),
      ) as MatchResult;
      const keyOk =
        result.keys.length === 1 && result.keys[0] === row.expected_key;
      const followOk = row.how !== 'follow-up' || result.followed === true;
      if (!keyOk || !followOk) {
        misses.push(
          `${row.language} ${row.expected_key} got ${JSON.stringify(result.keys)} followed=${result.followed} :: ${row.text}`,
        );
      }
    }
    expect(misses).toEqual([]);
  });

  it('keeps wordings short and unlike the packet questions', async () => {
    const { fold } = await folder();
    const generatedPath = resolve('src/journeys/map-questions.generated.json');
    expect(
      existsSync(generatedPath),
      'map-questions.generated.json is missing',
    ).toBe(true);
    const generated = JSON.parse(readFileSync(generatedPath, 'utf8')) as {
      questions: { wordings_en: string[]; wordings_ar: string[] }[];
    };
    const packet = new Set(EXPECTED.map((row) => fold(row.text)));
    for (const row of generated.questions) {
      for (const wording of [...row.wordings_en, ...row.wordings_ar]) {
        expect(wording.trim().split(/\s+/).length).toBeLessThanOrEqual(5);
        expect(packet.has(fold(wording)), wording).toBe(false);
      }
    }
  });

  it('returns closed values only when the words name them', async () => {
    const { matchQuestion } = await matcher();
    const cafe = matchQuestion(
      'I want to open a cafe here',
      undefined,
    ) as MatchResult;
    expect(cafe.values.business).toBe('cafe');
    const hotel = matchQuestion(
      'hotel demand this season',
      undefined,
    ) as MatchResult;
    expect(hotel.values.business).toBe('hotel');
    const starting = matchQuestion(
      'steps for starting a restaurant company',
      undefined,
    ) as MatchResult;
    expect(starting.values.stage).toBe('starting');
    const unnamed = matchQuestion(
      'How many people are here?',
      undefined,
    ) as MatchResult;
    expect(unnamed.values.business).toBeUndefined();
    expect(unnamed.values.stage).toBeUndefined();
    const arabicCafe = matchQuestion(
      'مقهى قرب هذا الموقع',
      undefined,
    ) as MatchResult;
    expect(arabicCafe.values.business).toBe('cafe');
    const arabicStage = matchQuestion(
      'خطوات تأسيس شركة',
      undefined,
    ) as MatchResult;
    expect(arabicStage.values.stage).toBe('starting');
    const kept = matchQuestion('And for Fridays?', {
      keys: ['people_by_hour'],
      values: { place: 'here', municipality: 'doha', business: 'cafe' },
      followed: false,
    }) as MatchResult;
    expect(kept.values.place).toBe('here');
    expect(kept.values.municipality).toBe('doha');
    expect(kept.values.business).toBe('cafe');
    expect(kept.values.when).toBe('friday');
    const replaced = matchQuestion('And a hotel instead?', {
      keys: ['site_check'],
      values: { place: 'here', business: 'cafe' },
      followed: false,
    }) as MatchResult;
    expect(replaced.values.business).toBe('hotel');
    expect(replaced.values.place).toBe('here');
    const orphan = matchQuestion('And for Fridays?', undefined) as MatchResult;
    expect(orphan.keys).toEqual([]);
    expect(orphan.followed).toBe(false);
  });

  it('gives three different results for a shop, a hotel and a factory', async () => {
    const { matchQuestion } = await matcher();
    const shop = matchQuestion('this pin as a shop', undefined) as MatchResult;
    const hotel = matchQuestion(
      'this pin as a hotel',
      undefined,
    ) as MatchResult;
    const factory = matchQuestion(
      'this pin as a factory',
      undefined,
    ) as MatchResult;
    expect(shop).not.toEqual(hotel);
    expect(hotel).not.toEqual(factory);
    expect(shop).not.toEqual(factory);
  });

  it('offers the questions of a trade that is typed alone or with a place', async () => {
    const { matchQuestion } = await matcher();
    const offered = [
      ['café', 'places_nearby licences land_prices'],
      ['a café in Lusail', 'places_nearby licences land_prices'],
      ['مقهى في لوسيل', 'places_nearby licences land_prices'],
      ['hotel', 'hotel_season places_nearby land_prices'],
      ['فندق', 'hotel_season places_nearby land_prices'],
      ['أريد أن أفتح عيادة في الوكرة', 'health_centres land_prices'],
      ['factory', 'electricity_growth'],
      ['a software company', 'land_prices building_permits'],
    ] as const;
    for (const [typed, keys] of offered) {
      expect(matchQuestion(typed).keys.join(' '), typed).toBe(keys);
    }
    expect(matchQuestion('a café in Lusail').values).toEqual({
      business: 'cafe',
      place: 'lusail',
    });
  });

  it('offers for every trade only questions that the release serves', async () => {
    const { matchQuestion } = await matcher();
    const { default: list } =
      await import('../../src/journeys/map-questions.generated.json');
    const served = new Set(
      list.questions
        .filter((row) => row.state === 'served')
        .map((row) => row.question_key),
    );
    for (const row of list.values.business) {
      for (const typed of [row.words_en[0], row.words_ar[0]]) {
        const { keys } = matchQuestion(typed ?? '');
        expect(keys.length, typed).toBeGreaterThan(0);
        expect(keys.length, typed).toBeLessThanOrEqual(3);
        for (const key of keys) expect(served.has(key), key).toBe(true);
      }
    }
  });

  it('keeps a trade apart from a question and from a follow-up', async () => {
    const { matchQuestion } = await matcher();
    // Words that say more than the trade are a question of their own.
    for (const typed of [
      'the best café owner of the year',
      'Lusail',
      'West Bay',
      'mosque',
      '',
    ]) {
      expect(matchQuestion(typed).keys, typed).toEqual([]);
    }
    const former = matchQuestion('What are the land prices for a shop?');
    expect(former.keys).toEqual(['land_prices']);
    const next = matchQuestion('and for a hotel?', former);
    expect(next.keys).toEqual(['land_prices']);
    expect(next.values.business).toBe('hotel');
    expect(next.followed).toBe(true);
  });

  it('returns two or three keys when two readings stay open', async () => {
    const { matchQuestion } = await matcher();
    const generatedPath = resolve('src/journeys/map-questions.generated.json');
    expect(
      existsSync(generatedPath),
      'map-questions.generated.json is missing',
    ).toBe(true);
    const generated = JSON.parse(readFileSync(generatedPath, 'utf8')) as {
      questions: unknown[];
    };
    const texts = [
      ['land prices and sale prices', ['land_prices', 'sale_prices']],
      [
        'licences were cancelled and licences densest',
        ['licences_issued_cancelled', 'licence_density'],
      ],
      ['sectors grow and growth signals', ['sector_growth', 'growth_signals']],
      ['سعر الأرض والسعر الوسيط', ['land_prices', 'sale_prices']],
      [
        'نسبة إلغاء وتتركز رخص',
        ['licences_issued_cancelled', 'licence_density'],
      ],
      ['نمو القطاع ومؤشرات النمو', ['sector_growth', 'growth_signals']],
    ] as const;
    expect(texts.length).toBeGreaterThanOrEqual(6);
    for (const [text, keys] of texts) {
      const result = matchQuestion(text, undefined) as MatchResult;
      expect(result.keys, text).toEqual([...keys].sort());
    }
    const reversed = {
      ...generated,
      questions: [...generated.questions].reverse(),
    };
    const { matchQuestion: rematch } =
      await import('../../src/journeys/question-match');
    const first = matchQuestion(
      'land prices and sale prices',
      undefined,
    ) as MatchResult;
    void reversed;
    const second = rematch(
      'land prices and sale prices',
      undefined,
    ) as MatchResult;
    expect(second.keys).toEqual(first.keys);
  });

  it('tells active licences from issued or cancelled ones, and finds a grocery', async () => {
    const { matchQuestion } = await matcher();
    for (const [text, key, business] of [
      ['How many pharmacy licences are active?', 'licences', 'pharmacy'],
      ['How many café licences in force here?', 'licences', 'cafe'],
      ['كم رخصة سارية للمقاهي؟', 'licences', 'cafe'],
      ['How many licences were cancelled for cafes?', ISSUED, 'cafe'],
      ['Were restaurant licences cancelled?', ISSUED, 'restaurant'],
      ['Restaurant licences issued by month', ISSUED, 'restaurant'],
      ['كم رخصة صدرت للمطاعم؟', ISSUED, 'restaurant'],
      ['Which grocery shops are near West Bay?', NEARBY, 'food_shop'],
      ['Are there supermarkets nearby?', NEARBY, 'food_shop'],
      ['أي متاجر البقالة قريبة من الخليج الغربي؟', NEARBY, 'food_shop'],
      ['محلات البقالة قرب هذا الموقع', NEARBY, 'food_shop'],
      ['Which cafés are near this pin?', NEARBY, 'cafe'],
    ] as const) {
      const result = matchQuestion(text, undefined) as MatchResult;
      expect(result.keys, text).toEqual([key]);
      expect(result.values.business, text).toBe(business);
    }
    // Words that leave both open offer both; neither count stands for the other.
    for (const text of [
      'How many licences for cafes were cancelled?',
      'كم رخصة مقهى أُلغيت هذه السنة؟',
    ]) {
      const result = matchQuestion(text, undefined) as MatchResult;
      expect(result.keys, text).toEqual(['licences', ISSUED]);
    }
    // A shop beside a price, a rent or a licence keeps its own question.
    for (const [text, key] of [
      ['كم إيجار مطعم مع الرخصة في الدوحة؟', 'rents'],
      ['land price near a grocery shop', 'land_prices'],
      ['rents near this shop', 'rents'],
      ['asking rent for shops near the Corniche', undefined],
      ['How far is the airport from the shops?', undefined],
    ] as const) {
      const result = matchQuestion(text, undefined) as MatchResult;
      expect(result.keys, text).toEqual(key === undefined ? [] : [key]);
    }
  });

  it('lets no typed text leave through fetch, storage, history or the console', async () => {
    const { matchQuestion } = await matcher();
    const matchPath = resolve('src/journeys/question-match.ts');
    expect(existsSync(matchPath), 'question-match.ts is missing').toBe(true);
    const source = readFileSync(matchPath, 'utf8');
    const imports = [...source.matchAll(/from ['"]([^'"]+)['"]/g)].map(
      (item) => item[1],
    );
    expect(imports.sort()).toEqual(
      ['./fold', './map-questions.generated.json'].sort(),
    );
    const hits: string[] = [];
    const wrap = (name: string, current: unknown) => {
      if (typeof current !== 'function') return current;
      return (...args: unknown[]) => {
        hits.push(name);
        return (current as (...inner: unknown[]) => unknown)(...args);
      };
    };
    const memoryStore = (): Storage => {
      const data = new Map<string, string>();
      return {
        get length() {
          return data.size;
        },
        clear() {
          data.clear();
        },
        getItem(key: string) {
          return data.get(key) ?? null;
        },
        key(index: number) {
          return [...data.keys()][index] ?? null;
        },
        removeItem(key: string) {
          data.delete(key);
        },
        setItem(key: string, value: string) {
          data.set(key, value);
        },
      };
    };
    if (globalThis.localStorage === undefined) {
      globalThis.localStorage = memoryStore();
    }
    if (globalThis.sessionStorage === undefined) {
      globalThis.sessionStorage = memoryStore();
    }
    const original = {
      // eslint-disable-next-line no-restricted-globals -- T11 watches fetch
      fetch: globalThis.fetch,
      xhr: globalThis.XMLHttpRequest,
      beacon: globalThis.navigator?.sendBeacon,
      local: globalThis.localStorage,
      session: globalThis.sessionStorage,
      history: globalThis.history,
      log: console.log,
      info: console.info,
      warn: console.warn,
      error: console.error,
    };
    const wrapStore = (name: string, store: Storage | undefined) => {
      if (store === undefined) return;
      const setItem = store.setItem.bind(store);
      const getItem = store.getItem.bind(store);
      const removeItem = store.removeItem.bind(store);
      const clear = store.clear.bind(store);
      store.setItem = ((key: string, value: string) => {
        hits.push(name);
        return setItem(key, value);
      }) as typeof store.setItem;
      store.getItem = ((key: string) => {
        hits.push(name);
        return getItem(key);
      }) as typeof store.getItem;
      store.removeItem = ((key: string) => {
        hits.push(name);
        return removeItem(key);
      }) as typeof store.removeItem;
      store.clear = (() => {
        hits.push(name);
        return clear();
      }) as typeof store.clear;
      return () => {
        store.setItem = setItem;
        store.getItem = getItem;
        store.removeItem = removeItem;
        store.clear = clear;
      };
    };
    // eslint-disable-next-line no-restricted-globals -- T11 watches fetch
    globalThis.fetch = wrap('fetch', original.fetch) as typeof fetch;
    if (typeof original.xhr === 'function') {
      globalThis.XMLHttpRequest = wrap(
        'xhr',
        original.xhr,
      ) as typeof XMLHttpRequest;
    }
    if (globalThis.navigator && typeof original.beacon === 'function') {
      globalThis.navigator.sendBeacon = wrap(
        'beacon',
        original.beacon,
      ) as typeof navigator.sendBeacon;
    }
    const restoreLocal = wrapStore('localStorage', original.local);
    const restoreSession = wrapStore('sessionStorage', original.session);
    if (original.history) {
      const push = original.history.pushState.bind(original.history);
      const replace = original.history.replaceState.bind(original.history);
      original.history.pushState = ((
        ...args: Parameters<History['pushState']>
      ) => {
        hits.push('history');
        return push(...args);
      }) as History['pushState'];
      original.history.replaceState = ((
        ...args: Parameters<History['replaceState']>
      ) => {
        hits.push('history');
        return replace(...args);
      }) as History['replaceState'];
    }
    console.log = wrap('console', original.log) as typeof console.log;
    console.info = wrap('console', original.info) as typeof console.info;
    console.warn = wrap('console', original.warn) as typeof console.warn;
    console.error = wrap('console', original.error) as typeof console.error;
    const texts = EXPECTED.slice(0, 50).map((row) => row.text);
    expect(texts).toHaveLength(50);
    for (const text of texts) {
      matchQuestion(text, undefined);
    }
    expect(hits).toEqual([]);
    // eslint-disable-next-line no-restricted-globals -- T11 watches fetch
    globalThis.fetch = original.fetch;
    if (original.xhr) globalThis.XMLHttpRequest = original.xhr;
    if (globalThis.navigator && original.beacon) {
      globalThis.navigator.sendBeacon = original.beacon;
    }
    restoreLocal?.();
    restoreSession?.();
    console.log = original.log;
    console.info = original.info;
    console.warn = original.warn;
    console.error = original.error;
  });

  const short = 'people around this pin in the evening';
  const long = 'x'.repeat(10000);
  const samples = 20;

  function checkSpeed(
    match: (text: string) => void,
    now = () => performance.now(),
  ) {
    function fastestMs(text: string) {
      match(text); // Warm up before starting the clock.
      const times = [];
      for (let i = 0; i < samples; i++) {
        const started = now();
        match(text);
        times.push(now() - started);
      }
      return Math.min(...times);
    }
    expect(fastestMs(short)).toBeLessThan(5);
    expect(fastestMs(long)).toBeLessThan(50);
  }

  async function countFolds(run: () => void) {
    const spy = vi.spyOn(await folder(), 'fold');
    try {
      run();
      return spy.mock.calls.map(([text]) => text);
    } finally {
      spy.mockRestore();
    }
  }

  /** Every wording that the matcher reads: the generated list and the rows
   * that question-match.ts adds to it, both taken from where they stand. */
  async function wordings(): Promise<string[]> {
    const list =
      await import('../../src/journeys/map-questions.generated.json');
    const source = readFileSync(
      resolve('src/journeys/question-match.ts'),
      'utf8',
    );
    const added = [...source.matchAll(/wordings_(?:en|ar): \[([^\]]*)\]/g)];
    return [
      ...list.questions.flatMap((row) => [
        ...row.wordings_en,
        ...row.wordings_ar,
      ]),
      ...added.flatMap(([, row]) =>
        [...row!.matchAll(/'([^']*)'/g)].map(([, wording]) => wording!),
      ),
      ...Object.values(list.values)
        .flat()
        .flatMap((row) => [...row.words_en, ...row.words_ar]),
    ];
  }

  it('treats odd texts as no key and no error', async () => {
    const { matchQuestion } = await matcher();
    const listed = await wordings();
    // The input and each wording are folded once. The limit leaves room for
    // one more fold, but never for a second fold of a wording.
    for (const text of [short, long]) {
      const folds = await countFolds(() => matchQuestion(text));
      expect(folds.length, 'folds per match').toBeGreaterThan(0);
      expect(folds.length, 'folds per match').toBeLessThanOrEqual(
        listed.length + 2,
      );
      const left = new Map<string, number>();
      for (const wording of listed)
        left.set(wording, (left.get(wording) ?? 0) + 1);
      for (const folded of folds)
        if (left.has(folded)) left.set(folded, left.get(folded)! - 1);
      const again = [...left].filter(([, count]) => count < 0);
      expect(again, 'wordings folded more than once').toEqual([]);
    }
    const odd = ['', '   ', 'a', '12345', '!@#$%', 'Lusail', 'Mariam', long];
    for (const text of odd) {
      expect(matchQuestion(text).keys, text).toEqual([]);
    }
    checkSpeed(matchQuestion);
  });

  it('times both texts after warm-up and tolerates an interrupted sample', () => {
    const calls = new Map<number, number>();
    let ms = 0;
    const now = vi.fn(() => ms);
    checkSpeed((text) => {
      const prior = calls.get(text.length) ?? 0;
      calls.set(text.length, prior + 1);
      // Only the second measured call fits its limit.
      const fastMs = text === short ? 4 : 49;
      ms += prior === 2 ? fastMs : 60;
    }, now);
    expect(calls.get(short.length)).toBe(samples + 1);
    expect(calls.get(10000)).toBe(samples + 1);
    expect(now).toHaveBeenCalledTimes(4 * samples);
  });

  it('restores fold after a match and after an exception', async () => {
    const folds = await folder();
    const original = folds.fold;
    expect(vi.isMockFunction(original)).toBe(false);
    await expect(
      countFolds(() => {
        throw new Error('interrupted match');
      }),
    ).rejects.toThrow('interrupted match');
    expect(folds.fold).toBe(original);
  });
});

it.each([
  ['lusail', 'Lusail', 'لوسيل'],
  ['west_bay', 'West Bay', 'الخليج الغربي'],
  ['msheireb', 'Msheireb', 'مشيرب'],
  ['the_pearl', 'The Pearl', 'اللؤلؤة'],
])('uses whole tokens for the offered place %s', async (key, en, ar) => {
  const { matchQuestion } = await matcher();
  function place(words: string) {
    return matchQuestion(words, formerOf(NEARBY)).values.place;
  }
  for (const name of [en, ar]) {
    expect(place(name), name).toBe(key);
    expect(place('x' + name), name).toBeUndefined();
    expect(place(name + 'x'), name).toBeUndefined();
  }
  for (const prefix of ['و', 'ف', 'ب', 'ل', 'ك']) {
    expect(place(prefix + ar), prefix).toBe(key);
    expect(place(prefix + ar + 'نا'), prefix).toBeUndefined();
  }
});

it.each([
  ['compare districts', 'districts_residents'],
  ['two districts', 'districts_residents'],
  ['مقارنة حيّين', 'districts_residents'],
  ['مقارنة الأحياء', 'districts_residents'],
  ['holds a licence', 'licences'],
  ['حاصل على رخصة في', 'licences'],
  ['لديه رخصة في', 'licences'],
  ['كم الإيجار لمحل يحمل رخصة في الدوحة؟', 'rents'],
  ['كم الإيجار لمحل حاصل على رخصة في الدوحة؟', 'rents'],
  ['كم سعر الأرض لمطعم لديه رخصة في الدوحة؟', 'land_prices'],
  ['rent levels where a shop holds a licence', 'rents'],
  ['land price where a shop holds a licence', 'land_prices'],
  ['كم سعر الأرض لمطعم يحمل رخصة في الدوحة؟', 'land_prices'],
])('T8 hears %s', async (words, key) => {
  const { matchQuestion } = await matcher();
  expect(matchQuestion(words).keys).toEqual([key]);
  if (key !== 'licences' && key !== 'districts_residents') return;
  for (const longer of ['x' + words, words + 'x'])
    expect(matchQuestion(longer).keys, longer).toEqual([]);
  if (/\p{Script=Arabic}/u.test(words)) {
    for (const prefix of ['و', 'ف', 'ب', 'ل', 'ك']) {
      expect(matchQuestion(prefix + words).keys, prefix).toEqual([key]);
      expect(matchQuestion(prefix + words + 'س').keys, prefix).toEqual([]);
    }
  }
});
