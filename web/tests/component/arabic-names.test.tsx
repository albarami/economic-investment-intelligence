// @vitest-environment jsdom
/**
 * The name each page shows for a health centre and a planned station.
 * Every name is invented. The Arabic page shows the source's own Arabic name
 * where the row publishes one and the English name where it does not; the
 * English page shows the English name whatever the payload carries.
 */
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { MountedPublicShell } from '../../src/app/MountedPublicShell';
import { createRegistry, type RegistryInput } from '../../src/facts/registry';
import { text, type Language } from '../../src/i18n';
import { fold } from '../../src/journeys/fold';
import type {
  LayerFeature,
  LayerPayload,
  TextSegment,
} from '../../src/stage/layers/payload';
import { PublicLayers } from '../../src/stage/layers/PublicLayers';
import permitsFixture from '../fixtures/construction-pipeline.json';
import {
  completeInput,
  factId,
  makeBinding,
  makeFact,
  makeLineage,
  makeSource,
} from '../fixtures/facts';
import { layerSourceRow } from '../fixtures/layer-registry';
import { plain } from '../fixtures/layers';
import { numeralsOutsideChips } from '../fixtures/numerals';

type Spot = { longitude: number; latitude: number };
type Placed = { x: number; y: number };
const load = vi.hoisted(() => vi.fn());
const map = vi.hoisted(() => ({
  views: new Set<() => void>(),
  place: (() => ({ x: 140, y: 160 })) as (spot: Spot) => Placed,
}));
vi.mock('../../src/api/public-layer', () => ({ loadPublicLayer: load }));
vi.mock('../../src/stage/layers/overlay', () => ({
  overlayFor: (payload: unknown) => ({ payload }),
  firstLabelLayerId: () => null,
}));
vi.mock('../../src/stage/map-boot', () => ({
  startMap: () => ({
    remove: () => undefined,
    restoreGestures: () => undefined,
    suspendGestures: () => undefined,
    bind: () => undefined,
    unbind: () => undefined,
    mountOverlay: () => undefined,
    bindView: (update: () => void) => map.views.add(update),
    unbindView: (update: () => void) => map.views.delete(update),
    project: (spot: Spot) => map.place(spot),
    centre: () => ({ longitude: 0, latitude: 0 }),
  }),
}));

const KEYS = ['health_centres', 'rail_plan'] as const;
type Key = (typeof KEYS)[number];
const LANGUAGES = ['en', 'ar'] as const;
/** The row with both names, and the row whose source publishes no Arabic one. */
const NAMES = {
  health_centres: {
    english: 'INVENTED-Aster',
    arabic: 'مركز مخترع',
    alone: 'INVENTED-Birch',
  },
  rail_plan: {
    english: 'INVENTED-Orbit',
    arabic: 'محطة مخترعة',
    alone: 'INVENTED-Comet',
  },
} as const;
const KIND = {
  health_centres: 'opening.health',
  rail_plan: 'opening.station',
} as const;
const ENGLISH = { lang: 'en', dir: 'ltr' };
const ARABIC = { lang: 'ar', dir: 'rtl' };

type Change = (features: LayerFeature[], key: Key) => void;

/** One invented layer response: two named points, and a line for the rail plan. */
function response(key: Key, change?: Change) {
  const rail = key === 'rail_plan';
  const tableName = rail ? 'pub_rail_plan' : 'pub_health_centre';
  const metricKey = rail ? 'rail_feature' : 'health_centre_name';
  const source = makeSource({
    sourceId: key,
    datasetOrPage: `INVENTED-${key}`,
  });
  const id = factId(rail ? 1 : 0);
  const input = {
    ...completeInput(),
    facts: [
      makeBinding({
        metricKey,
        fact: makeFact({ fact_id: id, lineage_ref: `lin_${key}` }),
      }),
    ],
    tables: [{ releaseId: makeFact().release_id, tableName }],
    lineages: [
      makeLineage({ lineageId: `lin_${key}`, tableName, sourceIds: [key] }),
    ],
    sources: [source],
  };
  const point: LayerFeature = {
    feature_id: `${key}:both`,
    metric_key: metricKey,
    subject: 'place',
    provenance: 'public',
    geometry_kind: 'point',
    position: rail ? [5, 6] : [1, 2],
    fact_id: id,
    name_segments: [plain(NAMES[key].english)],
    name_ar: [plain(NAMES[key].arabic)],
    ...(rail ? { status_key: 'planned' } : {}),
  };
  const alone: LayerFeature = {
    ...point,
    feature_id: `${key}:alone`,
    position: rail ? [7, 8] : [3, 4],
    name_segments: [plain(NAMES[key].alone)],
  };
  delete alone.name_ar;
  const features = [point, alone];
  if (rail)
    features.push({
      ...point,
      feature_id: `${key}:line`,
      geometry_kind: 'line',
      path: [
        [5, 6],
        [7, 8],
      ],
      name_segments: [plain('INVENTED-Arc')],
      name_ar: [plain('خط مخترع')],
    });
  change?.(features, key);
  const payload: LayerPayload = {
    layers: [
      {
        key,
        visible: true,
        features,
        source_chain_fact_id: id,
        source_id: key,
      },
    ],
    sources: [layerSourceRow(source)],
    gazetteer_points: [],
  };
  return { status: 'ok', payload, input, registry: createRegistry(input) };
}

/** An older server's payload: the same rows with no Arabic name on any. */
const older: Change = (features) => {
  for (const feature of features) delete feature.name_ar;
};

const sent = vi.fn<(...request: unknown[]) => Promise<{ ok: boolean }>>(
  async () => ({ ok: false }),
);

async function open(language: Language, change?: Change) {
  history.replaceState(null, '', language === 'ar' ? '/?lang=ar' : '/');
  vi.stubGlobal('fetch', sent);
  load.mockImplementation(async (key: Key) => response(key, change));
  const view = render(<MountedPublicShell extractUrl="/INVENTED.pmtiles" />);
  await act(async () => {
    await import('../../src/stage/map-boot');
    await import('../../src/stage/layers/overlay');
  });
  return view.container;
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  load.mockReset();
  sent.mockClear();
  map.views.clear();
  map.place = () => ({ x: 140, y: 160 });
  history.replaceState(null, '', '/');
});

/** Reach each row by a published name, even when the other name is absent. */
function pressMark(root: ParentNode, hit: Element) {
  fireEvent.pointerMove(hit);
  const mark = root.querySelector('[data-mark]');
  expect(mark).not.toBeNull();
  fireEvent.click(mark!);
}

function choose(root: ParentNode, key: Key, query: string) {
  const hits = find(root, query);
  expect(hits).toHaveLength(1);
  pressMark(root, hits[0]!);
  const marks = root.querySelectorAll<HTMLElement>('[data-mark]');
  expect(marks).toHaveLength(1);
  expect(marks[0]!.dataset.mark).toBe(key);
  return marks[0]!;
}

/** The element that holds a mark's name and carries its language mark. */
function nameOf(mark: Element) {
  const name = mark.querySelector(':scope > bdi');
  expect(name).not.toBeNull();
  return name!;
}

function marked(node: Element | null | undefined) {
  return { lang: node?.getAttribute('lang'), dir: node?.getAttribute('dir') };
}

function card(root: ParentNode) {
  const found = root.querySelectorAll('.opening-feature');
  expect(found).toHaveLength(1);
  return found[0]!;
}

function namedMarks(pattern: RegExp) {
  return screen
    .queryAllByRole('button', { name: pattern })
    .filter((node) => node.hasAttribute('data-mark'));
}

function find(root: ParentNode, query: string) {
  const box = screen.getByRole('combobox');
  fireEvent.change(box, { target: { value: query } });
  fireEvent.submit(box.closest('form')!);
  return [...root.querySelectorAll<HTMLElement>('[data-local-hit]')];
}

function occurrences(whole: string | null, part: string) {
  return (whole ?? '').split(part).length - 1;
}

/**
 * The markup of one mount. React numbers the ids it makes over the whole run,
 * so each is renamed by the order of its first use: two mounts compare alike.
 */
function markup(root: Element) {
  const renamed = new Map<string, string>();
  return root.innerHTML.replace(/_r_[a-z\d]+_/gu, (made) => {
    if (!renamed.has(made)) renamed.set(made, `made-${renamed.size}`);
    return renamed.get(made)!;
  });
}

/** The page's text without the language switch, the one Arabic word of the English page. */
function textOutsideSwitch(root: Element) {
  const copy = root.cloneNode(true) as Element;
  const switches = copy.querySelectorAll('[data-control="language"]');
  expect(switches).toHaveLength(1);
  switches[0]!.remove();
  return copy.textContent;
}

describe('the opening of the Arabic page', () => {
  for (const key of KEYS) {
    it(`names a ${key} mark in Arabic where the row publishes an Arabic name`, async () => {
      const root = await open('ar');
      const mark = choose(root, key, NAMES[key].arabic);
      const name = nameOf(mark);
      expect(name.textContent).toBe(NAMES[key].arabic);
      expect(marked(name)).toEqual(ARABIC);
      expect(namedMarks(new RegExp(NAMES[key].arabic, 'u'))).toEqual([mark]);
      expect(namedMarks(new RegExp(NAMES[key].english, 'u'))).toEqual([]);
    });

    it(`keeps the English name of a ${key} mark whose row publishes no Arabic one`, async () => {
      const root = await open('ar');
      const mark = choose(root, key, NAMES[key].alone);
      const name = nameOf(mark);
      expect(name.textContent).toBe(NAMES[key].alone);
      expect(marked(name)).toEqual(ENGLISH);
      expect(namedMarks(new RegExp(NAMES[key].alone, 'u'))).toEqual([mark]);
    });

    it(`heads the ${key} card with the Arabic name and shows the English one once below it`, async () => {
      const root = await open('ar');
      choose(root, key, NAMES[key].arabic);
      const shown = card(root);
      expect(shown.getAttribute('dir')).toBe('rtl');
      const heading = shown.querySelector('h2');
      expect(heading?.textContent).toBe(NAMES[key].arabic);
      expect(marked(heading)).toEqual(ARABIC);
      const lines = shown.querySelectorAll('[data-label="name-english"]');
      expect(lines).toHaveLength(1);
      const line = lines[0]!;
      expect(line.textContent).toBe(NAMES[key].english);
      expect(heading?.nextElementSibling).toBe(line);
      expect(occurrences(shown.textContent, NAMES[key].english)).toBe(1);
      expect(occurrences(shown.textContent, NAMES[key].arabic)).toBe(1);
      expect(shown.textContent).toContain(text('ar', KIND[key]));
    });

    it(`marks the English name on the Arabic ${key} card as English and left to right`, async () => {
      const root = await open('ar');
      choose(root, key, NAMES[key].arabic);
      const line = card(root).querySelector('[data-label="name-english"]');
      expect(line?.textContent).toBe(NAMES[key].english);
      expect(line?.children).toHaveLength(1);
      const run = line?.firstElementChild;
      expect(run?.tagName).toBe('BDI');
      expect(marked(run)).toEqual(ENGLISH);
    });

    it(`heads the ${key} card with the English name where the row publishes no Arabic one`, async () => {
      const root = await open('ar');
      choose(root, key, NAMES[key].alone);
      const shown = card(root);
      const heading = shown.querySelector('h2');
      expect(heading?.textContent).toBe(NAMES[key].alone);
      expect(marked(heading)).toEqual(ENGLISH);
      expect(shown.querySelector('[data-label="name-english"]')).toBeNull();
      expect(occurrences(shown.textContent, NAMES[key].alone)).toBe(1);
    });
  }

  it('shows no English line under an Arabic name whose feature carries no other name', async () => {
    const root = await open('ar', (features, key) => {
      if (key === 'health_centres') delete features[0]!.name_segments;
    });
    choose(root, 'health_centres', NAMES.health_centres.arabic);
    const shown = card(root);
    expect(shown.querySelector('h2')?.textContent).toBe(
      NAMES.health_centres.arabic,
    );
    expect(shown.querySelector('[data-label="name-english"]')).toBeNull();
  });

  it('shows an Arabic name that holds a digit in a chip of its own record', async () => {
    const published = 'مركز مخترع 7';
    const root = await open('ar', (features, key) => {
      if (key === 'health_centres')
        features[0]!.name_ar = [
          {
            kind: 'reference',
            referenceKind: 'published_text',
            value: published,
            recordId: 'fea-invented',
          },
        ];
    });
    const mark = choose(root, 'health_centres', published);
    const name = nameOf(mark);
    expect(name.textContent).toBe(published);
    expect(marked(name)).toEqual(ARABIC);
    const chip = name.querySelector('[data-fact-chip="reference"]');
    expect(chip?.getAttribute('data-kind')).toBe('published_text');
    expect(chip?.getAttribute('data-record')).toBe('fea-invented');
    expect(chip?.textContent).toBe(published);
    fireEvent.click(mark);
    expect(card(root).querySelector('h2')?.textContent).toBe(published);
    expect(numeralsOutsideChips(root)).toEqual([]);
  });

  it('withholds the layer whose Arabic name holds a digit outside a chip', async () => {
    const root = await open('ar', (features, key) => {
      if (key === 'health_centres')
        features[0]!.name_ar = [plain('مركز مخترع ٧')];
    });
    expect(root.querySelector('[data-missing-layer]')).toBeNull();
    expect(find(root, 'INVENTED').map((hit) => hit.textContent)).toEqual([
      NAMES.rail_plan.arabic,
      NAMES.rail_plan.alone,
    ]);
    expect(
      [...root.querySelectorAll('[data-missing-layer]')].map((node) =>
        node.getAttribute('data-missing-layer'),
      ),
    ).toEqual(['health_centres']);
    expect(root.querySelectorAll('[data-mark="health_centres"]')).toHaveLength(
      0,
    );
    for (const query of [NAMES.rail_plan.arabic, NAMES.rail_plan.alone]) {
      const mark = choose(root, 'rail_plan', query);
      expect(nameOf(mark).textContent).toBe(query);
    }
    expect(numeralsOutsideChips(root)).toEqual([]);
  });
});

/** The server's own fallback: a row without an English name sends its code. */
const CODES = [
  ['in letters', 'INVENTED-code', plain('INVENTED-code')],
  [
    'with a digit',
    'INVENTED-code-7',
    {
      kind: 'reference',
      referenceKind: 'published_text',
      value: 'INVENTED-code-7',
      recordId: 'INVENTED-code-7',
    },
  ],
] as const satisfies readonly (readonly [string, string, TextSegment])[];

const coded =
  (code: string, segment: TextSegment): Change =>
  (features, key) => {
    features[0]!.feature_id = `${key}:${code}`;
    features[0]!.name_segments = [segment];
  };

describe('a record code in the place of the English name', () => {
  for (const key of KEYS)
    for (const [form, code, segment] of CODES) {
      it(`is no second name on the Arabic ${key} card (${form})`, async () => {
        const root = await open('ar', coded(code, segment));
        choose(root, key, NAMES[key].arabic);
        const shown = card(root);
        expect(shown.querySelector('h2')?.textContent).toBe(NAMES[key].arabic);
        expect(shown.querySelector('[data-label="name-english"]')).toBeNull();
        expect(root.textContent).not.toContain(code);
        expect(find(root, code)).toEqual([]);
      });

      it(`is no name on the English ${key} mark, card and hit (${form})`, async () => {
        const root = await open('en', coded(code, segment));
        const mark = choose(root, key, NAMES[key].arabic);
        expect(nameOf(mark).textContent).toBe('');
        fireEvent.click(mark);
        const kind = text('en', KIND[key]);
        expect(card(root).querySelector('h2')?.textContent).toBe(kind);
        expect(find(root, code)).toEqual([]);
        const hits = find(root, NAMES[key].arabic);
        expect(hits.map((hit) => hit.textContent)).toEqual([kind]);
        expect(root.textContent).not.toContain(code);
      });

      it(`is no second name in the ${key} answer of the area scene (${form})`, () => {
        const row = response(key, coded(code, segment));
        const { container } = render(
          <PublicLayers
            payload={row.payload}
            registry={row.registry}
            language="ar"
            onOpenChain={() => undefined}
          />,
        );
        fireEvent.click(
          container.querySelector(`[data-feature="${key}:${code}"]`)!,
        );
        const answer = container.querySelector('[data-part="feature-panel"]')!;
        expect(answer.querySelector('[data-label="name"]')?.textContent).toBe(
          NAMES[key].arabic,
        );
        expect(answer.querySelector('[data-label="name-english"]')).toBeNull();
        expect(answer.textContent).not.toContain(code);
      });
    }
});

describe('the opening of the English page', () => {
  for (const key of KEYS) {
    it(`names a ${key} mark and its card in English only`, async () => {
      const root = await open('en');
      for (const english of [NAMES[key].english, NAMES[key].alone]) {
        const mark = choose(root, key, english);
        expect(namedMarks(new RegExp(english, 'u'))).toEqual([mark]);
        expect(nameOf(mark).textContent).toBe(english);
        expect(marked(nameOf(mark))).toEqual(ENGLISH);
        fireEvent.click(mark);
        const shown = card(root);
        expect(shown.getAttribute('dir')).toBe('ltr');
        expect(shown.querySelector('h2')?.textContent).toBe(english);
        expect(marked(shown.querySelector('h2'))).toEqual(ENGLISH);
        expect(shown.querySelector('[data-label="name-english"]')).toBeNull();
        expect(occurrences(shown.textContent, english)).toBe(1);
      }
      expect(textOutsideSwitch(root)).not.toMatch(/\p{Script=Arabic}/u);
    });
  }

  it('is the same markup whether or not the payload carries Arabic names', async () => {
    const steps = async (change?: Change) => {
      const root = await open('en', change);
      const pages = [markup(root)];
      for (const key of KEYS) {
        choose(root, key, NAMES[key].english);
        pages.push(markup(root));
      }
      find(root, 'invented');
      pages.push(markup(root));
      expect(textOutsideSwitch(root)).not.toMatch(/\p{Script=Arabic}/u);
      cleanup();
      return pages;
    };
    const withNames = await steps();
    const withoutNames = await steps(older);
    expect(withNames).toHaveLength(4);
    expect(new Set(withNames).size).toBe(4);
    expect(withNames).toEqual(withoutNames);
  });
});

const spellings = [
  ...['أ', 'إ', 'آ', 'ٱ'].map((alef) => [alef + 'زفم', 'ازفم']),
  ['زفمة', 'زفمه'],
  ['زفمى', 'زفمي'],
  ['زَفْم', 'زفم'],
  ['زفـم', 'زفم'],
].flatMap(([a, b]) => [
  [a, b],
  [b, a],
]);

describe('the search of the opening', () => {
  for (const language of LANGUAGES) {
    // The hit shows the name its page shows; the Arabic name is found on both.
    const shown = (key: Key) =>
      language === 'ar'
        ? { name: NAMES[key].arabic, mark: ARABIC }
        : { name: NAMES[key].english, mark: ENGLISH };

    for (const key of KEYS) {
      it.each(spellings)(
        `T1 finds the published ${key} name %s by %s on the ${language} page`,
        async (published, typed) => {
          const root = await open(language, (features, layer) => {
            if (layer === key) features[0]!.name_ar = [plain(published)];
          });
          sent.mockClear();
          const hits = find(root, typed);
          expect(hits.map((hit) => hit.textContent)).toEqual([
            language === 'ar' ? published : NAMES[key].english,
          ]);
          expect(sent).not.toHaveBeenCalled();
        },
      );

      it(`T3 keeps mixed-case parts of the original ${key} name on the ${language} page`, async () => {
        const root = await open(language);
        const part = NAMES[key].english.slice(3, -1);
        for (const typed of [part.toUpperCase(), part.toLowerCase()]) {
          expect(find(root, typed).map((hit) => hit.textContent)).toEqual([
            shown(key).name,
          ]);
        }
      });

      it(`finds a ${key} row by its Arabic name on the ${language} page`, async () => {
        const root = await open(language);
        const hits = find(root, ` ${NAMES[key].arabic} `);
        expect(hits.map((hit) => hit.textContent)).toEqual([shown(key).name]);
        expect(hits[0]!.children).toHaveLength(1);
        expect(marked(hits[0]!.firstElementChild)).toEqual(shown(key).mark);
        pressMark(root, hits[0]!);
        expect(card(root).querySelector('h2')?.textContent).toBe(
          shown(key).name,
        );
      });

      it(`finds a ${key} row by its English name on the ${language} page`, async () => {
        const root = await open(language);
        const hits = find(root, NAMES[key].english.slice(3).toLowerCase());
        expect(hits.map((hit) => hit.textContent)).toEqual([shown(key).name]);
        expect(marked(hits[0]!.firstElementChild)).toEqual(shown(key).mark);
        pressMark(root, hits[0]!);
        expect(card(root).querySelector('h2')?.textContent).toBe(
          shown(key).name,
        );
      });

      it(`finds the ${key} row without an Arabic name by its English name on the ${language} page`, async () => {
        const root = await open(language);
        const hits = find(root, NAMES[key].alone);
        expect(hits.map((hit) => hit.textContent)).toEqual([NAMES[key].alone]);
        expect(marked(hits[0]!.firstElementChild)).toEqual(ENGLISH);
      });
    }

    it(`T1 folds an original name without an Arabic alternative on the ${language} page`, async () => {
      const original = 'INVENTED-Zeßli';
      const root = await open(language, (features, key) => {
        if (key === 'rail_plan') features[1]!.name_segments = [plain(original)];
      });
      const hits = find(root, 'ZESSLI');
      expect(hits.map((hit) => hit.textContent)).toEqual([original]);
    });

    it.each([
      ['T2 vowel marks', 'َُِ'],
      ['T2 long stroke', 'ـ'],
      ['T2 spaced marks', 'َ ـ'],
      ['T4 added letter', NAMES.health_centres.arabic.replace('ت', 'زت')],
      ['T4 missing letter', NAMES.health_centres.arabic.replace('ت', '')],
    ])(
      `%s goes unchanged to the list once on the ${language} page`,
      async (_, typed) => {
        const root = await open(language);
        sent.mockClear();
        await act(async () => {
          find(root, typed);
        });
        expect(root.querySelectorAll('[data-local-hit]')).toHaveLength(0);
        const path = '/api/tools/resolve';
        expect(sent.mock.calls.filter(([url]) => url === path)).toEqual([
          [
            path,
            expect.objectContaining({
              body: JSON.stringify({
                text: typed,
                lang: language,
                kind: 'place',
              }),
            }),
          ],
        ]);
      },
    );

    it(`T5 keeps both points in order when their names fold alike on the ${language} page`, async () => {
      const names = { health_centres: 'أزفمة', rail_plan: 'ازفمه' };
      const root = await open(language, (features, key) => {
        features[0]!.name_ar = [plain(names[key])];
      });
      const hits = find(root, names.rail_plan);
      expect(hits.map((hit) => hit.textContent)).toEqual(
        KEYS.map((key) =>
          language === 'ar' ? names[key] : NAMES[key].english,
        ),
      );
    });

    it(`finds every row whose Arabic name holds the typed part on the ${language} page`, async () => {
      const root = await open(language);
      // The word is part of both Arabic names.
      expect(find(root, 'مخترع').map((hit) => hit.textContent)).toEqual(
        KEYS.map((key) => shown(key).name),
      );
    });

    it(`T9 neither sends nor logs a typed Arabic name that it found on the ${language} page`, async () => {
      const logged = (['log', 'info', 'debug', 'warn', 'error'] as const).map(
        (level) => vi.spyOn(console, level).mockImplementation(() => {}),
      );
      const root = await open(language);
      const before = sent.mock.calls.length;
      const typed = NAMES.rail_plan.arabic;
      const hits = find(root, typed);
      expect(hits).toHaveLength(1);
      pressMark(root, hits[0]!);
      expect(card(root).querySelector('h2')?.textContent).toBe(
        shown('rail_plan').name,
      );
      await act(async () => {
        await Promise.resolve();
      });
      expect(sent.mock.calls).toHaveLength(before);
      for (const spy of logged) expect(spy).not.toHaveBeenCalled();
      const written = JSON.stringify([
        sent.mock.calls,
        logged.map((spy) => spy.mock.calls),
      ]);
      expect(written).not.toContain(typed);
      expect(written).not.toContain(encodeURIComponent(typed));
      expect(location.href).not.toContain(encodeURIComponent(typed));
    });
  }
});

// Include parts that end just before a combining mark in the published name.
const invented = ['Z', 'إ'].flatMap((start) =>
  ['e\u0301', 'و\u0654', 'ـَ', 'ىة'].map((part) => start + part + 'Q'),
);

it.each(invented)('T6 keeps every old substring hit of %s', async (name) => {
  const root = await open('en', (features, key) => {
    if (key === 'health_centres') features[0]!.name_segments = [plain(name)];
  });
  for (let start = 0; start < name.length; start++) {
    for (let end = start + 1; end <= name.length; end++) {
      const query = name.slice(start, end).toLowerCase();
      if (!fold(query)) continue;
      const oldHit = name.toLowerCase().includes(query.trim().toLowerCase());
      expect(oldHit).toBe(true);
      expect(
        find(root, query).map((hit) => hit.textContent),
        query,
      ).toContain(name);
    }
  }
});

describe('the labels of the marks', () => {
  /** A fixed layout: a mark's sign around its point and its name below it. */
  function layout(withCamera = false) {
    const box = (left: number, top: number, width: number, height: number) =>
      ({
        left,
        top,
        width,
        height,
        right: left + width,
        bottom: top + height,
        x: left,
        y: top,
        toJSON: () => ({}),
      }) as DOMRect;
    vi.spyOn(Element.prototype, 'getBoundingClientRect').mockImplementation(
      function (this: Element) {
        if (this.classList.contains('opening-marks'))
          return box(0, 0, 390, 844);
        if (withCamera && this.classList.contains('opening-camera'))
          return box(250, 300, 60, 80);
        const mark = this.closest<HTMLElement>('[data-mark]');
        const at = /translate\((-?[\d.]+)px, ?(-?[\d.]+)px\)/u.exec(
          mark?.style.transform ?? '',
        );
        if (!mark || !at) return box(0, 0, 0, 0);
        const [x, y] = [Number(at[1]), Number(at[2])];
        if (this === mark.firstElementChild) return box(x - 11, y - 11, 22, 22);
        if (!this.classList.contains('mark-name')) return box(0, 0, 0, 0);
        const width = 10 * [...(this.textContent ?? '')].length;
        return box(x - width / 2, y + 15, width, 26);
      },
    );
  }

  /** Where the map puts each point, by its longitude. */
  function place(spots: Record<number, readonly [number, number]>) {
    map.place = ({ longitude }) => {
      const [x, y] = spots[longitude]!;
      return { x, y };
    };
  }

  function labels(root: ParentNode, opacity: string) {
    return [...root.querySelectorAll<HTMLElement>('.mark-name')]
      .filter((label) => label.style.opacity === opacity)
      .map((label) => label.textContent);
  }

  function nearer() {
    expect(map.views.size).toBeGreaterThan(0);
    act(() => {
      for (const update of map.views) update();
    });
  }

  const centres = NAMES.health_centres;
  it('hides the found name over a control and shows it again when clear', async () => {
    layout(true);
    place({ 1: [100, 300], 3: [300, 300], 5: [260, 300], 7: [340, 700] });
    const root = await open('ar');
    choose(root, 'rail_plan', NAMES.rail_plan.arabic);
    expect(labels(root, '0')).toEqual([NAMES.rail_plan.arabic]);
    place({ 1: [100, 300], 3: [300, 300], 5: [100, 300], 7: [340, 700] });
    nearer();
    expect(labels(root, '1')).toEqual([NAMES.rail_plan.arabic]);
  });

  it('leaves out an Arabic name that would not fit whole inside the map', async () => {
    layout();
    place({ 1: [30, 300], 3: [300, 300], 5: [300, 600], 7: [340, 700] });
    const root = await open('ar');
    choose(root, 'health_centres', centres.arabic);
    expect(labels(root, '0')).toEqual([centres.arabic]);
    place({ 1: [100, 300], 3: [300, 300], 5: [300, 600], 7: [340, 700] });
    nearer();
    expect(labels(root, '1')).toEqual([centres.arabic]);
    choose(root, 'health_centres', centres.alone);
    expect(labels(root, '1')).toEqual([centres.alone]);
  });
});

describe('the area scene', () => {
  function scene(key: Key, language: Language, change?: Change) {
    const row = response(key, change);
    return render(
      <PublicLayers
        payload={row.payload}
        registry={row.registry}
        language={language}
        onOpenChain={() => undefined}
      />,
    ).container;
  }

  function entry(root: ParentNode, id: string) {
    const button = root.querySelector<HTMLElement>(`[data-feature="${id}"]`);
    expect(button).not.toBeNull();
    return button!;
  }

  function panel(root: ParentNode, key: Key) {
    const found = root.querySelectorAll(
      `[data-part="feature-panel"][data-layer="${key}"]`,
    );
    expect(found).toHaveLength(1);
    return found[0]!;
  }

  for (const key of KEYS) {
    it(`lists and opens a ${key} row under its Arabic name on the Arabic page`, () => {
      const root = scene(key, 'ar');
      const button = entry(root, `${key}:both`);
      expect(button.textContent).toBe(NAMES[key].arabic);
      expect(button.getAttribute('aria-label')).toBeNull();
      expect(button.children).toHaveLength(1);
      expect(marked(button.firstElementChild)).toEqual(ARABIC);
      fireEvent.click(button);
      const name = panel(root, key).querySelector('[data-label="name"]');
      expect(name?.textContent).toBe(NAMES[key].arabic);
      expect(marked(name?.firstElementChild)).toEqual(ARABIC);
    });

    it(`shows the English name once below the Arabic one in the ${key} panel`, () => {
      const root = scene(key, 'ar');
      fireEvent.click(entry(root, `${key}:both`));
      const shown = panel(root, key);
      const lines = shown.querySelectorAll('[data-label="name-english"]');
      expect(lines).toHaveLength(1);
      const line = lines[0]!;
      expect(line.textContent).toBe(NAMES[key].english);
      expect(
        shown.querySelector('[data-label="name"]')?.nextElementSibling,
      ).toBe(line);
      expect(line.children).toHaveLength(1);
      expect(line.firstElementChild?.tagName).toBe('BDI');
      expect(marked(line.firstElementChild)).toEqual(ENGLISH);
      expect(occurrences(shown.textContent, NAMES[key].english)).toBe(1);
    });

    it(`keeps the English name of a ${key} row without an Arabic one on the Arabic page`, () => {
      const root = scene(key, 'ar');
      const button = entry(root, `${key}:alone`);
      expect(button.textContent).toBe(NAMES[key].alone);
      expect(marked(button.firstElementChild)).toEqual(ENGLISH);
      fireEvent.click(button);
      const shown = panel(root, key);
      const name = shown.querySelector('[data-label="name"]');
      expect(name?.textContent).toBe(NAMES[key].alone);
      expect(marked(name?.firstElementChild)).toEqual(ENGLISH);
      expect(shown.querySelector('[data-label="name-english"]')).toBeNull();
    });

    it(`lists and opens a ${key} row in English only on the English page`, () => {
      const root = scene(key, 'en');
      for (const [row, english] of [
        ['both', NAMES[key].english],
        ['alone', NAMES[key].alone],
      ] as const) {
        const button = entry(root, `${key}:${row}`);
        expect(button.textContent).toBe(english);
        expect(marked(button.firstElementChild)).toEqual(ENGLISH);
        fireEvent.click(button);
        const shown = panel(root, key);
        const name = shown.querySelector('[data-label="name"]');
        expect(name?.textContent).toBe(english);
        expect(marked(name?.firstElementChild)).toEqual(ENGLISH);
        expect(shown.querySelector('[data-label="name-english"]')).toBeNull();
      }
      expect(root.textContent).not.toMatch(/\p{Script=Arabic}/u);
    });

    it(`draws the English ${key} scene the same with and without Arabic names`, () => {
      const pages = (change?: Change) => {
        const root = scene(key, 'en', change);
        const seen = [markup(root)];
        for (const row of ['both', 'alone']) {
          fireEvent.click(entry(root, `${key}:${row}`));
          seen.push(markup(root));
        }
        cleanup();
        return seen;
      };
      const withNames = pages();
      expect(new Set(withNames).size).toBe(3);
      expect(withNames).toEqual(pages(older));
    });
  }

  it('refuses the layer whose Arabic name holds a digit outside a chip', () => {
    const root = scene('health_centres', 'ar', (features) => {
      features[0]!.name_ar = [plain('مركز مخترع ٧')];
    });
    expect(
      root
        .querySelector('[data-part="layer-refusal"]')
        ?.getAttribute('data-refusal'),
    ).toBe('numeral_in_plain_segment');
    expect(root.querySelector('[data-feature]')).toBeNull();
    expect(numeralsOutsideChips(root)).toEqual([]);
  });
});

describe('the municipalities of the building permits', () => {
  // Their Arabic names arrive beside the outlines, as before.
  const { payload, registry } = permitsFixture as unknown as {
    payload: LayerPayload;
    registry: RegistryInput;
  };
  const MUNICIPALITY = {
    english: 'INVENTED Municipality',
    arabic: 'بلدية مخترعة',
  };
  const UNRANKED = {
    id: 'missing-municipality:SYN-beth',
    english: 'INVENTED Other Municipality',
    arabic: 'بلدية مخترعة أخرى',
  };

  function permits(language: Language) {
    const named = structuredClone(payload);
    const layer = named.layers[0]!;
    const official = layer.features[0]!;
    const outline = (name: string) => ({
      source_id: 'SYN-boundary',
      sha256: 'a'.repeat(64),
      name_ar: [plain(name)] as TextSegment[],
    });
    official.name_segments = [plain(MUNICIPALITY.english)];
    layer.not_ranked = [
      {
        feature_id: UNRANKED.id,
        name_segments: [plain(UNRANKED.english)],
        reason_key: 'missing_input',
        geometry: official.geometry!,
      },
    ];
    layer.boundaries = {
      [official.feature_id]: outline(MUNICIPALITY.arabic),
      [UNRANKED.id]: outline(UNRANKED.arabic),
    };
    const root = render(
      <PublicLayers
        payload={named}
        registry={createRegistry(registry)}
        language={language}
        onOpenChain={() => undefined}
      />,
    ).container;
    expect(root.querySelector('[data-part="layer-refusal"]')).toBeNull();
    return { root, id: official.feature_id };
  }

  for (const language of LANGUAGES) {
    it(`keep their ${language} names and gain no second line`, () => {
      const { root, id } = permits(language);
      const shown = language === 'ar' ? 'arabic' : 'english';
      const button = root.querySelector<HTMLElement>(`[data-feature="${id}"]`);
      expect(button?.textContent).toBe(MUNICIPALITY[shown]);
      expect(
        root.querySelector(`[data-not-ranked="${UNRANKED.id}"]`)?.textContent,
      ).toContain(UNRANKED[shown]);
      fireEvent.click(button!);
      const name = root.querySelector(
        '[data-part="feature-panel"] [data-label="name"]',
      );
      expect(name?.textContent).toBe(MUNICIPALITY[shown]);
      expect(root.querySelector('[data-label="name-english"]')).toBeNull();
      const other = language === 'ar' ? 'english' : 'arabic';
      expect(root.textContent).not.toContain(MUNICIPALITY[other]);
      expect(root.textContent).not.toContain(UNRANKED[other]);
    });
  }
});
